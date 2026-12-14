"""Run the Argus search, verification and incremental merge loop."""

import concurrent.futures
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from argus import client, config
from argus.client import BACKENDS, api_key
from argus.client import llm_json as llm_json
from argus.runner.cards import format_card_md, load_library, save_library, student_brief
from argus.runner.cli import dry_run, materialize_task, parse_args
from argus.runner.commands import gate_command, gate_gpu, student_command
from argus.runner.evidence import (
    build_sheets,
    find_round_video,
    infer_target_frames,
    load_clean_frames,
)
from argus.runner.review import (
    _is_pareto_candidate,
    _should_adopt,
    pair_judge_noref,
    teacher_diagnose,
)
from argus.search import agentic_search as AS
from argus.teacher import key_event as KE
from argus.teacher.common import task_brief as task_brief

W = str(config.WORKSPACE)  # env ARGUS_WORKSPACE: rounds/, argus_auto_runs/, codex_home*/
SCRIPTS_DIR = str(config.SCRIPTS)  # student.sh / gate*.sh
STUDENTS_DIR = str(config.STUDENTS)  # python students (ds/qw/glm)


def run_check_first_search(task_text, exp_dir, log_fn):
    from argus.library.rubric_integration import task_library

    return task_library(task_text, exp_dir, log_fn)


def search_mixed_sources_for_failures(
    task_text, diag, exp_dir, round_idx, log_fn, existing_skill_names=(), rejected_cards=(), force_mode=None
):
    sdir = os.path.join(exp_dir, f"search_r{round_idx}")
    os.makedirs(sdir, exist_ok=True)
    diagnosed = diag.get("failures", [])
    # rubric/substance findings used to sit after the teacher's F1-F5 and were cut off by [:5];
    # veto-level findings now go first, and substance_/blind_ findings are always passed on.
    vetoed = [f for f in diagnosed if f.get("severity") == "veto"]
    rest = [f for f in diagnosed if f.get("severity") != "veto"]
    failures = (
        vetoed
        + rest[:5]
        + [f for f in rest[5:] if f.get("id", "").startswith(("blind_", "rubric_substance_"))]
    )
    if not failures:
        return []
    return AS.run_agentic_search(
        task_text=task_text,
        failures=failures,
        search_mode=force_mode or diag.get("search_mode", "method"),
        api_base=client.ACTIVE_BACKEND["base"],
        api_key=api_key(),
        model=client.ACTIVE_BACKEND["model"],
        max_tokens=client.ACTIVE_BACKEND["max_tokens"],
        out_dir=sdir,
        log_fn=log_fn,
        max_turns=12,
        existing_skill_names=existing_skill_names,
        preserved_strengths=diag.get("preserved_strengths", []),
        code_context=diag.get("code_summary", ""),
        visual_quality=int(diag.get("visual_quality_1_to_5", 1) or 1),
        rejected_cards=rejected_cards,
        key_event=diag.get("key_event"),
    )


def _round_pids(round_name):
    pids = set()
    pat = f"rounds/{round_name}"
    rdir = os.path.abspath(os.path.join(W, "rounds", round_name))
    try:
        out = subprocess.check_output(["ps", "-eo", "pid,args"], text=True)
        for ln in out.splitlines():
            if "argus_auto.py" in ln or "argus.runner" in ln or "codex" in ln:
                continue
            parts = ln.strip().split(None, 1)
            if not parts:
                continue
            try:
                pid = int(parts[0])
            except Exception:
                continue
            args_s = parts[1] if len(parts) > 1 else ""
            if pat in args_s and (
                "blender" in args_s or "ffmpeg" in args_s or "make_" in args_s or "python" in args_s
            ):
                pids.add(pid)
                continue
            if "blender" in args_s or "python" in args_s or "ffmpeg" in args_s:
                try:
                    cwd = os.readlink(f"/proc/{pid}/cwd")
                    if cwd == rdir or cwd.startswith(rdir + os.sep):
                        pids.add(pid)
                except Exception:
                    pass
    except Exception:
        pass
    return sorted(pids)


def _prune_round_frames(round_name, log_fn=None):
    """Reclaim disk space on rejected/superseded rounds by removing raw PNG frames/preview/tmp while keeping mp4/code/notes."""
    rdir = os.path.join(W, "rounds", round_name)
    for sub in ("out/frames", "out/preview", "tmp"):
        p = os.path.join(rdir, sub)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)
    for tmp in (os.path.join("/dev/shm/argus_tmp", round_name), os.path.join(W, "tmp", round_name)):
        shutil.rmtree(tmp, ignore_errors=True)  # its simulation bake (kept until now for gates / merges)
    if log_fn:
        log_fn(
            f"  [Disk Prune] Cleaned raw frames/tmp for superseded/rejected round {round_name} (kept video.mp4 & scripts)."
        )


def wait_blender_settled(round_name, target_frames=240, max_wait=180):
    # max_wait 900 -> 180 s. The student's timeout is already its budget + 15 min; C24 vase g1's detached
    # Blender workers kept re-rendering 16 min past that deadline. The gate.sh budget rule must hold: what is not
    # finished ~3 min after the deadline is killed (a cut video is not judged).
    rdir = os.path.join(W, "rounds", round_name)
    fdir = os.path.join(rdir, "out", "frames")
    t0 = time.time()
    while time.time() - t0 < max_wait:
        pids = _round_pids(round_name)
        if not pids:
            break
        time.sleep(15)
    for pid in _round_pids(round_name):
        try:
            os.kill(pid, signal.SIGTERM)
        except Exception:
            pass
    time.sleep(3)
    for pid in _round_pids(round_name):
        try:
            os.kill(pid, signal.SIGKILL)
        except Exception:
            pass
    time.sleep(1)
    fs = load_clean_frames(fdir)
    mp4 = find_round_video(rdir) or os.path.join(rdir, "out", "video.mp4")
    if len(fs) >= 10:
        f_mtime = max(os.path.getmtime(p) for p in fs)
        if (not os.path.exists(mp4)) or os.path.getsize(mp4) < 10000 or os.path.getmtime(mp4) < f_mtime:
            first_name = os.path.basename(fs[0])
            num_start = int(os.path.splitext(first_name)[0])
            ext = os.path.splitext(first_name)[1]
            digits = len(os.path.splitext(first_name)[0])
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-framerate",
                    "24",
                    "-start_number",
                    str(num_start),
                    "-i",
                    os.path.join(fdir, f"%0{digits}d{ext}"),
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-crf",
                    "17",
                    mp4,
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    # do NOT delete the round's TMPDIR here. This line removed every round's simulation bake the moment the
    # round settled, so no gate / merge could ever reuse its base's bake (argus/students/share_cache.sh found it empty in C24).
    # Caches of rejected / superseded rounds are removed in _prune_round_frames instead.
    return len(fs)


def _invoke_student(round_name, gpu, minutes):
    env = dict(os.environ)
    env.setdefault("OMP_NUM_THREADS", "16")
    backend = client.ACTIVE_BACKEND
    cwd = STUDENTS_DIR
    if backend["runner"] == "codex":
        env.update(CH=backend["codex_home"], TMO=str(int((minutes + 10) * 60)))
        cwd = W
    subprocess.run(student_command(backend, round_name, gpu, minutes), cwd=cwd, env=env)


def _copy_feedback(diag_dir, dst_round_dir):
    if diag_dir and os.path.isdir(diag_dir):
        fb = os.path.join(dst_round_dir, "teacher_feedback")
        shutil.rmtree(fb, ignore_errors=True)
        os.makedirs(fb, exist_ok=True)
        for fn in ("hero_4k.jpg", "sheet.jpg", "detail.jpg", "diagnosis.md"):
            src = os.path.join(diag_dir, fn)
            if os.path.exists(src):
                shutil.copy2(src, os.path.join(fb, fn))


def run_fresh_round(round_name, task_file, library_cards, gpu, minutes, target_frames, log_fn):
    rdir = os.path.join(W, "rounds", round_name)
    os.makedirs(rdir, exist_ok=True)
    shutil.copy2(task_file, os.path.join(rdir, "TASK_original.md"))
    task = student_brief(Path(task_file).read_text(), library_cards)
    Path(rdir, "TASK.md").write_text(task)
    log_fn(
        f"Launching Fresh Student Round {round_name} ({client.ACTIVE_BACKEND['model']}) on GPU {gpu} with {len(library_cards)} verified cards ({minutes} min)..."
    )
    _invoke_student(round_name, gpu, minutes)
    nf = wait_blender_settled(round_name, target_frames=target_frames)
    log_fn(f"Round {round_name} settled with {nf} frames.")
    return nf


def _share_cache(base_round, round_name, log_fn=None):
    """copy the base's simulation bake (its TMPDIR) to the new round (argus/students/share_cache.sh)."""
    try:
        r = subprocess.run(
            ["bash", os.path.join(SCRIPTS_DIR, "share_cache.sh"), base_round, round_name],
            capture_output=True,
            text=True,
            timeout=1800,
        )
        line = (r.stdout.strip().splitlines() or ["SHARED_CACHE none"])[-1]
    except Exception as e:
        line = f"SHARED_CACHE none ({type(e).__name__})"
    if log_fn:
        log_fn(f"  [Cache] {base_round} -> {round_name}: {line}")
    return line


def cache_rule(line, minutes):
    """Same rule text as gate.sh step 5/6."""
    return (
        f"SIMULATION CACHE (read before any bake): {line}. This is a copy of the base attempt's complete bake; your $TMPDIR "
        f"is that copy and text paths were rewritten to it. If you do not change simulation inputs (sources, colliders, "
        f"domain, resolution, forces, seeds, fracture), do NOT re-bake. If you must, bake AT MOST ONCE for delivery at the "
        f"base's resolution and frame range (never raise resolution / substeps / particle counts here), after one short "
        f"timed test bake. HARD BUDGET: all frames inside ~{minutes} minutes; a cut video is not judged."
    )


def run_warm_round(
    base_round,
    round_name,
    task_file,
    library_cards,
    diag,
    gpu,
    minutes,
    target_frames,
    log_fn,
    sibling_win_notes=(),
):
    """Warm-start Consolidation merging the best gate scene + ALL sibling winning gate notes + remaining Teacher gaps."""
    bdir = os.path.join(W, "rounds", base_round)
    rdir = os.path.join(W, "rounds", round_name)
    shutil.rmtree(rdir, ignore_errors=True)
    shutil.copytree(bdir, rdir, symlinks=True)
    subprocess.run(["chmod", "-R", "u+w", os.path.join(rdir, "out")], stderr=subprocess.DEVNULL)
    for trash in ("_log", "teacher_feedback", "out/preview"):
        shutil.rmtree(os.path.join(rdir, trash), ignore_errors=True)
    for fn in ("student.log", "last_message.md"):
        p = os.path.join(rdir, fn)
        if os.path.exists(p):
            os.remove(p)
    subprocess.run(
        [
            "bash",
            "-c",
            f"grep -rlI --exclude-dir=out --exclude-dir=tmp --exclude-dir=_log 'rounds/{base_round}\\b' '{rdir}' 2>/dev/null | xargs -r sed -i 's#rounds/{base_round}\\b#rounds/{round_name}#g'",
        ]
    )
    cache_line = _share_cache(base_round, round_name, log_fn)
    shutil.copy2(task_file, os.path.join(rdir, "TASK_original.md"))
    _copy_feedback(diag.get("diag_dir"), rdir)

    cards_md = "\n".join(format_card_md(c) for c in library_cards)
    pres_md = (
        "\n".join(f"- {s}" for s in diag.get("preserved_strengths", []))
        or "- Keep all already-working hero framing, lighting, and physics."
    )
    fail_md = "\n".join(
        f"- **{f['id']}**: {f['symptom']}"
        + (f" *(Root cause: {f['code_root_cause']})*" if f.get("code_root_cause") else "")
        for f in diag.get("failures", [])
    )
    sibling_md = ""
    if sibling_win_notes:
        sibling_md = (
            "\n## Sibling Winning Gate Breakthroughs To Merge Into This Base\n"
            + "\n\n".join(sibling_win_notes)
            + "\n"
        )

    warm_task = f"""# Warm-Start Cinema Consolidation & Multi-Win Merge (Argus v5)

This folder is cloned from the current verified best attempt (`{base_round}`) for the task in `TASK_original.md`.
Do NOT rewrite working geometry/pipeline from scratch. FIRST inspect `teacher_feedback/diagnosis.md`, `teacher_feedback/hero_4k.jpg`, `teacher_feedback/sheet.jpg`, and `teacher_feedback/detail.jpg`!

## Preserved Strengths (DO NOT REGRESS)
{pres_md}

## Remaining Visual / Physics Gaps To Elevate Toward 5/5 Film Quality
{fail_md}
{sibling_md}
## Execution Rules (Time budget: ~{minutes} minutes)
1. Synergistically integrate ALL relevant verified skills below (plus any sibling gate breakthroughs above) on top of the existing working `make_scene.py`, elevating realism, lighting separation, atmosphere, material micro-detail, and physical legibility to feature-film 5/5 quality.
2. Render 3-4 diagnostic keyframes into `out/preview/`, run `{config.PYTHON} lookdev_inspect.py out/preview --out out/preview`, visually compare against `teacher_feedback/hero_4k.jpg`, and iterate at least once until the look-dev leap is unmistakable!
3. Render ALL {target_frames} frames on Cycles OPTIX GPU (`CUDA_VISIBLE_DEVICES`, >=48-64 samples with denoising, 4-6 parallel GPU workers), encode `out/video.mp4`, inspect final keyframes, verify `out/scene.blend` + `out/video.mp4`, and append a Consolidation section to `NOTES.md`.
4. {cache_rule(cache_line, minutes)}

# Verified Argus v5 Skill Library ({len(library_cards)} verified cards)

{cards_md}
"""
    Path(rdir, "TASK.md").write_text(warm_task)
    log_fn(
        f"Launching Warm-Start Consolidation {round_name} (from {base_round}, {client.ACTIVE_BACKEND['model']}) on GPU {gpu} with {len(library_cards)} verified cards ({minutes} min)..."
    )
    _invoke_student(round_name, gpu, minutes)
    nf = wait_blender_settled(round_name, target_frames=target_frames)
    log_fn(f"Warm Round {round_name} settled with {nf} frames.")
    return nf


def run_pareto_polish(
    base_gate, polish_name, task_file, card, verdict, preserved_strengths, gpu, minutes, target_frames, log_fn
):
    """Pareto-Compositional Auto-Polish (Argus v5): rescues single-axis breakthroughs by feeding exact blind judge critique."""
    bdir = os.path.join(W, "rounds", base_gate)
    pdir = os.path.join(W, "rounds", polish_name)
    shutil.rmtree(pdir, ignore_errors=True)
    shutil.copytree(bdir, pdir, symlinks=True)
    subprocess.run(["chmod", "-R", "u+w", os.path.join(pdir, "out")], stderr=subprocess.DEVNULL)
    for trash in ("_log", "teacher_feedback", "out/preview"):
        shutil.rmtree(os.path.join(pdir, trash), ignore_errors=True)
    for fn in ("student.log", "last_message.md"):
        p = os.path.join(pdir, fn)
        if os.path.exists(p):
            os.remove(p)
    subprocess.run(
        [
            "bash",
            "-c",
            f"grep -rlI --exclude-dir=out --exclude-dir=tmp --exclude-dir=_log 'rounds/{base_gate}\\b' '{pdir}' 2>/dev/null | xargs -r sed -i 's#rounds/{base_gate}\\b#rounds/{polish_name}#g'",
        ]
    )
    cache_line = _share_cache(base_gate, polish_name, log_fn)
    shutil.copy2(task_file, os.path.join(pdir, "TASK_original.md"))
    fb = os.path.join(pdir, "teacher_feedback")
    os.makedirs(fb, exist_ok=True)
    build_sheets(
        os.path.join(pdir, "out", "frames"),
        os.path.join(fb, "sheet.jpg"),
        os.path.join(fb, "detail.jpg"),
        out_hero=os.path.join(fb, "hero_4k.jpg"),
    )

    sc = verdict.get("scores", {})
    critiques = []
    for side in ("ab", "ba"):
        d = verdict.get(side) or {}
        for k in ("look", "motion", "task", "overall"):
            if isinstance(d.get(k), list) and len(d[k]) >= 2:
                critiques.append(f"- [{side}/{k}] {d[k][1]}")
    pres_md = (
        "\n".join(f"- {s}" for s in preserved_strengths) or "- Preserve every working element of this scene."
    )
    crit_md = "\n".join(critiques[:8])
    Path(fb, "diagnosis.md").write_text(
        f"# Pareto Auto-Polish Brief ({base_gate})\n"
        f"Scores vs previous base: {json.dumps(sc)}\n\n"
        f"## What Already Won (MUST KEEP!)\n{pres_md}\n\n"
        f"## Exact Blind Judge Critique To Polish\n{crit_md}\n"
    )
    polish_task = f"""# Pareto Surgical Polish Pass (Argus v5)

This folder is cloned from `{base_gate}`, which ALREADY achieved a major breakthrough (scores: `{json.dumps(sc)}`) while applying skill card `{card["name"]}`.
Do NOT discard the breakthrough or rebuild from scratch!
FIRST inspect `teacher_feedback/diagnosis.md`, `teacher_feedback/hero_4k.jpg`, `teacher_feedback/sheet.jpg`, and `teacher_feedback/detail.jpg`.

## Exact Critique To Fix Surgically
{crit_md}

## Rules (Time budget: ~{minutes} minutes)
1. Keep the breakthrough that already won.
2. Fix ONLY the specific localized flaw cited by the judge above; verify on 3-4 preview keyframes via `lookdev_inspect.py` before full render.
3. Render all {target_frames} frames on Cycles OPTIX GPU (`CUDA_VISIBLE_DEVICES`, >=48-64 samples with denoising, 4-6 parallel GPU workers), encode `out/video.mp4`, inspect final frames, and append a "Pareto Polish" note to `NOTES.md`.
4. {cache_rule(cache_line, minutes)}
"""
    Path(pdir, "TASK.md").write_text(polish_task)
    log_fn(
        f"  [Pareto Auto-Polish] Launching surgical polish {polish_name} on top of breakthrough {base_gate} (scores={sc}, {minutes} min)..."
    )
    _invoke_student(polish_name, gpu, minutes)
    nf = wait_blender_settled(polish_name, target_frames=target_frames)
    log_fn(f"  [Pareto Auto-Polish] {polish_name} settled with {nf} frames.")
    return nf


# wall clock. C11's runs were killed by the 3.5 h runner timeout mid-merge / mid-gate; every launch now
# checks that the student budget + judging still fits before it starts (--wall-min; 0 = no limit).
DEADLINE = [0.0]
STUDENT_GRACE = (
    15  # student.sh/gate.sh timeout is (budget + 15) min; C22 campfire gates used all of it (75 -> 90 min)
)
JUDGE_MIN = 10  # sheets + blind review + 2 pair judges + 2 key-event judges, typical 5-9 min
SEARCH_MIN = 25  # diagnosis + agentic search + audit, typical 12-22 min


def time_left_min():
    return float("inf") if not DEADLINE[0] else (DEADLINE[0] - time.time()) / 60.0


def fits(minutes, what, log_fn):
    left = time_left_min()
    if left >= minutes:
        return True
    log_fn(f"  [Wall Clock] skip {what}: needs ~{minutes:.0f} min, {left:.0f} min left")
    return False


def run_gate_candidates(
    base_round,
    cand_cards,
    task_file,
    task_text,
    checks,
    diag,
    exp_dir,
    round_idx,
    gate_minutes,
    base_gpu,
    gate_parallel,
    chain_gates,
    pareto_polish,
    target_frames,
    log_fn,
    gate_gpus=(),
):
    kept = []
    rejected_info = []
    cur_base = base_round
    cur_diag = diag
    step = 1 if chain_gates else max(1, gate_parallel)
    shared_gpu = step > 1 and len(set(gate_gpus or [base_gpu])) < step
    gate_env = dict(os.environ, OMP_NUM_THREADS="8" if shared_gpu else "16")

    def _finish_one(item, base_diag):
        j, card, tested_base, gname, gpu, p = item
        p.wait()
        nf = wait_blender_settled(gname, target_frames=target_frames)
        cname = card["name"]
        vdir = os.path.join(exp_dir, f"gate_r{round_idx}_g{j}_{cname[:20]}")
        if nf < int(0.95 * target_frames):
            # the student ran out of time (campfire: Mantaflow res raised to 192, 101/123 of 240 frames).
            # A cut video says nothing about the card -> no judge call, not adopted, flagged so the next search does not
            # treat the direction as a failed one.
            log_fn(
                f"  [Gate Incomplete] '{cname}' ({tested_base}->{gname}): {nf}/{target_frames} frames in budget -> REJECT as "
                f"INCOMPLETE (card not judged; cost too high for the gate budget)"
            )
            card["incomplete_frames"] = nf
            return j, False, card, tested_base, gname, -2, {}, 0, 0
        verdict = pair_judge_noref(
            task_text,
            checks,
            tested_base,
            gname,
            vdir,
            target_fix=card.get("fixes", ""),
            preserved_strengths=base_diag.get("preserved_strengths", []),
            key_event=base_diag.get("key_event"),
        )
        ov = verdict["overall"]
        sc = verdict.get("scores", {})
        ca, cb = verdict.get("checks_a", 0), verdict.get("checks_b", 0)
        adopt = _should_adopt(verdict)
        winner_round = gname
        card["key_event_score"] = int((verdict.get("key_event") or {}).get("score", 0))

        if (
            pareto_polish
            and (not adopt)
            and _is_pareto_candidate(verdict)
            and fits(
                max(22, gate_minutes // 2) + STUDENT_GRACE + JUDGE_MIN, f"Pareto polish of '{cname}'", log_fn
            )
        ):
            log_fn(
                f"  [Gate Pareto Hit] '{cname}' ({gname}, {nf} fr): scores={sc} -> triggering 1-shot Pareto Auto-Polish!"
            )
            pname = f"{gname}_p"
            nf_p = run_pareto_polish(
                gname,
                pname,
                task_file,
                card,
                verdict,
                base_diag.get("preserved_strengths", []),
                gpu=int(gpu),
                minutes=max(22, gate_minutes // 2),
                target_frames=target_frames,
                log_fn=log_fn,
            )
            pvdir = os.path.join(exp_dir, f"gate_r{round_idx}_g{j}p_{cname[:18]}")
            pverdict = pair_judge_noref(
                task_text,
                checks,
                tested_base,
                pname,
                pvdir,
                target_fix=card.get("fixes", ""),
                preserved_strengths=base_diag.get("preserved_strengths", []),
                key_event=base_diag.get("key_event"),
            )
            ov_p = pverdict["overall"]
            sc_p = pverdict.get("scores", {})
            ca_p, cb_p = pverdict.get("checks_a", 0), pverdict.get("checks_b", 0)
            adopt_p = _should_adopt(pverdict)
            log_fn(
                f"  [Pareto Verdict] '{cname}' ({tested_base}->{pname}, {nf_p} fr): checks {ca_p}->{cb_p}, scores={sc_p}, overall={ov_p:+d}, "
                f"key_event: {KE.key_event_gate(pverdict.get('key_event'))[1]} -> {'ADOPT' if adopt_p else 'REJECT'}"
            )
            if adopt_p:
                adopt, ov, sc, ca, cb, nf, winner_round = True, ov_p, sc_p, ca_p, cb_p, nf_p, pname
                card["key_event_score"] = int((pverdict.get("key_event") or {}).get("score", 0))
        else:
            status_str = "ADOPT" if adopt else "REJECT"
            log_fn(
                f"  [Gate Verdict] '{cname}' ({tested_base}->{gname}, {nf} fr): checks {ca}->{cb}, scores={sc}, overall={ov:+d}, "
                f"key_event: {KE.key_event_gate(verdict.get('key_event'))[1]} -> {status_str}"
            )
        return j, adopt, card, tested_base, winner_round, ov, sc, ca, cb

    for batch_start in range(0, len(cand_cards), step):
        batch = cand_cards[batch_start : batch_start + step]
        if not fits(
            gate_minutes + STUDENT_GRACE + JUDGE_MIN, f"gate batch {[c['name'] for c in batch]}", log_fn
        ):
            break
        procs = []
        for idx, card in enumerate(batch):
            j = batch_start + idx
            gname = f"{base_round}_g{j}"
            card_file = os.path.join(exp_dir, f"search_r{round_idx}", f"card_{j}.md")
            os.makedirs(
                os.path.dirname(card_file), exist_ok=True
            )  # --seed-mode gate skips the search that creates it
            Path(card_file).write_text(format_card_md(card))
            # --gate-gpus spreads a batch over several GPUs (campfire: one Mantaflow gate per GPU); default = base GPU
            gpu = str(gate_gpu(idx, gate_gpus, base_gpu))
            cname = card["name"]
            fb_dir = cur_diag.get("diag_dir", "")
            log_fn(
                f"  [Gate Launch] Testing card '{cname}' on base '{cur_base}' -> {gname} on GPU {gpu} ({gate_minutes} min)..."
            )
            cmd = gate_command(client.ACTIVE_BACKEND, cur_base, card_file, gname, gpu, gate_minutes, fb_dir)
            p = subprocess.Popen(cmd, cwd=W, env=gate_env)
            procs.append((j, card, cur_base, gname, gpu, p))

        if step > 1 and len(procs) > 1:
            with concurrent.futures.ThreadPoolExecutor(max_workers=len(procs)) as ex:
                results = sorted(ex.map(lambda it: _finish_one(it, cur_diag), procs), key=lambda x: x[0])
        else:
            results = [_finish_one(it, cur_diag) for it in procs]

        for j, adopt, card, tested_base, winner_round, ov, sc, ca, cb in results:
            if adopt:
                card["verified_on"] = winner_round
                card["gate_verdict"] = {
                    "base": tested_base,
                    "checks_before": ca,
                    "checks_after": cb,
                    "scores": sc,
                    "pairwise_overall": ov,
                    "key_event_score": card.get("key_event_score", 0),
                }
                axis_sum = sum((sc or {}).get(k, 0) for k in ("look", "motion", "task"))
                kept.append((card, winner_round, ov, cb, axis_sum))
                if chain_gates:
                    cur_base = winner_round
                    new_fb = os.path.join(exp_dir, f"diag_r{round_idx}_chain_{winner_round}")
                    os.makedirs(new_fb, exist_ok=True)
                    build_sheets(
                        os.path.join(W, "rounds", cur_base, "out", "frames"),
                        os.path.join(new_fb, "sheet.jpg"),
                        os.path.join(new_fb, "detail.jpg"),
                        out_hero=os.path.join(new_fb, "hero_4k.jpg"),
                    )
                    if os.path.exists(os.path.join(cur_diag.get("diag_dir", ""), "diagnosis.md")):
                        shutil.copy2(
                            os.path.join(cur_diag["diag_dir"], "diagnosis.md"),
                            os.path.join(new_fb, "diagnosis.md"),
                        )
                    cur_diag = dict(cur_diag, diag_dir=new_fb)
                    log_fn(f"  [Progressive Chain] Advancing active gate base -> {cur_base}!")
            else:
                info = {"name": card["name"], "fixes": card.get("fixes", ""), "scores": sc, "overall": ov}
                if card.get("incomplete_frames") is not None:
                    info = {
                        "name": card["name"],
                        "fixes": card.get("fixes", ""),
                        "result": f"NOT JUDGED: render incomplete ({card['incomplete_frames']}/{target_frames} frames in the gate budget). "
                        f"The direction may be right; a retry must stay within the base's simulation/render cost.",
                    }
                rejected_info.append(info)
                _prune_round_frames(winner_round, log_fn=log_fn)
    return kept, cur_base, rejected_info


def main(argv=None):
    args = parse_args(argv)
    config.export_env()
    client.ACTIVE_BACKEND = BACKENDS[args.backend]
    ready, why = config.backend_ready(client.ACTIVE_BACKEND, BACKENDS)
    if args.live:
        if not ready:
            raise SystemExit(f"Cannot start --live with {args.backend}: {why}. See docs/setup.md")
        if not shutil.which(config.BLENDER):
            raise SystemExit(f"Blender executable not found: {config.BLENDER}. Set ARGUS_BLENDER.")
    if not ready and not args.dry_run and not (args.rubric_only and args.offline):
        print(
            f"[argus] backend '{args.backend}' is not usable: {why}. Falling back to --dry-run "
            "(configure it as described in README.md to run for real).",
            file=sys.stderr,
            flush=True,
        )
        args.dry_run = True
    if args.task:
        args.task = materialize_task(args.task, os.path.join(W, "argus_auto_runs", args.exp or "_tasks"))
    if args.dry_run and not args.rubric_only:
        return dry_run(args, ready, why)
    if args.rubric_only:
        from argus.library.rubric_integration import single_report

        print(json.dumps(single_report(args.rubric_only, args.offline), indent=2, ensure_ascii=False))
        return
    return run_experiment(args)


def run_experiment(args):
    exp_dir = os.path.join(W, "argus_auto_runs", args.exp)
    os.makedirs(os.path.join(exp_dir, "library"), exist_ok=True)
    log_path = os.path.join(exp_dir, "argus.log")

    log_lock = threading.Lock()

    def log_fn(msg):
        line = f"[{time.strftime('%F %T')}] {msg}"
        with log_lock:
            print(line, flush=True)
            with open(log_path, "a") as f:
                f.write(line + "\n")

    if args.no_codex_export:
        os.environ.pop("ARGUS_CODEX_SKILLS_DIR", None)
    task_text = Path(args.task).read_text()
    target_frames = infer_target_frames(task_text)
    DEADLINE[0] = time.time() + 60.0 * args.wall_min if args.wall_min > 0 else 0.0
    library, seeded_cards = load_library(exp_dir, args.library, args.seed_mode)
    if seeded_cards and library:
        save_library(exp_dir, library, args.exp, log_fn)
    rejected_history = []

    log_fn(
        f"=== ARGUS v5 START: exp={args.exp}, wall_min={args.wall_min or 'none'}, backend={args.backend} ({client.ACTIVE_BACKEND['model']}), gpu={args.gpu}, gate_parallel={args.gate_parallel}, zero_start={not bool(args.seed_round)}, chain_gates={args.chain_gates}, warm_start={args.warm_start}, pareto_polish={args.pareto_polish}, rounds={args.rounds}, target_frames={target_frames} ==="
    )
    if seeded_cards:
        log_fn(
            f"Seed skill library {args.library}: {len(seeded_cards)} verified cards -> "
            + ("round-0 gate candidates" if args.seed_mode == "gate" else "round 0 student")
        )
    checks = run_check_first_search(task_text, exp_dir, log_fn)

    best_round = f"{args.exp}_r0"
    r0_dir = os.path.join(W, "rounds", best_round)
    if args.seed_round and not find_round_video(r0_dir):
        sdir = os.path.join(W, "rounds", args.seed_round)
        shutil.rmtree(r0_dir, ignore_errors=True)
        shutil.copytree(sdir, r0_dir, symlinks=True)
        subprocess.run(["chmod", "-R", "u+w", os.path.join(r0_dir, "out")], stderr=subprocess.DEVNULL)
        subprocess.run(
            [
                "bash",
                "-c",
                f"grep -rlI --exclude-dir=out --exclude-dir=tmp --exclude-dir=_log 'rounds/{args.seed_round}\\b' '{r0_dir}' 2>/dev/null | xargs -r sed -i 's#rounds/{args.seed_round}\\b#rounds/{best_round}#g'",
            ]
        )
        _share_cache(args.seed_round, best_round, log_fn)  # also rewrites the seed's hard-coded TMPDIR paths
        log_fn(f"Seeded {best_round} from existing round {args.seed_round}.")
    elif not find_round_video(r0_dir):
        run_fresh_round(
            best_round,
            args.task,
            seeded_cards if args.seed_mode == "round0" else [],
            gpu=args.gpu,
            minutes=args.r0_min,
            target_frames=target_frames,
            log_fn=log_fn,
        )

    force_next_mode = None
    for r in range(args.rounds):
        if r > 0 and not fits(SEARCH_MIN + args.gate_min + STUDENT_GRACE + JUDGE_MIN, f"round {r}", log_fn):
            break
        diag = teacher_diagnose(best_round, task_text, checks, exp_dir, r, log_fn)
        if diag.get("solved") and diag.get("all_checks_passed") and diag.get("visual_quality_1_to_5", 0) >= 5:
            log_fn(f"Task fully solved at {best_round} (5/5 Cinema Quality)! Stopping early.")
            break

        if r == 0 and seeded_cards and args.seed_mode == "gate":
            cand_cards = [dict(c) for c in seeded_cards]
            log_fn(
                f"Round 0 gate candidates = {len(cand_cards)} seed-library cards (no search): {[c['name'] for c in cand_cards]}"
            )
        else:
            cand_cards = search_mixed_sources_for_failures(
                task_text,
                diag,
                exp_dir,
                r,
                log_fn,
                existing_skill_names=[c["name"] for c in library],
                rejected_cards=rejected_history,
                force_mode=force_next_mode,
            )
        force_next_mode = None
        if not cand_cards:
            log_fn(f"No valid candidate cards produced at round {r}; stopping.")
            break

        kept_tuples, chained_best, rej = run_gate_candidates(
            best_round,
            cand_cards,
            args.task,
            task_text,
            checks,
            diag,
            exp_dir,
            r,
            args.gate_min,
            args.gpu,
            args.gate_parallel,
            args.chain_gates,
            args.pareto_polish,
            target_frames,
            log_fn,
            gate_gpus=args.gate_gpus,
        )
        rejected_history.extend(rej)
        if not kept_tuples:
            log_fn(
                f"0/{len(cand_cards)} candidate cards passed Teacher Gate at round {r}; pivoting to deeper 'method' search next round."
            )
            force_next_mode = "method"
            continue

        for card, _, _, _, _ in kept_tuples:
            library.append(card)
        save_library(exp_dir, library, args.exp, log_fn)

        # Rank winning gates by (checks_after, overall, axis_sum)
        # the key-event improvement ranks before the overall vote
        ranked_wins = sorted(
            kept_tuples, key=lambda x: (x[3], x[0].get("key_event_score", 0), x[2], x[4]), reverse=True
        )
        best_after_gates = chained_best if args.chain_gates else ranked_wins[0][1]
        log_fn(
            f"Library updated: now holds {len(library)} verified skills! Best after gating = {best_after_gates} (from {len(kept_tuples)} adopted gates)"
        )

        best_round = best_after_gates

        # Argus v5.5 Incremental 1-by-1 Surgical Merge (replaces risky big-bang multi-card consolidation!)
        if not args.chain_gates and len(ranked_wins) > 1:
            log_fn(
                f"=== Incremental 1-by-1 Surgical Merge of {len(ranked_wins) - 1} runner-up winning card(s) onto {best_round} ==="
            )
            for mi, (m_card, m_wround, m_ov, m_cb, m_asum) in enumerate(ranked_wins[1:], start=1):
                merge_name = f"{args.exp}_r{r}_m{mi}"
                if not fits(
                    args.gate_min + STUDENT_GRACE + JUDGE_MIN + 6, f"merge {mi} ('{m_card['name']}')", log_fn
                ):
                    break
                m_diag = teacher_diagnose(
                    best_round, task_text, checks, exp_dir, f"{r}_premerge_{mi}", log_fn
                )
                if (
                    m_diag.get("solved")
                    and m_diag.get("all_checks_passed")
                    and m_diag.get("visual_quality_1_to_5", 0) >= 5
                ):
                    log_fn(f"Champion {best_round} already reached 5/5! Skipping remaining merges.")
                    break
                m_card_file = os.path.join(exp_dir, f"search_r{r}", f"merge_card_{mi}.md")
                # Append concise tail of runner-up winning NOTES so student sees what exact change worked
                tail = ""
                np_path = os.path.join(W, "rounds", m_wround, "NOTES.md")
                if os.path.exists(np_path):
                    tail = (
                        "\n\n### Reference Notes From Winning Sibling Gate\n"
                        + Path(np_path).read_text(errors="ignore").strip()[-1000:]
                        + "\n"
                    )
                Path(m_card_file).write_text(format_card_md(m_card) + tail)
                fb_dir = m_diag.get("diag_dir", "")
                log_fn(
                    f"  [Incremental Merge {mi}] Applying '{m_card['name']}' onto '{best_round}' -> {merge_name} on GPU {args.gpu} ({args.gate_min} min)..."
                )
                cmd = gate_command(
                    client.ACTIVE_BACKEND,
                    best_round,
                    m_card_file,
                    merge_name,
                    args.gpu,
                    args.gate_min,
                    fb_dir,
                )
                subprocess.run(cmd, cwd=W, env=dict(os.environ, OMP_NUM_THREADS="16"))
                nf_m = wait_blender_settled(merge_name, target_frames=target_frames)
                cmp_dir = os.path.join(exp_dir, f"merge_cmp_{best_round}_vs_{merge_name}")
                verdict = pair_judge_noref(
                    task_text,
                    checks,
                    best_round,
                    merge_name,
                    cmp_dir,
                    target_fix=m_card.get("fixes", ""),
                    preserved_strengths=m_diag.get("preserved_strengths", []),
                    key_event=m_diag.get("key_event"),
                )
                ov_m, sc_m = verdict["overall"], verdict.get("scores", {})
                ca_m, cb_m = verdict.get("checks_a", 0), verdict.get("checks_b", 0)
                if _should_adopt(verdict):
                    log_fn(
                        f"  [Incremental Merge {mi}] ACCEPTED {merge_name} over {best_round} (checks {ca_m}->{cb_m}, scores={sc_m}, overall={ov_m:+d}, {nf_m} fr)!"
                    )
                    best_round = merge_name
                else:
                    log_fn(
                        f"  [Incremental Merge {mi}] REJECTED {merge_name} (checks {ca_m}->{cb_m}, scores={sc_m}, overall={ov_m:+d}); keeping {best_round}."
                    )
                    _prune_round_frames(merge_name, log_fn=log_fn)
                _prune_round_frames(m_wround, log_fn=log_fn)

    log_fn(
        f"=== ARGUS v5.5 COMPLETE: BEST ROUND = {best_round}, VERIFIED SKILLS = {len(library)}, VERIFIED CHECKS = {len(checks)} ==="
    )


if __name__ == "__main__":
    main()
