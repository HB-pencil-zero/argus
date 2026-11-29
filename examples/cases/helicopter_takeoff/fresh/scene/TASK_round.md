# Surgical Cinema Upgrade Task (Argus v5 Gate)

This folder holds a verified base attempt at the task in TASK_original.md: its code, its outputs in out/, and its NOTES.md.
A Film/VFX Supervisor evaluated both the high-resolution renders AND the base code, and diagnosed this specific gap:

    F1 — skeletal trees, repeated vegetation silhouettes and an exposed straight field edge; secondary F2 — opaque foliage lacks backlit differentiation. This does not claim to repair the underlying terrain architecture.

## Surgical Preservation Rule (CRITICAL — DO NOT REGRESS)
Existing terrain elevations, layered distant terrain, pad clearance, foreground grass masking, shared dynamic grass response, approved camera/departure, sun-sky separation, AgX and delivery settings. Do not remove vegetation to expose contact seams.
FIRST inspect `teacher_feedback/diagnosis.md`, `teacher_feedback/hero_4k.jpg`, `teacher_feedback/sheet.jpg`, and `teacher_feedback/detail.jpg` before editing `make_scene.py`.
Make targeted, high-leverage surgical upgrades to apply the skill card below so the visual/physical leap is unmistakably visible in high-res keyframes WITHOUT breaking any working strength.

## Execution Discipline (Time budget: ~45 minutes)
1. Apply the skill card surgically to `make_scene.py` (do not rewrite working parts from scratch).
2. Render 3-4 diagnostic keyframes into `out/preview/`, run `$ARGUS_PYTHON lookdev_inspect.py out/preview --out out/preview`, visually inspect them against `teacher_feedback/hero_4k.jpg`, and refine once if needed so the upgrade clearly beats the base render!
3. Regenerate full `out/scene.blend`, ALL `out/frames/` (Cycles OPTIX GPU, >=48-64 samples + denoising, 4-6 parallel GPU workers), and `out/video.mp4`.
4. Append a concise "Repair & Measured Delta" section to `NOTES.md`.

## card: botanical-crown-occupancy-and-irregular-edge-screen
kind: method
fixes: F1 — skeletal trees, repeated vegetation silhouettes and an exposed straight field edge; secondary F2 — opaque foliage lacks backlit differentiation. This does not claim to repair the underlying terrain architecture.
when: At t=0, the verified terrain/meadow architecture and pad-contact exclusions are intact, but tree crowns remain visibly skeletal and the field edge remains exposed in opening or final frames.
preserve: Existing terrain elevations, layered distant terrain, pad clearance, foreground grass masking, shared dynamic grass response, approved camera/departure, sun-sky separation, AgX and delivery settings. Do not remove vegetation to expose contact seams.
do:
- [starting guess] Diagnose crown occupancy separately from illumination. At frames 1 and 240 use scene.frame_set(), temporarily assign an opaque silhouette material to tree meshes, and compare against the normal beauty render and a direct-sun-disabled render. Restore every changed material/light afterward. If the silhouette is skeletal, add terminal crown structure before shader work; if occupancy is convincing but backlighting is absent, fix transmission. Starting gate: proposed changes should occupy at least 10% of the delivery image; record the exposed boundary length in pixels rather than guessing from the viewport.
- Replace sparse rod trees with trunk -> branch -> terminal-spray -> leaf hierarchies, using bpy.data.curves.new(name, 'CURVE') for branches and mesh.from_pydata() for leaf meshes. Match branching rhythm and overall crown shape rather than distributing leaves uniformly. Starting guesses: broadleaf crown diameter D=3–7 m, major crown lobes about 0.25–0.45D, and terminal spray extent 0.04–0.10D. Build several unequal crown variants with shaded internal gaps and overlapping outer sprays. Increase terminal-spray occupancy until the delivery silhouette reads as a botanical crown, not a wire scaffold; retain intermittent trunk visibility.
- Use collection variants efficiently: add a NODES modifier with a GeometryNodeTree; connect Group Input Geometry -> GeometryNodeInstanceOnPoints Points, GeometryNodeCollectionInfo Instances -> Instance, and InstanceOnPoints Instances -> Group Output Geometry. Enable Collection Info 'Separate Children' and 'Reset Children', and Instance on Points 'Pick Instance'. Feed FunctionNodeRandomValue INT into 'Instance Index' and FLOAT_VECTOR outputs into 'Rotation' and 'Scale'. Starting guesses: dimensionless scale 0.75–1.35 and yaw 0–2*pi radians. Keep foliage instanced; do not realize entire tree populations merely to vary materials.
- Add leaf transmission with ShaderNodeBsdfPrincipled BSDF and ShaderNodeBsdfTranslucent BSDF -> ShaderNodeMixShader -> ShaderNodeOutputMaterial Surface. Connect the same procedural leaf-color field to both BSDFs, with a darker vein mask for transmission. Starting guesses: dimensionless mix factor 0.25–0.45 and roughness 0.45–0.70. Scale the vein pattern in leaf UV coordinates to approximately one central vein and several lateral veins per blade rather than applying arbitrary world-space noise. Use curved leaf geometry; tune against illuminated outer sprays and shaded crown interiors without raising global exposure.
- [starting guess] Screen only the remaining raw field edge with irregular vegetation islands, not a straight tree wall. Project candidate crown centers into both opening and final cameras using bpy_extras.object_utils.world_to_camera_view(). Place roots at terrain(x,y), preserve pad exclusions, and choose screen depth by projected crown size p approximately f_px*D/z, where f_px is focal length in pixels and z is camera-space depth in metres. Initial targets: near background crowns 60–140 pixels wide, middle crowns 25–70 pixels and far crowns 8–30 pixels. Use overlapping shrubs beneath crowns and leave irregular openings onto the existing distant terrain. Move islands rather than enlarging every tree until the straight edge is broken; this is edge screening, not a substitute for repairing deficient landforms.
check: Run the supplied lookdev_inspect.py on 1280×720 frames 1, 72, 168 and 240, then inspect 1:1 background crops and the final landscape hold. Starting acceptance targets: at least 10% of hero pixels visibly improve, no exposed straight field-edge run exceeds 6% of image width, and crowns show nonrepeated contours, illuminated sprays and internal gaps. Verify no new pad seams, foliage flicker, obstruction of the aircraft or unacceptable volume/foliage rendering cost.
sources: https://80.lv/articles/creating-a-forest-biome-with-photogrammetry, https://docs.blender.org/manual/en/4.5/modeling/geometry_nodes/input/scene/collection_info.html, https://docs.blender.org/manual/en/4.5/render/shader_nodes/shader/translucent.html
evidence (verbatim, per step):
- step 2: "I generated a trunk, branches and finally, I added the leaf/needle mesh." (https://80.lv/articles/creating-a-forest-biome-with-photogrammetry)
- step 3: "Output each child of the collection as a separate instance." (https://docs.blender.org/manual/en/4.5/modeling/geometry_nodes/input/scene/collection_info.html)
- step 4: "is used to add Lambertian diffuse transmission." (https://docs.blender.org/manual/en/4.5/render/shader_nodes/shader/translucent.html)


### Reference Notes From Winning Sibling Gate
d's RAM-disk directory. Maximum particle-to-grid mass error is 7.64e-07, with maximum mass balance error 4.2e-06 kg. No prohibited cache files exist in the shared workspace.

Final inspection measures mean luminance 125.3, contrast standard deviation 51.4, Laplacian sharpness 152.3, highlight clipping 0.0% and crushed shadows 0.0%. It emits 0 warnings. Consecutive-frame mean luminance difference remains above 1.757, and the final 39-frame motion average is 3.376. Final keyframes and full-resolution aircraft/boundary crops are available in out/preview. Geometry hashes and sampled matrices match the supplied baseline, including retained crowns, terrain, pad contact and the aircraft's continuous departure.

Delivery verification completed at 26 min 51 s into the 32-minute budget, leaving 5 min 9 s. Sustained rendering took about 11.5 minutes, exceeding the requested 3–8 minute render target. The final 48-sample, one-diffuse-bounce settings and coarser volume marching are documented above.
