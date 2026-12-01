# Case: snow falling at dusk by a street lamp (teaching run, transfer test, 2026-11-22)

**Task** ([task.md](task.md), also `tasks/snowfall_at_dusk.md`): a 10 s shot of snow falling at dusk in a fir forest,
by an old street lamp with a bench, camera slowly pushing in. The snow must be a real simulation (3D flakes under
gravity and wind; lying snow built from where they land). The brief is short on purpose: no reference images, no
detailed spec. Assets: Poly Haven models, textures and HDRIs (`python scripts/fetch_assets.py --all`).

![three students x three rounds](students_grid.mp4)

## What was tested

Can verified skills learned on **other** tasks help on a new one, and does it hold across students? Three students
built the same shot: GPT-6 Astra (Codex CLI), DeepSeek (V4.1 Flash, tool-calling student) and Claude (Opus, Claude
Code CLI). Each one ran

1. **no skills** - the brief only;
2. **shared library** - the brief + 23 cards the teacher had verified on three earlier tasks (a dog jumping onto a sofa,
   snow settling on a lakeside path, a kitchen sink). None of them is about dusk, forests or street lamps
   ([shared_gen.md](skill_library/shared_gen.md); DeepSeek got the revised [shared_gen_v2.md](skill_library/shared_gen_v2.md), see below);
3. **round 1** - the shared library + 3 cards for this task ([v5_dusk_r1.md](skill_library/v5_dusk_r1.md)): blue-hour fog
   and a warm lamp pool, snow-laden firs and a trodden path, dense 3D snowfall with wind turbulence. DeepSeek's round 1
   got only these 3 cards, on top of its no-skills round.

## Teacher verdicts

The teacher compares two results side by side, once in each order (A/B and B/A); a result counts as better only when
it wins in both orders. Axes: look, motion, task, overall.

| student | step | verdict (both orders agree unless noted) |
|---|---|---|
| GPT-6 Astra | no skills -> shared library | shared library better: look, motion, overall |
| GPT-6 Astra | shared library -> round 1 | **round 1 better: look, motion, overall** (task: better in one order, same in the other) |
| DeepSeek | no skills -> shared library v2 | **no skills better** on every axis |
| DeepSeek | no skills -> 3 task cards | **task cards better: look, task, overall** (motion the same) |
| Claude | no skills -> shared library | **no skills better** on every axis |

So the transferred library helped one student of three on this task and hurt two. The cause for Claude is known: a
card from the lake-snow task describes snow building up from a bare path, and Claude applied it to a forest that
should already be snowy, so the ground starts bare brown and whitens within seconds. The teacher then added an
explicit "when the ground starts bare" precondition to such cards (`shared_gen_v2.md`); DeepSeek's run with v2 kept the
snow but still lost to its own no-skills result (sparser trees, an orange sunset horizon). The task-specific cards
helped both students that received them. Shown result: **[dusk_gpt_r1](rounds/dusk_gpt_r1/)** (also good:
[dusk_ds_r2](rounds/dusk_ds_r2/)).

Remaining defects in dusk_gpt_r1, from its NOTES and our viewing: the ground is snow-covered from the first frame and
the simulated build-up adds only a fraction of a millimetre, so accumulation is not visible over the 10 s; the forest
behind the lamp is a soft wall of fog.

## Provenance (read this before citing the case)

This is the earlier **teaching pipeline**, not the runner in this repo. The verification is the same idea (a card is
kept only after a round that used it is judged better), but **the cards did not come from web search**. The shared
cards came from the teacher's own builds of the three earlier tasks. The three task cards were written by the teacher
from measured differences (colour, fog, snow density) between the students' results and **the teacher's own reference
render** of this task; the students never saw that reference, but the pairwise judge was shown stills of it. To see
Argus find its own cards for this task, run `--live-zero` below.

## Reproduce

```bash
set -a; . workspace/argus.env; set +a
python scripts/fetch_assets.py --all                                  # outdoor Poly Haven set (~1.6 GB, CC0)
bash examples/cases/snowfall_at_dusk/reproduce.sh                     # dry run with the round-1 library (26 cards)
bash examples/cases/snowfall_at_dusk/reproduce.sh --render dusk_gpt_r1   # rebuild the shown round from its own scripts
bash examples/cases/snowfall_at_dusk/reproduce.sh --render dusk_ds_r2
bash examples/cases/snowfall_at_dusk/reproduce.sh --scene ROUND DIR      # any other round: unpack, then follow its NOTES.md
bash examples/cases/snowfall_at_dusk/reproduce.sh --live-zero            # Argus from an empty library
```

The round scripts are published exactly as the students wrote them, except that server paths were replaced by the
tokens `__ARGUS_ASSETS__`, `__ARGUS_BLENDER__`, `__ARGUS_PYTHON__`, `__ROUND_DIR__` and `__ARGUS_TMP__`;
`reproduce.sh` fills them in (`../_render_teaching_round.sh`). dusk_gpt_r1 runs its snow simulation in PyTorch on the
GPU, so `ARGUS_PYTHON` must have torch with CUDA.

Tested 2026-12-01: `reproduce.sh --render dusk_gpt_r1` on one RTX PRO 6000 finished without errors in 1 h 39 min
(build, GPU snow simulation, 240 Cycles frames, encode) and wrote a 1280x720, 24 fps, 240-frame video. The published
video has 236 frames; its 236 frames line up with the first 236 of the rebuild. Per-frame PSNR against the published
video is 41.8 dB on average at full size (48.1 dB, min 47.3, at 640x360); no pixel differs by more than 40 of 255
levels. The simulation is seeded, so the shot is the same, not just similar: same camera move, lamp, bench and fog,
and the flakes fall in the same places; the remaining differences are fine render noise and encoding.

## Files

```
task.md                  the brief every student got (server paths replaced by ${ARGUS_ASSETS})
students_grid.mp4        3 students x 3 steps, in sync
rounds/<round>/          the student's scripts (make_scene.py is the pipeline), TASK.md (brief + the cards it got), NOTES.md, video.mp4
skill_library/           shared_gen.md, shared_gen_v2.md, v5_dusk_r1.md (as the teacher wrote them); skills.json = shared + task cards, runner format
reproduce.sh
```

Round names: `gen_dusk_<student>_0` = no skills, `gen_dusk_<student>_L` (`_L2` = v2 library) = shared library,
`dusk_gpt_r1` = round 1, `dusk_ds_r2` = DeepSeek with the 3 task cards.
