# Contributing to Argus

Thank you for helping improve Argus.

## Development Setup

```bash
git clone https://github.com/HB-pencil-zero/argus.git
cd argus
python -m venv .venv && source .venv/bin/activate
pip install -e .
argus doctor
```

## Offline Test Suite

Every PR should pass all free, offline checks (no GPU or API keys required):

```bash
make test
```

Which runs:
- `python -m compileall -q argus scripts tests`
- `bash -n argus/students/*.sh scripts/*.sh examples/cases/*.sh`
- `python tests/t_audit.py`
- `python tests/codex_skills_check.py`
- `python tests/renderer_check.py`
- `python tests/cli_check.py`

## Adding a Custom Renderer

Argus supports pluggable renderers in two ways:

### 1. Command-line / shell template (zero Python code)

Pass `--renderer custom` and `--render-cmd`:

```bash
argus run --exp my_shot --task tasks/vase_shatter.md \
  --renderer custom \
  --render-cmd "python my_engine.py --scene {scene} --out {frames_dir} --video {video} --gpu {gpu}"
```

Supported placeholders: `{round_dir}`, `{scene}`, `{frames_dir}`, `{video}`, `{gpu}`, `{gpus}`, `{workers}`, `{fps}`, `{frames}`, `{profile}`, `{python}`.

### 2. Python Renderer Plugin (`--renderer module:ClassName`)

Subclass `argus.renderers.base.BaseRenderer` and implement `student_prompt_block`, `judge_craft_rule`, and `render_command`:

```python
from argus.renderers.base import BaseRenderer

class MyRenderer(BaseRenderer):
    name = "my_engine"
    profile = "fast"
    is_blender = False
    scene_ext = ".json"

    def student_prompt_block(self, budget_min: int, target_frames: int) -> str:
        return f"Render {target_frames} frames into out/frames/ within {budget_min}m."

    def judge_craft_rule(self) -> str:
        return "5. Render Craft & Delivery Hygiene: Clean lighting, full frame count, zero artifacts."

    def render_command(self, scene_path, frames_dir, video_path=None, **kwargs) -> list[str]:
        return ["my-engine-cli", str(scene_path), "--out", str(frames_dir)]
```

Then run:

```bash
argus run --exp my_shot --task my_task.md --renderer my_package.renderer:MyRenderer
```

## Adding a New Shot Task

Add a brief markdown file under `tasks/<name>.md` describing:
- What happens across the shot and the key physical event
- Expected frame rate / duration (`1280 x 720, 24 fps, 10 s`)
- Read-only assets (use `${ARGUS_ASSETS}/...`) and output deliverables (`out/frames/`, `out/video.mp4`)

## Pull Request Hygiene

- Never commit API keys, `.env` files, `workspace/`, or internal server paths.
- Keep commits focused and verify `argus doctor` + `make test` before pushing.
