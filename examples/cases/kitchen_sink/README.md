# Case: kitchen sink fills, then drains (teaching run, 2026-11-21)

**Task** ([task.md](task.md), also `tasks/kitchen_sink.md`): a 15-20 s Cycles shot of a kitchen sink. Water runs from
the tap and fills the basin, then the plug is pulled and the basin drains. The water must be a real Mantaflow liquid
simulation. Student: GPT-6 Astra (Codex CLI). Teacher: a separate model instance that judged every round with four
checks: real simulation, water visible, fills and drains, plug looks real.

![round 0 | round 1 | round 2](rounds_side_by_side.mp4)

## What happened, round by round

| round | skill cards given to the student | teacher's checks | what the video shows |
|---|---|---|---|
| [r0](rounds/r0/) | none | 3 of 4 fail | real Mantaflow fill and drain, but the water is faint and hard to see, and the stopper is carried off onto the counter |
| [r1](rounds/r1/) | 5 cards ([round1_cards.md](skill_library/round1_cards.md)) | 1 of 4 fails | clear water, fills and drains through a real outflow; the stopper is far too large and reads as a plate floating above the water |
| [r2](rounds/r2/) | the same 5 cards, revised after r1 ([round2_cards.md](skill_library/round2_cards.md)) | 4 of 4 pass | real-sized pop-up stopper, the basin fills, then drains to a shallow film; top-down camera on the drain |

The five cards are: leak-proof FLIP setup for a basin, materials and light for a kitchen sink, render while baking,
tell the water story with the camera, and what good sink water looks like. After round 1 the teacher revised the
first card with the evidence "an oversized stopper raised high above the water read as a floating plate", and
round 2 fixed exactly that. Each round's `NOTES.md` is the student's own account: what it built, how it measured the
water volume, and what is still wrong.

Remaining defects in r2, from its NOTES and our viewing: the drain swirl is modest; the basin does not reach the
two-thirds depth target; about 0.45 L stays behind as a shallow film; there is no whitewater; the film is silent.

## Provenance (read this before citing the case)

This run used the earlier **teaching pipeline** that preceded the runner in this repo. The verification loop is the
same: a round is judged by the teacher, and cards are kept and revised only on the evidence of the next round.
**The cards themselves did not come from web search.** They came from the teacher's own build of this shot (see
`sources:` in each card). The supplementary video's web-search scene for the sink is a re-enactment and is labelled
as one. To see Argus find its own cards for this task, run `--live-zero` below.

The cards are also provided as `skill_library/skills.json` in the format the runner reads.

## Reproduce

```bash
set -a; . workspace/argus.env; set +a            # from scripts/setup_workspace.sh
python scripts/fetch_assets.py                    # sink/blinds_4k.hdr (Poly Haven, CC0)
bash examples/cases/kitchen_sink/reproduce.sh                 # dry run with the 5 cards (no model calls, no GPU)
bash examples/cases/kitchen_sink/reproduce.sh --render r2     # rebuild the r2 film from its own make_scene.py
bash examples/cases/kitchen_sink/reproduce.sh --live          # Argus run, round 0 seeded with the 5 cards
bash examples/cases/kitchen_sink/reproduce.sh --live-zero     # Argus run from an empty library (search finds the cards)
```

`--render` reruns the delivered pipeline exactly as the student wrote it, with Blender and the HDR taken from
`ARGUS_BLENDER` / `ARGUS_ASSETS` instead of the original server paths. That is the only change. Fluid caches go to
`/dev/shm` when it has at least 25 GB free, otherwise to `<dir>/tmp`. The Mantaflow bake at resolution 160 plus the
render takes about 1.5-2.5 h on one GPU, and the result is in `<dir>/out/video.mp4`.

Tested 2026-11-30 from a fresh clone on one RTX PRO 6000 (Blender 4.5.10): about 1.5 h end to end, 444 frames, the
script's own water audit gave peak 5.1321 L and final 0.4506 L, identical to the original run's NOTES. Against
`rounds/r2/video.mp4` the per-frame PSNR is 39.4 dB at worst, 40.1 dB on average (the repo copy is downscaled to
960 x 540 and re-encoded, which accounts for most of that gap). FLIP simulation is not guaranteed bit-exact on other
GPUs or Blender versions, so there expect the same shot with small differences in the splashes.

## Files

```
task.md                     the brief the student got (server paths replaced by ${ARGUS_*})
rounds/r{0,1,2}/            make_scene.py (the whole pipeline), TASK.md (brief + cards for that round), NOTES.md, video.mp4
rounds_side_by_side.mp4     the three rounds in sync
skill_library/              round1_cards.md, round2_cards.md (as the teacher wrote them), skills.json (runner format)
reproduce.sh
```
