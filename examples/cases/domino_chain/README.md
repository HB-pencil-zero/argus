# Case: domino chain (Argus v6.4, non-liquid)

**Task** ([task.md](task.md)): a 10 s, 240-frame Cycles shot of a long domino spiral on a tabletop that topples as a
real Bullet rigid-body chain and ends with a marble rolling into a cup. The student (`gpt-6.1-sol`, Codex CLI) writes
`make_scene.py`, bakes the physics and renders the frames. The teacher judges every gate.

## Original run (v6.4 runner, 2026-11-28, Zenith 4-GPU job)

Run: `argus_v64_domino`. Round 0 was seeded from the v6.2 delivery `argus_v62_domino_r0`, and the run had 2 rounds
with gate-parallel 2. The best round is `argus_v64_domino_r0_g0_g0`.

| step | card | verdict |
|---|---|---|
| r0 gate 0 | `orientation-stable-teal-reflection-design` | **ADOPT**: checks 1→2, look +2, task +2 |
| r0 gate 1 | `screen-space-wave-follow-and-trigger-payoff` | reject: 0 frames (relay HTTP 413 in the student loop, not the card) |
| r0 gate 2 | `macro-wood-correlated-pore-and-finish` | reject: overall 0 |
| r1 gate 0 | `distorted-fiber-walnut-reflectance` | **ADOPT**: look +2, task +1 |
| r1 gate 1 | `motivated-depth-plane-lighting` | reject: 0 frames (relay HTTP 413) |
| r1 gate 2 | `supported-terminal-energy-transfer` | reject: overall 0 |

Why the teacher adopted the two cards (from `original/run/diagnoses/` and `original/run/verdicts/`):
- **Teal reflection design.** In round 0, long stretches of falling teal tiles turned pale grey or white under broad
  grazing reflections, so the wave looked as if it changed material. The substance-continuity check vetoed this
  (checks 1/2). After the gate, the tiles keep their teal colour while they rotate, and checks pass 2/2.
- **Walnut reflectance.** The tabletop read as orange plastic with regular stripes. The card replaces it with one
  metre-scale deformation field that drives the albedo, pores and a signed fibre tangent for anisotropic reflection.
  The result is walnut with fine irregular grain and a soft sheen.

Round 0 → best, watched frame by frame:
- Better: the first tiles tip and lean instead of sliding flat. The camera makes one slow orbit of the spiral, where
  round 0 swung hard about every 8 frames. Motion blur is moderate, the cup and marble are set up early, and the
  walnut table looks real.
- Still wrong: 168–191 is a fast, low push with heavy blur. The fallen rings read as rigid ribbons without gaps
  between tiles. 200–215 is a fast swing past the books, and the last 8 frames are nearly static.

## Fresh run from this repo (C11, 2026-11-29, Zenith PRO6000-96GB-4, GPU 0) — **packaged as the best result**

Command: `reproduce.sh --live`, i.e. `argus.runner.main --exp case_domino_chain --library examples/cases/domino_chain/skill_library/skills.json`
(zero start: no seed round; the 2 adopted cards above go into the round-0 student's brief), 1 round, gate-parallel 2.
Student `gpt-6.1-sol`. Best round: `case_domino_chain_r0_m1`.

| step | card (found by a new search) | verdict |
|---|---|---|
| r0 | round 0 with the 2 seed cards | teacher: checks 2/2, quality 3/5 (tabletop dominates, brown-on-brown light) |
| gate 0 | `measured-event-three-plane-camera` | reject: 0 frames. The student loop died on relay HTTP 413 after 14 min; `argus/students/student.sh` now retries (fix below) |
| gate 1 | `conditional-endpoint-contact-and-convergence` | **ADOPT**: look/motion/task +2 |
| gate 2 | `delivery-visible-manufactured-hero-geometry` | **ADOPT**: look +2, task +2 |
| merge 1 | gate 2 card onto gate 1 → `r0_m1` | **ACCEPTED**: +2 |

Watched in full (every 3rd frame, plus the video):
- Round 0 is already a clean teal spiral on walnut with a lamp-lit background, a slow orbit and readable tile pips.
  The ending is weak: the marble rolls past a tipped cup that sits small in the frame.
- Best (`r0_m1`): the same chain, but the end is the payoff. From about f180 the camera tracks the marble down a
  rail into a large white cup, and the marble is visible inside the cup at f228–237. The cup and tiles read as
  real manufactured objects.
- Still wrong: a blurry white cup edge crosses the foreground corner at f125–132. The cup lies tipped on its side
  rather than standing. As in the original run, the fallen rings read a little as rigid ribbons.
- Verdict: **as good as or better than the original best**, mostly because of the clear ending. This is the result in `media/`.

Packaged: `fresh/scene/` (`make_scene.py` + NOTES.md of `r0_m1`, self-contained: it builds the scene, bakes Bullet
and renders) and `fresh/run/` (log, diagnoses, verdicts, search cards, telemetry, the 2+2-card library).

## Files

- `task.md`: the brief, with machine paths written as `${ARGUS_ASSETS}` / `${ARGUS_BLENDER}` / `${ARGUS_PYTHON}`.
- `skill_library/`: the verified library of the original run (`skills.json` + `verified_library.md`). Each card stores
  its source quotes, the gate verdict and the round it was verified on.
- `original/scene/`: every script and the NOTES.md of the original best round. Machine paths are placeholders
  (`@ARGUS_BLENDER@`, …); `reproduce.sh --scene DIR` fills them in. `_skipped.json` lists the files left out (none
  for this case). The 490 MB `scene.blend` and the generated 12k walnut maps are not shipped; `make_scene.py`
  regenerates them.
- `original/run/`: `argus.log`, the teacher diagnosis for each round, the verdict JSON for each gate (pairwise judge
  in both orders, blind reviews, rubric results), the candidate cards found by search, and the telemetry for round 0
  and the best round.
- `fresh/scene/`, `fresh/run/`: the same for the fresh C11 run (the shown result); `reproduce.sh --scene DIR` unpacks
  these by default (`--scene DIR original` for the original round).
- `media/`: `domino_chain_r0_vs_best.mp4` (fresh run: round 0 | best, 1280x400 H.264) + contact sheet;
  `original_run_r0_vs_best.mp4` + sheet for the original run.
- `reproduce.sh`: see below.

## Reproduce

```bash
examples/cases/domino_chain/reproduce.sh            # dry run: what a fresh run would hand the student (no calls)
examples/cases/domino_chain/reproduce.sh --live     # the fresh run C11 tested (GPU + relay, ~3-4 h)
examples/cases/domino_chain/reproduce.sh --scene /tmp/domino_scene   # original best-round scripts, paths filled in
#   then, inside that folder:  $ARGUS_BLENDER -b -t 8 -P make_scene.py -- --deliver
```
In this pass, `--scene` was checked only up to materialising the scripts. The full rebuild (`--deliver`: build, walnut
maps, Bullet bake, 4 OPTIX workers on GPUs 0–3, encode) is the student's documented command and was not re-run.
