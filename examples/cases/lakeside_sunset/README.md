# Case: sunset over a windy lake (teaching run, transfer test, 2026-11-22)

**Task** ([task.md](task.md), also `tasks/lakeside_sunset.md`): a 10 s fixed-camera shot of a sunset over a wide lake
on a windy evening: the sun low over the far shore, clouds drifting, water and foreground grass moving in the wind.
Clouds must be real 3D volumes and the motion must come from the wind, not from a moving image. The brief is short on
purpose. Assets: Poly Haven models, textures and HDRIs (`python scripts/fetch_assets.py --all`).

![three students x three rounds](students_grid.mp4)

## What was tested

The same transfer test as [snowfall_at_dusk](../snowfall_at_dusk/): GPT-6 Astra (Codex CLI), DeepSeek (V4.1 Flash) and
Claude (Opus) each built the shot

1. with **no skills**;
2. with the **shared library**: 23 cards verified on three earlier, unrelated tasks (dog jump, lake snow, kitchen sink;
   [shared_gen.md](skill_library/shared_gen.md));
3. in **round 1**: the shared library + 3 cards for this task ([v5_sunset_r1.md](skill_library/v5_sunset_r1.md)): a
   horizon sunset sky with the sun glint split from the cloud underlighting, a drifting 3D cloud layer, wind-driven water
   with a swaying shore tree and meadow.

DeepSeek went straight from no skills to round 1. Its round 1 fixed the clouds but left the lake mirror-flat, so the
teacher wrote one more card ([v5_sunset_water_ripples_fix.md](skill_library/v5_sunset_water_ripples_fix.md):
wind-driven wavelets that break the sun reflection) and DeepSeek ran a round 2 from round 1 with it.

## Teacher verdicts

Each pair is judged once in each order; a result counts as better only when it wins in both.

| student | step | verdict (both orders agree unless noted) |
|---|---|---|
| GPT-6 Astra | no skills -> shared library | shared library better: look, overall (motion split between orders) |
| GPT-6 Astra | shared library -> round 1 | **round 1 better: look, overall** (motion split; task same in one order, worse in the other) |
| DeepSeek | no skills -> round 1 | overall split: round 1 looks better (soft clouds, shore tree), but motion and task are worse: the lake stopped moving |
| DeepSeek | round 1 -> round 2 (water card) | **round 2 better on every axis** |
| DeepSeek | no skills -> round 2 | **round 2 better on every axis** |
| Claude | no skills -> shared library | **no skills better: look, overall** (the shared library is better on motion) |

The shared library helped GPT-6 Astra and not Claude; the task cards helped both students that got them, and the
water card fixed exactly the defect it was written for. Shown result: **[sunset_gpt_r1](rounds/sunset_gpt_r1/)**
(also: [sunset_ds_r2](rounds/sunset_ds_r2/), whose waves are oversized and whose shoreline looks jagged).

Remaining defects in sunset_gpt_r1, from the judge's notes and our viewing: the wind on the water is gentle, so the
"windy" part reads weaker than the light; the far shore is a flat dark band.

## Provenance (read this before citing the case)

Earlier **teaching pipeline**, not the runner in this repo; **the cards did not come from web search**. The shared
cards came from the teacher's own builds of earlier tasks; the task cards and the water card were written by the
teacher from measured differences between the students' results and **the teacher's own reference render** of this
task (the students never saw it; the judge was shown stills of it). Run `--live-zero` below to see Argus search for its
own cards.

## Reproduce

```bash
set -a; . workspace/argus.env; set +a
python scripts/fetch_assets.py --all
bash examples/cases/lakeside_sunset/reproduce.sh                        # dry run with shared + task + water cards (27)
bash examples/cases/lakeside_sunset/reproduce.sh --render sunset_gpt_r1   # rebuild the shown round
bash examples/cases/lakeside_sunset/reproduce.sh --render sunset_ds_r2
bash examples/cases/lakeside_sunset/reproduce.sh --scene ROUND DIR        # any other round: unpack, then follow its NOTES.md
bash examples/cases/lakeside_sunset/reproduce.sh --live-zero              # Argus from an empty library
```

Scripts are published as the students wrote them, with server paths replaced by `__ARGUS_*__` tokens that
`reproduce.sh` fills in (`../_render_teaching_round.sh`).

Tested 2026-12-01: `reproduce.sh --render sunset_gpt_r1` on one RTX PRO 6000 finished without errors in 9 min 21 s
(build, two render workers, encode, the script's own checks) and wrote a 1280x720, 24 fps, 240-frame video, the same
frame count as the published one. Per-frame PSNR against the published video is 43.5 dB on average at full size
(49.8 dB, min 48.7, at 640x360); no pixel differs by more than 40 of 255 levels. The scene is seeded, so it is the
same shot: same clouds, sun path on the water, wave pattern, tree and grass motion; the remaining differences are
fine render noise, mostly in the tree leaves and the sun glitter, and encoding.

## Files

```
task.md, students_grid.mp4, reproduce.sh
rounds/<round>/          scripts (make_scene.py), TASK.md (brief + cards), NOTES.md, video.mp4
skill_library/           shared_gen.md, v5_sunset_r1.md, v5_sunset_water_ripples_fix.md; skills.json (runner format, 27 cards)
```

Round names: `gen_sunset_<student>_0` = no skills, `gen_sunset_<student>_L` = shared library, `sunset_gpt_r1` and
`sunset_ds_r1` = round 1, `sunset_ds_r2` = DeepSeek round 2 with the water card. `sunset_ds_r1`'s video is the
student's own preview encode (`out/scene.mp4`), the only one it left.
