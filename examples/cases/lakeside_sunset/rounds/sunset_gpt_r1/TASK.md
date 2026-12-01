# Task: sunset over a lake on a windy evening

Make a 10 s video (fixed camera) of a sunset over a wide lake on a windy evening: the sun low over the far shore,
clouds drifting across the sky, the water surface and the grass in the foreground moving in the wind. Clouds must be
real 3D volumes and the motion of water and grass must come from the wind, not from a moving image.

Assets (read only): `__ARGUS_ASSETS__/sky/` - Poly Haven models (grass,
trees, rocks, ...), textures and HDRIs (models/<name>/ hold .blend or .gltf files with textures). Use whatever you need.

Output in this folder: `make_scene.py` (the whole pipeline), `out/scene.blend`, `out/frames/0001.png ... 0240.png`
(1280 x 720, 24 fps, 10 s) and `out/video.mp4` (ffmpeg, libx264, yuv420p).

Rules: work only inside this folder (and read the assets named above); do not look at any other folder on this
machine. Blender: `__ARGUS_BLENDER__` (headless, `-b -P script.py`), Cycles on the GPU in
CUDA_VISIBLE_DEVICES (shared with other jobs). Python: `__ARGUS_PYTHON__` (numpy, opencv). Temporary files and
caches go to $TMPDIR (the root disk is full). You have about 150 minutes in total, including rendering: plan so all
frames finish. Look at your own frames to judge your work. At the end write NOTES.md: what you did, how you checked
it, what is still wrong.

# Skill library

Start from scratch in this folder (there is no previous attempt to patch). The cards below come from three sources: the teacher's own experience on this exact task, a method-level search of papers and practitioner write-ups, and cards from earlier rounds that the teacher tested. Where cards overlap, the teacher's cards give the concrete settings that worked here. Apply EVERY card whose `when:` precondition matches this scene (skip cards for dogs or sinks); for each card write in NOTES.md how you applied it and the result of the card's check.


## card: rig-a-scanned-mesh-without-tearing
fixes: T1 - a reconstructed mesh deforms with tears and blobs, legs bend like rubber
when: rigging a single scanned/reconstructed mesh (UV seams split its vertices) in Blender headless
do:
1. Bones: pelvis, 3 spine, neck, head, 2 per ear, 4 tail, and per leg upper + lower with a 2-bone IK target and pole.
   No separate paw bone (copy-rotation paws flattened the feet); the IK target is the paw.
2. Weld a COPY of the mesh by distance (seams split vertices: 8355 -> 6766 here), compute automatic (bone heat)
   weights on the copy, then copy the weights back to the original by nearest position. Heat weights on the
   split mesh tear it open along the seams.
3. Check every vertex got weights; make the face around eyes/nose rigid to the head bone.
4. Place joints from the mesh itself (leg columns, shoulder/hip heights), not guessed numbers.
check: pose extremes (crouch, full reach, legs tucked) and measure edge stretch vs rest: < ~1.5x everywhere, no
vertex left at the origin, no seam opening.
sources: teacher's own runs on this mesh (rig v2)

## card: fur-as-hair-curves-carried-by-the-deformed-mesh
fixes: T2 - the dog looks like a smooth plastic toy; the real dog is fluffy
when: giving a scanned animal real fur in Blender (Cycles) without hand grooming
do:
1. Make a SEPARATE hair-curves object (Curves) with a Geometry Nodes tree; curves joined onto the mesh object render
   as legacy curves and are invisible.
2. Distribute ~250k roots on the REST mesh (store rest position as an attribute), then carry each root to the
   deformed mesh every frame with Sample Nearest Surface / Sample UV Surface. Sample the root normal BEFORE moving it.
3. Strand: length ~2-4 cm (shorter on face/legs), radius ~0.0003, some droop and wiggle/noise for clumps,
   colour from the albedo texture at the root, slightly darker roots. Principled Hair BSDF or a hair-tuned material.
4. Faces of a reconstructed mesh are partly inward: orient fur away from the nearest body bone (ray-parity flips only
   on the face front). Inward fur = bald holes.
5. Eyes and nose: built as described in the eye and face cards (not plain glossy spheres); delete fur roots inside them
   nodes, a vertex mask misses roots on faces that straddle the edge), shorten fur around them.
6. Fix local defects locally: global retuning (lifting all dark texels, finer droopier fur) turned it into a plush toy.
check: still render at 64 spp: no bald patches, fur follows the body in a crouch and in flight, eyes read as in the photos (see the eye card).
sources: teacher's own runs on this mesh (v3, v5 face fixes)

## card: jump-from-real-dog-mocap
fixes: T3 - a hand-keyed or ballistic jump looks stiff (no gather, legs don't drive, all four paws fly)
when: a small dog hops onto a sofa-height surface
do:
1. Use real motion capture. In the library's BVH `<library resources: dog-only files, not included>/dog_mocap.bvh`
   (real dog, 60 fps, Bandai Namco / MANN dog dataset, CC BY-NC 4.0) find the hop onto a ~43 cm ledge by scanning for the
   hips rising ~0.4 m while forward speed drops (in the teacher's file: frames ~2995-3115).
2. What it shows: the dog looks up, sits back, rears up, the FRONT paws land on top first, then the hind legs drive
   and step up; it never has all four paws in the air for long.
3. Retarget by trajectories, not joint angles: take the hip/chest path and each paw path from the BVH, scale by the
   ratio of hip heights (mocap dog vs our dog), remap heights so the top lands on the 44 cm seat, time-scale ~0.85.
4. Paws are IK targets that follow the mocap paw paths; the body follows the mocap hip/chest path and pitch.
5. Clamp per frame: a paw may not be inside the sofa (below the seat top it stays in front of the front face; above
   it it sits on top); check leg reach (IK target distance / leg length <= ~1.02) and shorten the gesture if over.
6. Add the dog's own life on top: look-up and head aim at the seat before the jump, tail wag, ears as a damped spring
   on the body's vertical acceleration.
check: per frame, front paws contact the seat before hind paws leave the floor; no frame with all paws > 3 cm in the
air for more than ~0.25 s; leg reach <= 1.02; body never below the seat top after landing.
sources: teacher's own runs (sofa v5, mocap); MANN dog dataset (Zhang et al. 2018, Mode-Adaptive Neural Networks)

## card: verify-contacts-numerically-and-repair-per-frame
fixes: T4 - paws sink into the floor or seat when the chest drops; clipping hidden by fur in renders
when: any animated character touching a floor/furniture
do:
1. Every frame, evaluate the deformed mesh (depsgraph) and measure each vertex against the floor plane and the sofa
   boxes (signed distance), per bone region (which leg).
2. Repair at the source: lift that leg's IK target by the deficit of its lower-leg vertices, re-evaluate, repeat
   (3 passes were needed here because lifting one paw tilts the chest).
3. Check motion without fur first (delete the fur object: a fur scene evaluates ~9 min, a bare one seconds), render a
   grey side-view grid of key frames, and only then render the fur version.
check: max penetration < 5 mm on all frames; planted paws hover < 5 mm; a side-view grid shows paws on surfaces.
sources: teacher's own runs (sofa v3-v5); "verify clipping numerically, don't trust eyeballing frames"

## card: render-in-the-given-set
fixes: T5 - noisy or slow renders, the dog too dark/bright against the set, the given camera or lights changed
when: final render in the provided set.blend
do:
1. Use the set's camera and lights unchanged; Cycles GPU (OptiX/CUDA), 64 samples + denoiser, 720 x 720.
2. Render frame ranges in parallel (2 Blender workers per GPU roughly halves the time); write PNGs, skip existing.
3. The saved blend may carry a high default sample count: set samples/denoise/resolution in the render script itself.
check: 216 frames at 720x720, fur reads as fur (not noise), the dog's colour matches the real-dog photos.
sources: teacher's own runs (bl_rframes)

## card: keep-the-dog-alive-every-second
fixes: T6 - outside the jump the dog stands frozen (seconds 1-2 and 6-9 move 3-5x less than a lively dog); it reads as a statue
when: any shot where an animal waits before or after its main action
do:
1. Plan the whole 9 s as a performance: about 2.5 s of build-up, ~1 s jump, then ~5 s of settling and looking around.
2. Before the jump (0-2.5 s): notice the seat (head turns to it), look up with a head tilt, shift weight back, two small
   crouch-and-bounce pumps with a butt wiggle, tail wagging faster as it gathers. Ears react to every head move.
3. After landing (from ~4 s): recover balance (one small step), then look around: at least 3 distinct head targets
   (left, right, down at the seat, the room; at most one brief <= 0.5 s glance at the camera) with eased turns and short holds, head tilts, one sit-back or weight shift,
   intermittent tail wag bursts, visible breathing (chest scale ~2-3% at 1.5-2.5 Hz while active).
4. Secondary motion on top: ears and tail as damped springs driven by head/body acceleration (they keep moving a bit
   after each turn); fur follows (carried by the mesh).
5. The BODY is never a statue (breathing, weight shifts, ears, tail), but the HEAD moves like a dog's head: look, hold,
   look again (see the card head-moves-like-a-dog). Keep the paws planted (no sliding) while the upper body moves.
6. Keep everything that already passes: contact order, no penetration, no mesh stretch, the same look.
check: from your own rendered frames (grayscale, resized to 240x240) compute the mean absolute frame-to-frame
difference per second. Values of the teacher's result per second (1..9): 1.15 1.11 2.09 0.79 1.78 0.79 1.03 1.01 1.11. Every
second must reach >= 0.7 of the teacher's value; list your nine values in NOTES.md. Also list the head targets and times.
sources: teacher's own runs on this dog (sofa v3-v5: prep crouch + butt wiggle, ear spring, tail wag, look-around)

## card: head-moves-like-a-dog
fixes: T8 - the head wobbles all the time and whips around: a round-2 student's head moved > 5 deg/s in every single
frame (no hold in 9 s), turned 73 deg within one second at a peak of 437 deg/s, and twisted up to ~90 deg against the
chest - it reads as a puppet, not a dog
when: animating the head/neck of any animal that looks around
do:
1. Gaze = targets + holds. Pick the things the dog looks at (the seat before the jump, the landing spot, the camera,
   left, right, down) and give each a HOLD of 0.4-1.5 s in which the head is still (angular speed < ~10 deg/s).
   Real dogs fixate; the eyes and ears do the small stuff while the head holds.
2. Turns between targets are quick and eased: 0.2-0.45 s, ease-in/ease-out, peak speed <= ~300 deg/s, a small
   overshoot (<= 5 deg) and settle. The head leads, the neck follows a few frames later, and for turns larger than
   ~45 deg the shoulders and front paws turn too (a step), instead of the head twisting alone.
3. Ranges relative to the chest: yaw within about +-60 deg, pitch +-35 deg, roll (the curious head tilt) up to ~20 deg
   and only as a deliberate tilt held for a beat, not as noise.
4. Gaze stabilisation: while the body bobs (steps, breathing, landing), the head keeps its world orientation (the neck
   absorbs the bob), so the face stays steady on its target.
5. No sine waves or noise on the head or neck rotation. Put continuous secondary motion on the ears (damped springs)
   and the tail, and breathing on the chest.
check: evaluate the head bone's rotation relative to the chest bone every frame and list in NOTES.md: the holds
(>= 0.4 s with speed < 10 deg/s; at least 4 in 9 s), the peak angular speed (<= 350 deg/s), the yaw/pitch/roll ranges,
and the time of each target. Watch the face in a 2x slow-motion clip of seconds 4-9: no wobble during holds, no whip.
sources: teacher's evidence on round-2 renders (head angles measured from out/dog.blend); standard animal-animation
practice (fixation-saccade gaze, head stabilisation, head leads / body follows)

## card: warm-cream-coat-with-strand-detail
fixes: F3 - the coat reads as plush fleece (round 3) or, after a "near-white" fix, as a smooth grey-white blur with no
strands (round 4: saturation 12-17, detail ~3) - the real dog is a WARM cream with clearly visible fine strands
when: grooming this small cream dog with hair curves in Cycles
do:
1. Numbers measured by the teacher on assets_v2/ref_photos (OpenCV HSV, dog pixels only): dog_walk35 mean V 214,
   S 52; dog_sit V 206, S 54. Detail (mean |Laplacian| of the grey image on dog pixels, image resized to 512x512):
   8.5 and 15.8. Round 3 fleece: S 40, detail 4.7. Round 4 smooth white: S 12-17, detail ~3. So: keep the warm cream
   colour (do NOT desaturate toward white) AND make strands visible.
2. Root colour from the albedo at the root UV, then pulled toward the photo cream (blend ~50% toward sRGB ~ (232,205,170)),
   tips slightly lighter, roots slightly darker (x0.85); per-strand value variation +-8%. Hair BSDF in direct-colour mode.
3. Fine separate strands, not loops and not a smooth shell: 250-350k strands, root radius ~0.0006, tip ~0.0002,
   clump factor 0.15-0.3 at the tip (gives small tufts, not locks), NO curl/loop functions, frizz 1-2 mm toward the tip,
   length variation +-25%, droop ~0.3. Lengths: face/eye area 6-10 mm, muzzle 10-15 mm, crown/ears 30-45 mm,
   body 20-30 mm, legs 12-18 mm.
4. Material: Principled Hair (Chiang or Huang), roughness ~0.3-0.4, radial roughness ~0.4-0.5, coat ~0.1; keep
   transmission bounces >= 8 so light fur is not grey. Do not use the denoiser so strongly that strands merge
   (check the raw and denoised close-up).
5. Keep everything else that passes (contacts, motion, eyes, face).
check: render a 512x512 face close-up (temporary camera) and measure on dog pixels (V > 60): mean S 42-58, mean V
190-225, detail (mean |Laplacian| after resizing to 512) >= 6. Put the close-up next to ref_photos and confirm
individual strand tips at the silhouette and no loop pattern. Write the three numbers in NOTES.md.
sources: teacher's measurements on the ref photos and on rounds 3-4 face crops; judge on rounds 3-4

## card: use-the-library-dog-eye
fixes: F1 - black bead/button eyes (rounds 1-3); hand-built replacements showed startled white crescents (judge -2) or
stayed flat - the eye is hard to get right from a text description, so the library provides a verified eye asset
when: giving this dog its eyes
do:
1. Use the library resource <library resources: dog-only files, not included>/dog_eye.py (read its
   docstring). It builds one eye per call: globe with a procedural dark-brown iris and a large dark pupil (almost no
   white, like ref_photos/dog_walk35.png), wet clear coat, thin dark rim, and an eyelid with a lash line driven by a
   custom property "blink" (0 open .. 1 closed). The teacher rendered it in this set next to the photo.
2. Remove the old eye objects. Find the eye positions on the scanned head (the dark eye spots in the albedo / the
   photos: eyes at the top of the nose bridge, wide-set) and call build_eye for each with: radius = half the eye
   width measured on the mesh (do not enlarge), location = that spot pushed INTO the head by ~0.6*radius along the
   face normal, forward = the face normal there turned ~10 deg outward, parent = the armature + the head bone.
3. Delete fur roots within ~1.1*radius of each eye centre; short (5-8 mm) hair around the eyes combed away from them.
4. dog_eye.add_blink([eye_l, eye_r], frame) for 2-3 blinks after the landing (not during the jump), and
   dog_eye.add_catchlight(cam, eye_l) once (glossy-only light: does not change the set lighting).
5. Gaze: rotate the two eye empties a little toward what the dog looks at, a few frames BEFORE the head turns.
6. Keep everything else that passes (contacts, no stretch, motion, coat, face).
check: face close-ups (temporary camera, not saved) open-frontal, 3/4 and mid-blink next to ref_photos: dark pupil
with a brown ring and a catchlight, no white visible, no sphere sticking out of the fur, closed eye = lid + dark line.
Write the eye radius, positions and blink frames in NOTES.md.
sources: teacher-built asset verified in this set against ref_photos (library/resources/dog_eye.py); judge on rounds 1-4

## card: face-structure-like-the-photos
fixes: F2 - oversized ball-shaped muzzle, vague mouth, small nose: the face reads as a flat plush/doll face
when: the scanned head looks puffy or the fur hides the facial structure
do:
1. Compare a frontal face close-up with ref_photos/dog_walk35.png: the muzzle is short and rounded but SMALLER than
   the cheeks; the nose is a clear dark brown button with a slight wet sheen; a short dark mouth line sits under it.
2. Nose: dark brown (sRGB ~ (60,35,30)), roughness ~0.3, parented to the head; size ~ the width of one eye.
3. Mouth: a thin dark lip line under the nose (a small curved tube or a darkened strip of the mesh texture), fur
   trimmed around it so it shows from the camera.
4. If the muzzle fur makes the snout a ball: shorten the muzzle fur (see the coat card) and comb it forward/down,
   instead of rescaling the mesh. Only if needed, a small corrective shape key that pulls the muzzle in by <= 10%,
   weighted to the muzzle only, and recheck mesh stretch.
5. Keep everything that already passes.
check: in the frontal close-up the nose, both eyes and the mouth line are visible and placed like the photo (eyes ~ at
the top of the nose bridge, nose centred, mouth line just below); write the comparison in NOTES.md.
sources: teacher review of the real-dog photos; judge findings on rounds 1-3

## card: body-follows-the-head-no-stare
fixes: F4/F5 - the head swivels above an unchanged body (owl-like); a long stare into the camera reads creepy
when: an animal looks around before/after its main action
do:
1. Every head turn of more than ~35 deg relative to the chest is shared: the chest/shoulders rotate ~40% of it within
   0.1-0.3 s after the head, and for turns > 60 deg the front paws step (keep paw contacts clean).
2. Looks at the camera are short: at most 2 glances, each <= 0.5 s, the head slightly tilted; the rest of the time the
   dog looks at the sofa, the landing spot, around the room or down (sniffing) - things a dog cares about.
3. This amends "keep-the-dog-alive-every-second" item 3: "camera" is a brief glance, not a held target.
4. Keep the holds/eased turns of head-moves-like-a-dog.
check: per frame, the angle between the head's forward direction and the direction to `cam`: under 25 deg for at most
1.0 s in total and at most 0.5 s at a time; list each head turn > 35 deg with the chest rotation that went with it.
sources: teacher's measurements (the teacher's own reference stared 0.9 s, 16% of frames); judge findings

## card: check-the-face-against-the-photos
fixes: F6 - a dog that passes every physics check still reads as a stuffed toy or a doll; the student never looked
at its face up close next to the real dog
when: before the final render of any character that must look like the real animal in reference photos
do:
1. After the look is built (eyes, face, coat), render a "face sheet": with a TEMPORARY camera (not saved into
   out/dog.blend) 35-45 cm in front of the head, 512x512, 64 spp, at 6 moments (start, before the jump, landing,
   three settle moments incl. one mid-blink); put them in one image next to assets_v2/ref_photos/*.png.
2. Also make a 12-frame contact sheet of the full clip from `cam`.
3. Look at both like a strict viewer and answer in NOTES.md, for eyes / face / coat / motion: what still differs
   from the photos? Anything that looks like a bead, a button, a plush fabric, a doll stare or an owl-like neck
   is a failure to fix before the final render.
4. Fix the biggest difference, re-render the face sheet, compare again (at least two passes). Keep everything that
   already passes (contacts, no stretch, motion).
check: NOTES.md contains the two face-sheet comparisons (before/after the fix) and the list of remaining differences.
sources: teacher's "looks alive" check (vision judge on face close-ups vs the photos); rounds 1-3 all judged "toy"


## card: snow-is-3d-gaussians-on-real-supports
fixes: T1 - snow painted in image space has no thickness, no occlusion and breaks from any other viewpoint
when: adding settled snow to a captured Gaussian-splat scene
do:
1. Work in world space. Build a ground grid over the visible area (cell ~0.05 scene units, z up).
2. Support height per cell = the max z of the scene's own OPAQUE Gaussian centres in that cell (opacity > ~0.5).
   Do not use the rendered depth map: water reflections put fake geometry below the water and bias it.
   Keep several "runs" per column when there is a gap in z (ground, bench seat, slat, stone top), each is a support.
3. Only upward surfaces hold snow: estimate the support normal from the height grid; drop cells steeper than ~60 deg.
4. Snow = one flat Gaussian per covered cell (scale ~cell size in x/y, very thin in z), centred at support + depth/2,
   added with render(g, extra=...). The scene itself is never edited.
5. Mark water cells (support below the bank level / flat and dark and open) and never put snow there.
check: render the final state from two nearby cameras of the capture path as well: snow stays glued to paving,
bench slats and stone tops, nothing floats or slides; with snow off the render equals base.png exactly.
sources: teacher's own runs on this scene (v6, v7)

## card: deposit-mass-then-smooth-over-the-support
fixes: T2 - snow placed by a screen-opacity curve or as an iso-surface of particles looks like cotton balls or paint
when: deciding where and how thick the snow is at time t
do:
1. Deposit by a process, not a target curve: snowfall rate x exposure to the sky. Exposure = fraction of upward rays
   from the cell not blocked by scene Gaussians (the willow canopy and bench seat shelter what is under them).
   Optionally simulate falling particles and count where they land; both are fine, the process decides the shape.
2. Accumulate VOLUME per cell; depth = volume / packing (~0.6). Depth never decreases.
3. Smooth depth with a mass-preserving bilateral filter over the support (sigma ~5 cm in x/y, only between cells whose
   support heights are within ~0.1 units): snow drapes over each surface, does not bridge between ground and bench.
4. Remove isolated specks (few neighbours) and very steep bits; these became streaks and floating crumbs.
5. Failed first: drawing the iso-surface of a loose particle pile (cotton balls); per-particle discs (speckle, ground
   shows through); cross-fading between states (looks like dissolving, not growing).
check: depth map at t = 3, 6, 9, 12 s is smooth on each surface, thicker in the open than under the tree, zero on water;
total volume grows monotonically.
sources: teacher's own runs on this scene (v5, v6)

## card: thin-snow-is-partial-coverage-not-grey-paint
fixes: T3 - early snow turns the ground grey or into a flat white sheet; the stone texture disappears too early
when: rendering thin snow on initially bare stone/soil transitioning to full cover (skip bare-ground start if the ground is already snow-covered at t=0)
do:
1. Coverage per cell C = smoothstep(0, DFULL, depth) with DFULL ~1.2 cm: thin snow is white specks with stone showing
   between them, not a semi-transparent white film.
2. Flat Gaussians overlap (~3.5 discs over a point); give each alpha = 1 - (1 - C)^(1/overlap), otherwise thin snow
   already renders solid white.
3. Jitter each disc with a hash of its WORLD cell index (stable per cell). Random jitter each frame or a grid that
   moves with the camera makes the snow boil.
4. Real fresh snow: a dusting first fills the high, open spots; joints and sheltered spots stay dark longest;
   full cover keeps the relief of the paving (slight darkening along joints from the support shape).
5. No blotches: at 30-60% cover the snow must be fine grain (cell-size specks, a few cm), thicker on the high parts of each
   stone and thinner in the joints. Round-1 evidence: coverage varying over 20-50 cm patches (from low-frequency noise
   or from smoothing the deposit too widely) gave a leopard-spot pattern of white blobs and bare stone - wrong. Any
   variation in coverage must come from the deposit itself and the support relief, not from a noise field.
check: at ~30% cover the paving pattern is clearly visible through the specks, with no white blobs larger than ~10 cm; frame-to-frame difference of settled
snow alone is small and only grows (no flicker).
sources: teacher's own runs on this scene (v7)

## card: shade-snow-with-the-captured-light
fixes: T4 - snow is the same white everywhere; sun patches and tree shadows of the sunny scene disappear under it
when: colouring snow in a scene captured under sun (the scene already contains the light)
do:
1. Read the captured light under each snow cell: luminance of the snow-free scene at that support point (render
   base without snow, or the colour of the support Gaussians), divided by the local max over ~1 m.
2. Map that ratio to sun vs shade with a smooth ramp (ratio < ~0.4 shade, > ~0.7 sun).
3. Sunlit snow: warm white (~0.96). Shaded snow: ~0.82 of that and slightly blue. Multiply by sky exposure (card 2) so
   snow under the canopy is dimmer.
4. Do NOT relight or regrade the scene colours. Failed first: lighting snow strongly by the ground colour made all snow
   grey; a very weak version was invisible; the sun/shade ramp above is what worked.
check: on the final frame, snow brightness correlates with the snow-free ground brightness under it (sun patches and
tree shadows still readable through the snow); non-snow pixels are unchanged.
sources: teacher's own runs on this scene (v6, v7); ClimateNeRF / ClimateGS use the captured appearance in the same way

## card: falling-flakes-as-3d-particles-drawn-sparingly
fixes: T5 - flakes look like a white haze, rain streaks or screen dots
when: drawing falling snow in the captured scene
do:
1. Flakes are 3D particles with terminal speed ~1 m/s, a slow common wind plus per-flake flutter, sizes 2-12 mm
   (log-normal), drawn as Gaussians with render(extra).
2. Size by perspective; sub-pixel flakes keep their energy (grow the Gaussian to ~0.7 px and lower the opacity) so the
   far ones become faint grain, not a haze.
3. Motion blur along each flake's own velocity over a 1/120 s shutter; near the lens add defocus (bigger, fainter).
4. Draw enough of them. A round-1 student drew a 25% subset of a sparse simulation and the snowfall almost vanished
   (5x fewer large flakes than the teacher's result); a student without this card drew every particle of a dense
   simulation and it looked right. So: simulate a dense fall (the visible near flakes alone number in the thousands)
   and only thin out the FAR, sub-pixel ones (fade them to faint grain) - never thin out the near, large flakes.
   Particles that reach a support stop being flakes (they become deposit); on water they vanish.
check: flake count = connected blobs in the upper 55% of the frame where your frame is > 25 grey levels brighter than
base.png. Teacher's result: ~2700-3400 blobs per frame, of which ~950-1200 larger than 9 px, from 2 s on. List yours at
2, 5, 8 s in NOTES.md; aim for >= 2000 blobs and >= 700 larger than 9 px. Far bank stays clear (no haze).
sources: teacher's own runs on this scene (v3, v5)

## card: what-good-snow-looks-like-over-time
fixes: T6 - the student invents the look: snow jumps from nothing to a flat white carpet, too few flakes, the scene's light disappears
when: accumulating snow from BARE snow-free ground (e.g., an autumn/dry scene turning white). DO NOT apply the 0%-at-start bare-ground curve if the task or winter assets depict an ALREADY snow-covered forest/ground at t=0 — in an already-snowy scene, keep full winter ground snow from frame 1 and simulate 3D falling flakes plus subtle fresh accumulation.
do:
1. Timeline of a good 12 s clip (the teacher's result on this scene): flakes visible from the first second; by ~3 s a
   thin grey-white dusting on the open paving with the stone pattern fully readable; at 6 s partial cover, still
   speckled, joints dark; the ground turns white from ~8 s and is mostly white at 12 s, still showing the relief of the
   stones. The growth is gradual - no 1-2 s step where most of the ground jumps from bare to white.
2. Light: the sunny scene stays sunny. Snow in the sun patches is warm white, snow in the tree shadows is visibly darker
   and slightly blue; the shadow pattern of the willow is still readable on the snow at 12 s.
3. Where snow goes: open paving and stone tops get most; under the willow and under the bench seat clearly less; bench
   slats get a thin line on top; the water never gets any; the far bank and trees only a light dusting.
4. Falling snow: clearly visible all the time, flakes at many depths (big soft ones near the lens, fine grain far away),
   slow drift, never a white haze over the far bank.
5. Real process, not art direction: settled snow comes from a deposit process (fall rate x sky exposure, accumulated
   volume), not a hand-made coverage curve.
check: white fraction = share of pixels in the bottom 38% of the frame with HSV V > 200 and S < 40; list it per second
(0..12 s) in NOTES.md. Teacher's result: 0.00 until 6 s, 0.06 at 7 s, 0.22 at 8 s, 0.45 at 9 s, 0.65 at 10 s, 0.74 at
11 s, 0.77 at 12 s - yours should rise as smoothly (no jump > 0.25 in one second) and end in 0.65-0.85. Also put stills
at 3, 6, 9, 12 s side by side and confirm the thin-dusting stage is visible at 3-6 s.
sources: teacher's own result on this scene (v7), measured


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


## card: horizon-sunset-sky-with-split-glint-and-cloud-underlighting
fixes: S1 - low sun blows out the water into a solid white band, or clouds look dark/flat instead of glowing warm orange underneath with cool grey-blue tops
when: rendering a low-sun horizon sunset over water and 3D clouds in Cycles
do:
1. Physical sky split: use Cycles `Nishita` sky texture (sun elevation `~1.8-2.3 deg` just above the far shore near view centre, dust `~2.4`, ozone `~1.2`), strength `~0.35`; mix `Is Camera Ray` so the camera sees the crisp small sun disc while diffuse lighting uses a sun-free sky copy + explicit sun lamps.
2. Separate sun lamps to prevent blown-out water (`blown pixels > 245 in all channels must stay < 0.2%`):
   - Main low sun (`angle ~0.9 deg`, warm `(1.0, 0.52, 0.26)`, strength `~2.8-3.2`) with `visible_glossy = False` so it lights terrain/clouds without searing a white mirror stripe on the lake.
   - Dedicated water-glint sun (`strength ~0.75-0.90`, `visible_glossy = True`, diffuse/volume off) so the lake's sun path breaks into thousands of sparkling golden wave glints (`glint pixels V>220 covering ~25-40% of water`, zero clipped white slab).
   - Cloud-underside sun (`2-3 deg` below horizon, deep orange `(1.0, 0.36, 0.14)`, strength `~4.5-5.5`, light-linked / affecting the cloud volume) so 3D cloud bases glow warm amber-rose while cloud tops stay cool slate/silver-grey.
3. Colour management: `AgX` (`Medium High Contrast`), exposure `~ -0.2`.
check: on a rendered test frame, verify sky mean RGB is warm sunset (`R ~160-185, G ~145-168, B ~130-155` with `R > G > B`), water has broken golden glints (`20-40%` of water pixels `V > 220`) and full-frame blown-out white pixels (`min(R,G,B) > 245`) are `< 0.3%`.
sources: verified Cycles horizon sunset lighting & measured exposure targets

## card: drifting-3d-stratocumulus-volume-layer
fixes: S2 - sky is nearly empty, or clouds look like flat planes, tiny cotton puffs, or hard-edged boxes
when: building real 3D volumetric sunset clouds that drift across a wide lake view
do:
1. Large volumetric cloud slab: create a wide box (`x +-15 km, y 0.6..20 km` ahead of camera, `z 1.3..2.9 km` altitude) with `Principled Volume` (white scatter colour, anisotropy `~0.35`, density driven by procedural 4D noise).
2. Realistic stratocumulus shaping: combine a primary 4D noise (`scale ~1/2500 m`, detail `7`, roughness `0.56`, squashed vertically `z * 2.2` so cloud banks are wide and layered) with fine erosion noise (`scale ~1/420 m`, weight `~0.22`); shape vertical profile so cloud bases are flat around `1.4 km` and tops billow rounded, with smoothstep coverage `~0.52-0.60` covering `~35-55%` of the upper sky, fading cleanly to zero near box borders.
3. Wind drift & evolution: keyframe noise coordinates translating steadily with the wind across the 10 s (clearly visible horizontal cloud drift + slow 4D `W` evolution) so cloud banks show natural depth parallax. Set Cycles volume step rate appropriately (`~40-50 m` step, volume bounces `6-8`) and benchmark single-frame render time (`<= 2.0 s/frame` on GPU) so 240 frames finish comfortably.
check: compare frame 1, 120, and 240: 3D cloud banks must visibly drift across the sky with warm lit undersides, darker dramatic bellies, and zero visible box boundaries.
sources: verified 3D volumetric cloud pipeline

## card: wind-driven-ocean-ripples-swaying-shore-tree-and-gusty-meadow
fixes: S3 - water ripples look huge/plastic or static, foreground shore is bare/motionless, lacking the windy lakeside composition
when: building the lake surface, far shore, and windy foreground meadow
do:
1. Wind-driven lake surface: use Blender `Ocean` modifier (`JONSWAP`, wind `~8.5-9.5 m/s`, spatial size `~65-75 m` tiled seamlessly, resolution `10-12`, choppiness `0.9`, time animated linearly across all 240 frames) + animated 4D-noise fine wind ripples and slow gust patches ("cat's paws") on a dark-water `Principled BSDF` (`base (0.006, 0.012, 0.014)`, roughness `0.008`, `IOR 1.333`).
2. Foreground windy meadow & shoreline tree silhouette:
   - Build a gentle foreground grassy bank along the bottom `~20-24%` of the frame (`mean V ~18-32` against the bright lake), densely instancing Poly Haven grass clumps (`~12-16 clumps/m2` inside camera frustum).
   - Place a medium-tall leafy shoreline tree (`island_tree_01` or similar Poly Haven broad-leaf tree from `assets_scenes/sky/`) on the **left third** of the shore framing the lake view.
   - Drive BOTH grass and tree with a physically coherent travelling wind-gust field (`position - wind_dir * 4.5 m/s * t` 4D noise + harmonic sway `sin(1.4 t) + 0.4 sin(3.1 t)` + leaf flutter) so visible waves of wind sweep across the meadow and sway the tree branches/leaves continuously.
3. Far shore: add a low dark distant shoreline silhouette + subtle atmospheric-haze hills along the horizon (`y ~35-48%` from bottom).
check: measure frame-to-frame optical/pixel motion separately in the sky (cloud drift), lake (moving wave glints), and bottom foreground grass + left tree (travelling wind gusts): all three regions must move smoothly across all 240 frames with a fixed camera.
sources: verified windy lakeside environment & motion check

