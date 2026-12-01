# Repair task (short)

This folder holds a previous attempt at the task in TASK_original.md: its code, its outputs in out/ and its NOTES.md.
A teacher measured the result and found this failure:

    D1 - dusk forest renders either pitch-black, flat neutral grey, or without atmospheric depth layers, and the street lamp lacks a warm misty halo

Below is a skill card from the team knowledge base for this kind of failure. Apply it to fix that failure in the
existing pipeline, without making anything else worse (all rules and outputs of TASK_original.md still hold).
Re-run the full pipeline so that every output in out/ is regenerated. You have about 36 minutes.
At the end, append to NOTES.md a section "Repair" saying what you changed and how you checked it.

# Dusk fir-forest snowfall skill library (verified scene, snow, lighting & physical snowfall cards)

## card: blue-hour-volumetric-fog-and-warm-lantern-pool
fixes: D1 - dusk forest renders either pitch-black, flat neutral grey, or without atmospheric depth layers, and the street lamp lacks a warm misty halo
when: lighting a winter fir forest at dusk (blue hour) around an old street lamp and bench
do:
1. World lighting: load a snowy/winter evening HDRI from the provided `assets_scenes/sky/` folder, desaturate it (~0.4) and multiply by a cool blue-hour tint `(0.55, 0.68, 1.0)` at strength `~0.55-0.65` so distant shadows read cool slate-blue (`B > G > R`).
2. Atmospheric fog: enclose the camera-to-forest corridor in a large homogeneous `Principled Volume` box (`150 x 150 x 30 m`, density `0.009-0.012`, anisotropy `0.55`) so fir tree ranks separate into misty blue depth layers and the street lamp produces a soft volumetric halo.
3. Practical street lamp (`street_lamp_01`) & bench (`painted_wooden_bench`): place a warm point/sphere light inside the lantern (`~600-700 W`, `2700 K`) plus a warm emissive lantern glass, casting an inviting warm amber pool onto the snow around the bench and nearby boulders.
4. Color management & optics: `AgX` view transform (`Medium High Contrast`); camera `f/2.2` depth-of-field focused near the street lamp so foreground falling flakes blur into soft bokeh circles.
check: measure mean RGB of frame 1 and frame 120: full-frame mean should sit in cool blue-hour dusk (`R ~60-90, G ~70-100, B ~85-115` with `B - R >= 15`), snow ground in `R ~100-130, G ~110-140, B ~130-160` from frame 1 onward, with warm amber light (`R > B + 35`) on the lantern and snow immediately beneath it.
sources: verified dusk scene lighting & measured blue-hour colour targets

## card: snow-laden-firs-boulders-and-trodden-winter-path
fixes: D2 - trees and rocks look like dark bare summer assets dropped onto a flat plane, or ground starts bare brown instead of winter snow
when: dressing a snowy fir forest with Poly Haven trees, boulders, and terrain
do:
1. Already-winter ground from t=0: build a displaced snow terrain (`snow_02` PBR textures + micro-glints) with a gentle trodden path curving toward the street lamp and bench, flanked by snow-capped foreground boulders/rocks (`1.5-4 m` from camera on left/center-left) and small snow-dusted saplings. Ground is 100% winter snow from frame 1 (never bare brown soil turning white).
2. Sky-exposed snow on fir branches: scatter ~350-500 fir trees (`fir_tree_01` variants, denser in background wedge, clearing around path & lamp). In the tree/branch/rock shader, mix a bright snow BSDF over the bark/needle material using up-facing world normal (`z > 0.20-0.55` with noise breakup) modulated by sky exposure (top/outer branches carry thick white snow; sheltered undersides stay dark pine green-blue).
3. Coupling with physical snowfall: as simulated 3D snowflakes land on the terrain, bench slats, lamp cap, and boulders over the 10 s, accumulate subtle fresh powder thickness on upward-facing supports without abrupt colour jumps.
check: render a close-up of the firs, bench, and foreground boulders: upper branch surfaces and boulder tops must be clearly snow-capped white-blue while branch undersides remain dark, and ground snow coverage is steady winter white from frame 1 to 240.
sources: verified winter forest dressing & precondition check

## card: dense-physical-3d-snowfall-with-wind-drag-turbulence-and-bokeh
fixes: D3 - snowfall is too sparse, looks like thin rain streaks, pops at boundaries, or lacks depth layers
when: simulating physical 3D falling snow in a 10 s forest shot
do:
1. Real 3D particle physics: simulate ~400k-900k 3D snow particles filling the camera view frustum (`x +-22 m, y -2..34 m, z -0.3..11 m`), pre-warmed (e.g. simulated for several seconds before frame 1 so flakes already fill all heights at `t=0.0s`, with continuous top/upwind emission). Integrate gravity, quadratic/linear air drag (terminal fall speed `0.7-1.45 m/s`), steady wind drift (`~1.0 m/s` + slow gust `0.5 sin(0.5 t)`), and 3D curl/turbulence flutter (`0.1-0.3 m` sway) per sub-step; deposit landed mass onto ground/bench/rock heightfields.
2. 3D flake geometry & material: instance small squashed icospheres (`radius 3.5-8.5 mm`, spinning gently) with a soft white-blue translucent snow material (`roughness 0.5`, slight transmission/subsurface) so flakes near the warm street lamp catch golden sparkles while foreground flakes (`1-3 m` from lens) render as soft out-of-focus bokeh discs under `f/2.2` DOF + subtle motion blur (`shutter ~0.45`).
3. Framing & camera push: camera ~1.6-1.75 m above the snowy path (`28-32 mm` lens), smoothly dollying forward a few metres toward the glowing street lamp and bench over the 10 s (240 frames) with focus tracking the lamp.
check: verify flakes are already dense across near, mid, and far depths at frame 1 (no empty sky in first seconds), near out-of-focus bokeh flakes and lamp-lit sparkles are visible, and camera smoothly pushes in across all 240 frames.
sources: verified 3D snowfall simulation & optics
