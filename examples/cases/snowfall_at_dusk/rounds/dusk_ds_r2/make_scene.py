"""
Snow falling at dusk in a fir forest, by an old street lamp with a bench.
Everything (scene assembly, physical snow simulation, accumulation geometry, render) in one pipeline.

Run:  blender -b -P make_scene.py -- [mode]
      mode = full   (240 frames, 1280x720)
      mode = test   (a handful of frames at low res, written to tmp/test_*.png)
"""
import bpy, bmesh, math, os, sys, time
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = "__ARGUS_ASSETS__/sky"
MODELS = os.path.join(ASSETS, "models")
OUT = os.path.join(HERE, "out")
FRAMES = os.path.join(OUT, "frames")
TMP = os.environ.get("TMPDIR", os.path.join(HERE, "tmp"))
os.makedirs(FRAMES, exist_ok=True)
os.makedirs(TMP, exist_ok=True)

ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
MODE = ARGV[0] if ARGV else "full"
NFRAMES = 240
FPS = 24
RES = (1280, 720)
SAMPLES = int(os.environ.get("SAMPLES", 16 if MODE == "full" else 24))
if MODE == "test":
    TEST_FRAMES = [int(a) for a in ARGV[1:]] if len(ARGV) > 1 else [1, 60, 120, 239]
    RES = (640, 360)

rng = np.random.default_rng(20261123)
t00 = time.time()
def log(*a):
    print("[T %6.1fs]" % (time.time() - t00), *a, flush=True)

# --------------------------------------------------------------------------------------
# scene reset
# --------------------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# --------------------------------------------------------------------------------------
# helper: material from Poly Haven texture set
# --------------------------------------------------------------------------------------
def img(path, noncolor=False):
    i = bpy.data.images.load(path, check_existing=True)
    if noncolor:
        i.colorspace_settings.name = 'Non-Color'
    return i

def snow_material(name, texdir, scale=0.30):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (900, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (600, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-900, 0)
    mp = nt.nodes.new("ShaderNodeMapping"); mp.location = (-700, 0)
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    # second, larger mapping to break the tiling
    mp2 = nt.nodes.new("ShaderNodeMapping"); mp2.location = (-700, -300)
    mp2.inputs["Scale"].default_value = (scale * 0.13, scale * 0.13, scale * 0.13)
    nt.links.new(tc.outputs["Object"], mp2.inputs["Vector"])

    def tex(fname, y, noncolor=False):
        n = nt.nodes.new("ShaderNodeTexImage"); n.location = (-450, y)
        n.image = img(os.path.join(texdir, fname), noncolor)
        return n
    tdiff = tex("snow_02_diff_2k.jpg", 300)
    troug = tex("snow_02_rough_2k.jpg", -100, True)
    tnor = tex("snow_02_nor_gl_2k.exr", -350, True)
    tnor.image.colorspace_settings.name = 'Non-Color'
    tdisp = tex("snow_02_disp_2k.png", -600, True)
    tdiff2 = tex("snow_02_diff_2k.jpg", 550)
    for t in (tdiff, troug, tnor, tdisp):
        nt.links.new(mp.outputs["Vector"], t.inputs["Vector"])
    nt.links.new(mp2.outputs["Vector"], tdiff2.inputs["Vector"])
    # colour: brighten snow, mix big scale variation
    mix = nt.nodes.new("ShaderNodeMixRGB"); mix.location = (-150, 350); mix.blend_type = 'OVERLAY'
    mix.inputs["Fac"].default_value = 0.35
    nt.links.new(tdiff.outputs["Color"], mix.inputs[1])
    nt.links.new(tdiff2.outputs["Color"], mix.inputs[2])
    bright = nt.nodes.new("ShaderNodeMixRGB"); bright.location = (100, 350); bright.blend_type='MIX'
    bright.inputs["Fac"].default_value = 0.35
    bright.inputs[2].default_value = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(mix.outputs["Color"], bright.inputs[1])
    nt.links.new(bright.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(troug.outputs["Color"], bsdf.inputs["Roughness"])
    bsdf.inputs["Roughness"].default_value = 0.62
    # bump: normal map + micro displacement
    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.location = (100, -350)
    nm.inputs["Strength"].default_value = 0.6
    nt.links.new(tnor.outputs["Color"], nm.inputs["Color"])
    bump2 = nt.nodes.new("ShaderNodeBump"); bump2.location = (380, -350)
    bump2.inputs["Strength"].default_value = 0.25
    bump2.inputs["Distance"].default_value = 0.02
    nt.links.new(tdisp.outputs["Color"], bump2.inputs["Height"])
    nt.links.new(nm.outputs["Normal"], bump2.inputs["Normal"])
    nt.links.new(bump2.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Specular IOR Level"].default_value = 0.35
    for n in nt.nodes:
        if n.bl_idname == "ShaderNodeTexImage":
            n.projection = 'BOX'; n.projection_blend = 0.3
    return mat

SNOWTEX = os.path.join(ASSETS, "textures", "snow_02", "textures")
snow_mat = snow_material("snow_ground", SNOWTEX, 0.30)
snow_mat2 = snow_material("snow_fresh", SNOWTEX, 1.10)   # fresh deposits: finer repeat
flake_mat = bpy.data.materials.new("flake")
flake_mat.use_nodes = True
nt = flake_mat.node_tree
b = nt.nodes["Principled BSDF"]
b.inputs["Base Color"].default_value = (0.95, 0.96, 1.0, 1)
b.inputs["Roughness"].default_value = 0.35
b.inputs["Emission Color"].default_value = (0.85, 0.9, 1.0, 1)
b.inputs["Emission Strength"].default_value = 0.22
b.inputs["Subsurface Weight"].default_value = 0.15
b.inputs["Subsurface Radius"].default_value = (0.02, 0.02, 0.02)

# --------------------------------------------------------------------------------------
# append objects from Poly Haven blends
# --------------------------------------------------------------------------------------
def append_obj(blend, name):
    with bpy.data.libraries.load(blend, link=False) as (df, dt):
        dt.objects = [name]
    ob = dt.objects[0]
    if ob is not None:
        scene.collection.objects.link(ob)
    return ob

def load(rel, name):
    p = os.path.join(MODELS, rel)
    return append_obj(p, name)

log("loading models")
SAP = os.path.join(MODELS, "fir_sapling_medium", "fir_sapling_medium_2k.blend")
FIR = os.path.join(MODELS, "fir_tree_01", "fir_tree_01_2k.blend")
LAMP = os.path.join(MODELS, "street_lamp_01", "street_lamp_01_2k.blend")
BENCH = os.path.join(MODELS, "painted_wooden_bench", "painted_wooden_bench_2k.blend")
ROCK = os.path.join(MODELS, "rock_moss_set_01", "rock_moss_set_01_2k.blend")
STUMP = os.path.join(MODELS, "tree_stump_01", "tree_stump_01_2k.blend")

def place(ob, loc, rotz=0.0, scl=1.0, name=None):
    ob.location = loc
    ob.rotation_euler = (0, 0, rotz)
    ob.scale = (scl, scl, scl)
    if name:
        ob.name = name
    return ob

# --- the lamp (hero) ---
lamp = load("street_lamp_01/street_lamp_01_2k.blend", "street_lamp_01")
LAMP_LOC = Vector((-0.55, 0.80, 0.0))
LAMP_ROT = math.radians(168.0)
place(lamp, LAMP_LOC, LAMP_ROT, 1.0, "lamp")

# find the bulb: centroid of the faces that use the bulb material
bulb_center = Vector((0, 0, 0)); n = 0
me = lamp.data
for p in me.polygons:
    m = me.materials[p.material_index]
    if m and "bulb" in m.name:
        bulb_center += p.center; n += 1
if n:
    bulb_center /= n
bulb_world = lamp.matrix_world @ bulb_center
log("bulb at", tuple(round(v, 3) for v in bulb_world))

# make the glass glow
glassmat = bpy.data.materials.get("street_lamp_01_glass")
if glassmat:
    glassmat.use_nodes = True
    nt = glassmat.node_tree
    nt.nodes.clear()
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 0.52, 0.18, 1)
    em.inputs["Strength"].default_value = float(os.environ.get("GLASS_EM", 6.0))
    nt.links.new(em.outputs["Emission"], o.inputs["Surface"])
    gl_em_node = em
bulbmat = bpy.data.materials.get("street_lamp_01_bulb")
if bulbmat:
    bulbmat.use_nodes = True
    nt = bulbmat.node_tree
    nt.nodes.clear()
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 0.72, 0.42, 1)
    em.inputs["Strength"].default_value = float(os.environ.get("BULB_EM", 8.0))
    nt.links.new(em.outputs["Emission"], o.inputs["Surface"])
    bulb_em_node = em

# --- the bench ---
bench = load("painted_wooden_bench/painted_wooden_bench_2k.blend", "painted_wooden_bench")
place(bench, (1.30, 0.95, 0.0), math.radians(98.0), 1.05, "bench")

# --- rocks + stump ---
rock1 = load("rock_moss_set_01/rock_moss_set_01_2k.blend", "rock_moss_set_01_rock03")
place(rock1, (-2.15, 1.65, -0.10), math.radians(35.0), 0.85, "rock_a")
rock2 = load("rock_moss_set_01/rock_moss_set_01_2k.blend", "rock_moss_set_01_rock04")
place(rock2, (-3.05, 3.0, -0.15), math.radians(200.0), 0.6, "rock_b")
rock3 = load("rock_moss_set_01/rock_moss_set_01_2k.blend", "rock_moss_set_01_rock06")
place(rock3, (2.85, 2.55, -0.12), math.radians(130.0), 0.5, "rock_c")
stump = load("tree_stump_01/tree_stump_01_2k.blend", "tree_stump_01")
place(stump, (-2.55, -0.55, 0.0), math.radians(60.0), 0.8, "stump")

collidables = [bench, lamp, rock1, rock2, rock3, stump]

# --- trees -------------------------------------------------------------
# (blend-file object, location, rotz deg, scale)
FIR_VARIANTS = ["fir_tree_01_a_LOD2", "fir_tree_01_b_LOD2", "fir_tree_01_c_LOD2"]
SAP_VARIANTS = ["fir_sapling_medium_a_LOD2", "fir_sapling_medium_b_LOD2", "fir_sapling_medium_c_LOD2"]

tree_layout = [
    # mid distance firs framing the lamp
    ("fir_tree_01_b_LOD2", (-5.6, 6.2), 20, 1.05),
    ("fir_tree_01_a_LOD2", (4.8, 7.0), 145, 1.00),
    ("fir_tree_01_c_LOD2", (-1.2, 10.5), 300, 1.10),
    ("fir_tree_01_b_LOD2", (8.6, 3.4), 75, 0.95),
    ("fir_tree_01_a_LOD2", (-9.4, 2.0), 250, 1.0),
    ("fir_tree_01_c_LOD2", (10.6, 10.0), 15, 1.05),
    ("fir_tree_01_a_LOD2", (-7.5, 13.0), 190, 1.1),
    ("fir_tree_01_b_LOD2", (2.4, 16.0), 95, 1.15),
    ("fir_tree_01_c_LOD2", (-13.5, 8.5), 40, 1.0),
    ("fir_tree_01_a_LOD2", (14.5, 5.0), 310, 1.05),
    ("fir_tree_01_b_LOD2", (-4.5, -5.0), 130, 0.95),   # behind camera-ish, fills the left edge
    ("fir_tree_01_c_LOD2", (7.0, -6.5), 220, 1.0),
    ("fir_tree_01_a_LOD2", (-11.0, -3.0), 55, 1.0),
    ("fir_tree_01_b_LOD2", (12.0, -2.0), 10, 1.0),
    ("fir_tree_01_c_LOD2", (-6.0, 20.0), 160, 1.2),
    ("fir_tree_01_a_LOD2", (9.0, 19.0), 260, 1.2),
    ("fir_tree_01_b_LOD2", (-17.0, 15.0), 80, 1.15),
    ("fir_tree_01_c_LOD2", (18.0, 14.0), 200, 1.15),
    ("fir_tree_01_a_LOD2", (-2.0, 24.0), 30, 1.25),
    ("fir_tree_01_c_LOD2", (20.0, -8.0), 340, 1.1),
    ("fir_tree_01_b_LOD2", (-16.0, -6.0), 120, 1.05),
    ("fir_tree_01_c_LOD2", (-4.9, -2.5), 60, 0.80),
    ("fir_tree_01_a_LOD2", (5.2, -1.8), 215, 0.85),
    ("fir_tree_01_b_LOD2", (3.6, 4.6), 100, 0.78),
    ("fir_tree_01_c_LOD2", (-6.2, 4.4), 330, 0.85),
]
sapling_layout = [
    ("fir_sapling_medium_a_LOD2", (2.9, 3.4), 30, 0.62),
    ("fir_sapling_medium_b_LOD2", (-3.4, 3.9), 200, 0.72),
    ("fir_sapling_medium_c_LOD2", (4.3, -2.9), 90, 0.55),
    ("fir_sapling_medium_a_LOD2", (-4.9, -1.9), 300, 0.6),
    ("fir_sapling_medium_b_LOD2", (6.5, 0.6), 150, 0.75),
    ("fir_sapling_medium_c_LOD2", (-6.8, 5.6), 20, 0.7),
    ("fir_sapling_medium_a_LOD2", (0.9, 6.8), 250, 0.8),
    ("fir_sapling_medium_b_LOD2", (-10.0, -0.5), 65, 0.8),
    ("fir_sapling_medium_c_LOD2", (11.0, 2.0), 175, 0.85),
]
for nm, (x, y), rz, s in tree_layout:
    ob = append_obj(FIR, nm)
    place(ob, (x, y, 0.0), math.radians(rz), s, "fir_" + nm[-6:])
for nm, (x, y), rz, s in sapling_layout:
    ob = append_obj(SAP, nm)
    place(ob, (x, y, 0.0), math.radians(rz), s, "sap_" + nm[-6:])
log("trees placed")

# --------------------------------------------------------------------------------------
# ground: static outer terrain + dynamic accumulation mesh in the middle
# --------------------------------------------------------------------------------------
GX0, GY0, GSPAN, GN = -8.0, -9.0, 16.0, 320      # accumulation grid  (0.05 m cells)
CELL = GSPAN / (GN - 1)
Hfield = np.zeros((GN, GN), dtype=np.float32)   # snow depth on the ground

def terrain_h(x, y):
    """gentle undulation away from the flat clearing, so the horizon is not a ruler"""
    r = np.sqrt(x * x + y * y)
    w = np.clip((r - 8.0) / 7.0, 0.0, 1.0) ** 2
    n = (0.35 * np.sin(0.21 * x + 0.7) * np.cos(0.17 * y - 0.4)
         + 0.22 * np.sin(0.43 * y + 1.1) * np.cos(0.31 * x + 2.0)
         + 0.10 * np.sin(0.9 * x - 0.3) * np.cos(0.8 * y + 0.5))
    return w * n

def build_ground_base():
    n = 260
    xs = np.linspace(-45, 45, n); ys = np.linspace(-45, 60, n)
    X, Y = np.meshgrid(xs, ys, indexing='ij')
    Z = terrain_h(X, Y) - 0.004
    verts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1)
    idx = np.arange(n * n).reshape(n, n)
    f = np.stack([idx[:-1, :-1].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel(), idx[:-1, 1:].ravel()], 1)
    me = bpy.data.meshes.new("ground_base")
    me.from_pydata(verts.tolist(), [], f.tolist())
    me.update()
    ob = bpy.data.objects.new("ground_base", me)
    scene.collection.objects.link(ob)
    ob.data.materials.append(snow_mat)
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob

def build_accum_ground():
    xs = GX0 + np.arange(GN) * CELL
    ys = GY0 + np.arange(GN) * CELL
    X, Y = np.meshgrid(xs, ys, indexing='ij')
    verts = np.stack([X.ravel(), Y.ravel(), np.zeros(GN * GN)], 1)
    idx = np.arange(GN * GN).reshape(GN, GN)
    f = np.stack([idx[:-1, :-1].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel(), idx[:-1, 1:].ravel()], 1)
    me = bpy.data.meshes.new("snow_accum")
    me.from_pydata(verts.tolist(), [], f.tolist())
    me.update()
    ob = bpy.data.objects.new("snow_accum", me)
    scene.collection.objects.link(ob)
    ob.data.materials.append(snow_mat2)
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob, verts

ground_base = build_ground_base()
accum_ground, accum_verts = build_accum_ground()

# --------------------------------------------------------------------------------------
# geometry-nodes instanced flakes
# --------------------------------------------------------------------------------------
def make_flake_object(name, npts, mat):
    me = bpy.data.meshes.new(name)
    me.from_pydata(np.zeros((npts, 3)).tolist(), [], [])
    me.update()
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    # attributes
    at = me.attributes.new("scale", 'FLOAT_VECTOR', 'POINT')
    at.data.foreach_set("vector", np.zeros(npts * 3, dtype=np.float32))
    ng = bpy.data.node_groups.new(name + "_GN", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    nodes, links = ng.nodes, ng.links
    gin = nodes.new('NodeGroupInput'); gin.location = (-600, 0)
    gout = nodes.new('NodeGroupOutput'); gout.location = (600, 0)
    ico = nodes.new('GeometryNodeMeshIcoSphere'); ico.location = (-300, -200)
    ico.inputs['Radius'].default_value = 1.0
    ico.inputs['Subdivisions'].default_value = FLAKE_SUBD
    setm = nodes.new('GeometryNodeSetMaterial'); setm.location = (-100, -200)
    setm.inputs['Material'].default_value = mat
    iop = nodes.new('GeometryNodeInstanceOnPoints'); iop.location = (200, 0)
    na = nodes.new('GeometryNodeInputNamedAttribute'); na.location = (-100, -400)
    na.data_type = 'FLOAT_VECTOR'; na.inputs['Name'].default_value = "scale"
    links.new(gin.outputs['Geometry'], iop.inputs['Points'])
    links.new(ico.outputs['Mesh'], setm.inputs['Geometry'])
    links.new(setm.outputs['Geometry'], iop.inputs['Instance'])
    links.new(na.outputs['Attribute'], iop.inputs['Scale'])
    links.new(iop.outputs['Instances'], gout.inputs['Geometry'])
    mod = ob.modifiers.new("inst", 'NODES')
    mod.node_group = ng
    return ob, me

# --------------------------------------------------------------------------------------
# object snow: a mesh of packed little discs/blobs, built with numpy
# --------------------------------------------------------------------------------------
def icosphere(subdiv=1):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0)
    bm.verts.ensure_lookup_table()
    V = np.array([v.co[:] for v in bm.verts], dtype=np.float64)
    F = np.array([[v.index for v in f.verts] for f in bm.faces], dtype=np.int64)
    bm.free()
    return V, F

ICO_V, ICO_F = icosphere(0)
DAB_MAX = 4500
DAB_VOX = 0.016
DV_OBJ = 1.7e-5                                  # m^3 of snow per flake that lands on an object
dab_index = {}
dab_pos = np.zeros((DAB_MAX, 3))
dab_nrm = np.zeros((DAB_MAX, 3))
dab_vol = np.zeros(DAB_MAX)
dab_r = np.zeros(DAB_MAX)
dab_ndab = 0

def add_dab(p, n):
    global dab_ndab
    key = (int(math.floor(p[0] / DAB_VOX)), int(math.floor(p[1] / DAB_VOX)), int(math.floor(p[2] / DAB_VOX)))
    i = dab_index.get(key, -1)
    if i < 0:
        if dab_ndab >= DAB_MAX:
            return
        i = dab_ndab; dab_ndab += 1
        dab_index[key] = i
        dab_pos[i] = p
        nrm = np.array(n, dtype=np.float64)
        ln = np.linalg.norm(nrm)
        nrm = np.array([0.0, 0.0, 1.0]) if ln < 1e-9 else nrm / ln
        if nrm[2] < 0:
            nrm = -nrm
        dab_nrm[i] = nrm
        dab_vol[i] = 0.0
    dab_vol[i] = min(dab_vol[i] + DV_OBJ, 3.2e-5)
    dab_r[i] = (3.0 * dab_vol[i] / (4.0 * math.pi)) ** (1.0 / 3.0) * 1.25

def build_dab_mesh_obj():
    me = bpy.data.meshes.new("snow_dabs")
    verts = np.zeros((DAB_MAX * len(ICO_V), 3))
    faces = []
    m = len(ICO_V)
    for d in range(DAB_MAX):
        o = d * m
        faces.extend([[o + int(a) for a in f] for f in ICO_F])
    me.from_pydata(verts.tolist(), [], faces)
    me.update()
    ob = bpy.data.objects.new("snow_dabs", me)
    scene.collection.objects.link(ob)
    ob.data.materials.append(snow_mat2)
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob

def update_dab_mesh(ob):
    k = dab_ndab
    m = len(ICO_V)
    world = np.zeros((DAB_MAX, m, 3))
    world[..., 2] = -300.0
    if k > 0:
        P = dab_pos[:k]; N = dab_nrm[:k]; R = dab_r[:k]
        helper = np.where(np.abs(N[:, 2:3]) > 0.9, np.array([[1.0, 0.0, 0.0]]), np.array([[0.0, 0.0, 1.0]]))
        t1 = np.cross(helper, N); t1 /= np.linalg.norm(t1, axis=1, keepdims=True) + 1e-12
        t2 = np.cross(N, t1)
        squash = np.where(N[:, 2] > 0.5, 0.5, 0.8)
        rxy = R * 1.25
        rz = R * squash
        lv = ICO_V[None, :, :]
        world[:k] = (P[:, None, :]
                     + lv[..., 0:1] * (t1 * rxy[:, None])[:, None, :]
                     + lv[..., 1:2] * (t2 * rxy[:, None])[:, None, :]
                     + lv[..., 2:3] * (N * rz[:, None])[:, None, :])
    ob.data.vertices.foreach_set("co", np.ascontiguousarray(world, dtype=np.float32).ravel())
    ob.data.update()

dab_obj = build_dab_mesh_obj()

# --------------------------------------------------------------------------------------
# lights / world
# --------------------------------------------------------------------------------------
world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
wnt = world.node_tree
wnt.nodes.clear()
wo = wnt.nodes.new("ShaderNodeOutputWorld")
bg = wnt.nodes.new("ShaderNodeBackground")
env = wnt.nodes.new("ShaderNodeTexEnvironment")
env.image = img(os.path.join(ASSETS, "hdri", os.environ.get("HDRI", "snowy_forest_2k.hdr")))
mpw = wnt.nodes.new("ShaderNodeMapping")
mpw.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(float(os.environ.get("HDRI_ROT", 115))))
tcw = wnt.nodes.new("ShaderNodeTexCoord")
wnt.links.new(tcw.outputs["Generated"], mpw.inputs["Vector"])
wnt.links.new(mpw.outputs["Vector"], env.inputs["Vector"])
# blue-hour grading: desaturate the winter-evening HDRI (~0.4) and tint it cool
hs = wnt.nodes.new("ShaderNodeHueSaturation")
hs.location = (-500, 0)
hs.inputs["Saturation"].default_value = 0.4
hs.inputs["Value"].default_value = 1.0
tint = wnt.nodes.new("ShaderNodeMixRGB")
tint.location = (-260, 0)
tint.blend_type = 'MULTIPLY'
tint.inputs["Fac"].default_value = 1.0
tint.inputs["Color2"].default_value = (0.55, 0.68, 1.0, 1.0)
wnt.links.new(env.outputs["Color"], hs.inputs["Color"])
wnt.links.new(hs.outputs["Color"], tint.inputs["Color1"])
wnt.links.new(tint.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = float(os.environ.get("WORLD_STR", 1.15))
wnt.links.new(bg.outputs["Background"], wo.inputs["Surface"])

# --------------------------------------------------------------------------------------
# atmospheric fog: one big homogeneous volume box around camera -> forest corridor
# --------------------------------------------------------------------------------------
FOG_DENS = float(os.environ.get("FOG_DENS", 0.013))
fog_mesh = bpy.data.meshes.new("fog_volume")
bm_f = bmesh.new()
bmesh.ops.create_cube(bm_f, size=1.0)
bmesh.ops.scale(bm_f, vec=(150.0, 150.0, 30.0), verts=bm_f.verts)
bm_f.to_mesh(fog_mesh)
bm_f.free()
fog_mesh.name = "fog_volume"
fog_obj = bpy.data.objects.new("fog_volume", fog_mesh)
fog_obj.location = (0.0, 8.0, 12.5)          # z from -2.5 to 27.5 m
scene.collection.objects.link(fog_obj)
fog_obj.visible_shadow = False
fog_mat = bpy.data.materials.new("fog_volume")
fog_mat.use_nodes = True
fnt = fog_mat.node_tree
fnt.nodes.clear()
fo = fnt.nodes.new("ShaderNodeOutputMaterial")
pv = fnt.nodes.new("ShaderNodeVolumePrincipled")
pv.inputs["Color"].default_value = (0.86, 0.92, 1.0, 1.0)
pv.inputs["Density"].default_value = FOG_DENS
pv.inputs["Anisotropy"].default_value = 0.55
pv.inputs["Absorption Color"].default_value = (0.90, 0.94, 1.0, 1.0)
fnt.links.new(pv.outputs["Volume"], fo.inputs["Volume"])
fog_mesh.materials.append(fog_mat)
log("fog volume: density %.3f" % FOG_DENS)

lamp_light = bpy.data.lights.new("lamp_light", 'POINT')
lamp_light.energy = float(os.environ.get("LAMP_W", 140.0))
lamp_light.color = (1.0, 0.435, 0.150)      # ~2700 K blackbody, warm amber
lamp_light.shadow_soft_size = 0.075
lamp_obj = bpy.data.objects.new("lamp_light", lamp_light)
scene.collection.objects.link(lamp_obj)
lamp_obj.location = bulb_world + Vector((0, 0, -0.02))

# the lantern reflector: warm downward cone that lays an amber pool on the snow around
# the bench / boulders without warming the whole clearing
spot = bpy.data.lights.new("lamp_pool", 'SPOT')
spot.energy = float(os.environ.get("SPOT_W", 640.0))
spot.color = (1.0, 0.435, 0.150)
spot.spot_size = math.radians(62.0)
spot.spot_blend = float(os.environ.get("SPOT_BLEND", 0.95))
spot.shadow_soft_size = 0.06
spot_obj = bpy.data.objects.new("lamp_pool", spot)
scene.collection.objects.link(spot_obj)
spot_obj.location = bulb_world + Vector((0, 0, -0.10))
spot_obj.rotation_euler = (0.0, 0.0, 0.0)          # -Z of the lamp = straight down

# a soft cool fill from the sky so the trees are not pure black
fill = bpy.data.lights.new("fill", 'AREA')
fill.energy = 3.0
fill.size = 7.0
fill.color = (0.62, 0.72, 1.0)
fill_obj = bpy.data.objects.new("fill", fill)
scene.collection.objects.link(fill_obj)
fill_obj.location = (0.0, -12.0, 9.0)
fill_obj.rotation_euler = (math.radians(52), 0, 0)

# --------------------------------------------------------------------------------------
# camera
# --------------------------------------------------------------------------------------
cam_data = bpy.data.cameras.new("cam")
cam_data.lens = 32.0
cam_data.sensor_width = 36.0
cam_data.dof.use_dof = True
cam_data.dof.aperture_fstop = 2.2
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam

CAM_FROM = Vector((0.60, -8.30, 1.98))
CAM_TO = Vector((0.42, -5.55, 1.82))
TGT_FROM = Vector((-0.10, 0.80, 1.72))
TGT_TO = Vector((-0.05, 0.82, 1.80))

def smoothstep(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)

def set_camera(frame_i):     # frame_i in 0..NFRAMES-1
    u = smoothstep(frame_i / (NFRAMES - 1.0))
    cam.location = CAM_FROM.lerp(CAM_TO, u)
    tgt = TGT_FROM.lerp(TGT_TO, u)
    d = tgt - cam.location
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    cam_data.dof.focus_distance = d.length

set_camera(0)

# --------------------------------------------------------------------------------------
# physics set-up
# --------------------------------------------------------------------------------------
N_FLAKES = int(os.environ.get("SNOW_FLAKES", 24000))
FLAKE_SUBD = int(os.environ.get("FLAKE_SUBD", 1))
SZ_LO, SZ_HI = 0.0055, 0.017
SPAWN = np.array([-11.0, -13.0, -0.2])       # x0,y0 (z0 = ground)
SPAWN_SIZE = np.array([22.0, 21.0, 11.0])
DT = 1.0 / FPS / 2.0                          # 2 substeps per frame
GRAV = np.array([0.0, 0.0, -9.81])
DRAG = 5.2                                    # 1/s -> terminal speed ~1.9 m/s
WIND_BASE = np.array([0.55, 0.12, 0.0])
DEPOSIT = 1.15e-4                              # m^3 of snow per landed flake (snowfall-density scaling)

rng = np.random.default_rng(7)
pos = np.zeros((N_FLAKES, 3))
vel = np.zeros((N_FLAKES, 3))
rad = rng.uniform(SZ_LO, SZ_HI, N_FLAKES)
landed_total = np.zeros(N_FLAKES)
n_landed = 0

def spawn_random(idx):
    n = len(idx)
    pos[idx, 0] = SPAWN[0] + rng.random(n) * SPAWN_SIZE[0]
    pos[idx, 1] = SPAWN[1] + rng.random(n) * SPAWN_SIZE[1]
    pos[idx, 2] = SPAWN[2] + rng.random(n) * SPAWN_SIZE[2]
    vel[idx, 0] = rng.normal(0, 0.15, n)
    vel[idx, 1] = rng.normal(0, 0.15, n)
    vel[idx, 2] = -rng.uniform(0.4, 1.9, n)

spawn_random(np.arange(N_FLAKES))

# turbulent wind: a handful of smooth Fourier modes, divergence-free-ish
NM = 5
kmag = rng.uniform(0.22, 0.95, NM)
kdir = rng.normal(size=(NM, 2)); kdir /= np.linalg.norm(kdir, axis=1, keepdims=True)
kvec = kdir * kmag[:, None]
kamp = rng.uniform(0.10, 0.32, NM)
komega = rng.uniform(0.35, 1.1, NM) * rng.choice([-1, 1], NM)
kphase = rng.uniform(0, 2 * np.pi, (NM, 2))

def wind_field(x, t):
    """x: (n,3) -> (n,3) wind velocity"""
    n = x.shape[0]
    w = np.empty((n, 3))
    w[:, 0] = WIND_BASE[0]; w[:, 1] = WIND_BASE[1]; w[:, 2] = 0.0
    for m in range(NM):
        ph = (x[:, 0] * kvec[m, 0] + x[:, 1] * kvec[m, 1] + t * komega[m])
        w[:, 0] += kamp[m] * np.sin(ph + kphase[m, 0])
        w[:, 1] += kamp[m] * np.cos(ph * 1.13 + kphase[m, 1])
        w[:, 2] += 0.35 * kamp[m] * np.sin(ph * 0.7 + kphase[m, 1])
    return w

# object collision BVH (static objects only)
def build_bvh(objs):
    deps = bpy.context.evaluated_depsgraph_get()
    verts = []; faces = []; off = 0
    for ob in objs:
        ev = ob.evaluated_get(deps)
        me = ev.to_mesh()
        mw = ob.matrix_world
        v = np.array([(mw @ vv.co)[:] for vv in me.vertices], dtype=np.float64)
        verts.append(v)
        for p in me.polygons:
            vs = list(p.vertices)
            for k in range(1, len(vs) - 1):
                faces.append([vs[0] + off, vs[k] + off, vs[k + 1] + off])
        off += len(v)
        ev.to_mesh_clear()
    V = np.concatenate(verts)
    return BVHTree.FromPolygons(V.tolist(), faces, all_triangles=True), V

log("building collision bvh")
bvh, CV = build_bvh(collidables)
CZ_LO = CV.min(0) - 0.05; CZ_HI = CV.max(0) + 0.05
log("collidable bbox", np.round(CZ_LO, 2), np.round(CZ_HI, 2))

# --------------------------------------------------------------------------------------
# one physics step
# --------------------------------------------------------------------------------------
KER_R = 2
_kx, _ky = np.meshgrid(np.arange(-KER_R, KER_R + 1), np.arange(-KER_R, KER_R + 1), indexing='ij')
_KR = np.exp(-(_kx ** 2 + _ky ** 2) / (2 * 1.25 ** 2))
_KR /= _KR.sum()                      # volume conserving kernel

def deposit_ground(hit):
    """hit: (k,3) landing points -> spread the flake's snow volume on the height field"""
    ix = np.clip(np.rint((hit[:, 0] - GX0) / CELL).astype(np.int32), 0, GN - 1)
    iy = np.clip(np.rint((hit[:, 1] - GY0) / CELL).astype(np.int32), 0, GN - 1)
    cell_area = CELL * CELL
    dz = DEPOSIT / cell_area
    for a in range(-KER_R, KER_R + 1):
        for b in range(-KER_R, KER_R + 1):
            w = _KR[a + KER_R, b + KER_R]
            if w < 1e-4:
                continue
            np.add.at(Hfield, (np.clip(ix + a, 0, GN - 1), np.clip(iy + b, 0, GN - 1)), dz * w)

def rel_ground(hit):
    for j in range(len(hit)):
        p = hit[j]
        h = Hfield[min(max(int((p[0] - GX0) / CELL), 0), GN - 1),
                   min(max(int((p[1] - GY0) / CELL), 0), GN - 1)]
        hit[j, 2] = h

def sim_step(t, frame_i):
    global pos, vel, n_landed
    for sub in range(2):
        prev = pos.copy()
        w = wind_field(pos, t)
        vel += (GRAV[None, :] + DRAG * (w - vel)) * DT
        pos += vel * DT

        # --- ground / accumulated snow collision --------------------------------
        ix = np.clip(((pos[:, 0] - GX0) / CELL).astype(np.int32), 0, GN - 1)
        iy = np.clip(((pos[:, 1] - GY0) / CELL).astype(np.int32), 0, GN - 1)
        in_region = ((pos[:, 0] > GX0) & (pos[:, 0] < GX0 + GSPAN) &
                     (pos[:, 1] > GY0) & (pos[:, 1] < GY0 + GSPAN))
        hsurf = Hfield[ix, iy]
        on_terrain = terrain_h(pos[:, 0], pos[:, 1])
        hitmask = in_region & (pos[:, 2] <= hsurf + on_terrain)
        if hitmask.any():
            idx = np.where(hitmask)[0]
            pts = pos[idx].copy()
            pts[:, 2] = (hsurf + on_terrain)[idx]
            deposit_ground(pts)
            n_landed += len(idx)
            spawn_random(idx)

        # --- object collision (BVH ray cast along the step) ----------------------
        inbox = ((pos[:, 0] > CZ_LO[0]) & (pos[:, 0] < CZ_HI[0]) &
                 (pos[:, 1] > CZ_LO[1]) & (pos[:, 1] < CZ_HI[1]) &
                 (pos[:, 2] < CZ_HI[2]) & (pos[:, 2] > CZ_LO[2] - 0.5))
        cand = np.where(inbox)[0]
        hitlist = []
        for i in cand:
            o = Vector(prev[i]); d = Vector(pos[i]) - o
            dist = d.length
            if dist < 1e-7:
                continue
            res = bvh.ray_cast(o, d / dist, dist)
            if res[0] is not None:
                hitlist.append((i, res[0], res[1]))
        if hitlist:
            for i, hp, hn in hitlist:
                add_dab((hp[0], hp[1], hp[2]), (hn[0], hn[1], hn[2]))
            ids = np.array([h[0] for h in hitlist])
            n_landed += len(ids)
            spawn_random(ids)
        # --- safety: flakes that fell out of the world ---------------------------
        low = np.where(pos[:, 2] < -1.0)[0]
        if len(low):
            spawn_random(low)

# --------------------------------------------------------------------------------------
# render settings
# --------------------------------------------------------------------------------------
scene.render.engine = 'CYCLES'
try:
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'OPTIX'
    prefs.get_devices()
    for d in prefs.devices:
        d.use = (d.type == 'OPTIX')
    scene.cycles.device = 'GPU'
    log("devices:", [(d.name, d.type, d.use) for d in prefs.devices])
except Exception as e:
    log("GPU setup failed", e)
scene.cycles.samples = SAMPLES
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = float(os.environ.get("ADAPT", 0.08))
scene.cycles.use_denoising = True
try:
    scene.cycles.denoiser = 'OPTIX'
except Exception:
    scene.cycles.denoiser = 'OPENIMAGEDENOISE'
scene.cycles.max_bounces = 3
scene.cycles.volume_bounces = 1
scene.cycles.volume_step_rate = 4.0
scene.cycles.volume_preview_step_rate = 4.0
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 2
scene.cycles.transmission_bounces = 1
scene.cycles.transparent_max_bounces = int(os.environ.get('TRANS_BOUNCES', 8))
scene.cycles.caustics_reflective = False
scene.cycles.caustics_refractive = False
scene.cycles.use_fast_gi = False
scene.cycles.sample_clamp_indirect = 3.0
scene.render.resolution_x, scene.render.resolution_y = RES
scene.render.resolution_percentage = 100
scene.render.fps = FPS
scene.render.film_transparent = False
scene.render.use_persistent_data = True
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGB'
scene.render.image_settings.compression = 25
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = float(os.environ.get('EXPOSURE', -1.26))

scene.use_nodes = True
cnt = scene.node_tree
cnt.nodes.clear()
rl = cnt.nodes.new("CompositorNodeRLayers")
glare = cnt.nodes.new("CompositorNodeGlare")
glare.glare_type = 'FOG_GLOW'
glare.quality = 'MEDIUM'
glare.threshold = 0.9
glare.size = 9
glare.mix = -0.62
comp = cnt.nodes.new("CompositorNodeComposite")
cnt.links.new(rl.outputs["Image"], glare.inputs["Image"])
cnt.links.new(glare.outputs["Image"], comp.inputs["Image"])

flake_obj, flake_me = make_flake_object("flakes", N_FLAKES, flake_mat)
flake_scale_attr = flake_me.attributes["scale"]

def update_flakes():
    flake_me.vertices.foreach_set("co", np.ascontiguousarray(pos, dtype=np.float32).ravel())
    s = np.repeat(rad[:, None], 3, axis=1).astype(np.float32)
    s[:, 2] *= 0.85
    flake_scale_attr.data.foreach_set("vector", s.ravel())
    flake_me.update()

def update_ground():
    xs = GX0 + np.arange(GN) * CELL
    ys = GY0 + np.arange(GN) * CELL
    X, Y = np.meshgrid(xs, ys, indexing='ij')
    Z = Hfield + terrain_h(X, Y)
    v = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1)
    accum_ground.data.vertices.foreach_set("co", np.ascontiguousarray(v, dtype=np.float32).ravel())
    accum_ground.data.update()

# --------------------------------------------------------------------------------------
# main loop: simulate + render
# --------------------------------------------------------------------------------------
if MODE == "look":
    update_flakes(); update_ground(); update_dab_mesh(dab_obj); set_camera(0)
    scene.render.resolution_x, scene.render.resolution_y = (640, 360)
    scene.cycles.samples = 12
    COMBOS = [
        (1.35, -1.26, 0.0, 0.011, 1050.0, 55.0, 0.8, 5.0, 8.0),
        (1.35, -1.26, 0.0, 0.011, 1050.0, 55.0, 0.8, 8.0, 10.0),
        (1.35, -1.26, 0.0, 0.011, 1050.0, 55.0, 0.8, 3.0, 6.0),
        (1.35, -1.26, 0.0, 0.011, 1300.0, 55.0, 0.8, 6.0, 8.0),
        (1.35, -1.26, 0.0, 0.013, 1050.0, 55.0, 0.8, 6.0, 8.0),
    ]
    for i, (ws, ex, lw, fd, sp, ssz, sbl, gem, bem) in enumerate(COMBOS):
        bg.inputs["Strength"].default_value = ws
        pv.inputs["Density"].default_value = fd
        lamp_light.energy = lw
        spot.energy = sp
        spot.spot_size = math.radians(ssz)
        spot.spot_blend = sbl
        gl_em_node.inputs["Strength"].default_value = gem
        bulb_em_node.inputs["Strength"].default_value = bem
        scene.view_settings.exposure = ex
        scene.render.filepath = os.path.join(TMP, "look_%02d.png" % i)
        tw = time.time()
        bpy.ops.render.render(write_still=True)
        log("LOOK %02d ws=%.2f ex=%.2f lw=%.0f fd=%.3f sp=%.0f sz=%.0f bl=%.2f : %.1fs" % (i, ws, ex, lw, fd, sp, ssz, sbl, time.time() - tw))
    log("look done")
    sys.exit(0)

if MODE == "bench":
    update_flakes(); update_ground(); update_dab_mesh(dab_obj); set_camera(0)
    scene.render.resolution_x, scene.render.resolution_y = (1280, 720)
    def render_cfg(tag):
        scene.render.filepath = os.path.join(TMP, "bench_%s.png" % tag)
        tw = time.time()
        bpy.ops.render.render(write_still=True)
        log("BENCH %s: %.1fs" % (tag, time.time() - tw))
    render_cfg("warm")
    update_flakes()
    render_cfg("f1_720")
    sim_step(0.0, 0)
    update_flakes(); set_camera(60)
    render_cfg("f61_720")
    log("bench done")
    sys.exit(0)

log("start loop  N_FLAKES=%d  samples=%d  res=%s" % (N_FLAKES, SAMPLES, RES))
frames_todo = TEST_FRAMES if MODE == "test" else list(range(1, NFRAMES + 1))
one_shot = (MODE == "full" and (not os.path.exists(os.path.join(OUT, "scene.blend"))))
sim_time = 0.0
for fi in range(1, NFRAMES + 1):
    t = (fi - 1) / FPS
    tw = time.time()
    sim_step(t, fi - 1)
    sim_time += time.time() - tw
    if fi not in frames_todo:
        continue
    update_flakes()
    update_ground()
    update_dab_mesh(dab_obj)
    set_camera(fi - 1)
    if MODE == "test":
        scene.render.resolution_x, scene.render.resolution_y = RES
        path = os.path.join(TMP, "test_%04d.png" % fi)
    else:
        path = os.path.join(FRAMES, "%04d.png" % fi)
        if os.path.exists(path):
            continue
    scene.render.filepath = path
    tw = time.time()
    bpy.ops.render.render(write_still=True)
    log("frame %d rendered in %.1fs  (dabs=%d landed=%d maxH=%.4f)" %
        (fi, time.time() - tw, dab_ndab, n_landed, Hfield.max()))
    if MODE == "full" and fi == 1:
        # save the scene with the simulated state of frame 1
        update_dab_mesh(dab_obj)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "scene.blend"))
        log("saved scene.blend")
log("done. sim time %.1fs" % sim_time)
