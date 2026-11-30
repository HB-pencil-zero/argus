# Case: helicopter take-off with rotor downwash (Argus v6.4, non-liquid)

**Task** ([task.md](task.md)): a 10 s, 240-frame shot of a rescue helicopter lifting off a meadow pad. The rotor
downwash must visibly push grass and dust, and the aircraft climbs away. Student: `gpt-6.1-sol` (Codex CLI) in the
fresh run. The original run used `astra_sub2` (`gpt-6-astra`).

## Original run (v6.4 runner, 2026-11-28, Zenith 4-GPU job)

Run: `argus_v64_helicopter`. Round 0 was seeded from the v6.2 delivery `argus_v62_helicopter_r0`. Best round:
`argus_v64_helicopter_r1_m2`.

| step | card | verdict |
|---|---|---|
| r0 gate | `sun-sky-and-optical-depth-separation` | **ADOPT**: look +2, task +2. The other two r0 cards were dropped by the search audit (see `original/run/search/`) |
| r1 gate 0 | `authored-landforms-and-clustered-meadow` | **ADOPT**: +2 |
| r1 gate 1 | `continuous-aircraft-shell-paint-and-glazing` | **ADOPT**: +2; merged as r1_m1 (ACCEPTED: look +2, motion +1) |
| r1 gate 2 | `shared-traveling-downwash-and-departure` | **ADOPT**: look/motion/task +2, best after gating; r1_m2 merges the last card (ACCEPTED +2) |

Why (teacher diagnoses):
- Round 0 had flat olive midday light, and its dust sheet was poorly revealed. The sun/sky card added a low
  golden-hour backlight and aerial depth.
- The sinusoidal hills and uniform grass carpet were replaced by authored landforms with clustered meadow and bushes.
- The aircraft looked inflated and toy-like, with stepped paint and an opaque cockpit. The shell card made one
  continuous shell with paint and glazing.
- The downwash was a smooth beige blanket that vanished without cause. The shared-airflow card drives a travelling
  dust layer that keeps flowing under the aircraft after lift-off.

Round 0 → best, watched frame by frame:
- Better: golden-hour light on a raised meadow. A visible tan dust sheet rolls out from under the skids (about frames
  32–143) and thins after lift-off, where round 0 had nothing airborne. The aircraft is cleaner and more solid, and
  the camera moves slowly down to look up at the climb.
- Still wrong: from frame 192 to 215 the aircraft leaves through the top-left edge and is cut off. Frames 216–239 are
  an empty pad. The dust is a thin translucent haze: no rolling lobes, no lofted debris, and the grass does not
  visibly bend. The trees look like low-poly cutouts.

## Fresh run from this repo (C11, 2026-11-29, Zenith PRO6000-96GB-4, GPU 2) — **packaged as the best result**

Command: `reproduce.sh --live` (zero start, the 4 verified cards above in the round-0 brief, 1 round, gate-parallel 2,
Pareto polish on). Student `gpt-6.1-sol`. Best round: `case_helicopter_takeoff_r0_m1`.

| step | card (found by a new search) | verdict |
|---|---|---|
| r0 | round 0 with the 4 seed cards | teacher: checks 2/2, quality 3/5 (simplified mountains, toy-like aircraft, amber ground-hugging downwash) |
| gate 0 | `botanical-crown-occupancy-and-irregular-edge-screen` | first try 167 frames, look +2 / task −2 → Pareto auto-polish `r0_g0_p` → **ADOPT** +2 |
| gate 1 | `evolved-ground-impact-flow-and-coherent-entrainment` | **ADOPT**: look/motion/task +2 (best after gating) |
| gate 2 | `functional-aircraft-openings-and-interior-occlusion-depth` | **ADOPT**: +2 |
| merge 1 | botanical card onto gate 1 → `r0_m1` | **ACCEPTED**: look +2, task +2 |
| merge 2 | aircraft-openings card onto `r0_m1` → `r0_m2` | rejected (overall 0); `r0_m1` kept |

Watched in full (every 3rd frame, plus the video):
- Round 0: a red-and-white RESCUE helicopter on a pad in a golden-hour meadow, rotor blur, tall grass in the
  foreground. The trees are sparse sticks and the downwash is weak.
- Best (`r0_m1`): the same shot, with clustered bushes and tree crowns behind the pad and a warm dust cloud that is
  entrained behind the aircraft as it lifts (from about f140). The low camera, shallow-DOF grass, haze and readable
  decal give a calm, cinematic take-off.
- Compared with the original best: the original has stronger, denser dust at the skids and a closer, more dramatic
  hero framing, but flatter light and a more toy-like aircraft. The fresh run follows the brief more closely (golden
  hour, grass DOF), so it is the packaged result. The original is kept for comparison.
- Still wrong: the aircraft is small in frame. The dust is a brownish haze, not rolling lobes, and the grass hardly
  bends. The aircraft leaves through the top of the frame at f204–216 and the last ~1 s is the empty pad with dust.
  The brief asks it to "climb out of frame", so this is by design, but the tail is long.
- Side note: the teacher diagnosis of `r0_m1` before merge 2 came back empty (`quality=None`, no failures). Merge 2
  therefore had no new feedback, and it was rejected.

Packaged: `fresh/scene/` (scripts + NOTES.md of `r0_m1`; self-contained, unlike the original) and `fresh/run/`.

## Files

- `task.md`, `skill_library/` (4 verified cards).
- `original/scene/`: the scripts and NOTES.md of `argus_v64_helicopter_r1_m2`, with `@ARGUS_*@` placeholders. This
  round is **not self-contained**. Its pipeline starts from preserved base `.blend` files (60–76 MB each, not
  shipped), and its physics caches lived on the RAM disk. A rebuild therefore needs the original workspace. The fresh
  run below is the self-contained way to reproduce this case.
- `original/run/`: `argus.log`, the diagnoses, the gate/merge verdicts, the search cards and telemetry.
- `fresh/scene/`, `fresh/run/`: the same for the fresh C11 run (the shown result); `reproduce.sh --scene DIR` unpacks
  these by default (`--scene DIR original` for the original round).
- `media/`: `helicopter_takeoff_r0_vs_best.mp4` (fresh run: round 0 | best, 1280x400 H.264) + contact sheet;
  `original_run_r0_vs_best.mp4` + sheet for the original run.

## Reproduce

```bash
examples/cases/helicopter_takeoff/reproduce.sh          # dry run
examples/cases/helicopter_takeoff/reproduce.sh --live   # fresh run (GPU + relay, ~3-4 h)
examples/cases/helicopter_takeoff/reproduce.sh --scene /tmp/heli_scene   # fresh r0_m1 scripts, paths filled in
#   then, inside that folder:  ARGUS_RENDER_GPUS=0,1,2,3 $ARGUS_PYTHON make_scene.py --pipeline
#   (needs python openvdb + numpy for the dust VDB bake; the original round additionally needs its base .blend)
```
