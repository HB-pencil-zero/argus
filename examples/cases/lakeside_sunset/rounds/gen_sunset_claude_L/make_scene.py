"""Sunset over a lake on a windy evening -- whole pipeline.

Usage (server):
  blender -b -P make_scene.py -- build            # builds the scene, saves out/scene.blend
  blender -b out/scene.blend -P make_scene.py -- render START END STEP [SAMPLES] [SCALE%] [OUTDIR]
  python make_scene.py video                       # ffmpeg -> out/video.mp4 (plain python, no blender)

One wind vector drives everything that moves:
  * WIND_DIR / WIND_SPEED (10 m above the lake) -> Ocean modifier (JONSWAP spectrum, wind speed, fetch,
    wave direction = wind direction), time = frame/fps. The lake surface is real displaced geometry.
  * the same wind direction (with the boundary-layer speed at grass height) -> a gust field advected with the
    wind (noise at (p - U t)) bends every grass vertex (Geometry Nodes, bend ~ h^2, length kept).
  * the wind aloft (stronger, same direction) advects the 3-D cloud density field (Principled Volume).
"""
import sys, os, math

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
ASSETS = "__ARGUS_ASSETS__/sky"
FPS = 24
NFRAMES = 240

# ---------------------------------------------------------------- wind / sun parameters
WIND_DIR_DEG = 12.0          # direction the wind blows TOWARD, degrees from +X toward +Y (left -> right, a bit away)
WIND_SPEED = 9.0             # m/s at 10 m (windy evening)
WIND_GRASS = 5.5             # m/s near the ground (log profile)
WIND_CLOUDS = 24.0           # m/s at ~1.2 km
SUN_ELEV = 3.2               # deg
SUN_AZ = -7.0                # deg, Nishita convention: 0 = +Y, positive toward +X(?) -- checked in test render

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
MODE = argv[0] if argv else "build"


def video():
    import subprocess
    cmd = ["ffmpeg", "-y", "-framerate", str(FPS), "-i", os.path.join(OUT, "frames", "%04d.png"),
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", "-preset", "slow",
           os.path.join(OUT, "video.mp4")]
    print(" ".join(cmd))
    subprocess.check_call(cmd)


if MODE == "video":
    video()
    sys.exit(0)

import bpy
import numpy as np
from mathutils import Vector, Euler

wd = math.radians(WIND_DIR_DEG)
WIND = Vector((math.cos(wd), math.sin(wd), 0.0))


# ======================================================================== helpers
def new_mesh_obj(name, verts, faces, coll=None):
    me = bpy.data.meshes.new(name)
    verts = np.asarray(verts, dtype=np.float32)
    faces = np.asarray(faces, dtype=np.int32)
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.ravel())
    me.loops.add(faces.size)
    me.loops.foreach_set("vertex_index", faces.ravel())
    me.polygons.add(len(faces))
    me.polygons.foreach_set("loop_start", np.arange(0, faces.size, 4, dtype=np.int32))
    me.update(calc_edges=True)
    me.validate()
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    return ob


def grid_faces(nu, nv):
    i = np.arange(nu - 1)[:, None]
    j = np.arange(nv - 1)[None, :]
    a = i * nv + j
    return np.stack([a, a + nv, a + nv + 1, a + 1], -1).reshape(-1, 4)


def fbm2(x, y, seed=0, octaves=5):
    rng = np.random.default_rng(seed)
    out = np.zeros_like(x)
    amp, fr = 1.0, 1.0
    for _ in range(octaves):
        ph = rng.uniform(0, 6.28, 4)
        ang = rng.uniform(0, 3.14)
        u = x * math.cos(ang) - y * math.sin(ang)
        v = x * math.sin(ang) + y * math.cos(ang)
        out += amp * (np.sin(u * fr + ph[0]) * np.sin(v * fr * 1.3 + ph[1]) +
                      0.5 * np.sin((u + v) * fr * 0.7 + ph[2]))
        amp *= 0.5
        fr *= 2.03
    return out


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


class NB:
    """tiny node-building helper"""
    def __init__(self, tree):
        self.t = tree
        self.n = tree.nodes
        self.l = tree.links

    def new(self, typ, **kw):
        nd = self.n.new(typ)
        for k, v in kw.items():
            if k.startswith("i_"):
                key = k[2:]
                key = int(key) if key.isdigit() else key.replace("__", " ")
                nd.inputs[key].default_value = v
            else:
                setattr(nd, k, v)
        return nd

    def link(self, a, b):
        self.l.new(a, b)

    def math(self, op, a, b=None, clamp=False):
        nd = self.n.new("ShaderNodeMath")
        nd.operation = op
        nd.use_clamp = clamp
        for idx, v in ((0, a), (1, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                nd.inputs[idx].default_value = v
            else:
                self.l.new(v, nd.inputs[idx])
        return nd.outputs[0]

    def vmath(self, op, a, b=None, scale=None):
        nd = self.n.new("ShaderNodeVectorMath")
        nd.operation = op
        for idx, v in ((0, a), (1, b)):
            if v is None:
                continue
            if isinstance(v, (tuple, list, Vector)):
                nd.inputs[idx].default_value = tuple(v)
            else:
                self.l.new(v, nd.inputs[idx])
        if scale is not None:
            if isinstance(scale, (int, float)):
                nd.inputs[3].default_value = scale
            else:
                self.l.new(scale, nd.inputs[3])
        return nd.outputs[1] if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else nd.outputs[0]


def append_objects(blend, names):
    with bpy.data.libraries.load(blend, link=False) as (a, b):
        b.objects = [n for n in a.objects if n in names]
    return [o for o in b.objects if o is not None]


# ======================================================================== build
def build():
    # clean
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, NFRAMES
    sc.render.fps = FPS
    sc.render.resolution_x, sc.render.resolution_y = 1280, 720
    sc.render.resolution_percentage = 100

    # ------------------------------------------------------------------ world: Nishita sky
    sun_e, sun_a = math.radians(SUN_ELEV), math.radians(SUN_AZ)
    w = bpy.data.worlds.new("sunset_sky")
    sc.world = w
    w.use_nodes = True
    nb = NB(w.node_tree)
    bg = w.node_tree.nodes["Background"]
    out = w.node_tree.nodes["World Output"]

    def sky(disc):
        s = nb.new("ShaderNodeTexSky", sky_type="NISHITA", sun_elevation=sun_e, sun_rotation=sun_a,
                   altitude=50.0, air_density=1.6, dust_density=2.0, ozone_density=1.0,
                   sun_disc=disc, sun_size=math.radians(0.545), sun_intensity=0.35)
        return s
    s_cam, s_light = sky(True), sky(False)
    lp = nb.new("ShaderNodeLightPath")
    mix = nb.new("ShaderNodeMixRGB", blend_type="MIX")
    nb.link(lp.outputs["Is Camera Ray"], mix.inputs[0])
    nb.link(s_light.outputs[0], mix.inputs[1])
    nb.link(s_cam.outputs[0], mix.inputs[2])
    nb.link(mix.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = 1.0

    # sun direction vector (Nishita: azimuth from +Y, positive toward +X -- verified by glitter alignment)
    sun_dir = Vector((math.sin(sun_a) * math.cos(sun_e), math.cos(sun_a) * math.cos(sun_e), math.sin(sun_e)))

    # Sun lamp = the real sun (lights scene, makes the glitter path on the waves)
    ld = bpy.data.lights.new("Sun", "SUN")
    ld.energy = 4.0
    ld.color = (1.0, 0.50, 0.22)
    ld.angle = math.radians(0.545)
    sun = bpy.data.objects.new("Sun", ld)
    sc.collection.objects.link(sun)
    sun.rotation_euler = (-sun_dir).to_track_quat("-Z", "Y").to_euler()

    # ------------------------------------------------------------------ camera
    camd = bpy.data.cameras.new("cam")
    camd.lens = 35
    camd.sensor_width = 36
    camd.clip_start = 0.05
    camd.clip_end = 40000
    cam = bpy.data.objects.new("cam", camd)
    sc.collection.objects.link(cam)
    cam.location = (0.0, 0.0, 1.75)
    cam.rotation_euler = (math.radians(90 - 2.0), 0, 0)
    sc.camera = cam

    # ------------------------------------------------------------------ lake: polar mesh + Ocean modifier
    ang = np.radians(np.linspace(-36, 36, 760))
    rad = np.concatenate([[0.3], 0.3 * 1.007 ** np.arange(1, 3000)])
    rad = rad[rad < 9000]
    A, R = np.meshgrid(ang, rad, indexing="ij")
    X = R * np.sin(A)
    Y = R * np.cos(A)
    verts = np.stack([X, Y, np.zeros_like(X)], -1).reshape(-1, 3)
    faces = grid_faces(len(ang), len(rad))
    water = new_mesh_obj("lake", verts, faces)
    for p in water.data.polygons:
        p.use_smooth = True
    # GN 1: remember the flat rest position (before the ocean displacement)
    gr = bpy.data.node_groups.new("store_rest", "GeometryNodeTree")
    gr.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    gr.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    g = NB(gr)
    gi, go = g.new("NodeGroupInput"), g.new("NodeGroupOutput")
    st = g.new("GeometryNodeStoreNamedAttribute", data_type="FLOAT_VECTOR", domain="POINT")
    st.inputs["Name"].default_value = "rest"
    g.link(gi.outputs[0], st.inputs[0])
    g.link(g.new("GeometryNodeInputPosition").outputs[0], st.inputs["Value"])
    g.link(st.outputs[0], go.inputs[0])
    water.modifiers.new("store_rest", "NODES").node_group = gr
    oc = water.modifiers.new("wind_waves", "OCEAN")
    oc.geometry_mode = "DISPLACE"
    oc.spectrum = "JONSWAP"
    oc.resolution = 12
    oc.viewport_resolution = 6
    oc.spatial_size = 60
    oc.wind_velocity = WIND_SPEED
    oc.fetch_jonswap = 4.0
    oc.sharpen_peak_jonswap = 0.0
    oc.wave_direction = wd
    oc.wave_alignment = 0.6
    oc.wave_scale = 0.15
    oc.wave_scale_min = 0.01
    oc.choppiness = 0.5
    oc.damping = 0.5
    oc.depth = 30
    oc.random_seed = 7
    oc.use_normals = False
    fc = oc.driver_add("time")
    fc.driver.expression = "frame/%d" % FPS
    # GN 2: fade the geometric waves out where the mesh gets too coarse to carry them (> ~60 m);
    # farther out the same wind roughens the surface only at micro scale (material roughness grows).
    gf = bpy.data.node_groups.new("fade_far_waves", "GeometryNodeTree")
    gf.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    gf.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    g = NB(gf)
    gi, go = g.new("NodeGroupInput"), g.new("NodeGroupOutput")
    ra = g.new("GeometryNodeInputNamedAttribute", data_type="FLOAT_VECTOR")
    ra.inputs["Name"].default_value = "rest"
    pos = g.new("GeometryNodeInputPosition")
    r = g.vmath("LENGTH", ra.outputs["Attribute"])
    fade = g.math("SUBTRACT", 1.0, g.math("DIVIDE", g.math("SUBTRACT", r, 45.0), 120.0), clamp=True)
    disp = g.vmath("SUBTRACT", pos.outputs[0], ra.outputs["Attribute"])
    newp = g.vmath("ADD", ra.outputs["Attribute"], g.vmath("SCALE", disp, None, scale=fade))
    sp = g.new("GeometryNodeSetPosition")
    g.link(gi.outputs[0], sp.inputs[0])
    g.link(newp, sp.inputs["Position"])
    g.link(sp.outputs[0], go.inputs[0])
    water.modifiers.new("fade_far_waves", "NODES").node_group = gf
    wm = bpy.data.materials.new("lake_water")
    wm.use_nodes = True
    p = wm.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.006, 0.009, 0.010, 1)
    wn = NB(wm.node_tree)
    camd_ = wn.new("ShaderNodeCameraData")
    rgh = wn.new("ShaderNodeMapRange", clamp=True)
    rgh.inputs[1].default_value = 30.0
    rgh.inputs[2].default_value = 800.0
    rgh.inputs[3].default_value = 0.012
    rgh.inputs[4].default_value = 0.10
    wn.link(camd_.outputs["View Z Depth"], rgh.inputs[0])
    wn.link(rgh.outputs[0], p.inputs["Roughness"])
    p.inputs["IOR"].default_value = 1.333
    p.inputs["Specular IOR Level"].default_value = 0.5
    water.data.materials.append(wm)

    # ------------------------------------------------------------------ near bank (camera stands on it)
    xs = np.linspace(-30, 30, 241)
    ys = np.linspace(-6, 22, 141)
    GX, GY = np.meshgrid(xs, ys, indexing="ij")
    shore = 8.5 + 1.6 * np.sin(0.33 * GX + 0.5) + 0.7 * np.sin(0.95 * GX + 2.0) + 0.04 * GX
    GZ = -0.45 + 0.95 * smoothstep(shore + 1.2, shore - 5.0, GY) + 0.05 * fbm2(GX * 1.3, GY * 1.3, 3, 3)
    bank = new_mesh_obj("bank", np.stack([GX, GY, GZ], -1).reshape(-1, 3), grid_faces(len(xs), len(ys)))
    for p in bank.data.polygons:
        p.use_smooth = True
    bank_mat = bpy.data.materials.new("bank_ground")
    bank_mat.use_nodes = True
    nbm = NB(bank_mat.node_tree)
    bsdf = bank_mat.node_tree.nodes["Principled BSDF"]
    tc = nbm.new("ShaderNodeTexCoord")
    mp = nbm.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.5, 0.5, 0.5)
    nbm.link(tc.outputs["Object"], mp.inputs[0])
    tdir = ASSETS + "/textures/brown_mud_leaves_01/textures/"
    im = nbm.new("ShaderNodeTexImage")
    im.image = bpy.data.images.load(tdir + "brown_mud_leaves_01_diff_2k.jpg")
    nbm.link(mp.outputs[0], im.inputs[0])
    dk = nbm.new("ShaderNodeMixRGB", blend_type="MULTIPLY")
    dk.inputs[0].default_value = 1.0
    dk.inputs[2].default_value = (0.35, 0.42, 0.25, 1)
    nbm.link(im.outputs[0], dk.inputs[1])
    nbm.link(dk.outputs[0], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.85
    bank.data.materials.append(bank_mat)

    # ------------------------------------------------------------------ far shore + peninsula on the left
    fx = np.concatenate([np.linspace(-14000, -3000, 60)[:-1], np.linspace(-3000, 3000, 520)[:-1],
                         np.linspace(3000, 14000, 60)])
    fy = np.concatenate([np.linspace(250, 3200, 260)[:-1], np.linspace(3200, 12000, 60)])
    FX, FY = np.meshgrid(fx, fy, indexing="ij")
    fshore = 950 + 110 * np.sin(FX / 900.0) + 80 * np.sin(FX / 310.0 + 1.0)
    fshore = fshore - 620 * np.exp(-((FX + 700) / 300.0) ** 2)       # peninsula / headland at left
    d = FY - fshore
    hills = 25 + 70 * smoothstep(0, 1500, d) * (0.6 + 0.4 * fbm2(FX / 700.0, FY / 700.0, 11, 4))
    hills += 260 * smoothstep(2500, 7000, FY) * (0.5 + 0.5 * fbm2(FX / 2500.0, FY / 2500.0, 5, 3))
    FZ = np.where(d > 0, -3 + (hills + 3) * smoothstep(0, 140, d), -3 + d * 0.02)
    far = new_mesh_obj("far_shore", np.stack([FX, FY, FZ], -1).reshape(-1, 3), grid_faces(len(fx), len(fy)))
    for p in far.data.polygons:
        p.use_smooth = True
    fm = bpy.data.materials.new("far_land")
    fm.use_nodes = True
    fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.025, 0.03, 0.02, 1)
    fm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
    far.data.materials.append(fm)

    # conifer silhouette (low poly, displaced) used as instance
    tv, tf = [], []
    n_r, layers = 7, 6
    tv.append((0, 0, 1.0))
    rng = np.random.default_rng(2)
    for k in range(layers):
        z = 1.0 - (k + 1) / layers * 0.92
        rr = 0.14 + 0.24 * (k + 1) / layers
        for j in range(n_r):
            a = 2 * math.pi * j / n_r + k * 0.4
            r2 = rr * (1 + 0.25 * rng.uniform(-1, 1))
            tv.append((r2 * math.cos(a), r2 * math.sin(a), z))
    tv.append((0, 0, 0.0))
    tmesh = bpy.data.meshes.new("conifer")
    tfaces = []
    for j in range(n_r):
        tfaces.append((0, 1 + j, 1 + (j + 1) % n_r))
    for k in range(layers - 1):
        b0, b1 = 1 + k * n_r, 1 + (k + 1) * n_r
        for j in range(n_r):
            tfaces.append((b0 + j, b1 + j, b1 + (j + 1) % n_r, b0 + (j + 1) % n_r))
    last = 1 + (layers - 1) * n_r
    for j in range(n_r):
        tfaces.append((last + j, len(tv) - 1, last + (j + 1) % n_r))
    tmesh.from_pydata(tv, [], tfaces)
    tree_src = bpy.data.objects.new("conifer_src", tmesh)
    tm = bpy.data.materials.new("tree_dark")
    tm.use_nodes = True
    tm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.012, 0.02, 0.012, 1)
    tm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    tmesh.materials.append(tm)

    gtree = bpy.data.node_groups.new("forest", "GeometryNodeTree")
    gtree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    gtree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    g = NB(gtree)
    gi = g.new("NodeGroupInput")
    go = g.new("NodeGroupOutput")
    dist = g.new("GeometryNodeDistributePointsOnFaces", distribute_method="RANDOM")
    dist.inputs["Density"].default_value = 0.004
    dist.inputs["Seed"].default_value = 3
    g.link(gi.outputs[0], dist.inputs["Mesh"])
    pos = g.new("GeometryNodeInputPosition")
    sep = g.new("ShaderNodeSeparateXYZ")
    g.link(pos.outputs[0], sep.inputs[0])
    # keep only land points inside the view wedge, above water
    above = g.math("GREATER_THAN", sep.outputs["Z"], 1.0)
    ax = g.math("ABSOLUTE", sep.outputs["X"])
    wedge = g.math("LESS_THAN", ax, g.math("ADD", g.math("MULTIPLY", sep.outputs["Y"], 0.72), 200))
    nearer = g.math("LESS_THAN", sep.outputs["Y"], 7000)
    keep = g.math("MULTIPLY", g.math("MULTIPLY", above, wedge), nearer)
    dele = g.new("GeometryNodeDeleteGeometry", domain="POINT")
    g.link(dist.outputs["Points"], dele.inputs[0])
    g.link(g.math("LESS_THAN", keep, 0.5), dele.inputs["Selection"])
    oi = g.new("GeometryNodeObjectInfo")
    oi.inputs[0].default_value = tree_src
    ip = g.new("GeometryNodeInstanceOnPoints")
    g.link(dele.outputs[0], ip.inputs["Points"])
    g.link(oi.outputs["Geometry"], ip.inputs["Instance"])
    rs = g.new("FunctionNodeRandomValue", data_type="FLOAT")
    rs.inputs[2].default_value = 9.0
    rs.inputs[3].default_value = 24.0
    sxy = g.new("FunctionNodeRandomValue", data_type="FLOAT")
    sxy.inputs[2].default_value = 0.8
    sxy.inputs[3].default_value = 1.3
    sc_v = g.new("ShaderNodeCombineXYZ")
    g.link(g.math("MULTIPLY", rs.outputs[1], sxy.outputs[1]), sc_v.inputs[0])
    g.link(g.math("MULTIPLY", rs.outputs[1], sxy.outputs[1]), sc_v.inputs[1])
    g.link(rs.outputs[1], sc_v.inputs[2])
    g.link(sc_v.outputs[0], ip.inputs["Scale"])
    rz = g.new("FunctionNodeRandomValue", data_type="FLOAT")
    rz.inputs[3].default_value = 6.28
    eul = g.new("ShaderNodeCombineXYZ")
    g.link(rz.outputs[1], eul.inputs[2])
    e2r = g.new("FunctionNodeEulerToRotation")
    g.link(eul.outputs[0], e2r.inputs[0])
    g.link(e2r.outputs[0], ip.inputs["Rotation"])
    join = g.new("GeometryNodeJoinGeometry")
    g.link(ip.outputs[0], join.inputs[0])
    g.link(gi.outputs[0], join.inputs[0])
    g.link(join.outputs[0], go.inputs[0])
    md = far.modifiers.new("forest", "NODES")
    md.node_group = gtree

    # ------------------------------------------------------------------ foreground grass (Poly Haven), wind-bent
    src = ASSETS + "/models/"
    gsrc = bpy.data.collections.new("grass_src")      # not linked to the scene: instanced only
    names1 = ["grass_medium_01_tall_a_LOD0", "grass_medium_01_tall_b_LOD0", "grass_medium_01_tall_c_LOD0",
              "grass_medium_01_mid_a_LOD0", "grass_medium_01_mid_b_LOD0"]
    names2 = ["grass_medium_02_c", "grass_medium_02_d", "grass_medium_02_e", "grass_medium_02_b"]
    objs = append_objects(src + "grass_medium_01/grass_medium_01_2k.blend", names1)
    objs += append_objects(src + "grass_medium_02/grass_medium_02_2k.blend", names2)
    for o in objs:
        for m in list(o.modifiers):
            o.modifiers.remove(m)
        o.location = (0, 0, 0)
        o.parent = None
        gsrc.objects.link(o)
    print("grass tufts:", [o.name for o in objs])

    gg = bpy.data.node_groups.new("grass_wind", "GeometryNodeTree")
    gg.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    gg.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    g = NB(gg)
    gi = g.new("NodeGroupInput")
    go = g.new("NodeGroupOutput")
    dist = g.new("GeometryNodeDistributePointsOnFaces", distribute_method="POISSON")
    dist.inputs["Distance Min"].default_value = 0.07
    dist.inputs["Density Max"].default_value = 60.0
    dist.inputs["Seed"].default_value = 5
    g.link(gi.outputs[0], dist.inputs["Mesh"])
    pos = g.new("GeometryNodeInputPosition")
    sep = g.new("ShaderNodeSeparateXYZ")
    g.link(pos.outputs[0], sep.inputs[0])
    above = g.math("GREATER_THAN", sep.outputs["Z"], 0.06)
    ax = g.math("ABSOLUTE", sep.outputs["X"])
    wedge = g.math("LESS_THAN", ax, g.math("ADD", g.math("MULTIPLY", sep.outputs["Y"], 0.62), 1.0))
    infront = g.math("GREATER_THAN", sep.outputs["Y"], 1.2)
    keep = g.math("MULTIPLY", g.math("MULTIPLY", above, wedge), infront)
    dele = g.new("GeometryNodeDeleteGeometry", domain="POINT")
    g.link(dist.outputs["Points"], dele.inputs[0])
    g.link(g.math("LESS_THAN", keep, 0.5), dele.inputs["Selection"])
    ci = g.new("GeometryNodeCollectionInfo")
    ci.inputs["Collection"].default_value = gsrc
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    ip = g.new("GeometryNodeInstanceOnPoints")
    g.link(dele.outputs[0], ip.inputs["Points"])
    g.link(ci.outputs[0], ip.inputs["Instance"])
    ip.inputs["Pick Instance"].default_value = True
    ri = g.new("FunctionNodeRandomValue", data_type="INT")
    ri.inputs[4].default_value = 0
    ri.inputs[5].default_value = len(objs) - 1
    ri.inputs["Seed"].default_value = 11
    g.link(ri.outputs[2], ip.inputs["Instance Index"])
    rsc = g.new("FunctionNodeRandomValue", data_type="FLOAT")
    rsc.inputs[2].default_value = 1.4
    rsc.inputs[3].default_value = 2.7
    rsc.inputs["Seed"].default_value = 4
    g.link(rsc.outputs[1], ip.inputs["Scale"])
    rz = g.new("FunctionNodeRandomValue", data_type="FLOAT")
    rz.inputs[3].default_value = 6.28
    eul = g.new("ShaderNodeCombineXYZ")
    g.link(rz.outputs[1], eul.inputs[2])
    e2r = g.new("FunctionNodeEulerToRotation")
    g.link(eul.outputs[0], e2r.inputs[0])
    g.link(e2r.outputs[0], ip.inputs["Rotation"])
    # remember root position of every tuft, then realize so each vertex can bend individually
    st = g.new("GeometryNodeStoreNamedAttribute", data_type="FLOAT_VECTOR", domain="INSTANCE")
    st.inputs["Name"].default_value = "root"
    g.link(ip.outputs[0], st.inputs[0])
    g.link(pos.outputs[0], st.inputs["Value"])
    real = g.new("GeometryNodeRealizeInstances")
    g.link(st.outputs[0], real.inputs[0])
    # --- wind field: gusts advected with the wind  (noise at (root - U t)/L), plus blade flutter
    rootA = g.new("GeometryNodeInputNamedAttribute", data_type="FLOAT_VECTOR")
    rootA.inputs["Name"].default_value = "root"
    t = g.new("GeometryNodeInputSceneTime").outputs["Seconds"]
    Ut = g.vmath("SCALE", tuple(WIND), None, scale=g.math("MULTIPLY", t, WIND_GRASS))
    adv = g.vmath("SUBTRACT", rootA.outputs["Attribute"], Ut)
    gust_n = g.new("ShaderNodeTexNoise", noise_dimensions="4D")
    gust_n.inputs["Scale"].default_value = 0.22          # gust patches ~ 4-5 m
    gust_n.inputs["Detail"].default_value = 2.0
    g.link(adv, gust_n.inputs["Vector"])
    g.link(g.math("MULTIPLY", t, 0.15), gust_n.inputs["W"])
    gust = g.math("MULTIPLY", g.math("SUBTRACT", gust_n.outputs["Fac"], 0.30), 2.4, clamp=True)  # 0..1
    # flutter: higher frequency, phase from root (each tuft its own)
    fl_n = g.new("ShaderNodeTexNoise", noise_dimensions="4D")
    fl_n.inputs["Scale"].default_value = 1.7
    fl_n.inputs["Detail"].default_value = 1.0
    g.link(adv, fl_n.inputs["Vector"])
    g.link(g.math("MULTIPLY", t, 1.6), fl_n.inputs["W"])
    flut = g.math("SUBTRACT", fl_n.outputs["Fac"], 0.5)
    strength = g.math("ADD", g.math("ADD", 0.25, g.math("MULTIPLY", gust, 0.85)), g.math("MULTIPLY", flut, 0.7))
    # bend: horizontal offset = k * strength * h^2 / H, along wind; small lateral sway
    sepP = g.new("ShaderNodeSeparateXYZ")
    g.link(pos.outputs[0], sepP.inputs[0])
    sepR = g.new("ShaderNodeSeparateXYZ")
    g.link(rootA.outputs["Attribute"], sepR.inputs[0])
    h = g.math("MAXIMUM", g.math("SUBTRACT", sepP.outputs["Z"], sepR.outputs["Z"]), 0.0)
    H = 0.6
    bend = g.math("MULTIPLY", g.math("MULTIPLY", h, h), g.math("MULTIPLY", strength, 0.55 / H))
    lat_n = g.new("ShaderNodeTexNoise", noise_dimensions="4D")
    lat_n.inputs["Scale"].default_value = 0.9
    g.link(adv, lat_n.inputs["Vector"])
    g.link(g.math("MULTIPLY", t, 1.1), lat_n.inputs["W"])
    lat = g.math("MULTIPLY", g.math("SUBTRACT", lat_n.outputs["Fac"], 0.5), 0.6)
    perp = (-WIND.y, WIND.x, 0.0)
    off_w = g.vmath("SCALE", tuple(WIND), None, scale=bend)
    off_p = g.vmath("SCALE", perp, None, scale=g.math("MULTIPLY", bend, lat))
    off = g.vmath("ADD", off_w, off_p)
    # keep blade length: lower the vertex by ~ d^2/(2h)
    dlen = g.vmath("LENGTH", off)
    drop = g.math("DIVIDE", g.math("MULTIPLY", dlen, dlen), g.math("MAXIMUM", g.math("MULTIPLY", h, 2.0), 0.02))
    dz = g.new("ShaderNodeCombineXYZ")
    g.link(g.math("MULTIPLY", g.math("MINIMUM", drop, g.math("MULTIPLY", h, 0.6)), -1.0), dz.inputs[2])
    offs = g.vmath("ADD", off, dz.outputs[0])
    setp = g.new("GeometryNodeSetPosition")
    g.link(real.outputs[0], setp.inputs[0])
    g.link(offs, setp.inputs["Offset"])
    g.link(setp.outputs[0], go.inputs[0])
    grass_obj = new_mesh_obj("grass_field", np.stack([GX, GY, GZ], -1).reshape(-1, 3), grid_faces(len(xs), len(ys)))
    md = grass_obj.modifiers.new("grass_wind", "NODES")
    md.node_group = gg

    # ------------------------------------------------------------------ clouds: one 3-D volume slab
    cz0, cz1 = 1000.0, 1900.0
    cx0, cx1, cy0, cy1 = -16000.0, 16000.0, 400.0, 19000.0
    bpy.ops.mesh.primitive_cube_add(size=1)
    cl = bpy.context.object
    cl.name = "clouds"
    cl.location = ((cx0 + cx1) / 2, (cy0 + cy1) / 2, (cz0 + cz1) / 2)
    cl.scale = (cx1 - cx0, cy1 - cy0, cz1 - cz0)
    bpy.ops.object.transform_apply(scale=True)
    cm = bpy.data.materials.new("cloud_volume")
    cm.use_nodes = True
    ct = cm.node_tree
    ct.nodes.remove(ct.nodes["Principled BSDF"])
    c = NB(ct)
    geo = c.new("ShaderNodeNewGeometry")
    # advection by the wind aloft: an empty that moves with WIND_CLOUDS m/s defines the texture space,
    # so the density field is carried downwind (object transforms are re-synced every frame by Cycles;
    # a driver on a shader value is NOT re-synced with persistent data -- found the hard way).
    adv = bpy.data.objects.new("cloud_wind_frame", None)
    sc.collection.objects.link(adv)
    for f in (1, NFRAMES):
        adv.location = tuple(WIND * (WIND_CLOUDS * (f - 1) / FPS))
        adv.keyframe_insert("location", frame=f)
    for fc_ in adv.animation_data.action.fcurves:
        for kp in fc_.keyframe_points:
            kp.interpolation = "LINEAR"
        fc_.extrapolation = "LINEAR"
    tcd = c.new("ShaderNodeTexCoord")
    tcd.object = adv
    q = tcd.outputs["Object"]                                     # = world position - U t
    sepq = c.new("ShaderNodeSeparateXYZ")
    c.link(geo.outputs["Position"], sepq.inputs[0])
    hn = c.math("DIVIDE", c.math("SUBTRACT", sepq.outputs["Z"], cz0), cz1 - cz0)   # 0..1 in slab
    # anisotropic scale: clouds wider than tall
    qs = c.vmath("MULTIPLY", q, (1.0, 1.0, 2.2))
    big = c.new("ShaderNodeTexNoise", noise_dimensions="4D")
    big.inputs["Scale"].default_value = 1.0 / 3200.0
    big.inputs["Detail"].default_value = 2.0
    big.inputs["Roughness"].default_value = 0.5
    c.link(qs, big.inputs["Vector"])
    big.inputs["W"].default_value = 0.3
    det = c.new("ShaderNodeTexNoise", noise_dimensions="4D")
    det.inputs["Scale"].default_value = 1.0 / 420.0
    det.inputs["Detail"].default_value = 5.0
    det.inputs["Roughness"].default_value = 0.55
    c.link(qs, det.inputs["Vector"])
    det.inputs["W"].default_value = 1.7
    # height profile: flat-ish base, rounded tops (cumulus / stratocumulus)
    prof = c.math("MULTIPLY", c.math("MULTIPLY", c.math("DIVIDE", hn, 0.12), 1.0, clamp=True),
                  c.math("SUBTRACT", 1.0, c.math("POWER", hn, 1.6)), clamp=True)
    cover = c.math("ADD", c.math("MULTIPLY", big.outputs["Fac"], 1.0), c.math("MULTIPLY", det.outputs["Fac"], 0.55))
    # higher in the cloud only the strongest noise survives -> puffy tops
    thr = c.math("ADD", 0.79, c.math("MULTIPLY", hn, 0.18))
    raw = c.math("SUBTRACT", cover, thr)
    dens = c.math("MULTIPLY", c.math("MULTIPLY", raw, 12.0, clamp=True), prof)
    dens = c.math("MULTIPLY", dens, 0.007)
    pv = c.new("ShaderNodeVolumePrincipled")
    pv.inputs["Color"].default_value = (1, 1, 1, 1)
    pv.inputs["Anisotropy"].default_value = 0.55
    pv.inputs["Absorption Color"].default_value = (0, 0, 0, 1)
    c.link(dens, pv.inputs["Density"])
    c.link(pv.outputs[0], ct.nodes["Material Output"].inputs["Volume"])
    cm.cycles.volume_interpolation = "LINEAR"
    cm.cycles.homogeneous_volume = False
    cm.cycles.volume_step_rate = 0.03     # procedural volume: base step = 1/10 of the bounds -> ~50 m steps
    cl.data.materials.append(cm)

    # cloud underlight: on the real (curved) Earth a sun at ~2-3 deg lights distant cloud bases from below.
    # A flat scene cannot do that, so a second sun at -1.5 deg lights ONLY the clouds (light linking),
    # shadowed only by the clouds themselves (shadow linking).
    ccoll = bpy.data.collections.new("cloud_coll")
    sc.collection.children.link(ccoll)
    for uc in list(cl.users_collection):
        uc.objects.unlink(cl)
    ccoll.objects.link(cl)
    ld2 = bpy.data.lights.new("SunUnder", "SUN")
    ld2.energy = 22.0
    ld2.color = (1.0, 0.36, 0.20)
    ld2.angle = math.radians(1.0)
    sun2 = bpy.data.objects.new("SunUnder", ld2)
    sc.collection.objects.link(sun2)
    d2 = Vector((math.sin(sun_a), math.cos(sun_a), math.sin(math.radians(-1.5)))).normalized()
    sun2.rotation_euler = (-d2).to_track_quat("-Z", "Y").to_euler()
    sun2.light_linking.receiver_collection = ccoll
    sun2.light_linking.blocker_collection = ccoll
    sun.light_linking.receiver_collection = None

    # ------------------------------------------------------------------ render settings
    setup_render(sc, 64)
    os.makedirs(OUT, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "scene.blend"))
    print("saved scene")


def setup_render(sc, samples):
    sc.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = d.type == "OPTIX"
    cy = sc.cycles
    cy.device = "GPU"
    cy.samples = samples
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.03
    cy.use_denoising = True
    cy.denoiser = "OPTIX"
    cy.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    cy.max_bounces = 6
    cy.diffuse_bounces = 2
    cy.glossy_bounces = 2
    cy.transmission_bounces = 4
    cy.volume_bounces = 1
    cy.transparent_max_bounces = 24
    cy.volume_step_rate = 1.0
    cy.volume_max_steps = 512
    cy.use_auto_tile = False
    cy.blur_glossy = 0.0
    cy.sample_clamp_indirect = 10.0
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = -2.1
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.use_persistent_data = True
    # bloom around the sun (compositor glare)
    sc.use_nodes = True
    nt = sc.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    rl = nt.nodes.new("CompositorNodeRLayers")
    gl = nt.nodes.new("CompositorNodeGlare")
    gl.glare_type = "FOG_GLOW"
    gl.quality = "HIGH"
    gl.threshold = 1.0
    gl.size = 8
    try:
        gl.mix = -0.6
    except Exception:
        pass
    co = nt.nodes.new("CompositorNodeComposite")
    nt.links.new(rl.outputs["Image"], gl.inputs["Image"])
    nt.links.new(gl.outputs["Image"], co.inputs["Image"])


# ======================================================================== render worker
def render(start, end, step, samples, scale, outdir):
    sc = bpy.context.scene
    setup_render(sc, samples)
    sc.render.resolution_percentage = scale
    os.makedirs(outdir, exist_ok=True)
    for f in range(start, end + 1, step):
        fn = os.path.join(outdir, "%04d.png" % f)
        if os.path.exists(fn):
            continue
        sc.frame_set(f)
        tmp = os.path.join(outdir, ".tmp_%04d.png" % f)
        sc.render.filepath = tmp
        bpy.ops.render.render(write_still=True)
        os.replace(tmp, fn)
        print("FRAME_DONE", f, flush=True)


if MODE == "build":
    build()
elif MODE == "render":
    a = argv[1:]
    start, end, step = int(a[0]), int(a[1]), int(a[2])
    samples = int(a[3]) if len(a) > 3 else 64
    scale = int(a[4]) if len(a) > 4 else 100
    outdir = a[5] if len(a) > 5 else os.path.join(OUT, "frames")
    render(start, end, step, samples, scale, outdir)
