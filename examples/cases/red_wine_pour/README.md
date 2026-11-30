# Case: red wine pour (Argus v6.2, liquid)

**Task** ([task.md](task.md)): a 10 s macro shot of ruby wine pouring from a crystal decanter into a Bordeaux glass,
with a real Mantaflow FLIP simulation, crystal and wine optics, and cellar lighting. The original run used the
`astra` backend (`gpt-6-astra`, Codex CLI) with the v6.2 runner. The fresh run below uses `gpt-6.1-sol`.

## Original run (v6.2 runner, 2026-11-26)

Run: `argus_v62_red_wine_pour`, zero start, gate-parallel 3. All three round-0 gates were ADOPTED against round 0:

| gate | card | verdict |
|---|---|---|
| r0_g0 | `hero-scale-composition-with-layered-cellar-depth` | **ADOPT**: look +2, overall +2 |
| r0_g1 | `resolved-tangential-pour-and-auditable-settling` | **ADOPT**: look +2, motion +2 (the teacher's ranking put this one first) |
| r0_g2 | `neutral-wine-interface-and-verified-caustic-lighting` | **ADOPT**: look +2, task +1 |
| merge m1 | g2's card applied onto g1 | REJECTED: checks 4→2, −2 on every axis |

After that the run was cut off (no round 1). The teacher's ranked best was `r0_g1`. **This case ships `r0_g0`**, the
round the orchestrator scored highest after watching the full video (3.80/5; the 11-27 frame-by-frame review gave
3.5). Both are single-card improvements on the same round 0.

Why the composition card won (teacher diagnosis of round 0): the glass was small and nearly centred, with an exposed
tabletop boundary and a large empty stage. The procedural oak dominated the frame. The card brings the camera to hero
scale and layers the cellar depth behind the glass.

Round 0 → best, watched:
- Better: the glass fills the frame and the backlit ruby stream and bowl glow. Round 0 was a small glass far away in
  an orange-lit room.
- Still wrong: in the last few frames the decanter is empty but still tilted in place, and the glass reflections
  turn whitish. Motion after the pour is limited. Late in the pour (about f150 on) the wine in the bowl has a
  lumpy, bubbly surface instead of a smooth meniscus, and the glass ends filled close to the rim.

## Fresh runs from this repo (C11, 2026-11-29) — the original `r0_g0` stays the shipped result

**Attempt 1** (`case_red_wine_pour`, the flags of `reproduce.sh --live` with the then-default `SEED_MODE=round0`, dev GPU 0). The 3
seed cards went into the round-0 brief. Log: `fresh/first_attempt_argus.log`.
- Round 0 took 65 minutes. Teacher: quality 2/5, F2 "the timeline is essentially a held tableau". Telemetry
  `still_fraction` was 0.996. When watched, the glass top was cut off by the frame and nothing poured.
- g0 (`fail-closed-mantaflow-cache-delivery`): 0 frames, reject. g1 and g2 scored +2 on every axis but were
  **rejected by real vetoes**: `abrupt_visual_pop` 7.79 > 6, and `substance_continuity` (the stream was colourless or
  peach while the vessels were red). The vetoes were right. The real problem was an overloaded round 0: one student
  had to do 3 cards plus a FLIP pour inside 48 minutes.
- **Fixes:** (1) The `camera_probe` vessel regex missed "Bordeaux crystal" glass, so the glass was framed as a plain
  mesh. Its liquid regex also matched "wine rack shelf". Both are fixed, and the telemetry subject strip is fixed the
  same way. (2) There is a new `--seed-mode gate`, which this case now uses (`SEED_MODE=gate` in `reproduce.sh`):
  round 0 is a plain zero-start student, and each seed card is then tested as its own round-0 gate. (3) The first
  gate-mode run crashed because `search_r0/` was never created when the search was skipped. Fixed with `makedirs` in
  `main.py`/`base_v62.py`.

**Attempt 2** (`case2_red_wine_pour`, `--seed-mode gate`, dev GPU 1). Log: `fresh/run/argus.log`.

| step | card | verdict |
|---|---|---|
| r0 | plain zero start | checks 3/3, quality 3/5 (F1 luxury-cellar look, F2 softbox reflection) |
| gate 0 | `hero-scale-composition-with-layered-cellar-depth` | **ADOPT** +2 (look +2, task +2); best after gating |
| gate 1 | `resolved-tangential-pour-and-auditable-settling` | **ADOPT** +2 (look +2, motion −2) |
| gate 2 | `neutral-wine-interface-and-verified-caustic-lighting` | REJECT (checks 3→2, task −2) |
| merge 1 | gate-1 card onto g0 | not judged: the student timed out (rc 124) and the runner's 3.5 h wall clock ended the run |

Watched in full (`media/fresh_run_r0_vs_best.mp4`):
- Round 0, gate mode: a real continuous pour from the decanter into the glass, with the glass filling over f0–175.
  That is much better than attempt 1's static tableau, so gate mode fixes the overloaded round 0. Defects: the
  decanter is cut off at the top of the frame, the wine looks pinkish and fizzy in the bowl, there is a harsh white
  pool of spot light on the table, and the glass is small.
- Best `case2_r0_g0` (cellar-depth card): a darker cellar with candles, and the white pool is gone. But the wine is
  still pink and fizzy, the glass is filled to the rim, and the decanter is still cut off at the top.
- Gate 1 splashes over the rim at f9–30 and also fills the glass to the rim.
- Verdict: **the original `r0_g0` (deep red wine, moderate fill, hero framing) looks better**, so `media/` shows the
  original. The teacher's choice of `g0` matches my viewing. The remaining gap is wine colour and fill level. The
  library has no card for those yet.

## Files

- `task.md`, `skill_library/` (3 cards: the composition, pour/settling and interface/caustics cards).
- `original/scene/`: the scripts and NOTES.md of `argus_v62_red_wine_pour_r0_g0`, with `@ARGUS_*@` placeholders. The
  25 MB `.blend` files and the Mantaflow caches (RAM disk) are not shipped; `make_scene.py -- pipeline` rebakes them.
- `original/run/`: `argus.log`, the round-0 diagnosis, the 3 gate verdicts, the search cards and telemetry.
- `fresh/`: evidence from the C11 fresh runs (`run/` = attempt 2, `first_attempt_argus.log`).
- `media/`: side-by-side video and contact sheet of the original run (`original_run_*`) and of the fresh run (`fresh_run_*`).

## Reproduce

```bash
examples/cases/red_wine_pour/reproduce.sh          # dry run
examples/cases/red_wine_pour/reproduce.sh --live   # fresh run (GPU + relay, ~3-4 h)
examples/cases/red_wine_pour/reproduce.sh --scene /tmp/wine_scene
#   then:  $ARGUS_BLENDER -b -P make_scene.py -- pipeline   (build, bakes, finalize, render, encode; not re-run here)
```
