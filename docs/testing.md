# Experiments and tests

Start at the repository root after [setting up the workspace](setup.md). Live experiments use Blender, an NVIDIA GPU and paid model calls. The cost depends on the number of repairs and the render budget. Run one experiment at a time on a single GPU.

## Blender experiments

This repository includes 11 Blender tasks. The [eight archived cases](#case-library) include skill libraries and recorded results. The [three additional tasks](#additional-tasks) have standalone commands. Model sampling, search results and simulation settings can change the output of a fresh run.

For 4DCodeBench, ALE-3D and the other paper evaluations, see the [results tables](https://hb-pencil-zero.github.io/argus-page/#results) and [downloadable scores](https://hb-pencil-zero.github.io/argus-page/assets/results.csv). This branch does not include the full benchmark evaluation pipelines.

## Compare starting libraries

Run the same [vase task](../tasks/vase_shatter.md) under three conditions. Each command starts a separate experiment with one teacher round by default.

| Starting condition | Command |
| --- | --- |
| Four verified cards in the initial brief | `bash examples/cases/vase_shatter/reproduce.sh --live` |
| Empty library at the start | `bash examples/cases/vase_shatter/reproduce.sh --live-zero` |
| Plain first render, then one test per card on copies of that render | `ARGUS_EXP=vase_gate ARGUS_SEED_MODE=gate bash examples/cases/vase_shatter/reproduce.sh --live` |

Compare the two initial renders to see the effect of starting with cards. Both agents can search and learn after round zero. Separate runs can vary, so use the third condition to isolate individual repairs on a shared base.

```bash
cd "$ARGUS_WORKSPACE/rounds"
ffprobe -v error -show_entries stream=width,height,nb_frames case_vase_shatter_r0/out/video.mp4
ffprobe -v error -show_entries stream=width,height,nb_frames case_vase_shatter_zero_r0/out/video.mp4
cd -
```

The vase task requests 240 frames at 1280 x 720. Watch the fall, impact and settling in both clips. Check each experiment under `$ARGUS_WORKSPACE/argus_auto_runs/<exp>/`.

| File | What to inspect |
| --- | --- |
| `argus.log` | Gate decisions, incomplete renders and the best round name |
| `diag_r*/evidence.json` | Failure descriptions and the key event window |
| `search_r*/agentic_search_trace.json` | Pages read and audited candidates when search ran |
| `library/skills.json` | Starting and newly accepted cards. An empty run may have no file. |

Use a fresh experiment name for independent repeats. The runner can reuse previous videos and libraries. For a custom task, pass an explicit library and budget directly to the CLI.

```bash
python3 -m argus --live --exp vase_custom --task tasks/vase_shatter.md \
    --backend gpt --gpu 0 --rounds 1 --gate-parallel 2 \
    --library examples/cases/vase_shatter/skill_library/skills.json --seed-mode round0
```

## Case library

Each command runs the packaged library. Replace `--live` with `--live-zero` for an empty start. Use the [recorded comparisons](cases.md) to see the original videos and scripts.

| Case | Cards | Run with skills |
| --- | ---: | --- |
| [vase_shatter](../examples/cases/vase_shatter/) | [4](../examples/cases/vase_shatter/skill_library/skills.json) | `bash examples/cases/vase_shatter/reproduce.sh --live` |
| [kitchen_sink](../examples/cases/kitchen_sink/) | [5](../examples/cases/kitchen_sink/skill_library/skills.json) | `bash examples/cases/kitchen_sink/reproduce.sh --live` |
| [domino_chain](../examples/cases/domino_chain/) | [2](../examples/cases/domino_chain/skill_library/skills.json) | `bash examples/cases/domino_chain/reproduce.sh --live` |
| [helicopter_takeoff](../examples/cases/helicopter_takeoff/) | [4](../examples/cases/helicopter_takeoff/skill_library/skills.json) | `bash examples/cases/helicopter_takeoff/reproduce.sh --live` |
| [red_wine_pour](../examples/cases/red_wine_pour/) | [3](../examples/cases/red_wine_pour/skill_library/skills.json) | `bash examples/cases/red_wine_pour/reproduce.sh --live` |
| [campfire_push](../examples/cases/campfire_push/) | [6](../examples/cases/campfire_push/skill_library/skills.json) | `bash examples/cases/campfire_push/reproduce.sh --live` |
| [snowfall_at_dusk](../examples/cases/snowfall_at_dusk/) | [26](../examples/cases/snowfall_at_dusk/skill_library/skills.json) | `bash examples/cases/snowfall_at_dusk/reproduce.sh --live` |
| [lakeside_sunset](../examples/cases/lakeside_sunset/) | [27](../examples/cases/lakeside_sunset/skill_library/skills.json) | `bash examples/cases/lakeside_sunset/reproduce.sh --live` |

Red wine tests cards in separate gates by default. Campfire uses longer time budgets and needs the outdoor assets from `python3 scripts/fetch_assets.py --all --dest "$ARGUS_WORKSPACE/assets_scenes"`.

### Rebuild archived scenes

These commands render saved student scripts without a new teacher run. They need the original assets and Blender compute.

```bash
bash examples/cases/kitchen_sink/reproduce.sh --render r2
bash examples/cases/snowfall_at_dusk/reproduce.sh --render dusk_gpt_r1
bash examples/cases/lakeside_sunset/reproduce.sh --render sunset_gpt_r1
```

For the other five cases, `--scene` unpacks the scripts into a new directory and prints the build command. Check the case README for missing caches and hardware requirements. The original campfire scene depends on an earlier Blender file and caches absent from Git.

```bash
bash examples/cases/vase_shatter/reproduce.sh --scene "$ARGUS_WORKSPACE/vase_scene"
```

## Additional tasks

Run one command at a time from the repository root. Each task produces a new experiment under `$ARGUS_WORKSPACE/argus_auto_runs/`. These three tasks have no packaged comparison videos here.

| Task | Initial skills |
| --- | --- |
| [Silk reveal](../tasks/silk_drape_reveal.md) | [Verified silk cards](../examples/skill_library/argus_v64_silk_drape/skills.json) |
| [Brick wall](../tasks/brick_wall_topple.md) | Empty library |
| [Cola pour](../tasks/cola_fizz_pour.md) | Empty library |

```bash
python3 -m argus --live --exp silk --task tasks/silk_drape_reveal.md --rounds 1 \
    --library examples/skill_library/argus_v64_silk_drape/skills.json
```

```bash
python3 -m argus --live --exp wall --task tasks/brick_wall_topple.md --rounds 1
```

```bash
python3 -m argus --live --exp cola --task tasks/cola_fizz_pour.md --rounds 1
```

## Blender render

```bash
python3 tests/blender_smoke.py
```

Cycles renders eight frames on CPU in a temporary directory. Argus opens the saved scene, checks for motion and builds two contact sheets. A successful run prints `PASS`. This checks Blender and the evidence pipeline without charging a model endpoint. GPU and OptiX support require a full run.

## Model access

```bash
python3 scripts/smoke_relay.py gpt
```

This makes one paid Chat Completions request and expects `OK`. The following online checks also incur model charges.

## Knowledge search

```bash
python3 tests/search_e2e.py "$ARGUS_WORKSPACE/search_test_cola"
```

The search agent investigates a transparent cola stream and a static ending. Inspect `agentic_search_trace.json` and `candidates.json` in the output directory. Expect about 15 calls, including source checks. The test fails if search produces no pages or no audited cards.

## Visual review

Use completed rounds with intact `out/frames/` directories. The runner can prune rejected rounds. The following examples use the two initial renders from the vase comparison.

```bash
python3 tests/keyevent_live.py case_vase_shatter_zero_r0 case_vase_shatter_r0 --task tasks/vase_shatter.md
```

The teacher diagnoses the first video and compares both orders of the pair. Inspect the scores and key event verdict in `$ARGUS_WORKSPACE/argus_auto_runs/keyevent_live/case_vase_shatter_zero_r0/`. Omit the second name for diagnosis alone. Append `--search` to investigate diagnosed failures online. This diagnostic uses an empty list of shot-specific checks. The full experiment also runs rubric search.

## Video replay

After visual review, reuse its diagnosis to judge the two MP4s again. FFmpeg decodes the videos and the teacher compares the key event in both orders. This takes two model calls in the usual case.

```bash
base=case_vase_shatter_zero_r0
python3 tests/keyevent_replay.py "$ARGUS_WORKSPACE/argus_auto_runs/keyevent_live/$base" \
    "diag_r0_$base" tasks/vase_shatter.md \
    "$ARGUS_WORKSPACE/rounds/$base/out/video.mp4" \
    "$ARGUS_WORKSPACE/rounds/case_vase_shatter_r0/out/video.mp4" vase_replay
```

Read `$ARGUS_WORKSPACE/argus_auto_runs/keyevent_replay/vase_replay/key_event_verdict.json`. A blocked repair is a valid evaluation outcome.

## Rubric scoring

```bash
python3 -m argus --rubric-only case_vase_shatter_r0
```

The report lists measured defects, failed checks and advisories. Uncached visual decisions may call the model. Add `--offline` to require cached decisions.

## Developer tests

```bash
python3 -m unittest discover -s tests -v
python3 tests/t_audit.py
python3 tests/codex_skills_check.py
python3 -m compileall -q argus scripts tests
bash examples/cases/vase_shatter/reproduce.sh --dry-run
```

These cover runner logic, evidence auditing, isolated Codex export, syntax and brief generation. The preview writes `TASK_r0.md` and card files under the experiment's `dry_run/` directory. It makes no model calls and renders no video.
