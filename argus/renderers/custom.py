"""Custom / external renderer plugin for non-Blender 3D engines and user-supplied pipelines."""
from __future__ import annotations

import json
import os
import shlex
import subprocess

from argus import config
from argus.renderers.base import BaseRenderer


class _SafeDict(dict):
    def __missing__(self, key):
        return ""


class CustomRenderer(BaseRenderer):
    """Wrap any user-provided render CLI command or custom pipeline into the Argus loop."""

    name = "custom"
    profile = "custom"
    is_blender = False

    def __init__(
        self,
        render_cmd: str = "",
        instructions: str = "",
        scene_ext: str = ".py",
        probe_cmd: str = "",
    ):
        self.render_cmd = (render_cmd or config.RENDER_CMD or "").strip()
        self.instructions = (instructions or config.RENDER_INSTRUCTIONS or "").strip()
        self.scene_ext = scene_ext or ".py"
        self.probe_cmd = (probe_cmd or "").strip()

    def student_prompt_block(self, budget_min: int, target_frames: int) -> str:
        cmd_hint = self.render_cmd or "python make_scene.py --out out/frames --video out/video.mp4"
        extra = f"\n- Extra renderer instructions: {self.instructions}" if self.instructions else ""
        return (
            f"CUSTOM RENDERER DELIVERY (~{budget_min}m round budget, {target_frames} target frames):\n"
            f"- Build the 3D/physics scene and render ALL {target_frames} frames (`out/frames/0001.png` ... "
            f"`out/frames/{target_frames:04d}.png`) plus `out/video.mp4` using the configured custom renderer.\n"
            f"- Render command template: `{cmd_hint}`\n"
            f"- Do NOT assume Blender or Cycles is required; ensure clean frames, physically plausible motion, "
            f"and complete `NOTES.md`.{extra}"
        )

    def judge_craft_rule(self) -> str:
        return (
            "5. Render Craft & Delivery Hygiene: Clean custom-renderer delivery with full frame count, crisp lighting "
            "and shading, clean surface/material boundaries, anti-aliased silhouettes without rendering glitches, "
            "smooth temporal continuity, and all verified checks passing."
        )

    def render_command(
        self,
        scene_path,
        frames_dir,
        video_path=None,
        gpus="0",
        workers="auto",
        frame_start=None,
        frame_end=None,
        frame_step=1,
        fps=24,
    ) -> list[str]:
        tmpl = self.render_cmd or "echo 'ARGUS_RENDER_CMD not configured' && exit 2"
        frames_count = ""
        if frame_start is not None and frame_end is not None:
            frames_count = str(max(0, int(frame_end) - int(frame_start) + 1))
        gpu_first = (str(gpus).split(",")[0] if gpus else "0").strip() or "0"
        round_dir = os.path.dirname(os.path.dirname(os.path.abspath(str(frames_dir))))
        values = _SafeDict(
            round_dir=round_dir,
            scene=str(scene_path),
            frames_dir=str(frames_dir),
            video=str(video_path or ""),
            gpu=gpu_first,
            gpus=str(gpus),
            workers=str(workers),
            fps=str(fps),
            frames=frames_count,
            profile=self.profile,
            python=str(config.PYTHON),
        )
        formatted = tmpl.format_map(values)
        return ["bash", "-lc", formatted]

    def probe_scene(self, round_dir: str) -> dict:
        base = super().probe_scene(round_dir)
        if not self.probe_cmd:
            return base
        cmd = self.probe_cmd.format_map(_SafeDict(round_dir=os.path.abspath(round_dir), python=str(config.PYTHON)))
        try:
            res = subprocess.run(["bash", "-lc", cmd], capture_output=True, text=True, timeout=60)
            if res.returncode == 0 and res.stdout.strip():
                parsed = json.loads(res.stdout.strip().splitlines()[-1])
                if isinstance(parsed, dict):
                    base.update(parsed)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        return base

    def env_vars(self) -> dict[str, str]:
        env = {
            "ARGUS_RENDERER": "custom",
            "ARGUS_RENDER_PROFILE": self.profile,
        }
        if self.render_cmd:
            env["ARGUS_RENDER_CMD"] = self.render_cmd
        if self.instructions:
            env["ARGUS_RENDER_INSTRUCTIONS"] = self.instructions
        return env

    def describe(self) -> dict:
        return {
            **super().describe(),
            "render_cmd": self.render_cmd or "(unset)",
            "instructions": self.instructions or None,
        }
