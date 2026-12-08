"""Skill-card search invocation, markdown formatting, library persistence, and task expansion."""
import importlib
import json
import os
import re

from argus import config
from argus.integrations.codex import skills as codex_skills
from argus.runner import client
from argus.search import agentic_search as AS


def search_mixed_sources_for_failures(
    task_text,
    diag,
    exp_dir,
    round_idx,
    log_fn,
    existing_skill_names=(),
    rejected_cards=(),
    force_mode=None,
):
    """Run mixed-source search over diagnosed failures (veto findings prioritized first)."""
    sdir = os.path.join(exp_dir, f"search_r{round_idx}")
    os.makedirs(sdir, exist_ok=True)
    diagnosed = diag.get("failures", [])
    vetoed = [f for f in diagnosed if f.get("severity") == "veto"]
    rest = [f for f in diagnosed if f.get("severity") != "veto"]
    failures = vetoed + rest[:5] + [f for f in rest[5:] if f.get("id", "").startswith(("blind_", "rubric_substance_"))]
    if not failures:
        return []
    importlib.reload(AS)
    active = client.ACTIVE_BACKEND
    return AS.run_agentic_search(
        task_text=task_text,
        failures=failures,
        search_mode=force_mode or diag.get("search_mode", "method"),
        api_base=active["base"],
        api_key=client.api_key(active),
        model=active["model"],
        max_tokens=active["max_tokens"],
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


def _evidence_md(c):
    """Format per-step verbatim quotes for a skill card."""
    rows = [e for e in c.get("step_evidence", []) if e.get("quotes")]
    if not rows:
        return ""
    lines = [f"- step {e['step']}: \"{e['quotes'][0]['quote'][:220]}\" ({e['quotes'][0]['url']})" for e in rows]
    return "evidence (verbatim, per step):\n" + "\n".join(lines) + "\n"


def format_card_md(c):
    """Render one skill card dictionary as markdown for student briefs or library docs."""
    do_lines = "\n".join(f"- {s}" for s in c["do"]) if isinstance(c["do"], list) else str(c["do"])
    srcs = ", ".join(c.get("sources", []))
    return (
        f"## card: {c['name']}\n"
        f"kind: {c.get('kind', 'experience')}\n"
        f"fixes: {c.get('fixes', '')}\n"
        f"when: {c.get('when', '')}\n"
        f"preserve: {c.get('preserve', 'Preserve working framing, lighting, physics, and assets.')}\n"
        f"do:\n{do_lines}\n"
        f"check: {c.get('check', '')}\n"
        f"sources: {srcs}\n"
        + _evidence_md(c)
    )


def build_round_task_text(task_text, library_cards):
    """Append verified skill cards to a task brief when library_cards is non-empty."""
    if not library_cards:
        return task_text
    cards_md = "\n".join(format_card_md(c) for c in library_cards)
    return (
        task_text
        + "\n\n# Verified Argus Skill Library (learned from mixed external sources & gated by Teacher)\n\n"
        "Check each card's `when:` precondition against your scene's t=0 initial state before applying it. "
        "Respect every `preserve:` rule and run every `check:` on your own scene/frames, reporting measurements in NOTES.md.\n\n"
        + cards_md
    )


def save_library(exp_dir, library, exp_name, log_fn=None, export_codex=True):
    """Persist skills.json + verified_library.md and optionally export Codex skills."""
    lib_dir = os.path.join(exp_dir, "library")
    os.makedirs(lib_dir, exist_ok=True)
    lib_path = os.path.join(lib_dir, "skills.json")
    with open(lib_path, "w") as f:
        json.dump(library, f, indent=2, ensure_ascii=False)
    with open(os.path.join(lib_dir, "verified_library.md"), "w") as f:
        f.write("\n".join(format_card_md(c) for c in library))
    if export_codex:
        codex_skills.maybe_export(library, exp_name, log_fn)


def materialize_task(task_path, exp_dir, workspace=None):
    """Expand ${ARGUS_*} placeholders in task briefs into a concrete file under exp_dir."""
    ws = workspace or str(config.WORKSPACE)
    with open(task_path) as f:
        text = f.read()
    if "${ARGUS_" not in text:
        return task_path
    env = dict(os.environ)
    env.setdefault("ARGUS_ASSETS", os.path.join(ws, "assets_scenes"))
    expanded = re.sub(r"\$\{(ARGUS_[A-Z0-9_]+)\}", lambda m: env.get(m.group(1), m.group(0)), text)
    os.makedirs(exp_dir, exist_ok=True)
    out = os.path.join(exp_dir, "task_" + os.path.basename(task_path))
    with open(out, "w") as f:
        f.write(expanded)
    return out
