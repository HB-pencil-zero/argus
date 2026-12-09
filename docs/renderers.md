# Renderers & Speed Guide

Argus separates **scene generation & verification** from the **rendering backend** via `argus/renderers/`. Blender 4.5 is the default (`blender-balanced`), and you can switch presets for up to 15× faster iteration or plug in any custom renderer.

---

## 1. Built-in Blender Presets

Inspect all presets from the CLI:

```bash
argus renderers
```

| `--renderer` | Engine | Samples & Settings | Relative Speed | Best For |
|---|---|---|---|---|
| `blender-eevee` | `BLENDER_EEVEE_NEXT` | 32 TAA samples, persistent scene data, fast PNG | **~8–15× faster** | Rapid geometry, layout, camera, and rigid-body iteration |
| `blender-fast` | `CYCLES` GPU | 16 adaptive samples (threshold 0.10), Fast GI, 75% scale, denoising | **~4–6× faster** | Fast Cycles previews and quick gating |
| `blender-balanced` *(default)* | `CYCLES` GPU | 32 adaptive samples (threshold 0.05), Light Tree, persistent data, denoising | **~2–3× faster** | Default speed-vs-photorealism trade-off |
| `blender-cinema` | `CYCLES` GPU | 64 adaptive samples (threshold 0.02), up to 32 transparent bounces | `1×` (reference) | Final showcase films and paper reproduction |

All presets automatically:
- Detect the fastest Cycles compute device (`OPTIX → CUDA → METAL → HIP → CPU`)
- Keep scene BVH/textures in GPU memory (`use_persistent_data=True`)
- Write 8-bit RGB PNGs with low compression (`compression=15`) to minimize CPU I/O bottlenecks
- Split frames across parallel workers scaled to GPU count and VRAM (`--workers auto`)

Switch preset on any live run or dry run:

```bash
argus run --exp shot_eevee --task tasks/vase_shatter.md --renderer blender-eevee
argus run --exp shot_fast  --task tasks/vase_shatter.md --renderer blender-fast
```

---

## 2. Standalone Parallel Renderer (`argus render` / `argus-render`)

You can render any `.blend` file directly with the built-in parallel orchestrator:

```bash
argus-render out/scene.blend --out out/frames --video out/video.mp4 --profile balanced --gpus 0,1
argus-render out/scene.blend --out out/frames --profile eevee --dry-run
```

Useful options: `--profile`, `--gpus`, `--workers`, `--frame-start`, `--frame-end`, `--frame-step`, `--fps`, `--samples`, `--resolution-pct`.

---

## 3. Custom / Non-Blender Renderers

### Option A: Shell Command Template (`--renderer custom`)

Wrap any external engine (Unreal, Genesis, Isaac Sim, Three.js, Mitsuba, custom Python scripts) with `--render-cmd`:

```bash
argus run --exp custom_sim --task tasks/vase_shatter.md \
  --renderer custom \
  --render-cmd "python my_render.py --scene {scene} --out {frames_dir} --video {video} --gpu {gpu}"
```

Available template placeholders:
`{round_dir}`, `{scene}`, `{frames_dir}`, `{video}`, `{gpu}`, `{gpus}`, `{workers}`, `{fps}`, `{frames}`, `{profile}`, `{python}`.

### Option B: Python Plugin (`--renderer module:Class`)

Subclass `argus.renderers.base.BaseRenderer`:

```python
from argus.renderers.base import BaseRenderer

class MyRenderer(BaseRenderer):
    name = "my_engine"
    profile = "fast"
    is_blender = False
    scene_ext = ".json"

    def student_prompt_block(self, budget_min: int, target_frames: int) -> str:
        return f"Build scene.json and render {target_frames} PNGs into out/frames/ plus out/video.mp4 within {budget_min}m."

    def judge_craft_rule(self) -> str:
        return "5. Render Craft & Delivery Hygiene: Full frame count, clean lighting/materials, zero artifacts."

    def render_command(self, scene_path, frames_dir, video_path=None, **kwargs) -> list[str]:
        return ["my-engine", str(scene_path), "--out", str(frames_dir)]
```

Then run:

```bash
argus run --exp custom_mod --task my_task.md --renderer my_pkg.renderer:MyRenderer
```

When `is_blender = False`, Argus automatically skips `.blend`-only probes, fall-check Blender scripts, and Blender 4.5 API checks, while adapting student instructions and teacher visual-craft criteria.
