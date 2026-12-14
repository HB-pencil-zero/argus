# Run an experiment

For a CPU-only preview, start with the [offline example](../README.md#try-argus-offline).

## Live setup

**What you need.** Linux with an NVIDIA GPU (Cycles/OptiX; our runs used 96 GB RTX PRO 6000 cards, smaller cards are
untested), Blender 4.5.x, ffmpeg, Python >= 3.9, Node.js >= 18 (for the Codex CLI students), and an OpenAI-compatible
endpoint whose model supports the Responses API with the `web_search` tool (search depends on it). One task with 2
rounds takes about 2.5-4 hours on one GPU and, in our runs with `gpt-6.1-sol`, roughly US$20-40 of model calls.
A dry run needs none of this (only Python + the pip packages).

```bash
git clone git@github.com:HB-pencil-zero/argus.git
cd argus
python -m pip install -r requirements.txt
# Set OPENAI_API_KEY in your shell first.
bash scripts/setup_workspace.sh      # workspace, student config, Codex CLI, sink assets
#   other endpoint/model:  ARGUS_RELAY_BASE=https://host/v1 ARGUS_MODEL=<model> OPENAI_API_KEY=... bash scripts/setup_workspace.sh
#   campfire_push also needs the outdoor asset set:  --assets all  (~1.6 GB, Poly Haven, CC0)
#   slow npm (e.g. in mainland China):  npm_config_registry=https://registry.npmmirror.com bash scripts/setup_workspace.sh ...
set -a; . workspace/argus.env; set +a                      # every new shell
python -m argus.config                                      # check paths
python scripts/smoke_relay.py gpt                           # one tiny call
```

## Configure

All machine-specific settings are environment variables (see `argus/config.py`). Run `python -m argus.config` to
print the effective values. Copy `configs/argus.env.example` to `configs/local.env` (git-ignored), edit it, and load
it with `set -a; . configs/local.env; set +a`.

| Variable | Default | Meaning |
|---|---|---|
| `ARGUS_WORKSPACE` | `<repo>/workspace` | `rounds/<round>/` (student folders), `argus_auto_runs/<exp>/` (logs, `library/skills.json`), `codex_home*/key.env`, `tools/codex`, `assets_scenes/` |
| `ARGUS_ARTIFACTS` | `$ARGUS_WORKSPACE/argus_artifacts` | teacher cache (telemetry, VLM verdicts, blind reviews), keyed by content hash |
| `ARGUS_KEY_DIR` | `$ARGUS_WORKSPACE/keys` | one-line key files `.ds_official_key`, `.sub2api_key` (python students) |
| `ARGUS_ASSETS` | `$ARGUS_WORKSPACE/assets_scenes` | substituted for `${ARGUS_ASSETS}` in `tasks/*.md`; filled by `scripts/fetch_assets.py` (Poly Haven, CC0) |
| `ARGUS_PYTHON` | the running interpreter | Python used for students and named in student prompts |
| `ARGUS_BLENDER` (or `BLENDER`) | `blender` | Blender 4.5 binary (camera probe, scene probes, tasks) |
| `ARGUS_BLENDER_USERPREF` | `~/.config/blender/4.5/config/userpref.blend` | headless OPTIX prefs copied into each round |
| `ARGUS_CODEX_BIN` | `$ARGUS_WORKSPACE/tools/codex/node_modules/.bin/codex` | Codex CLI for codex students |
| `ARGUS_RELAY_BASE` | *(unset)* | OpenAI-compatible base URL (`…/v1`) for `astra_sub2`, `astra_sub500`, `qwen4`, `glm` and for web search (`/responses` with `web_search`) |
| `ARGUS_ALT_RELAY_BASE` | *(unset)* | base URL for the `astra` backend |
| `ARGUS_DEEPSEEK_BASE` | `https://api.deepseek.com` | `deepseek` backend |
| `ARGUS_MODEL` | `gpt-6.1-sol` | model of the default backend (`gpt` / `astra_sub500`) for teacher calls; the students use the `model` in `codex_home_sub500/config.toml` (setup writes both) |
| `ARGUS_SEARCH_MODEL` | `gpt-6.2-astra` | model used for relay web search / page reading (setup sets it to `ARGUS_MODEL`) |
| `ARGUS_SEARCH_KEY_ENV` | `$ARGUS_WORKSPACE/codex_home_sub500/key.env` | key file for search (`export SUB2API_OPENAI_API_KEY=...`) |
| `ARGUS_RELAY_SESSION_ID` | `codex-cli-default` | `session_id` header sent to `ARGUS_RELAY_BASE` |
| `ARGUS_LABELLED_ROUNDS` | `$ARGUS_WORKSPACE/rounds` | folder holding the labelled rounds named in `argus/library/data/labels.json`; shot-specific rubric rules are only validated (and used) when they are present, otherwise the 3 frozen shared rules run |
| `ARGUS_CHECK_BACKEND` | Selected backend | Override the model for rubric requests only. |

**Credentials** are never stored in the repo. Backends `astra*` read `export <VAR>=...` from
`$ARGUS_WORKSPACE/<codex_home>/key.env`; this is the same file the Codex CLI student sources. Backends
`deepseek`/`qwen4`/`glm` read a one-line file in `$ARGUS_KEY_DIR`. Per-backend overrides are `ARGUS_KEY_ASTRA_SUB500`,
`ARGUS_KEY_SOL_SUB2`, `ARGUS_KEY_ASTRA_SUB2`, `ARGUS_KEY_ASTRA`, `ARGUS_KEY_DEEPSEEK`, `ARGUS_KEY_QWEN4` and `ARGUS_KEY_GLM`. If the selected
backend has no endpoint or no credential, the runner automatically switches to `--dry-run`.

Backends (`--backend`): `gpt` = `astra_sub500` (default, `$ARGUS_MODEL`, default `gpt-6.1-sol`), `sol_sub2` (`gpt-6.1-sol`), `astra_sub2` / `astra` (`gpt-6-astra`), all with
Codex CLI students; `deepseek`, `qwen4`, `glm` with the built-in python tool-calling students in `argus/students/python/`.

## Run one example task

Dry run. It needs no relay and no GPU, and makes no model calls. It walks through the whole experiment: config, task,
target frame count, frozen rubric library with veto/advisory status, the skill library plus the offline Blender API
check, the round-0 `TASK.md` the student would get, one gate card per candidate, and the exact student/gate commands:

```bash
export ARGUS_WORKSPACE=$PWD/workspace
python -m argus --exp demo_vase --task tasks/vase_shatter.md --backend astra_sub500 --gate-parallel 2 \
    --library examples/skill_library/argus_v64_vase_shatter/skills.json --dry-run
# -> workspace/argus_auto_runs/demo_vase/dry_run/{TASK_r0.md, card_0.md, card_1.md}
```

Check the endpoint with one tiny call (a few tokens):

```bash
python scripts/smoke_relay.py astra_sub500
```

Live run on one GPU. It takes hours and needs Blender + GPU + relay:

```bash
python -m argus --exp vase_demo --task tasks/vase_shatter.md --backend astra_sub500 --gpu 0 \
    --gate-parallel 2 --no-chain-gates --warm-start --pareto-polish --rounds 2 --r0-min 48 --gate-min 45 --improve-min 45
# optional: --seed-round <existing round under $ARGUS_WORKSPACE/rounds> to start from an earlier delivery
# optional: --library <skills.json> hands an existing verified skill library (e.g. examples/cases/<case>/skill_library)
#           to the zero-start round-0 student and starts the experiment library from it
# optional: --seed-mode gate   tests those library cards as round-0 gates on a plain round 0 instead (better for
#           heavy liquid shots, where many cards at once overload round 0)
```

To score an existing delivery with the frozen rubric library: `python -m argus --rubric-only <round> [--offline]`
(`--offline` only uses cached VLM decisions). `scripts/zenith/run_zenith_4gpu.sh` is the job script for a 4-GPU node
(one experiment per GPU, with pre-flight checks).

Logs: `$ARGUS_WORKSPACE/argus_auto_runs/<exp>/argus.log`; the search trace for each round is in
`search_r*/agentic_search_trace.json`; the video for each round is in `$ARGUS_WORKSPACE/rounds/<round>/out/video.mp4`.
Watch the whole video frame by frame before trusting a verdict. Screenshots miss defects such as a pour that is
transparent until it reaches the glass.

## Additional checks

Run `python3 -m compileall -q argus scripts tests` to check syntax. The optional `python3 tests/search_e2e.py` calls the configured provider and incurs model charges.
