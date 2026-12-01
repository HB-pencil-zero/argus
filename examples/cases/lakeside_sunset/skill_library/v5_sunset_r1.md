# Windy lake sunset skill library (verified physical sky, drifting 3D cloud volumes, ocean & wind-meadow cards)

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
