# make_scene.py -- whole pipeline: snow falling at dusk in a fir forest by an old street lamp + bench.
# Run:  blender -b --factory-startup -P make_scene.py -- [layout|full]
#   layout : build the scene only (no snow simulation)  -> quick look
#   full   : build scene, run deposition simulation (snow cover), run flake simulation (falling snow),
#            bake flakes to a PC2 point cache, save out/scene.blend
# Rendering is done by render.py (opens out/scene.blend), video by ffmpeg.
import bpy, numpy as np, os, sys, math, time
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

T0 = time.time()
ROOT = '__ROUND_DIR__'
OUT = ROOT + '/out'
CACHE = OUT + '/cache'
TMP = os.environ.get('TMPDIR', '__ARGUS_TMP__')
ASSETS = '__ARGUS_ASSETS__/sky/'
os.makedirs(CACHE, exist_ok=True); os.makedirs(TMP, exist_ok=True)
argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
MODE = argv[0] if argv else 'full'
NPROC = 48

FPS, NF = 24, 240
G = 9.81
WIND = np.array([0.55, 0.18])      # mean wind (m/s), blows towards +x (screen right) and a bit away from camera
TURB = 0.30                       # rms turbulent wind speed (m/s)
DEPTH_NOMINAL = 0.20              # mean snow depth on open ground produced by the deposition run (m)

def log(*a):
    print('[mk %7.1f]' % (time.time() - T0), *a, flush=True)

# ----------------------------------------------------------------------------------------------------------
# generic helpers
# ----------------------------------------------------------------------------------------------------------
def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)

def blur2d(a, sigma):
    """separable gaussian blur (edge-replicated), numpy only"""
    if sigma <= 0: return a
    r = int(math.ceil(3 * sigma)); k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2); k /= k.sum()
    for ax in (0, 1):
        p = np.pad(a, [(r, r) if i == ax else (0, 0) for i in range(2)], mode='edge')
        o = np.zeros_like(a)
        for i, w in enumerate(k):
            o += w * (p[i:i + a.shape[0], :] if ax == 0 else p[:, i:i + a.shape[1]])
        a = o
    return a

def masked_blur(a, mask, sigma):
    m = mask.astype(np.float64)
    num = blur2d(a * m, sigma); den = blur2d(m, sigma)
    return np.where(mask, num / np.maximum(den, 1e-6), 0.0)

def dist_to_edge(mask, h, maxsteps=40):
    """chamfer-ish distance (m) from each in-mask cell to the nearest out-of-mask cell"""
    d = np.where(mask, 1e9, 0.0)
    for _ in range(maxsteps):
        p = np.pad(d, 1, mode='constant', constant_values=0.0)
        n = np.minimum.reduce([p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]]) + h
        nd = np.minimum.reduce([p[:-2, :-2], p[2:, 2:], p[:-2, 2:], p[2:, :-2]]) + h * 1.4142
        d2 = np.where(mask, np.minimum(d, np.minimum(n, nd)), 0.0)
        if np.allclose(d2, d): break
        d = d2
    return d

def mesh_arrays(ob, world=True):
    me = ob.data
    v = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', v); v = v.reshape(-1, 3).astype(np.float64)
    if world:
        M = np.array(ob.matrix_world); v = v @ M[:3, :3].T + M[:3, 3]
    ls = np.empty(len(me.polygons), np.int32); me.polygons.foreach_get('loop_start', ls)
    lt = np.empty(len(me.polygons), np.int32); me.polygons.foreach_get('loop_total', lt)
    lv = np.empty(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', lv)
    mi = np.empty(len(me.polygons), np.int32); me.polygons.foreach_get('material_index', mi)
    return v, ls, lt, lv, mi

def polys_list(ls, lt, lv):
    return np.split(lv, ls[1:]) if len(ls) > 1 else [lv]

def grid_mesh(name, X, Y, Z, valid_quads=None):
    """mesh from a (ny,nx) grid of vertex positions; valid_quads (ny-1,nx-1) bool selects faces"""
    ny, nx = Z.shape
    co = np.stack([X, Y, Z], -1).reshape(-1, 3).astype(np.float32)
    idx = np.arange(nx * ny).reshape(ny, nx)
    q = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1)
    if valid_quads is not None: q = q[valid_quads]
    q = q.reshape(-1, 4)
    used = np.unique(q); remap = -np.ones(nx * ny, np.int64); remap[used] = np.arange(len(used))
    co = co[used]; q = remap[q]
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(co)); me.vertices.foreach_set('co', co.ravel())
    me.loops.add(q.size); me.loops.foreach_set('vertex_index', q.ravel().astype(np.int32))
    me.polygons.add(len(q)); me.polygons.foreach_set('loop_start', (np.arange(len(q)) * 4).astype(np.int32))
    me.polygons.foreach_set('loop_total', np.full(len(q), 4, np.int32))
    me.update(); me.validate()
    for p in me.polygons: pass
    me.shade_smooth() if hasattr(me, 'shade_smooth') else None
    return me, used

def link(ob, coll=None):
    (coll or bpy.context.scene.collection).objects.link(ob); return ob

def append_objects(blend, names):
    with bpy.data.libraries.load(blend, link=False) as (src, dst):
        dst.objects = [n for n in names]
    return dict(zip(names, dst.objects))

def parallel(fn, n):
    """run fn(i) for i<n in forked worker processes; each returns dict of arrays"""
    pids = []
    for i in range(n):
        pid = os.fork()
        if pid == 0:
            code = 0
            try:
                res = fn(i); np.savez(f'{TMP}/par_{i}.npz', **res)
            except Exception as e:
                import traceback; traceback.print_exc(); code = 1
            os._exit(code)
        pids.append(pid)
    for p in pids: os.waitpid(p, 0)
    out = []
    for i in range(n):
        d = np.load(f'{TMP}/par_{i}.npz'); out.append({k: d[k] for k in d.files}); os.remove(f'{TMP}/par_{i}.npz')
    return out

# ----------------------------------------------------------------------------------------------------------
# terrain (soil under the snow)
# ----------------------------------------------------------------------------------------------------------
def terrain(x, y):
    r = np.sqrt(x ** 2 + (y - 2.0) ** 2)
    z = (0.09 * np.sin(0.21 * x + 0.4) * np.cos(0.17 * y + 1.1) + 0.045 * np.sin(0.43 * x - 0.61 * y + 2.0)
         + 0.02 * np.sin(1.3 * x + 0.9 * y) + 0.012 * np.cos(1.9 * x - 1.3 * y + 0.3))
    z += 1.4 * smoothstep(9.0, 45.0, r) * (0.6 + 0.4 * np.sin(0.11 * x + 0.07 * y + 1.0))
    return z

FINE = (-7.0, 7.0, -6.0, 11.0, 0.03)     # x0,x1,y0,y1,h  (fine snow grid around the set)
WORLD = (-60.0, 60.0, -30.0, 80.0, 0.25)  # coarse snow grid

def make_axis(f0, f1, h, w0, w1):
    inner = np.arange(f0, f1 + 1e-9, h)
    left, s, x = [], h, f0
    while x > w0: s *= 1.07; x -= s; left.append(max(x, w0))
    right, s, x = [], h, f1
    while x < w1: s *= 1.07; x += s; right.append(min(x, w1))
    return np.concatenate([np.array(left[::-1]), inner, np.array(right)])

# ----------------------------------------------------------------------------------------------------------
# 1. scene layout
# ----------------------------------------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = FPS; scene.frame_start = 1; scene.frame_end = NF
scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 1280, 720, 100
rng = np.random.default_rng(11)

M = ASSETS + 'models/'
lamp_o = append_objects(M + 'street_lamp_01/street_lamp_01_2k.blend', ['street_lamp_01'])['street_lamp_01']
bench_o = append_objects(M + 'painted_wooden_bench/painted_wooden_bench_2k.blend', ['painted_wooden_bench'])['painted_wooden_bench']
stump_o = append_objects(M + 'tree_stump_01/tree_stump_01_2k.blend', ['tree_stump_01'])['tree_stump_01']
rocks = append_objects(M + 'rock_moss_set_01/rock_moss_set_01_2k.blend', ['rock_moss_set_01_rock01', 'rock_moss_set_01_rock03', 'rock_moss_set_01_rock06'])
firs = append_objects(M + 'fir_tree_01/fir_tree_01_2k.blend', ['fir_tree_01_a_LOD1', 'fir_tree_01_b_LOD1', 'fir_tree_01_c_LOD1',
                                                                'fir_tree_01_a_LOD2', 'fir_tree_01_b_LOD2', 'fir_tree_01_c_LOD2'])
saps = append_objects(M + 'fir_sapling_medium/fir_sapling_medium_2k.blend', ['fir_sapling_medium_a_LOD0', 'fir_sapling_medium_b_LOD0', 'fir_sapling_medium_c_LOD0',
                                                                              'fir_sapling_medium_a_LOD1', 'fir_sapling_medium_b_LOD1', 'fir_sapling_medium_c_LOD1'])
log('assets appended')

col_set = bpy.data.collections.new('set'); scene.collection.children.link(col_set)
col_forest = bpy.data.collections.new('forest'); scene.collection.children.link(col_forest)
col_snow = bpy.data.collections.new('snow'); scene.collection.children.link(col_snow)

def place(ob, x, y, rotz=0.0, s=1.0, sink=0.0, coll=col_set):
    link(ob, coll); ob.location = (x, y, float(terrain(np.array(x), np.array(y))) - sink)
    ob.rotation_euler = (0, 0, rotz); ob.scale = (s, s, s); return ob

# street lamp: separate glass so the light inside casts through it
LAMP_XY = (-0.6, 1.3)
place(lamp_o, *LAMP_XY, rotz=math.radians(20), sink=0.02)
bpy.context.view_layer.update()
bpy.context.view_layer.objects.active = lamp_o; lamp_o.select_set(True)
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.mesh.separate(type='MATERIAL'); bpy.ops.object.mode_set(mode='OBJECT')
lamp_parts = [o for o in col_set.objects if o.name.startswith('street_lamp_01')]
lamp_glass = lamp_bulb = lamp_body = None
for o in lamp_parts:
    mn = o.data.materials[0].name if o.data.materials else ''
    if 'glass' in mn: lamp_glass = o
    elif 'bulb' in mn: lamp_bulb = o
    else: lamp_body = o
bpy.context.view_layer.update()
bv, *_ = mesh_arrays(lamp_bulb)
BULB = bv.mean(0)
log('lamp parts', [o.name for o in lamp_parts], 'bulb at', BULB)

# bench: make the back rest face away from the camera (+y)
bv0, *_ = mesh_arrays(bench_o, world=False)
back_y = bv0[bv0[:, 2] > 0.7 * bv0[:, 2].max(), 1].mean() - bv0[:, 1].mean()
bench_rot = math.pi if back_y > 0 else 0.0   # empirically: back rest ends up away from the camera
place(bench_o, 0.6, 1.5, rotz=bench_rot + math.radians(-22), sink=0.03)
place(stump_o, -2.3, 0.2, rotz=1.2, s=0.75, sink=0.06)
place(rocks['rock_moss_set_01_rock03'], 2.0, 2.6, rotz=0.4, s=0.42, sink=0.12)
place(rocks['rock_moss_set_01_rock01'], -2.6, 3.4, rotz=2.0, s=0.33, sink=0.1)
place(rocks['rock_moss_set_01_rock06'], 2.7, -0.4, rotz=-0.7, s=0.25, sink=0.06)
for r in rocks.values(): r.location.x -= 0  # (rock meshes have their own origin at the rock)
CAP_OBJS = [bench_o, lamp_body, stump_o] + list(rocks.values())

# forest: fir trees scattered with a minimum spacing, clearing around the set and the camera path
tree_meshes_near = [firs['fir_tree_01_a_LOD1'].data, firs['fir_tree_01_b_LOD1'].data, firs['fir_tree_01_c_LOD1'].data]
tree_meshes_far = [firs['fir_tree_01_a_LOD2'].data, firs['fir_tree_01_b_LOD2'].data, firs['fir_tree_01_c_LOD2'].data]
pts = []
cands = np.c_[rng.uniform(-45, 45, 20000), rng.uniform(-25, 70, 20000)]
for x, y in cands:
    if ((x - 0.0) / 5.0) ** 2 + ((y - 1.8) / 3.6) ** 2 < 1.0: continue       # clearing around lamp/bench
    if abs(x - 0.4) < 2.6 and y < 0.5: continue                              # camera corridor
    dmin = 3.4 if math.hypot(x, y) < 25 else 4.5
    if all((x - a) ** 2 + (y - b) ** 2 > dmin ** 2 for a, b in pts): pts.append((x, y))
trees = []
for i, (x, y) in enumerate(pts):
    near = math.hypot(x, y - 2) < 13
    me = (tree_meshes_near if near else tree_meshes_far)[rng.integers(3)]
    ob = bpy.data.objects.new(f'fir_{i:03d}', me)
    place(ob, x, y, rotz=rng.uniform(0, 6.283), s=rng.uniform(0.8, 1.15), sink=0.05, coll=col_forest)
    trees.append(ob)
sap_list = list(saps.values())
for ob in sap_list: col_set.objects.link(ob) if False else None
SAP_POS = [(3.3, 3.9, 0.55), (-3.9, 1.6, 0.5), (4.4, -1.6, 0.42), (-4.6, 5.0, 0.6), (1.2, 5.6, 0.45)]
for k in range(14):     # young firs in the mid ground (5-14 m from the set)
    for _ in range(200):
        a = rng.uniform(0, 2 * math.pi); rr_ = rng.uniform(5.5, 14.0); x, y = rr_ * math.cos(a), 2.0 + rr_ * math.sin(a)
        if abs(x - 0.4) < 2.6 and y < 0.5: continue
        if all((x - p[0]) ** 2 + (y - p[1]) ** 2 > 2.5 ** 2 for p in pts + [(q[0], q[1]) for q in SAP_POS]): break
    SAP_POS.append((x, y, rng.uniform(0.4, 0.75)))
for i, (x, y, s) in enumerate(SAP_POS):
    ob = bpy.data.objects.new(f'sapling_{i}', sap_list[i % 3].data if i < 5 else sap_list[3 + i % 3].data)
    place(ob, x, y, rotz=rng.uniform(0, 6.283), s=s, sink=0.03, coll=col_forest); trees.append(ob)
for o in list(firs.values()) + sap_list:   # the appended templates are not in the scene
    pass
log('trees', len(trees))
bpy.context.view_layer.update()

# camera: slow push-in
cam_d = bpy.data.cameras.new('cam'); cam = bpy.data.objects.new('cam', cam_d); link(cam)
cam_d.lens = 28; cam_d.sensor_width = 36; cam_d.clip_start = 0.05; cam_d.clip_end = 300
cam_d.dof.use_dof = True; cam_d.dof.aperture_fstop = 5.6
CAM0, CAM1 = np.array([0.85, -8.4, 1.65]), np.array([0.40, -4.7, 1.50])
TGT0, TGT1 = np.array([0.0, 1.4, 1.55]), np.array([-0.05, 1.4, 1.72])
def cam_at(f):
    t = (f - 1) / (NF - 1); s = 0.75 * t + 0.25 * (t * t * (3 - 2 * t))
    return CAM0 + (CAM1 - CAM0) * s, TGT0 + (TGT1 - TGT0) * s
for f in range(1, NF + 1):
    p, tg = cam_at(f)
    cam.location = p
    cam.rotation_euler = (Vector(tg) - Vector(p)).to_track_quat('-Z', 'Y').to_euler()
    cam.keyframe_insert('location', frame=f); cam.keyframe_insert('rotation_euler', frame=f)
    if f == 1: pass
for fc in cam.animation_data.action.fcurves:
    for k in fc.keyframe_points: k.interpolation = 'LINEAR'
scene.camera = cam
cam_d.dof.focus_object = bench_o

# ----------------------------------------------------------------------------------------------------------
# materials
# ----------------------------------------------------------------------------------------------------------
TEX = ASSETS + 'textures/'
def img(path, data=False):
    im = bpy.data.images.load(path, check_existing=True)
    if data: im.colorspace_settings.name = 'Non-Color'
    return im

def snow_material(name, with_soil=False):
    mat = bpy.data.materials.new(name); mat.use_nodes = True
    nt = mat.node_tree; N = nt.nodes; L = nt.links; N.clear()
    out = N.new('ShaderNodeOutputMaterial')
    tc = N.new('ShaderNodeTexCoord'); mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (0.5, 0.5, 0.5)
    L.new(tc.outputs['Object'], mp.inputs['Vector'])
    def tex(p, data=False):
        t = N.new('ShaderNodeTexImage'); t.image = img(p, data); t.projection = 'BOX'; t.projection_blend = 0.3
        L.new(mp.outputs['Vector'], t.inputs['Vector']); return t
    d = tex(TEX + 'snow_02/textures/snow_02_diff_2k.jpg'); r = tex(TEX + 'snow_02/textures/snow_02_rough_2k.jpg', True)
    n = tex(TEX + 'snow_02/textures/snow_02_nor_gl_2k.exr', True)
    nm = N.new('ShaderNodeNormalMap'); nm.inputs['Strength'].default_value = 0.8; L.new(n.outputs['Color'], nm.inputs['Color'])
    gain = N.new('ShaderNodeMix'); gain.data_type = 'RGBA'; gain.blend_type = 'MULTIPLY'; gain.inputs['Factor'].default_value = 1.0
    L.new(d.outputs['Color'], gain.inputs['A']); gain.inputs['B'].default_value = (1.05, 1.07, 1.12, 1)
    sn = N.new('ShaderNodeBsdfPrincipled')
    L.new(gain.outputs['Result'], sn.inputs['Base Color']); L.new(r.outputs['Color'], sn.inputs['Roughness'])
    L.new(nm.outputs['Normal'], sn.inputs['Normal'])
    sn.inputs['Subsurface Weight'].default_value = 0.35; sn.inputs['Subsurface Scale'].default_value = 0.02
    sn.inputs['Subsurface Radius'].default_value = (0.6, 0.8, 1.0)
    sn.inputs['Specular IOR Level'].default_value = 0.35
    if not with_soil:
        L.new(sn.outputs['BSDF'], out.inputs['Surface']); return mat
    s_d = tex(TEX + 'brown_mud_leaves_01/textures/brown_mud_leaves_01_diff_2k.jpg')
    s_n = tex(TEX + 'brown_mud_leaves_01/textures/brown_mud_leaves_01_nor_gl_2k.exr', True)
    snm = N.new('ShaderNodeNormalMap'); L.new(s_n.outputs['Color'], snm.inputs['Color'])
    so = N.new('ShaderNodeBsdfPrincipled'); L.new(s_d.outputs['Color'], so.inputs['Base Color'])
    so.inputs['Roughness'].default_value = 0.85; L.new(snm.outputs['Normal'], so.inputs['Normal'])
    at = N.new('ShaderNodeAttribute'); at.attribute_name = 'snow_depth'
    nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 6.0; L.new(mp.outputs['Vector'], nz.inputs['Vector'])
    add = N.new('ShaderNodeMath'); add.operation = 'MULTIPLY_ADD'
    L.new(nz.outputs['Fac'], add.inputs[0]); add.inputs[1].default_value = 0.012; add.inputs[2].default_value = -0.006
    add2 = N.new('ShaderNodeMath'); add2.operation = 'ADD'; L.new(at.outputs['Fac'], add2.inputs[0]); L.new(add.outputs['Value'], add2.inputs[1])
    mr = N.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 0.004; mr.inputs['From Max'].default_value = 0.025
    L.new(add2.outputs['Value'], mr.inputs['Value'])
    mix = N.new('ShaderNodeMixShader'); L.new(mr.outputs['Result'], mix.inputs['Fac'])
    L.new(so.outputs['BSDF'], mix.inputs[1]); L.new(sn.outputs['BSDF'], mix.inputs[2]); L.new(mix.outputs['Shader'], out.inputs['Surface'])
    return mat

MAT_SNOW = snow_material('snow')
MAT_GROUND = snow_material('snow_ground', with_soil=True)

def add_tree_snow(mat):
    """mix white snow into the twig material, driven by the 'snow' attribute deposited by the simulation"""
    nt = mat.node_tree; N = nt.nodes; L = nt.links
    bsdf = next(n for n in N if n.type == 'BSDF_PRINCIPLED')
    sock = bsdf.inputs['Base Color']
    src = sock.links[0].from_socket if sock.is_linked else None
    at = N.new('ShaderNodeAttribute'); at.attribute_name = 'snow'
    geo = N.new('ShaderNodeNewGeometry'); sep = N.new('ShaderNodeSeparateXYZ'); L.new(geo.outputs['Normal'], sep.inputs['Vector'])
    up = N.new('ShaderNodeMapRange'); up.inputs['From Min'].default_value = -0.1; up.inputs['From Max'].default_value = 0.6
    L.new(sep.outputs['Z'], up.inputs['Value'])
    amt = N.new('ShaderNodeMapRange'); amt.inputs['From Min'].default_value = 0.05; amt.inputs['From Max'].default_value = 0.7
    L.new(at.outputs['Fac'], amt.inputs['Value'])
    mul = N.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'; L.new(up.outputs['Result'], mul.inputs[0]); L.new(amt.outputs['Result'], mul.inputs[1])
    mix = N.new('ShaderNodeMix'); mix.data_type = 'RGBA'; L.new(mul.outputs['Value'], mix.inputs['Factor'])
    if src: L.new(src, mix.inputs['A'])
    else: mix.inputs['A'].default_value = sock.default_value
    mix.inputs['B'].default_value = (0.85, 0.88, 0.95, 1)
    L.new(mix.outputs['Result'], sock)

for m in bpy.data.materials:
    if m.name.startswith('fir_tree_01_twig') or m.name.startswith('fir_sapling_medium_twigs'):
        add_tree_snow(m)

# lamp light, bulb emission, glass not blocking light
lamp_glass.visible_shadow = False
mb = lamp_bulb.data.materials[0]; mb.use_nodes = True
N = mb.node_tree.nodes; N.clear()
em = N.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (1.0, 0.62, 0.30, 1); em.inputs['Strength'].default_value = 60
o = N.new('ShaderNodeOutputMaterial'); mb.node_tree.links.new(em.outputs[0], o.inputs[0])
lamp_bulb.visible_shadow = False
ld = bpy.data.lights.new('lamp_light', 'POINT'); ld.energy = 260; ld.color = (1.0, 0.64, 0.34); ld.shadow_soft_size = 0.035
ll = bpy.data.objects.new('lamp_light', ld); link(ll); ll.location = Vector(BULB)

# world: winter HDRI, dimmed + cooled to dusk
world = bpy.data.worlds.new('dusk'); scene.world = world; world.use_nodes = True
N = world.node_tree.nodes; L = world.node_tree.links; N.clear()
env = N.new('ShaderNodeTexEnvironment'); env.image = img(ASSETS + 'hdri/snowy_park_01_2k.hdr')
tc = N.new('ShaderNodeTexCoord'); mpw = N.new('ShaderNodeMapping'); mpw.inputs['Rotation'].default_value = (0, 0, math.radians(110))
L.new(tc.outputs['Generated'], mpw.inputs['Vector']); L.new(mpw.outputs['Vector'], env.inputs['Vector'])
tint = N.new('ShaderNodeMix'); tint.data_type = 'RGBA'; tint.blend_type = 'MULTIPLY'; tint.inputs['Factor'].default_value = 1.0
L.new(env.outputs['Color'], tint.inputs['A']); tint.inputs['B'].default_value = (0.42, 0.55, 1.0, 1)
bg = N.new('ShaderNodeBackground'); bg.inputs['Strength'].default_value = 0.17
L.new(tint.outputs['Result'], bg.inputs['Color'])
wo = N.new('ShaderNodeOutputWorld'); L.new(bg.outputs[0], wo.inputs[0])
world.mist_settings.start = 4.0; world.mist_settings.depth = 55.0; world.mist_settings.falloff = 'QUADRATIC'

# ----------------------------------------------------------------------------------------------------------
# 2. collision geometry (BVH of everything flakes can hit, except the ground which is a heightfield)
# ----------------------------------------------------------------------------------------------------------
bpy.context.view_layer.update()
# only trees within 24 m of the set take part in the collision simulation; the rest are far background
order = sorted(range(len(trees)), key=lambda i: math.hypot(trees[i].location.x, trees[i].location.y - 2) > 24)
trees = [trees[i] for i in order]
N_COLL_TREES = sum(1 for t in trees if math.hypot(t.location.x, t.location.y - 2) <= 24)
COLL_OBJS = CAP_OBJS + trees[:N_COLL_TREES]
TREE_START = len(CAP_OBJS)
log('collision trees', N_COLL_TREES, 'of', len(trees))

def build_bvh(objs, extra=()):
    allv, allp, offs, voff = [], [], [0], 0
    for ob in objs:
        v, ls, lt, lv, mi = mesh_arrays(ob)
        allv.append(v); allp.extend([p + voff for p in polys_list(ls, lt, lv)]); voff += len(v); offs.append(offs[-1] + len(ls))
    for v, plist in extra:
        allv.append(v); allp.extend([p + voff for p in plist]); voff += len(v); offs.append(offs[-1] + len(plist))
    V = np.concatenate(allv)
    bvh = BVHTree.FromPolygons(V.tolist(), [p.tolist() for p in allp], all_triangles=False, epsilon=0.0)
    return bvh, np.array(offs), V

# per tree-mesh data for alpha testing of the twig cards
tree_mesh_list = []
for ob in trees:
    if ob.data not in tree_mesh_list: tree_mesh_list.append(ob.data)
alpha_imgs = {}
def alpha_array(path):
    if path not in alpha_imgs:
        im = bpy.data.images.load(path, check_existing=True)
        a = np.empty(im.size[0] * im.size[1] * 4, np.float32); im.pixels.foreach_get(a)
        alpha_imgs[path] = (a.reshape(im.size[1], im.size[0], 4)[:, :, 0] > 0.5)
    return alpha_imgs[path]
TMESH = {}
for me in tree_mesh_list:
    ls = np.empty(len(me.polygons), np.int32); me.polygons.foreach_get('loop_start', ls)
    lt = np.empty(len(me.polygons), np.int32); me.polygons.foreach_get('loop_total', lt)
    lv = np.empty(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', lv)
    mi = np.empty(len(me.polygons), np.int32); me.polygons.foreach_get('material_index', mi)
    uv = np.zeros(len(me.loops) * 2, np.float32)
    if len(me.uv_layers): me.uv_layers[0].data.foreach_get('uv', uv)
    elif 'UVMap' in me.attributes:   # these assets store the UVs as a 3D corner attribute
        u3 = np.empty(len(me.loops) * 3, np.float32); me.attributes['UVMap'].data.foreach_get('vector', u3)
        uv = u3.reshape(-1, 3)[:, :2].ravel().copy()
    else: log('WARNING no uv on', me.name)
    co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', co)
    twig = np.array(['twig' in (m.name if m else '') for m in me.materials])
    apath = ASSETS + ('models/fir_tree_01/textures/fir_tree_01_twig_alpha_2k.png' if 'fir_tree' in me.name
                      else 'models/fir_sapling_medium/textures/fir_sapling_medium_twigs_alpha_2k.png')
    TMESH[me.name] = dict(ls=ls, lt=lt, lv=lv, twig=twig[mi], uv=uv.reshape(-1, 2), co=co.reshape(-1, 3), alpha=alpha_array(apath))
TREE_INV = [np.array(ob.matrix_world.inverted()) for ob in trees]

def card_opaque(ti, p, pt_world):
    """alpha-test the twig card polygon p of tree instance ti at world point"""
    d = TMESH[trees[ti].data.name]
    if not d['twig'][p]: return True
    Minv = TREE_INV[ti]; q = Minv[:3, :3] @ np.asarray(pt_world) + Minv[:3, 3]
    s, n = d['ls'][p], d['lt'][p]
    vi = d['lv'][s:s + n]; P = d['co'][vi]; UV = d['uv'][s:s + n]
    best = None
    for k in range(1, n - 1):
        a, b, c = P[0], P[k], P[k + 1]
        v0, v1, v2 = b - a, c - a, q - a
        d00, d01, d11, d20, d21 = v0 @ v0, v0 @ v1, v1 @ v1, v2 @ v0, v2 @ v1
        den = d00 * d11 - d01 * d01
        if abs(den) < 1e-14: continue
        w1 = (d11 * d20 - d01 * d21) / den; w2 = (d00 * d21 - d01 * d20) / den; w0 = 1 - w1 - w2
        e = min(w0, w1, w2)
        if best is None or e > best[0]: best = (e, w0 * UV[0] + w1 * UV[k] + w2 * UV[k + 1])
    if best is None: return True
    A = d['alpha']; u, v = best[1]
    x = int((u % 1.0) * (A.shape[1] - 1)); y = int((v % 1.0) * (A.shape[0] - 1))
    return bool(A[y, x])

def trace(bvh, offs, o, dvec, maxd, n_obj_bvh):
    """follow one flake along a straight segment; returns (kind, obj, poly, point, normal)
       kind: 0 ground (no hit within maxd), 1 hit object/tree surface where it stays, 2 lost"""
    o = Vector(o); dv = Vector(dvec); rem = maxd
    for it in range(40):
        loc, nor, idx, dist = bvh.ray_cast(o, dv, rem)
        if loc is None:
            return 0, -1, -1, o + dv * rem, None
        oi = int(np.searchsorted(offs, idx, side='right') - 1); p = idx - offs[oi]
        rem -= dist
        if nor.dot(dv) > 0: nor = -nor
        if oi >= TREE_START and oi < n_obj_bvh:
            ti = oi - TREE_START
            if not card_opaque(ti, p, loc):
                o = loc + dv * 1e-3; continue
        if nor.z < 0.3:          # too steep: the flake slides / falls off -> continue straight down
            o = loc + nor * 2e-3; dv = Vector((0, 0, -1)); rem = max(rem, 0) + 30.0
            continue
        return 1, oi, p, loc, nor
    return 2, -1, -1, o, None

if MODE == 'layout':
    # simple flat ground for a layout look
    ax_x = make_axis(FINE[0], FINE[1], 0.25, WORLD[0], WORLD[1]); ax_y = make_axis(FINE[2], FINE[3], 0.25, WORLD[2], WORLD[3])
    X, Y = np.meshgrid(ax_x, ax_y); Z = terrain(X, Y)
    me, _ = grid_mesh('ground', X, Y, Z); me.materials.append(MAT_GROUND)
    link(bpy.data.objects.new('ground', me), col_snow)
    bpy.ops.wm.save_as_mainfile(filepath=OUT + '/scene_layout.blend')
    log('layout saved'); sys.exit(0)

# ----------------------------------------------------------------------------------------------------------
# 3. deposition run: a long snowfall before the shot. Each flake falls from above the canopy with its own
#    terminal velocity and a wind velocity drawn from the turbulent wind statistics, and is traced through the
#    scene (twig cards alpha-tested, steep faces shed the flake). Where it comes to rest it adds its volume.
# ----------------------------------------------------------------------------------------------------------
bvh, offs, _ = build_bvh(COLL_OBJS)
log('collision BVH built, polys', offs[-1])
NOBJ = len(COLL_OBJS)

# top-surface grids of the objects that hold a snow cap
caps = []
for ob in CAP_OBJS:
    v, ls, lt, lv, mi = mesh_arrays(ob)
    h = 0.008 if ob in (bench_o, lamp_body) else 0.015
    x0, y0 = v[:, 0].min() - 2 * h, v[:, 1].min() - 2 * h; x1, y1 = v[:, 0].max() + 2 * h, v[:, 1].max() + 2 * h
    nx, ny = int((x1 - x0) / h) + 1, int((y1 - y0) / h) + 1
    ob_bvh = BVHTree.FromPolygons(v.tolist(), [p.tolist() for p in polys_list(ls, lt, lv)])
    ztop = np.full((ny, nx), np.nan); nz = np.zeros((ny, nx))
    ztop_max = v[:, 2].max() + 1
    for j in range(ny):
        for i in range(nx):
            loc, nor, idx, dist = ob_bvh.ray_cast(Vector((x0 + i * h, y0 + j * h, ztop_max)), Vector((0, 0, -1)), 50)
            if loc is not None:
                if nor.z < 0: nor = -nor
                ztop[j, i] = loc.z; nz[j, i] = nor.z
    caps.append(dict(ob=ob, x0=x0, y0=y0, h=h, nx=nx, ny=ny, ztop=ztop, nz=nz, cnt=np.zeros((ny, nx))))
    log('cap grid', ob.name, nx, ny)

def deposit_worker(i, starts, dirs, maxds):
    n = len(starts); kind = np.zeros(n, np.int8); obj = np.full(n, -1, np.int32); poly = np.full(n, -1, np.int32)
    pt = np.zeros((n, 3), np.float32)
    for k in range(n):
        kd, oi, p, loc, nor = trace(bvh, offs, starts[k], dirs[k], maxds[k], NOBJ)
        kind[k] = kd; obj[k] = oi; poly[k] = p; pt[k] = loc
    return dict(kind=kind, obj=obj, poly=poly, pt=pt)

def flakes_for_region(n, x0, x1, y0, y1, exclude=None, zstart=27.0):
    tx = rng.uniform(x0, x1, n); ty = rng.uniform(y0, y1, n)
    if exclude is not None:
        ex0, ex1, ey0, ey1 = exclude
        keep = ~((tx > ex0) & (tx < ex1) & (ty > ey0) & (ty < ey1)); tx, ty = tx[keep], ty[keep]; n = len(tx)
    vt = rng.uniform(0.8, 1.4, n)
    w = WIND[None, :] + rng.normal(0, TURB, (n, 2))
    T = zstart / vt
    sx, sy = tx - w[:, 0] * T, ty - w[:, 1] * T
    d = np.c_[w, -vt]; L = np.linalg.norm(d, axis=1); d /= L[:, None]
    # distance to the ground (terrain) along the segment, by fixed-point iteration
    t = (zstart - terrain(tx, ty)) / -d[:, 2]
    for _ in range(4):
        z = zstart + t * d[:, 2]; px, py = sx + t * d[:, 0], sy + t * d[:, 1]
        t = (zstart - terrain(px, py)) / -d[:, 2]
    starts = np.c_[sx, sy, np.full(n, zstart)]
    return starts, d, t

def run_deposit(n, region, exclude, tag):
    path = f'{CACHE}/deposit_{tag}.npz'
    if os.path.exists(path):
        d = np.load(path); log('deposit cache', tag); return {k: d[k] for k in d.files}
    starts, dirs, maxd = flakes_for_region(n, *region, exclude=exclude)
    n = len(starts); ch = np.array_split(np.arange(n), NPROC)
    res = parallel(lambda i: deposit_worker(i, starts[ch[i]], dirs[ch[i]], maxd[ch[i]]), NPROC)
    out = {k: np.concatenate([r[k] for r in res]) for k in res[0]}
    out['area'] = np.array((region[1] - region[0]) * (region[3] - region[2]) - (0 if exclude is None else (exclude[1] - exclude[0]) * (exclude[3] - exclude[2])))
    out['n'] = np.array(n)
    np.savez(path, **out); log('deposit', tag, n, 'kinds', np.bincount(out['kind'], minlength=3))
    return out

N_FINE = int(float(os.environ.get('N_FINE', 6e6))); N_COARSE = int(float(os.environ.get('N_COARSE', 2.5e6)))
depF = run_deposit(N_FINE, FINE[:4], None, 'fine')
depC = run_deposit(N_COARSE, WORLD[:4], (FINE[0] + 1, FINE[1] - 1, FINE[2] + 1, FINE[3] - 1), 'coarse')
volF = float(depF['area']) * DEPTH_NOMINAL / float(depF['n']); volC = float(depC['area']) * DEPTH_NOMINAL / float(depC['n'])

def accumulate_ground(dep, x0, x1, y0, y1, h, vol, sigma):
    nx, ny = int(round((x1 - x0) / h)) + 1, int(round((y1 - y0) / h)) + 1
    g = dep['kind'] == 0; p = dep['pt'][g]
    i = np.clip(np.round((p[:, 0] - x0) / h).astype(int), 0, nx - 1); j = np.clip(np.round((p[:, 1] - y0) / h).astype(int), 0, ny - 1)
    cnt = np.zeros((ny, nx)); np.add.at(cnt, (j, i), 1.0)
    depth = blur2d(cnt * vol / (h * h), sigma)
    return depth

gF = accumulate_ground(depF, *FINE, volF, 1.2)
gC = accumulate_ground(depC, *WORLD, volC, 1.0)
log('ground depth fine mean %.3f  p5 %.3f p95 %.3f' % (gF.mean(), np.percentile(gF, 5), np.percentile(gF, 95)))

# settle the snow: limit slopes to the angle of repose (simple relaxation of the fine field)
def repose(Hs, base, h, tanphi=0.9, iters=60):
    S = base + Hs
    for _ in range(iters):
        for sl in [(np.s_[1:, :], np.s_[:-1, :]), (np.s_[:-1, :], np.s_[1:, :]), (np.s_[:, 1:], np.s_[:, :-1]), (np.s_[:, :-1], np.s_[:, 1:])]:
            a, b = sl
            diff = S[a] - S[b] - tanphi * h
            mv = np.clip(diff * 0.25, 0, None); mv = np.minimum(mv, (S - base)[a])
            S[a] -= mv; S[b] += mv
    return S - base

def sample_grid(grid, x0, y0, h, X, Y):
    ny, nx = grid.shape
    fx = np.clip((X - x0) / h, 0, nx - 1.001); fy = np.clip((Y - y0) / h, 0, ny - 1.001)
    i, j = fx.astype(int), fy.astype(int); u, v = fx - i, fy - j
    return (grid[j, i] * (1 - u) * (1 - v) + grid[j, i + 1] * u * (1 - v) + grid[j + 1, i] * (1 - u) * v + grid[j + 1, i + 1] * u * v)

ax_x = make_axis(FINE[0], FINE[1], FINE[4], WORLD[0], WORLD[1]); ax_y = make_axis(FINE[2], FINE[3], FINE[4], WORLD[2], WORLD[3])
X, Y = np.meshgrid(ax_x, ax_y); T = terrain(X, Y)
inF = (X >= FINE[0]) & (X <= FINE[1]) & (Y >= FINE[2]) & (Y <= FINE[3])
D = sample_grid(gC, WORLD[0], WORLD[2], WORLD[4], X, Y)
xsF = FINE[0] + np.arange(gF.shape[1]) * FINE[4]; ysF = FINE[2] + np.arange(gF.shape[0]) * FINE[4]
XF, YF = np.meshgrid(xsF, ysF)
gF = repose(gF, terrain(XF, YF), FINE[4])
DF = sample_grid(gF, FINE[0], FINE[2], FINE[4], X, Y)
# blend fine/coarse over the outer 0.6 m of the fine rect
wF = np.minimum.reduce([X - FINE[0], FINE[1] - X, Y - FINE[2], FINE[3] - Y]); wF = smoothstep(0.0, 0.6, wF)
D = wF * DF + (1 - wF) * D
me, used = grid_mesh('ground', X, Y, T + D)
me.materials.append(MAT_GROUND)
att = me.attributes.new('snow_depth', 'FLOAT', 'POINT'); att.data.foreach_set('value', D.ravel()[used].astype(np.float32))
for p in me.polygons: p.use_smooth = True
ground = link(bpy.data.objects.new('ground_snow', me), col_snow)
GROUND = dict(ax_x=ax_x, ax_y=ax_y, Z=T + D)
log('ground mesh', len(me.vertices))

# snow caps on bench / lamp / stump / rocks
def deposit_caps(dep, vol):
    k = (dep['kind'] == 1) & (dep['obj'] >= 0) & (dep['obj'] < TREE_START)
    for oi, p in zip(dep['obj'][k], dep['pt'][k]):
        c = caps[oi]
        i = int(round((p[0] - c['x0']) / c['h'])); j = int(round((p[1] - c['y0']) / c['h']))
        if 0 <= i < c['nx'] and 0 <= j < c['ny'] and not np.isnan(c['ztop'][j, i]) and c['ztop'][j, i] - p[2] < 0.03:
            c['cnt'][j, i] += vol
deposit_caps(depF, volF); deposit_caps(depC, volC)
cap_objs = []
for c in caps:
    h = c['h']; valid = (~np.isnan(c['ztop'])) & (c['nz'] > 0.3)
    depth = masked_blur(c['cnt'] / (h * h), valid, 1.5)
    # snow cannot overhang: limit depth by distance to the edge (angle of repose ~45deg)
    depth = np.minimum(depth, dist_to_edge(valid, h) * 1.0 + 0.004)
    zt = np.nan_to_num(c['ztop'], nan=-10)
    ok = valid & (depth > 0.002)
    q = ok[:-1, :-1] & ok[:-1, 1:] & ok[1:, :-1] & ok[1:, 1:]
    Zc = zt + depth
    zz = np.stack([zt[:-1, :-1], zt[:-1, 1:], zt[1:, :-1], zt[1:, 1:]]); q &= (zz.max(0) - zz.min(0)) < 2.5 * h + 0.01
    if q.sum() < 4: continue
    xs = c['x0'] + np.arange(c['nx']) * h; ys = c['y0'] + np.arange(c['ny']) * h
    Xc, Yc = np.meshgrid(xs, ys)
    mc, _ = grid_mesh('cap_' + c['ob'].name, Xc, Yc, Zc, q)
    mc.materials.append(MAT_SNOW)
    for p in mc.polygons: p.use_smooth = True
    oc = link(bpy.data.objects.new('cap_' + c['ob'].name, mc), col_snow)
    sm = oc.modifiers.new('smooth', 'SMOOTH'); sm.factor = 0.5; sm.iterations = 3
    so = oc.modifiers.new('solid', 'SOLIDIFY'); so.thickness = 0.03; so.offset = -1.0
    cap_objs.append(oc)
    log('cap', c['ob'].name, 'max depth %.3f mean %.3f' % (depth[ok].max(), depth[ok].mean()), 'faces', q.sum())

# snow on the fir branches: deposited volume per vertex / area -> 'snow' attribute (shared tree meshes)
acc = {me.name: np.zeros(len(me.polygons)) for me in tree_mesh_list}
ninst = {}
for ob in trees: ninst[ob.data.name] = ninst.get(ob.data.name, 0) + 1
for dep, vol in ((depF, volF), (depC, volC)):
    k = (dep['kind'] == 1) & (dep['obj'] >= TREE_START)
    for oi, p in zip(dep['obj'][k], dep['poly'][k]):
        acc[trees[oi - TREE_START].data.name][p] += vol
for me in tree_mesh_list:
    d = TMESH[me.name]
    area = np.empty(len(me.polygons), np.float32); me.polygons.foreach_get('area', area)
    vs = np.zeros(len(me.vertices)); va = np.zeros(len(me.vertices))
    pid = np.repeat(np.arange(len(me.polygons)), d['lt'])
    np.add.at(vs, d['lv'], acc[me.name][pid] / ninst[me.name]); np.add.at(va, d['lv'], area[pid])
    sc = d['co'][:, 2].max() if False else 1.0
    dep_eq = vs / np.maximum(va, 1e-4)
    # twig cards overlap many times over, so the area-normalised depth is tiny; express it relative to the
    # well-hit part of the crown (90th percentile of hit vertices) -> 1.0 = fully snow covered
    hv = dep_eq[dep_eq > 0]
    ref = np.percentile(hv, 80) if len(hv) > 50 else 1.0
    val = np.clip(dep_eq / ref, 0, 3).astype(np.float32)
    a = me.attributes.new('snow', 'FLOAT', 'POINT'); a.data.foreach_set('value', val)
    log('tree snow', me.name, 'hits', int((acc[me.name] > 0).sum()), 'mean %.3f p90 %.3f' % (val.mean(), np.percentile(val, 90)))
log('interception: fine kinds', np.bincount(depF['kind'], minlength=3), 'tree hits', int(((depF['kind'] == 1) & (depF['obj'] >= TREE_START)).sum()))

# ----------------------------------------------------------------------------------------------------------
# 4. the shot: explicit simulation of individual flakes (gravity, drag towards the local turbulent wind,
#    tumbling flutter), collisions with the snow surface, the caps, objects and alpha-tested branches.
# ----------------------------------------------------------------------------------------------------------
bpy.context.view_layer.update()
cap_extra = []
for oc in cap_objs:
    dg = bpy.context.evaluated_depsgraph_get(); oe = oc.evaluated_get(dg); mtmp = oe.to_mesh()
    v = np.empty(len(mtmp.vertices) * 3, np.float32); mtmp.vertices.foreach_get('co', v); v = v.reshape(-1, 3).astype(np.float64)
    Mw = np.array(oc.matrix_world); v = v @ Mw[:3, :3].T + Mw[:3, 3]
    ls = np.empty(len(mtmp.polygons), np.int32); mtmp.polygons.foreach_get('loop_start', ls)
    lt = np.empty(len(mtmp.polygons), np.int32); mtmp.polygons.foreach_get('loop_total', lt)
    lv = np.empty(len(mtmp.loops), np.int32); mtmp.loops.foreach_get('vertex_index', lv)
    cap_extra.append((v, polys_list(ls, lt, lv))); oe.to_mesh_clear()
bvh2, offs2, V2 = build_bvh(COLL_OBJS, cap_extra)
log('shot BVH built')
# occupancy voxels (0.4 m) of all collision geometry, to only ray-cast flakes that are near something
VOX = 0.4; vmin = V2.min(0) - 1; vdim = np.ceil((V2.max(0) + 1 - vmin) / VOX).astype(int) + 1
occ = np.zeros(vdim, bool); vi = ((V2 - vmin) / VOX).astype(int); occ[vi[:, 0], vi[:, 1], vi[:, 2]] = True
for _ in range(2):
    o2 = occ.copy()
    for ax in range(3):
        for s in (-1, 1): o2 |= np.roll(occ, s, axis=ax)
    occ = o2
def near_geom(P):
    q = ((P - vmin) / VOX).astype(int)
    ok = np.all((q >= 0) & (q < vdim), axis=1)
    r = np.zeros(len(P), bool); qq = q[ok]; r[ok] = occ[qq[:, 0], qq[:, 1], qq[:, 2]]; return r

def ground_z(x, y):
    gx, gy, Z = GROUND['ax_x'], GROUND['ax_y'], GROUND['Z']
    i = np.clip(np.searchsorted(gx, x) - 1, 0, len(gx) - 2); j = np.clip(np.searchsorted(gy, y) - 1, 0, len(gy) - 2)
    u = np.clip((x - gx[i]) / (gx[i + 1] - gx[i]), 0, 1); v = np.clip((y - gy[j]) / (gy[j + 1] - gy[j]), 0, 1)
    return Z[j, i] * (1 - u) * (1 - v) + Z[j, i + 1] * u * (1 - v) + Z[j + 1, i] * (1 - u) * v + Z[j + 1, i + 1] * u * v

# turbulent wind: divergence-free random Fourier modes, frozen turbulence advected by the mean wind
NM = 14
km = rng.normal(size=(NM, 3)); km /= np.linalg.norm(km, axis=1)[:, None]
kmag = 2 * np.pi / rng.uniform(1.5, 14.0, NM); kvec = km * kmag[:, None]
am = np.cross(kvec, rng.normal(size=(NM, 3))); am /= np.linalg.norm(am, axis=1)[:, None]
am *= (TURB * np.sqrt(2.0 / NM)) * (kmag[:, None] / kmag.mean()) ** -0.4
am[:, 2] *= 0.5
phm = rng.uniform(0, 2 * np.pi, NM); omm = rng.uniform(0.1, 0.6, NM)
W3 = np.array([WIND[0], WIND[1], 0.0])
def wind(P, t):
    ph = (P - W3 * t) @ kvec.T + phm - omm * t
    return W3 + np.cos(ph) @ am

# camera frustum test for culling flakes that never get into the picture
def cam_matrices():
    mats = []
    for f in range(1, NF + 1):
        scene.frame_set(f); mats.append(np.array(cam.matrix_world.inverted()))
    return mats
CAM_INV = cam_matrices(); scene.frame_set(1)
tan_h = (cam_d.sensor_width / 2) / cam_d.lens; tan_v = tan_h * 720 / 1280
def in_view(P, Minv, margin=1.15):
    q = P @ Minv[:3, :3].T + Minv[:3, 3]; z = -q[:, 2]
    return (z > 0.1) & (z < 24) & (np.abs(q[:, 0]) < z * tan_h * margin) & (np.abs(q[:, 1]) < z * tan_v * margin)

SUB = 4; DT = 1.0 / (FPS * SUB); PRE = 24
BOX = (-22.0, 12.0, -9.0, 24.0, 0.0, 18.0)
DENS = float(os.environ.get('FLAKE_DENS', 30.0))

def flake_worker(ci, P, Vv, tau, fl_a, fl_w, fl_ph):
    n = len(P); alive = np.ones(n, bool)
    traj = np.zeros((NF, n, 3), np.float32)
    for f in range(-PRE, NF + 1):
        if f >= 1: traj[f - 1] = P
        if f == NF: break
        P_prev = P.copy()
        for s in range(SUB):
            t = (f + s / SUB) / FPS
            a = np.where(alive)[0]
            if len(a) == 0: break
            u = wind(P[a], t)
            ft = fl_w[a] * t + fl_ph[a]
            u[:, 0] += fl_a[a] * np.cos(ft); u[:, 1] += fl_a[a] * np.sin(ft)
            Vv[a] += DT * ((u - Vv[a]) / tau[a, None] + np.array([0, 0, -G]))
            P[a] += DT * Vv[a]
            gz = ground_z(P[a, 0], P[a, 1])
            hit = P[a, 2] <= gz
            if hit.any():
                hh = a[hit]; P[hh, 2] = gz[hit]; alive[hh] = False; Vv[hh] = 0
        # objects / trees / caps: ray-cast this frame's segment for flakes near geometry
        a = np.where(alive)[0]
        cand = a[near_geom(P[a]) | near_geom(P_prev[a])]
        for k in cand:
            seg = P[k] - P_prev[k]; L = float(np.linalg.norm(seg))
            if L < 1e-6: continue
            o = Vector(P_prev[k]); dv = Vector(seg / L); rem = L
            for it in range(20):
                loc, nor, idx, dist = bvh2.ray_cast(o, dv, rem)
                if loc is None: break
                oi = int(np.searchsorted(offs2, idx, side='right') - 1)
                if TREE_START <= oi < NOBJ and not card_opaque(oi - TREE_START, idx - offs2[oi], loc):
                    rem -= dist; o = loc + dv * 1e-3; continue
                if nor.dot(dv) > 0: nor = -nor
                P[k] = np.array(loc + nor * 1.5e-3)
                if nor.z >= 0.3:
                    alive[k] = False; Vv[k] = 0
                else:   # graze off a steep face: remove the normal velocity component
                    vn = Vv[k] @ np.array(nor)
                    if vn < 0: Vv[k] -= vn * np.array(nor)
                break
    return dict(traj=traj, alive=alive)

flake_path = f'{CACHE}/flakes.npy'
if os.path.exists(flake_path):
    traj = np.load(flake_path, mmap_mode='r'); log('flake cache', traj.shape)
else:
    vol = (BOX[1] - BOX[0]) * (BOX[3] - BOX[2]) * (BOX[5] - BOX[4]); n = int(vol * DENS)
    P = np.c_[rng.uniform(BOX[0], BOX[1], n), rng.uniform(BOX[2], BOX[3], n), rng.uniform(BOX[4], BOX[5], n)]
    P = P[P[:, 2] > ground_z(P[:, 0], P[:, 1]) + 0.05]; n = len(P)
    tau = rng.uniform(0.8, 1.4, n) / G                     # terminal fall speed 0.8..1.4 m/s
    Vv = wind(P, -PRE / FPS) + np.c_[np.zeros((n, 2)), -G * tau]
    fl_a = rng.uniform(0.05, 0.3, n); fl_w = rng.uniform(1.5, 6.0, n) * rng.choice([-1, 1], n); fl_ph = rng.uniform(0, 6.283, n)
    log('flakes', n)
    ch = np.array_split(np.arange(n), NPROC)
    res = parallel(lambda i: flake_worker(i, P[ch[i]].copy(), Vv[ch[i]].copy(), tau[ch[i]], fl_a[ch[i]], fl_w[ch[i]], fl_ph[ch[i]]), NPROC)
    traj = np.concatenate([r['traj'] for r in res], axis=1)
    landed = int((~np.concatenate([r['alive'] for r in res])).sum())
    vis = np.zeros(traj.shape[1], bool)
    for f in range(NF): vis |= in_view(traj[f].astype(np.float64), CAM_INV[f])
    traj = np.ascontiguousarray(traj[:, vis]); np.save(flake_path, traj)
    log('flake sim done: total', n, 'landed during shot', landed, 'visible kept', int(vis.sum()))

# bake to a PC2 point cache, drive a vertex-only mesh with the Mesh Cache modifier, instance flake shapes on it
pc2 = OUT + '/flakes.pc2'
nfl = traj.shape[1]
with open(pc2, 'wb') as fh:
    fh.write(b'POINTCACHE2\0'); fh.write(np.array([1, nfl], np.int32).tobytes()); fh.write(np.array([1.0, 1.0], np.float32).tobytes())
    fh.write(np.array([NF], np.int32).tobytes()); fh.write(np.asarray(traj, np.float32).tobytes())
mfl = bpy.data.meshes.new('flake_points'); mfl.vertices.add(nfl); mfl.vertices.foreach_set('co', np.asarray(traj[0], np.float32).ravel())
ofl = link(bpy.data.objects.new('snowflakes', mfl))
mc = ofl.modifiers.new('cache', 'MESH_CACHE'); mc.cache_format = 'PC2'; mc.filepath = pc2
mc.frame_start = 1.0; mc.time_mode = 'FRAME'; mc.play_mode = 'SCENE'; mc.interpolation = 'LINEAR'

flake_mat = bpy.data.materials.new('flake'); flake_mat.use_nodes = True
N = flake_mat.node_tree.nodes; Ls = flake_mat.node_tree.links; N.clear()
dfs = N.new('ShaderNodeBsdfDiffuse'); dfs.inputs['Color'].default_value = (0.9, 0.92, 0.95, 1)
trs = N.new('ShaderNodeBsdfTranslucent'); trs.inputs['Color'].default_value = (0.85, 0.88, 0.92, 1)
mx = N.new('ShaderNodeMixShader'); mx.inputs['Fac'].default_value = 0.45
oo = N.new('ShaderNodeOutputMaterial')
Ls.new(dfs.outputs[0], mx.inputs[1]); Ls.new(trs.outputs[0], mx.inputs[2]); Ls.new(mx.outputs[0], oo.inputs[0])

ng = bpy.data.node_groups.new('flake_shapes', 'GeometryNodeTree')
ng.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
ng.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
N = ng.nodes; Lk = ng.links
gi = N.new('NodeGroupInput'); go = N.new('NodeGroupOutput')
ico = N.new('GeometryNodeMeshIcoSphere'); ico.inputs['Radius'].default_value = 1.0; ico.inputs['Subdivisions'].default_value = 1
iop = N.new('GeometryNodeInstanceOnPoints')
rr = N.new('FunctionNodeRandomValue'); rr.data_type = 'FLOAT_VECTOR'
vin = [s for s in rr.inputs if s.type == 'VECTOR']; vin[0].default_value = (0, 0, 0); vin[1].default_value = (6.283, 6.283, 6.283)
[s for s in rr.inputs if s.name == 'Seed'][0].default_value = 3
rs = N.new('FunctionNodeRandomValue'); rs.data_type = 'FLOAT'
fin = [s for s in rs.inputs if s.type == 'VALUE' and s.name in ('Min', 'Max')]; fin[0].default_value = 0.004; fin[1].default_value = 0.009
[s for s in rs.inputs if s.name == 'Seed'][0].default_value = 7
cxyz = N.new('ShaderNodeCombineXYZ'); mz = N.new('ShaderNodeMath'); mz.operation = 'MULTIPLY'; mz.inputs[1].default_value = 0.35
rsv = [s for s in rs.outputs if s.type == 'VALUE'][0]; rrv = [s for s in rr.outputs if s.type == 'VECTOR'][0]
Lk.new(rsv, cxyz.inputs['X']); Lk.new(rsv, cxyz.inputs['Y']); Lk.new(rsv, mz.inputs[0]); Lk.new(mz.outputs[0], cxyz.inputs['Z'])
Lk.new(gi.outputs[0], iop.inputs['Points']); Lk.new(ico.outputs['Mesh'], iop.inputs['Instance'])
Lk.new(rrv, iop.inputs['Rotation']); Lk.new(cxyz.outputs[0], iop.inputs['Scale'])
real = N.new('GeometryNodeRealizeInstances'); Lk.new(iop.outputs[0], real.inputs[0])
sm = N.new('GeometryNodeSetMaterial'); sm.inputs['Material'].default_value = flake_mat
Lk.new(real.outputs[0], sm.inputs['Geometry']); Lk.new(sm.outputs[0], go.inputs[0])
gm = ofl.modifiers.new('shapes', 'NODES'); gm.node_group = ng
ofl.visible_shadow = True

# ----------------------------------------------------------------------------------------------------------
# 5. render settings + compositor (mist + glow) and save
# ----------------------------------------------------------------------------------------------------------
r = scene.render; c = scene.cycles
scene.render.engine = 'CYCLES'; c.device = 'GPU'
c.samples = 64; c.use_adaptive_sampling = True; c.adaptive_threshold = 0.03
c.use_denoising = True; c.denoiser = 'OPENIMAGEDENOISE'
c.max_bounces = 6; c.diffuse_bounces = 3; c.glossy_bounces = 2; c.transmission_bounces = 4; c.transparent_max_bounces = 24
c.sample_clamp_indirect = 4.0; c.blur_glossy = 1.0
r.use_motion_blur = True; r.motion_blur_shutter = 0.5
r.use_persistent_data = True
r.image_settings.file_format = 'PNG'; r.image_settings.color_mode = 'RGB'
scene.view_settings.view_transform = 'AgX'; scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = 0.6
scene.view_layers[0].use_pass_mist = True
scene.use_nodes = True
N = scene.node_tree.nodes; L = scene.node_tree.links; N.clear()
rl = N.new('CompositorNodeRLayers'); comp = N.new('CompositorNodeComposite')
fog = N.new('CompositorNodeMixRGB'); fog.inputs[2].default_value = (0.020, 0.028, 0.045, 1)
pw = N.new('CompositorNodeMath'); pw.operation = 'MULTIPLY'; pw.inputs[1].default_value = 0.85
L.new(rl.outputs['Mist'], pw.inputs[0]); L.new(pw.outputs[0], fog.inputs[0]); L.new(rl.outputs['Image'], fog.inputs[1])
gl = N.new('CompositorNodeGlare'); gl.glare_type = 'FOG_GLOW'; gl.quality = 'HIGH'
for k, v in (('size', 8), ('threshold', 1.5)):
    try: setattr(gl, k, v)
    except Exception:
        try: gl.inputs[k.capitalize()].default_value = v if k == 'threshold' else 0.5
        except Exception: pass
L.new(fog.outputs[0], gl.inputs[0]); L.new(gl.outputs[0], comp.inputs[0])

for o in list(bpy.data.objects):     # drop appended templates not linked to the scene
    if o.users_collection == () or len(o.users_collection) == 0: bpy.data.objects.remove(o)
bpy.ops.wm.save_as_mainfile(filepath=OUT + '/scene.blend')
log('saved scene.blend')
