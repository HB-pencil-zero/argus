"""Offline checks for argus.cli (subcommands, skills installer, doctor, cases, dry-runs, and stdlib check)."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _run_cli(args, env=None):
    merged = dict(os.environ, PYTHONPATH=str(ROOT))
    if env:
        merged.update(env)
    return subprocess.run(
        [sys.executable, "-m", "argus", *args],
        cwd=str(ROOT),
        env=merged,
        capture_output=True,
        text=True,
        check=False,
    )


def main():
    r_help = _run_cli(["--help"])
    assert r_help.returncode == 0 and "skills" in r_help.stdout and "init" in r_help.stdout and "download-assets" in r_help.stdout, r_help.stdout

    # Pure-stdlib check for CLI + standalone skills module (must not import numpy/cv2/PIL)
    r_stdlib = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, argus.cli, argus.integrations.codex.skills; "
            "bad = [m for m in ('numpy', 'cv2', 'PIL') if m in sys.modules]; "
            "assert not bad, bad",
        ],
        cwd=str(ROOT),
        env=dict(os.environ, PYTHONPATH=str(ROOT)),
        capture_output=True,
        text=True,
        check=False,
    )
    assert r_stdlib.returncode == 0, r_stdlib.stderr

    r_init_h = _run_cli(["init", "--help"])
    assert r_init_h.returncode == 0 and "--workspace" in r_init_h.stdout, r_init_h.stdout

    r_dl_h = _run_cli(["download-assets", "--help"])
    assert r_dl_h.returncode == 0, r_dl_h.stdout

    r_cat = _run_cli(["skills", "catalog", "--json"])
    assert r_cat.returncode == 0, r_cat.stderr
    cat_rows = json.loads(r_cat.stdout)
    assert any(row["case"] == "kitchen_sink" and row["count"] >= 4 for row in cat_rows)

    with tempfile.TemporaryDirectory() as skill_dir:
        sd = Path(skill_dir)
        (sd / "my-foreign-skill").mkdir()
        (sd / "my-foreign-skill" / "SKILL.md").write_text("keep me")

        r_inst = _run_cli(["skills", "install", "--cases", "kitchen_sink", "--dest", skill_dir, "--with-argus"])
        assert r_inst.returncode == 0, r_inst.stderr
        assert (sd / "argus" / "SKILL.md").is_file()

        r_list = _run_cli(["skills", "list", "--dest", skill_dir, "--json"])
        assert r_list.returncode == 0, r_list.stderr
        listed = [x["name"] for x in json.loads(r_list.stdout)]
        assert "argus" in listed and any(name.startswith("argus-") for name in listed)

        r_rem = _run_cli(["skills", "remove", "--dest", skill_dir])
        assert r_rem.returncode == 0, r_rem.stderr
        assert not (sd / "argus").exists()
        assert (sd / "my-foreign-skill" / "SKILL.md").read_text() == "keep me"

    r_rend = _run_cli(["renderers", "--json"])
    assert r_rend.returncode == 0, r_rend.stderr
    specs = [x["spec"] for x in json.loads(r_rend.stdout)]
    assert any("blender-balanced" in s for s in specs) and any("blender-eevee" in s for s in specs) and "custom" in specs

    r_cases = _run_cli(["cases", "--json"])
    assert r_cases.returncode == 0, r_cases.stderr
    cases = [x["name"] for x in json.loads(r_cases.stdout)]
    assert "vase_shatter" in cases and "campfire_push" in cases

    with tempfile.TemporaryDirectory() as td:
        env = {"ARGUS_WORKSPACE": td, "ARGUS_RELAY_BASE": ""}

        r_doc = _run_cli(["doctor", "--json"], env=env)
        assert r_doc.returncode == 0, r_doc.stderr
        doc_rows = {x["check"]: x["status"] for x in json.loads(r_doc.stdout)}
        assert doc_rows["python"] == "ok" and doc_rows["renderer"] == "ok"

        r_ren_dry = _run_cli(["render", "out/scene.blend", "--profile", "eevee", "--dry-run"], env=env)
        assert r_ren_dry.returncode == 0 and '"engine": "BLENDER_EEVEE_NEXT"' in r_ren_dry.stdout, r_ren_dry.stdout

        r_eevee = _run_cli(["run", "--exp", "cli_eevee", "--task", "tasks/vase_shatter.md", "--renderer", "blender-eevee", "--dry-run"], env=env)
        assert r_eevee.returncode == 0 and "profile=eevee" in r_eevee.stdout and "DRY RUN COMPLETE" in r_eevee.stdout, r_eevee.stdout

        r_cust = _run_cli(
            ["run", "--exp", "cli_custom", "--task", "tasks/vase_shatter.md", "--renderer", "custom", "--render-cmd", "echo {frames_dir}", "--dry-run"],
            env=env,
        )
        assert r_cust.returncode == 0 and "offline Blender 4.5 API check skipped" in r_cust.stdout, r_cust.stdout

        # Backward-compatible top-level flags (without `run` subcommand)
        r_legacy = _run_cli(["--exp", "cli_legacy", "--task", "tasks/vase_shatter.md", "--dry-run"], env=env)
        assert r_legacy.returncode == 0 and "DRY RUN COMPLETE" in r_legacy.stdout, r_legacy.stdout

    print("cli_check: OK")


if __name__ == "__main__":
    main()
