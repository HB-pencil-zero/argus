# Installation

Argus supports two clean setup paths depending on whether you only want the **verified 3D/physics skill cards** or want to **run the full self-improvement loop**.

---

## Path A: Skills-Only Install (Zero Dependencies, 30 Seconds)

If you only want your coding agent (Codex or Claude Code) to use the verified Blender / 3D physics skills discovered by Argus, you do **not** need `pip install`, a GPU, Blender, or any API keys — only Python 3.9+ standard library:

```bash
git clone https://github.com/HB-pencil-zero/argus.git && cd argus

# Browse available verified skill packs
python3 -m argus skills catalog

# Install into Codex (~/.codex/skills) or Claude Code (~/.claude/skills)
python3 -m argus skills install --agent codex
python3 -m argus skills install --agent claude
```

See [docs/skills.md](skills.md) for selecting individual case packs, installing the `argus` workflow skill, and safe removal.

---

## Path B: Full Argus Framework

### Prerequisites

- **Python**: 3.9+ (Conda, venv, or uv recommended)
- **External tools** (for live runs):
  - `ffmpeg` (for video encoding)
  - Blender 4.5.x (`CYCLES` with `OPTIX` / `CUDA` / `METAL` / `HIP`, or `BLENDER_EEVEE_NEXT`) — optional if using `--renderer custom`
  - Node.js 18+ & npm (only if using the default `gpt` Codex CLI student; Python backends `deepseek`, `qwen4`, `glm` do not need Node.js)
- **Model endpoint**: An OpenAI-compatible API endpoint (Responses API with `web_search` for live search)

### 1. Create an Environment and Install

```bash
conda create -n argus -y python=3.11
conda activate argus

git clone https://github.com/HB-pencil-zero/argus.git && cd argus
pip install -e .
# Optional PDF passage reader for rubric search:
pip install -e ".[full]"
```

Verify your environment with:

```bash
argus doctor
```

### 2. Initialize a Workspace & Download Assets

```bash
OPENAI_API_KEY=sk-... argus init
# Optional flags:
#   --assets none|sink|all     download Poly Haven CC0 assets (default: sink; ~1.6 GB for all)
#   --renderer blender-eevee   configure default renderer preset in workspace/argus.env
#   --no-codex                 skip installing Codex CLI (for Python-only backends or dry runs)
```

Or download Poly Haven scene assets independently at any time:

```bash
argus download-assets --dest workspace/assets_scenes            # sink scene HDRI
argus download-assets --all --dest workspace/assets_scenes      # all outdoor/indoor assets
```

Load the generated environment before running:

```bash
set -a; . workspace/argus.env; set +a
argus doctor
python scripts/smoke_relay.py gpt
```

### 3. Platform Notes

- **Linux + NVIDIA GPU (recommended for live Cycles/OPTIX runs)**: Ensure `userpref.blend` enables OptiX or let `argus render` auto-detect `OPTIX -> CUDA -> CPU` per round.
- **macOS (Apple Silicon)**: Offline checks, dry runs, skill installation, and Metal / EEVEE Next workflows run cleanly on macOS.
