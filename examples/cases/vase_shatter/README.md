# Case: porcelain vase shatter (Argus v6.4, non-liquid)

**Task** ([task.md](task.md)): a 10 s, 240-frame Cycles shot of a porcelain vase that falls from a plinth in a
gallery and shatters on a stone floor. The fracture must be real rigid-body physics. Student: `gpt-6.1-sol` (Codex
CLI).

## Original run (v6.4 runner, 2026-11-28, Zenith 4-GPU job)

Run: `argus_v64_vase_shatter`. Round 0 was seeded from the v6.2 delivery `argus_v62_vase_shatter_r0`. The run had
2 rounds, gate-parallel 2, and pareto polish plus incremental merges. The best round is
`argus_v64_vase_shatter_r1_m2`.

| step | card | verdict |
|---|---|---|
| r0 gate 0 | `world-scale-mineral-floor-and-polish` | reject: the render was incomplete (162 frames) |
| r0 gate 1 | `hero-reflection-lighting-and-impact-framing` | reject: the render was incomplete (77 frames) |
| r0 gate 2 | `contact-driven-brittle-fracture-hierarchy` | **ADOPT**: look +2, task +2 |
| r1 gate 0 | `manufactured-slab-floor-separated-polish` | **ADOPT**: +2 |
| r1 gate 1 | `measured-trajectory-envelope-cinematography` | **ADOPT**: +2; merged as r1_m1 (ACCEPTED, +2) |
| r1 gate 2 | `camera-visible-gallery-construction-hierarchy` | **ADOPT**: +2. The audit dropped this card first; the C1b "card rescue" re-anchored it. Merged as r1_m2 (ACCEPTED, +2) |

Why (teacher diagnoses):
- Round 0 broke into "uniform tiny cells and global release", so the vase squashed into a granular pancake with no
  surviving sections. The fracture card makes the break start where the vase hits the floor: a bowl-shaped lower
  remnant stays up and about 10–15 larger flakes scatter.
- The floor read as cloudy concrete, which tripped the substance-identity advisory. The slab card turned it into
  polished terrazzo with separated reflections.
- The vase was small in a wide shot, so the cinematography card fitted the camera to the measured fall envelope.
- The hall was a sparse box corridor, so the gallery card added pillars, depth and warmer light.

Round 0 → best, watched frame by frame:
- Better: a contact-driven break with a standing remnant and scattered flakes, where round 0 crumpled into
  paper-like curls and nothing scattered. Also a reflective terrazzo floor and a warmer gallery.
- Still wrong: the fall is a slow tumble that looks almost weightless (about frames 30–85). The break is gentle, with
  no bounce and no fast radial spray. The shards are paper-thin and keep sliding for about 100 frames as if on ice,
  and the vase is small in frame at impact.

## Fresh runs from this repo (C11, 2026-11-29) — the original best stays the shipped result

**Attempt 1** (`reproduce.sh --live`, Zenith PRO6000-96GB-4, GPU 1): zero-start round 0 with the 4 seed cards. The
run crashed at 10:13 right after the gate-1 verdict: the pairwise judge returned JSON without the `look` key and
`pair_judge_noref` raised `KeyError`. Gate 0 had rendered 240 frames but was never judged. Its log is in
`fresh/first_attempt_argus.log`. **Fixed** in `argus/runner/main.py` and `base_v62.py`: `_pair_verdict_json` now
checks for all 4 keys, retries once with a schema reminder, and falls back to `same` instead of killing the run.

**Attempt 2** (`case2_vase_shatter`, dev GPU, `--seed-round case_vase_shatter_r0` from attempt 1, 1 round):

| step | card (new search) | verdict |
|---|---|---|
| r0 | attempt-1 round 0 | teacher: checks 2/2, quality 3/5. F1 floor dominates, F2 corridor, F3 flat light, F4 crumpled close-ups |
| gate 0 | `shared-field-geological-floor-color` | **ADOPT** +2 (look +2, task +2) |
| gate 1 | `source-shaped-gallery-depth` | **ADOPT** +2 (look +2, motion −2) |
| gate 2 | `shaded-cobalt-beneath-distinct-glaze` | **ADOPT** +2 |
| merge 1 | cobalt glaze onto g0 → `r0_m1` | **ACCEPTED** +2 |
| merge 2 | gallery depth onto m1 → `r0_m2` | **ACCEPTED** +2 |

Watched in full:
- Round 0: a very slow topple (f50–115) that ends in thin crumpled flakes. The slow motion follows the brief, which
  asks for slow motion: the student used world `time_scale` 0.34 plus a presentation retime. That part is not a teacher bug.
- Best `r0_m2`: nicer gallery light and a painted cobalt vase in the first half. But the break is still crumpled thin
  flakes, tiny in frame, and f150–237 is a nearly empty dim frame.
- Verdict: **the original best (`r1_m2`) is clearly better**. It has a low close camera, a standing bowl remnant with
  scattered flakes, and a terrazzo floor. `media/` shows the original as the case result. The fresh run is kept as
  `media/fresh_run_r0_vs_best.mp4`.

**Argus bug found and fixed.** All 5 adopted cards were look cards (floor, walls, glaze, light). In every diagnosis,
the weak shatter came only 4th (F4), so the search never looked for a fracture card. The diagnosis ranked failures by
pixel area, and the floor won. The diagnosis prompt now has a **KEY-EVENT-FIRST** rule (`main.py`, `base_v62.py`): if
the task's key event (the shatter, the pour, the payoff) is weak, that is F1 regardless of its area in the frame. A
re-diagnosis of `r0_m2` with the fix gives F1 "destruction payoff weak" and F2 "destruction too small" (before: floor
/ corridor / light).
**Attempt 3** (`case3_vase_shatter`, dev GPU, 1 round, seeded from attempt 2's `r0_m2` and its library, run **after**
the key-event-first fix). The new diagnosis put the break first (F1 "the destruction payoff is not convincingly
brittle porcelain"), and this time the search returned three **fracture** cards instead of look cards:

| step | card (new search) | verdict |
|---|---|---|
| gate 0 | `bullet-contact-and-velocity-handoff-convergence` | look −1, motion +2, task +2, overall 0 → Pareto polish `g0_p` **ADOPT** +2 (motion/task +2) |
| gate 1 | `shared-rest-space-ceramic-fracture-surfaces` | **ADOPT** +2 (look +2, task +2) |
| gate 2 | `event-coupled-ceramic-dust-with-a-shared-clock` | **ADOPT** +2 (motion +2, task +2) |
| merge 1 | fracture surfaces onto `g0_p` → `r0_m1` | rejected (0 on all axes); best stays `g0_p` |
| merge 2 | dust onto `g0_p` → `r0_m2` | not finished: the runner's 3.5 h wall clock ended the run mid-render |

Watched in full (`g0_p`, `g1`, `g2`): a blue-and-white vase in a warm gallery. In every version the vase drifts
sideways almost weightlessly (about f36–110) and then crumples on impact into thin, flat chips (f115–165), followed by
~75 frames of static debris. The dust card leaves no visible dust. The teacher rates the right *kind* of change (+2
on motion/task), but the absolute look of the break is still well below the original best. So the fix steers the
search to the right problem, but one round does not reach the original's quality. **The shown result stays the
original `r1_m2`.** Logs: attempt 2 in `fresh/run/`, attempt 3 in `fresh/run3/`. Videos: `media/fresh_run_r0_vs_best.mp4` (attempt 2)
and `media/fresh3_run_r0_vs_best.mp4` (attempt 3: attempt-2 best vs `g0_p`).

## Files

- `task.md`: the brief, with machine paths written as `${ARGUS_*}`. `skill_library/`: the 4 verified cards.
- `original/scene/`: the scripts and NOTES.md of `argus_v64_vase_shatter_r1_m2`, with machine paths as `@ARGUS_*@`
  placeholders. Left out (see `_skipped.json`): `porcelain_pattern.png` (8.6 MB), which `paint_pattern.py`
  regenerates. The 128 MB `scene.blend` and 37 MB `physics_source.blend` are also not shipped.
- `original/run/`: `argus.log`, the diagnoses, the verdict for each gate and merge, the search cards, and telemetry.
- `media/`: side-by-side videos and contact sheets (`original_run_*` = the shown result; `fresh*_run_*` = the fresh attempts).

## Reproduce

```bash
examples/cases/vase_shatter/reproduce.sh            # dry run
examples/cases/vase_shatter/reproduce.sh --live     # fresh run (GPU + relay, ~3-4 h)
examples/cases/vase_shatter/reproduce.sh --scene /tmp/vase_scene
#   then:  $ARGUS_BLENDER -b --factory-startup -P make_scene.py -- all
```
`all` is the student's documented whole pipeline: pattern, geometry, rigid-body fracture, retime, the floor, camera
and gallery repairs, render workers and encode. It was not re-run in this pass.
