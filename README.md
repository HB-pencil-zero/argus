# Argus

**Turning External Knowledge into Verified Skills for Self-Improving Visual Agents**

[![CI](https://img.shields.io/github/actions/workflow/status/HB-pencil-zero/argus/ci.yml?label=CI)](.github/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Renderers](https://img.shields.io/badge/renderers-Blender%20%7C%20Custom-orange.svg)](docs/renderers.md)

[Installation](docs/installation.md) · [Standalone Skills](docs/skills.md) · [Renderers & Speed](docs/renderers.md) · [Architecture](docs/architecture.md) · [Example Cases](#example-cases)

---

Argus enables a visual agent to improve itself on 3D and physics video tasks using knowledge found across docs, forums,
Q&A threads, papers, and open source repos—**without fine-tuning or updating model weights**. Because visual craft lacks
unit tests, naive web search often degrades performance. Argus treats every retrieved tip as a testable hypothesis: it
validates review checks on labelled examples, runs controlled gate reruns before admitting any skill card, and builds a
reusable library that compounds across tasks.

![One round of Argus](docs/figures/argus_one_round.png)

---

## Quickstart

### Option A — Install Verified Skills Only (30s, No GPU / No Blender / Stdlib Python)

Want your coding agent (**Codex** or **Claude Code**) to immediately use Argus's verified 3D/physics craft skills?

```bash
git clone https://github.com/HB-pencil-zero/argus.git && cd argus
python3 -m argus skills catalog                    # browse bundled verified skill packs
python3 -m argus skills install --agent codex      # install all cards to ~/.codex/skills
python3 -m argus skills install --agent claude     # or to ~/.claude/skills
```

Install specific packs only (`--cases kitchen_sink,campfire_push`) or add the `argus` workflow skill (`--with-argus`).
See [docs/skills.md](docs/skills.md).

---

### Option B — Install & Run Full Argus

**1. Install and verify your environment**

```bash
conda create -n argus -y python=3.11 && conda activate argus
git clone https://github.com/HB-pencil-zero/argus.git && cd argus
pip install -e .
argus doctor
```

**2. Initialize workspace & download scene assets**

```bash
OPENAI_API_KEY=sk-... argus init                 # creates workspace/, argus.env & fetches sink HDRI
# Or fetch assets separately: argus download-assets --all --dest workspace/assets_scenes
set -a; . workspace/argus.env; set +a
```

**3. Run a dry run (free, no GPU) or live experiment**

```bash
# Dry run: resolves config, renderer command, rubric checks, and skill cards
argus run --exp demo_vase --task tasks/vase_shatter.md --dry-run

# Live run (defaults to fast `blender-balanced`; swap to `blender-eevee` for ~8-15x faster previews)
argus run --exp vase1 --task tasks/vase_shatter.md --backend gpt --gpu 0 --rounds 2
argus run --exp vase_eevee --task tasks/vase_shatter.md --renderer blender-eevee
```

**4. Render a `.blend` directly with multi-GPU / persistent-data speedup**

```bash
argus-render out/scene.blend --out out/frames --video out/video.mp4 --profile balanced --gpus 0
```

See [docs/installation.md](docs/installation.md) for full prerequisites and platform notes.

---

## CLI Suite

Installing with `pip install -e .` exposes both the unified `argus <subcommand>` CLI and `argus-*` shortcuts:

| Command | Shortcut | Description |
|---|---|---|
| `argus skills` | `argus-skills` | Browse, install, list, or remove verified skill cards (Codex / Claude Code / custom dir) |
| `argus init` | — | Set up `workspace/`, `argus.env`, optional Codex CLI, and assets |
| `argus download-assets` | `argus-download-assets` | Fetch Poly Haven CC0 scene assets (`sink` or `all`) |
| `argus run` | `argus-run` / `argus-train` | Run the Argus self-improvement loop (or `--dry-run` / `--rubric-only`) |
| `argus render` | `argus-render` | Parallel, persistent-data Blender renderer (or custom `--render-cmd`) |
| `argus renderers` | — | List built-in renderer specs, engines, and relative speed profiles |
| `argus cases` | — | List packaged example cases and quick reproduction commands |
| `argus doctor` | `argus-doctor` | Check Python dependencies, `ffmpeg`, Blender, GPU, workspace, and API readiness |

---

## Renderers & Speed

Blender 4.5 is the default (`blender-balanced`), with built-in fast presets and full support for custom external
renderers via `--renderer custom --render-cmd "..."` or `--renderer module:Class`:

| `--renderer` | Engine | Relative Speed | Use Case |
|---|---|---|---|
| `blender-eevee` | `BLENDER_EEVEE_NEXT` | **~8–15× faster** | Rapid layout, camera, and rigid-body iteration |
| `blender-fast` | `CYCLES` GPU (16 samples, 75%, Fast GI) | **~4–6× faster** | Quick Cycles previews and fast gating |
| `blender-balanced` *(default)* | `CYCLES` GPU (32 adaptive samples, Light Tree) | **~2–3× faster** | Default speed-vs-quality trade-off |
| `blender-cinema` | `CYCLES` GPU (64 adaptive samples, 32 transp.) | `1×` (reference) | Final showcase films & paper reproduction |
| `custom` / `pkg.mod:Class` | External CLI / `BaseRenderer` plugin | Engine-dependent | Unreal, Genesis, Isaac, Three.js, custom pipelines |

See [docs/renderers.md](docs/renderers.md) for templates, environment variables, and writing a custom plugin.

---

## Example Cases

Each folder under `examples/cases/` packages the task brief, verified skill library, teacher diagnoses/verdicts, best
scene scripts, comparison video, and `reproduce.sh` (`--dry-run` by default; supports `--live`, `--live-zero`, `--scene DIR`):

| Case | Round 0 → Best Round | Video |
|---|---|---|
| [kitchen_sink](examples/cases/kitchen_sink/) | faint water and stopper on counter → clear water fills basin & drains through pop-up stopper | [video](examples/cases/kitchen_sink/rounds_side_by_side.mp4) |
| [domino_chain](examples/cases/domino_chain/) | flat teal spiral, marble misses cup → camera tracks marble down rail into white cup | [video](examples/cases/domino_chain/media/domino_chain_r0_vs_best.mp4) |
| [helicopter_takeoff](examples/cases/helicopter_takeoff/) | flat light, weak downwash → golden-hour meadow with lifting dust cloud | [video](examples/cases/helicopter_takeoff/media/helicopter_takeoff_r0_vs_best.mp4) |
| [vase_shatter](examples/cases/vase_shatter/) | vase crumples like dough → contact-driven brittle fracture with standing remnant | [video](examples/cases/vase_shatter/media/original_run_r0_vs_best.mp4) |
| [red_wine_pour](examples/cases/red_wine_pour/) | tiny distant glass in orange room → hero glass with backlit ruby pour | [video](examples/cases/red_wine_pour/media/original_run_r0_vs_best.mp4) |
| [campfire_push](examples/cases/campfire_push/) | single orange cone on neat logs → layered flames, smoke, embers & stone hearth | [video](examples/cases/campfire_push/media/original_run_r0_vs_best.mp4) |
| [snowfall_at_dusk](examples/cases/snowfall_at_dusk/) | transfer study: bare models vs. transferred cards vs. task cards | [video](examples/cases/snowfall_at_dusk/students_grid.mp4) |
| [lakeside_sunset](examples/cases/lakeside_sunset/) | transfer study on a windy lakeside sunset | [video](examples/cases/lakeside_sunset/students_grid.mp4) |

*(Note: `kitchen_sink`, `snowfall_at_dusk`, and `lakeside_sunset` come from an earlier teaching pipeline; see their READMEs for details.)*

---

## Documentation & Development

- [Installation Guide](docs/installation.md) — zero-dep skills vs. full framework setup
- [Skills Guide](docs/skills.md) — Codex / Claude Code standalone installation, catalogs, and auto-export
- [Renderers & Speed](docs/renderers.md) — `eevee` / `fast` / `balanced` / `cinema` presets and custom renderer plugins
- [Architecture](docs/architecture.md) — 5-step loop, check verification, and repository layout
- [Contributing](CONTRIBUTING.md) — offline test suite (`make test`), PR hygiene, and adding tasks or renderers

---

## Citation & License

```bibtex
@article{argus2026,
  title  = {Argus: Turning External Knowledge into Verified Skills for Self-improving Visual Agents},
  author = {TBD},
  year   = {2026}
}
```

Code is released under the [MIT License](LICENSE). Scene assets fetched by `argus download-assets` come from
[Poly Haven](https://polyhaven.com) under CC0.
