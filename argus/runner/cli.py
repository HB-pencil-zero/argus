"""Command-line options and offline experiment preview."""

import argparse
import os
import re
import shlex
from pathlib import Path

from argus import client, config
from argus.runner.cards import format_card_md, load_library, student_brief
from argus.runner.commands import gate_command, gate_gpu, student_command
from argus.runner.evidence import infer_target_frames


def parse_args(argv=None):
    ap = argparse.ArgumentParser(prog="python -m argus", description="Run or preview an Argus experiment.")
    ap.add_argument("--exp", help="Experiment name under ARGUS_WORKSPACE/argus_auto_runs")
    ap.add_argument("--task", help="Path to the task description in Markdown")
    ap.add_argument(
        "--rubric-only",
        metavar="ROUND",
        help="score delivered frames using the frozen rubric library; never render",
    )
    ap.add_argument("--offline", action="store_true", help="rubric-only: require cached VLM decisions")
    ap.add_argument("--backend", choices=list(client.BACKENDS), default="astra_sub500")
    ap.add_argument("--gpu", type=int, default=0)
    ap.add_argument("--gate-parallel", type=int, default=3)
    ap.add_argument(
        "--gate-gpus",
        default="",
        help="comma list of GPUs for the parallel gates of a batch (e.g. 1,2: one gate per GPU); default = --gpu",
    )
    ap.add_argument(
        "--chain-gates",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Progressive greedy gating (sequential) vs parallel multi-win gating",
    )
    ap.add_argument(
        "--warm-start",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Warm-start Round r+1 from best verified round instead of rebuilding from scratch",
    )
    ap.add_argument(
        "--pareto-polish",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Auto-polish gates with a single-axis breakthrough",
    )
    ap.add_argument(
        "--seed-round",
        default="",
        help="Optional existing round name to clone as initial r0 (leave empty for strict zero-start)",
    )
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--r0-min", type=int, default=45)
    ap.add_argument("--gate-min", type=int, default=36)
    ap.add_argument("--improve-min", type=int, default=48)
    ap.add_argument(
        "--wall-min",
        type=int,
        default=0,
        help="wall-clock budget of the whole run in minutes (0 = none). Gates, Pareto polishes, merges and extra "
        "rounds are only launched when their student budget + judging still fits.",
    )
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="Require a configured backend and Blender. Fail instead of previewing.")
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="no model calls, no students/renders: resolve config, load task + rubric/skill libraries, "
        "write the TASK.md / gate cards that would be handed to students, print the commands. "
        "Automatic when credentials are missing unless --live is set.",
    )
    ap.add_argument(
        "--no-codex-export",
        action="store_true",
        help="do not export newly verified cards to Codex in this run, even if ARGUS_CODEX_SKILLS_DIR is set",
    )
    ap.add_argument(
        "--library",
        default="",
        help="seed skill library (skills.json), e.g. examples/cases/<case>/skill_library/skills.json. "
        "Live run: its verified cards are copied into the experiment library (if that is still empty) "
        "and handed to the zero-start round-0 student. Dry-run: the library to show.",
    )
    ap.add_argument(
        "--seed-mode",
        choices=("round0", "gate"),
        default="round0",
        help="Give verified skills to the initial student or test each one on the unmodified first render.",
    )
    args = ap.parse_args(argv)
    if args.rubric_only and (args.live or args.dry_run):
        ap.error("--rubric-only uses --offline for cached results and cannot be combined with --live or --dry-run")
    if not args.rubric_only and not (args.exp and args.task):
        ap.error("--exp and --task are required unless --rubric-only is used")
    try:
        args.gate_gpus = [int(x) for x in args.gate_gpus.split(",") if x.strip()]
    except ValueError:
        ap.error("--gate-gpus expects comma-separated GPU indices")
    return args


def materialize_task(task_path, exp_dir):
    """Task files in tasks/ may reference ${ARGUS_*} variables (asset dir, Blender path). Expand them into a concrete
    copy under the experiment dir; files without placeholders are used as-is (identical to the original behaviour)."""
    text = Path(task_path).read_text()
    if "${ARGUS_" not in text:
        return task_path
    env = dict(os.environ)
    env.setdefault("ARGUS_ASSETS", str(config.WORKSPACE / "assets_scenes"))
    expanded = re.sub(r"\$\{(ARGUS_[A-Z0-9_]+)\}", lambda m: env.get(m.group(1), m.group(0)), text)
    os.makedirs(exp_dir, exist_ok=True)
    out = os.path.join(exp_dir, "task_" + os.path.basename(task_path))
    Path(out).write_text(expanded)
    return out


def dry_run(args, ready, why):
    """End-to-end walk through one Argus experiment without model calls, renders or students."""
    from argus.library.rubric_integration import runtime_rules
    from argus.search import api_check
    from argus.teacher.common import DATA, read_json

    backend = client.BACKENDS[args.backend]
    exp_dir = config.RUNS / args.exp
    out = exp_dir / "dry_run"
    out.mkdir(parents=True, exist_ok=True)

    def say(message):
        print(f"[dry-run] {message}", flush=True)

    say("configuration:\n" + config.describe())
    say(
        f"backend={args.backend} model={backend['model']} runner={backend['runner']} live_ready={ready} ({why})"
    )
    task_text = Path(args.task).read_text()
    target_frames = infer_target_frames(task_text)
    say(f"task={args.task} ({len(task_text)} chars) -> target_frames={target_frames}")

    # 1) checks: shared frozen rubric library (live run would add shot-specific rubrics found by search)
    shared = read_json(DATA / "rubric_library.json")
    rules = runtime_rules(shared["rules"])
    say(
        f"rubric library v{shared.get('version')}: {len(rules)} rules -> "
        + ", ".join(f"{r['id']}[{r['severity']}]" for r in rules)
    )

    library, seeds = load_library(exp_dir, args.library, args.seed_mode)
    cards = seeds or library
    say(f"skill library: {len(library)} verified cards, {len(seeds)} supplied seeds")
    issues = 0
    for c in cards:
        c2 = api_check.check_cards([dict(c, do=list(c.get("do") or []))], log_fn=lambda m: say(m.strip()))[0]
        issues += len(c2.get("api_issues", []))
    say(f"offline Blender 4.5 API check over library cards: {issues} unknown names")
    initial = seeds if args.seed_mode == "round0" else []
    (out / "TASK_r0.md").write_text(student_brief(task_text, initial))
    r0 = f"{args.exp}_r0"
    student = student_command(backend, r0, args.gpu, args.r0_min)
    if args.seed_round:
        say(f"round 0: copy {args.seed_round} to {r0}")
    else:
        say(f"round 0: TASK.md -> {out}/TASK_r0.md; student command: {shlex.join(student)}")
    if not (seeds and args.seed_mode == "gate"):
        say("Example gate commands use library cards. A live run searches for new candidates.")
    batch = 1 if args.chain_gates else max(1, args.gate_parallel)
    for j, card in enumerate(cards[:batch]):
        card_file = out / f"card_{j}.md"
        card_file.write_text(format_card_md(card))
        gpu = gate_gpu(j, args.gate_gpus, args.gpu)
        cmd = gate_command(backend, r0, card_file, f"{r0}_g{j}", gpu, args.gate_min, "<diag_dir>")
        say(f"gate {j} card '{card['name']}': {shlex.join(cmd)}")
    for path in (Path(student[1]), config.SCRIPTS / backend["gate_sh"]):
        say(f"script {path}: {'ok' if path.is_file() else 'MISSING'}")
    say(f"DRY RUN COMPLETE -> {out}")
