"""Unified NeRFStudio-style command-line interface for Argus."""
from __future__ import annotations

import argparse
import importlib
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from argus import config


def _repo_root() -> Path:
    return config.REPO


def _cmd_init(argv=None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    script = _repo_root() / "scripts" / "setup_workspace.sh"
    return subprocess.run(["bash", str(script), *raw]).returncode


def _cmd_download_assets(argv=None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    script = _repo_root() / "scripts" / "fetch_assets.py"
    return subprocess.run([sys.executable, str(script), *raw]).returncode


def _cmd_renderers(argv=None) -> int:
    from argus import renderers

    ap = argparse.ArgumentParser(prog="argus renderers", description="List built-in renderers and speed profiles.")
    ap.add_argument("--json", action="store_true", help="Print JSON instead of a table")
    args = ap.parse_args(argv)
    rows = renderers.list_renderers()
    if args.json:
        print(json.dumps(rows, indent=2))
        return 0
    print(f"{'SPEC':26s} {'ENGINE':30s} SPEED / NOTES")
    print("-" * 96)
    for r in rows:
        print(f"{r['spec']:26s} {r['engine']:30s} {r['speed']}")
    print()
    print("Examples:")
    print("  argus run --exp my_run --task tasks/vase_shatter.md --renderer blender-eevee")
    print('  argus run --exp my_run --task tasks/vase_shatter.md --renderer custom --render-cmd "python my_render.py --out {frames_dir} --video {video}"')
    print("  argus run --exp my_run --task tasks/vase_shatter.md --renderer my_pkg.render:MyRenderer")
    return 0


def _check_gpu() -> tuple[str, str]:
    smi = shutil.which("nvidia-smi")
    if smi:
        try:
            out = subprocess.check_output(
                [smi, "--query-gpu=name,memory.total", "--format=csv,noheader"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=5,
            ).strip()
            if out:
                lines = [" ".join(ln.split()) for ln in out.splitlines() if ln.strip()]
                return "ok", "; ".join(lines)
        except (OSError, subprocess.SubprocessError):
            pass
    if platform.system() == "Darwin":
        return "info", f"macOS {platform.machine()} (Metal / CPU)"
    return "warn", "no NVIDIA GPU detected via nvidia-smi"


def _cmd_doctor(argv=None) -> int:
    from argus import renderers

    ap = argparse.ArgumentParser(prog="argus doctor", description="Check Python deps, Blender, ffmpeg, GPU, and config.")
    ap.add_argument("--json", action="store_true", help="Print JSON summary")
    args = ap.parse_args(argv)

    checks = []
    py_ok = sys.version_info >= (3, 9)
    checks.append(("python", "ok" if py_ok else "fail", platform.python_version()))

    for mod_name, pkg_name, required in (
        ("numpy", "numpy", True),
        ("cv2", "opencv-python-headless", True),
        ("PIL", "pillow", True),
        ("pypdf", "pypdf", False),
    ):
        try:
            m = importlib.import_module(mod_name)
            ver = getattr(m, "__version__", "installed")
            checks.append((f"dep:{pkg_name}", "ok", str(ver)))
        except ImportError:
            status = "fail" if required else "warn"
            msg = "missing (pip install -r requirements.txt)" if required else "missing (optional for PDF reading: pip install pypdf)"
            checks.append((f"dep:{pkg_name}", status, msg))

    ff = shutil.which("ffmpeg")
    checks.append(("ffmpeg", "ok" if ff else "warn", ff or "not found on PATH"))

    r = renderers.active_renderer()
    bl = shutil.which(config.BLENDER) if os.sep not in str(config.BLENDER) else (str(config.BLENDER) if Path(config.BLENDER).exists() else None)
    if r.is_blender:
        checks.append(("blender", "ok" if bl else "warn", bl or f"{config.BLENDER} not found (needed for live Blender runs)"))
    else:
        checks.append(("blender", "info", bl or "not configured (optional for custom renderer)"))

    gpu_status, gpu_detail = _check_gpu()
    checks.append(("gpu", gpu_status, gpu_detail))

    checks.append(("renderer", "ok", f"{r.name} (profile={r.profile})"))
    checks.append(("workspace", "ok" if config.WORKSPACE.exists() else "info", f"{config.WORKSPACE} ({'exists' if config.WORKSPACE.exists() else 'not initialized yet'})"))

    backends = config.backends()
    ready_names = [k for k, b in backends.items() if k != "astra_sub500" and config.backend_ready(b, backends)[0]]
    checks.append(("relay/backends", "ok" if ready_names else "info", f"live-ready: {', '.join(ready_names)}" if ready_names else "no endpoint/key configured (dry-run mode)"))

    codex_ok = Path(config.CODEX_BIN).exists() or bool(shutil.which("codex"))
    checks.append(("codex_cli", "ok" if codex_ok else "info", str(config.CODEX_BIN) if Path(config.CODEX_BIN).exists() else (shutil.which("codex") or "not installed (optional)")))

    if args.json:
        print(json.dumps([{"check": k, "status": s, "detail": d} for k, s, d in checks], indent=2))
    else:
        print("Argus Environment Doctor")
        print("=" * 72)
        for k, s, d in checks:
            print(f"  [{s.upper():4s}] {k:20s} {d}")
    hard_fail = any(s == "fail" for _, s, _ in checks)
    return 1 if hard_fail else 0


def _first_summary_line(readme: Path) -> str:
    if not readme.is_file():
        return ""
    for line in readme.read_text(errors="ignore").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("!") or s.startswith("["):
            continue
        return s[:96]
    return ""


def _cmd_cases(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="argus cases", description="List packaged example cases and quick commands.")
    ap.add_argument("--json", action="store_true", help="Print JSON list")
    args = ap.parse_args(argv)
    cases_dir = _repo_root() / "examples" / "cases"
    entries = []
    if cases_dir.is_dir():
        for p in sorted(cases_dir.iterdir()):
            if p.is_dir() and not p.name.startswith("_"):
                entries.append({
                    "name": p.name,
                    "summary": _first_summary_line(p / "README.md"),
                    "cmd": f"bash examples/cases/{p.name}/reproduce.sh",
                })
    if args.json:
        print(json.dumps(entries, indent=2))
        return 0
    print(f"{'CASE':22s} {'QUICK DRY-RUN':44s} SUMMARY")
    print("-" * 100)
    for e in entries:
        print(f"{e['name']:22s} {e['cmd']:44s} {e['summary']}")
    return 0


def _cmd_render(argv=None) -> int:
    from argus import renderers

    raw = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--renderer", default=config.RENDERER)
    ap.add_argument("--render-cmd", default=config.RENDER_CMD)
    known, rest = ap.parse_known_args(raw)

    if known.renderer == "custom" or known.render_cmd:
        cr = renderers.get_renderer(spec="custom", render_cmd=known.render_cmd)
        rp = argparse.ArgumentParser(prog="argus render --renderer custom")
        rp.add_argument("scene", nargs="?", default="out/scene.py")
        rp.add_argument("--out", default="out/frames")
        rp.add_argument("--video", default="out/video.mp4")
        rp.add_argument("--gpus", default="0")
        rp.add_argument("--fps", type=int, default=24)
        rp.add_argument("--dry-run", action="store_true")
        ra = rp.parse_args(rest)
        cmd = cr.render_command(ra.scene, ra.out, video_path=ra.video, gpus=ra.gpus, fps=ra.fps)
        if ra.dry_run:
            print(json.dumps({"renderer": "custom", "command": cmd}, indent=2))
            return 0
        return subprocess.run(cmd).returncode

    from argus.renderers import blender_render
    return blender_render.main(rest)


def cmd_run_entry(argv=None) -> int:
    from argus.runner import main as runner_main
    return runner_main.main(list(sys.argv[1:] if argv is None else argv)) or 0


def cmd_render_entry(argv=None) -> int:
    return _cmd_render(argv)


def cmd_doctor_entry(argv=None) -> int:
    return _cmd_doctor(argv)


def cmd_download_assets_entry(argv=None) -> int:
    return _cmd_download_assets(argv)


def _top_help() -> str:
    return """Argus CLI — Self-improving visual agents from verified external knowledge.

Usage:
  argus <command> [options]
  argus --exp <name> --task <task.md> [...]     (shorthand for `argus run ...`)

Commands:
  skills           Browse, install, list, or remove verified skill cards (works standalone, stdlib only)
  init             Initialize a workspace (`workspace/`, `argus.env`, optional Codex CLI & assets)
  download-assets  Download Poly Haven CC0 scene assets (`sink` or `all`)
  run              Run the Argus self-improvement loop (or `--dry-run` / `--rubric-only`)
  render           Render a scene directly with the fast parallel/persistent-data orchestrator
  renderers        List built-in renderers & speed profiles (`blender-balanced`, `fast`, `eevee`, `cinema`, `custom`)
  doctor           Check Python dependencies, Blender, ffmpeg, GPU, workspace, and endpoints
  cases            List packaged example cases and quick reproduction commands

Namespaced shortcuts (installed via `pip install -e .`):
  argus-run / argus-train | argus-render | argus-skills | argus-download-assets | argus-doctor

Examples:
  argus skills catalog
  argus skills install --agent codex
  argus doctor
  argus run --exp demo --task tasks/vase_shatter.md --renderer blender-eevee --dry-run
  argus render out/scene.blend --out out/frames --video out/video.mp4 --profile fast --dry-run
"""


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help"):
        print(_top_help().rstrip())
        return 0

    cmd, rest = args[0], args[1:]
    if cmd == "init":
        return _cmd_init(rest)
    if cmd == "download-assets":
        return _cmd_download_assets(rest)
    if cmd == "run":
        return cmd_run_entry(rest)
    if cmd == "render":
        return _cmd_render(rest)
    if cmd == "renderers":
        return _cmd_renderers(rest)
    if cmd == "doctor":
        return _cmd_doctor(rest)
    if cmd == "cases":
        return _cmd_cases(rest)
    if cmd == "skills":
        from argus.integrations.codex import skills
        return skills.main(rest) or 0
    if cmd.startswith("-"):
        return cmd_run_entry(args)

    print(f"Unknown command: {cmd}\n\n" + _top_help().rstrip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
