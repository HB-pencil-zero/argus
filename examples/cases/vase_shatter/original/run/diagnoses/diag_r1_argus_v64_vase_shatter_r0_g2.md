# Teacher Cinema Visual & Code Diagnosis (argus_v64_vase_shatter_r0_g2)
- Gating checks passed: 3/3 (advisories do not count)
- Visual quality (1-5): 3
- Craft audit: device=GPU, samples=48, view=AgX/AgX - Medium High Contrast, dof=True, mblur=True, vol=True, sharpness=107.9, sat=50.5, clip=0.0%, quartile_motion=[4.42, 8.438, 7.233, 7.404]

## Preserved Strengths (DO NOT BREAK OR REGRESS THESE)
- The timeline presents a coherent tip, fall, impact, fragmentation and settling sequence; both veto-level temporal checks pass.
- Blue exterior decoration remains consistent across intact porcelain and scattered fragments, with visibly white interior and fracture surfaces.
- Reliable delivery pipeline: 240 frames, verified 10-second H.264 output, Cycles GPU at 48 samples with denoising, motion blur and adequate ray-bounce settings.

## Diagnosed Visual Gaps & Code Root Causes To Fix
- **F1**: The floor dominates the images but reads as cloudy grey concrete rather than polished stone. Broad mottling and diffuse light pools outweigh recognizable stone structure and crisp, angle-dependent reflections.
  - *Code Root Cause*: The procedural floor look-development produces concrete-like mottling, corroborated by the substance-identity advisory. Its shader parameters are omitted from the supplied excerpt, so an exact roughness value cannot be established. Replace the dominant noise treatment with coherent mineral veining, restrained multiscale roughness and calibrated grazing reflections; retain only subtle surface relief.
- **F2**: The hall looks like a sparse procedural corridor: repeated rectangular wall elements, uniformly clean wood and a blank dark termination. Warm beige architecture and grey flooring occupy most pixels without convincing material richness or atmospheric depth.
  - *Code Root Cause*: The disclosed procedural hall construction and cube() helper favor repeated beveled boxes with weighted normals; the notes also acknowledge sparse architecture and glossy noise. Seven lights and an HDR environment do not by themselves establish depth. Rebuild the architectural hierarchy, add plausible joinery and material variation, and light distinct planes with a motivated warm key, cooler recesses and restrained atmospheric depth.
- **F3**: The vase is relatively small in the opening and falling views, while empty floor and background dominate. The opening starts with the vase already precariously tilted at the pedestal edge; the left border element supplies little useful foreground framing. Close-up panels reveal detail that is not sufficiently prominent in the delivered wide shot.
  - *Code Root Cause*: The 43 mm camera, current subject distance and pedestal placement allocate too little image area to the product and impact. DOF at f/7.1 leaves the repetitive backdrop comparatively legible. Recompose around a larger off-center hero and readable impact zone, using a purposeful foreground anchor and a receding background rather than simply tightening all available space.
- **F4**: The break produces an unusually persistent, bowl-sized lower shell that rocks toward an upright final pose, surrounded by comparatively clean curved plates. Close-ups show simple angular fracture outlines; chips and powder are not strongly legible at delivery scale.
  - *Code Root Cause*: cell_polys() explicitly prioritizes large anatomical regions, bond_hierarchy() uses art-directed bond thresholds, and shard_mesh() preserves the Voronoi boundary with five-step surface tessellation. The notes acknowledge straight exterior cut outlines and subtle fracture relief. Use an impact-localized, stress-informed fracture hierarchy with secondary breaks in the surviving shell, irregular through-wall fracture contours and physically coupled small debris. Keep Bullet-driven trajectories rather than replacing them with hand animation.
- **rubric_substance_identity** (advisory): polished stone floor: described as "Grey concrete-like floor"
  - *Code Root Cause*: Inspect the rendered evidence and scene; a rubric does not identify a code root cause.
