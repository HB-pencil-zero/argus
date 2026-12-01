"""
Sunset over a wide lake on a windy evening -- full pipeline.

Builds the scene from scratch (Poly Haven assets from assets_scenes/sky, read only):
  * Nishita horizon sunset sky (camera sees the sun disc; diffuse lighting uses a sun-free
    copy + explicit sun lamps, including a below-horizon cloud-underside lamp)
  * a large 3D stratocumulus volume slab with wind-advected + 4D-evolving density
  * an Ocean-modifier lake (JONSWAP, wind 9 m/s) with an animated fine-ripple bump and a
    dedicated water-glint sun
  * a procedural grassy bank with ~30k instanced Poly Haven grass clumps driven by a
    travelling 4D wind-gust field (Geometry Nodes)
  * a Poly Haven shoreline tree deformed by the same gust field (Set Position GN)
  * far shore hills + tree-line silhouette

Usage:
  blender -b -P make_scene.py -- build            # writes out/scene.blend
  blender -b -P make_scene.py -- render 1 240     # renders out/frames/####.png
  (rendering in parallel: several blender processes with different ranges + a small
   offset so two workers do not collide)
"""
import bpy, bmesh, math, os, sys, random, time
from mathutils import Vector

ROOT = os.path.dirname(os.path.realpath(__file__))
ASSET = "__ARGUS_ASSETS__/sky"
OUT = os.path.join(ROOT, "out")
FRAMES_DIR = os.path.join(OUT, "frames")
TMP = os.environ.get("TMPDIR", os.path.join(ROOT, "tmp"))

FPS = 24
NFRAMES = 240
W, H = 1280, 720
RNG = random.Random(7)


# ----------------------------------------------------------------------------- helpers
def rad(d):
    return math.radians(d)

def smoothstep(a, b, x):
    if a == b:
        return 0.0 if x < a else 1.0
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)

def hash01(*args):
    h = 0
    for i, a in enumerate(args):
        h = (h * 1000003) ^ int((a + 17.3 * i) * 9973) & 0xffffffff
        h ^= (h >> 13) * 2654435761
    return ((h & 0xffffff) / 0xffffff)

def noise1d(x, seed=0):
    """cheap smooth 1D value noise"""
    xi = math.floor(x)
    xf = x - xi
    a = hash01(xi, seed)
    b = hash01(xi + 1, seed)
    t = xf * xf * (3 - 2 * xf)
    return a * (1 - t) + b * t

def fbm1d(x, seed=0, octaves=4):
    v, amp, f = 0.0, 0.5, 1.0
    for o in range(octaves):
        v += amp * noise1d(x * f, seed + o * 17)
        amp *= 0.5
        f *= 2.0
    return v

def locate_asset_images():
    """Appended assets keep //textures/... paths; make them absolute."""
    fixed = 0
    for img in bpy.data.images:
        fp = img.filepath
        if not fp:
            continue
        if fp.startswith("//"):
            cand = os.path.normpath(os.path.join(os.path.dirname(fp), os.path.basename(fp)))
            # try every textures dir that contains this file
            name = os.path.basename(fp)
            found = None
            for root, dirs, files in os.walk(ASSET):
                if name in files:
                    found = os.path.join(root, name)
                    break
            if found:
                img.filepath = found
                try:
                    img.reload()
                except Exception:
                    pass
                fixed += 1
    print("locate_asset_images: fixed", fixed)

def append_object(blend, name):
    with bpy.data.libraries.load(blend, link=False) as (src, dst):
        dst.objects = [name]
    ob = dst.objects[0]
    return ob


# ----------------------------------------------------------------------------- world / sky
def build_world(sc):
    w = bpy.data.worlds.new("SunsetWorld")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    mix = nt.nodes.new("ShaderNodeMixShader")
    lp = nt.nodes.new("ShaderNodeLightPath")
    bg_cam = nt.nodes.new("ShaderNodeBackground")
    bg_lit = nt.nodes.new("ShaderNodeBackground")

    def sky_node(disc):
        s = nt.nodes.new("ShaderNodeTexSky")
        s.sky_type = 'NISHITA'
        s.sun_elevation = rad(2.15)
        s.sun_rotation = rad(0.0)          # sun straight ahead (+Y)
        s.sun_disc = disc
        s.sun_size = rad(0.62)
        s.sun_intensity = 1.0
        s.altitude = 200.0
        s.air_density = 1.0
        s.dust_density = 1.05
        s.ozone_density = 1.2
        return s

    s_cam = sky_node(True)
    s_lit = sky_node(False)

    def grade(sky):
        # cool, darker zenith; keep the warm horizon glow
        tc = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Generated"], sep.inputs[0])
        mr = nt.nodes.new("ShaderNodeMapRange"); mr.interpolation_type = 'SMOOTHSTEP'
        mr.inputs["From Min"].default_value = 0.03
        mr.inputs["From Max"].default_value = 0.38
        nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (1.10, 0.86, 0.62, 1)
        ramp.color_ramp.elements[1].color = (0.26, 0.34, 0.62, 1)
        nt.links.new(mr.outputs[0], ramp.inputs[0])
        mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'
        mix.inputs[0].default_value = 1.0
        nt.links.new(sky.outputs[0], mix.inputs[6])
        nt.links.new(ramp.outputs[0], mix.inputs[7])
        return mix

    m_cam = grade(s_cam)
    m_lit = grade(s_lit)
    nt.links.new(m_cam.outputs[2], bg_cam.inputs[0])
    nt.links.new(m_lit.outputs[2], bg_lit.inputs[0])
    bg_cam.inputs[1].default_value = 0.165
    bg_lit.inputs[1].default_value = 0.165
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0])
    nt.links.new(bg_lit.outputs[0], mix.inputs[1])
    nt.links.new(bg_cam.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])


def make_sun(name, elev_deg, strength, color, angle_deg=0.9,
             glossy=False, diffuse=True, volume=True,
             receiver_collection=None):
    ld = bpy.data.lights.new(name, 'SUN')
    ld.energy = strength
    ld.color = color
    ld.angle = rad(angle_deg)
    ob = bpy.data.objects.new(name, ld)
    bpy.context.scene.collection.objects.link(ob)
    to_sun = Vector((0.0, math.cos(rad(elev_deg)), math.sin(rad(elev_deg))))
    ob.rotation_euler = (-to_sun).to_track_quat('-Z', 'Y').to_euler()
    ob.visible_glossy = glossy
    ob.visible_diffuse = diffuse
    ob.visible_volume_scatter = volume
    ob.visible_transmission = False
    if receiver_collection is not None:
        ob.light_linking.receiver_collection = receiver_collection
    return ob


def build_lights(sc, cloud_col):
    # main low sun: lights terrain/clouds, must not sear a white mirror stripe on the lake
    make_sun("sun_main", 2.15, 3.05, (1.0, 0.52, 0.26), 0.9,
             glossy=False, diffuse=True, volume=True)
    # dedicated glint sun: only the glossy lake sees it -> broken golden wave glints
    make_sun("sun_glint", 2.15, 6.5, (1.0, 0.50, 0.22), 1.4,
             glossy=True, diffuse=False, volume=False)
    # below-horizon lamp lighting the 3D cloud bases amber-rose
    make_sun("sun_cloudbase", -2.6, 7.0, (1.0, 0.36, 0.14), 2.8,
             glossy=False, diffuse=True, volume=True,
             receiver_collection=cloud_col)


# ----------------------------------------------------------------------------- camera
def build_camera(sc):
    cd = bpy.data.cameras.new("Camera")
    cam = bpy.data.objects.new("Camera", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    cd.lens = 35.0
    cd.sensor_width = 36.0
    cd.clip_start = 0.1
    cd.clip_end = 30000.0
    cam.location = (0.0, -16.0, 2.0)
    cam.rotation_euler = (rad(90.0 + 1.9), 0.0, 0.0)   # fixed camera, 1.9 deg up
    return cam


# ----------------------------------------------------------------------------- bank
def shore_y(x):
    return 1.2 * math.sin(x * 0.11) + 0.5 * math.sin(x * 0.27 + 1.0)

def bank_height(x, y):
    ys = shore_y(x)
    if y < ys:
        base = 0.05 + 0.075 * (ys - y)
        bumps = (0.045 * math.sin(x * 0.61 + y * 0.37)
                 + 0.030 * math.sin(x * 1.7 - y * 0.9 + 2.1)
                 + 0.020 * math.sin(x * 3.3 + y * 2.7))
        return base + bumps
    else:
        return 0.05 - 0.9 * (y - ys)

def build_bank(sc):
    nx, ny = 150, 90
    x0, x1 = -70.0, 70.0
    y0, y1 = -70.0, 6.0
    verts, faces = [], []
    for j in range(ny):
        y = y0 + (y1 - y0) * j / (ny - 1)
        for i in range(nx):
            x = x0 + (x1 - x0) * i / (nx - 1)
            verts.append((x, y, bank_height(x, y)))
    for j in range(ny - 1):
        for i in range(nx - 1):
            a = j * nx + i
            faces.append((a, a + 1, a + nx + 1, a + nx))
    me = bpy.data.meshes.new("BankMesh")
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new("GrassBank", me)
    sc.collection.objects.link(ob)
    mat = build_ground_material()
    me.materials.append(mat)
    return ob

def load_image_abs(path):
    img = bpy.data.images.load(path, check_existing=True)
    img.filepath = path
    return img

def build_ground_material():
    mat = bpy.data.materials.new("WetGrassGround")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = load_image_abs(os.path.join(ASSET, "textures/leafy_grass/textures/leafy_grass_diff_2k.jpg"))
    tex.image.colorspace_settings.name = 'sRGB'
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.55, 0.55, 0.55)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs[0], tex.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.003, 0.004, 0.002, 1)
    ramp.color_ramp.elements[1].color = (0.016, 0.017, 0.007, 1)
    nt.links.new(tex.outputs["Color"], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.92
    bsdf.inputs["Specular IOR Level"].default_value = 0.25
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    return mat


# ----------------------------------------------------------------------------- grass
def make_clump(name, nblades, height, width, seed):
    import bmesh
    rng = random.Random(seed)
    bm = bmesh.new()
    col = bm.loops.layers.float_color.new("Col") if hasattr(bm.loops.layers, "float_color") else None
    if col is None:
        try:
            col = bm.loops.layers.color.new("Col")
        except Exception:
            col = None
    for b in range(nblades):
        ang = rng.uniform(0, 6.28318)
        r = 0.07 * math.sqrt(rng.random())
        ox, oy = r * math.cos(ang), r * math.sin(ang)
        h = height * rng.uniform(0.6, 1.15)
        lean_dir = rng.uniform(0, 6.28318)
        lean = rng.uniform(0.10, 0.42)
        wid = width * rng.uniform(0.6, 1.2)
        segs = 3
        prev = None
        for k in range(segs + 1):
            t = k / segs
            # curved blade: bend more toward the tip
            dx = math.cos(lean_dir) * lean * h * t * t * 0.9
            dy = math.sin(lean_dir) * lean * h * t * t * 0.9
            z = h * t * (1.0 - 0.12 * t * t)
            w = wid * (1.0 - 0.85 * t) * 0.5
            px, py = -math.sin(lean_dir), math.cos(lean_dir)
            cx, cy = ox + dx, oy + dy
            v1 = bm.verts.new((cx - px * w, cy - py * w, z))
            v2 = bm.verts.new((cx + px * w, cy + py * w, z))
            if prev is not None:
                f = bm.faces.new((prev[0], prev[1], v2, v1))
                if col is not None:
                    for lp in f.loops:
                        zz = lp.vert.co.z / max(1e-5, h)
                        base = (0.030, 0.038, 0.014)
                        tip = (0.085, 0.080, 0.030)
                        c = tuple(base[i] + (tip[i] - base[i]) * min(1.0, zz * 1.2) for i in range(3))
                        lp[col] = (c[0], c[1], c[2], 1.0)
            prev = (v1, v2)
    me = bpy.data.meshes.new(name + "Mesh")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    mat = grass_blade_material()
    me.materials.append(mat)
    return ob


_GRASS_MAT = None
def grass_blade_material():
    global _GRASS_MAT
    if _GRASS_MAT is not None:
        return _GRASS_MAT
    mat = bpy.data.materials.new("GrassBlade")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    attr = nt.nodes.new("ShaderNodeAttribute"); attr.attribute_name = "Col"
    nt.links.new(attr.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.62
    bsdf.inputs["Specular IOR Level"].default_value = 0.35
    trans = nt.nodes.new("ShaderNodeBsdfTranslucent")
    nt.links.new(attr.outputs["Color"], trans.inputs["Color"])
    mix = nt.nodes.new("ShaderNodeMixShader"); mix.inputs[0].default_value = 0.14
    nt.links.new(bsdf.outputs[0], mix.inputs[1]); nt.links.new(trans.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    _GRASS_MAT = mat
    return mat


def build_grass_source_collection():
    col = bpy.data.collections.new("GrassSources")
    bpy.context.scene.collection.children.link(col)
    specs = [("grass_clump_short", 14, 0.13, 0.020, 101),
             ("grass_clump_mid", 16, 0.21, 0.024, 202),
             ("grass_clump_tall", 16, 0.29, 0.026, 303)]
    obs = []
    for nm, nb, h, w, sd in specs:
        ob = make_clump(nm, nb, h, w, sd)
        col.objects.link(ob)
        ob.hide_render = True
        obs.append(ob)
        print("grass source", ob.name, len(ob.data.polygons), "polys")
    return col, obs


def geometry_node_group(name, inputs, outputs):
    ng = bpy.data.node_groups.new(name, 'GeometryNodeTree')
    for nm, typ, io in inputs:
        ng.interface.new_socket(name=nm, in_out=io, socket_type=typ)
    for nm, typ, io in outputs:
        ng.interface.new_socket(name=nm, in_out=io, socket_type=typ)
    return ng


def build_grass_scatter(bank, src_col):
    ng = geometry_node_group("GrassWind", [("Geometry", 'NodeSocketGeometry', 'INPUT')],
                             [("Geometry", 'NodeSocketGeometry', 'OUTPUT')])
    nt = ng
    N = nt.nodes
    L = nt.links
    gin = N.new("NodeGroupInput")
    gout = N.new("NodeGroupOutput")

    dist = N.new("GeometryNodeDistributePointsOnFaces")
    dist.distribute_method = 'RANDOM'
    dist.inputs["Density"].default_value = 55.0
    dist.inputs["Seed"].default_value = 3
    L.new(gin.outputs[0], dist.inputs["Mesh"])

    # mask: only the visible bank rectangle, above water
    pos = N.new("GeometryNodeInputPosition")
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(pos.outputs[0], sep.inputs[0])
    def cmp(op, soc, val):
        n = N.new("ShaderNodeMath"); n.operation = op
        n.inputs[1].default_value = val
        L.new(sep.outputs[soc], n.inputs[0]); return n
    ax = cmp('ABSOLUTE', 'X', 0.0)
    lt_x = cmp('LESS_THAN', 'X', 26.0)
    gt_y = cmp('GREATER_THAN', 'Y', -30.0)
    lt_y = cmp('LESS_THAN', 'Y', 4.0)
    ge_z = cmp('GREATER_THAN', 'Z', 0.02)
    m1 = N.new("ShaderNodeMath"); m1.operation = 'MULTIPLY'
    L.new(lt_x.outputs[0], m1.inputs[0]); L.new(gt_y.outputs[0], m1.inputs[1])
    m2 = N.new("ShaderNodeMath"); m2.operation = 'MULTIPLY'
    L.new(m1.outputs[0], m2.inputs[0]); L.new(lt_y.outputs[0], m2.inputs[1])
    m3 = N.new("ShaderNodeMath"); m3.operation = 'MULTIPLY'
    L.new(m2.outputs[0], m3.inputs[0]); L.new(ge_z.outputs[0], m3.inputs[1])
    dele = N.new("GeometryNodeDeleteGeometry"); dele.domain = 'POINT'
    L.new(dist.outputs["Points"], dele.inputs["Geometry"])
    L.new(m3.outputs[0], dele.inputs["Selection"])

    pts = dele.outputs[0]

    def sock(coll, name, typ):
        for s_ in coll:
            if s_.name == name and s_.type == typ:
                return s_
        raise KeyError(name + " " + typ)

    def float_out(n):
        return sock(n.outputs, "Value", 'VALUE')
    def int_out(n):
        return sock(n.outputs, "Value", 'INT')

    # random values per point
    rnd_z = N.new("FunctionNodeRandomValue"); rnd_z.data_type = 'FLOAT'
    sock(rnd_z.inputs, "Min", 'VALUE').default_value = 0.0
    sock(rnd_z.inputs, "Max", 'VALUE').default_value = 6.28318
    rnd_z.inputs["Seed"].default_value = 11
    rnd_s = N.new("FunctionNodeRandomValue"); rnd_s.data_type = 'FLOAT'
    sock(rnd_s.inputs, "Min", 'VALUE').default_value = 0.72
    sock(rnd_s.inputs, "Max", 'VALUE').default_value = 1.55
    rnd_s.inputs["Seed"].default_value = 12
    rnd_i = N.new("FunctionNodeRandomValue"); rnd_i.data_type = 'INT'
    sock(rnd_i.inputs, "Min", 'INT').default_value = 0
    sock(rnd_i.inputs, "Max", 'INT').default_value = 2
    rnd_i.inputs["Seed"].default_value = 13
    rnd_p = N.new("FunctionNodeRandomValue"); rnd_p.data_type = 'FLOAT'
    sock(rnd_p.inputs, "Min", 'VALUE').default_value = 0.0
    sock(rnd_p.inputs, "Max", 'VALUE').default_value = 6.28318
    rnd_p.inputs["Seed"].default_value = 14

    t = N.new("GeometryNodeInputSceneTime")

    # travelling gust field: noise sampled at (x - wind*t)
    scale = N.new("ShaderNodeVectorMath"); scale.operation = 'MULTIPLY'
    scale.inputs[1].default_value = (1 / 9.0, 1 / 9.0, 1 / 9.0)
    L.new(pos.outputs[0], scale.inputs[0])
    shift = N.new("ShaderNodeVectorMath"); shift.operation = 'ADD'
    comb = N.new("ShaderNodeCombineXYZ")
    wind = N.new("ShaderNodeMath"); wind.operation = 'MULTIPLY'
    wind.inputs[1].default_value = -3.40   # gust fronts sweep across the meadow
    L.new(t.outputs["Seconds"], wind.inputs[0])
    L.new(wind.outputs[0], comb.inputs["X"])
    L.new(comb.outputs[0], shift.inputs[1])
    L.new(scale.outputs[0], shift.inputs[0])
    noise = N.new("ShaderNodeTexNoise")
    noise.noise_dimensions = '4D'
    noise.inputs["Scale"].default_value = 1.0
    noise.inputs["Detail"].default_value = 3.0
    noise.inputs["Roughness"].default_value = 0.5
    L.new(shift.outputs[0], noise.inputs["Vector"])
    wt = N.new("ShaderNodeMath"); wt.operation = 'MULTIPLY'; wt.inputs[1].default_value = 0.45
    L.new(t.outputs["Seconds"], wt.inputs[0]); L.new(wt.outputs[0], noise.inputs["W"])
    gust = N.new("ShaderNodeMapRange"); gust.interpolation_type = 'SMOOTHSTEP'
    gust.inputs["From Min"].default_value = 0.30; gust.inputs["From Max"].default_value = 0.72
    gust.inputs["To Min"].default_value = 0.0; gust.inputs["To Max"].default_value = 1.0
    L.new(noise.outputs["Fac"], gust.inputs["Value"])

    # harmonic sway with per-point phase
    ph = N.new("ShaderNodeMath"); ph.operation = 'ADD'
    L.new(t.outputs["Seconds"], ph.inputs[0])
    ph2 = N.new("ShaderNodeMath"); ph2.operation = 'MULTIPLY'
    ph2.inputs[1].default_value = 5.05    # 0.80 Hz gust flutter (card 0.6-1.1 Hz)
    L.new(ph.outputs[0], ph2.inputs[0])
    ph3 = N.new("ShaderNodeMath"); ph3.operation = 'MULTIPLY_ADD'
    ph3.inputs[1].default_value = 1.0
    L.new(float_out(rnd_p), ph3.inputs[0]); L.new(ph2.outputs[0], ph3.inputs[2])
    sn = N.new("ShaderNodeMath"); sn.operation = 'SINE'
    L.new(ph3.outputs[0], sn.inputs[0])

    # angle = (0.09 + 0.42*gust + 0.05*sway) * (0.55+0.6*scaleRand)
    # angle = (0.14 + 0.60*gust + 0.22*sway) * (0.55+0.6*scaleRand)
    a1 = N.new("ShaderNodeMath"); a1.operation = 'MULTIPLY'; a1.inputs[1].default_value = 0.60
    L.new(gust.outputs[0], a1.inputs[0])
    a2 = N.new("ShaderNodeMath"); a2.operation = 'MULTIPLY'; a2.inputs[1].default_value = 0.22
    L.new(sn.outputs[0], a2.inputs[0])
    a3 = N.new("ShaderNodeMath"); a3.operation = 'ADD'
    L.new(a1.outputs[0], a3.inputs[0]); L.new(a2.outputs[0], a3.inputs[1])
    a4 = N.new("ShaderNodeMath"); a4.operation = 'ADD'; a4.inputs[1].default_value = 0.14
    L.new(a3.outputs[0], a4.inputs[0])
    a5 = N.new("ShaderNodeMath"); a5.operation = 'MULTIPLY_ADD'; a5.inputs[1].default_value = 0.6
    a5.inputs[2].default_value = 0.55
    L.new(float_out(rnd_s), a5.inputs[0])
    a6 = N.new("ShaderNodeMath"); a6.operation = 'MULTIPLY'
    L.new(a4.outputs[0], a6.inputs[0]); L.new(a5.outputs[0], a6.inputs[1])

    # instance source
    ci = N.new("GeometryNodeCollectionInfo")
    ci.inputs["Collection"].default_value = src_col
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = False
    iop = N.new("GeometryNodeInstanceOnPoints")
    L.new(pts, iop.inputs["Points"])
    L.new(ci.outputs[0], iop.inputs["Instance"])
    iop.inputs["Pick Instance"].default_value = True
    L.new(int_out(rnd_i), iop.inputs["Instance Index"])

    # random yaw
    eul = N.new("ShaderNodeCombineXYZ")
    L.new(float_out(rnd_z), eul.inputs["Z"])
    L.new(eul.outputs[0], iop.inputs["Rotation"])
    # scale
    scv = N.new("ShaderNodeCombineXYZ")
    L.new(float_out(rnd_s), scv.inputs["X"])
    L.new(float_out(rnd_s), scv.inputs["Y"])
    L.new(float_out(rnd_s), scv.inputs["Z"])
    L.new(scv.outputs[0], iop.inputs["Scale"])

    # wind lean about +Y, per instance
    rot = N.new("GeometryNodeRotateInstances")
    L.new(iop.outputs[0], rot.inputs["Instances"])
    axv = N.new("ShaderNodeCombineXYZ")
    axv.inputs["X"].default_value = 0.0
    L.new(a6.outputs[0], axv.inputs["Y"])
    axv.inputs["Z"].default_value = 0.0
    L.new(axv.outputs[0], rot.inputs["Rotation"])
    rot.inputs["Local Space"].default_value = True

    L.new(rot.outputs[0], gout.inputs[0])

    # attach to bank
    mod = bank.modifiers.new("GrassScatter", 'NODES')
    mod.node_group = ng
    return ng


# ----------------------------------------------------------------------------- tree
def build_tree(sc, src_col=None):
    blend = os.path.join(ASSET, "models/island_tree_01/island_tree_01_2k.blend")
    ob = append_object(blend, "island_tree_01_LOD1")
    if not ob:
        raise RuntimeError("tree append failed")
    sc.collection.objects.link(ob)
    ob.location = (-3.4, -4.0, bank_height(-3.4, -4.0) - 0.05)
    ob.scale = (0.80, 0.80, 0.80)
    ob.rotation_euler = (0, 0, rad(37))
    print("tree before decimate", len(ob.data.vertices), "verts", len(ob.data.polygons), "polys")
    # the tree is a silhouette framing the shot -> keep ~40k polys so per-frame
    # wind deformation + Cycles sync stays cheap
    dec = ob.modifiers.new("Decimate", 'DECIMATE')
    dec.decimate_type = 'COLLAPSE'
    dec.ratio = max(0.02, 16000.0 / max(1, len(ob.data.polygons)))
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.modifier_apply(modifier=dec.name)
    print("tree decimated", len(ob.data.vertices), "verts", len(ob.data.polygons), "polys")

    # wind deform: bend grows with height, travelling gust + leaf flutter
    ng = geometry_node_group("TreeWind", [("Geometry", 'NodeSocketGeometry', 'INPUT')],
                             [("Geometry", 'NodeSocketGeometry', 'OUTPUT')])
    N, L = ng.nodes, ng.links
    gin = N.new("NodeGroupInput"); gout = N.new("NodeGroupOutput")
    pos = N.new("GeometryNodeInputPosition")
    sep = N.new("ShaderNodeSeparateXYZ"); L.new(pos.outputs[0], sep.inputs[0])
    t = N.new("GeometryNodeInputSceneTime")

    # gust noise, advected
    m1 = N.new("ShaderNodeVectorMath"); m1.operation = 'MULTIPLY'
    m1.inputs[1].default_value = (1 / 7.0, 1 / 7.0, 1 / 7.0)
    L.new(pos.outputs[0], m1.inputs[0])
    comb = N.new("ShaderNodeCombineXYZ")
    wt = N.new("ShaderNodeMath"); wt.operation = 'MULTIPLY'; wt.inputs[1].default_value = -1.90
    L.new(t.outputs["Seconds"], wt.inputs[0]); L.new(wt.outputs[0], comb.inputs["X"])
    add = N.new("ShaderNodeVectorMath"); add.operation = 'ADD'
    L.new(m1.outputs[0], add.inputs[0]); L.new(comb.outputs[0], add.inputs[1])
    nz = N.new("ShaderNodeTexNoise"); nz.noise_dimensions = '4D'
    nz.inputs["Detail"].default_value = 3.0; nz.inputs["Roughness"].default_value = 0.5
    L.new(add.outputs[0], nz.inputs["Vector"])
    w2 = N.new("ShaderNodeMath"); w2.operation = 'MULTIPLY'; w2.inputs[1].default_value = 0.35
    L.new(t.outputs["Seconds"], w2.inputs[0]); L.new(w2.outputs[0], nz.inputs["W"])

    # high frequency leaf flutter
    m2 = N.new("ShaderNodeVectorMath"); m2.operation = 'MULTIPLY'
    m2.inputs[1].default_value = (0.9, 0.9, 0.9)
    L.new(pos.outputs[0], m2.inputs[0])
    comb2 = N.new("ShaderNodeCombineXYZ")
    w3 = N.new("ShaderNodeMath"); w3.operation = 'MULTIPLY'; w3.inputs[1].default_value = -2.2
    L.new(t.outputs["Seconds"], w3.inputs[0]); L.new(w3.outputs[0], comb2.inputs["X"])
    add2 = N.new("ShaderNodeVectorMath"); add2.operation = 'ADD'
    L.new(m2.outputs[0], add2.inputs[0]); L.new(comb2.outputs[0], add2.inputs[1])
    nz2 = N.new("ShaderNodeTexNoise"); nz2.noise_dimensions = '4D'
    nz2.inputs["Scale"].default_value = 1.7; nz2.inputs["Detail"].default_value = 2.0
    L.new(add2.outputs[0], nz2.inputs["Vector"])
    w4 = N.new("ShaderNodeMath"); w4.operation = 'MULTIPLY'; w4.inputs[1].default_value = 3.4
    L.new(t.outputs["Seconds"], w4.inputs[0]); L.new(w4.outputs[0], nz2.inputs["W"])

    # height weight (tree is ~5 m in local space)
    hw = N.new("ShaderNodeMath"); hw.operation = 'DIVIDE'; hw.inputs[1].default_value = 5.2
    L.new(sep.outputs["Z"], hw.inputs[0])
    hc = N.new("ShaderNodeMath"); hc.operation = 'MINIMUM'; hc.inputs[1].default_value = 1.0
    L.new(hw.outputs[0], hc.inputs[0])
    hh = N.new("ShaderNodeMath"); hh.operation = 'POWER'; hh.inputs[1].default_value = 1.7
    L.new(hc.outputs[0], hh.inputs[0])

    # dx = hh * (0.055 + 0.35*gust + 0.03*flutter)
    # dx = hh * (0.055 + 0.62*gust + 0.09*flutter)
    g1 = N.new("ShaderNodeMath"); g1.operation = 'MULTIPLY'; g1.inputs[1].default_value = 0.62
    L.new(nz.outputs["Fac"], g1.inputs[0])
    g2 = N.new("ShaderNodeMath"); g2.operation = 'MULTIPLY'; g2.inputs[1].default_value = 0.090
    L.new(nz2.outputs["Fac"], g2.inputs[0])
    g3 = N.new("ShaderNodeMath"); g3.operation = 'ADD'
    L.new(g1.outputs[0], g3.inputs[0]); L.new(g2.outputs[0], g3.inputs[1])
    g4 = N.new("ShaderNodeMath"); g4.operation = 'ADD'; g4.inputs[1].default_value = 0.045
    L.new(g3.outputs[0], g4.inputs[0])
    g5 = N.new("ShaderNodeMath"); g5.operation = 'MULTIPLY'
    L.new(g4.outputs[0], g5.inputs[0]); L.new(hh.outputs[0], g5.inputs[1])

    # dy = hh * 0.14*(gust-0.45) + flutter
    dy1 = N.new("ShaderNodeMath"); dy1.operation = 'SUBTRACT'; dy1.inputs[1].default_value = 0.5
    L.new(nz.outputs["Fac"], dy1.inputs[0])
    dy2 = N.new("ShaderNodeMath"); dy2.operation = 'MULTIPLY'; dy2.inputs[1].default_value = 0.22
    L.new(dy1.outputs[0], dy2.inputs[0])
    dy3 = N.new("ShaderNodeMath"); dy3.operation = 'MULTIPLY'
    L.new(dy2.outputs[0], dy3.inputs[0]); L.new(hh.outputs[0], dy3.inputs[1])
    dy4 = N.new("ShaderNodeMath"); dy4.operation = 'MULTIPLY'; dy4.inputs[1].default_value = 0.090
    L.new(nz2.outputs["Fac"], dy4.inputs[0])
    dy5 = N.new("ShaderNodeMath"); dy5.operation = 'MULTIPLY'
    L.new(dy4.outputs[0], dy5.inputs[0]); L.new(hh.outputs[0], dy5.inputs[1])
    dy6 = N.new("ShaderNodeMath"); dy6.operation = 'ADD'
    L.new(dy3.outputs[0], dy6.inputs[0]); L.new(dy5.outputs[0], dy6.inputs[1])

    off = N.new("ShaderNodeCombineXYZ")
    L.new(g5.outputs[0], off.inputs["X"]); L.new(dy6.outputs[0], off.inputs["Y"])
    setp = N.new("GeometryNodeSetPosition")
    L.new(gin.outputs[0], setp.inputs["Geometry"])
    L.new(off.outputs[0], setp.inputs["Offset"])
    L.new(setp.outputs[0], gout.inputs[0])

    mod = ob.modifiers.new("TreeWind", 'NODES')
    mod.node_group = ng
    return ob


# ----------------------------------------------------------------------------- water
def set_linear(idblock):
    """Force every keyframe of an ID's action to linear interpolation."""
    ad = getattr(idblock, "animation_data", None)
    if not ad or not ad.action:
        return
    act = ad.action
    fcurves = list(getattr(act, "fcurves", []))
    if not fcurves:  # Blender 4.4+ slotted actions
        for layer in getattr(act, "layers", []):
            for strip in layer.strips:
                for cb in getattr(strip, "channelbags", []):
                    fcurves += list(cb.fcurves)
    for fc in fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = 'LINEAR'


def water_material(time_val_node_holder=None):
    """Wind-blown lake water.

    Card `break-mirror-flat-lake-into-wind-driven-golden-wavelets`:
    * dark teal-amber absorption base (0.015, 0.025, 0.030) so non-glint facets read as dark
      water instead of flat orange paint,
    * sharp glossy BSDF (IOR 1.333, roughness 0.06),
    * two *cross-scrolling* travelling ripple bump layers evaluated in **world space** (the old
      material used Object coordinates, which span ~1 unit on the big far sheet, so the ripple
      noise was constant -> mirror),
    * the fine chop layer fades out with distance so the far water does not alias into sand.
    """
    mat = bpy.data.materials.new("LakeWater")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.015, 0.025, 0.030, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.06
    bsdf.inputs["IOR"].default_value = 1.333
    bsdf.inputs["Specular IOR Level"].default_value = 0.62

    # world-space X/Y of the water surface -> metres, independent of object scale
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(sep.outputs["X"], comb.inputs["X"])
    nt.links.new(sep.outputs["Y"], comb.inputs["Y"])
    comb.inputs["Z"].default_value = 0.0

    def ripple_layer(scale, loc1, w1, detail, rough):
        mp = nt.nodes.new("ShaderNodeMapping")
        nt.links.new(comb.outputs[0], mp.inputs["Vector"])
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.noise_dimensions = '4D'
        nz.inputs["Scale"].default_value = scale
        nz.inputs["Detail"].default_value = detail
        nz.inputs["Roughness"].default_value = rough
        nt.links.new(mp.outputs[0], nz.inputs["Vector"])
        mp.inputs["Location"].default_value = (0.0, 0.0, 0.0)
        mp.inputs["Location"].keyframe_insert("default_value", frame=1)
        mp.inputs["Location"].default_value = loc1
        mp.inputs["Location"].keyframe_insert("default_value", frame=NFRAMES)
        nz.inputs["W"].default_value = 0.0
        nz.inputs["W"].keyframe_insert("default_value", frame=1)
        nz.inputs["W"].default_value = w1
        nz.inputs["W"].keyframe_insert("default_value", frame=NFRAMES)
        return nz

    def mul(node_out, k):
        m = nt.nodes.new("ShaderNodeMath")
        m.operation = 'MULTIPLY'
        m.inputs[1].default_value = k
        nt.links.new(node_out, m.inputs[0])
        return m

    # layer A: ~0.5 m travelling ripple chop, cross-scrolls along +X/-Y (~2.6 m/s)
    nzA = ripple_layer(1.9, (-26.0, -15.0, 0.0), 7.0, 8.0, 0.62)
    # layer B: ~0.15 m fine chop, cross-scrolls along -X/+Y
    nzB = ripple_layer(6.5, (24.0, -38.0, 0.0), -11.0, 6.0, 0.55)
    # distance fade for the fine chop (no aliasing near the horizon)
    cam = nt.nodes.new("ShaderNodeCameraData")
    fade = nt.nodes.new("ShaderNodeMapRange")
    fade.interpolation_type = 'SMOOTHSTEP'
    fade.inputs["From Min"].default_value = 40.0
    fade.inputs["From Max"].default_value = 500.0
    fade.inputs["To Min"].default_value = 1.0
    fade.inputs["To Max"].default_value = 0.18
    nt.links.new(cam.outputs["View Z Depth"], fade.inputs["Value"])
    aA = mul(nzA.outputs["Fac"], 0.62)
    aB = mul(nzB.outputs["Fac"], 0.38)
    aBf = nt.nodes.new("ShaderNodeMath")
    aBf.operation = 'MULTIPLY'
    nt.links.new(aB.outputs[0], aBf.inputs[0])
    nt.links.new(fade.outputs[0], aBf.inputs[1])

    bumpA = nt.nodes.new("ShaderNodeBump")
    bumpA.inputs["Strength"].default_value = 0.55
    bumpA.inputs["Distance"].default_value = 0.22
    nt.links.new(aA.outputs[0], bumpA.inputs["Height"])
    bumpB = nt.nodes.new("ShaderNodeBump")
    bumpB.inputs["Strength"].default_value = 0.35
    bumpB.inputs["Distance"].default_value = 0.07
    nt.links.new(aBf.outputs[0], bumpB.inputs["Height"])
    nt.links.new(bumpA.outputs[0], bumpB.inputs["Normal"])
    nt.links.new(bumpB.outputs[0], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    set_linear(nt)
    return mat


def build_water(sc):
    """Ocean-modifier lake with real 2-5 m swell + 0.15-0.4 m chop.

    NOTE on the Ocean modifier: with geometry_mode='GENERATE' + repeat, Blender builds
    `resolution**2 * repeat` quads per axis over `spatial_size * repeat` metres.  So the
    previous settings (resolution 8, repeat 6, spatial size 70) gave 8.75 m per facet, which
    erased every wave shorter than ~17 m.  resolution 8 / spatial size 24 -> 0.375 m facets.
    repeat 14 -> 336 m of animated water right in front of the camera (that band covers
    image rows ~405-561; the flat sheet behind it only fills the last few rows under the
    horizon).
    """
    SPATIAL, RES, REPEAT = 24, 8, 14      # card: spatial 18-28, wind 7-10, chop 1.3

    def make_ocean(name, ss, res, rep, y_start, wave_scale):
        """Ocean tile grid; with GENERATE+repeat the grid spans
        [loc-ss/2, loc+ss/2+ss*(rep-1)] and has res**2*rep quads per axis."""
        bpy.ops.mesh.primitive_plane_add(size=float(ss),
                                         location=(0, y_start + 0.5 * ss, 0))
        ob = bpy.context.object
        ob.name = name
        m = ob.modifiers.new("Ocean", 'OCEAN')
        m.geometry_mode = 'GENERATE'
        m.resolution = res
        m.viewport_resolution = res
        m.spatial_size = ss
        m.repeat_x = rep
        m.repeat_y = rep
        m.spectrum = 'JONSWAP'
        m.wind_velocity = 9.0
        m.wave_scale = wave_scale
        m.choppiness = 1.3
        m.wave_alignment = 0.35
        m.damping = 0.5
        m.use_normals = True
        m.use_foam = False
        m.time = 1.0     # card: linear 1.0 @ frame 1 -> 11.0 @ frame 240 (waves travel)
        m.keyframe_insert("time", frame=1)
        m.time = 11.0
        m.keyframe_insert("time", frame=NFRAMES)
        set_linear(ob)
        print("lake %-10s ss %4d res %d rep %2d facets %6.2f m  y %.1f..%.1f  verts ~%d" % (
            name, ss, res, rep, ss / float(res * res), y_start,
            y_start + ss / 2.0 + ss * rep, (res * res * rep + 1) ** 2))
        return y_start + ss / 2.0 + ss * rep

    # near water: 0.375 m facets, real swell + chop, 336 m of animated geometry
    end_near = make_ocean("LakeOcean", SPATIAL, RES, REPEAT, -4.0, 0.45)
    # mid water: 5.6 m facets, 1.2 km; keeps tilted facets (glints) out to the far shore
    end_mid = make_ocean("LakeOceanMid", 200, 6, 7, end_near - 8.0, 0.20)

    mat = water_material(None)
    for nm in ("LakeOcean", "LakeOceanMid"):
        bpy.data.objects[nm].data.materials.append(mat)

    # far lake: flat sheet carrying the lake to the horizon.  It starts where the ocean
    # tiles end (no z-fighting / no flat sheet poking through the waves) and its ripple
    # bump normals break the reflection into moving glints.
    y0 = end_mid - 12.0
    y1 = 6400.0
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0, 0.5 * (y0 + y1), 0))
    far = bpy.context.object
    far.name = "LakeFar"
    far.scale = (9000.0, 0.5 * (y1 - y0), 1.0)
    far.data.materials.append(mat)
    print("lake: far sheet y %.1f..%.1f" % (y0, y1))
    return bpy.data.objects["LakeOcean"], far


# ----------------------------------------------------------------------------- far shore
def ribbon(name, y0, xhalf, nx, hmin, hmax, seed, mat, wobble=0.0):
    verts, faces = [], []
    for i in range(nx):
        x = -xhalf + 2 * xhalf * i / (nx - 1)
        h = hmin + (hmax - hmin) * fbm1d(x / 260.0, seed=seed, octaves=4) ** 1.5
        y = y0 + wobble * math.sin(x / 900.0 + seed)
        verts.append((x, y, 0.0))
        verts.append((x, y, h))
    for i in range(nx - 1):
        a = 2 * i
        faces.append((a, a + 2, a + 3, a + 1))
    me = bpy.data.meshes.new(name + "Mesh")
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    me.materials.append(mat)
    return ob


def simple_mat(name, color, rough=0.95, emission=None, em_strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    b = mat.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    if emission is not None:
        b.inputs["Emission Color"].default_value = (*emission, 1)
        b.inputs["Emission Strength"].default_value = em_strength
    return mat


def build_far_shore(sc):
    # dark tree line on the far shore
    m_trees = simple_mat("FarTreesMat", (0.008, 0.012, 0.010), 0.9,
                         emission=(0.20, 0.13, 0.09), em_strength=0.05)
    ribbon("FarTrees", 3540.0, 11000.0, 1200, 3.0, 10.0, 21, m_trees, wobble=35.0)
    # low dark shoreline ridge
    m_shore = simple_mat("FarShoreMat", (0.013, 0.017, 0.018), 0.95,
                         emission=(0.30, 0.19, 0.12), em_strength=0.07)
    ribbon("FarShore", 3800.0, 14000.0, 420, 2.0, 11.0, 3, m_shore, wobble=280.0)
    # atmospheric-haze hills much farther away
    m_hills = simple_mat("HazeHillsMat", (0.045, 0.042, 0.048), 0.98,
                         emission=(0.70, 0.50, 0.36), em_strength=0.045)
    ribbon("HazeHills", 9500.0, 22000.0, 500, 35.0, 260.0, 9, m_hills, wobble=600.0)


# ----------------------------------------------------------------------------- clouds
def build_clouds(sc):
    col = bpy.data.collections.new("Clouds")
    sc.collection.children.link(col)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 16000, 1500))
    box = bpy.context.object
    box.name = "CloudVolume"
    box.scale = (32000.0, 28000.0, 2200.0)   # world: x +-16 km, y 2..30 km, z 0.4..2.6 km
    # move from scene collection to Clouds collection
    for c in list(box.users_collection):
        c.objects.unlink(box)
    col.objects.link(box)

    mat = bpy.data.materials.new("CloudVolumeMat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    pv = nt.nodes.new("ShaderNodeVolumePrincipled")
    pv.inputs["Color"].default_value = (0.80, 0.83, 0.88, 1)
    pv.inputs["Anisotropy"].default_value = 0.35
    pv.inputs["Absorption Color"].default_value = (0.85, 0.82, 0.80, 1)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]

    # time value (seconds), keyframed
    tv = nt.nodes.new("ShaderNodeValue"); tv.name = "CloudTime"
    tv.outputs[0].default_value = 0.0
    tv.outputs[0].keyframe_insert("default_value", frame=1)
    tv.outputs[0].default_value = 10.0
    tv.outputs[0].keyframe_insert("default_value", frame=NFRAMES)
    for fc in mat.node_tree.animation_data.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = 'LINEAR'

    def noise4(scale, detail, rough, wind_speed, wspeed, order):
        vm = nt.nodes.new("ShaderNodeVectorMath"); vm.operation = 'MULTIPLY'
        vm.inputs[1].default_value = (1.0 / scale, 1.0 / scale, 2.2 / scale)
        nt.links.new(pos, vm.inputs[0])
        comb = nt.nodes.new("ShaderNodeCombineXYZ")
        mul = nt.nodes.new("ShaderNodeMath"); mul.operation = 'MULTIPLY'
        mul.inputs[1].default_value = -wind_speed
        nt.links.new(tv.outputs[0], mul.inputs[0])
        nt.links.new(mul.outputs[0], comb.inputs["X"])
        add = nt.nodes.new("ShaderNodeVectorMath"); add.operation = 'ADD'
        nt.links.new(vm.outputs[0], add.inputs[0]); nt.links.new(comb.outputs[0], add.inputs[1])
        nz = nt.nodes.new("ShaderNodeTexNoise"); nz.noise_dimensions = '4D'
        nz.inputs["Scale"].default_value = 1.0
        nz.inputs["Detail"].default_value = detail
        nz.inputs["Roughness"].default_value = rough
        nt.links.new(add.outputs[0], nz.inputs["Vector"])
        nm = nt.nodes.new("ShaderNodeMath"); nm.operation = 'MULTIPLY'; nm.inputs[1].default_value = wspeed
        nt.links.new(tv.outputs[0], nm.inputs[0]); nt.links.new(nm.outputs[0], nz.inputs["W"])
        return nz

    n1 = noise4(2500.0, 7.0, 0.56, 13.0, 0.045, 0)
    n2 = noise4(420.0, 4.0, 0.55, 13.0, 0.09, 1)

    ero = nt.nodes.new("ShaderNodeMath"); ero.operation = 'MULTIPLY'; ero.inputs[1].default_value = 0.22
    nt.links.new(n2.outputs["Fac"], ero.inputs[0])
    d1 = nt.nodes.new("ShaderNodeMath"); d1.operation = 'SUBTRACT'
    nt.links.new(n1.outputs["Fac"], d1.inputs[0]); nt.links.new(ero.outputs[0], d1.inputs[1])
    cov = nt.nodes.new("ShaderNodeMapRange"); cov.interpolation_type = 'SMOOTHSTEP'
    cov.inputs["From Min"].default_value = 0.455
    cov.inputs["From Max"].default_value = 0.515
    cov.inputs["To Min"].default_value = 0.0
    cov.inputs["To Max"].default_value = 1.0
    nt.links.new(d1.outputs[0], cov.inputs["Value"])

    sep = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(pos, sep.inputs[0])
    # vertical profile: flat-ish base ~1.1 km, body, rounded top ~2.15 km
    b1 = nt.nodes.new("ShaderNodeMapRange"); b1.interpolation_type = 'SMOOTHSTEP'
    b1.inputs["From Min"].default_value = 600.0; b1.inputs["From Max"].default_value = 1050.0
    nt.links.new(sep.outputs["Z"], b1.inputs["Value"])
    b2 = nt.nodes.new("ShaderNodeMapRange"); b2.interpolation_type = 'SMOOTHSTEP'
    b2.inputs["From Min"].default_value = 1850.0; b2.inputs["From Max"].default_value = 2500.0
    b2.inputs["To Min"].default_value = 1.0; b2.inputs["To Max"].default_value = 0.0
    nt.links.new(sep.outputs["Z"], b2.inputs["Value"])
    vp = nt.nodes.new("ShaderNodeMath"); vp.operation = 'MULTIPLY'
    nt.links.new(b1.outputs[0], vp.inputs[0]); nt.links.new(b2.outputs[0], vp.inputs[1])

    # border fade (never see the box)
    def fade(sock, a, bw):
        f1 = nt.nodes.new("ShaderNodeMapRange"); f1.interpolation_type = 'SMOOTHSTEP'
        f1.inputs["From Min"].default_value = a - bw; f1.inputs["From Max"].default_value = a + bw
        nt.links.new(sock, f1.inputs["Value"])
        return f1
    # x +-16 km: use abs(x)
    ax = nt.nodes.new("ShaderNodeMath"); ax.operation = 'ABSOLUTE'
    nt.links.new(sep.outputs["X"], ax.inputs[0])
    fx = fade(ax.outputs[0], 16000.0, 1200.0)
    fx.inputs["To Min"].default_value = 1.0; fx.inputs["To Max"].default_value = 0.0
    # y near/far
    fy1 = nt.nodes.new("ShaderNodeMapRange"); fy1.interpolation_type = 'SMOOTHSTEP'
    fy1.inputs["From Min"].default_value = 2000.0; fy1.inputs["From Max"].default_value = 3600.0
    nt.links.new(sep.outputs["Y"], fy1.inputs["Value"])
    fy2 = nt.nodes.new("ShaderNodeMapRange"); fy2.interpolation_type = 'SMOOTHSTEP'
    fy2.inputs["From Min"].default_value = 28000.0; fy2.inputs["From Max"].default_value = 30000.0
    fy2.inputs["To Min"].default_value = 1.0; fy2.inputs["To Max"].default_value = 0.0
    nt.links.new(sep.outputs["Y"], fy2.inputs["Value"])
    fxy = nt.nodes.new("ShaderNodeMath"); fxy.operation = 'MULTIPLY'
    nt.links.new(fx.outputs[0], fxy.inputs[0]); nt.links.new(fy1.outputs[0], fxy.inputs[1])
    fxy2 = nt.nodes.new("ShaderNodeMath"); fxy2.operation = 'MULTIPLY'
    nt.links.new(fxy.outputs[0], fxy2.inputs[0]); nt.links.new(fy2.outputs[0], fxy2.inputs[1])

    dens = nt.nodes.new("ShaderNodeMath"); dens.operation = 'MULTIPLY'
    nt.links.new(cov.outputs[0], dens.inputs[0]); nt.links.new(vp.outputs[0], dens.inputs[1])
    dens2 = nt.nodes.new("ShaderNodeMath"); dens2.operation = 'MULTIPLY'
    nt.links.new(dens.outputs[0], dens2.inputs[0]); nt.links.new(fxy2.outputs[0], dens2.inputs[1])
    dens3 = nt.nodes.new("ShaderNodeMath"); dens3.operation = 'MULTIPLY'; dens3.inputs[1].default_value = 0.10
    nt.links.new(dens2.outputs[0], dens3.inputs[0])
    nt.links.new(dens3.outputs[0], pv.inputs["Density"])
    nt.links.new(pv.outputs[0], out.inputs["Volume"])
    box.data.materials.append(mat)
    return box, col


# ----------------------------------------------------------------------------- render setup
def setup_render(sc, samples=12):
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'GPU'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    try:                      # card: render on OPTIX when it is available
        prefs.compute_device_type = 'OPTIX'
        prefs.get_devices()
        if not any(d.type == 'OPTIX' for d in prefs.devices):
            raise RuntimeError('no OPTIX devices')
    except Exception as exc:
        print('OPTIX unavailable (%s) -> CUDA' % exc)
        prefs.compute_device_type = 'CUDA'
        prefs.get_devices()
    for d in prefs.devices:
        d.use = True
    print('compute device type', prefs.compute_device_type,
          [(d.name, d.type, d.use) for d in prefs.devices])
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.06
    sc.cycles.use_persistent_data = True   # keep the shared geometry on the GPU between frames
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    try:
        sc.cycles.denoising_use_gpu = True
    except Exception:
        pass
    sc.cycles.volume_bounces = 2
    sc.cycles.volume_step_rate = 5.0
    sc.cycles.volume_max_steps = 384
    sc.cycles.max_bounces = 8
    sc.cycles.glossy_bounces = 4
    sc.cycles.transmission_bounces = 8
    sc.cycles.transparent_max_bounces = 8
    sc.render.resolution_x = W
    sc.render.resolution_y = H
    sc.render.resolution_percentage = 100
    sc.render.fps = FPS
    sc.frame_start = 1
    sc.frame_end = NFRAMES
    sc.view_settings.view_transform = 'AgX'
    sc.view_settings.look = 'AgX - Medium High Contrast'
    sc.view_settings.exposure = -0.30
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGB'
    sc.render.image_settings.color_depth = '8'
    sc.render.use_file_extension = True


# ----------------------------------------------------------------------------- build
def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = FPS
    sc.frame_start = 1
    sc.frame_end = NFRAMES
    build_world(sc)
    cam = build_camera(sc)
    bank = build_bank(sc)
    src_col, _ = build_grass_source_collection()
    build_grass_scatter(bank, src_col)
    build_tree(sc)
    build_water(sc)
    build_far_shore(sc)
    box, cloud_col = build_clouds(sc)
    build_lights(sc, cloud_col)
    locate_asset_images()
    setup_render(sc, samples=12)
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(FRAMES_DIR, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "scene.blend"))
    print("SAVED", os.path.join(OUT, "scene.blend"))


def render_range(a, b, samples=None, res=None, prefix="frames", step=1, outdir=None):
    sc = bpy.context.scene
    if samples:
        sc.cycles.samples = samples
    if res:
        sc.render.resolution_x, sc.render.resolution_y = res
    target = outdir or FRAMES_DIR
    os.makedirs(target, exist_ok=True)
    os.makedirs(FRAMES_DIR, exist_ok=True)
    for f in range(a, b + 1, step):
        path = os.path.join(target, "%04d.png" % f)
        done_elsewhere = os.path.exists(os.path.join(FRAMES_DIR, "%04d.png" % f))
        if (os.path.exists(path) and os.path.getsize(path) > 1000) or done_elsewhere:
            continue
        sc.frame_set(f)
        sc.render.filepath = path
        t = time.time()
        bpy.ops.render.render(write_still=True)
        print("RENDERED", f, round(time.time() - t, 2), flush=True)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    cmd = argv[0] if argv else "build"
    if cmd == "build":
        build()
    elif cmd == "render":
        a, b = int(argv[1]), int(argv[2])
        spp = int(argv[3]) if len(argv) > 3 else None
        outdir = os.path.join(OUT, argv[4]) if len(argv) > 4 else None
        render_range(a, b, samples=spp, outdir=outdir)
    elif cmd == "test":
        # test 1 640 360 32
        f = int(argv[1]); res = (int(argv[2]), int(argv[3])); spp = int(argv[4])
        bpy.ops.wm.open_mainfile(filepath=os.path.join(OUT, "scene.blend"))
        sc = bpy.context.scene
        sc.cycles.samples = spp
        sc.render.resolution_x, sc.render.resolution_y = res
        sc.frame_set(f)
        sc.render.filepath = os.path.join(TMP, "test_%04d.png" % f)
        t = time.time()
        bpy.ops.render.render(write_still=True)
        print("TEST RENDER", f, round(time.time() - t, 2))
