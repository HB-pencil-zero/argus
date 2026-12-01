"""Turn verified Argus skill cards into Codex skills, so any Codex session picks them up automatically.

Codex loads every folder under its skills directory (`$CODEX_HOME/skills`, default `~/.codex/skills`) that holds a
`SKILL.md` with a `name` and a `description`. When a task matches the description, Codex reads the card and follows it.
This module writes one such folder per card:

    <skills dir>/argus-<card name>/SKILL.md

    python -m argus.integrations.codex.skills examples/cases/*/skill_library/skills.json     # export libraries
    python -m argus.integrations.codex.skills --list                                          # what is installed
    python -m argus.integrations.codex.skills --remove                                        # delete every argus-* skill
    python -m argus.integrations.codex.skills LIB.json --dest DIR                             # another skills dir

The runner calls `export()` after every library update when ARGUS_CODEX_SKILLS_DIR is set (scripts/setup_workspace.sh
sets it), so a card appears in Codex as soon as the teacher has verified it. Only folders named `argus-*` that carry
the marker file are ever overwritten or removed; other skills are left alone. The Codex students inside an Argus run
use their own CODEX_HOME under the workspace, so exported skills never leak into an experiment.
"""
import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

PREFIX = "argus-"
MARKER = ".argus_skill.json"   # written next to SKILL.md; marks a folder as owned by this exporter


def default_dir():
    if os.environ.get("ARGUS_CODEX_SKILLS_DIR"):
        return Path(os.environ["ARGUS_CODEX_SKILLS_DIR"]).expanduser()
    return Path(os.environ.get("CODEX_HOME", "~/.codex")).expanduser() / "skills"


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")
    return (s or "card")[:56]


def _one_line(text, limit):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _yaml_str(text):
    return json.dumps(text, ensure_ascii=False)   # a JSON string is a valid YAML double-quoted scalar


def card_to_skill_md(card, library_label=""):
    """SKILL.md text for one card. The description says when to use it, which is what Codex matches on."""
    when = _one_line(card.get("when", ""), 300)
    fixes = re.sub(r"^\s*T\d+\s*[-:]\s*", "", _one_line(card.get("fixes", ""), 300))
    desc = _one_line(f"Use for {when}. Fixes: {fixes}. Verified by the Argus teacher on a rendered result.", 900)
    do = card.get("do", [])
    steps = "\n".join(f"{i}. {s}" for i, s in enumerate(do, 1)) if isinstance(do, list) else str(do)
    sources = card.get("sources", []) or []
    evid = [e for e in card.get("step_evidence", []) if e.get("quotes")]
    lines = [
        "---",
        f"name: {PREFIX}{slug(card['name'])}",
        f"description: {_yaml_str(desc)}",
        "---",
        "",
        f"# {card['name']}",
        "",
        f"A verified Argus skill card ({card.get('kind', 'experience')}). "
        "The Argus teacher kept it only after a round that used it scored better on the task's checks than the same "
        "round without it.",
        "",
        f"**When:** {card.get('when', '')}",
        "",
        f"**Fixes:** {card.get('fixes', '')}",
        "",
        "## Steps",
        "",
        steps,
        "",
        "## How to check it worked",
        "",
        str(card.get("check", "")),
        "",
    ]
    if card.get("preserve"):
        lines += [f"**Keep:** {card['preserve']}", ""]
    if card.get("api_issues"):
        lines += ["## Known API pitfalls", ""] + [f"- {x}" for x in card["api_issues"]] + [""]
    if evid:
        lines += ["## Evidence (verbatim quotes behind the steps)", ""]
        lines += [f"- step {e['step']}: \"{_one_line(e['quotes'][0]['quote'], 240)}\" ({e['quotes'][0].get('url', '')})"
                  for e in evid] + [""]
    lines += ["## Provenance", ""]
    lines += [f"- source: {s}" for s in sources] or ["- source: not recorded"]
    if card.get("verified_on"):
        lines.append(f"- verified on round: {card['verified_on']}")
    if library_label:
        lines.append(f"- library: {library_label}")
    return "\n".join(lines).rstrip() + "\n"


def _owned(folder):
    return folder.name.startswith(PREFIX) and (folder / MARKER).exists()


def export(library, dest=None, library_label="", log=print):
    """Write/refresh one Codex skill per card. Returns the list of folders written."""
    dest = Path(dest).expanduser() if dest else default_dir()
    dest.mkdir(parents=True, exist_ok=True)
    log = log or (lambda m: None)
    written = []
    for card in library:
        if not card.get("name") or not card.get("do"):
            continue
        folder = dest / f"{PREFIX}{slug(card['name'])}"
        if folder.exists() and not _owned(folder):
            log(f"  skip {folder.name}: a skill with this name exists and was not written by Argus")
            continue
        folder.mkdir(exist_ok=True)
        (folder / "SKILL.md").write_text(card_to_skill_md(card, library_label))
        (folder / MARKER).write_text(json.dumps({"library": library_label, "card": card}, indent=1, ensure_ascii=False))
        written.append(folder)
    log(f"Codex skills: {len(written)} card(s) -> {dest}")
    return written


def installed(dest=None):
    dest = Path(dest).expanduser() if dest else default_dir()
    return sorted(p for p in dest.glob(PREFIX + "*") if p.is_dir() and _owned(p)) if dest.exists() else []


def maybe_export(library, library_label, log=print):
    """Runner hook: export only when ARGUS_CODEX_SKILLS_DIR is set; never let a skills-dir problem stop a run."""
    if not os.environ.get("ARGUS_CODEX_SKILLS_DIR"):
        return []
    try:
        return export(library, None, library_label, log=log)
    except OSError as e:
        log(f"Codex skills export failed ({e}); the run continues")
        return []


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("libraries", nargs="*", help="skills.json files (runner format)")
    ap.add_argument("--dest", help="skills dir (default: $ARGUS_CODEX_SKILLS_DIR, else $CODEX_HOME/skills, else ~/.codex/skills)")
    ap.add_argument("--list", action="store_true", help="list installed argus-* skills")
    ap.add_argument("--remove", action="store_true", help="remove every argus-* skill written by this exporter")
    a = ap.parse_args(argv)
    if a.remove:
        gone = installed(a.dest)
        for p in gone:
            shutil.rmtree(p)
        print(f"removed {len(gone)} argus skill(s)")
        return 0
    if a.list or not a.libraries:
        for p in installed(a.dest):
            meta = json.loads((p / MARKER).read_text())
            print(f"{p.name:60s} {meta.get('library', '')}")
        if not a.libraries:
            return 0
    total = 0
    for lib in a.libraries:
        cards = json.load(open(lib))
        label = Path(lib).resolve().parent.parent.name if Path(lib).parent.name == "skill_library" else str(lib)
        total += len(export(cards, a.dest, label))
    print(f"done: {total} skill(s). Start a new Codex session to load them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
