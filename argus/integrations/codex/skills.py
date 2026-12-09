"""Turn verified Argus skill cards into Codex / Claude Code skills cleanly with zero third-party deps.

Codex and Claude Code load skill folders containing `SKILL.md` (YAML `name` + `description`).
This module installs verified Argus cards under `<skills dir>/argus-<card name>/SKILL.md`,
and optionally installs the `<skills dir>/argus/SKILL.md` workflow runner skill.

Subcommands (standalone or via `argus skills` / `argus-skills`):
    argus skills catalog                                       # inspect bundled verified skill packs
    argus skills install --agent codex                         # install all cards to ~/.codex/skills
    argus skills install --agent claude                        # install all cards to ~/.claude/skills
    argus skills install --cases kitchen_sink,campfire_push    # install selected case packs only
    argus skills install --with-argus                          # also install the `argus` runner skill
    argus skills list [--agent codex|claude] [--dest DIR]      # list Argus-managed skills
    argus skills remove [--agent codex|claude] [--dest DIR]    # safely remove Argus-managed skills

Legacy flag usage (still supported):
    python -m argus.integrations.codex.skills examples/cases/*/skill_library/skills.json
    python -m argus.integrations.codex.skills --list
    python -m argus.integrations.codex.skills --remove
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

PREFIX = "argus-"
MARKER = ".argus_skill.json"   # written next to SKILL.md; marks a folder as owned by Argus
REPO_ROOT = Path(__file__).resolve().parents[3]


def default_dir() -> Path:
    if os.environ.get("ARGUS_CODEX_SKILLS_DIR"):
        return Path(os.environ["ARGUS_CODEX_SKILLS_DIR"]).expanduser()
    return Path(os.environ.get("CODEX_HOME", "~/.codex")).expanduser() / "skills"


def resolve_dest(dest: str | Path | None = None, agent: str = "codex") -> Path:
    """Resolve destination skills folder for Codex, Claude Code, or a custom directory."""
    if dest:
        return Path(dest).expanduser()
    ag = (agent or "codex").strip().lower()
    if ag == "claude":
        return Path("~/.claude/skills").expanduser()
    if ag == "codex":
        return default_dir()
    raise ValueError(f"Unknown agent {agent!r}; use 'codex', 'claude', or pass --dest DIR")


def discover_case_libraries(repo_root: Path | None = None) -> dict[str, Path]:
    """Return {case_name: skills.json} for all bundled cases under examples/cases/."""
    root = Path(repo_root) if repo_root else REPO_ROOT
    cases_dir = root / "examples" / "cases"
    found: dict[str, Path] = {}
    if not cases_dir.is_dir():
        return found
    for case_dir in sorted(cases_dir.iterdir()):
        lib = case_dir / "skill_library" / "skills.json"
        if case_dir.is_dir() and not case_dir.name.startswith("_") and lib.is_file():
            found[case_dir.name] = lib
    return found


def slug(name) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")
    return (s or "card")[:56]


def _one_line(text, limit: int) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _yaml_str(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)   # a JSON string is a valid YAML double-quoted scalar


def card_to_skill_md(card, library_label: str = "") -> str:
    """SKILL.md text for one card. The description says when to use it, which agents match on."""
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
        lines += [
            f"- step {e['step']}: \"{_one_line(e['quotes'][0]['quote'], 240)}\" ({e['quotes'][0].get('url', '')})"
            for e in evid
        ] + [""]
    lines += ["## Provenance", ""]
    lines += [f"- source: {s}" for s in sources] or ["- source: not recorded"]
    if card.get("verified_on"):
        lines.append(f"- verified on round: {card['verified_on']}")
    if library_label:
        lines.append(f"- library: {library_label}")
    return "\n".join(lines).rstrip() + "\n"


def _owned(folder: Path) -> bool:
    return folder.name.startswith(PREFIX) and (folder / MARKER).exists()


def _owned_any(folder: Path) -> bool:
    return (folder.name == "argus" or folder.name.startswith(PREFIX)) and (folder / MARKER).exists()


def export(library, dest=None, library_label: str = "", log=print):
    """Write/refresh one skill folder per card. Returns the list of folders written."""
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
    log(f"Argus skills: {len(written)} card(s) -> {dest}")
    return written


def install_argus_skill(dest: Path, repo_root: Path | None = None, log=print) -> bool:
    """Install the top-level `argus` runner skill into dest/argus/ without overwriting foreign skills."""
    root = Path(repo_root) if repo_root else REPO_ROOT
    tmpl = Path(__file__).resolve().parent / "argus_SKILL.md"
    target = Path(dest).expanduser() / "argus"
    if target.exists() and not (target / MARKER).exists():
        log(f"  skip argus: {target} exists and was not written by Argus")
        return False
    target.mkdir(parents=True, exist_ok=True)
    text = tmpl.read_text().replace("__ARGUS_REPO__", str(root))
    (target / "SKILL.md").write_text(text)
    (target / MARKER).write_text(json.dumps({"library": "argus-runner", "repo": str(root)}, indent=1))
    log(f"Argus runner skill -> {target}")
    return True


def installed(dest=None) -> list[Path]:
    """Return installed Argus-owned card folders (argus-*)."""
    d = Path(dest).expanduser() if dest else default_dir()
    return sorted(p for p in d.glob(PREFIX + "*") if p.is_dir() and _owned(p)) if d.exists() else []


def installed_all(dest=None) -> list[Path]:
    """Return all installed Argus-owned skill folders (argus and argus-*)."""
    d = Path(dest).expanduser() if dest else default_dir()
    if not d.exists():
        return []
    return sorted(p for p in d.iterdir() if p.is_dir() and _owned_any(p))


def remove_all(dest=None, log=print) -> int:
    """Safely remove all Argus-owned skills (both argus-* cards and argus runner skill)."""
    gone = installed_all(dest)
    for p in gone:
        shutil.rmtree(p)
    log(f"removed {len(gone)} argus skill(s)")
    return len(gone)


def maybe_export(library, library_label: str, log=print):
    """Runner hook: export only when ARGUS_CODEX_SKILLS_DIR is set; never let a skills-dir problem stop a run."""
    if not os.environ.get("ARGUS_CODEX_SKILLS_DIR"):
        return []
    try:
        return export(library, None, library_label, log=log)
    except OSError as e:
        log(f"Codex skills export failed ({e}); the run continues")
        return []


def _cmd_catalog(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="argus skills catalog", description="List bundled verified skill packs.")
    ap.add_argument("--json", action="store_true", help="Print JSON catalog")
    args = ap.parse_args(argv)
    libs = discover_case_libraries()
    rows = []
    for case, path in libs.items():
        cards = json.loads(path.read_text())
        rows.append({
            "case": case,
            "count": len(cards),
            "skills": [f"{PREFIX}{slug(c['name'])}" for c in cards if c.get("name")],
            "library": str(path),
        })
    if args.json:
        print(json.dumps(rows, indent=2))
        return 0
    print(f"{'CASE':22s} {'CARDS':>5s}  SKILLS")
    print("-" * 88)
    for r in rows:
        preview = ", ".join(r["skills"][:3]) + (" ..." if len(r["skills"]) > 3 else "")
        print(f"{r['case']:22s} {r['count']:5d}  {preview}")
    print(f"\nTotal: {sum(r['count'] for r in rows)} verified skills across {len(rows)} case packs.")
    print("Install all:      argus skills install --agent codex   (or --agent claude)")
    print("Install subset:   argus skills install --cases kitchen_sink,campfire_push")
    return 0


def _cmd_install(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="argus skills install", description="Install verified Argus skills standalone.")
    ap.add_argument("--cases", default="all", help="all | none | comma-separated case names (default: all)")
    ap.add_argument("--agent", choices=("codex", "claude"), default="codex", help="Target agent skills directory")
    ap.add_argument("--dest", default="", help="Explicit skills directory (overrides --agent)")
    ap.add_argument("--with-argus", action="store_true", help="Also install the `argus` runner skill")
    ap.add_argument("--only-cards", action="store_true", help="Only install skill cards (skip `argus` runner skill)")
    args = ap.parse_args(argv)

    dest = resolve_dest(args.dest or None, agent=args.agent)
    libs = discover_case_libraries()
    cases_arg = (args.cases or "all").strip()
    total = 0

    if cases_arg.lower() != "none":
        if cases_arg.lower() == "all":
            selected = list(libs.items())
        else:
            selected = []
            for name in [x.strip() for x in cases_arg.split(",") if x.strip()]:
                if name not in libs:
                    avail = ", ".join(sorted(libs))
                    print(f"Unknown case {name!r}. Available: {avail}", file=sys.stderr)
                    return 2
                selected.append((name, libs[name]))
        for case, path in selected:
            cards = json.loads(path.read_text())
            total += len(export(cards, dest, case))

    if args.with_argus and not args.only_cards:
        install_argus_skill(dest)

    print(f"done: {total} card skill(s) installed in {dest}. Start a new session to load them.")
    return 0


def _cmd_list(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="argus skills list", description="List installed Argus skills.")
    ap.add_argument("--agent", choices=("codex", "claude"), default="codex", help="Target agent skills directory")
    ap.add_argument("--dest", default="", help="Explicit skills directory (overrides --agent)")
    ap.add_argument("--json", action="store_true", help="Print JSON list")
    args = ap.parse_args(argv)
    dest = resolve_dest(args.dest or None, agent=args.agent)
    rows = []
    for p in installed_all(dest):
        meta = json.loads((p / MARKER).read_text())
        rows.append({"name": p.name, "library": meta.get("library", ""), "path": str(p)})
    if args.json:
        print(json.dumps(rows, indent=2))
        return 0
    if not rows:
        print(f"No Argus-managed skills found in {dest}.")
        return 0
    for r in rows:
        print(f"{r['name']:60s} {r['library']}")
    return 0


def _cmd_remove(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="argus skills remove", description="Remove Argus-managed skills safely.")
    ap.add_argument("--agent", choices=("codex", "claude"), default="codex", help="Target agent skills directory")
    ap.add_argument("--dest", default="", help="Explicit skills directory (overrides --agent)")
    args = ap.parse_args(argv)
    dest = resolve_dest(args.dest or None, agent=args.agent)
    remove_all(dest)
    return 0


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "catalog":
        return _cmd_catalog(args[1:])
    if args and args[0] == "install":
        return _cmd_install(args[1:])
    if args and args[0] == "list":
        return _cmd_list(args[1:])
    if args and args[0] == "remove":
        return _cmd_remove(args[1:])

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("libraries", nargs="*", help="skills.json files (runner format)")
    ap.add_argument("--dest", help="skills dir (default: $ARGUS_CODEX_SKILLS_DIR, else $CODEX_HOME/skills, else ~/.codex/skills)")
    ap.add_argument("--list", action="store_true", help="list installed argus-* skills")
    ap.add_argument("--remove", action="store_true", help="remove every Argus-managed skill")
    a = ap.parse_args(args)
    if a.remove:
        remove_all(a.dest)
        return 0
    if a.list or not a.libraries:
        for p in installed(a.dest):
            meta = json.loads((p / MARKER).read_text())
            print(f"{p.name:60s} {meta.get('library', '')}")
        if not a.libraries:
            return 0
    total = 0
    for lib in a.libraries:
        cards = json.loads(Path(lib).read_text())
        label = Path(lib).resolve().parent.parent.name if Path(lib).parent.name == "skill_library" else str(lib)
        total += len(export(cards, a.dest, label))
    print(f"done: {total} skill(s). Start a new Codex session to load them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
