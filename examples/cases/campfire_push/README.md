# Case: campfire in a pine clearing at twilight (Argus v6.2, volumetric fire + smoke)

**Task** ([task.md](task.md)): a 10 s, 240-frame shot (slow push-in) of a stone-ringed campfire in a pine clearing at
twilight. It needs real Mantaflow fire and smoke, drifting embers, and warm firelight against a cool blue forest. The
student writes `make_scene.py`, bakes the gas simulation and renders it. The teacher judges every gate.

## Original run (v6.2 runner, 2026-11-26, dev GPU)

Run: `argus_v62_campfire_push`, student `gpt-6-astra`, 2 rounds, gate-parallel 3. Round 0 was seeded from an earlier
v6 delivery (`argus_v6_campfire_astra_r1_m1`). Best round: `argus_v62_campfire_push_r1_m1`.

| step | card | verdict |
|---|---|---|
| r0 gate 0 | `layered-forest-corridor-and-foreground-anchor` | **ADOPT**: look +2, task +1 |
| r0 gate 1 | `sculpted-floor-and-consumed-fuel-bed` | **ADOPT**: look +2, task +2 |
| r0 gate 2 | `resolved-fuel-pockets-and-separated-smoke-transfer` | **ADOPT**: look/motion/task +2 (best after gating) |
| r0 merges | gate 1 card, then gate 0 card → `r0_m1`, `r0_m2` | both **ACCEPTED** (+2; merge 1 also lifted checks 3→5) |
| r1 gate 0 | `scan-based-hearth-silhouette-replacement` | **ADOPT**: look +2, motion −1 |
| r1 gate 1 | `directional-twilight-through-canopy` | ADOPT with overall 0 (look 0); weakest card in the library |
| r1 gate 2 | `collision-constrained-regenerable-fire` | **ADOPT**: look/motion +2 (best after gating) |
| r1 merge 1 | hearth card onto gate 2 → `r1_m1` | **ACCEPTED**: look +2, task +1 |

Why (teacher diagnoses in `original/run/diagnoses/`):
- Round 0 was one broad, soft flame blob on a tidy stack of straight logs. The floor was a flat sheet and the forest a
  dark backdrop. The fuel-pocket card splits the fire into separate pockets above glowing coals, with smoke that
  leaves the flames and drifts.
- The floor/fuel-bed card sculpts the ground and turns the logs into a partly consumed bed. The forest-corridor card
  layers trunks into depth and adds a foreground anchor.
- The hearth card replaces the angular ring stones with scanned mossy rock silhouettes. The collision card keeps the
  flames from passing through the logs and keeps the simulation regenerable.

Round 0 → best, watched frame by frame:
- Round 0: an orange flame cone on a neat log pile inside a ring of identical blocky stones. The ground is a uniform
  rust-coloured sheet and the trees are a flat wall.
- Best (`r1_m1`): a ring of mossy, irregular stones and charred logs, with several flame tongues that flicker and lick
  sideways, a smoke column and many embers drifting up into a blue, misty pine forest. The warm/cool contrast is
  strong and the light on the stones flickers.
- Still wrong: the push-in is very slight, so the camera reads as almost static. The flames are soft, without fine
  tongues. The clearing floor fills the lower half of the frame and is plain. Some logs are long and straight.

## Fresh runs from this repo (C11, 2026-11-29, dev GPU) — the original stays the shown result

**Attempt 1.** Command: `reproduce.sh --live` with the 48/45-minute budgets that every case used at the time (zero start, the 6
cards above in the round-0 brief, 1 round, gate-parallel 2). Log: `fresh/run/argus.log`.

| step | card | result |
|---|---|---|
| r0 | round 0 with the 6 seed cards | hit the 48-min wall while rendering: 161/240 frames. Teacher: checks 2/2, quality 3/5, F5 = "only 161 frames" |
| gate 0 | `ecologically-correlated-raised-duff-islands` | reject −2 (172 frames, timed out mid-render) |
| gate 1 | `cache-safe-flame-field-and-wavelet-gate` | reject: 0 frames. The student re-baked Mantaflow and timed out (rc 124) |
| gate 2 | `directional-displaced-char-shell` | not finished: the runner's 3.5 h wall clock ended the run |

What the first ~25 rendered frames show (the only part encoded before the deadline): a decent twilight pine clearing,
with a warm fire on a log bed and embers against the blue forest. That is the same look as the original round 0→1.
Nothing in this run reached the original best, so **`media/` shows the original run**.

**Cause and fix.** Mantaflow fire plus smoke means a bake and then a volumetric render. On a shared dev GPU this
does not fit in 45–48 minutes, and every gate re-bakes. The original v6.2 run got past this only because round 0
was seeded from a finished bake. `reproduce_case.sh` now takes per-case budgets (`R0_MIN`, `GATE_MIN`, also
`ARGUS_R0_MIN`/`ARGUS_GATE_MIN`/`ARGUS_IMPROVE_MIN` from the environment). This case sets 90/75 minutes; attempt 2 re-tests it.

**Attempt 2** (`case2_campfire_push`, `reproduce.sh --live` with the 90/75-minute budgets, dev GPU, 1 round). Log: `fresh/run2/argus.log`.

| step | card | result |
|---|---|---|
| r0 | round 0 with the 6 seed cards | **240/240 frames within budget** (the budget fix works). Teacher: checks 3/3, quality 3/5, F1 "the central action does not read as convincing crackling fire" (key-event-first), stillness rubric fired (still_fraction 0.51) |
| gate 0 | `wavelet-fire-detail-with-cache-path-verification` | reject −2 on all axes (240 frames) |
| gate 1 | `ecological-litter-mats-over-independent-grass-scatter` | reject −2 (look −2, motion −2) |
| gate 2 | `selective-smoke-transport-and-fire-bounce-relay` | launched at 3 h 44 min. It could not finish its 75-min budget before the 4 h wall clock, so I stopped the run |

Round 0, watched in full: a static camera on a dark twilight pine clearing, with embers rising against the blue
forest. But the fire is **one overexposed two-lobed blob** sitting on top of the logs, with a bright flare around
f104–122, no smoke column and only a faint stone ring. That is clearly below the original best, which has separate
flame tongues, a smoke column and a mossy hearth.

Gates, watched in full: gate 0 gives the same two-lobed blob with a few wispy smoky edges, not clearly worse than
round 0 (the −2 looks harsh), but nowhere near the original. In gate 1, from about f112 the fire bursts into a huge
grainy, glittering cloud spreading over the clearing, so its reject is right. `media/fresh2_run_r0_vs_original_best.mp4`
puts the fresh round 0 next to the original best.

**Why the fresh run falls short.** The original best is the product of 2 rounds, 6 adopted cards and 3 merges, built on a round 0
seeded from an earlier finished delivery. A fresh run starts from nothing and gets only 1 round here, and Mantaflow
gates are slow enough that only 2–3 cards can be tested in a 4 h window. The 6 seed cards help round 0 (warm/cool
contrast, embers, forest depth), but they do not by themselves produce a convincing flame. Fixing the flame needs the
gates. **The shown result stays the original `r1_m1`.**

## Files

- `task.md`, `skill_library/` (6 verified cards from the original run).
- `original/scene/`: the 150 scripts and NOTES.md of `argus_v62_campfire_push_r1_m1` (`@ARGUS_*@` placeholders).
  `waveletNoiseTile.bin` (24 MB, a Mantaflow noise cache) and the `.blend`/VDB caches are not shipped. The round grew
  from earlier deliveries (seeded round 0), so a rebuild needs the base files of the original workspace.
- `original/run/`: `argus.log`, diagnoses, gate/merge verdicts, search cards, telemetry.
- `media/`: side-by-side videos and contact sheets (`original_run_*` = the shown result; `fresh*_run_*` = the fresh attempts).

## Reproduce

```bash
examples/cases/campfire_push/reproduce.sh            # dry run
examples/cases/campfire_push/reproduce.sh --live     # fresh run (GPU + relay, ~3-4 h)
examples/cases/campfire_push/reproduce.sh --scene /tmp/campfire_scene [fresh|original]
```
