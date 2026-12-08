# Argus: Turning External Knowledge into Verified Skills for Self-improving Visual Agents

[Paper](#) · [Project page](#) · [Citation](#citation)

Argus lets a visual agent improve itself with knowledge it finds on the web, without any training. In 3D and video work
there are no unit tests, so a tip from a forum, a tutorial or a GitHub issue can just as easily break a scene as fix
it. Argus treats every tip as a hypothesis: it turns the tip into a skill card, tests the card in a controlled rerun,
and keeps it only if an independent teacher sees that the result got better.

![One round of Argus](docs/figures/argus_one_round.png)

*One round of Argus. The agent, in orange, attempts the task with skills from the skill library. The teacher, in blue,
judges the result. Knowledge search turns advice on the failure into skill cards. A card joins the library only after
the teacher has verified it on a rerun of the failed task.*

Argus has three parts:

1. **Knowledge search** finds external knowledge about what the result should look like in reality, how professionals
   achieve it, and which API calls implement it: docs, tutorials, practitioner write-ups, Q&A sites, papers and open
   source code. Every step of a card must quote a page that search actually read.
2. **Skill library** keeps only techniques that were verified to help. A card enters the library only after a gated
   experiment shows that it improves the result, and it is stored together with that evidence.
3. **Teacher** measures and judges each result, decides which cards are kept, and validates its own checks on labelled
   examples before they may veto anything.

The method is model-agnostic. This repository applies it to text-to-video tasks in Blender: a student agent writes and
runs a Python scene script and renders a 240-frame video. Any OpenAI-compatible endpoint can serve the teacher, search
and student models.

## Contents

- [Quick start](#quick-start)
- [How one experiment runs](#how-one-experiment-runs)
- [Configuration](#configuration)
- [Use verified skills in Codex](#use-verified-skills-in-codex)
- [Example cases](#example-cases)
- [Repository layout](#repository-layout)
- [Tests](#tests)
- [Citation](#citation) · [License](#license)

## Quick start

**Requirements.** A dry run needs only Python 3.9+ and the packages in `requirements.txt`. A live run also needs Linux
with an NVIDIA GPU (Cycles with OptiX; our runs used 96 GB RTX PRO 6000 cards, smaller cards are untested), Blender
4.5.x, ffmpeg, Node.js 18+ for the Codex CLI student, and an OpenAI-compatible endpoint whose model supports the
Responses API with the `web_search` tool. One task with two rounds takes about 2.5 to 4 hours on one GPU.

```bash
git clone https://github.com/HB-pencil-zero/argus.git && cd argus
python -m pip install -r requirements.txt

# 1. Dry run: no GPU, no model calls. Walks through config, task, rubric checks, skill cards and the exact commands.
export ARGUS_WORKSPACE=$PWD/workspace
python -m argus --exp demo_vase --task tasks/vase_shatter.md --backend gpt --dry-run \
    --library examples/skill_library/argus_v64_vase_shatter/skills.json
#    -> workspace/argus_auto_runs/demo_vase/dry_run/{TASK_r0.md, card_0.md, card_1.md}

# 2. Set up a live workspace: student config, Codex CLI, scene assets (Poly Haven, CC0).
OPENAI_API_KEY=sk-... bash scripts/setup_workspace.sh
#    other endpoint or model:  ARGUS_RELAY_BASE=https://host/v1 ARGUS_MODEL=<model> OPENAI_API_KEY=... bash scripts/setup_workspace.sh
#    outdoor assets for campfire_push:  add --assets all  (about 1.6 GB)
set -a; . workspace/argus.env; set +a        # in every new shell
python -m argus.config                        # check paths and endpoints
python scripts/smoke_relay.py gpt             # one tiny model call

# 3. Live run on one GPU, starting from an empty skill library.
python -m argus --exp vase1 --task tasks/vase_shatter.md --backend gpt --gpu 0 \
    --gate-parallel 2 --no-chain-gates --warm-start --pareto-polish --rounds 2 \
    --r0-min 48 --gate-min 45 --improve-min 45
```

Results land in `workspace/argus_auto_runs/<exp>/`: `argus.log` records what the teacher saw and decided,
`library/skills.json` holds the verified skills, and `search_r*/agentic_search_trace.json` holds each search. The video
of every round is `workspace/rounds/<round>/out/video.mp4`. Watch each video in full before trusting a verdict, because
still frames miss defects such as a pour that stays transparent until it reaches the glass.

Useful options:

| option | effect |
|---|---|
| `--library <skills.json>` | start round 0 with an existing verified library, e.g. `examples/cases/<case>/skill_library/skills.json` |
| `--seed-mode gate` | test those library cards one by one as gates instead of giving all of them to round 0; better for heavy liquid shots |
| `--seed-round <round>` | start from an earlier delivery under `$ARGUS_WORKSPACE/rounds` |
| `--rubric-only <round> [--offline]` | only score an existing delivery with the frozen rubric checks |
| `--no-codex-export` | do not export this run's new cards to Codex |

## How one experiment runs

| step | what happens | code |
|---|---|---|
| before 1 | knowledge search finds the review checks for this shot, and the teacher validates them on labelled rounds | `run_check_first_search`, `argus/library/` |
| 1 Attempt | the student writes and runs the scene script and renders the video, with cards from the library if any | `run_fresh_round`, `argus/students/student.sh` |
| 2 Judge | the teacher measures the frames and the scene against the checks | `teacher_diagnose`, `argus/teacher/` |
| 3 Fail | the diagnosed failure goes to knowledge search, which writes three candidate cards; every step quotes a page it read, and Blender API names are checked offline against the real 4.5 API | `search_mixed_sources_for_failures`, `argus/search/` |
| 4 Verify | one gate per card, in parallel: copy the base round, apply only that card, render again, and let the teacher compare gate and base | `run_gate_candidates`, `argus/students/gate.sh` |
| 5 Pass | adopted cards are added to `library/skills.json`; a warm-start round merges them into the best round; repeat for `--rounds` | `argus/runner/main.py` |

**What the teacher looks at.** A gate is a controlled experiment: `gate.sh` clones the base round and gives the student
a task that names the diagnosed gap, a list of things that must not get worse, and exactly one card. The teacher then
compares the base A with the gate B using:

- **Measurements** (`argus/teacher/telemetry.py`, plus `probe_runner.py` and `camera_probe.py` inside Blender): frame
  count, pops and flashes between frames, frozen stretches, when the action ends, whether the subject stays in frame,
  and measured free fall and fire behaviour (`fall_check.py`, `fire_check.py`).
- **Rubric checks** (`argus/library/`): rules found by search and frozen in `data/rubric_library.json`. A rule may veto
  only if it passed validation on labelled rounds: on the development split it must catch at least two thirds of the
  true defects with at most one false alarm. All other rules are advisory.
- **Substance check** (`substance_check.py`): a reviewer that does not see the brief describes how each substance looks
  over time, which catches errors such as a stream that is colourless in the air and brown in the glass.
- **Blind review** (`blind_review.py`): an independent model describes both clips without the brief, then lists
  mismatches with it.
- **Key-event judge** (`key_event.py`): a motion sheet of the whole video plus a dense strip around the named key event,
  such as the moment of impact.
- **Pairwise judge**: hero frame, contact sheet and a detail crop of A and B, shown in both orders, scored from -2 to +2
  on look, motion, task and overall.

A card is rejected if B introduces a vetoed failure or passes fewer veto checks than A. Otherwise it is adopted when the
overall score is at least +1, or when the overall score is 0 and B passes more checks or gains at least two axis points
with no axis worse. A near miss that wins on one axis and loses on another gets one extra polish round fed with the
judge's critique. Adopted cards are stored with their evidence (`verified_on`, `gate_verdict`).

## Configuration

All machine-specific settings are environment variables, read in `argus/config.py`. `scripts/setup_workspace.sh`
writes `workspace/argus.env` for you; to set them by hand, copy `configs/argus.env.example` to `configs/local.env`
(ignored by git) and load it with `set -a; . configs/local.env; set +a`. `python -m argus.config` prints the effective
values.

| variable | default | meaning |
|---|---|---|
| `ARGUS_WORKSPACE` | `<repo>/workspace` | rounds, run logs, skill libraries, student configs, assets |
| `ARGUS_RELAY_BASE` | unset | OpenAI-compatible base URL ending in `/v1`, used by the teacher, search and the `gpt`, `qwen4` and `glm` backends |
| `ARGUS_MODEL` | `gpt-6.1-sol` | model of the default `gpt` backend; `setup_workspace.sh` writes it to the student config as well |
| `ARGUS_SEARCH_MODEL` | `gpt-6.2-astra` | model used for web search and page reading; setup sets it to `ARGUS_MODEL` |
| `ARGUS_DEEPSEEK_BASE` | `https://api.deepseek.com` | endpoint of the `deepseek` backend |
| `ARGUS_BLENDER` | `blender` | Blender 4.5 binary |
| `ARGUS_BLENDER_USERPREF` | `~/.config/blender/4.5/config/userpref.blend` | headless OptiX preferences copied into each round |
| `ARGUS_CODEX_BIN` | `$ARGUS_WORKSPACE/tools/codex/node_modules/.bin/codex` | Codex CLI used by the student |
| `ARGUS_ASSETS` | `$ARGUS_WORKSPACE/assets_scenes` | replaces `${ARGUS_ASSETS}` in `tasks/*.md`; filled by `scripts/fetch_assets.py` |
| `ARGUS_ARTIFACTS` | `$ARGUS_WORKSPACE/argus_artifacts` | teacher cache, keyed by content hash |
| `ARGUS_KEY_DIR` | `$ARGUS_WORKSPACE/keys` | one-line key files for the Python students |
| `ARGUS_LABELLED_ROUNDS` | `$ARGUS_WORKSPACE/rounds` | labelled rounds named in `argus/library/data/labels.json`; without them only the three frozen shared rules run |

**Backends** (`--backend`): `gpt` is the default and uses the Codex CLI student; `deepseek`, `qwen4` and `glm` use the
tool-calling Python students in `argus/students/python/`.

**Credentials** are never stored in the repository. The `gpt` backend reads the key from
`$ARGUS_WORKSPACE/codex_home/key.env`, which `setup_workspace.sh` writes with mode 600; the Python students read
one-line files in `$ARGUS_KEY_DIR`. `ARGUS_KEY_<BACKEND>` overrides either, for example `ARGUS_KEY_DEEPSEEK`. Without an
endpoint or a key the runner switches to `--dry-run` by itself.

## Use verified skills in Codex

`scripts/install_codex.sh` connects your own Codex (CLI or desktop app). Using the cards does not need a GPU, an API
key or the Argus runner, only `python3`. The three switches are independent:

| switch | what it does | default |
|---|---|---|
| `--argus` / `--no-argus` | installs an `argus` skill that tells Codex how to run this repository, so you can say "use Argus to learn tasks/vase_shatter.md" | on |
| `--cards all` / `--cards none` / `--cards kitchen_sink,vase_shatter` | installs verified cards from `examples/cases/`, one Codex skill per card | all |
| `--auto-export` / `--no-auto-export` | exports every card the teacher verifies in later Argus runs | on if a workspace exists |

```bash
bash scripts/install_codex.sh                                # everything
bash scripts/install_codex.sh --no-argus --no-auto-export    # only the cards
python3 -m argus.integrations.codex.skills --list            # what is installed
bash scripts/install_codex.sh --remove                       # undo
```

Start a new Codex session afterwards, since skills are read at start-up. The script only touches folders that Argus
wrote, marked with `.argus_skill.json`. The students inside an Argus run use their own Codex home under `workspace/`, so
skills installed in your own Codex never leak into an experiment.

## Example cases

Each folder in `examples/cases/` is a finished run that you can inspect and rebuild. It holds the task, the verified
skill library, the teacher's evidence (log, diagnoses, verdicts, measurements), the scene scripts of the best round, a
video comparing round 0 with the best round, and `reproduce.sh`: a dry run by default, `--live` for a real run with the
case's cards, `--live-zero` for a real run from an empty library, and `--scene DIR` to unpack the scene scripts. The
web-search cases were run again from a fresh clone of this repository, and the better of the original and the fresh
result is shown. Every case README lists the defects that remain.

| case | round 0 → best round | video |
|---|---|---|
| [kitchen_sink](examples/cases/kitchen_sink/) | faint water and a stopper carried onto the counter → clear water fills the basin and drains through a real-sized pop-up stopper | [video](examples/cases/kitchen_sink/rounds_side_by_side.mp4) |
| [domino_chain](examples/cases/domino_chain/) | flat teal spiral, the marble rolls past a small cup → the camera tracks the marble down a rail into a white cup | [video](examples/cases/domino_chain/media/domino_chain_r0_vs_best.mp4) |
| [helicopter_takeoff](examples/cases/helicopter_takeoff/) | flat light, weak downwash, toy-like aircraft → golden-hour meadow with a dust cloud lifting at take-off | [video](examples/cases/helicopter_takeoff/media/helicopter_takeoff_r0_vs_best.mp4) |
| [vase_shatter](examples/cases/vase_shatter/) | a vase that crumples like dough in an empty corridor → a contact-driven break with a standing remnant and scattered shards in a gallery | [video](examples/cases/vase_shatter/media/original_run_r0_vs_best.mp4) |
| [red_wine_pour](examples/cases/red_wine_pour/) | a small glass far away in an orange room → a hero-scale glass and a backlit ruby stream in a cellar | [video](examples/cases/red_wine_pour/media/original_run_r0_vs_best.mp4) |
| [campfire_push](examples/cases/campfire_push/) | one soft flame cone on a neat log pile → separate flame tongues, smoke, embers and a scanned stone hearth in a forest | [video](examples/cases/campfire_push/media/original_run_r0_vs_best.mp4) |
| [snowfall_at_dusk](examples/cases/snowfall_at_dusk/) | transfer test: three student models build the shot with no skills, with 23 cards learned on other tasks, and with three task cards | [video](examples/cases/snowfall_at_dusk/students_grid.mp4) |
| [lakeside_sunset](examples/cases/lakeside_sunset/) | the same transfer test on a lake at sunset | [video](examples/cases/lakeside_sunset/students_grid.mp4) |

The kitchen_sink, snowfall_at_dusk and lakeside_sunset cases come from an earlier version of the loop in which the
cards were written from the teacher's own builds rather than from web search; their READMEs say so, and their
`reproduce.sh --render <round>` rebuilds a shown round from the student's own scripts. `tasks/` also holds
briefs without a packaged case, and `examples/skill_library/` holds the libraries of four complete runs.

## Repository layout

```
argus/
  search/        knowledge search: multi-turn research agent (agentic_search.py), web/API fetchers & URL filters
                 (http_fetch.py), per-step verbatim quote & numeric audit (card_audit.py), offline Blender 4.5 API
                 check (api_check.py), mixed-source & review-criteria search (mixed_search.py, rubric_search.py)
  library/       rubric checks and their validation on labelled rounds (verify_rubrics.py, data/)
  teacher/       measurements, Blender probes, blind review, substance check, key-event, fall and fire checks
  runner/        the loop: attempt -> judge -> search -> gates -> adopt -> merge (main.py, client.py, evidence.py,
                 judge.py, library_io.py; run with `python -m argus` or `argus` after `pip install -e .`)
  students/      Codex CLI student and one-card gates (student.sh, gate*.sh, shared _gate_common.sh); Python students
                 for DeepSeek, Qwen, GLM
  integrations/  verified cards as Codex skills
  config.py      every path, endpoint and credential lookup
pyproject.toml   package metadata, dependencies (matching requirements.txt) and `argus` console script
scripts/         setup_workspace.sh, install_codex.sh, fetch_assets.py, smoke_relay.py, dump_blender_api.py
tasks/           one brief per shot
examples/        finished cases and skill libraries
configs/         environment template and student Codex config template
docs/figures/    figures from the paper
tests/           offline tests and paid end-to-end checks
```

## Tests

```bash
python -m compileall -q argus scripts tests
python tests/t_audit.py               # offline: search evidence audit
python tests/codex_skills_check.py    # offline: Codex skill export
python tests/search_e2e.py            # paid: end-to-end search, about 15 model calls
```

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
