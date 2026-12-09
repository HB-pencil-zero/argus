"""Built-in Blender renderer presets (fast balanced Cycles by default, EEVEE Next, fast, cinema)."""
from __future__ import annotations

import shlex

from argus import config
from argus.renderers.base import BaseRenderer

BLENDER_PROFILES = {
    "balanced": {
        "engine": "CYCLES",
        "samples": 32,
        "use_adaptive_sampling": True,
        "adaptive_threshold": 0.05,
        "use_denoising": True,
        "use_persistent_data": True,
        "use_light_tree": True,
        "max_bounces": 8,
        "diffuse_bounces": 4,
        "glossy_bounces": 4,
        "transmission_bounces": 8,
        "volume_bounces": 2,
        "transparent_max_bounces": 24,
        "resolution_percentage": 100,
        "frame_step": 1,
        "png_compression": 15,
        "use_fast_gi": False,
        "speed_note": "~2-3x faster than cinema; persistent BVH/textures + adaptive 32 samples + Light Tree",
    },
    "fast": {
        "engine": "CYCLES",
        "samples": 16,
        "use_adaptive_sampling": True,
        "adaptive_threshold": 0.10,
        "use_denoising": True,
        "use_persistent_data": True,
        "use_light_tree": True,
        "max_bounces": 6,
        "diffuse_bounces": 2,
        "glossy_bounces": 3,
        "transmission_bounces": 6,
        "volume_bounces": 1,
        "transparent_max_bounces": 16,
        "resolution_percentage": 75,
        "frame_step": 1,
        "png_compression": 15,
        "use_fast_gi": True,
        "ao_bounces_render": 2,
        "speed_note": "~4-6x faster than cinema; 75% scale + 16 adaptive samples + Fast GI",
    },
    "eevee": {
        "engine": "BLENDER_EEVEE_NEXT",
        "taa_render_samples": 32,
        "use_persistent_data": True,
        "resolution_percentage": 100,
        "frame_step": 1,
        "png_compression": 15,
        "speed_note": "~8-15x faster than cinema; real-time EEVEE Next rasterization",
    },
    "cinema": {
        "engine": "CYCLES",
        "samples": 64,
        "use_adaptive_sampling": True,
        "adaptive_threshold": 0.02,
        "use_denoising": True,
        "use_persistent_data": True,
        "use_light_tree": True,
        "max_bounces": 12,
        "diffuse_bounces": 4,
        "glossy_bounces": 6,
        "transmission_bounces": 8,
        "volume_bounces": 2,
        "transparent_max_bounces": 32,
        "resolution_percentage": 100,
        "frame_step": 1,
        "png_compression": 15,
        "use_fast_gi": False,
        "speed_note": "1x (reference); full 64-sample Cycles quality matching paper figures",
    },
}


class BlenderRenderer(BaseRenderer):
    """Blender 4.5 renderer backed by argus.renderers.blender_render parallel orchestrator."""

    name = "blender"
    is_blender = True
    scene_ext = ".blend"

    def __init__(self, profile: str = "balanced", workers: str = "auto"):
        prof = (profile or "balanced").strip().lower()
        if prof not in BLENDER_PROFILES:
            raise ValueError(f"Unknown Blender render profile {profile!r}; expected one of {sorted(BLENDER_PROFILES)}")
        self.profile = prof
        self.workers = str(workers or "auto")
        self.settings = dict(BLENDER_PROFILES[prof])

    def student_prompt_block(self, budget_min: int, target_frames: int) -> str:
        py_bin = shlex.quote(str(config.PYTHON))
        cmd = (
            f"{py_bin} -m argus.renderers.blender_render out/scene.blend "
            f"--out out/frames --video out/video.mp4 --profile {self.profile} "
            f"--gpus ${{CUDA_VISIBLE_DEVICES:-0}} --workers {self.workers}"
        )
        if self.profile == "eevee":
            engine_line = (
                "Active render profile: `eevee` (Blender EEVEE Next real-time GPU rasterization, "
                "32 TAA samples, persistent scene data, fast low-compression PNG output)."
            )
        elif self.profile == "fast":
            engine_line = (
                "Active render profile: `fast` (Cycles GPU auto-selected OPTIX/CUDA/METAL/HIP with denoising, "
                "16 adaptive samples, Fast GI bounce approximation, 75% preview resolution, persistent scene data)."
            )
        elif self.profile == "cinema":
            engine_line = (
                "Active render profile: `cinema` (Cycles GPU auto-selected OPTIX/CUDA/METAL/HIP with denoising, "
                "64 adaptive samples, full ray bounces up to 32 transparent bounces, persistent scene data)."
            )
        else:
            engine_line = (
                "Active render profile: `balanced` (Cycles GPU auto-selected OPTIX/CUDA/METAL/HIP with denoising, "
                "32 adaptive samples, Light Tree, persistent scene data, fast PNG compression)."
            )

        return (
            f"FAST PARALLEL DELIVERY (~{budget_min}m total round budget, {target_frames} target frames):\n"
            f"- {engine_line}\n"
            f"- Build and save `out/scene.blend`, render 3-4 diagnostic keyframes into `out/preview/` via `make_scene.py`, "
            f"run `{py_bin} lookdev_inspect.py out/preview --out out/preview`, and inspect them.\n"
            f"- For final full-sequence rendering, DO NOT write a slow single-process frame loop! Call the built-in parallel "
            f"persistent-data renderer directly on `out/scene.blend`:\n"
            f"    {cmd}\n"
            f"  It automatically splits frames across available GPUs/workers with `use_persistent_data=True`, applies the "
            f"`{self.profile}` preset, and encodes `out/video.mp4`."
        )

    def judge_craft_rule(self) -> str:
        if self.profile == "eevee":
            return (
                "5. Render Craft & Delivery Hygiene: Blender EEVEE Next real-time GPU delivery with clean lighting, "
                "soft shadows, accurate reflections/transparency, full frame count, and all verified checks passing "
                "(do NOT penalize for not using Cycles path-tracing)."
            )
        if self.profile == "fast":
            return (
                "5. Render Craft & Delivery Hygiene: Fast Cycles GPU preview mode (>=16 adaptive samples + denoising, "
                "persistent scene data), clean legible lighting/materials, full frame count, and all verified checks passing."
            )
        if self.profile == "cinema":
            return (
                "5. Render Craft & Delivery Hygiene: Cycles GPU (`>=48-64` samples + denoising), sufficient ray bounces "
                "(glossy/transmission/volume/transparent), full frame count, and all verified checks passing."
            )
        return (
            "5. Render Craft & Delivery Hygiene: Cycles GPU (`>=24-32` adaptive samples + denoising, persistent data), "
            "sufficient ray bounces (glossy/transmission/volume/transparent), full frame count, and all verified checks passing."
        )

    def render_command(
        self,
        scene_path,
        frames_dir,
        video_path=None,
        gpus="0",
        workers=None,
        frame_start=None,
        frame_end=None,
        frame_step=1,
        fps=24,
    ) -> list[str]:
        cmd = [
            str(config.PYTHON),
            "-m",
            "argus.renderers.blender_render",
            str(scene_path),
            "--out",
            str(frames_dir),
            "--profile",
            self.profile,
            "--gpus",
            str(gpus),
            "--workers",
            str(workers or self.workers),
            "--frame-step",
            str(frame_step),
            "--fps",
            str(fps),
        ]
        if video_path:
            cmd += ["--video", str(video_path)]
        if frame_start is not None:
            cmd += ["--frame-start", str(frame_start)]
        if frame_end is not None:
            cmd += ["--frame-end", str(frame_end)]
        return cmd

    def probe_scene(self, round_dir: str):
        # Return None so evidence.inspect_round_telemetry uses _probe_blend on out/*.blend.
        return None

    def env_vars(self) -> dict[str, str]:
        return {
            "ARGUS_RENDERER": "blender",
            "ARGUS_RENDER_PROFILE": self.profile,
            "ARGUS_RENDER_WORKERS": self.workers,
        }

    def describe(self) -> dict:
        return {
            **super().describe(),
            "workers": self.workers,
            "engine": self.settings["engine"],
            "speed_note": self.settings["speed_note"],
        }
