"""Standalone fast parallel & persistent-data Blender render orchestrator."""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from argus import config
from argus.renderers.blender import BLENDER_PROFILES


def parse_gpus(gpus_str: str | None) -> list[str]:
    """Parse a comma-separated GPU list, defaulting to ['0']."""
    if not gpus_str:
        return ["0"]
    items = [g.strip() for g in str(gpus_str).split(",") if g.strip()]
    return items or ["0"]


def detect_gpu_vram_gb() -> list[float]:
    """Return total VRAM in GB for visible NVIDIA GPUs via nvidia-smi, or [] when unavailable."""
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    vram = []
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            vram.append(round(float(line) / 1024.0, 2))
        except ValueError:
            pass
    return vram


def resolve_workers(workers_arg, gpus: list[str], profile: str, vram_gb: list[float] | None = None) -> int:
    """Resolve total parallel Blender worker count from user setting, GPU count, VRAM, and profile."""
    if workers_arg is not None and str(workers_arg).strip().lower() not in ("", "auto"):
        n = int(workers_arg)
        return max(1, min(16, n))
    ngpus = max(1, len(gpus))
    if profile == "eevee":
        return min(8, ngpus)
    if vram_gb is None:
        vram_gb = detect_gpu_vram_gb()
    if vram_gb:
        selected = []
        for g in gpus:
            try:
                idx = int(g)
                if 0 <= idx < len(vram_gb):
                    selected.append(vram_gb[idx])
            except ValueError:
                pass
        min_vram = min(selected) if selected else min(vram_gb)
        per_gpu = 2 if min_vram >= 32.0 else 1
    else:
        per_gpu = 1
    return min(8, max(1, ngpus * per_gpu))


def split_frame_ranges(frame_start: int, frame_end: int, num_workers: int, frame_step: int = 1) -> list[list[int]]:
    """Split [frame_start..frame_end] (inclusive) stepping by frame_step into <= num_workers contiguous chunks."""
    step = max(1, int(frame_step))
    frames = list(range(int(frame_start), int(frame_end) + 1, step))
    if not frames:
        return []
    k = max(1, min(int(num_workers), len(frames)))
    base, rem = divmod(len(frames), k)
    chunks = []
    pos = 0
    for i in range(k):
        size = base + (1 if i < rem else 0)
        if size > 0:
            chunks.append(frames[pos : pos + size])
            pos += size
    return chunks


def _probe_blend_frame_range(blender_bin: str, scene_path: str) -> tuple[int, int]:
    """Query frame_start and frame_end from a .blend file."""
    expr = (
        f"import bpy; bpy.ops.wm.open_mainfile(filepath={str(scene_path)!r}); "
        "sc = bpy.context.scene; print(f'ARGUS_FRANGE:{sc.frame_start}:{sc.frame_end}')"
    )
    out = subprocess.check_output(
        [blender_bin, "-b", "--factory-startup", "--python-expr", expr],
        text=True,
        stderr=subprocess.STDOUT,
        timeout=120,
    )
    for line in out.splitlines():
        if line.startswith("ARGUS_FRANGE:"):
            _, a, b = line.strip().split(":", 2)
            return int(a), int(b)
    return 1, 240


def build_worker_script(
    scene_path: str,
    frames_dir: str,
    frames: list[int],
    profile: str,
    samples_override: int | None = None,
    resolution_pct_override: int | None = None,
) -> str:
    """Build a self-contained Blender Python script that configures fast rendering and renders assigned frames."""
    cfg = dict(BLENDER_PROFILES[profile])
    if samples_override is not None:
        if cfg["engine"] == "CYCLES":
            cfg["samples"] = int(samples_override)
        else:
            cfg["taa_render_samples"] = int(samples_override)
    if resolution_pct_override is not None:
        cfg["resolution_percentage"] = int(resolution_pct_override)

    return f"""import os, sys, bpy

bpy.ops.wm.open_mainfile(filepath={os.path.abspath(scene_path)!r})
sc = bpy.context.scene
cfg = {json.dumps(cfg)}
frames = {json.dumps([int(f) for f in frames])}
out_dir = {os.path.abspath(frames_dir)!r}
os.makedirs(out_dir, exist_ok=True)

sc.render.use_persistent_data = bool(cfg.get("use_persistent_data", True))
sc.render.resolution_percentage = int(cfg.get("resolution_percentage", 100))
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGB"
sc.render.image_settings.color_depth = "8"
sc.render.image_settings.compression = int(cfg.get("png_compression", 15))

engine = cfg["engine"]
if engine == "BLENDER_EEVEE_NEXT":
    try:
        sc.render.engine = "BLENDER_EEVEE_NEXT"
    except Exception:
        sc.render.engine = "BLENDER_EEVEE"
    eevee = getattr(sc, "eevee", None)
    if eevee and hasattr(eevee, "taa_render_samples"):
        eevee.taa_render_samples = int(cfg.get("taa_render_samples", 32))
else:
    sc.render.engine = "CYCLES"
    cyc = sc.cycles
    selected_dev = "CPU"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for candidate in ("OPTIX", "CUDA", "METAL", "HIP"):
            try:
                prefs.compute_device_type = candidate
                prefs.get_devices()
                gpus = [d for d in prefs.devices if d.type == candidate]
                if gpus:
                    for d in prefs.devices:
                        d.use = (d.type == candidate)
                    selected_dev = candidate
                    break
            except Exception:
                continue
    except Exception:
        selected_dev = "CPU"

    cyc.device = "CPU" if selected_dev == "CPU" else "GPU"
    cyc.samples = int(cfg.get("samples", 32))
    cyc.use_adaptive_sampling = bool(cfg.get("use_adaptive_sampling", True))
    cyc.adaptive_threshold = float(cfg.get("adaptive_threshold", 0.05))
    cyc.use_denoising = bool(cfg.get("use_denoising", True))
    if selected_dev == "OPTIX":
        try:
            cyc.denoiser = "OPTIX"
        except Exception:
            pass
    if hasattr(cyc, "use_light_tree"):
        cyc.use_light_tree = bool(cfg.get("use_light_tree", True))
    for attr in ("max_bounces", "diffuse_bounces", "glossy_bounces", "transmission_bounces", "volume_bounces", "transparent_max_bounces"):
        if attr in cfg and hasattr(cyc, attr):
            setattr(cyc, attr, int(cfg[attr]))
    if hasattr(cyc, "use_fast_gi"):
        cyc.use_fast_gi = bool(cfg.get("use_fast_gi", False))
        if cyc.use_fast_gi and "ao_bounces_render" in cfg and hasattr(cyc, "ao_bounces_render"):
            cyc.ao_bounces_render = int(cfg["ao_bounces_render"])

for f in frames:
    sc.frame_set(f)
    sc.render.filepath = os.path.join(out_dir, f"{{f:04d}}.png")
    bpy.ops.render.render(write_still=True)
"""


def encode_video(frames_dir: str, video_path: str, frame_start: int = 1, fps: int = 24) -> list[str]:
    """Build the ffmpeg command for encoding rendered PNG frames to MP4."""
    return [
        "ffmpeg",
        "-y",
        "-framerate",
        str(int(fps)),
        "-start_number",
        str(int(frame_start)),
        "-i",
        os.path.join(os.path.abspath(frames_dir), "%04d.png"),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "17",
        "-movflags",
        "+faststart",
        os.path.abspath(video_path),
    ]


def _run_worker(worker_idx: int, gpu: str, blender_bin: str, script_text: str, log_path: Path):
    with tempfile.NamedTemporaryFile("w", suffix=".py", prefix=f"argus_render_w{worker_idx}_", delete=False) as tf:
        tf.write(script_text)
        script_file = tf.name
    env = dict(os.environ)
    env["CUDA_VISIBLE_DEVICES"] = str(gpu)
    cmd = [blender_bin, "-b", "--factory-startup", "--python-exit-code", "1", "-P", script_file]
    try:
        with open(log_path, "w") as lf:
            proc = subprocess.run(cmd, env=env, stdout=lf, stderr=subprocess.STDOUT, text=True)
        return worker_idx, gpu, proc.returncode
    finally:
        try:
            os.remove(script_file)
        except OSError:
            pass


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Fast parallel & persistent-data Blender renderer for Argus.")
    ap.add_argument("scene", help="Path to input .blend file")
    ap.add_argument("--out", default="out/frames", help="Output PNG frames directory (default: out/frames)")
    ap.add_argument("--video", default="", help="Optional output .mp4 path encoded via ffmpeg")
    ap.add_argument(
        "--profile",
        choices=sorted(BLENDER_PROFILES),
        default=os.environ.get("ARGUS_RENDER_PROFILE", "balanced") or "balanced",
        help="Render preset (default: balanced)",
    )
    ap.add_argument("--gpus", default=os.environ.get("CUDA_VISIBLE_DEVICES", "0") or "0", help="Comma-separated GPU IDs")
    ap.add_argument("--workers", default=os.environ.get("ARGUS_RENDER_WORKERS", "auto") or "auto", help="Worker count or 'auto'")
    ap.add_argument("--frame-start", type=int, default=None, help="First frame (default: from scene or 1 in dry-run)")
    ap.add_argument("--frame-end", type=int, default=None, help="Last frame (default: from scene or 240 in dry-run)")
    ap.add_argument("--frame-step", type=int, default=1, help="Frame step (default: 1)")
    ap.add_argument("--fps", type=int, default=24, help="Output video framerate (default: 24)")
    ap.add_argument("--samples", type=int, default=None, help="Override preset sample count")
    ap.add_argument("--resolution-pct", type=int, default=None, help="Override preset resolution percentage")
    ap.add_argument("--blender", default=config.BLENDER, help="Blender executable path")
    ap.add_argument("--dry-run", action="store_true", help="Print resolved plan without launching Blender")
    return ap


def main(argv=None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    gpus = parse_gpus(args.gpus)
    workers = resolve_workers(args.workers, gpus, args.profile)

    if args.dry_run:
        f_start = 1 if args.frame_start is None else args.frame_start
        f_end = 240 if args.frame_end is None else args.frame_end
    else:
        if args.frame_start is None or args.frame_end is None:
            s_start, s_end = _probe_blend_frame_range(args.blender, args.scene)
            f_start = s_start if args.frame_start is None else args.frame_start
            f_end = s_end if args.frame_end is None else args.frame_end
        else:
            f_start, f_end = args.frame_start, args.frame_end

    chunks = split_frame_ranges(f_start, f_end, workers, frame_step=args.frame_step)
    plan = {
        "scene": args.scene,
        "out": args.out,
        "video": args.video or None,
        "profile": args.profile,
        "engine": BLENDER_PROFILES[args.profile]["engine"],
        "gpus": gpus,
        "workers": len(chunks),
        "frame_start": f_start,
        "frame_end": f_end,
        "frame_step": args.frame_step,
        "chunk_ranges": [[c[0], c[-1], len(c)] for c in chunks],
        "blender_cmd": [args.blender, "-b", "--factory-startup", "--python-exit-code", "1", "-P", "<worker_script.py>"],
        "ffmpeg_cmd": encode_video(args.out, args.video, frame_start=f_start, fps=args.fps) if args.video else None,
    }
    if args.dry_run:
        print(json.dumps(plan, indent=2))
        return 0

    if not chunks:
        print("No frames to render.", file=sys.stderr)
        return 1

    os.makedirs(args.out, exist_ok=True)
    log_dir = Path(args.out).resolve().parent / "_render_logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(chunks)) as pool:
        futs = []
        for idx, chunk in enumerate(chunks):
            gpu = gpus[idx % len(gpus)]
            script_txt = build_worker_script(
                args.scene,
                args.out,
                chunk,
                args.profile,
                samples_override=args.samples,
                resolution_pct_override=args.resolution_pct,
            )
            futs.append(pool.submit(_run_worker, idx, gpu, args.blender, script_txt, log_dir / f"worker_{idx}.log"))
        results = [f.result() for f in futs]

    bad = [r for r in results if r[2] != 0]
    if bad:
        for idx, gpu, rc in bad:
            print(f"[blender_render] worker {idx} (GPU {gpu}) failed with exit code {rc}; see {log_dir / f'worker_{idx}.log'}", file=sys.stderr)
        return 1

    if args.video:
        if args.frame_step != 1:
            print("[blender_render] note: frame_step != 1; ffmpeg expects contiguous frame numbering when encoding", file=sys.stderr)
        v_dir = Path(args.video).resolve().parent
        v_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(encode_video(args.out, args.video, frame_start=f_start, fps=args.fps), check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
