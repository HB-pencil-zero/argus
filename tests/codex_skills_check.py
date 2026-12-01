"""Offline check of argus/integrations/codex/skills.py (free, no GPU):  python tests/codex_skills_check.py
Exports the kitchen-sink cards to a temp skills dir, checks the SKILL.md frontmatter Codex needs, that a foreign skill
with the same name is never overwritten, that the runner hook only runs when ARGUS_CODEX_SKILLS_DIR is set, and --remove.
"""
import json, os, sys, tempfile
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from argus.integrations.codex import skills as CS

lib = json.load(open(Path(__file__).resolve().parent.parent / "examples/cases/kitchen_sink/skill_library/skills.json"))
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    (d / "argus-render-while-baking").mkdir()                     # a skill the user wrote, same name
    (d / "argus-render-while-baking" / "SKILL.md").write_text("mine")
    out = CS.export(lib, d, "kitchen_sink", log=None)
    assert len(out) == 4, out                                      # 5 cards, the foreign one skipped
    assert (d / "argus-render-while-baking" / "SKILL.md").read_text() == "mine"
    for p in out:
        head = (p / "SKILL.md").read_text().split("---")[1]
        assert f"name: {p.name}" in head and "description: \"Use for " in head, head
        assert len(p.name) <= 64
    os.environ.pop("ARGUS_CODEX_SKILLS_DIR", None)
    assert CS.maybe_export(lib, "x", log=lambda m: None) == []    # hook is off without the env var
    os.environ["ARGUS_CODEX_SKILLS_DIR"] = str(d / "auto")
    assert len(CS.maybe_export(lib, "x", log=lambda m: None)) == 5
    assert len(CS.installed(d)) == 4
    CS.main(["--remove", "--dest", str(d)])
    assert CS.installed(d) == [] and (d / "argus-render-while-baking").exists()
print("codex_skills: OK")
