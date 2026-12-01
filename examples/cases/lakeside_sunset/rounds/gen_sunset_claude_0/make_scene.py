# make_scene.py - sunset over a lake on a windy evening (Blender 4.5, Cycles)
# Usage (from the round folder):
#   blender -b -P make_scene.py -- build              -> builds scene, saves out/scene.blend
#   blender -b -P make_scene.py -- test F [pct] [spp]  -> renders test frame F to out/test_F.png
#   blender -b -P make_scene.py -- render S E          -> renders frames S..E into out/frames/####.png
#   python make_scene.py video                          -> ffmpeg out/frames -> out/video.mp4
import sys, os, math, glob, random, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
ASSETS = "__ARGUS_ASSETS__/sky"
FPS = 24
NFRAMES = 240

# ---------------------------------------------------------------- wind (single source of truth)
WIND_DIR_DEG = -18.0          # direction the wind blows TO, measured from +X towards +Y (left->right, slightly towards camera)
WIND_SURFACE = 7.0            # m/s near the ground/water
WIND_CLOUDS = 30.0            # m/s at cloud height
GUST_SPEED = 6.0              # speed at which gust patches travel over the grass (m/s)
WD = (math.cos(math.radians(WIND_DIR_DEG)), math.sin(math.radians(WIND_DIR_DEG)))
CLOUD_DIR_DEG = WIND_DIR_DEG + 8.0   # slight veer with height
CD = (math.cos(math.radians(CLOUD_DIR_DEG)), math.sin(math.radians(CLOUD_DIR_DEG)))

SUN_ELEV = 3.0                # degrees
SUN_AZ = 9.0                  # degrees from +Y towards +X (camera looks along +Y)

CAM_Z = 2.8
EXPOSURE = -0.6


def video():
    frames = os.path.join(OUT, "frames", "%04d.png")
    cmd = ["ffmpeg", "-y", "-framerate", str(FPS), "-i", frames, "-c:v", "libx264", "-pix_fmt", "yuv420p",
           "-crf", "17", "-preset", "slow", os.path.join(OUT, "video.mp4")]
    print(" ".join(cmd))
    subprocess.check_call(cmd)


try:
    import bpy
except ImportError:          # plain python: only the video step
    video()
    sys.exit(0)

import bpy
import numpy as np
from mathutils import Vector, Euler

rng = np.random.default_rng(7)
random.seed(7)


# ---------------------------------------------------------------- helpers
def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def sines_noise(x, y, scale, octaves=5, seed=0):
    r = np.random.default_rng(seed)
    v = np.zeros_like(x, dtype=np.float64)
    amp, fr = 1.0, 1.0 / scale
    tot = 0.0
    for o in range(octaves):
        for k in range(3):
            a = r.uniform(0, 2 * np.pi)
            ph = r.uniform(0, 2 * np.pi)
            v += amp * np.sin((x * np.cos(a) + y * np.sin(a)) * fr * 2 * np.pi + ph)
            tot += amp
        amp *= 0.5
        fr *= 2.03
    return v / tot * 1.7


def mesh_from_grid(name, X, Y, Z):
    ny, nx = X.shape
    verts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1)
    idx = np.arange(nx * ny).reshape(ny, nx)
    a = idx[:-1, :-1].ravel(); b = idx[:-1, 1:].ravel(); c = idx[1:, 1:].ravel(); d = idx[1:, :-1].ravel()
    faces = np.stack([a, b, c, d], 1)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.astype(np.float32).ravel())
    me.loops.add(len(faces) * 4)
    me.loops.foreach_set("vertex_index", faces.astype(np.int32).ravel())
    me.polygons.add(len(faces))
    me.polygons.foreach_set("loop_start", (np.arange(len(faces)) * 4).astype(np.int32))
    me.polygons.foreach_set("loop_total", np.full(len(faces), 4, np.int32))
    me.update(calc_edges=True)
    me.validate()
    me.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def points_object(name, pts):
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(pts))
    me.vertices.foreach_set("co", np.asarray(pts, np.float32).ravel())
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def append_objects(blend, names):
    with bpy.data.libraries.load(blend, link=False) as (src, dst):
        dst.objects = [n for n in src.objects if n in names]
    return [o for o in dst.objects if o is not None]


def source_collection(name, objs):
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    for o in objs:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)
        o.location = (0, 0, 0)
        o.rotation_euler = (0, 0, 0)
        o.parent = None
    bpy.context.view_layer.layer_collection.children[name].exclude = True
    return col


def lin_fcurves(idblock):
    ad = idblock.animation_data
    if ad and ad.action:
        for fc in ad.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = 'LINEAR'
            fc.extrapolation = 'LINEAR'


# ---------------------------------------------------------------- geometry-node builders
class NB:
    """tiny helper to build node trees"""
    def __init__(self, tree):
        self.t = tree
        self.n = tree.nodes
        self.l = tree.links

    def node(self, typ, x=0, y=0, **props):
        nd = self.n.new(typ)
        nd.location = (x, y)
        for k, v in props.items():
            setattr(nd, k, v)
        return nd

    def link(self, a, b):
        self.l.new(a, b)

    def math(self, op, a, b=None, c=None):
        nd = self.node('ShaderNodeMath', operation=op)
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                nd.inputs[i].default_value = v
            else:
                self.link(v, nd.inputs[i])
        return nd.outputs[0]

    def vmath(self, op, a, b=None, scale=None):
        nd = self.node('ShaderNodeVectorMath', operation=op)
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (tuple, list)):
                nd.inputs[i].default_value = v
            else:
                self.link(v, nd.inputs[i])
        if scale is not None:
            if isinstance(scale, (int, float)):
                nd.inputs[3].default_value = scale
            else:
                self.link(scale, nd.inputs[3])
        return nd.outputs['Value'] if op in ('LENGTH', 'DOT_PRODUCT', 'DISTANCE') else nd.outputs['Vector']

    def sep(self, v):
        nd = self.node('ShaderNodeSeparateXYZ')
        self.link(v, nd.inputs[0])
        return nd.outputs

    def comb(self, x=0.0, y=0.0, z=0.0):
        nd = self.node('ShaderNodeCombineXYZ')
        for i, v in enumerate((x, y, z)):
            if isinstance(v, (int, float)):
                nd.inputs[i].default_value = v
            else:
                self.link(v, nd.inputs[i])
        return nd.outputs[0]


def new_gn(name):
    ng = bpy.data.node_groups.new(name, 'GeometryNodeTree')
    ng.interface.new_socket(name="Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket(name="Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    b = NB(ng)
    gi = b.node('NodeGroupInput', -800, 0)
    go = b.node('NodeGroupOutput', 1200, 0)
    return ng, b, gi, go


def gn_scatter(name, collection, n_children, smin, smax, seed, wind=None, tilt=0.0):
    """instance children of `collection` on the vertices of the object; optional wind bending (realized)."""
    ng, b, gi, go = new_gn(name)
    ci = b.node('GeometryNodeCollectionInfo', -600, -300)
    ci.inputs['Collection'].default_value = collection
    ci.inputs['Separate Children'].default_value = True
    ci.inputs['Reset Children'].default_value = True
    iop = b.node('GeometryNodeInstanceOnPoints', -200, 0)
    b.link(gi.outputs[0], iop.inputs['Points'])
    b.link(ci.outputs[0], iop.inputs['Instance'])
    iop.inputs['Pick Instance'].default_value = True
    ri = b.node('FunctionNodeRandomValue', -500, -500, data_type='INT')
    ri.inputs['Min'].default_value = 0
    ri.inputs['Max'].default_value = n_children - 1
    ri.inputs['Seed'].default_value = seed
    b.link(ri.outputs[2], iop.inputs['Instance Index'])
    rr = b.node('FunctionNodeRandomValue', -500, -700, data_type='FLOAT')
    rr.inputs[2].default_value = 0.0
    rr.inputs[3].default_value = 6.2831
    rr.inputs['Seed'].default_value = seed + 1
    rt = b.node('FunctionNodeRandomValue', -500, -900, data_type='FLOAT_VECTOR')
    rt.inputs[0].default_value = (-tilt, -tilt, 0)
    rt.inputs[1].default_value = (tilt, tilt, 0)
    rt.inputs['Seed'].default_value = seed + 3
    rot = b.vmath('ADD', rt.outputs[0], b.comb(0.0, 0.0, rr.outputs[1]))
    b.link(rot, iop.inputs['Rotation'])
    rs = b.node('FunctionNodeRandomValue', -500, -1100, data_type='FLOAT')
    rs.inputs[2].default_value = smin
    rs.inputs[3].default_value = smax
    rs.inputs['Seed'].default_value = seed + 2
    b.link(rs.outputs[1], iop.inputs['Scale'])
    geo = iop.outputs[0]
    if wind:
        # remember the root of every clump, then realize so every vertex can bend in the wind
        st = b.node('GeometryNodeStoreNamedAttribute', 100, 0, data_type='FLOAT_VECTOR', domain='INSTANCE')
        st.inputs['Name'].default_value = "root"
        b.link(geo, st.inputs['Geometry'])
        b.link(b.node('GeometryNodeInputPosition').outputs[0], st.inputs['Value'])
        st2 = b.node('GeometryNodeStoreNamedAttribute', 250, 0, data_type='FLOAT', domain='INSTANCE')
        st2.inputs['Name'].default_value = "phase"
        b.link(st.outputs[0], st2.inputs['Geometry'])
        rp = b.node('FunctionNodeRandomValue', 100, -300, data_type='FLOAT')
        rp.inputs[2].default_value = 0.0
        rp.inputs[3].default_value = 1.0
        rp.inputs['Seed'].default_value = seed + 9
        b.link(rp.outputs[1], st2.inputs['Value'])
        real = b.node('GeometryNodeRealizeInstances', 400, 0)
        b.link(st2.outputs[0], real.inputs[0])
        geo = wind_deform(b, real.outputs[0], wind)
    b.link(geo, go.inputs[0])
    return ng


def wind_deform(b, geo, w):
    """Kinematic wind model: a turbulent gust field advected with the wind (Taylor frozen turbulence)
    plus per-clump flutter; bending offset grows with height^2 above the clump root (cantilever)."""
    root = b.node('GeometryNodeInputNamedAttribute', data_type='FLOAT_VECTOR')
    root.inputs['Name'].default_value = "root"
    phase = b.node('GeometryNodeInputNamedAttribute', data_type='FLOAT')
    phase.inputs['Name'].default_value = "phase"
    pos = b.node('GeometryNodeInputPosition').outputs[0]
    t = b.node('GeometryNodeInputSceneTime').outputs['Seconds']
    rootv = root.outputs['Attribute']
    h = b.math('MAXIMUM', b.math('SUBTRACT', b.sep(pos)[2], b.sep(rootv)[2]), 0.0)
    # gust field sampled at root - wind*t   (patches travel downwind)
    adv = b.comb(b.math('MULTIPLY', t, -w['gust_speed'] * WD[0]), b.math('MULTIPLY', t, -w['gust_speed'] * WD[1]), 0.0)
    q = b.vmath('ADD', rootv, adv)
    nz = b.node('ShaderNodeTexNoise', noise_dimensions='4D')
    b.link(q, nz.inputs['Vector'])
    b.link(b.math('MULTIPLY', t, 0.15), nz.inputs['W'])
    nz.inputs['Scale'].default_value = 1.0 / w['gust_size']
    nz.inputs['Detail'].default_value = 2.0
    gust = b.math('MULTIPLY', b.math('SUBTRACT', nz.outputs['Fac'], 0.38), 3.0)
    gust = b.math('MAXIMUM', b.math('MINIMUM', gust, 1.0), 0.0)
    gust = b.math('MULTIPLY', gust, gust)
    # flutter: fast oscillation with per-clump phase, amplitude grows with the gust
    ph = b.math('MULTIPLY', phase.outputs['Attribute'], 6.2831)
    fl = b.math('SINE', b.math('ADD', b.math('MULTIPLY', t, 2 * math.pi * w['flutter_hz']), ph))
    fl2 = b.math('SINE', b.math('ADD', b.math('MULTIPLY', t, 2 * math.pi * w['flutter_hz'] * 1.73), b.math('MULTIPLY', ph, 2.0)))
    flut = b.math('MULTIPLY', b.math('ADD', fl, b.math('MULTIPLY', fl2, 0.5)), b.math('ADD', w['flutter'], b.math('MULTIPLY', gust, w['flutter'] * 2.0)))
    k = b.math('ADD', b.math('ADD', w['base'], b.math('MULTIPLY', gust, w['gust'])), flut)
    hh = b.math('MULTIPLY', h, h)
    mag = b.math('MULTIPLY', k, hh)
    mag = b.math('MINIMUM', mag, b.math('MULTIPLY', h, 0.8))  # never bend more than ~40 deg-ish
    dz = b.math('DIVIDE', b.math('MULTIPLY', b.math('MULTIPLY', mag, mag), -0.5), b.math('ADD', h, 0.02))
    off = b.comb(b.math('MULTIPLY', mag, WD[0]), b.math('MULTIPLY', mag, WD[1]), dz)
    sp = b.node('GeometryNodeSetPosition')
    b.link(geo, sp.inputs['Geometry'])
    b.link(off, sp.inputs['Offset'])
    return sp.outputs[0]


# ---------------------------------------------------------------- scene parts
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def setup_render(scene):
    scene.render.engine = 'CYCLES'
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = NFRAMES
    c = scene.cycles
    c.device = 'GPU'
    c.samples = 28
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.05
    c.adaptive_min_samples = 12
    c.use_denoising = True
    c.denoiser = 'OPENIMAGEDENOISE'
    c.max_bounces = 6
    c.diffuse_bounces = 2
    c.glossy_bounces = 2
    c.transmission_bounces = 4
    c.volume_bounces = 1
    c.transparent_max_bounces = 16
    c.caustics_reflective = False
    c.caustics_refractive = False
    c.sample_clamp_indirect = 8.0
    c.volume_max_steps = 160
    c.volume_step_rate = 1.0
    scene.render.use_persistent_data = True
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.color_depth = '8'
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Punchy'
    scene.view_settings.exposure = EXPOSURE
    scene.render.filepath = os.path.join(OUT, "frames", "")
    scene.render.use_file_extension = True


def enable_gpu():
    prefs = bpy.context.preferences.addons['cycles'].preferences
    for typ in ('OPTIX', 'CUDA'):
        try:
            prefs.compute_device_type = typ
            prefs.get_devices()
            devs = [d for d in prefs.devices if d.type == typ]
            if devs:
                for d in prefs.devices:
                    d.use = (d.type == typ)
                print("GPU devices:", [(d.name, d.type, d.use) for d in prefs.devices])
                return
        except Exception as e:
            print("gpu", typ, e)


def sun_dir():
    e, a = math.radians(SUN_ELEV), math.radians(SUN_AZ)
    return Vector((math.cos(e) * math.sin(a), math.cos(e) * math.cos(a), math.sin(e)))


def make_world(scene):
    w = bpy.data.worlds.new("Sky")
    scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    b = NB(nt)
    nt.nodes.clear()
    out = b.node('ShaderNodeOutputWorld', 800, 0)
    skies = []
    for i, disc in enumerate((True, False)):
        s = b.node('ShaderNodeTexSky', 0, 300 * i, sky_type='NISHITA')
        s.sun_disc = disc
        s.sun_elevation = math.radians(SUN_ELEV)
        s.sun_rotation = math.radians(SUN_AZ)   # Nishita azimuth runs clockwise from +Y (checked in a test render)
        s.sun_size = math.radians(0.75)
        s.sun_intensity = 0.6
        s.altitude = 30.0
        s.air_density = 1.3
        s.dust_density = 3.0
        s.ozone_density = 1.0
        skies.append(s)
    bg = b.node('ShaderNodeBackground', 300, 0)
    lp = b.node('ShaderNodeLightPath', 0, 600)
    mix = b.node('ShaderNodeMixRGB', 200, 200)
    b.link(lp.outputs['Is Camera Ray'], mix.inputs[0])
    b.link(skies[1].outputs[0], mix.inputs[1])
    b.link(skies[0].outputs[0], mix.inputs[2])
    b.link(mix.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = 1.0
    b.link(bg.outputs[0], out.inputs[0])
    w.cycles.sampling_method = 'MANUAL'
    w.cycles.sample_map_resolution = 2048

    # matched sun lamp: lights everything and gives the glitter path on the water
    ld = bpy.data.lights.new("Sun", 'SUN')
    ld.energy = SUN_STRENGTH
    ld.color = SUN_COLOR
    ld.angle = math.radians(0.75)
    ob = bpy.data.objects.new("Sun", ld)
    scene.collection.objects.link(ob)
    ob.rotation_euler = sun_dir().to_track_quat('Z', 'Y').to_euler()
    ob.visible_camera = False


SUN_STRENGTH = 9.0
SUN_COLOR = (1.0, 0.52, 0.26)


def make_camera(scene):
    cd = bpy.data.cameras.new("Cam")
    cd.lens = 26
    cd.sensor_width = 36
    cd.clip_start = 0.1
    cd.clip_end = 100000
    ob = bpy.data.objects.new("Cam", cd)
    scene.collection.objects.link(ob)
    ob.location = (0, 0, CAM_Z)
    ob.rotation_euler = (math.radians(90 + 2.5), 0, 0)
    scene.camera = ob
    return ob


# --- foreground bank -----------------------------------------------------------
def y_edge(x):
    return 9.5 + 1.3 * np.sin(0.21 * x + 1.0) + 0.6 * np.sin(0.53 * x + 2.0)


def ground_z(x, y):
    ye = y_edge(x)
    z = 1.5 * (1 - smoothstep(ye - 4.0, ye + 1.5, y)) - 0.6 * smoothstep(ye, ye + 4.0, y)
    z += 0.08 * sines_noise(x, y, 3.0, 3, seed=3) * (1 - smoothstep(ye, ye + 2, y))
    return z


def make_ground():
    xs = np.linspace(-30, 30, 481)
    ys = np.linspace(-3, 18, 211)
    X, Y = np.meshgrid(xs, ys)
    Z = ground_z(X, Y)
    ob = mesh_from_grid("Bank", X, Y, Z)
    # material: leafy grass / mud texture
    m = bpy.data.materials.new("Bank")
    m.use_nodes = True
    nt = m.node_tree
    b = NB(nt)
    bsdf = nt.nodes['Principled BSDF']
    tc = b.node('ShaderNodeTexCoord', -900, 0)
    mp = b.node('ShaderNodeMapping', -700, 0)
    mp.inputs['Scale'].default_value = (0.6, 0.6, 0.6)
    b.link(tc.outputs['Object'], mp.inputs[0])
    tdir = os.path.join(ASSETS, "textures", "brown_mud_leaves_01", "textures")
    di = b.node('ShaderNodeTexImage', -400, 200)
    di.image = bpy.data.images.load(os.path.join(tdir, "brown_mud_leaves_01_diff_2k.jpg"))
    b.link(mp.outputs[0], di.inputs[0])
    hsv = b.node('ShaderNodeHueSaturation', -150, 200)
    hsv.inputs['Value'].default_value = 0.6
    b.link(di.outputs[0], hsv.inputs['Color'])
    b.link(hsv.outputs[0], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.9
    ob.data.materials.append(m)
    return ob


def make_grass():
    blend1 = glob.glob(os.path.join(ASSETS, "models", "grass_medium_01", "*.blend"))[0]
    blend2 = glob.glob(os.path.join(ASSETS, "models", "grass_medium_02", "*.blend"))[0]
    n1 = ["grass_medium_01_%s_%s_LOD1" % (s, v) for s in ("large", "mid", "tall") for v in "abc"]
    n2 = ["grass_medium_02_%s" % v for v in "abcde"]
    objs = append_objects(blend1, n1) + append_objects(blend2, n2)
    tall = [o for o in objs if "tall" in o.name or "medium_02" in o.name]
    low = [o for o in objs if o not in tall]
    col_t = source_collection("GrassTall", tall)
    col_l = source_collection("GrassLow", low)

    # scatter points on the bank
    N = 9000
    xs = rng.uniform(-14, 14, N * 3)
    ys = rng.uniform(1.8, 12.5, N * 3)
    keep = np.abs(xs) < 0.72 * ys + 1.6
    ye = y_edge(xs)
    dens = 0.65 + 0.35 * sines_noise(xs, ys, 4.0, 2, seed=11)
    dens *= 1 - smoothstep(ye + 0.3, ye + 1.2, ys)
    keep &= rng.uniform(0, 1, len(xs)) < dens
    xs, ys = xs[keep][:N], ys[keep][:N]
    zs = ground_z(xs, ys) - 0.02
    tallmask = rng.uniform(0, 1, len(xs)) < 0.55
    pts_t = np.stack([xs[tallmask], ys[tallmask], zs[tallmask]], 1)
    pts_l = np.stack([xs[~tallmask], ys[~tallmask], zs[~tallmask]], 1)
    # a few big tufts close to the lens in the lower corners
    extra = []
    for _ in range(26):
        side = random.choice((-1, 1))
        y = random.uniform(2.6, 4.5)
        x = side * random.uniform(0.6, 0.75 * y + 0.8)
        extra.append((x, y, float(ground_z(np.array(x), np.array(y))) - 0.02))
    wind = dict(gust_speed=GUST_SPEED, gust_size=3.0, base=0.18, gust=0.85, flutter=0.06, flutter_hz=1.6)
    ob_t = points_object("GrassTallPts", np.concatenate([pts_t, np.array(extra)]))
    ob_l = points_object("GrassLowPts", pts_l)
    for ob, col, n, smin, smax, seed in ((ob_t, col_t, len(tall), 1.1, 1.9, 21), (ob_l, col_l, len(low), 1.2, 2.2, 31)):
        md = ob.modifiers.new("scatter", 'NODES')
        md.node_group = gn_scatter("GN_" + ob.name, col, n, smin, smax, seed, wind=wind, tilt=0.12)
    print("grass points", len(pts_t) + len(extra), len(pts_l))


def make_rocks():
    blend = glob.glob(os.path.join(ASSETS, "models", "rock_moss_set_01", "*.blend"))[0]
    names = ["rock_moss_set_01_rock0%d" % i for i in range(1, 7)]
    objs = append_objects(blend, names)
    for o in objs:
        if o.name not in bpy.context.scene.collection.objects:
            bpy.context.scene.collection.objects.link(o)
    place = [(-5.5, 1.0, 0.55, 20), (3.8, 0.9, 0.5, 70), (7.5, 1.5, 0.8, 140), (-9.5, 1.8, 0.9, 200),
             (1.2, 2.4, 0.35, 300), (-2.6, 3.6, 0.3, 40)]
    for o, (x, dy, s, rz) in zip(objs, place):
        y = float(y_edge(np.array(x))) + dy
        o.location = (x, y, float(ground_z(np.array(x), np.array(y))) - 0.25 * s)
        o.scale = (s, s, s)
        o.rotation_euler = (0, 0, math.radians(rz))


# --- lake ---------------------------------------------------------------------
def make_water(scene):
    # camera-centred polar grid: roughly constant screen-space density
    th = np.radians(np.linspace(-58, 58, 760))
    r = 5.0 * (1.012 ** np.arange(0, 640))
    r = r[r < 9000]
    R, T = np.meshgrid(r, th, indexing='ij')
    X = R * np.sin(T)
    Y = R * np.cos(T)
    Z = np.zeros_like(X)
    ob = mesh_from_grid("Lake", X, Y, Z)
    print("water verts", X.size)
    # 1) remember flat position, 2) wind-driven ocean spectrum, 3) fade displacement with distance
    ng, b, gi, go = new_gn("GN_store_rest")
    st = b.node('GeometryNodeStoreNamedAttribute', 0, 0, data_type='FLOAT_VECTOR', domain='POINT')
    st.inputs['Name'].default_value = "rest"
    b.link(gi.outputs[0], st.inputs['Geometry'])
    b.link(b.node('GeometryNodeInputPosition').outputs[0], st.inputs['Value'])
    b.link(st.outputs[0], go.inputs[0])
    m1 = ob.modifiers.new("rest", 'NODES'); m1.node_group = ng

    oc = ob.modifiers.new("Ocean", 'OCEAN')
    oc.geometry_mode = 'DISPLACE'
    oc.spectrum = 'JONSWAP'
    oc.fetch_jonswap = 60.0            # short fetch: lake waves, not ocean swell
    oc.sharpen_peak_jonswap = 0.4
    oc.wind_velocity = WIND_SURFACE
    oc.wave_direction = math.radians(WIND_DIR_DEG)
    oc.wave_alignment = 0.55
    oc.damping = 0.6
    oc.spatial_size = 24
    oc.resolution = 14
    oc.viewport_resolution = 6
    oc.wave_scale = 0.10
    oc.wave_scale_min = 0.02
    oc.choppiness = 0.8
    oc.depth = 30
    oc.random_seed = 3
    oc.use_normals = False
    oc.time = 1.0 / FPS
    oc.keyframe_insert("time", frame=1)
    oc.time = 1.0 / FPS * NFRAMES
    oc.keyframe_insert("time", frame=NFRAMES)
    lin_fcurves(ob)

    ng, b, gi, go = new_gn("GN_fade_far")
    rest = b.node('GeometryNodeInputNamedAttribute', data_type='FLOAT_VECTOR')
    rest.inputs['Name'].default_value = "rest"
    pos = b.node('GeometryNodeInputPosition').outputs[0]
    d = b.vmath('LENGTH', rest.outputs['Attribute'])
    mr = b.node('ShaderNodeMapRange', interpolation_type='SMOOTHSTEP')
    b.link(d, mr.inputs['Value'])
    mr.inputs['From Min'].default_value = 120.0
    mr.inputs['From Max'].default_value = 450.0
    mr.inputs['To Min'].default_value = 1.0
    mr.inputs['To Max'].default_value = 0.0
    delta = b.vmath('SUBTRACT', pos, rest.outputs['Attribute'])
    newp = b.vmath('ADD', rest.outputs['Attribute'], b.vmath('SCALE', delta, scale=mr.outputs[0]))
    sp = b.node('GeometryNodeSetPosition')
    b.link(gi.outputs[0], sp.inputs['Geometry'])
    b.link(newp, sp.inputs['Position'])
    b.link(sp.outputs[0], go.inputs[0])
    m3 = ob.modifiers.new("fade", 'NODES'); m3.node_group = ng

    m = bpy.data.materials.new("Water")
    m.use_nodes = True
    nt = m.node_tree
    b = NB(nt)
    bsdf = nt.nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = (0.006, 0.012, 0.014, 1)
    bsdf.inputs['IOR'].default_value = 1.333
    # roughness grows with distance: unresolved ripples spread the sun reflection into a glitter path
    cam = b.node('ShaderNodeCameraData')
    mr = b.node('ShaderNodeMapRange', interpolation_type='SMOOTHSTEP')
    b.link(cam.outputs['View Distance'], mr.inputs['Value'])
    mr.inputs['From Min'].default_value = 60.0
    mr.inputs['From Max'].default_value = 900.0
    mr.inputs['To Min'].default_value = 0.04
    mr.inputs['To Max'].default_value = 0.16
    b.link(mr.outputs[0], bsdf.inputs['Roughness'])
    ob.data.materials.append(m)
    return ob


HAZE_COLOR = (1.0, 0.50, 0.26)
HAZE_STRENGTH = 0.9


def add_haze(mat, d0=300.0, d1=8000.0, fmax=0.6):
    """cheap aerial perspective: blend surface towards emissive horizon colour with camera distance"""
    nt = mat.node_tree
    outn = [n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL']
    if not outn or not outn[0].inputs['Surface'].links:
        return
    outn = outn[0]
    src = outn.inputs['Surface'].links[0].from_socket
    b = NB(nt)
    cam = b.node('ShaderNodeCameraData')
    mr = b.node('ShaderNodeMapRange')
    b.link(cam.outputs['View Distance'], mr.inputs['Value'])
    mr.inputs['From Min'].default_value = d0
    mr.inputs['From Max'].default_value = d1
    mr.inputs['To Min'].default_value = 0.0
    mr.inputs['To Max'].default_value = fmax
    em = b.node('ShaderNodeEmission')
    em.inputs['Color'].default_value = HAZE_COLOR + (1.0,)
    em.inputs['Strength'].default_value = HAZE_STRENGTH
    mx = b.node('ShaderNodeMixShader')
    b.link(mr.outputs[0], mx.inputs[0])
    b.link(src, mx.inputs[1])
    b.link(em.outputs[0], mx.inputs[2])
    b.link(mx.outputs[0], outn.inputs['Surface'])


# --- far shore ----------------------------------------------------------------
def shore_y(x):
    y = 1750 + 120 * np.sin(x / 700.0 + 0.5) + 60 * np.sin(x / 230.0 + 2.0)
    # a wooded promontory reaching towards the camera on the left
    y = y - 1350 * smoothstep(-500, -2600, x)
    y = y - 500 * smoothstep(1800, 4200, x)
    return y


def land_z(X, Y):
    sy = shore_y(X)
    dist = Y - sy
    hill = 45 + 35 * sines_noise(X, Y, 1800.0, 3, seed=5) + 15 * sines_noise(X, Y, 500.0, 2, seed=6)
    hill = np.maximum(hill, 12)
    far = 170 * smoothstep(1500, 4500, dist) * (0.6 + 0.4 * sines_noise(X, Y, 2500.0, 2, seed=8))
    z = hill * smoothstep(-20, 450, dist) + far
    z = z - 8.0 + 8.0 * smoothstep(-60, 20, dist)
    return z


def make_far_shore():
    xs = np.concatenate([np.linspace(-9000, -3000, 120), np.linspace(-3000, 6000, 900)[1:], np.linspace(6000, 11000, 80)[1:]])
    ys = np.concatenate([np.linspace(250, 2600, 300), np.linspace(2600, 9000, 120)[1:]])
    X, Y = np.meshgrid(xs, ys)
    Z = land_z(X, Y)
    ob = mesh_from_grid("FarShore", X, Y, Z)
    m = bpy.data.materials.new("FarShore")
    m.use_nodes = True
    nt = m.node_tree
    b = NB(nt)
    bsdf = nt.nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = (0.025, 0.03, 0.018, 1)
    bsdf.inputs['Roughness'].default_value = 0.95
    ob.data.materials.append(m)
    add_haze(m)

    # trees: fir + pine silhouettes along the hills
    names = ["fir_tree_01_%s_LOD2" % v for v in "abc"]
    objs = append_objects(glob.glob(os.path.join(ASSETS, "models", "fir_tree_01", "*.blend"))[0], names)
    objs += append_objects(glob.glob(os.path.join(ASSETS, "models", "pine_tree_01", "*.blend"))[0],
                           ["pine_tree_01_%s_LOD2" % v for v in "ab"])
    col = source_collection("Trees", objs)
    for mm in {sl.material for o in objs for sl in o.material_slots if sl.material}:
        add_haze(mm)
    M = 60000
    tx = rng.uniform(-6000, 8000, M)
    ty = rng.uniform(250, 3600, M)
    d = ty - shore_y(tx)
    keep = (d > 8) & (d < 1500) & (np.abs(tx) < 0.75 * ty + 300)
    # thinner on the far ridge, a few clearings
    p = (0.9 - 0.6 * smoothstep(300, 1500, d)) * (0.55 + 0.45 * sines_noise(tx, ty, 600, 2, seed=13))
    keep &= rng.uniform(0, 1, M) < p
    # spacing ~ 9 m on near promontory, coarser far away
    tx, ty = tx[keep], ty[keep]
    tz = land_z(tx, ty) - 1.0
    pts = np.stack([tx, ty, tz], 1)
    print("trees", len(pts))
    ob_t = points_object("TreePts", pts)
    md = ob_t.modifiers.new("scatter", 'NODES')
    md.node_group = gn_scatter("GN_trees", col, len(objs), 0.9, 1.7, 41, wind=None, tilt=0.04)


# --- clouds ---------------------------------------------------------------------
def nz_node(b, vec, scale, detail, rough, distortion=0.0, dims='3D', w=None):
    nz = b.node('ShaderNodeTexNoise', noise_dimensions=dims)
    nz.inputs['Scale'].default_value = scale
    nz.inputs['Detail'].default_value = detail
    nz.inputs['Roughness'].default_value = rough
    nz.inputs['Distortion'].default_value = distortion
    b.link(vec, nz.inputs['Vector'])
    if w is not None:
        nz.inputs['W'].default_value = w
    return nz


def cloud_material(name, half, seed, step, dens, cover):
    """Procedural volumetric cloud bank: broken cumulus / stratocumulus cells inside a flat box.
    Density field is defined in object space (metres); the object drifts with the wind, and the
    4D noise W evolves so the cells slowly boil and reshape while drifting."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    b = NB(nt)
    out = b.node('ShaderNodeOutputMaterial', 1200, 0)
    tc = b.node('ShaderNodeTexCoord', -1200, 0)
    p = tc.outputs['Object']
    ps = b.sep(p)
    h = b.math('DIVIDE', b.math('ADD', ps[2], half[2]), 2 * half[2])           # 0 bottom .. 1 top
    pq = b.vmath('ADD', b.vmath('MULTIPLY', p, (1.0, 1.0, 2.2)), (seed * 1000.0, seed * 317.0, seed * 53.0))
    # large-scale coverage (which parts of the bank hold cloud cells)
    cov = nz_node(b, pq, 1.0 / 1500.0, 3.0, 0.55, distortion=0.4).outputs['Fac']
    # billows, slowly evolving
    det = nz_node(b, pq, 1.0 / 320.0, 5.0, 0.55, distortion=0.25, dims='4D', w=seed)
    wsock = det.inputs['W']
    wsock.keyframe_insert("default_value", frame=1)
    wsock.default_value = seed + 0.30
    wsock.keyframe_insert("default_value", frame=NFRAMES)
    # vertical profile: flat base, domed tops (tops higher where coverage is strong)
    top = b.math('ADD', 0.25, b.math('MULTIPLY', b.math('SUBTRACT', cov, 0.35), 2.2))
    prof = b.math('SUBTRACT', top, h)
    base = b.node('ShaderNodeMapRange', interpolation_type='SMOOTHSTEP')
    b.link(h, base.inputs['Value'])
    base.inputs['From Min'].default_value = 0.0
    base.inputs['From Max'].default_value = 0.12
    # horizontal fade at the box edges
    ex = b.math('SUBTRACT', 1.0, b.math('MAXIMUM', b.math('ABSOLUTE', b.math('DIVIDE', ps[0], half[0])),
                                         b.math('ABSOLUTE', b.math('DIVIDE', ps[1], half[1]))))
    edge = b.math('MINIMUM', b.math('MULTIPLY', ex, 5.0), 1.0)
    s = b.math('ADD', b.math('MULTIPLY', b.math('SUBTRACT', cov, 0.5 + 1.0 * (0.5 - cover)), 3.0),
               b.math('MULTIPLY', b.math('SUBTRACT', det.outputs['Fac'], 0.5), 2.4))
    s = b.math('MINIMUM', s, b.math('MULTIPLY', prof, 3.0))
    s = b.math('MAXIMUM', b.math('MINIMUM', b.math('MULTIPLY', s, 4.0), 1.0), 0.0)
    s = b.math('MULTIPLY', s, b.math('MULTIPLY', base.outputs[0], edge))
    dn = b.math('MULTIPLY', s, dens)
    pv = b.node('ShaderNodeVolumePrincipled', 900, 0)
    pv.inputs['Color'].default_value = (0.95, 0.95, 0.97, 1)
    pv.inputs['Anisotropy'].default_value = 0.6
    b.link(dn, pv.inputs['Density'])
    b.link(pv.outputs[0], out.inputs['Volume'])
    m.cycles.volume_step_rate = step
    m.cycles.homogeneous_volume = False
    lin_fcurves(nt)
    return m


def box_mesh(name, half):
    hx, hy, hz = half
    v = [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
         (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(v, [], f)
    me.update()
    return me


# cloud banks: (x, y, z_base, half_x, half_y, half_z, coverage)
CLOUD_BANKS = [
    (-9000, 9000, 1900, 6500, 3500, 450, 0.50),
    (7000, 12000, 2200, 7000, 4000, 500, 0.45),
    (-2000, 20000, 3000, 14000, 6000, 600, 0.40),
    (16000, 26000, 2600, 9000, 6000, 600, 0.40),
    (-20000, 30000, 2600, 10000, 7000, 600, 0.45),
    (4000, 7200, 2500, 6000, 2200, 420, 0.42),
    (-6000, 6000, 2800, 5000, 2000, 380, 0.40),
]


def make_clouds(scene):
    for i, (x, y, z, hx, hy, hz, cov) in enumerate(CLOUD_BANKS):
        half = (hx, hy, hz)
        me = box_mesh("Cloud%02d" % i, half)
        ob = bpy.data.objects.new("Cloud%02d" % i, me)
        scene.collection.objects.link(ob)
        dist = math.sqrt(x * x + y * y + z * z)
        want = max(30.0, dist * 0.005)       # metres per ray-march step
        # Cycles' automatic step for a procedural volume is ~1/10 of the mean bound size (measured)
        avg = (2 * hx + 2 * hy + 2 * hz) / 3.0
        step = want / (0.1 * avg)
        ob.data.materials.append(cloud_material("CloudMat%02d" % i, half, float(i) * 3.7 + 1.3, step, 0.012, cov))
        for f in (1, NFRAMES):
            tt = (f - 1) / FPS
            ob.location = (x + WIND_CLOUDS * CD[0] * tt, y + WIND_CLOUDS * CD[1] * tt, z + hz)
            ob.keyframe_insert("location", frame=f)
        lin_fcurves(ob)
    print("cloud banks", len(CLOUD_BANKS))


def build():
    clear_scene()
    scene = bpy.context.scene
    setup_render(scene)
    make_world(scene)
    make_camera(scene)
    make_ground()
    make_grass()
    make_rocks()
    make_water(scene)
    make_far_shore()
    make_clouds(scene)
    os.makedirs(os.path.join(OUT, "frames"), exist_ok=True)
    bpy.ops.file.make_paths_absolute()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "scene.blend"))
    print("saved")


def open_saved():
    bpy.ops.wm.open_mainfile(filepath=os.path.join(OUT, "scene.blend"))
    enable_gpu()
    scene = bpy.context.scene
    scene.cycles.device = 'GPU'
    return scene


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    mode = argv[0] if argv else "build"
    if mode == "build":
        build()
    elif mode == "test":
        scene = open_saved()
        f = int(argv[1]); pct = int(argv[2]) if len(argv) > 2 else 50
        spp = int(argv[3]) if len(argv) > 3 else 32
        if len(argv) > 4:
            scene.view_settings.exposure = float(argv[4])
        scene.render.resolution_percentage = pct
        scene.cycles.samples = spp
        scene.frame_set(f)
        scene.render.filepath = os.path.join(OUT, "test_%04d.png" % f)
        scene.render.use_file_extension = False
        bpy.ops.render.render(write_still=True)
    elif mode == "render":
        scene = open_saved()
        s, e = int(argv[1]), int(argv[2])
        scene.frame_start, scene.frame_end = s, e
        scene.render.use_overwrite = False      # resumable: skip frames that already exist
        scene.render.use_placeholder = True
        scene.render.filepath = os.path.join(argv[3] if len(argv) > 3 else os.path.join(OUT, "frames"), "")
        bpy.ops.render.render(animation=True)
    elif mode == "video":
        video()


main()
