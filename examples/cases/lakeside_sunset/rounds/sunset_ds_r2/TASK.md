# Repair task (short)

This folder holds a previous attempt at the task in TASK_original.md: its code, its outputs in out/ and its NOTES.md.
A teacher measured the result and found this failure:

    

Below is a skill card from the team knowledge base for this kind of failure. Apply it to fix that failure in the
existing pipeline, without making anything else worse (all rules and outputs of TASK_original.md still hold).
Re-run the full pipeline so that every output in out/ is regenerated. You have about 28 minutes.
At the end, append to NOTES.md a section "Repair" saying what you changed and how you checked it.

## card: break-mirror-flat-lake-into-wind-driven-golden-wavelets
when: a sunset lake scene already has warm sky/clouds and shoreline framing, but the water reads as a static, mirror-flat orange sheet and trees/reeds barely move
why: a smooth plane with tiny or static bump noise reflects the sky uniformly like flat orange paint and fails windy-evening motion checks. Real wind-driven lake water has multi-scale travelling waves (2-5 m swell + 0.15-0.4 m chop) whose tilted facets break the sun reflection into hundreds of shimmering, moving golden glints.
how:
- Keep the existing sky, clouds, sun angle, shoreline tree, and camera untouched.
- Give the lake surface real animated 3D waves + travelling normal ripples: use Blender `Ocean` modifier (`Spatial Size = 18-28`, `Resolution = 16-20`, `Choppiness = 1.3`, `Scale = 0.25-0.45`, `Wind Velocity = 7-10 m/s`, keyframing `Time` linearly from `1.0` at frame 1 to `11.0` at frame 240 so waves visibly travel every second) OR two cross-scrolling bump noise layers (`Scale 35` and `Scale 110`, `Strength = 0.35-0.55`, UV offset advancing `>= 1.8` cycles over 240 frames) on a glossy water BSDF (`IOR = 1.333`, `Roughness = 0.05-0.09`, deep dark teal-amber absorption base `(0.015, 0.025, 0.03)` so non-glint facets look like dark water rather than flat orange paint).
- Animate visible wind gusts on the left-side tree and foreground reeds/grass (continuous sway + 0.6-1.1 Hz gust flutter, tip travel >= 8-15 px in 1280x720).
- Enable OPTIX GPU (`prefs.compute_device_type = "OPTIX"`) when rendering all 240 frames so rendering finishes fast on GPU.
check: between frame 40 and frame 48 (0.33 s apart), mean absolute pixel difference inside the central water glint band must be `>= 8.0` (gray 0-255), water pixel std must be `>= 28` (broken dark troughs + bright golden crests, not a uniform orange sheet), and foreground grass/tree silhouette pixels must shift noticeably across 1 s windows.
