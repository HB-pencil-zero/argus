# Argus

Argus is a method for letting a model improve itself from **external knowledge**. It has three parts:

1. **Search** – find external knowledge (docs, tutorials, practitioner write-ups, Q&A, papers, open-source code) about
   what the result should *look like in reality*, how *professionals* do it, and which *API* calls implement it.
2. **Skill library** – keep only techniques that were *verified to actually help*. A technique enters the library as a
   *skill card* only after a gated experiment shows it improves the result.
3. **Teacher** – look at the results, judge them, and decide what is kept.

Search is the key part. The review checks themselves are also found by search: the teacher's rubric rules are
retrieved from professional QC sources and validated against labelled rounds before they may veto anything.

The method is model-agnostic. This implementation drives text-to-3D video tasks in Blender (a "student" model writes and
runs `make_scene.py`, renders 240 frames + `video.mp4`) and talks to any OpenAI-compatible endpoint.

## Quick start (new machine)

**What you need.** Linux with an NVIDIA GPU (Cycles/OptiX; our runs used 96 GB RTX PRO 6000 cards, smaller cards are
untested), Blender 4.5.x, ffmpeg, Python >= 3.9, Node.js >= 18 (for the Codex CLI students), and an OpenAI-compatible
endpoint whose model supports the Responses API with the `web_search` tool (search depends on it). One task with 2
rounds takes about 2.5-4 hours on one GPU and, in our runs with `gpt-6.1-sol`, roughly US$20-40 of model calls.
A dry run needs none of this (only Python + the pip packages).

```bash
git clone git@github.com:HB-pencil-zero/argus.git && cd argus
python -m pip install -r requirements.txt
OPENAI_API_KEY=sk-... bash scripts/setup_workspace.sh      # workspace, student config, Codex CLI, sink assets
#   other endpoint/model:  ARGUS_RELAY_BASE=https://host/v1 ARGUS_MODEL=<model> OPENAI_API_KEY=... bash scripts/setup_workspace.sh
#   campfire_push also needs the outdoor asset set:  --assets all  (~1.6 GB, Poly Haven, CC0)
#   slow npm (e.g. in mainland China):  npm_config_registry=https://registry.npmmirror.com bash scripts/setup_workspace.sh ...
set -a; . workspace/argus.env; set +a                      # every new shell
python -m argus.config                                      # check paths
python scripts/smoke_relay.py gpt                           # one tiny call
python -m argus --exp demo_vase --task tasks/vase_shatter.md --backend gpt --dry-run
bash scripts/install_codex.sh                               # optional, see Options: cards and/or the argus skill in your own Codex
# two ways to run (see "3. When you run Argus"):
python -m argus --mode cards  --exp vase1 --task tasks/vase_shatter.md --backend gpt --gpu 0 \
    --library examples/skill_library/argus_v64_vase_shatter/skills.json     # verified cards, no web search, ~40 min
python -m argus --mode search --exp vase2 --task tasks/vase_shatter.md --backend gpt --gpu 0   # default; may take long
```

Results: `workspace/argus_auto_runs/<exp>/argus.log` (what the teacher saw and decided), `.../library/skills.json`
(the verified skills) and one video per round in `workspace/rounds/<round>/out/video.mp4`. Watch the videos in full;
the judge can be wrong. `--backend gpt` is the default backend (`astra_sub500`) under a plain name.

## Architecture: how one experiment runs

![One round of Argus](docs/figures/argus_one_round.png)

*One round of Argus (Fig. 2 of the paper). The agent, in orange, attempts the task with skills from the skill library.
The teacher, in blue, judges the result. Knowledge search turns advice on the failure into skill cards. A card joins
the library only after the teacher has verified it on a rerun of the failed task.*

How the numbered steps map to the code in this repo:

| step | what happens | where |
|---|---|---|
| before 1 | knowledge search first finds the checks for this shot (rubric rules), the teacher validates them | `run_check_first_search`, `argus/library/` |
| 1 Attempt | round 0: a Codex student writes and runs `make_scene.py` and renders the video (`--library` seeds it with cards) | `run_fresh_round`, `argus/students/student.sh` |
| 2 Judge | the teacher measures the frames and code against the checks | `teacher_diagnose`, `argus/teacher/` |
| 3 Fail | the diagnosed symptom goes to knowledge search, which writes 3 candidate skill cards; every step must quote a page it read, and Blender API names are checked offline against the real 4.5 API | `search_mixed_sources_for_failures`, `argus/search/` |
| 4 Verify | one gate per card, in parallel: copy the base round, apply only that card, re-render; the teacher compares gate and base | `run_gate_candidates`, `argus/students/gate.sh` |
| 5 Pass | adopted cards are appended to `library/skills.json` (and exported to Codex if you turned that on, see Options); a warm-start round merges them into the best round; repeat for `--rounds` | `argus/runner/main.py` |

### How the teacher's gates work

A gate is a controlled experiment. `argus/students/gate.sh` clones the base round, writes a surgical `TASK.md` that contains
the diagnosed gap, a "do not regress" list and exactly one skill card, then runs the student on it. The teacher then
compares base (A) and gate (B) (`pair_judge_noref` in `argus/runner/main.py`):

* **Measurements** (`argus/teacher/telemetry.py`, `probe_runner.py` + `camera_probe.py` inside Blender): frame count,
  pops/flashes between frames, frozen stretches, when the action ends, and whether the subject stays in frame.
* **Rubric library** (`argus/library/`): rules found by search and frozen in `data/rubric_library.json`. A rule may
  **veto** only if it passed validation on real labelled rounds (`verify_rubrics.gate`: on the dev split it must catch at
  least 2/3 of true defects with at most one false alarm). All other rules are advisory. Shot-specific rules found by
  search at run time are added only after the same real-data validation.
* **Substance check** (`argus/teacher/substance_check.py`): a reviewer that is not shown the brief describes what each
  substance looks like over time (e.g. "the poured stream is colourless, it turns brown in the glass"). The continuity
  part carries veto power only because its labelled validation (`data/substance_verification.json`) passes the same
  gate.
* **Blind review** (`argus/teacher/blind_review.py`): an independent model describes both clips without the brief. A
  second call lists mismatches with the brief. Both are cached by content hash.
* **Pairwise judge**: high-res hero frame + contact sheet + 1:1 detail crop of A and B, shown in both orders
  (position-swapped). It scores look / motion / task / overall in −2..+2.

Adoption rule (`_should_adopt`): reject if B introduces a vetoed failure, or passes fewer veto checks than A.
Otherwise adopt if overall ≥ +1, or if overall = 0 and B passes more checks or gains ≥ 2 axis points with no axis worse.
Near-misses that win on one axis but lose on another get one *Pareto polish* round fed with the judge's exact critique.
Adopted cards are stored with their evidence (`verified_on`, `gate_verdict`) in
`$ARGUS_WORKSPACE/argus_auto_runs/<exp>/library/skills.json`.

## Options: what to install, and whether to use skill cards

Each choice below is independent of the others.

**1. Install Argus itself (the runner).** Only needed to *run* Argus: new tasks, new cards, or rebuilding the cases. It
needs the GPU machine from the Quick start; set it up with `scripts/setup_workspace.sh`. Using cards in Codex (2b)
does not need it: only `python3`, no GPU, no API key.

**2. Connect your own Codex** (CLI or desktop app) with `scripts/install_codex.sh`. Codex loads every folder in its
skills directory (`~/.codex/skills`, or `$CODEX_HOME/skills`) and uses a skill on its own when a task matches its
description. Three independent switches:

| switch | what it does | default |
|---|---|---|
| a. `--argus` / `--no-argus` | the `argus` skill: tells Codex how to run this repo (dry run, live run, reproduce a case, where results go), so you can say "use Argus to learn tasks/vase_shatter.md" | on |
| b. `--cards all` / `--cards none` / `--cards kitchen_sink,vase_shatter` | verified skill cards, one Codex skill per card (`argus-<card>`), from the cases in `examples/cases/` | all |
| c. `--auto-export` / `--no-auto-export` | each card the teacher verifies in a later Argus run is exported to Codex at once (sets `ARGUS_CODEX_SKILLS_DIR` in `workspace/argus.env`) | on, if the workspace exists |

```bash
bash scripts/install_codex.sh                                 # a + b + c
bash scripts/install_codex.sh --no-argus --no-auto-export     # only the cards (no Argus install needed)
bash scripts/install_codex.sh --cards none                    # only the argus skill
bash scripts/install_codex.sh --cards kitchen_sink            # argus skill + the 5 sink cards
python3 -m argus.integrations.codex.skills --list         # what is installed
bash scripts/install_codex.sh --remove                        # undo all of it
```

Open a new Codex session afterwards (skills are read at start-up). Only folders that Argus wrote (marked with
`.argus_skill.json`) are ever overwritten or removed; your own skills are left alone. Tested 2026-12-01 with Codex CLI
0.153: a new session listed the skills and chose `argus-leak-proof-flip-setup-for-a-basin` for a leaking sink.

**3. When you run Argus: use cards directly, or search.** There are two modes:

| mode | what happens | time per task |
|---|---|---|
| `--mode cards` | uses verified cards directly, **no web search**: round 0 (20 min) builds the shot with the cards, one teacher diagnosis + a 10-min fix round, kept only if the blind pair judge prefers it, then one final-quality render | about 40 min |
| `--mode search` (default) | a 15-min round 0 and three 8-min fix rounds; three web card searches run **while the student works** (search 1 from the task text during round 0, search k+1 during fix round k, targeted at its diagnosis); fix round k uses the cards of search k, and cards join the library only if the round that used them is adopted | usually 50-60 min, **a slow search can push it past an hour** |

Which cards round 0 gets, in both modes:

| cards | how |
|---|---|
| a verified library of this (or a similar) shot | `--library examples/cases/<case>/skill_library/skills.json` |
| extra card files, e.g. a recipe card measured from an accepted scene (`blender -b <round>/out/scene.blend -P scripts/recipe_card.py -- recipe.json <task>`) | `--cards recipe.json [more.json ...]` |
| no library given: transferable cards picked from every earlier verified library (one LLM call, no web) | automatic (`--retrieve-k 4`; `--retrieve-exclude <shot>` for leave-one-out) |

Round lengths and counts can still be set with `--r0-min`, `--polish-min` and `--polish-rounds`. `--no-codex-export` stops exporting this run's new cards to Codex (overrides 2c for one run).

Every case's `reproduce.sh` offers both: `--live` (with the case's cards) and `--live-zero` (empty library).

The Codex students *inside* an Argus run always use their own `CODEX_HOME` under `workspace/`, so whatever you install
in your own Codex never leaks into an experiment.

## Install

```bash
git clone <this repo> argus && cd argus
python -m pip install -r requirements.txt      # numpy, opencv-python-headless, pillow, (optional) pypdf
```

External tools (only needed for live runs): Blender 4.5.x with a GPU (Cycles/OPTIX), `ffmpeg`, and, for the Codex
students (`astra*` backends), the Codex CLI with Node.js. Python ≥ 3.9. No package install is needed: run from the repo
root or put the repo on `PYTHONPATH`.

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

**Credentials** are never stored in the repo. Backends `astra*` read `export <VAR>=...` from
`$ARGUS_WORKSPACE/<codex_home>/key.env`; this is the same file the Codex CLI student sources. Backends
`deepseek`/`qwen4`/`glm` read a one-line file in `$ARGUS_KEY_DIR`. Per-backend overrides are `ARGUS_KEY_ASTRA_SUB500`,
`ARGUS_KEY_ASTRA_SUB2`, `ARGUS_KEY_ASTRA`, `ARGUS_KEY_DEEPSEEK`, `ARGUS_KEY_QWEN4` and `ARGUS_KEY_GLM`. If the selected
backend has no endpoint or no credential, the runner automatically switches to `--dry-run`.

Backends (`--backend`): `gpt` = `astra_sub500` (default, `$ARGUS_MODEL`, default `gpt-6.1-sol`), `astra_sub2` / `astra` (`gpt-6-astra`), all with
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

Live run on one GPU (needs Blender + GPU + relay):

```bash
python -m argus --mode cards --exp vase_demo --task tasks/vase_shatter.md --backend astra_sub500 --gpu 0 \
    --library examples/skill_library/argus_v64_vase_shatter/skills.json      # ~40 min, no web search
python -m argus --exp vase_search --task tasks/vase_shatter.md --backend astra_sub500 --gpu 0   # --mode search, may take long
# optional: --cards recipe.json      extra card files (e.g. scripts/recipe_card.py output)
# optional: --r0-min / --polish-min  round lengths (default 20 / 10)
```

To score an existing delivery with the frozen rubric library: `python -m argus --rubric-only <round> [--offline]`
(`--offline` only uses cached VLM decisions). `scripts/zenith/run_zenith_4gpu.sh` is the job script for a 4-GPU node
(one experiment per GPU, with pre-flight checks).

Logs: `$ARGUS_WORKSPACE/argus_auto_runs/<exp>/argus.log`; the search trace for each round is in
`search_r*/agentic_search_trace.json`; the video for each round is in `$ARGUS_WORKSPACE/rounds/<round>/out/video.mp4`.
Watch the whole video frame by frame before trusting a verdict. Screenshots miss defects such as a pour that is
transparent until it reaches the glass.

## Cases

`examples/cases/` holds Argus runs that look good, each with its task, verified skill library, teacher evidence
(log, diagnoses, gate/merge verdicts, telemetry), the scene scripts of the best round, a round-0-vs-best video and
`reproduce.sh` (dry run by default; `--live` for a real run; `--scene DIR` to unpack the scripts). Each included case was
**run again from a fresh copy of this repo** (2026-11-29, students + teacher, real GPUs), every result video was
watched in full, and the better-looking of the original and fresh result is the one shown. Scores are the teacher's
pairwise verdicts (+2 = clearly better than the base, on look / motion / task / overall).

| case | Argus | round 0 → best | teacher verdicts on the way | shown result | |
|---|---|---|---|---|---|
| [kitchen_sink](examples/cases/kitchen_sink/) | teaching run (11-21) | faint water, stopper carried onto the counter → clear water fills and drains through a real-sized pop-up stopper | teacher checks: r0 3/4 fail, r1 1/4 fail, r2 4/4 pass; 5 cards revised after r1 (cards from the teacher's own build, not web search) | **r2**; `reproduce.sh --render r2` rebuilds it | [video](examples/cases/kitchen_sink/rounds_side_by_side.mp4) |
| [snowfall_at_dusk](examples/cases/snowfall_at_dusk/) | teaching run, transfer test (11-22) | short brief, 3 students: no skills -> 23 cards from other tasks -> + 3 task cards | shared library: GPT better, DeepSeek and Claude worse (Claude's ground starts bare brown); task cards: GPT and DeepSeek better in both judge orders | **GPT r1**; `reproduce.sh --render dusk_gpt_r1` | [video](examples/cases/snowfall_at_dusk/students_grid.mp4) |
| [lakeside_sunset](examples/cases/lakeside_sunset/) | teaching run, transfer test (11-22) | same design; DeepSeek gets a 4th card for its mirror-flat lake | shared library: GPT better, Claude worse; task cards: GPT better; water card: DeepSeek better on every axis | **GPT r1**; `reproduce.sh --render sunset_gpt_r1` | [video](examples/cases/lakeside_sunset/students_grid.mp4) |
| [domino_chain](examples/cases/domino_chain/) | v6.4 | flat teal spiral, cup sits small and the marble rolls past → camera tracks the marble down a rail into a white cup | fresh: 2 seed cards in r0; g1 endpoint-contact **+2**, g2 manufactured-geometry **+2**, merge **+2** | **fresh run** `r0_m1` (≥ original) | [video](examples/cases/domino_chain/media/domino_chain_r0_vs_best.mp4) |
| [helicopter_takeoff](examples/cases/helicopter_takeoff/) | v6.4 | flat light, weak downwash, toy aircraft → golden-hour meadow, grass DOF, entrained dust cloud on lift-off | fresh: 4 seed cards; g0 botanical (Pareto polish) **+2**, g1 ground-impact flow **+2**, g2 **+2**, merge 1 **+2** | **fresh run** `r0_m1` | [video](examples/cases/helicopter_takeoff/media/helicopter_takeoff_r0_vs_best.mp4) |
| [vase_shatter](examples/cases/vase_shatter/) | v6.4 | granular pancake crumple in a sparse box corridor → contact-driven break with a standing bowl remnant and scattered flakes, polished terrazzo, gallery depth | original: fracture card, slab floor, trajectory camera and gallery cards **+2**, 2 merges **+2**; fresh: attempt 2 adopted only look cards → *key-event-first* diagnosis fix; attempt 3 then adopted 3 fracture cards (**+2**) but the break still crumples weightlessly | **original** `r1_m2` | [video](examples/cases/vase_shatter/media/original_run_r0_vs_best.mp4) |
| [red_wine_pour](examples/cases/red_wine_pour/) | v6.2 | small glass far away, orange room → hero-scale glass, backlit ruby stream, cellar depth | original: composition card **+2** (look); fresh (gate seed mode): same card **+2**, but pinkish wine / overfill | **original** `r0_g0` | [video](examples/cases/red_wine_pour/media/original_run_r0_vs_best.mp4) |
| [campfire_push](examples/cases/campfire_push/) | v6.2 | one soft flame cone on a neat log pile, blocky stone ring, flat floor → separate flame tongues, smoke column, embers, mossy scanned hearth, layered blue forest | original: 6 cards adopted over 2 rounds, 3 merges **+2**; fresh (2 attempts): round 0 fits only with the 90-min budget, both fire gates **−2**, blob-like flame | **original** `r1_m1` | [video](examples/cases/campfire_push/media/original_run_r0_vs_best.mp4) |

The three teaching-run cases (kitchen_sink, snowfall_at_dusk, lakeside_sunset) used the earlier teaching pipeline: same verification idea, but their cards came from the teacher's own builds, not from web search; each README says so. For these three, `reproduce.sh --render` rebuilds the shown round from the student's own scripts.

Tasks in `tasks/` without a case: `silk_drape_reveal` (best result so far from the C26 run, not yet packaged), `brick_wall_topple` (written for C26, no good result yet), `cola_fizz_pour` (known-bad look).

Excluded after watching: champagne_tower (overflow turns into opaque white sheets after ~f200), matcha_milk_swirl (flat neon green, static after f40), glass_ice_pour/push (1 verified card; the push run adopted 0 cards), cola_fizz, silk_drape, espresso, orange_juice, sparkling (known-bad looks). Each case README states its remaining defects.

## Tests

```bash
python -m compileall -q argus scripts tests
python tests/t_audit.py          # offline unit test of the search evidence audit (no network)
python tests/codex_skills_check.py   # offline test of the Codex skill export
python tests/search_e2e.py       # PAID end-to-end search against the relay (~15 calls); manual only
```

## Repository map

The code follows the three components of the figure above, plus the loop that drives them, the students it teaches,
and the bridge to your own Codex.

```
argus/                         the method
  search/          KNOWLEDGE SEARCH   agentic_search.py (tool-using research agent: web search + page reading, GitHub,
                                      StackExchange, arXiv, Blender docs; reality -> craft -> API; every step must quote a
                                      page it read), api_check.py (offline Blender 4.5 API-name check, data/blender45_api.json),
                                      rubric_search.py (finds professional review criteria), mixed_search.py (earlier retriever)
  library/         SKILL LIBRARY      the rubric library the teacher's checks come from: verify_rubrics.py (a rule may veto
                                      only after validation on labelled rounds), rubric_runtime.py, rubric_integration.py,
                                      rubric_features.py, data/ (frozen rubric_library.json, labels). Skill cards themselves
                                      live per run in workspace/argus_auto_runs/<exp>/library/skills.json
  teacher/         TEACHER            telemetry.py (frame measurements), probe_runner.py + camera_probe.py (subject in frame,
                                      inside Blender), blind_review.py, substance_check.py, key_event.py, fall_check.py,
                                      fire_check.py, lookdev_inspect.py (copied into rounds for students' self-checks), common.py
  runner/          THE LOOP           main.py (python -m argus): attempt -> judge -> search -> gates -> adopt -> merge;
                                      base_v62.py (previous version, also the LLM client), handoff_parallel.py (legacy)
  students/        WHO IS TAUGHT      student.sh + gate.sh (Codex CLI student and one-card gate), share_cache.sh,
                                      gate_ds.sh / gate_qw.sh / gate_glm.sh + python/ (tool-calling DeepSeek / Qwen / GLM students)
  integrations/codex/                 skills.py (verified cards -> Codex skills; runner hook), argus_SKILL.md (the argus skill)
  config.py                           every path, endpoint and credential lookup (env vars with documented defaults)
scripts/                       tools you run by hand
  setup_workspace.sh  install_codex.sh  fetch_assets.py  smoke_relay.py  dump_blender_api.py
  zenith/                             4-GPU cluster job script; runs/*.txt = run lists of the case runs
tasks/                         task briefs (one markdown file per shot)
examples/
  cases/                              finished runs you can inspect and rebuild (see Cases)
  skill_library/                      skill libraries from four v6.4 runs (one is silk_drape, which has no case yet)
configs/                       argus.env.example, codex_config.toml.example (student Codex config template)
docs/figures/                  figures from the paper
tests/                         t_audit.py, codex_skills_check.py (offline); keyevent_*.py, search_e2e.py (paid, manual)
```

## License

The original code does not state a license, so this repository has no LICENSE file. Ask the authors before reusing it.
