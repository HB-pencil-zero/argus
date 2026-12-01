"""
make_scene.py -- whole pipeline for "snow falling at dusk in a fir forest".

    blender -b -P make_scene.py -- --stage all          # build + simulate + save + render
    blender -b -P make_scene.py -- --stage scene        # build + simulate, save out/scene.blend
    blender -b -P make_scene.py -- --stage render --frames 1-240

What is simulated (all of it, no coverage curve, no animated snow texture):
  * N 3D snow flakes, integrated with gravity, quadratic-ish air drag (terminal speed
    ~1 m/s), a slowly varying wind field + curl-like turbulence + per-flake flutter.
  * when a flake reaches a support surface (ground, bench seat, bench back top, lamp
    hood, stump top) it stops: its snow mass is deposited into that support's grid
    (volume per cell).  Snow depth per cell = deposited volume / cell area / packing.
    The deposit is smoothed by a mass-preserving Gaussian filter over each support.
  * the visible snow sheets are meshes built from those depth grids, animated with
    shape keys (one key per 2 frames).
"""
import bpy, bmesh, math, os, sys, time, json
import numpy as np
from mathutils import Vector, Matrix, Euler

ROOT = os.path.dirname(os.path.abspath(__file__))
ASSETS = "__ARGUS_ASSETS__/sky/"
OUT = os.path.join(ROOT, "out")
TMP = os.environ.get("TMPDIR", os.path.join(ROOT, "tmp"))
FPS, NF = 24, 240
KEYSTEP = 2                      # shape key every 2 frames

def log(*a): print("[make_scene]", *a, flush=True)

# =============================================================== set construction
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for c in (bpy.data.meshes, bpy.data.materials, bpy.data.objects, bpy.data.collections,
              bpy.data.cameras, bpy.data.lights, bpy.data.images, bpy.data.worlds):
        for x in list(c):
            try: c.remove(x)
            except Exception: pass

TEX_INDEX = {}
def build_tex_index():
    for base in (ASSETS + "models", ASSETS + "textures"):
        for d, _, files in os.walk(base):
            if os.path.basename(d) != "textures": continue
            for f in files:
                TEX_INDEX[f.lower()] = os.path.join(d, f)

def fix_images():
    for im in bpy.data.images:
        if im.packed_file: continue
        fp = bpy.path.abspath(im.filepath) if im.filepath else ""
        if fp and os.path.exists(fp): continue
        b = os.path.basename(im.filepath).lower()
        for cand in (b, b.replace("_4k", "_2k"), b.replace("_2k", "_4k")):
            if cand in TEX_INDEX:
                im.filepath = TEX_INDEX[cand]; im.reload(); break
        else:
            log("WARN missing texture", im.name, im.filepath)

def append_coll(relpath, name):
    p = ASSETS + relpath
    bpy.ops.wm.append(filepath=p + "/Collection/" + name, directory=p + "/Collection/", filename=name)
    return bpy.data.collections.get(name)

def append_mat(relpath, name):
    p = ASSETS + relpath
    bpy.ops.wm.append(filepath=p + "/Material/" + name, directory=p + "/Material/", filename=name)
    return bpy.data.materials.get(name)

def bbox_world(objs):
    pts = []
    for o in objs:
        if o.type != 'MESH': continue
        pts += [o.matrix_world @ Vector(c) for c in o.bound_box]
    a = np.array([[p.x, p.y, p.z] for p in pts])
    return a.min(0), a.max(0)

# ---------------------------------------------------------------- world / sky
def setup_world(strength=1.0):
    """Dusk sky: a procedural gradient seen by camera rays, a dusk HDRI used for lighting
    (the HDRI is an urban panorama, its buildings must not be in frame)."""
    w = bpy.data.worlds.new("dusk"); bpy.context.scene.world = w; w.use_nodes = True
    nt = w.node_tree
    for n in list(nt.nodes): nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputWorld")
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(ASSETS + "hdri/winter_evening_2k.hdr")
    mp = nt.nodes.new("ShaderNodeMapping"); tc = nt.nodes.new("ShaderNodeTexCoord")
    mp.inputs["Rotation"].default_value[2] = math.radians(150)
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
    bg_light = nt.nodes.new("ShaderNodeBackground")
    bg_light.inputs["Strength"].default_value = 0.35
    nt.links.new(env.outputs["Color"], bg_light.inputs["Color"])
    # camera-ray sky gradient (dusk)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ"); tc2 = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc2.outputs["Generated"], sep.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    cr = ramp.color_ramp
    cr.elements[0].position = -0.02; cr.elements[0].color = (0.012, 0.016, 0.035, 1)
    cr.elements[1].position = 0.62; cr.elements[1].color = (0.020, 0.035, 0.085, 1)
    e = cr.elements.new(0.005); e.color = (0.30, 0.20, 0.16, 1)     # last warm light low on the sky
    e = cr.elements.new(0.045); e.color = (0.11, 0.10, 0.16, 1)
    e = cr.elements.new(0.16); e.color = (0.035, 0.052, 0.115, 1)
    bg_sky = nt.nodes.new("ShaderNodeBackground")
    bg_sky.inputs["Strength"].default_value = 0.85
    nt.links.new(ramp.outputs["Color"], bg_sky.inputs["Color"])
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(bg_light.outputs["Background"], mix.inputs[1])
    nt.links.new(bg_sky.outputs["Background"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return w

def ground_snow_material():
    """Snow-covered ground at t=0: white snow with the asset's fine surface detail used
    only as a subtle tonal/bump variation (the accumulated fresh snow stays brighter)."""
    mt = bpy.data.materials.new("ground_snow"); mt.use_nodes = True
    nt = mt.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.66
    b.inputs["Specular IOR Level"].default_value = 0.32
    img = bpy.data.images.load(ASSETS + "textures/snow_02/textures/snow_02_diff_2k.jpg")
    imn = bpy.data.images.load(ASSETS + "textures/snow_02/textures/snow_02_nor_gl_2k.exr")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (0.35, 0.35, 0.35)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    tx = nt.nodes.new("ShaderNodeTexImage"); tx.image = img
    tn = nt.nodes.new("ShaderNodeTexImage"); tn.image = imn; tn.image.colorspace_settings.name = 'Non-Color'
    nt.links.new(mp.outputs["Vector"], tx.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
    mixc = nt.nodes.new("ShaderNodeMix"); mixc.data_type = 'RGBA'
    mixc.inputs[0].default_value = 0.30
    mixc.inputs[6].default_value = (0.86, 0.90, 0.98, 1)
    nt.links.new(tx.outputs["Color"], mixc.inputs[7])
    nt.links.new(mixc.outputs[2], b.inputs["Base Color"])
    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = 0.5
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    return mt

# ---------------------------------------------------------------- fresh snow material
def snow_material(name="snow_fresh", tint=(0.90, 0.93, 0.99), rough=0.62):
    mt = bpy.data.materials.new(name); mt.use_nodes = True
    nt = mt.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*tint, 1)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = 0.35
    # fine granular relief
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 220.0
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.7
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 140.0
    vor.feature = 'F1'
    mixn = nt.nodes.new("ShaderNodeMix"); mixn.data_type = 'FLOAT'
    mixn.inputs[0].default_value = 0.45
    nt.links.new(noise.outputs["Fac"], mixn.inputs[2])
    nt.links.new(vor.outputs["Distance"], mixn.inputs[3])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.28
    nt.links.new(mixn.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mt

# ---------------------------------------------------------------- set
def build_set():
    build_tex_index(); clear_scene()
    setup_world()

    ground_mat = ground_snow_material()
    bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, -0.004))
    ground = bpy.context.object; ground.name = "ground"
    ground.data.materials.append(ground_mat)

    lamp = append_coll("models/street_lamp_01/street_lamp_01_2k.blend", "street_lamp_01").objects[0]
    lamp.name = "lamp"; lamp.location = (0.0, 0.0, 0.0); lamp.rotation_euler = (0, 0, math.radians(-14))

    bench = append_coll("models/painted_wooden_bench/painted_wooden_bench_2k.blend",
                        "painted_wooden_bench").objects[0]
    bench.name = "bench"; bench.location = (-1.42, 0.86, 0.0); bench.rotation_euler = (0, 0, math.radians(-52))
    bench.scale = (1.12, 1.12, 1.12)

    stump = append_coll("models/tree_stump_01/tree_stump_01_2k.blend", "tree_stump_01").objects[0]
    stump.name = "stump"; stump.location = (2.10, 1.55, 0.01); stump.rotation_euler = (0, 0, math.radians(20))

    rock_coll = append_coll("models/rock_moss_set_01/rock_moss_set_01_2k.blend", "rock_moss_set_01")
    for o in list(rock_coll.objects):
        if o.name != "rock_moss_set_01_rock05":
            bpy.data.objects.remove(o, do_unlink=True)
    rock = bpy.data.objects["rock_moss_set_01_rock05"]
    rock.location = (-3.05, 1.9, 0.22); rock.scale = (0.8, 0.8, 0.8)
    rock.rotation_euler = (0, 0, math.radians(35))

    # firs: the sapling collection has the needle geometry baked into its LOD meshes
    sap = append_coll("models/fir_sapling_medium/fir_sapling_medium_2k.blend", "fir_sapling_medium")
    variants = {}
    import re
    pat = re.compile(r"fir_sapling_medium_([a-c])_(LOD[12])$")
    for o in list(sap.all_objects):
        m = pat.match(o.name)
        if m: variants.setdefault(m.group(1), {})[m.group(2)] = o
    fix_images()
    return dict(ground=ground, lamp=lamp, bench=bench, stump=stump, rock=rock, sap_coll=sap, variants=variants)

def place_tree(src, xy, rotz, scale=1.0, name=None):
    mn, mx = bbox_world([src])
    c = Vector(((mn[0]+mx[0])/2.0, (mn[1]+mx[1])/2.0, mn[2]))
    new = src.copy(); bpy.context.scene.collection.objects.link(new)
    R = Matrix.Rotation(rotz, 4, 'Z'); S = Matrix.Diagonal((scale, scale, scale, 1.0))
    new.matrix_world = Matrix.Translation(Vector((xy[0], xy[1], 0))) @ R @ S @ Matrix.Translation(-c)
    new.name = name or (src.name + "_placed")
    return new

def build_forest(S):
    V, sap = S["variants"], S["sap_coll"]
    # near/mid firs framing the clearing + a far ring that hides the horizon
    layout = [
        ('a', 'LOD1', (-7.2,  6.8),  24, 1.76),
        ('b', 'LOD1', ( 4.6,  9.5), 200, 1.69),
        ('c', 'LOD1', (10.5,  4.5), 120, 1.62),
        ('b', 'LOD1', (-9.5, 12.5),  75, 1.82),
        ('a', 'LOD2', ( 16.0, 14.0),  10, 1.95),
        ('c', 'LOD2', (-15.0, 15.0), 160, 1.95),
        ('a', 'LOD2', ( 20.0,  -2.0),  60, 1.82),
        ('b', 'LOD2', (-18.0,  1.0), 240, 1.82),
        ('c', 'LOD2', (  1.0, 20.0), 100, 2.08),
        ('a', 'LOD2', (-4.0,  22.0), 190, 2.08),
        ('b', 'LOD2', ( 11.0, 24.0),  40, 2.08),
        ('c', 'LOD1', (-5.0,  9.0),  55, 1.49),
        ('a', 'LOD1', ( 8.0, 14.5), 300, 1.69),
        ('b', 'LOD2', (-11.0, 20.0), 140, 1.95),
        ('c', 'LOD2', ( -2.0, 30.0), 220, 2.21),
        ('a', 'LOD2', ( 22.0,  9.0),  95, 1.95),
    ]
    for v, lod, xy, rz, sc in layout:
        if v in V and lod in V[v]:
            place_tree(V[v][lod], Vector(xy), math.radians(rz), sc)
    for o in list(sap.all_objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(sap)

def build_camera():
    sc = bpy.context.scene
    cd = bpy.data.cameras.new("cam"); cd.lens = 40; cd.sensor_width = 36
    cd.clip_start = 0.05; cd.clip_end = 300
    cd.dof.use_dof = True; cd.dof.aperture_fstop = 2.8
    cam = bpy.data.objects.new("cam", cd); sc.collection.objects.link(cam); sc.camera = cam
    tgt = bpy.data.objects.new("cam_target", None); sc.collection.objects.link(tgt)
    tgt.location = (-0.40, 0.55, 1.18)
    c = cam.constraints.new('TRACK_TO'); c.target = tgt
    c.track_axis = 'TRACK_NEGATIVE_Z'; c.up_axis = 'UP_Y'
    cd.dof.focus_object = tgt
    p0, p1 = Vector((-5.35, -6.05, 1.72)), Vector((-4.15, -4.75, 1.60))
    for f, p in ((1, p0), (NF, p1)):
        cam.location = p; cam.keyframe_insert("location", frame=f)
    for fc in cam.animation_data.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = 'BEZIER'; kp.easing = 'EASE_IN_OUT'
    tgt.location = (-0.40, 0.55, 1.18); tgt.keyframe_insert("location", frame=1)
    tgt.location = (-0.35, 0.55, 1.08); tgt.keyframe_insert("location", frame=NF)
    return cam, tgt

def build_lamp_light():
    lamp = bpy.data.objects["lamp"]
    L = bpy.data.lights.new("lamp_light", 'POINT')
    L.energy = 200.0; L.color = (1.0, 0.70, 0.40); L.shadow_soft_size = 0.06
    o = bpy.data.objects.new("lamp_light", L)
    bpy.context.scene.collection.objects.link(o)
    o.location = lamp.matrix_world @ Vector((0.0, 0.02, 3.45))
    for mtname, strength in (("street_lamp_01_bulb", 30.0), ("street_lamp_01_glass", 1.5)):
        mt = bpy.data.materials.get(mtname)
        if not mt or not mt.use_nodes: continue
        nt = mt.node_tree
        out = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'), None)
        bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if out is None: continue
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (1.0, 0.78, 0.5, 1.0)
        em.inputs["Strength"].default_value = strength
        mix = nt.nodes.new("ShaderNodeAddShader")
        if bsdf is not None: nt.links.new(bsdf.outputs[0], mix.inputs[0])
        nt.links.new(em.outputs[0], mix.inputs[1]); nt.links.new(mix.outputs[0], out.inputs["Surface"])
    return o

# =============================================================== snow simulation
def support_grid(name, objs, x0, x1, y0, y1, cell, zlo, zhi, min_nz=0.45, H_const=None):
    """Rasterise the TOP surface of `objs` (or a constant height plane) into a height grid."""
    nx = int(round((x1 - x0) / cell)) + 1
    ny = int(round((y1 - y0) / cell)) + 1
    H = np.full((ny, nx), np.nan, dtype=np.float64)
    if H_const is not None:
        H[:, :] = H_const
    else:
        inv = [(o, np.array(o.matrix_world.inverted())) for o in objs]
        for j in range(ny):
            y = y0 + j * cell
            for i in range(nx):
                x = x0 + i * cell
                best = np.nan
                for o, im in inv:
                    org = im @ np.array([x, y, 60.0, 1.0])
                    dirn = im[:3, :3] @ np.array([0, 0, -1.0])
                    ok, loc, nor, idx = o.ray_cast(Vector(org[:3]), Vector(dirn))
                    if not ok: continue
                    wz = (np.array(o.matrix_world) @ np.array([loc[0], loc[1], loc[2], 1.0]))[2]
                    wn = (np.array(o.matrix_world)[:3, :3] @ np.array([nor[0], nor[1], nor[2]]))
                    wn /= (np.linalg.norm(wn) + 1e-12)
                    if zlo <= wz <= zhi and wn[2] >= min_nz and (np.isnan(best) or wz > best):
                        best = wz
                H[j, i] = best
    mask = ~np.isnan(H)
    return dict(name=name, x0=x0, y0=y0, cell=cell, nx=nx, ny=ny, H=H, mask=mask,
                expo=np.ones((ny, nx)), counts=np.zeros((ny, nx), dtype=np.float64))

def blur2d(a, sigma, mask=None):
    """mass preserving gaussian blur (masked: only across cells that have a support)"""
    r = max(1, int(round(3 * sigma)))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2); k /= k.sum()
    ap = np.pad(a, r, mode='reflect') if mask is None else np.pad(a * mask, r, mode='constant')
    tmp = np.zeros_like(ap)
    for i, ki in enumerate(k): tmp += ki * np.roll(ap, i - r, axis=0)
    out = np.zeros_like(tmp)
    for i, ki in enumerate(k): out += ki * np.roll(tmp, i - r, axis=1)
    out = out[r:-r, r:-r]
    if mask is not None:
        apm = np.pad(mask.astype(np.float64), r, mode='constant')
        tmp = np.zeros_like(apm)
        for i, ki in enumerate(k): tmp += ki * np.roll(apm, i - r, axis=0)
        w = np.zeros_like(tmp)
        for i, ki in enumerate(k): w += ki * np.roll(tmp, i - r, axis=1)
        w = w[r:-r, r:-r]
        out = out / np.maximum(w, 1e-6)
    return out

WIND = np.array([0.85, 0.38, 0.0])
def splat_kernel(cell, sigma=0.012):
    n = max(0, int(np.ceil(2.2 * sigma / cell)))
    if n == 0:
        return [(0, 0, 1.0)]
    off = []
    tot = 0.0
    for dj in range(-n, n + 1):
        for di in range(-n, n + 1):
            w = math.exp(-0.5 * ((di * cell) ** 2 + (dj * cell) ** 2) / sigma ** 2)
            off.append((di, dj, w)); tot += w
    return [(di, dj, w / tot) for di, dj, w in off]

def simulate_snow(sups, box, seed=12, N=400000, SUB=1, ztop=14.0, track=30000, verbose=True):
    """Dense Lagrangian snowfall: N particles integrated with gravity + air drag
    (terminal speed ~1 m/s) + gusting wind + curl-like turbulence + per-flake flutter.
    Every particle that reaches a support deposits its snow parcel there (a small
    splat, so a parcel covers a physical footprint, not a single point).
    `track` of the particles are recorded every KEYSTEP frames: those are drawn."""
    rng = np.random.default_rng(seed)
    bx0, bx1, by0, by1 = box
    P = np.empty((N, 3), dtype=np.float64); V = np.zeros((N, 3))
    rad = np.clip(rng.lognormal(np.log(0.0045), 0.55, N), 0.0015, 0.014)
    vterm = np.clip(0.85 + 0.35 * (rad / 0.0045) ** 0.4, 0.8, 1.4)
    P[:, 0] = rng.uniform(bx0, bx1, N); P[:, 1] = rng.uniform(by0, by1, N)
    P[:, 2] = rng.uniform(0.3, ztop, N)
    V[:, 2] = -vterm
    ph = rng.uniform(0, 2 * np.pi, (N, 2)); fq = rng.uniform(0.25, 0.8, (N, 2))
    g = 9.81
    dt = 1.0 / FPS / SUB
    keys = list(range(1, NF + 1, KEYSTEP))
    if keys[-1] != NF: keys.append(NF)
    track_idx = rng.choice(N, min(track, N), replace=False)
    pos_snaps = np.zeros((len(keys), len(track_idx), 3), dtype=np.float32)
    kernels = [splat_kernel(sp["cell"]) for sp in sups]
    for sp, kk in zip(sups, kernels):
        sp["kern"] = kk
    landed_total = 0
    t = 0.0
    snaps = []
    Z = P[:, 2].copy()
    for frame in range(1, NF + 1):
        for _ in range(SUB):
            t += dt
            gust = 1.0 + 0.35 * math.sin(0.55 * t + 0.7)
            wx = WIND[0] * gust; wy = WIND[1] * gust
            ax = 0.30 * (np.sin(0.055 * P[:, 1] + 0.8 * t) + 0.5 * np.sin(0.17 * P[:, 2] + 0.3 * P[:, 0]))
            ay = 0.30 * (np.sin(0.050 * P[:, 0] - 0.7 * t) + 0.5 * np.sin(0.15 * P[:, 2] - 0.9 * P[:, 1] + 1.1 * t))
            flx = 0.16 * np.sin(2 * np.pi * fq[:, 0] * t + ph[:, 0])
            fly = 0.16 * np.sin(2 * np.pi * fq[:, 1] * t + ph[:, 1])
            K = g / vterm
            V[:, 0] += K * (wx + ax + flx - V[:, 0]) * dt
            V[:, 1] += K * (wy + ay + fly - V[:, 1]) * dt
            V[:, 2] += (-g + K * (0.0 - V[:, 2])) * dt
            Zprev = Z
            P += V * dt
            Z = P[:, 2]
            # ---- landing (only particles near the floor need the support queries)
            cand = np.nonzero(Z < 4.2)[0]
            if len(cand):
                px, py = P[cand, 0], P[cand, 1]
                surf = np.full(len(cand), -1e9)
                hw = np.full(len(cand), -1, dtype=np.int8)
                hx = np.zeros(len(cand), dtype=np.int32); hy = np.zeros(len(cand), dtype=np.int32)
                zp = Zprev[cand]
                for k, sp in enumerate(sups):
                    ix = np.floor((px - sp["x0"]) / sp["cell"] + 0.5).astype(np.int64)
                    iy = np.floor((py - sp["y0"]) / sp["cell"] + 0.5).astype(np.int64)
                    inb = (ix >= 0) & (ix < sp["nx"]) & (iy >= 0) & (iy < sp["ny"])
                    ixc = np.clip(ix, 0, sp["nx"] - 1); iyc = np.clip(iy, 0, sp["ny"] - 1)
                    okcell = np.where(inb, sp["mask"][iyc, ixc], False)
                    hs = np.where(okcell, sp["H"][iyc, ixc], -1e9)
                    better = okcell & (hs > surf) & (hs <= zp + 0.004)
                    surf = np.where(better, hs, surf)
                    hw = np.where(better, k, hw)
                    hx = np.where(better, ixc, hx); hy = np.where(better, iyc, hy)
                hit = (Z[cand] <= surf + 0.004) & (hw >= 0)
                if hit.any():
                    idx = cand[hit]
                    for k, sp in enumerate(sups):
                        sel = np.nonzero(hit)[0]
                        sel = sel[hw[sel] == k]
                        if not len(sel): continue
                        X0 = hx[sel]; Y0 = hy[sel]
                        wgt = sp["expo"][Y0, X0]
                        for di, dj, w in sp["kern"]:
                            xxi = np.clip(X0 + di, 0, sp["nx"] - 1); yyi = np.clip(Y0 + dj, 0, sp["ny"] - 1)
                            np.add.at(sp["counts"], (yyi, xxi), w * wgt)
                    landed_total += len(idx)
                    P[idx, 0] = rng.uniform(bx0, bx1, len(idx))
                    P[idx, 1] = rng.uniform(by0, by1, len(idx))
                    P[idx, 2] = ztop + rng.uniform(0, 1.5, len(idx))
                    V[idx, 0] = 0.0; V[idx, 1] = 0.0; V[idx, 2] = -vterm[idx]
                    Z[idx] = P[idx, 2]
        if frame in keys:
            pos_snaps[keys.index(frame)] = P[track_idx]
            snaps.append([sp["counts"].copy() for sp in sups])
        if verbose and frame % 60 == 0:
            log(f"  sim frame {frame}/{NF} landed={landed_total}")
    log("sim done: landed events", landed_total)
    # counts[support][key] = cumulative deposited volume per cell (the whole history)
    nk, nsup = len(snaps), len(sups)
    counts = [[snaps[k][si] for k in range(nk)] for si in range(nsup)]
    return dict(keys=keys, pos=pos_snaps, counts=counts,
                radius=rad[track_idx], landed=landed_total)

def depth_series(sups, sim, target_open_depth=0.022, sigma_cells=1.1):
    """counts -> depth (m) per support per key frame, calibrated so the open ground
    gains `target_open_depth` metres over the clip."""
    counts = sim["counts"]
    nk = len(counts[0])
    # calibration: the open ground gains `target_open_depth` metres over the clip.
    # (parcel mass = total snow volume / number of landed parcels; the calibration is one
    #  number for all supports: snowfall intensity, not a per-cell curve.)
    ground = sups[0]
    body = blur2d(counts[0][-1], sigma_cells, ground["mask"]) / (ground["cell"] ** 2)
    open_mask = ground["mask"] & (ground["expo"] > 0.9)
    ref = np.percentile(body[open_mask], 90)
    scale = target_open_depth / max(ref, 1e-12)
    out = []
    for k in range(nk):
        per = []
        for si, sp in enumerate(sups):
            c = blur2d(counts[si][k], sigma_cells, sp["mask"]) / (sp["cell"] ** 2)
            per.append(np.where(sp["mask"], c * scale, 0.0))
        out.append(per)
    return out

# =============================================================== snow geometry
def build_snow_sheet(name, sp, depths, keys, mat, z_off=0.0):
    """Mesh grid on the support, animated with tent-shaped shape keys (1 key / KEYSTEP frames)."""
    nx, ny = sp["nx"], sp["ny"]
    ii, jj = np.meshgrid(np.arange(nx), np.arange(ny))
    x = (sp["x0"] + ii * sp["cell"]).astype(np.float32)
    y = (sp["y0"] + jj * sp["cell"]).astype(np.float32)
    H = np.where(sp["mask"], sp["H"], 0.0).astype(np.float32)
    vid = np.arange(nx * ny).reshape(ny, nx)
    m = sp["mask"]
    quad = m[:-1, :-1] & m[1:, :-1] & m[:-1, 1:] & m[1:, 1:]
    j0, i0 = np.nonzero(quad)
    faces = np.stack([vid[j0, i0], vid[j0, i0 + 1], vid[j0 + 1, i0 + 1], vid[j0 + 1, i0]], axis=1)
    me = bpy.data.meshes.new(name)
    me.vertices.add(nx * ny)
    co = np.stack([x, y, H + z_off], axis=-1).astype(np.float32).ravel()
    me.vertices.foreach_set("co", co)
    me.loops.add(faces.size)
    me.loops.foreach_set("vertex_index", faces.astype(np.int32).ravel())
    me.polygons.add(len(faces))
    me.polygons.foreach_set("loop_start", (np.arange(len(faces)) * 4).astype(np.int32))
    me.polygons.foreach_set("loop_total", np.full(len(faces), 4, dtype=np.int32))
    me.update(calc_edges=True)
    me.validate()
    for p in me.polygons: p.use_smooth = True
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.shape_key_add(name="Basis", from_mix=False)
    Hf = H.ravel()
    for kf, dep in zip(keys, depths):
        kb = ob.shape_key_add(name="k%04d" % kf, from_mix=False)
        z = Hf + np.asarray(dep, dtype=np.float32).ravel() + z_off
        kb.data.foreach_set("co", np.stack([x.ravel(), y.ravel(), z], axis=-1).astype(np.float32).ravel())
        kb.interpolation = 'KEY_LINEAR'
    # tent animation of the key values
    act = ob.data.shape_keys
    kb_list = [kb for kb in act.key_blocks[1:]]
    for i, (kf, kb) in enumerate(zip(keys, kb_list)):
        kb.value = 0.0
        kb.keyframe_insert("value", frame=max(1, kf - KEYSTEP))
        kb.value = 1.0; kb.keyframe_insert("value", frame=kf)
        kb.value = 0.0; kb.keyframe_insert("value", frame=min(NF, kf + KEYSTEP))
    for fc in act.animation_data.action.fcurves:
        for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
    ob.data.shape_keys.use_relative = True
    return ob

FLAKE_SIZE = float(os.environ.get("FLAKE_SIZE", "2.2"))
FLAKE_GN = None
def flake_nodegroup():
    global FLAKE_GN
    if FLAKE_GN: return FLAKE_GN
    ng = bpy.data.node_groups.new("flakes_inst", 'GeometryNodeTree')
    ng.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    gi = ng.nodes.new("NodeGroupInput"); go = ng.nodes.new("NodeGroupOutput")
    ico = ng.nodes.new("GeometryNodeMeshIcoSphere")
    ico.inputs["Radius"].default_value = 1.0
    ico.inputs["Subdivisions"].default_value = 2
    setm = ng.nodes.new("GeometryNodeSetMaterial")
    inst = ng.nodes.new("GeometryNodeInstanceOnPoints")
    na = ng.nodes.new("GeometryNodeInputNamedAttribute")
    na.data_type = 'FLOAT'; na.inputs["Name"].default_value = "rad"
    ng.links.new(ico.outputs["Mesh"], setm.inputs["Geometry"])
    ng.links.new(gi.outputs[0], inst.inputs["Points"])
    ng.links.new(setm.outputs["Geometry"], inst.inputs["Instance"])
    ng.links.new(na.outputs["Attribute"], inst.inputs["Scale"])
    ng.links.new(inst.outputs["Instances"], go.inputs[0])
    FLAKE_GN = ng
    return ng

def build_flakes(sim, keys, mat):
    pos = sim["pos"]
    N = pos.shape[1]
    me = bpy.data.meshes.new("flakes")
    me.vertices.add(N)
    me.vertices.foreach_set("co", pos[0].astype(np.float32).ravel())
    me.update()
    att = me.attributes.new("rad", 'FLOAT', 'POINT')
    rr = np.clip(sim["radius"].astype(np.float32) * FLAKE_SIZE, 0.004, 0.032)
    att.data.foreach_set("value", rr)
    ob = bpy.data.objects.new("flakes", me)
    bpy.context.scene.collection.objects.link(ob)
    me.materials.append(mat)
    ob.shape_key_add(name="Basis", from_mix=False)
    for ki, kf in enumerate(keys):
        kb = ob.shape_key_add(name="k%04d" % kf, from_mix=False)
        kb.data.foreach_set("co", pos[ki].astype(np.float32).ravel())
        kb.interpolation = 'KEY_LINEAR'
    kb_list = ob.data.shape_keys.key_blocks[1:]
    for kf, kb in zip(keys, kb_list):
        kb.value = 0.0; kb.keyframe_insert("value", frame=max(1, kf - KEYSTEP))
        kb.value = 1.0; kb.keyframe_insert("value", frame=kf)
        kb.value = 0.0; kb.keyframe_insert("value", frame=min(NF, kf + KEYSTEP))
    for fc in ob.data.shape_keys.animation_data.action.fcurves:
        for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
    md = ob.modifiers.new("inst", 'NODES'); md.node_group = flake_nodegroup()
    return ob

def flake_material():
    mt = bpy.data.materials.new("snowfall"); mt.use_nodes = True
    nt = mt.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.93, 0.96, 1.0, 1)
    b.inputs["Roughness"].default_value = 0.45
    b.inputs["Emission Color"].default_value = (0.75, 0.83, 1.0, 1)
    b.inputs["Emission Strength"].default_value = 0.35
    b.inputs["Subsurface Weight"].default_value = 0.0
    return mt

# =============================================================== supports
def build_supports(S):
    bench, lamp, stump, rock = S["bench"], S["lamp"], S["stump"], S["rock"]
    def bb(o, pad=0.0):
        mn, mx = bbox_world([o])
        return mn[0] - pad, mx[0] + pad, mn[1] - pad, mx[1] + pad
    bx0, bx1, by0, by1 = bb(bench, 0.02)
    lx0, lx1, ly0, ly1 = bb(lamp)
    sx0, sx1, sy0, sy1 = bb(stump, 0.01)
    rx0, rx1, ry0, ry1 = bb(rock, 0.01)
    sups = []
    ground = support_grid("ground", [], -14.0, 16.0, -14.0, 16.0, 0.25, 0, 0, H_const=0.0)
    # shelter: ground cells with something above them receive much less snow
    for j in range(ground["ny"]):
        y = ground["y0"] + j * ground["cell"]
        for i in range(ground["nx"]):
            x = ground["x0"] + i * ground["cell"]
            for o in (bench, lamp, stump, rock):
                im = np.array(o.matrix_world.inverted())
                org = im @ np.array([x, y, 0.02, 1.0])
                dirn = im[:3, :3] @ np.array([0, 0, 1.0])
                ok, loc, nor, idx = o.ray_cast(Vector(org[:3]), Vector(dirn))
                if ok and (o.matrix_world @ loc).z < 4.5:
                    ground["expo"][j, i] = 0.18
                    break
    sups.append(ground)
    log("ground support %dx%d" % (ground["nx"], ground["ny"]),
        "sheltered cells", int((ground["expo"] < 0.5).sum()))
    seat = support_grid("snow_bench_seat", [bench], bx0, bx1, by0, by1, 0.014, 0.30, 0.68, 0.30)
    back = support_grid("snow_bench_back", [bench], bx0, bx1, by0, by1, 0.014, 0.74, 0.95, 0.30)
    hood = support_grid("snow_lamp", [lamp], lx0 - 0.03, lx1 + 0.03, ly0 - 0.03, ly1 + 0.03, 0.010, 3.15, 3.90, 0.15)
    st = support_grid("snow_stump", [stump], sx0, sx1, sy0, sy1, 0.018, 0.20, 0.45, 0.25)
    rk = support_grid("snow_rock", [rock], rx0, rx1, ry0, ry1, 0.030, 0.35, 1.10, 0.30)
    for s in (seat, back, hood, st, rk):
        log("support", s["name"], "%dx%d" % (s["nx"], s["ny"]), "cells", int(s["mask"].sum()))
        sups.append(s)
    return sups

# =============================================================== render
def setup_render(samples=64, res=(1280, 720), pct=100, motion_blur=True):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    for dt in ('OPTIX', 'CUDA'):
        try:
            prefs.compute_device_type = dt; prefs.get_devices()
            if any(d.type != 'CPU' for d in prefs.devices): break
        except Exception:
            pass
    for d in prefs.devices: d.use = (d.type != 'CPU')
    sc.cycles.device = 'GPU'
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.02
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    sc.cycles.max_bounces = 6
    sc.cycles.transmission_bounces = 4
    sc.cycles.use_motion_blur = motion_blur
    sc.render.motion_blur_shutter = 0.5
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = pct
    sc.render.image_settings.file_format = 'PNG'
    sc.render.fps = FPS
    sc.frame_start, sc.frame_end = 1, NF
    sc.view_settings.view_transform = 'AgX'
    sc.view_settings.look = 'AgX - Medium High Contrast'
    sc.view_settings.exposure = 0.0
    return sc

# =============================================================== main pipeline
def build_all(samples_meta=dict()):
    t0 = time.time()
    os.makedirs(OUT, exist_ok=True); os.makedirs(os.path.join(OUT, "frames"), exist_ok=True)
    S = build_set()
    build_forest(S)
    cam, tgt = build_camera()
    build_lamp_light()
    sups = build_supports(S)
    log("supports built  %.1fs" % (time.time() - t0))
    box = (-14.0, 16.0, -14.0, 16.0)
    cache = os.path.join(TMP, "snowsim_full.npz")
    if os.environ.get("USE_SIM_CACHE") and os.path.exists(cache):
        z = np.load(cache)
        nk, ns = int(z["nk"]), int(z["ns"])
        sim = dict(pos=z["pos"], radius=z["rad"], keys=list(z["keys"]),
                   counts=[[z["c_%d_%d" % (k, i)] for k in range(nk)] for i in range(ns)])
        log("loaded sim cache")
    else:
        sim = simulate_snow(sups, box)
        d = dict(pos=sim["pos"], rad=sim["radius"], keys=np.array(sim["keys"]),
                 nk=len(sim["counts"][0]), ns=len(sim["counts"]))
        for i in range(len(sim["counts"])):
            for k in range(len(sim["counts"][i])):
                d["c_%d_%d" % (k, i)] = sim["counts"][i][k]
        np.savez(cache, **d)
    log("sim ready  %.1fs" % (time.time() - t0))
    depths = depth_series(sups, sim)
    for si, sp in enumerate(sups):
        d_last = depths[-1][si]
        log("  %-16s depth max %.4f m  mean(masked) %.4f m" %
            (sp["name"], float(d_last.max()), float(d_last[sp["mask"]].mean())))
    fresh = snow_material("snow_fresh")
    fm = flake_material()
    for si, sp in enumerate(sups):
        dseries = [d[si] for d in depths]
        zoff = 0.0025 if sp["name"] == "ground" else 0.0
        build_snow_sheet(sp["name"], sp, dseries, sim["keys"], fresh, z_off=zoff)
    build_flakes(sim, sim["keys"], fm)
    setup_render(samples=64)
    sc = bpy.context.scene
    sc.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "scene.blend"))
    log("saved scene.blend  %.1fs" % (time.time() - t0))
    return S, sups, sim

def render_stage(start=1, end=NF, stride=1, res=(1280, 720), samples=64, motion_blur=True):
    sc = bpy.context.scene
    setup_render(samples=samples, res=res, motion_blur=motion_blur)
    fdir = os.path.join(OUT, "frames"); os.makedirs(fdir, exist_ok=True)
    sc.frame_set(start)
    for f in range(start, end + 1, stride):
        out = os.path.join(fdir, "%04d.png" % f)
        if os.path.exists(out): continue
        t = time.time()
        sc.frame_set(f)
        sc.render.filepath = os.path.join(TMP, "r_%04d_" % f)
        bpy.ops.render.render(write_still=True)
        src = sc.render.filepath + ".png"
        if os.path.exists(src): os.replace(src, out)
        log("frame %04d  %.1fs" % (f, time.time() - t))

if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    stage = "all"
    start, end, stride = 1, NF, 1
    samples, rpct, mblur = 64, 100, True
    for i, a in enumerate(argv):
        if a == "--stage": stage = argv[i + 1]
        if a == "--start": start = int(argv[i + 1])
        if a == "--end": end = int(argv[i + 1])
        if a == "--stride": stride = int(argv[i + 1])
        if a == "--samples": samples = int(argv[i + 1])
        if a == "--pct": rpct = int(argv[i + 1])
        if a == "--nomb": mblur = False
    if stage in ("all", "scene"):
        build_all()
    if stage in ("all", "render"):
        if stage == "render":
            bpy.ops.wm.open_mainfile(filepath=os.path.abspath(os.environ.get("SCENE_BLEND", os.path.join(OUT, "scene.blend"))))
        render_stage(start, end, stride, samples=samples, motion_blur=mblur)
