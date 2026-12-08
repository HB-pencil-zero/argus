"""Offline checks for argus.cli (subcommands, doctor, cases, dry-runs, and legacy flags)."""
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
    assert r_help.returncode == 0 and "renderers" in r_help.stdout and "doctor" in r_help.stdout, r_help.stdout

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
