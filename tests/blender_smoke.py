"""Render a small Cycles scene and validate the same evidence used by the teacher."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from argus import config
from argus.runner.evidence import build_sheets, inspect_round_telemetry

SCENE = """
import bpy
import os
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 2
scene.cycles.use_denoising = False
scene.render.resolution_x = 320
scene.render.resolution_y = 180
scene.render.resolution_percentage = 100
scene.frame_start, scene.frame_end = 1, 8
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = "//frames/"
cube = bpy.data.objects["Cube"]
for frame, x in ((1, -1.5), (8, 1.5)):
    cube.location.x = x
    cube.keyframe_insert(data_path="location", frame=frame)
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath("out/scene.blend"), relative_remap=False)
bpy.ops.render.render(animation=True)
"""


def main():
    blender = shutil.which(config.BLENDER)
    if not blender:
        raise SystemExit("Set ARGUS_BLENDER to the Blender executable.")
    with tempfile.TemporaryDirectory(prefix="argus-blender-") as tmp:
        out = Path(tmp) / "out"
        out.mkdir()
        subprocess.run(
            [str(Path(blender).resolve()), "-b", "--factory-startup", "-t", "4",
             "--python-exit-code", "1", "--python-expr", SCENE],
            cwd=tmp, check=True, timeout=180,
        )
        data = inspect_round_telemetry(tmp)
        scene = data["blend"]
        if scene.get("render_engine") != "CYCLES" or scene.get("frame_end") != 8:
            raise RuntimeError(f"Could not inspect the saved scene: {scene}")
        if data["frame_count"] != 8 or data["mean_frame_diff"] <= 0:
            raise RuntimeError(f"Expected eight frames with motion: {data}")
        if not build_sheets(str(out / "frames"), str(out / "sheet.jpg"), str(out / "detail.jpg")):
            raise RuntimeError("Could not build teacher evidence")
        for name in ("sheet.jpg", "detail.jpg"):
            if not (out / name).stat().st_size:
                raise RuntimeError(f"Empty evidence file: {name}")
        print("PASS: Cycles rendered 8 frames, Argus read the scene and built both contact sheets.")


if __name__ == "__main__":
    main()
