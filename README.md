# Argus: Turning External Knowledge into Verified Skills for Self-improving Visual Agents

[Paper](#) · [Project page](#) · [Renderers](#renderers--speed) · [Example cases](#example-cases) · [Citation](#citation)

Argus lets a visual agent improve itself with knowledge it finds on the web, without any weight updates or fine-tuning.
In 3D and physics video work there are no unit tests, so a tip from a forum, tutorial, or GitHub issue can just as
easily break a scene as fix it. Argus treats every tip as a hypothesis: it turns the tip into a skill card, verifies
it in a controlled rerun, and keeps it only if an independent teacher sees that the result genuinely improved.

![One round of Argus](docs/figures/argus_one_round.png)

*One round of Argus. The agent (orange) attempts the task with verified skills from the library. The teacher (blue)
judges the result. Knowledge search turns diagnosed failures into candidate cards, and a card joins the library only
after a gated rerun proves it helps.*

Argus has three core components:

1. **Knowledge search** (`argus/search/`) finds external craft & API knowledge across docs, tutorials, Q&A threads,
   papers, and open source repos. Every step quotes a source it read, and Blender API names are checked offline against
   the Blender 4.5 API table.
2. **Skill library** (`argus/library/`, `examples/skill_library/`) stores only techniques that passed gated verification,
   together with their before/after evidence, and optionally exports them directly as Codex skills.
3. **Teacher** (`argus/teacher/`) measures telemetry, validates rubric checks on labelled examples before allowing vetoes,
   runs blind & substance reviews, and conducts position-swapped pairwise comparisons.

By default Argus uses **Blender 4.5** with a fast parallel & persistent-data render orchestrator (`balanced` profile:
adaptive sampling, denoising, `use_persistent_data=True`, auto GPU/VRAM worker splitting), while supporting even faster
profiles (`fast`, `eevee`) and **custom/external renderers** (`--renderer custom` or `module:Class`).

---

## Quick start

**1. Install and check your environment** (Python 3.9+, `ffmpeg`, optional NVIDIA/Metal GPU & Blender 4.5 for live Blender runs):

```bash
git clone https://github.com/HB-pencil-zero/argus.git && cd argus
pip install -e .
argus doctor
```

**2. Run a free dry run** (walks through config, task checks, renderer command, and skill cards with zero GPU or API calls):

```bash
export ARGUS_WORKSPACE=$PWD/workspace
argus run --exp demo_vase --task tasks/vase_shatter.md --dry-run \
    --library examples/skill_library/argus_v64_vase_shatter/skills.json
```

**3. Set up a live workspace and run:**

```bash
OPENAI_API_KEY=sk-... bash scripts/setup_workspace.sh
# Optional flags: --renderer blender-eevee | --assets all | --no-codex
set -a; . workspace/argus.env; set +a
python scripts/smoke_relay.py gpt

# Fast default Blender run (balanced Cycles GPU + parallel persistent workers)
argus run --exp vase1 --task tasks/vase_shatter.md --backend gpt --gpu 0 --rounds 2

# Or real-time EEVEE Next (~8-15x faster) / fast preview Cycles (~4-6x faster)
argus run --exp vase_eevee --task tasks/vase_shatter.md --renderer blender-eevee
argus run --exp vase_fast  --task tasks/vase_shatter.md --renderer blender-fast
```

Results land in `workspace/argus_auto_runs/<exp>/` (`argus.log`, `library/skills.json`, `search_r*/`), and each round's
render is written to `workspace/rounds/<round>/out/video.mp4`.

---

## Renderers & speed

Blender remains the default backend, now orchestrated through `argus/renderers/` so you can trade off speed vs.
cinema fidelity or swap in an entirely different renderer:

| `--renderer` | Engine | Key settings | Relative speed | Best for |
|---|---|---|---|---|
| `blender-eevee` | `BLENDER_EEVEE_NEXT` | 32 TAA samples, persistent data, low-compression PNG | **~8–15× faster** | Rapid layout/motion/physics iteration |
| `blender-fast` | Cycles GPU | 16 adaptive samples, Fast GI, 75% scale, denoising | **~4–6× faster** | Fast Cycles gating & quick previews |
| `blender-balanced` *(default)* | Cycles GPU | 32 adaptive samples, Light Tree, persistent data, denoising | **~2–3× faster** | Default quality-vs-speed balance |
| `blender-cinema` | Cycles GPU | 64 adaptive samples, up to 32 transparent bounces | `1×` (reference) | Final showcase & paper reproduction |
| `custom` / `pkg.mod:Class` | External CLI / plugin | User `--render-cmd` template or `BaseRenderer` subclass | Engine-dependent | Unreal, Genesis, Three.js, Isaac, custom pipelines |

All built-in Blender presets auto-detect the fastest compute backend (`OPTIX → CUDA → METAL → HIP → CPU`), keep scene
BVH/textures resident in memory (`use_persistent_data=True`), and split frames across parallel GPU workers based on GPU
count and VRAM.

### Standalone fast Blender rendering

You can also invoke the built-in parallel renderer directly on any `.blend` file:

```bash
argus render out/scene.blend --out out/frames --video out/video.mp4 --profile balanced --gpus 0
argus render out/scene.blend --out out/frames --video out/video.mp4 --profile eevee --dry-run
```

### Custom / non-Blender renderers

Run Argus with any external renderer via shell template:

```bash
argus run --exp custom_sim --task tasks/vase_shatter.md \
  --renderer custom \
  --render-cmd "python my_renderer.py --scene {scene} --out {frames_dir} --video {video} --gpu {gpu}"
```

Available template variables: `{round_dir}`, `{scene}`, `{frames_dir}`, `{video}`, `{gpu}`, `{gpus}`, `{workers}`,
`{fps}`, `{frames}`, `{profile}`, `{python}`.

Or register a Python plugin class subclassing `argus.renderers.base.BaseRenderer` (see [CONTRIBUTING.md](CONTRIBUTING.md)):

```bash
argus run --exp custom_sim --task tasks/vase_shatter.md --renderer my_pkg.my_renderer:MyRenderer
```

When a non-Blender renderer is active, Argus automatically skips `.blend`-only probes/API checks and adapts student
prompts and teacher craft checks cleanly.

---

## CLI reference

| Command | Purpose |
|---|---|
| `argus run [...]` | Run the self-improvement loop (also accepts legacy `python -m argus --exp ... --task ...`) |
| `argus render <scene.blend> [...]` | Fast parallel & persistent-data Blender render (or custom `--render-cmd` dry-run/exec) |
| `argus renderers` | List built-in renderer specs, engines, and relative speeds |
| `argus doctor` | Check Python dependencies, `ffmpeg`, Blender, GPU, workspace, and endpoints |
| `argus cases` | List packaged example cases and quick reproduction commands |
| `argus skills [--list \| --remove]` | Manage verified Argus skills exported to Codex |

Useful `argus run` options:

| Option | Effect |
|---|---|
| `--renderer <spec>` | `blender` (default), `blender-fast`, `blender-balanced`, `blender-eevee`, `blender-cinema`, `custom`, or `module:Class` |
| `--render-profile <profile>` | Preset when `--renderer blender` is used (`fast`, `balanced`, `eevee`, `cinema`) |
| `--render-cmd <template>` | Shell command template when `--renderer custom` is used |
| `--render-workers <N\|auto>` | Override parallel render worker count |
| `--library <skills.json>` | Seed round 0 with an existing verified library |
| `--seed-mode gate` | Test seed cards one by one as gates instead of giving all to round 0 (best for heavy liquid shots) |
| `--rubric-only <round> [--offline]` | Score an existing delivery with frozen rubric checks without rendering |

---

## How one experiment runs

| Step | What happens | Code |
|---|---|---|
| Before 1 | Search finds shot-specific review checks and validates them on labelled rounds | `run_check_first_search`, `argus/library/` |
| 1. Attempt | Student builds the scene script and renders `out/frames/` + `out/video.mp4` | `run_fresh_round`, `argus/students/student.sh` |
| 2. Diagnose | Teacher measures telemetry, rubric vetoes, blind/substance checks, and key events | `teacher_diagnose`, `argus/teacher/` |
| 3. Search | Knowledge search generates candidate skill cards with verbatim quotes + API checks | `search_mixed_sources_for_failures`, `argus/search/` |
| 4. Gate | Each card is tested on a cloned round in parallel and judged pairwise vs. base | `run_gate_candidates`, `argus/students/gate.sh` |
| 5. Adopt & Merge | Winning cards enter `library/skills.json`; a warm-start round merges winners | `argus/runner/main.py` |

---

## Configuration

All machine-specific settings live in environment variables (`argus/config.py`). Copy `configs/argus.env.example` to
`configs/local.env` (git-ignored) or let `scripts/setup_workspace.sh` generate `workspace/argus.env`.

| Variable | Default | Meaning |
|---|---|---|
| `ARGUS_WORKSPACE` | `<repo>/workspace` | Rounds, logs, skill libraries, student configs, assets |
| `ARGUS_RENDERER` | `blender` | Default renderer spec (`blender`, `blender-eevee`, `custom`, `module:Class`) |
| `ARGUS_RENDER_PROFILE` | `balanced` | Default Blender profile (`fast`, `balanced`, `eevee`, `cinema`) |
| `ARGUS_RENDER_WORKERS` | `auto` | Parallel Blender render workers (`auto` or integer) |
| `ARGUS_RENDER_CMD` | unset | Command template when `ARGUS_RENDERER=custom` |
| `ARGUS_RELAY_BASE` | unset | OpenAI-compatible `/v1` base URL (unset => automatic `--dry-run`) |
| `ARGUS_MODEL` | `gpt-6.1-sol` | Student/teacher model for the `gpt` backend |
| `ARGUS_SEARCH_MODEL` | `gpt-6.2-astra` | Model used for web search and page reading |
| `ARGUS_BLENDER` | `blender` | Blender 4.5 executable |
| `ARGUS_ASSETS` | `$ARGUS_WORKSPACE/assets_scenes` | Read-only Poly Haven / scene assets path |

Backends (`--backend`): `gpt` (Codex CLI student, default), `deepseek`, `qwen4`, and `glm` (`argus/students/python/`).

---

## Use verified skills in Codex

```bash
bash scripts/install_codex.sh                                # install argus skill + all verified cards
bash scripts/install_codex.sh --no-argus --no-auto-export    # cards only
argus skills --list                                          # list installed argus-* skills
bash scripts/install_codex.sh --remove                       # remove Argus-managed skills
```

---

## Example cases

Each folder in `examples/cases/` packages the task brief, verified skill library, teacher logs/verdicts, best-round
scene scripts, comparison video, and `reproduce.sh` (defaults to `--dry-run`; supports `--live`, `--live-zero`,
`--scene DIR`; respects `ARGUS_RENDER_PROFILE` such as `eevee` or `cinema`).

| Case | Round 0 → Best round | Video |
|---|---|---|
| [kitchen_sink](examples/cases/kitchen_sink/) | faint water and a stopper carried onto the counter → clear water fills the basin and drains through a real-sized pop-up stopper | [video](examples/cases/kitchen_sink/rounds_side_by_side.mp4) |
| [domino_chain](examples/cases/domino_chain/) | flat teal spiral, the marble rolls past a small cup → camera tracks the marble down a rail into a white cup | [video](examples/cases/domino_chain/media/domino_chain_r0_vs_best.mp4) |
| [helicopter_takeoff](examples/cases/helicopter_takeoff/) | flat light, weak downwash, toy-like aircraft → golden-hour meadow with a dust cloud lifting at take-off | [video](examples/cases/helicopter_takeoff/media/helicopter_takeoff_r0_vs_best.mp4) |
| [vase_shatter](examples/cases/vase_shatter/) | vase that crumples like dough in an empty corridor → contact-driven break with standing remnant and scattered shards | [video](examples/cases/vase_shatter/media/original_run_r0_vs_best.mp4) |
| [red_wine_pour](examples/cases/red_wine_pour/) | small glass far away in an orange room → hero-scale glass and backlit ruby stream in a cellar | [video](examples/cases/red_wine_pour/media/original_run_r0_vs_best.mp4) |
| [campfire_push](examples/cases/campfire_push/) | single soft flame cone on a neat log pile → separate flame tongues, smoke, embers and scanned stone hearth | [video](examples/cases/campfire_push/media/original_run_r0_vs_best.mp4) |
| [snowfall_at_dusk](examples/cases/snowfall_at_dusk/) | transfer test: 3 student models with no skills vs. 23 transferred cards vs. 3 task cards | [video](examples/cases/snowfall_at_dusk/students_grid.mp4) |
| [lakeside_sunset](examples/cases/lakeside_sunset/) | same transfer test on a lake at sunset | [video](examples/cases/lakeside_sunset/students_grid.mp4) |

*(Note: `kitchen_sink`, `snowfall_at_dusk`, and `lakeside_sunset` come from an earlier teaching version where cards were
written from teacher builds rather than web search; see their READMEs for details.)*

---

## Repository layout

```text
argus/
  cli.py           unified CLI (`argus run|render|renderers|doctor|cases|skills`)
  config.py        paths, model backends, renderer env configuration
  renderers/       pluggable renderers (`base.py`, `blender.py`, `blender_render.py`, `custom.py`)
  search/          web/API knowledge search, quote/numeric audit, Blender 4.5 API check
  library/         rubric checks and validation on labelled rounds
  teacher/         telemetry, Blender probes, blind/substance/key-event/fall/fire checks
  runner/          experiment loop (`main.py`, `client.py`, `evidence.py`, `judge.py`, `library_io.py`)
  students/        Codex CLI scripts (`student.sh`, `gate*.sh`) and Python students (DeepSeek/Qwen/GLM)
  integrations/    Codex skill exporter
.github/workflows/ CI checks (offline tests, CLI, dry-runs across Python 3.10 & 3.12)
scripts/           `setup_workspace.sh`, `install_codex.sh`, `fetch_assets.py`, `smoke_relay.py`
tasks/             one brief per 3D/physics task
examples/          reproducible cases and skill libraries
configs/           environment and student Codex templates
tests/             offline unit/integration checks (`t_audit.py`, `codex_skills_check.py`, `renderer_check.py`, `cli_check.py`)
```

---

## Tests

```bash
make test                               # compileall + bash -n + all offline tests
python tests/renderer_check.py          # pluggable renderers, presets, frame splits, dry-run
python tests/cli_check.py               # CLI subcommands, doctor, cases, backward-compat flags
python tests/t_audit.py                 # search evidence audit
python tests/codex_skills_check.py      # Codex skill exporter
python tests/search_e2e.py              # paid live search check (~15 model calls)
```

---

## Citation

```bibtex
@article{argus2026,
  title  = {Argus: Turning External Knowledge into Verified Skills for Self-improving Visual Agents},
  author = {TBD},
  year   = {2026}
}
```

## License

Code is released under the [MIT License](LICENSE). Scene assets fetched by `scripts/fetch_assets.py` come from
[Poly Haven](https://polyhaven.com) under CC0.
