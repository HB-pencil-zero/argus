# Teacher experience cards (kitchen sink) - from the teacher's own build of this exact shot (v1-v3).

## card: leak-proof-flip-setup-for-a-basin
fixes: T1 - water leaks through the basin walls or drain, or the stream rate is wrong
when: Mantaflow (Blender FLIP) liquid filling and draining a thin-walled container
do:
1. Never use the thin render mesh as the obstacle. Build a SOLID obstacle: a block covering the counter footprint
   minus the basin cavity (boolean) minus a drain bore; hide it from render. Thin shells leak at FLIP resolution.
2. Domain: tight box around basin + faucet stream only (small domain = higher effective resolution). Resolution ~176
   (an 80 preview is fine for timing tests), mesh_scale 2, smoothen 2/2, particle radius ~1.6, flip_ratio ~0.97.
3. Inflow = a small cylinder INSIDE the spout (r ~10 mm, height ~6 mm), initial velocity ~1 m/s downward,
   surface_distance 0 (the default 1.5 cells outside the mesh silently inflates the flow), keyframe use_inflow on/off
   for the tap timeline.
4. Fixed substeps (timesteps_min = timesteps_max = ~8): Mantaflow refills the inflow volume every substep, so variable
   substeps change the flow rate.
5. Drain: an OUTFLOW cylinder inside the bore below the basin; the pop-up stopper is an animated COLLISION effector
   (subframes 1) that lifts to open the drain.
   Keep the stopper real-sized: a disc the size of the drain opening (~4-5 cm across, 1-2 cm thick) that lifts only
   ~1.5-2.5 cm. Round-1 evidence: an oversized stopper raised high above the water read as a floating plate.
6. Optional whitewater (spray, foam, bubbles) rendered as small instanced droplets; FLIP particles themselves are
   viewport-only.
check: bake at res 80 first; water volume rises steadily while the tap is on (count liquid mesh volume per frame),
nothing below the counter except inside the bore, stops rising when the tap is off, falls after the stopper lifts.
sources: teacher's own runs (kitchen-sink build_scene.py v3)

## card: materials-and-light-for-a-kitchen-sink
fixes: T3 - water looks grey/opaque, steel looks like plastic, scene too flat
when: rendering water in steel with Cycles
do:
1. Water: Principled, transmission 1, IOR 1.333, roughness ~0, slightly blue-tinted absorption; smooth shading on the
   liquid mesh.
2. Steel basin: metallic 1, roughness ~0.22, anisotropic ~0.6 with a brushed-noise tangent; chrome faucet: metallic 1,
   roughness ~0.05.
3. Counter: dark charcoal quartz with fine light speckles (noise-thresholded speckle map), roughness ~0.35.
   Wall: white subway tiles with grout.
4. Light: the provided HDRI (blinds) as world, plus a soft rectangular area light on the window side (~150 W,
   1.2 x 0.8 m, slightly warm) tracking the basin.
5. Render: Cycles GPU, 128-256 spp with adaptive sampling + denoiser, transmission/transparent bounces 16, glossy 8,
   AgX view with "Medium High Contrast" look.
check: still at the full-basin moment: clear water with visible bottom and refraction, bright speculars on chrome,
speckles readable on the counter.
sources: teacher's own runs

## card: render-while-baking
fixes: T4 - runs out of time: bake then render sequentially does not fit
when: long fluid shots on a fixed time budget
do:
1. Bake the cache to a fast disk ($TMPDIR) in one Blender process while two render workers (one per GPU, or two on
   one GPU) follow behind the bake, each rendering every 2nd frame once that cache frame exists.
2. Render workers skip frames already on disk and write to a temp name then rename, so restarts are safe.
3. Budget: preview at res 80 / 32 spp for timing, then the final bake + render.
check: frames appear while the bake is still running; all 444 frames finish inside the budget.
sources: teacher's own runs (run_final2.sh)

## card: tell-the-water-story-with-the-camera
fixes: T2 - the water, the actual subject, is small or hard to see; the drain is never shown
when: a fill-then-drain sink shot
do:
1. Two beats at 24 fps, 15-20 s: tap opens early (~0.5 s), basin fills to ~2/3 by ~10 s, tap closes, the stopper lifts,
   water drains with a swirl until nearly empty at the end.
2. Filling: a low angle that shows the faucet, the falling stream and the rising level together; draining: cut to a high
   angle looking down into the basin at the drain, so the swirl and the falling level read.
3. The basin and water fill most of the frame; props are fine but stay secondary. A slow camera move (orbit a few tens of
   degrees) helps the refraction read.
check: on your contact sheet the stream, the splash, the level and the drain swirl are each clearly visible at their beat.
sources: teacher's own runs

## card: what-good-sink-water-looks-like
fixes: T5 - the water is faked (shape keys / animated planes): nearly invisible, no splash, no turbulence, the swirl is drawn
when: any liquid shot; use it as the target while you check your own frames
do:
1. The water must be a real liquid simulation (Mantaflow FLIP); hand-animated meshes or shape keys are not accepted.
2. While filling: a continuous clear stream, a splashing impact zone with foam/bubbles, a lively churning surface that
   reflects and refracts the steel; the level rises at a steady rate.
3. Clear water: the basin bottom is visible through it, bent by refraction; bright highlights on the surface.
4. Draining: the level falls, a real vortex forms over the drain, the last water runs out of the corners.
check: render stills at the full-basin moment and mid-drain; the water is obvious at first glance (a viewer can point to
the surface), not a faint tint; list the liquid volume per second in NOTES.md (rises, plateaus, falls).
sources: teacher's own result (kitchen-sink v3)
