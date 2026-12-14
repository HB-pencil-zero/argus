"""Load, render and persist the skills used by an experiment."""

import json
from pathlib import Path

from argus.integrations.codex import skills as codex_skills


def format_card_md(c):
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
        f"sources: {srcs}\n" + _evidence_md(c)
    )


def _evidence_md(c):
    """show the student which step is backed by which verbatim quote; '[starting guess]' steps have none."""
    rows = [e for e in c.get("step_evidence", []) if e.get("quotes")]
    if not rows:
        return ""
    lines = [f'- step {e["step"]}: "{e["quotes"][0]["quote"][:220]}" ({e["quotes"][0]["url"]})' for e in rows]
    return "evidence (verbatim, per step):\n" + "\n".join(lines) + "\n"


def student_brief(task_text, library_cards):
    if library_cards:
        cards_md = "\n".join(format_card_md(c) for c in library_cards)
        task_text += (
            "\n\n# Verified Argus v5 Skill Library (learned from mixed external sources & gated by Teacher)\n\n"
            "Check each card's `when:` precondition against your scene's t=0 initial state before applying it. "
            "Respect every `preserve:` rule and run every `check:` on your own scene/frames, reporting measurements in NOTES.md.\n\n"
            + cards_md
        )
    return task_text


def load_library(exp_dir, seed_path, seed_mode):
    """Resume a nonempty library first. Gate seeds must pass before they can be saved."""
    path = Path(exp_dir) / "library" / "skills.json"
    library = json.loads(path.read_text()) if path.exists() else []
    if library or not seed_path:
        return library, []
    seeds = json.loads(Path(seed_path).read_text())
    return ([] if seed_mode == "gate" else list(seeds)), seeds


def save_library(exp_dir, library, experiment, log_fn):
    folder = Path(exp_dir) / "library"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "skills.json").write_text(json.dumps(library, indent=2, ensure_ascii=False))
    (folder / "verified_library.md").write_text("\n".join(format_card_md(c) for c in library))
    codex_skills.maybe_export(library, experiment, log_fn)
