"""Base interface for pluggable Argus rendering backends."""
from __future__ import annotations

from pathlib import Path


class BaseRenderer:
    """Contract shared by built-in Blender presets and custom/external renderers."""

    name = "base"
    profile = "default"
    is_blender = False
    scene_ext = ".py"

    def student_prompt_block(self, budget_min: int, target_frames: int) -> str:
        """Return instructions appended to student TASK.md prompts."""
        raise NotImplementedError

    def judge_craft_rule(self) -> str:
        """Return Axis-5 craft evaluation instructions for the teacher diagnosis prompt."""
        raise NotImplementedError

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
        """Return the shell-ready command list that renders scene_path into frames_dir (and optional video_path)."""
        raise NotImplementedError

    def probe_scene(self, round_dir: str):
        """Return scene telemetry dict for non-Blender renderers, or None to defer to .blend probing."""
        return {
            "has_blend": False,
            "render_engine": self.name,
            "render_profile": self.profile,
            "custom_renderer": not self.is_blender,
            "cycles_device": None,
            "cycles_samples": None,
            "use_denoising": None,
            "active_camera_lens_mm": None,
            "view_transform": None,
            "look": None,
            "exposure": None,
            "use_dof": None,
            "fstop": None,
            "use_motion_blur": None,
            "cycles_bounces": {},
            "world_nodes": [],
            "has_volume_shaders": False,
            "mesh_object_count": 0,
            "total_mesh_verts": 0,
            "light_count": 0,
            "fluid_modifiers": [],
            "particle_systems": [],
            "armatures": [],
            "shape_keys": [],
            "dynamic_vert_counts": [],
            "dynamic_z_max": [],
            "round_dir": str(Path(round_dir).resolve()),
        }

    def supports_blender_api_check(self) -> bool:
        """Whether offline Blender 4.5 API verification applies to skill cards."""
        return bool(self.is_blender)

    def env_vars(self) -> dict[str, str]:
        """Environment variables propagated to student subprocesses."""
        return {
            "ARGUS_RENDERER": self.name,
            "ARGUS_RENDER_PROFILE": self.profile,
        }

    def describe(self) -> dict:
        """Return a JSON-serializable summary of this renderer configuration."""
        return {
            "name": self.name,
            "profile": self.profile,
            "is_blender": self.is_blender,
            "scene_ext": self.scene_ext,
        }
