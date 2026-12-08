"""Offline checks for argus.renderers (built-in presets, custom commands, plugin loading, blender_render helpers)."""
import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from argus import renderers
from argus.renderers import blender_render
from argus.renderers.base import BaseRenderer
from argus.runner import evidence


def test_builtin_renderers():
    r_def = renderers.get_renderer("blender")
    assert r_def.is_blender and r_def.profile == "balanced" and r_def.supports_blender_api_check()
    assert "blender_render" in r_def.student_prompt_block(45, 240)

    for prof in ("fast", "balanced", "eevee", "cinema"):
        r = renderers.get_renderer(f"blender-{prof}")
        assert r.is_blender and r.profile == prof
        cmd = r.render_command("out/scene.blend", "out/frames", video_path="out/video.mp4", gpus="0,1")
        assert "argus.renderers.blender_render" in cmd and "--profile" in cmd and prof in cmd
        rule = r.judge_craft_rule()
        assert "Render Craft & Delivery Hygiene" in rule
        if prof == "eevee":
            assert "EEVEE Next" in rule

    rc = renderers.get_renderer("custom", render_cmd="python my_render.py --out {frames_dir} --gpu {gpu}")
    assert not rc.is_blender and not rc.supports_blender_api_check()
    cmd = rc.render_command("out/scene.py", "/tmp/frames", video_path="/tmp/v.mp4", gpus="2,3", frame_start=1, frame_end=240)
    assert cmd[:2] == ["bash", "-lc"] and "/tmp/frames" in cmd[2] and "--gpu 2" in cmd[2]
    assert "custom" in rc.judge_craft_rule().lower()
    assert "Cycles" not in rc.judge_craft_rule()

    with tempfile.TemporaryDirectory() as td:
        probe = rc.probe_scene(td)
        assert probe["has_blend"] is False and probe["custom_renderer"] is True and probe["render_engine"] == "custom"
        fall = evidence.measure_fall("a vase falls and shatters", td)
        assert fall["skipped"] is True and "no .blend" in fall["summary"]


def test_plugin_loader():
    with tempfile.TemporaryDirectory() as td:
        mod_file = Path(td) / "dummy_plugin_mod.py"
        mod_file.write_text(
            "from argus.renderers.base import BaseRenderer\n"
            "class DummyRenderer(BaseRenderer):\n"
            "    name = 'dummy'\n"
            "    profile = 'turbo'\n"
            "    is_blender = False\n"
            "    scene_ext = '.json'\n"
            "    def student_prompt_block(self, budget_min, target_frames):\n"
            "        return f'render {target_frames} in {budget_min}m'\n"
            "    def judge_craft_rule(self):\n"
            "        return '5. Render Craft & Delivery Hygiene: dummy ok'\n"
            "    def render_command(self, scene_path, frames_dir, **kw):\n"
            "        return ['echo', str(scene_path), str(frames_dir)]\n"
        )
        sys.path.insert(0, td)
        try:
            r = renderers.get_renderer("dummy_plugin_mod:DummyRenderer")
            assert isinstance(r, BaseRenderer) and r.name == "dummy" and r.scene_ext == ".json"
            assert not r.supports_blender_api_check()
            assert r.render_command("s.json", "f")[0] == "echo"
        finally:
            sys.path.remove(td)


def test_blender_render_helpers():
    assert blender_render.parse_gpus(None) == ["0"]
    assert blender_render.parse_gpus("0, 1") == ["0", "1"]

    assert blender_render.resolve_workers("auto", ["0"], "eevee", vram_gb=[96.0]) == 1
    assert blender_render.resolve_workers("auto", ["0"], "balanced", vram_gb=[24.0]) == 1
    assert blender_render.resolve_workers("auto", ["0"], "balanced", vram_gb=[96.0]) == 2
    assert blender_render.resolve_workers("auto", ["0", "1"], "fast", vram_gb=[48.0, 48.0]) == 4
    assert blender_render.resolve_workers("6", ["0"], "balanced", vram_gb=[24.0]) == 6

    chunks = blender_render.split_frame_ranges(1, 240, 4)
    assert len(chunks) == 4 and sum(len(c) for c in chunks) == 240
    assert chunks[0][0] == 1 and chunks[-1][-1] == 240

    stepped = blender_render.split_frame_ranges(1, 10, 3, frame_step=2)
    flat = [x for ch in stepped for x in ch]
    assert flat == [1, 3, 5, 7, 9]

    s_eevee = blender_render.build_worker_script("scene.blend", "out/frames", [1, 2], "eevee")
    assert "BLENDER_EEVEE_NEXT" in s_eevee and "use_persistent_data" in s_eevee

    s_fast = blender_render.build_worker_script("scene.blend", "out/frames", [1, 2], "fast")
    assert "use_fast_gi" in s_fast and "0.1" in s_fast

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = blender_render.main(["scene.blend", "--out", "out/frames", "--video", "out/video.mp4", "--profile", "fast", "--gpus", "0,1", "--workers", "4", "--dry-run"])
    assert rc == 0
    plan = json.loads(buf.getvalue())
    assert plan["profile"] == "fast" and plan["workers"] == 4 and len(plan["chunk_ranges"]) == 4


if __name__ == "__main__":
    test_builtin_renderers()
    test_plugin_loader()
    test_blender_render_helpers()
    print("renderer_check: OK")
