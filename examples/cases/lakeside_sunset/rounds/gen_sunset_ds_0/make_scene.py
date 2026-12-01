"""Sunset over a wide lake on a windy evening -- full pipeline (Blender 4.5, Cycles/CUDA).

Builds: sky world, sun lamp, volumetric (real 3D) clouds, wind-driven water (GN waves),
foreground grass scatter deformed by a travelling wind field (GN), far shore with
instanced PolyHaven conifers, rocks, camera + compositor.

Run:  blender -b -P make_scene.py            (builds and saves out/scene.blend)
      PREVIEW=1 blender -b -P make_scene.py  (also renders a low-res preview still)
"""
import bpy, bmesh, os, sys, math, glob
import numpy as np
from mathutils import Vector, Euler

BASE = os.path.dirname(os.path.abspath(__file__))
ASSETS = '__ARGUS_ASSETS__/sky'
MODELS = os.path.join(ASSETS, 'models')
OUT = os.path.join(BASE, 'out')
os.makedirs(OUT, exist_ok=True)
os.makedirs(os.path.join(OUT, 'frames'), exist_ok=True)

FPS, NF = 24, 240
W, H = 1280, 720
PREVIEW = os.environ.get('PREVIEW', '0') == '1'
PSAMPLES = int(os.environ.get('PSAMPLES', '48'))
PFRAME = int(os.environ.get('PFRAME', '1'))

WIND = Vector((0.62, 0.78, 0.0)).normalized()   # wind blows toward +X/+Y
WIND_SPEED = 1.0                                # generic speed scale

# sun ---------------------------------------------------------------
SUN_ELEV = math.radians(2.4)
SUN_AZIM = math.radians(11.0)                    # toward +X
SUN_DIR = Vector((math.sin(SUN_AZIM) * math.cos(SUN_ELEV),
                  math.cos(SUN_AZIM) * math.cos(SUN_ELEV),
                  math.sin(SUN_ELEV))).normalized()

EYE = Vector((0.0, 0.0, 2.15))
CAM_PITCH = math.radians(3.2)
CAM_LENS = 30.0
WATER_Y0 = 14.0                                  # shoreline distance from camera
FAR_SHORE_Y = 900.0

# ---------------------------------------------------------------- utils
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.objects):
        for d in list(coll):
            try: coll.remove(d)
            except Exception: pass

def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    out.location = (600, 0)
    return m, nt, out

def nd(nt, typ, loc=(0, 0), **kw):
    n = nt.nodes.new(typ)
    n.location = loc
    for k, v in kw.items():
        setattr(n, k, v)
    return n

def link(nt, a, b):
    nt.links.new(a, b)

def key_loc(ob, frames_vals):
    """frames_vals: list of (frame, Vector)"""
    for f, v in frames_vals:
        ob.location = v
        ob.keyframe_insert('location', frame=f)

# ---------------------------------------------------------------- textures on disk
TEX_INDEX = {}
def build_tex_index():
    for p in glob.glob(os.path.join(ASSETS, '**', '*'), recursive=True):
        if os.path.isfile(p):
            TEX_INDEX.setdefault(os.path.basename(p), p)

def fix_images():
    build_tex_index()
    for im in bpy.data.images:
        if im.filepath == '' or im.packed_file is not None:
            continue
        bn = os.path.basename(im.filepath)
        if os.path.exists(im.filepath) and os.path.isabs(im.filepath):
            continue
        cand = TEX_INDEX.get(bn)
        if cand is None:
            # try stripping _2k / _1k infix
            for k, v in TEX_INDEX.items():
                if k.replace('_2k', '').replace('_1k', '').replace('_4k', '') == bn.replace('_2k', '').replace('_1k', '').replace('_4k', ''):
                    cand = v
                    break
        if cand:
            im.filepath = cand
            im.reload()
        else:
            print('MISSING IMAGE', im.name, im.filepath)
        im.colorspace_settings.name = im.colorspace_settings.name

def append_objects(blendfile, names):
    with bpy.data.libraries.load(blendfile, link=False) as (df, dt):
        have = set(df.objects)
        dt.objects = [n for n in names if n in have]
    got = [o for o in dt.objects if o is not None]
    return got

def link_to_scene(objs, coll=None):
    coll = coll or bpy.context.scene.collection
    for o in objs:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        coll.objects.link(o)

# ---------------------------------------------------------------- render setup
def setup_render():
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'CUDA'
    prefs.get_devices()
    for d in prefs.devices:
        d.use = (d.type == 'CUDA')
    sc.cycles.device = 'GPU'
    sc.render.resolution_x, sc.render.resolution_y = W, H
    sc.render.resolution_percentage = 100
    sc.render.fps = FPS
    sc.frame_start, sc.frame_end = 1, NF
    sc.render.film_transparent = False
    c = sc.cycles
    c.samples = 10
    c.use_adaptive_sampling = False
    c.adaptive_threshold = 0.03
    c.use_denoising = True
    c.denoiser = 'OPENIMAGEDENOISE'
    c.max_bounces = 4
    c.diffuse_bounces = 1
    c.glossy_bounces = 2
    c.transmission_bounces = 4
    c.volume_bounces = 0
    c.transparent_max_bounces = 8
    c.caustics_reflective = False
    c.caustics_refractive = False
    c.sample_clamp_indirect = 8.0
    c.blur_glossy = 1.0
    c.volume_step_rate = 4.0
    c.volume_light_sampling = True
    sc.render.use_persistent_data = True
    sc.view_layers[0].use_pass_mist = True
    if sc.world is None:
        sc.world = bpy.data.worlds.new('WorldTmp')
    sc.world.mist_settings.start = 5.0
    sc.world.mist_settings.depth = 2500.0
    sc.world.mist_settings.falloff = 'LINEAR'
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGB'
    sc.render.image_settings.compression = 15
    sc.render.filepath = os.path.join(OUT, 'frames', '')
    sc.render.use_overwrite = False
    sc.render.use_placeholder = True
    sc.view_settings.view_transform = 'Standard'
    try:
        sc.view_settings.look = 'AgX - Punchy'
    except Exception:
        pass
    sc.view_settings.exposure = 0.0

# ---------------------------------------------------------------- world / sky
def make_world():
    sc = bpy.context.scene
    w = bpy.data.worlds.new('Sky')
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nd(nt, 'ShaderNodeOutputWorld', (1400, 0))
    bg = nd(nt, 'ShaderNodeBackground', (1200, 0))
    link(nt, bg.outputs[0], out.inputs['Surface'])

    tc = nd(nt, 'ShaderNodeTexCoord', (-1400, 0))
    nrm = nd(nt, 'ShaderNodeVectorMath', (-1200, 0), operation='NORMALIZE')
    link(nt, tc.outputs['Generated'], nrm.inputs[0])
    sep = nd(nt, 'ShaderNodeSeparateXYZ', (-1000, 0))
    link(nt, nrm.outputs['Vector'], sep.inputs[0])

    # elevation 0..1 (sin)
    zc = nd(nt, 'ShaderNodeMath', (-800, 100), operation='MAXIMUM')
    zc.inputs[1].default_value = 0.0
    link(nt, sep.outputs['Z'], zc.inputs[0])
    zpow = nd(nt, 'ShaderNodeMath', (-620, 120), operation='POWER')
    link(nt, zc.outputs[0], zpow.inputs[0])
    zpow.inputs[1].default_value = 0.40

    # sky colours: horizon -> mid -> zenith
    hor = nd(nt, 'ShaderNodeRGB', (-620, -220)); hor.outputs[0].default_value = (1.45, 0.38, 0.06, 1)
    mid = nd(nt, 'ShaderNodeRGB', (-620, -360)); mid.outputs[0].default_value = (0.30, 0.14, 0.22, 1)
    zen = nd(nt, 'ShaderNodeRGB', (-620, -500)); zen.outputs[0].default_value = (0.020, 0.040, 0.135, 1)
    mx1 = nd(nt, 'ShaderNodeMix', (-420, -300), data_type='RGBA', blend_type='MIX')
    mx1.inputs['Factor'].default_value = 0.0
    link(nt, zpow.outputs[0], mx1.inputs['Factor'])
    link(nt, hor.outputs[0], mx1.inputs[6])
    link(nt, mid.outputs[0], mx1.inputs[7])
    mx2 = nd(nt, 'ShaderNodeMix', (-240, -360), data_type='RGBA', blend_type='MIX')
    link(nt, zpow.outputs[0], mx2.inputs['Factor'])
    link(nt, mx1.outputs[2], mx2.inputs[6])
    link(nt, zen.outputs[0], mx2.inputs[7])

    # sun glow: dot(dir, sundeer)
    dot = nd(nt, 'ShaderNodeVectorMath', (-1000, -650), operation='DOT_PRODUCT')
    link(nt, nrm.outputs['Vector'], dot.inputs[0])
    dvec = nd(nt, 'ShaderNodeCombineXYZ', (-1200, -700))
    dvec.inputs[0].default_value = SUN_DIR.x
    dvec.inputs[1].default_value = SUN_DIR.y
    dvec.inputs[2].default_value = SUN_DIR.z
    link(nt, dvec.outputs[0], dot.inputs[1])
    dmax = nd(nt, 'ShaderNodeMath', (-820, -650), operation='MAXIMUM')
    dmax.inputs[1].default_value = 0.0
    link(nt, dot.outputs['Value'], dmax.inputs[0])

    def lobe(power, scale, loc):
        p = nd(nt, 'ShaderNodeMath', loc, operation='POWER')
        link(nt, dmax.outputs[0], p.inputs[0]); p.inputs[1].default_value = power
        m = nd(nt, 'ShaderNodeMath', (loc[0] + 180, loc[1]), operation='MULTIPLY')
        link(nt, p.outputs[0], m.inputs[0]); m.inputs[1].default_value = scale
        return m
    core = lobe(9000.0, 600.0, (-620, -650))
    halo = lobe(400.0, 0.75, (-620, -800))
    wide = lobe(30.0, 0.20, (-620, -950))
    add1 = nd(nt, 'ShaderNodeMath', (-240, -700), operation='ADD')
    link(nt, halo.outputs[0], add1.inputs[0]); link(nt, wide.outputs[0], add1.inputs[1])
    add2 = nd(nt, 'ShaderNodeMath', (-80, -700), operation='ADD')
    link(nt, add1.outputs[0], add2.inputs[0]); link(nt, core.outputs[0], add2.inputs[1])

    gl = nd(nt, 'ShaderNodeRGB', (-240, -900)); gl.outputs[0].default_value = (1.0, 0.46, 0.16, 1)
    gmul = nd(nt, 'ShaderNodeMix', (60, -800), data_type='RGBA', blend_type='MULTIPLY')
    gmul.inputs['Factor'].default_value = 1.0
    link(nt, gl.outputs[0], gmul.inputs[6])
    # colour multiplied by scalar -> use vector math scale
    sc_ = nd(nt, 'ShaderNodeVectorMath', (240, -820), operation='SCALE')
    link(nt, gl.outputs[0], sc_.inputs[0])
    link(nt, add2.outputs[0], sc_.inputs['Scale'])

    total = nd(nt, 'ShaderNodeMix', (520, -300), data_type='RGBA', blend_type='ADD')
    total.inputs['Factor'].default_value = 1.0
    link(nt, mx2.outputs[2], total.inputs[6])
    link(nt, sc_.outputs['Vector'], total.inputs[7])

    # ground half (below horizon) darker warm haze so bounces are sane
    link(nt, total.outputs[2], bg.inputs['Color'])
    bg.inputs['Strength'].default_value = 0.75

def make_sun():
    ld = bpy.data.lights.new('Sun', 'SUN')
    ld.energy = 6.0
    ld.color = (1.0, 0.62, 0.34)
    ld.angle = math.radians(0.6)
    ob = bpy.data.objects.new('Sun', ld)
    bpy.context.scene.collection.objects.link(ob)
    ob.rotation_euler = SUN_DIR.to_track_quat('Z', 'Y').to_euler()
    ob.location = SUN_DIR * 5000
    return ob

# ---------------------------------------------------------------- clouds (real volumes)
def cloud_layout():
    """deterministic cloud layout: (x,y,z,sx,sy,sz,noise_scale,seed)"""
    rng = np.random.RandomState(11)
    out = []
    az0 = math.atan2(SUN_DIR.y, SUN_DIR.x)
    for i in range(30):
        az = az0 + math.radians(rng.uniform(-48, 48))
        dist = float(np.exp(rng.uniform(math.log(1100.0), math.log(8000.0))))
        alt = rng.uniform(0.16, 0.42) * dist + rng.uniform(160, 380)
        width = dist * rng.uniform(0.07, 0.19)
        x = dist * math.cos(az)
        y = dist * math.sin(az)
        thick = width * rng.uniform(0.24, 0.38)
        out.append((x, y, alt, width, width * rng.uniform(0.5, 0.9), thick,
                    rng.uniform(7.0, 11.0), float(rng.uniform(0, 40))))
    # a low distant band of stratocumulus near the horizon
    for i in range(0):
        az = az0 + math.radians(rng.uniform(-55, 55))
        dist = rng.uniform(7000, 12000)
        out.append((dist * math.cos(az), dist * math.sin(az), rng.uniform(600, 900),
                    dist * rng.uniform(0.12, 0.2), dist * 0.07, 160.0,
                    rng.uniform(3.0, 4.0), float(rng.uniform(0, 40))))
    return out

CLOUDS = []

def make_cloud_material(name, seed, nscale):
    m, nt, out = new_mat(name)
    vol = nd(nt, 'ShaderNodeVolumePrincipled', (300, 0))
    tc = nd(nt, 'ShaderNodeTexCoord', (-1200, 0))
    mp = nd(nt, 'ShaderNodeMapping', (-1000, 0))
    mp.inputs['Location'].default_value = (seed * 3.1, seed * 7.7, seed * 1.3)
    link(nt, tc.outputs['Object'], mp.inputs['Vector'])
    # animated drift of internal detail (keyframed below)
    nz = nd(nt, 'ShaderNodeTexNoise', (-780, 120))
    nz.inputs['Scale'].default_value = nscale
    nz.inputs['Detail'].default_value = 9.0
    nz.inputs['Roughness'].default_value = 0.62
    nz.inputs['Distortion'].default_value = 0.55
    link(nt, mp.outputs['Vector'], nz.inputs['Vector'])
    # second, finer noise to erode edges
    nz2 = nd(nt, 'ShaderNodeTexNoise', (-780, -180))
    nz2.inputs['Scale'].default_value = nscale * 2.6
    nz2.inputs['Detail'].default_value = 5.0
    nz2.inputs['Roughness'].default_value = 0.55
    link(nt, mp.outputs['Vector'], nz2.inputs['Vector'])
    mix = nd(nt, 'ShaderNodeMix', (-560, 0), data_type='FLOAT', blend_type='MIX')
    mix.inputs['Factor'].default_value = 0.35
    link(nt, nz.outputs['Fac'], mix.inputs[2])
    link(nt, nz2.outputs['Fac'], mix.inputs[3])
    # radial falloff from object centre (cloud shaped like soft ellipsoid)
    ln = nd(nt, 'ShaderNodeVectorMath', (-780, -420), operation='LENGTH')
    link(nt, tc.outputs['Object'], ln.inputs[0])
    fall = nd(nt, 'ShaderNodeMapRange', (-560, -420))
    fall.inputs['From Min'].default_value = 1.0
    fall.inputs['From Max'].default_value = 0.05
    fall.inputs['To Min'].default_value = 0.0
    fall.inputs['To Max'].default_value = 1.0
    link(nt, ln.outputs['Value'], fall.inputs['Value'])
    # height shaping: flatter, denser bottom
    sepz = nd(nt, 'ShaderNodeSeparateXYZ', (-780, -640))
    link(nt, tc.outputs['Object'], sepz.inputs[0])
    hmap = nd(nt, 'ShaderNodeMapRange', (-560, -640))
    hmap.inputs['From Min'].default_value = -1.0
    hmap.inputs['From Max'].default_value = 0.55
    hmap.inputs['To Min'].default_value = 0.25
    hmap.inputs['To Max'].default_value = 1.0
    link(nt, sepz.outputs['Z'], hmap.inputs['Value'])
    # density = max(0,(mix-0.46))*k * falloff * height
    sub = nd(nt, 'ShaderNodeMath', (-360, 0), operation='SUBTRACT')
    link(nt, mix.outputs[0], sub.inputs[0]); sub.inputs[1].default_value = 0.46
    mul0 = nd(nt, 'ShaderNodeMath', (-200, 0), operation='MULTIPLY')
    link(nt, sub.outputs[0], mul0.inputs[0]); mul0.inputs[1].default_value = 7.0
    cl = nd(nt, 'ShaderNodeMath', (-40, 0), operation='MAXIMUM')
    cl.inputs[1].default_value = 0.0
    link(nt, mul0.outputs[0], cl.inputs[0])
    m1 = nd(nt, 'ShaderNodeMath', (100, -160), operation='MULTIPLY')
    link(nt, cl.outputs[0], m1.inputs[0]); link(nt, fall.outputs[0], m1.inputs[1])
    m2 = nd(nt, 'ShaderNodeMath', (100, -340), operation='MULTIPLY')
    link(nt, m1.outputs[0], m2.inputs[0]); link(nt, hmap.outputs[0], m2.inputs[1])
    dens = nd(nt, 'ShaderNodeMath', (100, 60), operation='MULTIPLY')
    link(nt, m2.outputs[0], dens.inputs[0]); dens.inputs[1].default_value = 0.30
    link(nt, dens.outputs[0], vol.inputs['Density'])
    vol.inputs['Color'].default_value = (1.0, 0.97, 0.95, 1)
    vol.inputs['Anisotropy'].default_value = 0.5
    vol.inputs['Absorption Color'].default_value = (0.55, 0.45, 0.40, 1)
    link(nt, vol.outputs[0], out.inputs['Volume'])
    return m, mp

def make_clouds():
    coll = bpy.data.collections.new('Clouds')
    bpy.context.scene.collection.children.link(coll)
    for i, (x, y, z, sx, sy, sz, ns, seed) in enumerate(cloud_layout()):
        m, mp = make_cloud_material('cloud_%02d' % i, seed, ns)
        # internal evolution: noise mapping drifts slowly
        loc = mp.inputs['Location']
        loc.default_value = (seed * 3.1, seed * 7.7, seed * 1.3)
        for f, off in ((1, 0.0), (NF, 1.0)):
            loc.default_value = (seed * 3.1 + off * 0.9, seed * 7.7 + off * 1.1, seed * 1.3 + off * 0.25)
            mp.inputs['Location'].keyframe_insert('default_value', frame=f)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1.0)
        ob = bpy.context.active_object
        ob.name = 'cloud_%02d' % i
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        coll.objects.link(ob)
        ob.scale = (sx, sy, sz)
        ob.data.materials.append(m)
        ob.visible_shadow = False
        # drift with the wind (wind aloft is stronger than at the surface)
        drift = Vector((WIND.x, WIND.y, 0.0)) * (140.0 + 22.0 * (i % 3))
        ob.location = Vector((x, y, z)) - drift * 0.0
        for f in range(1, NF + 2, 40):
            ob.location = Vector((x, y, z)) + drift * ((f - 1) / FPS / 10.0)
            ob.keyframe_insert('location', frame=f)
        for fc in ob.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = 'LINEAR'

# ---------------------------------------------------------------- water
def make_water_mesh(nrows=260, ncols=321, y0=WATER_Y0 - 1.0, y1=2600.0, wide=0.66):
    ys = np.geomspace(y0, y1, nrows)
    xs = np.linspace(-1.0, 1.0, ncols)
    hw = wide * ys + 2.0
    X = xs[None, :] * hw[:, None]
    Y = np.repeat(ys[:, None], ncols, axis=1)
    Z = np.zeros_like(X)
    verts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], axis=1)
    idx = np.arange(nrows * ncols).reshape(nrows, ncols)
    a = idx[:-1, :-1].ravel(); b = idx[:-1, 1:].ravel()
    c = idx[1:, 1:].ravel(); d = idx[1:, :-1].ravel()
    faces = np.stack([a, b, c, d], axis=1)
    me = bpy.data.meshes.new('Lake')
    me.from_pydata(verts.tolist(), [], faces.tolist())
    me.update()
    ob = bpy.data.objects.new('Lake', me)
    bpy.context.scene.collection.objects.link(ob)
    for p in me.polygons:
        p.use_smooth = True
    return ob

def add_gn_water(ob):
    ng = bpy.data.node_groups.new('WaterWaves', 'GeometryNodeTree')
    ng.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    gi = ng.nodes.new('NodeGroupInput'); gi.location = (-1600, 0)
    go = ng.nodes.new('NodeGroupOutput'); go.location = (900, 0)
    pos = ng.nodes.new('GeometryNodeInputPosition'); pos.location = (-1600, -260)
    t = ng.nodes.new('GeometryNodeInputSceneTime'); t.location = (-1600, -520)

    # waves: (wavelength m, amplitude m, direction deg from wind, phase)
    waves = [(46.0, 0.15, -18.0, 0.0), (29.0, 0.105, 14.0, 1.7),
             (17.0, 0.075, -33.0, 3.4), (10.5, 0.05, 26.0, 5.1),
             (6.4, 0.03, -8.0, 2.2), (3.9, 0.02, 41.0, 4.4)]
    acc = None
    y = -60
    for lam, amp, dth, ph in waves:
        th = math.atan2(WIND.y, WIND.x) + math.radians(dth)
        k = 2 * math.pi / lam
        kx, ky = k * math.cos(th), k * math.sin(th)
        omega = math.sqrt(9.81 * k) * 0.75          # slightly slower than deep water (chop)
        kv = ng.nodes.new('ShaderNodeCombineXYZ'); kv.location = (-1400, y)
        kv.inputs[0].default_value = kx; kv.inputs[1].default_value = ky; kv.inputs[2].default_value = 0.0
        dp = ng.nodes.new('ShaderNodeVectorMath'); dp.location = (-1200, y); dp.operation = 'DOT_PRODUCT'
        ng.links.new(pos.outputs[0], dp.inputs[0]); ng.links.new(kv.outputs[0], dp.inputs[1])
        ts = ng.nodes.new('ShaderNodeMath'); ts.location = (-1200, y - 120); ts.operation = 'MULTIPLY'
        ng.links.new(t.outputs['Seconds'], ts.inputs[0]); ts.inputs[1].default_value = omega
        sb = ng.nodes.new('ShaderNodeMath'); sb.location = (-1000, y); sb.operation = 'SUBTRACT'
        ng.links.new(dp.outputs['Value'], sb.inputs[0]); ng.links.new(ts.outputs[0], sb.inputs[1])
        ad = ng.nodes.new('ShaderNodeMath'); ad.location = (-1000, y - 120); ad.operation = 'ADD'
        ng.links.new(sb.outputs[0], ad.inputs[0]); ad.inputs[1].default_value = ph
        sn = ng.nodes.new('ShaderNodeMath'); sn.location = (-820, y); sn.operation = 'SINE'
        ng.links.new(ad.outputs[0], sn.inputs[0])
        am = ng.nodes.new('ShaderNodeMath'); am.location = (-820, y - 120); am.operation = 'MULTIPLY'
        ng.links.new(sn.outputs[0], am.inputs[0]); am.inputs[1].default_value = amp
        if acc is None:
            acc = am.outputs[0]
        else:
            aa = ng.nodes.new('ShaderNodeMath'); aa.location = (-640, y); aa.operation = 'ADD'
            ng.links.new(acc, aa.inputs[0]); ng.links.new(am.outputs[0], aa.inputs[1])
            acc = aa.outputs[0]
        y -= 260

    # small chop: noise advected with the wind
    nz = ng.nodes.new('ShaderNodeTexNoise'); nz.location = (-1000, -1900)
    nz.noise_dimensions = '4D'
    nz.inputs['Scale'].default_value = 0.85
    nz.inputs['Detail'].default_value = 3.0
    nz.inputs['Roughness'].default_value = 0.5
    ng.links.new(pos.outputs[0], nz.inputs['Vector'])
    wt = ng.nodes.new('ShaderNodeMath'); wt.location = (-1200, -2100); wt.operation = 'MULTIPLY'
    ng.links.new(t.outputs['Seconds'], wt.inputs[0]); wt.inputs[1].default_value = 0.35
    ng.links.new(wt.outputs[0], nz.inputs['W'])
    chop = ng.nodes.new('ShaderNodeMath'); chop.location = (-800, -1900); chop.operation = 'MULTIPLY_ADD'
    ng.links.new(nz.outputs['Fac'], chop.inputs[0]); chop.inputs[1].default_value = 0.10
    ng.links.new(acc, chop.inputs[2])
    acc = chop.outputs[0]

    # flatten far away a touch so the horizon is not spiky
    sepy = ng.nodes.new('ShaderNodeSeparateXYZ'); sepy.location = (-1400, -2300)
    ng.links.new(pos.outputs[0], sepy.inputs[0])
    dfar = ng.nodes.new('ShaderNodeMapRange'); dfar.location = (-1200, -2300)
    dfar.inputs['From Min'].default_value = 60.0
    dfar.inputs['From Max'].default_value = 700.0
    dfar.inputs['To Min'].default_value = 1.0
    dfar.inputs['To Max'].default_value = 0.55
    ng.links.new(sepy.outputs['Y'], dfar.inputs['Value'])
    sc2 = ng.nodes.new('ShaderNodeMath'); sc2.location = (-560, -2000); sc2.operation = 'MULTIPLY'
    ng.links.new(acc, sc2.inputs[0]); ng.links.new(dfar.outputs[0], sc2.inputs[1])

    comb = ng.nodes.new('ShaderNodeCombineXYZ'); comb.location = (-380, -800)
    ng.links.new(sc2.outputs[0], comb.inputs[2])
    sp = ng.nodes.new('GeometryNodeSetPosition'); sp.location = (100, 0)
    ng.links.new(gi.outputs[0], sp.inputs['Geometry'])
    ng.links.new(comb.outputs[0], sp.inputs['Offset'])
    ng.links.new(sp.outputs[0], go.inputs[0])

    mod = ob.modifiers.new('Waves', 'NODES')
    mod.node_group = ng
    return mod

def make_water_material():
    m, nt, out = new_mat('Water')
    bsdf = nd(nt, 'ShaderNodeBsdfPrincipled', (400, 0))
    link(nt, bsdf.outputs[0], out.inputs['Surface'])
    bsdf.inputs['Base Color'].default_value = (0.008, 0.022, 0.030, 1)
    bsdf.inputs['Roughness'].default_value = 0.035
    bsdf.inputs['IOR'].default_value = 1.333
    bsdf.inputs['Specular IOR Level'].default_value = 0.6
    tc = nd(nt, 'ShaderNodeTexCoord', (-1200, 0))
    mp = nd(nt, 'ShaderNodeMapping', (-1000, 0))
    link(nt, tc.outputs['Object'], mp.inputs['Vector'])
    ang = math.atan2(WIND.y, WIND.x)
    mp2 = nd(nt, 'ShaderNodeMapping', (-1150, 0), vector_type='POINT')
    mp2.inputs['Rotation'].default_value = (0, 0, -ang)
    link(nt, tc.outputs['Object'], mp2.inputs['Vector'])
    # wind-advected ripple detail (procedural, animated by keyframed offset)
    loc = mp.inputs['Location']
    for f, sp in ((1, 0.0), (NF, 1.0)):
        loc.default_value = (sp * 9.0, sp * 11.0, 0.0)
        mp.inputs['Location'].keyframe_insert('default_value', frame=f)
    n1 = nd(nt, 'ShaderNodeTexNoise', (-760, 160))
    n1.inputs['Scale'].default_value = 1.1
    n1.inputs['Detail'].default_value = 6.0
    n1.inputs['Roughness'].default_value = 0.55
    link(nt, mp.outputs['Vector'], n1.inputs['Vector'])
    n2 = nd(nt, 'ShaderNodeTexNoise', (-760, -160))
    n2.inputs['Scale'].default_value = 5.0
    n2.inputs['Detail'].default_value = 6.0
    n2.inputs['Roughness'].default_value = 0.6
    link(nt, mp.outputs['Vector'], n2.inputs['Vector'])
    b1 = nd(nt, 'ShaderNodeBump', (-380, 0))
    b1.inputs['Strength'].default_value = 0.3
    b1.inputs['Distance'].default_value = 0.06
    link(nt, n1.outputs['Fac'], b1.inputs['Height'])
    b2 = nd(nt, 'ShaderNodeBump', (-160, 0))
    b2.inputs['Strength'].default_value = 0.22
    b2.inputs['Distance'].default_value = 0.02
    link(nt, n2.outputs['Fac'], b2.inputs['Height'])
    link(nt, b1.outputs['Normal'], b2.inputs['Normal'])
    link(nt, b2.outputs['Normal'], bsdf.inputs['Normal'])
    return m

def make_water():
    ob = make_water_mesh()
    add_gn_water(ob)
    ob.data.materials.append(make_water_material())
    return ob

# ---------------------------------------------------------------- terrain (near bank + far shore)
def height_field(x, y):
    """far shore heights"""
    h = 0.0
    h += 26.0 * np.exp(-((y - 1500.0) / 900.0) ** 2) * (0.6 + 0.4 * np.sin(x / 700.0))
    h += 40.0 * np.exp(-((y - 2400.0) / 1100.0) ** 2) * (0.7 + 0.3 * np.cos(x / 1300.0))
    h += 9.0 * (0.5 + 0.5 * np.sin(x / 210.0 + y / 330.0)) * np.exp(-((y - FAR_SHORE_Y) / 500.0) ** 2)
    return h

def far_height(X, Y):
    H = np.zeros_like(X, dtype=np.float64)
    H = H + 24.0 * np.exp(-((Y - 1350.0) / 800.0) ** 2) * (0.55 + 0.45 * np.sin(X / 720.0) + 0.15 * np.sin(X / 190.0))
    H = H + 46.0 * np.exp(-((Y - 2600.0) / 1300.0) ** 2) * (0.6 + 0.4 * np.cos(X / 1400.0))
    H = H + 60.0 * np.exp(-((Y - 4600.0) / 2000.0) ** 2) * (0.7 + 0.3 * np.sin(X / 2200.0))
    H = H + 6.5 * (0.5 + 0.5 * np.sin(X / 95.0 + Y / 140.0)) * np.exp(-((Y - FAR_SHORE_Y) / 300.0) ** 2)
    H = H + 8.0 * (0.5 + 0.5 * np.sin(X / 320.0 + 1.7)) * np.exp(-((Y - FAR_SHORE_Y - 90.0) / 220.0) ** 2)
    shore = np.clip((Y - (FAR_SHORE_Y - 10.0)) / 26.0, 0, 1)
    return H * shore - 1.2 * (1 - shore)

def make_far_shore():
    nx, ny = 220, 90
    xs = np.linspace(-4200, 4200, nx)
    ys = np.linspace(FAR_SHORE_Y - 60, 5200, ny)
    X, Y = np.meshgrid(xs, ys)
    Z = far_height(X, Y)
    Z = Z + 3.0 * np.random.RandomState(3).rand(ny, nx) * np.exp(-((Y - FAR_SHORE_Y) / 400.0) ** 2)
    verts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], axis=1)
    idx = np.arange(nx * ny).reshape(ny, nx)
    a = idx[:-1, :-1].ravel(); b = idx[:-1, 1:].ravel()
    c = idx[1:, 1:].ravel(); d = idx[1:, :-1].ravel()
    faces = np.stack([a, b, c, d], axis=1)
    me = bpy.data.meshes.new('FarShore')
    me.from_pydata(verts.tolist(), [], faces.tolist())
    me.update()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new('FarShore', me)
    bpy.context.scene.collection.objects.link(ob)
    m, nt, out = new_mat('FarLand')
    bsdf = nd(nt, 'ShaderNodeBsdfPrincipled', (200, 0))
    link(nt, bsdf.outputs[0], out.inputs['Surface'])
    bsdf.inputs['Base Color'].default_value = (0.055, 0.045, 0.032, 1)
    bsdf.inputs['Roughness'].default_value = 0.9
    ob.data.materials.append(m)
    return ob

def bank_height(X, Y):
    t = np.clip((Y - 2.0) / (WATER_Y0 + 2.0), 0, 1)
    Z = 0.62 - 0.75 * t ** 1.6
    Z = Z + 0.10 * np.sin(X / 9.0) * t + 0.05 * np.sin(X / 3.1 + Y / 4.0)
    Z = Z - 0.6 * np.clip((Y - (WATER_Y0 - 1.0)) / 4.0, 0, 1)
    return Z

def make_bank(name='Bank', x0=-60, x1=60, y0=-40.0, y1=WATER_Y0 + 3.0, nx=80, ny=60):
    """the shore the camera stands on, sloping into the water at WATER_Y0"""
    ys = np.linspace(y0, y1, ny)
    xs = np.linspace(x0, x1, nx)
    X, Y = np.meshgrid(xs, ys)
    Z = bank_height(X, Y)
    verts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], axis=1)
    idx = np.arange(nx * ny).reshape(ny, nx)
    a = idx[:-1, :-1].ravel(); b = idx[:-1, 1:].ravel()
    c = idx[1:, 1:].ravel(); d = idx[1:, :-1].ravel()
    faces = np.stack([a, b, c, d], axis=1)
    me = bpy.data.meshes.new('Bank')
    me.from_pydata(verts.tolist(), [], faces.tolist())
    me.update()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    m, nt, out = new_mat('BankGround_' + name)
    bsdf = nd(nt, 'ShaderNodeBsdfPrincipled', (200, 0))
    link(nt, bsdf.outputs[0], out.inputs['Surface'])
    bsdf.inputs['Base Color'].default_value = (0.045, 0.038, 0.024, 1)
    bsdf.inputs['Roughness'].default_value = 0.95
    ob.data.materials.append(m)
    return ob

# ---------------------------------------------------------------- grass
def prep_clumps(names_group):
    """append grass clump objects, add bend weight attribute, hide them"""
    path = os.path.join(MODELS, 'grass_medium_01', 'grass_medium_01_2k.blend')
    objs = append_objects(path, names_group)
    coll = bpy.data.collections.new('GrassClumps_' + str(len(bpy.data.collections)))
    for o in objs:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        coll.objects.link(o)
    coll.use_fake_user = True
    for o in objs:
        zs = np.empty(len(o.data.vertices) * 3, dtype=np.float32)
        o.data.vertices.foreach_get('co', zs)
        zs = zs.reshape(-1, 3)
        zmax = max(1e-4, zs[:, 2].max() - zs[:, 2].min())
        w = np.clip((zs[:, 2] - zs[:, 2].min()) / zmax, 0, 1) ** 1.4
        at = o.data.attributes.new('bendw', 'FLOAT', 'POINT')
        at.data.foreach_set('value', w.astype(np.float32))
    fix_images()
    backlight_grass()
    return coll, objs


def backlight_grass():
    m = bpy.data.materials.get('grass_medium_01')
    if m is None or not m.use_nodes:
        return
    nt = m.node_tree
    grp = None
    for n in nt.nodes:
        if n.type == 'GROUP' and n.outputs:
            grp = n
            break
    if grp is None:
        return
    out = None
    for n in nt.nodes:
        if n.type == 'OUTPUT_MATERIAL':
            out = n
    sock = None
    for o in grp.outputs:
        if o.type == 'SHADER' and sock is None:
            sock = o
    if sock is None or out is None:
        return
    img = bpy.data.images.get('grass_medium_01_diff.png')
    tl = nt.nodes.new('ShaderNodeBsdfTranslucent')
    tl.location = (200, -500)
    if img is not None:
        it = nt.nodes.new('ShaderNodeTexImage')
        it.image = img
        it.location = (-200, -600)
        tc = nt.nodes.new('ShaderNodeTexCoord')
        tc.location = (-400, -700)
        nt.links.new(tc.outputs['UV'], it.inputs['Vector'])
        nt.links.new(it.outputs['Color'], tl.inputs['Color'])
    tl.inputs['Color'].default_value = (0.16, 0.22, 0.06, 1)
    ms = nt.nodes.new('ShaderNodeMixShader')
    ms.location = (400, 0)
    ms.inputs['Fac'].default_value = 0.42
    nt.links.new(sock, ms.inputs[1])
    nt.links.new(tl.outputs[0], ms.inputs[2])
    nt.links.new(ms.outputs[0], out.inputs['Surface'])

def make_grass_scatter(bank, clump_coll, name, density, seed, smin, smax, poisson=0.28):
    ng = bpy.data.node_groups.new('GrassScatter_' + name, 'GeometryNodeTree')
    ng.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    gi = ng.nodes.new('NodeGroupInput'); gi.location = (-1600, 0)
    go = ng.nodes.new('NodeGroupOutput'); go.location = (1200, 0)
    dist = ng.nodes.new('GeometryNodeDistributePointsOnFaces'); dist.location = (-1400, 0)
    dist.distribute_method = 'RANDOM'
    dist.inputs['Density'].default_value = density
    dist.inputs['Seed'].default_value = seed
    ng.links.new(gi.outputs[0], dist.inputs['Mesh'])
    # random scale / rotation
    rv = ng.nodes.new('FunctionNodeRandomValue'); rv.location = (-1000, -420)
    rv.data_type = 'FLOAT'; rv.inputs['Min'].default_value = smin; rv.inputs['Max'].default_value = smax
    rv.inputs['Seed'].default_value = seed + 7
    rrv = ng.nodes.new('FunctionNodeRandomValue'); rrv.location = (-1000, -650)
    rrv.data_type = 'FLOAT_VECTOR'
    rrv.inputs['Min'].default_value = (0.0, 0.0, 0.0)
    rrv.inputs['Max'].default_value = (0.12, 0.12, 6.283)
    rrv.inputs['Seed'].default_value = seed + 13
    eul = ng.nodes.new('FunctionNodeEulerToRotation'); eul.location = (-800, -650)
    ng.links.new(rrv.outputs[0], eul.inputs[0])
    ci = ng.nodes.new('GeometryNodeCollectionInfo'); ci.location = (-1000, 250)
    ci.inputs['Collection'].default_value = clump_coll
    ci.inputs['Separate Children'].default_value = True
    ci.inputs['Reset Children'].default_value = True
    iop = ng.nodes.new('GeometryNodeInstanceOnPoints'); iop.location = (-700, 0)
    ng.links.new(dist.outputs['Points'], iop.inputs['Points'])
    ng.links.new(ci.outputs[0], iop.inputs['Instance'])
    iop.inputs['Pick Instance'].default_value = True
    ng.links.new(eul.outputs[0], iop.inputs['Rotation'])
    ng.links.new(rv.outputs[0], iop.inputs['Scale'])
    real = ng.nodes.new('GeometryNodeRealizeInstances'); real.location = (-420, 0)
    ng.links.new(iop.outputs[0], real.inputs[0])
    # ---- wind deformation
    ipos = ng.nodes.new('GeometryNodeInputNamedAttribute'); ipos.location = (-420, -400)
    ipos.data_type = 'FLOAT'; ipos.inputs['Name'].default_value = 'bendw'
    pos = ng.nodes.new('GeometryNodeInputPosition'); pos.location = (-420, -650)
    tm = ng.nodes.new('GeometryNodeInputSceneTime'); tm.location = (-420, -900)
    tsec = tm.outputs['Seconds']
    # gust field: noise advected along the wind
    madd = ng.nodes.new('ShaderNodeVectorMath'); madd.location = (-220, -650); madd.operation = 'SCALE'
    ng.links.new(pos.outputs[0], madd.inputs[0])
    madd.inputs['Scale'].default_value = 0.22
    wsc = ng.nodes.new('ShaderNodeVectorMath'); wsc.location = (-40, -650); wsc.operation = 'SCALE'
    ng.links.new(ng.nodes.new('ShaderNodeCombineXYZ').outputs[0], wsc.inputs[0])
    # build wind vector
    wv = ng.nodes.new('ShaderNodeCombineXYZ'); wv.location = (-220, -900)
    wv.inputs[0].default_value = WIND.x * 1.6; wv.inputs[1].default_value = WIND.y * 1.6
    ng.links.new(tsec, wv.inputs[2])
    ng.links.new(wv.outputs[0], wsc.inputs[0])
    wsc.inputs['Scale'].default_value = 1.0
    addv = ng.nodes.new('ShaderNodeVectorMath'); addv.location = (140, -700); addv.operation = 'ADD'
    ng.links.new(madd.outputs[0], addv.inputs[0]); ng.links.new(wsc.outputs[0], addv.inputs[1])
    nz = ng.nodes.new('ShaderNodeTexNoise'); nz.location = (320, -700)
    nz.noise_dimensions = '3D'
    nz.inputs['Scale'].default_value = 1.0
    nz.inputs['Detail'].default_value = 2.0
    nz.inputs['Roughness'].default_value = 0.5
    ng.links.new(addv.outputs[0], nz.inputs['Vector'])
    # center noise around 0
    sub = ng.nodes.new('ShaderNodeMath'); sub.location = (500, -700); sub.operation = 'SUBTRACT'
    ng.links.new(nz.outputs['Fac'], sub.inputs[0]); sub.inputs[1].default_value = 0.5
    # flutter: faster sine, higher freq
    fl = ng.nodes.new('ShaderNodeMath'); fl.location = (500, -900); fl.operation = 'MULTIPLY'
    ng.links.new(pos.outputs[0].node.name if False else tsec, fl.inputs[0])
    fl.inputs[1].default_value = 7.0
    sin = ng.nodes.new('ShaderNodeMath'); sin.location = (680, -900); sin.operation = 'SINE'
    ng.links.new(fl.outputs[0], sin.inputs[0])
    # combine: sway = bendw * (amp*gust + amp2*sin)
    amp = ng.nodes.new('ShaderNodeMath'); amp.location = (680, -700); amp.operation = 'MULTIPLY'
    ng.links.new(sub.outputs[0], amp.inputs[0]); amp.inputs[1].default_value = 0.30
    amp2 = ng.nodes.new('ShaderNodeMath'); amp2.location = (680, -1080); amp2.operation = 'MULTIPLY'
    ng.links.new(sin.outputs[0], amp2.inputs[0]); amp2.inputs[1].default_value = 0.035
    tot = ng.nodes.new('ShaderNodeMath'); tot.location = (860, -800); tot.operation = 'ADD'
    ng.links.new(amp.outputs[0], tot.inputs[0]); ng.links.new(amp2.outputs[0], tot.inputs[1])
    bw = ng.nodes.new('ShaderNodeMath'); bw.location = (860, -1020); bw.operation = 'MULTIPLY'
    ng.links.new(tot.outputs[0], bw.inputs[0]); ng.links.new(ipos.outputs[0], bw.inputs[1])
    # add a bias so the grass leans with the wind, and a lateral wobble
    bias = ng.nodes.new('ShaderNodeMath'); bias.location = (1000, -1020); bias.operation = 'MULTIPLY_ADD'
    ng.links.new(bw.outputs[0], bias.inputs[0])
    bias.inputs[1].default_value = 1.0
    ng.links.new(ipos.outputs[0], bias.inputs[2])
    biasv = ng.nodes.new('ShaderNodeVectorMath'); biasv.location = (1000, -800); biasv.operation = 'SCALE'
    wdir = ng.nodes.new('ShaderNodeCombineXYZ'); wdir.location = (860, -1250)
    wdir.inputs[0].default_value = WIND.x; wdir.inputs[1].default_value = WIND.y
    ng.links.new(wdir.outputs[0], biasv.inputs[0])
    # amplitude vector: mainly wind dir, with a little cross-wind from the noise
    lat = ng.nodes.new('ShaderNodeVectorMath'); lat.location = (1000, -520); lat.operation = 'SCALE'
    cw = ng.nodes.new('ShaderNodeCombineXYZ'); cw.location = (860, -450)
    cw.inputs[0].default_value = -WIND.y; cw.inputs[1].default_value = WIND.x
    ng.links.new(cw.outputs[0], lat.inputs[0])
    ng.links.new(bias.outputs[0], lat.inputs['Scale'])
    off = ng.nodes.new('ShaderNodeVectorMath'); off.location = (1180, -700); off.operation = 'ADD'
    ng.links.new(biasv.outputs[0], off.inputs[0]); ng.links.new(lat.outputs[0], off.inputs[1])
    off.inputs[0].default_value = off.inputs[0].default_value
    # scale wind-dir component by the sway amount
    final = ng.nodes.new('ShaderNodeVectorMath'); final.location = (1360, -700); final.operation = 'SCALE'
    ng.links.new(wdir.outputs[0], final.inputs[0])
    ng.links.new(bias.outputs[0], final.inputs['Scale'])
    final2 = ng.nodes.new('ShaderNodeVectorMath'); final2.location = (1540, -700); final2.operation = 'ADD'
    ng.links.new(final.outputs[0], final2.inputs[0]); ng.links.new(lat.outputs[0], final2.inputs[1])
    sp = ng.nodes.new('GeometryNodeSetPosition'); sp.location = (1720, 0)
    ng.links.new(real.outputs[0], sp.inputs['Geometry'])
    ng.links.new(final2.outputs[0], sp.inputs['Offset'])
    jn = ng.nodes.new('GeometryNodeJoinGeometry'); jn.location = (1900, 0)
    ng.links.new(gi.outputs[0], jn.inputs[0])
    ng.links.new(sp.outputs[0], jn.inputs[0])
    ng.links.new(jn.outputs[0], go.inputs[0])
    mod = bank.modifiers.new('GrassScatter', 'NODES')
    mod.node_group = ng
    return mod

# ---------------------------------------------------------------- far shore trees/rocks
def make_far_trees(farshore):
    rng = np.random.RandomState(7)
    pools = []
    for nm, f, objs in (
        ('FirLOD2', 'fir_tree_01/fir_tree_01_2k.blend', ['fir_tree_01_a_LOD2', 'fir_tree_01_b_LOD2', 'fir_tree_01_c_LOD2']),
        ('PineLOD2', 'pine_tree_01/pine_tree_01_1k.blend', ['pine_tree_01_a_LOD2', 'pine_tree_01_b_LOD2']),
        ('SaplingLOD1', 'fir_sapling_medium/fir_sapling_medium_2k.blend',
         ['fir_sapling_medium_a_LOD1', 'fir_sapling_medium_b_LOD1', 'fir_sapling_medium_c_LOD1']),
    ):
        objs = append_objects(os.path.join(MODELS, f), objs)
        if not objs:
            print('no trees from', f)
            continue
        c = bpy.data.collections.new(nm)
        c.use_fake_user = True
        for o in objs:
            for cc in list(o.users_collection):
                cc.objects.unlink(o)
            c.objects.link(o)
        pools.append((nm, objs))
    fix_images()
    # place trees along the far shore (two rows) and further up the slope
    n = 0
    for i in range(700):
        pool = pools[0][1] if i % 3 else pools[1][1]
        if i % 7 == 0 and len(pools) > 2:
            pool = pools[2][1]
        src = pool[i % len(pool)]
        o = src.copy()
        bpy.context.scene.collection.objects.link(o)
        row = i % 3
        y = FAR_SHORE_Y + 2 + row * 26 + rng.uniform(-3, 8) + rng.uniform(0, 300)
        x = rng.uniform(-1700, 1700)
        z = float(far_height(np.array([[x]], dtype=np.float64), np.array([[y]], dtype=np.float64))[0, 0]) - 0.4
        o.location = Vector((x, y, z))
        sc = rng.uniform(1.0, 1.8)
        o.scale = (sc, sc, sc * rng.uniform(0.9, 1.2))
        o.rotation_euler = Euler((0, 0, rng.uniform(0, 6.283)))
        n += 1
    print('trees placed', n)

def make_rocks():
    path = os.path.join(MODELS, 'rock_moss_set_01', 'rock_moss_set_01_2k.blend')
    names = ['rock_moss_set_01_rock0%d' % i for i in range(1, 7)]
    objs = append_objects(path, names)
    fix_images()
    if not objs:
        return
    coll = bpy.data.collections.new('RocksSrc')
    coll.use_fake_user = True
    for o in objs:
        for cc in list(o.users_collection):
            cc.objects.unlink(o)
        coll.objects.link(o)
    for o in objs:
        o.hide_render = True
        o.hide_viewport = True
    # few rocks at the waterline in the foreground + far shore rocks
    places = [
        (Vector((-4.2, WATER_Y0 - 1.0, -0.25)), 1.15, 0),
        (Vector((2.6, WATER_Y0 - 2.0, -0.35)), 0.8, 1),
        (Vector((-9.0, WATER_Y0 + 4.0, -0.5)), 1.6, 2),
        (Vector((7.5, WATER_Y0 + 6.0, -0.45)), 1.2, 3),
    ]
    for i, (loc, sc, k) in enumerate(places):
        o = objs[k % len(objs)]
        o.hide_render = False
        o.hide_viewport = False
        o.location = loc
        o.scale = (sc, sc * 0.9, sc * 0.75)
        o.rotation_euler = Euler((0.1 * i, 0.05 * i, i * 1.1))
    # far shore: scatter a few big rocks along the waterline
    for i in range(10):
        o = objs[i % len(objs)].copy()
        o.data = objs[i % len(objs)].data
        bpy.context.scene.collection.objects.link(o)
        o.hide_render = False
        x = (i - 5) * 70.0 + 25.0 * math.sin(i * 2.1)
        o.location = Vector((x, FAR_SHORE_Y - 4 + 6 * math.sin(i), -0.6))
        s = 2.2 + 1.7 * ((i * 0.37) % 1.0)
        o.scale = (s, s, s * 0.8)
        o.rotation_euler = Euler((0.05, 0.02, i * 0.9))

# ---------------------------------------------------------------- camera / compositor
def make_camera():
    cd = bpy.data.cameras.new('Cam')
    cd.lens = CAM_LENS
    cd.sensor_width = 36.0
    cd.sensor_fit = 'HORIZONTAL'
    ob = bpy.data.objects.new('Camera', cd)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = EYE
    ob.rotation_euler = Euler((math.pi / 2 + CAM_PITCH, 0, 0))
    bpy.context.scene.camera = ob
    cd.clip_start = 0.05
    cd.clip_end = 12000.0
    return ob

def make_compositor():
    sc = bpy.context.scene
    sc.use_nodes = True
    nt = sc.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    rl = nt.nodes.new('CompositorNodeRLayers'); rl.location = (-600, 0)
    # aerial perspective from the mist pass
    mist = nt.nodes.new('CompositorNodeMapRange'); mist.location = (-380, -260)
    mist.inputs['From Min'].default_value = 0.25
    mist.inputs['From Max'].default_value = 1.0
    mist.inputs['To Min'].default_value = 0.0
    mist.inputs['To Max'].default_value = 0.22
    nt.links.new(rl.outputs['Mist'], mist.inputs['Value'])
    mp = nt.nodes.new('CompositorNodeMath'); mp.location = (-200, -260)
    mp.operation = 'POWER'; mp.inputs[1].default_value = 1.25
    nt.links.new(mist.outputs[0], mp.inputs[0])
    fogc = nt.nodes.new('CompositorNodeRGB'); fogc.location = (-380, -460)
    fogc.outputs[0].default_value = (0.95, 0.45, 0.26, 1)
    mix = nt.nodes.new('CompositorNodeMixRGB'); mix.location = (60, -120)
    mix.blend_type = 'SCREEN'
    mix.inputs['Fac'].default_value = 0.0
    nt.links.new(mp.outputs[0], mix.inputs['Fac'])
    nt.links.new(rl.outputs['Image'], mix.inputs[1])
    nt.links.new(fogc.outputs[0], mix.inputs[2])
    # bloom around the sun
    gl = nt.nodes.new('CompositorNodeGlare'); gl.location = (300, -120)
    gl.glare_type = 'FOG_GLOW'
    gl.quality = 'MEDIUM'
    gl.threshold = 1.5
    gl.size = 6
    gl.mix = -0.7
    nt.links.new(mix.outputs[0], gl.inputs['Image'])
    comp = nt.nodes.new('CompositorNodeComposite'); comp.location = (560, -60)
    nt.links.new(gl.outputs[0], comp.inputs['Image'])
    vl = nt.nodes.new('CompositorNodeViewer'); vl.location = (560, -220)
    nt.links.new(gl.outputs[0], vl.inputs['Image'])

# ---------------------------------------------------------------- build
def build():
    clear_scene()
    setup_render()
    make_world()
    make_sun()
    make_clouds()
    make_water()
    bank = make_bank('Bank')
    grassband = make_bank('GrassBand', -15.0, 15.0, -2.5, 15.6, 60, 50)
    far = make_far_shore()
    near_coll, _ = prep_clumps(['grass_medium_01_geonodes_mid_a_LOD1', 'grass_medium_01_geonodes_mid_b_LOD1',
                                'grass_medium_01_geonodes_mid_c_LOD1', 'grass_medium_01_geonodes_large_a_LOD2',
                                'grass_medium_01_geonodes_large_b_LOD2'])
    make_grass_scatter(grassband, near_coll, 'Bank', density=5.5, seed=3, smin=0.9, smax=1.9, poisson=0.30)
    make_far_trees(far)
    make_rocks()
    make_camera()
    make_compositor()
    sc = bpy.context.scene
    sc.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, 'scene.blend'))
    print('SCENE SAVED')

if __name__ == '__main__':
    build()
    if PREVIEW:
        sc = bpy.context.scene
        sc.render.resolution_x, sc.render.resolution_y = 640, 360
        sc.cycles.samples = PSAMPLES
        sc.render.use_overwrite = True
        sc.render.use_placeholder = False
        sc.frame_set(PFRAME)
        sc.render.filepath = os.path.join(BASE, 'tmp', 'preview_%04d.png' % PFRAME)
        import time
        t = time.time()
        bpy.ops.render.render(write_still=True)
        print('PREVIEW_TIME', time.time() - t)

# ---------------------------------------------------------------------------
# After the frames exist, the video is produced with:
#   ffmpeg -y -framerate 24 -i out/frames/%04d.png -c:v libx264 -pix_fmt yuv420p \
#          -crf 18 -preset slow out/video.mp4
# (render_frames.sh renders the 240 frames with several Blender processes.)
