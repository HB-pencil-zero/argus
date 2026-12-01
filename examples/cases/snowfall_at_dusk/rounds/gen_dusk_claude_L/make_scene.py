"""Snow falling at dusk in a fir forest - whole pipeline.

Usage (Blender 4.5, headless):
  blender -b -P make_scene.py -- build        # scene + support grids, runs the particle simulation
                                              # (python make_scene.py sim, multiprocess) -> out/scene.blend, $TMPDIR/cache
  blender -b out/scene.blend -P make_scene.py -- render START END STEP   # per-frame update of snow from the cache + render
  python make_scene.py video                  # ffmpeg -> out/video.mp4      (checks: check.py)
  out/scene.blend carries a text block snow_frame_handler.py (registered module) that re-applies the cached
  simulation state on every frame change when the blend is opened with scripts allowed.

Physics: own particle simulation (numpy), explicit time stepping at 1/24 s with 2 substeps:
  dv/dt = g + k (wind(x,t) - v),  k = g / v_terminal  (v_terminal 0.7-1.3 m/s per flake)
  wind = base breeze with gusts + space/time varying turbulence modes; per-flake flutter.
Collisions: segment crossing against multi-layer support heightfields obtained by ray casting the bench, lamp,
rocks and stump (2-3 cm grid), against the terrain, and porous capture inside the fir canopies.
Deposit: every landing adds its volume to the cell where it landed; depth = accumulated volume / cell area,
smoothed slightly.  Rendered snow cover = these depths (mesh displacement + coverage), never a hand-made curve.
"""
import sys, os, math, time, pickle
import numpy as np
try:
    import bpy
    from mathutils import Vector, Matrix
    from mathutils.bvhtree import BVHTree
except ImportError:
    bpy = None

ROOT = "__ROUND_DIR__"
ASSET = "__ARGUS_ASSETS__/sky"
TMP = os.environ.get("TMPDIR", "/tmp")
CACHE = os.path.join(TMP, "cache")
OUT = ROOT + "/out"
FPS, NF = 24, 240
DT = 1.0 / FPS
SUB = 2
G = 9.81
SHUTTER = 1.0 / 60.0
RES = (1280, 720)
LENS = 28.0
DFULL = 0.032          # depth at which a cell is fully covered (m)
TARGET_OPEN_DEPTH = 0.034  # calibration of flake volume: open-ground mean depth at t = 10 s
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
STAGE = argv[0] if argv else "build"
rng = np.random.default_rng(7)
QUICK = float(os.environ.get("SNOW_QUICK", "1.0"))   # deposit sampling density
FLAKEQ = float(os.environ.get("SNOW_FLAKEQ", "2.0"))  # visible flake density scale
PY = "__ARGUS_PYTHON__"


def log(*a):
    print("[snow]", time.strftime("%H:%M:%S"), *a, flush=True)


# ----------------------------------------------------------------------------------------------- terrain
BENCH_XY = (0.0, 0.0)
LAMP_XY = (1.05, 0.15)


def terrain(x, y):
    x = np.asarray(x, dtype=np.float64); y = np.asarray(y, dtype=np.float64)
    h = (0.10 * np.sin(0.23 * x + 0.4) * np.cos(0.17 * y + 0.2) + 0.05 * np.sin(0.61 * x - 0.43 * y + 1.0)
         + 0.025 * np.sin(1.7 * x + 1.1 * y) + 0.02 * np.cos(1.3 * x - 2.1 * y + 0.5))
    r = np.hypot(x - 0.5, y - 0.2)
    flat = np.clip((r - 1.8) / 2.5, 0, 1)
    flat = flat * flat * (3 - 2 * flat)
    h0 = 0.0
    return h0 + (h - 0.0) * flat + 0.0 * (1 - flat)


def axis_lines(lo, hi, flo, fhi, d0, d1):
    xs = list(np.arange(flo, fhi + 1e-9, d0))
    x = xs[-1]
    while x < hi:
        d = d0 + (d1 - d0) * (x - fhi) / (hi - fhi); x += d; xs.append(x)
    x = xs[0]; neg = []
    while x > lo:
        d = d0 + (d1 - d0) * (flo - x) / (flo - lo); x -= d; neg.append(x)
    return np.array(neg[::-1] + xs)


GX = axis_lines(-45.0, 45.0, -4.5, 5.0, 0.03, 0.45)
GY = axis_lines(-10.0, 100.0, -9.5, 4.0, 0.03, 0.5)


# ----------------------------------------------------------------------------------------------- wind field
WBASE = np.array([0.55, 0.22])


def wind(P, t):
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    gust = 1.0 + 0.45 * np.sin(0.55 * t + 0.08 * x) + 0.2 * np.sin(1.3 * t + 0.5)
    u = WBASE[0] * gust + 0.32 * np.sin(0.31 * y + 0.9 * t + 0.25 * z) + 0.18 * np.sin(0.83 * z - 0.7 * t + 0.4 * x)
    v = WBASE[1] * gust + 0.26 * np.sin(0.27 * x - 0.6 * t + 0.35 * z) + 0.16 * np.sin(0.71 * y + 0.5 * t + 0.3 * z)
    w = 0.14 * np.sin(0.42 * x + 0.35 * y + 1.1 * t) + 0.08 * np.sin(0.9 * y - 0.8 * t)
    return np.stack([u, v, w], 1)


# ----------------------------------------------------------------------------------------------- helpers
def append_objects(path, want):
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.objects = [n for n in src.objects if n in want]
    return {o.name.split(".")[0]: o for o in dst.objects if o}


def link(o, coll=None):
    (coll or bpy.context.scene.collection).objects.link(o)
    return o


def mesh_world_arrays(obj):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    me.calc_loop_triangles()
    n = len(me.vertices)
    co = np.empty(n * 3, np.float32); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    tri = np.empty(len(me.loop_triangles) * 3, np.int32); me.loop_triangles.foreach_get("vertices", tri)
    mi = np.empty(len(me.loop_triangles), np.int32); me.loop_triangles.foreach_get("material_index", mi)
    mats = [m.name if m else "" for m in me.materials]
    ev.to_mesh_clear()
    M = np.array(obj.matrix_world)
    cow = co @ M[:3, :3].T + M[:3, 3]
    return cow, tri.reshape(-1, 3), mi, mats


def make_grid_mesh(name, verts, faces):
    me = bpy.data.meshes.new(name)
    nv, nf = len(verts), len(faces)
    me.vertices.add(nv)
    me.vertices.foreach_set("co", verts.astype(np.float32).ravel())
    me.loops.add(nf * 4)
    me.loops.foreach_set("vertex_index", faces.astype(np.int32).ravel())
    me.polygons.add(nf)
    me.polygons.foreach_set("loop_start", (np.arange(nf) * 4).astype(np.int32))
    me.update(calc_edges=True)
    me.validate()
    me.shade_smooth()
    return me


def set_attr(me, name, vals, kind="FLOAT"):
    a = me.attributes.get(name)
    if a is None:
        a = me.attributes.new(name, kind, "POINT")
    if kind == "FLOAT":
        a.data.foreach_set("value", vals.astype(np.float32).ravel())
    else:
        a.data.foreach_set("vector", vals.astype(np.float32).ravel())


# ----------------------------------------------------------------------------------------------- materials
def snow_material(name, alpha_from_cov=True, ground=False):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; N = nt.nodes; L = nt.links; N.clear()
    out = N.new("ShaderNodeOutputMaterial")
    bs = N.new("ShaderNodeBsdfPrincipled")
    bs.inputs["Roughness"].default_value = 0.55
    bs.inputs["Subsurface Weight"].default_value = 0.25
    bs.inputs["Subsurface Radius"].default_value = (0.6, 0.7, 0.9)
    bs.inputs["Subsurface Scale"].default_value = 0.015
    bs.inputs["Specular IOR Level"].default_value = 0.4
    tc = N.new("ShaderNodeTexCoord")
    # snow_02 texture for fine grain of the snow surface
    tdir = ASSET + "/textures/snow_02/textures/"
    mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (0.8, 0.8, 0.8)
    L.new(tc.outputs["Object"] if not ground else tc.outputs["Object"], mp.inputs["Vector"])
    dif = N.new("ShaderNodeTexImage"); dif.image = bpy.data.images.load(tdir + "snow_02_diff_2k.jpg", check_existing=True)
    L.new(mp.outputs[0], dif.inputs[0])
    nrm_i = N.new("ShaderNodeTexImage"); nrm_i.image = bpy.data.images.load(tdir + "snow_02_nor_gl_2k.exr", check_existing=True)
    nrm_i.image.colorspace_settings.name = "Non-Color"
    L.new(mp.outputs[0], nrm_i.inputs[0])
    nm = N.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = 0.5
    L.new(nrm_i.outputs[0], nm.inputs["Color"])
    tint = N.new("ShaderNodeMix"); tint.data_type = "RGBA"; tint.blend_type = "MULTIPLY"
    tint.inputs[0].default_value = 1.0
    tint.inputs[7].default_value = (0.92, 0.94, 1.0, 1)
    L.new(dif.outputs[0], tint.inputs[6])
    # coverage: attribute cov (from the deposit) thresholded against a fixed fine world-space grain -> specks
    at = N.new("ShaderNodeAttribute"); at.attribute_name = "cov"
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 45.0; nz.inputs["Detail"].default_value = 3.0
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    mr = N.new("ShaderNodeMapRange"); mr.inputs[1].default_value = 0.3; mr.inputs[2].default_value = 0.7
    mr.inputs[3].default_value = 0.05; mr.inputs[4].default_value = 0.95
    L.new(nz.outputs["Fac"], mr.inputs[0])
    sub = N.new("ShaderNodeMath"); sub.operation = "SUBTRACT"
    L.new(at.outputs["Fac"], sub.inputs[0]); L.new(mr.outputs[0], sub.inputs[1])
    mul = N.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.use_clamp = False
    L.new(sub.outputs[0], mul.inputs[0]); mul.inputs[1].default_value = 5.0
    add = N.new("ShaderNodeMath"); add.operation = "ADD"; add.use_clamp = True
    L.new(mul.outputs[0], add.inputs[0]); add.inputs[1].default_value = 0.5
    mask = add.outputs[0]
    # where cov == 0 the mask must be 0 exactly
    gate = N.new("ShaderNodeMath"); gate.operation = "GREATER_THAN"; gate.inputs[1].default_value = 0.002
    L.new(at.outputs["Fac"], gate.inputs[0])
    mk = N.new("ShaderNodeMath"); mk.operation = "MULTIPLY"; L.new(mask, mk.inputs[0]); L.new(gate.outputs[0], mk.inputs[1])
    mask = mk.outputs[0]
    if ground:
        gdir = ASSET + "/textures/brown_mud_leaves_01/textures/"
        mp2 = N.new("ShaderNodeMapping"); mp2.inputs["Scale"].default_value = (0.45, 0.45, 0.45)
        L.new(tc.outputs["Object"], mp2.inputs["Vector"])
        gd = N.new("ShaderNodeTexImage"); gd.image = bpy.data.images.load(gdir + "brown_mud_leaves_01_diff_2k.jpg", check_existing=True)
        L.new(mp2.outputs[0], gd.inputs[0])
        gn = N.new("ShaderNodeTexImage"); gn.image = bpy.data.images.load(gdir + "brown_mud_leaves_01_nor_gl_2k.exr", check_existing=True)
        gn.image.colorspace_settings.name = "Non-Color"; L.new(mp2.outputs[0], gn.inputs[0])
        gnm = N.new("ShaderNodeNormalMap"); gnm.inputs["Strength"].default_value = 1.0; L.new(gn.outputs[0], gnm.inputs["Color"])
        gdk = N.new("ShaderNodeMix"); gdk.data_type = "RGBA"; gdk.blend_type = "MULTIPLY"; gdk.inputs[0].default_value = 1.0
        gdk.inputs[7].default_value = (0.75, 0.75, 0.75, 1); L.new(gd.outputs[0], gdk.inputs[6])
        cm = N.new("ShaderNodeMix"); cm.data_type = "RGBA"; L.new(mask, cm.inputs[0])
        L.new(gdk.outputs[2], cm.inputs[6]); L.new(tint.outputs[2], cm.inputs[7])
        L.new(cm.outputs[2], bs.inputs["Base Color"])
        rm = N.new("ShaderNodeMix"); rm.data_type = "FLOAT"; L.new(mask, rm.inputs[0])
        rm.inputs[2].default_value = 0.85; rm.inputs[3].default_value = 0.55; L.new(rm.outputs[0], bs.inputs["Roughness"])
        nmx = N.new("ShaderNodeMix"); nmx.data_type = "VECTOR"; L.new(mask, nmx.inputs[0])
        L.new(gnm.outputs[0], nmx.inputs[4]); L.new(nm.outputs[0], nmx.inputs[5]); L.new(nmx.outputs[1], bs.inputs["Normal"])
        sw = N.new("ShaderNodeMath"); sw.operation = "MULTIPLY"; L.new(mask, sw.inputs[0]); sw.inputs[1].default_value = 0.25
        L.new(sw.outputs[0], bs.inputs["Subsurface Weight"])
        L.new(bs.outputs[0], out.inputs[0])
    else:
        L.new(tint.outputs[2], bs.inputs["Base Color"]); L.new(nm.outputs[0], bs.inputs["Normal"])
        if alpha_from_cov:
            L.new(mask, bs.inputs["Alpha"])
        L.new(bs.outputs[0], out.inputs[0])
    return m


def flake_material():
    m = bpy.data.materials.new("flake"); m.use_nodes = True
    nt = m.node_tree; N = nt.nodes; L = nt.links; N.clear()
    out = N.new("ShaderNodeOutputMaterial")
    d = N.new("ShaderNodeBsdfDiffuse"); d.inputs["Color"].default_value = (0.9, 0.92, 0.97, 1)
    tr = N.new("ShaderNodeBsdfTranslucent"); tr.inputs["Color"].default_value = (0.85, 0.88, 0.95, 1)
    mx = N.new("ShaderNodeMixShader"); mx.inputs[0].default_value = 0.45
    L.new(d.outputs[0], mx.inputs[1]); L.new(tr.outputs[0], mx.inputs[2])
    at = N.new("ShaderNodeAttribute"); at.attribute_type = "INSTANCER"; at.attribute_name = "opacity"
    tp = N.new("ShaderNodeBsdfTransparent")
    mx2 = N.new("ShaderNodeMixShader"); L.new(at.outputs["Fac"], mx2.inputs[0])
    L.new(tp.outputs[0], mx2.inputs[1]); L.new(mx.outputs[0], mx2.inputs[2])
    L.new(mx2.outputs[0], out.inputs[0])
    return m


def instance_gn(name, mat, stretch):
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N = ng.nodes; L = ng.links
    gi = N.new("NodeGroupInput"); go = N.new("NodeGroupOutput")
    ico = N.new("GeometryNodeMeshIcoSphere"); ico.inputs["Radius"].default_value = 1.0
    ico.inputs["Subdivisions"].default_value = 1 if stretch else 2
    sm = N.new("GeometryNodeSetMaterial"); sm.inputs["Material"].default_value = mat
    L.new(ico.outputs["Mesh"], sm.inputs["Geometry"])
    ss = N.new("GeometryNodeSetShadeSmooth"); L.new(sm.outputs[0], ss.inputs["Geometry"])
    iop = N.new("GeometryNodeInstanceOnPoints")
    L.new(gi.outputs[0], iop.inputs["Points"]); L.new(ss.outputs[0], iop.inputs["Instance"])
    asz = N.new("GeometryNodeInputNamedAttribute"); asz.data_type = "FLOAT"; asz.inputs["Name"].default_value = "size"
    cx = N.new("ShaderNodeCombineXYZ")
    L.new(asz.outputs["Attribute"], cx.inputs[0]); L.new(asz.outputs["Attribute"], cx.inputs[1])
    if stretch:
        av = N.new("GeometryNodeInputNamedAttribute"); av.data_type = "FLOAT_VECTOR"; av.inputs["Name"].default_value = "vel"
        al = N.new("FunctionNodeAlignRotationToVector"); al.axis = "Z"
        L.new(av.outputs["Attribute"], al.inputs["Vector"]); L.new(al.outputs["Rotation"], iop.inputs["Rotation"])
        ln = N.new("ShaderNodeVectorMath"); ln.operation = "LENGTH"; L.new(av.outputs["Attribute"], ln.inputs[0])
        ma = N.new("ShaderNodeMath"); ma.operation = "MULTIPLY_ADD"
        L.new(ln.outputs["Value"], ma.inputs[0]); ma.inputs[1].default_value = SHUTTER * 0.5
        L.new(asz.outputs["Attribute"], ma.inputs[2]); L.new(ma.outputs[0], cx.inputs[2])
    else:
        fl = N.new("ShaderNodeMath"); fl.operation = "MULTIPLY"; L.new(asz.outputs["Attribute"], fl.inputs[0])
        fl.inputs[1].default_value = 0.35; L.new(fl.outputs[0], cx.inputs[2])
    L.new(cx.outputs[0], iop.inputs["Scale"])
    L.new(iop.outputs["Instances"], go.inputs[0])
    return ng


def points_object(name, ng):
    me = bpy.data.meshes.new(name)
    o = bpy.data.objects.new(name, me); link(o)
    md = o.modifiers.new("inst", "NODES"); md.node_group = ng
    return o


def fill_points(o, P, attrs):
    me = o.data
    me.clear_geometry()
    for a in list(me.attributes):
        if a.name in attrs:
            me.attributes.remove(a)
    me.vertices.add(len(P))
    if len(P):
        me.vertices.foreach_set("co", P.astype(np.float32).ravel())
    for k, (kind, v) in attrs.items():
        a = me.attributes.new(k, kind, "POINT")
        if len(P):
            if kind == "FLOAT":
                a.data.foreach_set("value", v.astype(np.float32).ravel())
            else:
                a.data.foreach_set("vector", v.astype(np.float32).ravel())
    me.update()


# ----------------------------------------------------------------------------------------------- scene build
def cam_pos(t):  # t in 0..1
    s = t * t * (3 - 2 * t) * 0.35 + t * 0.65
    p0 = np.array([-0.45, -9.6, 1.75]); p1 = np.array([0.1, -5.8, 1.55])
    return p0 + (p1 - p0) * s


def build_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.frame_start, sc.frame_end = 1, NF
    sc.render.fps = FPS
    sc.render.resolution_x, sc.render.resolution_y = RES
    sc.render.resolution_percentage = 100

    # world: dusk HDRI
    w = bpy.data.worlds.new("dusk"); sc.world = w; w.use_nodes = True
    N = w.node_tree.nodes; L = w.node_tree.links; N.clear()
    tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping"); mp.inputs["Rotation"].default_value = (0, 0, math.radians(200))
    env = N.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(ASSET + "/hdri/winter_evening_2k.hdr")
    bg = N.new("ShaderNodeBackground"); bg.inputs["Strength"].default_value = 0.5
    hue = N.new("ShaderNodeHueSaturation"); hue.inputs["Saturation"].default_value = 0.8
    mul = N.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.inputs[0].default_value = 1.0
    mul.inputs[7].default_value = (0.62, 0.72, 1.0, 1)
    o = N.new("ShaderNodeOutputWorld")
    L.new(tc.outputs["Generated"], mp.inputs[0]); L.new(mp.outputs[0], env.inputs[0]); L.new(env.outputs[0], hue.inputs["Color"])
    L.new(hue.outputs[0], mul.inputs[6]); L.new(mul.outputs[2], bg.inputs[0])
    # what the camera sees directly: an overcast dusk gradient (the HDRI shows a town on the horizon);
    # the HDRI still lights the scene
    sep = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sep.inputs[0])
    ramp = N.new("ShaderNodeValToRGB"); L.new(sep.outputs["Z"], ramp.inputs[0])
    ramp.color_ramp.elements[0].position = 0.0; ramp.color_ramp.elements[0].color = (0.16, 0.17, 0.24, 1)
    ramp.color_ramp.elements[1].position = 0.6; ramp.color_ramp.elements[1].color = (0.05, 0.065, 0.12, 1)
    bg2 = N.new("ShaderNodeBackground"); L.new(ramp.outputs[0], bg2.inputs[0]); bg2.inputs[1].default_value = 1.0
    lp = N.new("ShaderNodeLightPath"); mxs = N.new("ShaderNodeMixShader")
    L.new(lp.outputs["Is Camera Ray"], mxs.inputs[0]); L.new(bg.outputs[0], mxs.inputs[1]); L.new(bg2.outputs[0], mxs.inputs[2])
    L.new(mxs.outputs[0], o.inputs[0])

    # ground
    nx, ny = len(GX), len(GY)
    XX, YY = np.meshgrid(GX, GY)  # (ny, nx)
    verts = np.stack([XX.ravel(), YY.ravel(), terrain(XX, YY).ravel()], 1)
    ii, jj = np.meshgrid(np.arange(nx - 1), np.arange(ny - 1))
    a = (jj * nx + ii).ravel()
    faces = np.stack([a, a + 1, a + 1 + nx, a + nx], 1)
    gme = make_grid_mesh("ground_snow", verts, faces)
    set_attr(gme, "cov", np.zeros(len(verts)))
    ground = link(bpy.data.objects.new("ground", gme))
    gme.materials.append(snow_material("ground_mat", ground=True))
    log("ground verts", len(verts))

    # props
    M = ASSET + "/models/"
    bench = append_objects(M + "painted_wooden_bench/painted_wooden_bench_2k.blend", ["painted_wooden_bench"])["painted_wooden_bench"]
    link(bench); bench.location = (BENCH_XY[0], BENCH_XY[1], float(terrain(*BENCH_XY)))
    bench.rotation_euler = (0, 0, 0.0)
    lamp = append_objects(M + "street_lamp_01/street_lamp_01_2k.blend", ["street_lamp_01"])["street_lamp_01"]
    link(lamp); lamp.location = (LAMP_XY[0], LAMP_XY[1], float(terrain(*LAMP_XY)) - 0.02)
    stump = append_objects(M + "tree_stump_01/tree_stump_01_2k.blend", ["tree_stump_01"])["tree_stump_01"]
    link(stump); stump.location = (-1.9, 0.9, float(terrain(-1.9, 0.9)) - 0.05); stump.scale = (0.8, 0.8, 0.8)
    stump.rotation_euler = (0, 0, 1.2)
    rocks = append_objects(M + "rock_moss_set_01/rock_moss_set_01_2k.blend", ["rock_moss_set_01_rock0%d" % i for i in range(1, 7)])
    rock_list = []
    for nm_, loc, s, rz in [("rock_moss_set_01_rock02", (2.3, -0.6), 0.32, 0.3), ("rock_moss_set_01_rock05", (-1.2, -1.1), 0.22, 1.9),
                            ("rock_moss_set_01_rock03", (-3.2, 2.6), 0.45, 0.8), ("rock_moss_set_01_rock01", (3.6, 3.0), 0.5, 2.5)]:
        r = rocks[nm_]
        if r.users_collection:
            r = r.copy()
        link(r); r.location = (loc[0], loc[1], float(terrain(*loc)) + 0.12 * s); r.scale = (s, s, s); r.rotation_euler = (0, 0, rz)
        r.name = "rock_" + nm_[-2:]
        rock_list.append(r)
    for m in lamp.data.materials:
        if m and "glass" in m.name:
            m.node_tree.nodes.clear()
            Nn = m.node_tree.nodes; Ll = m.node_tree.links
            out = Nn.new("ShaderNodeOutputMaterial"); tp = Nn.new("ShaderNodeBsdfTransparent"); tp.inputs[0].default_value = (1, 0.93, 0.8, 1)
            gl = Nn.new("ShaderNodeBsdfGlossy"); gl.inputs["Roughness"].default_value = 0.05
            mx = Nn.new("ShaderNodeMixShader"); mx.inputs[0].default_value = 0.12
            Ll.new(tp.outputs[0], mx.inputs[1]); Ll.new(gl.outputs[0], mx.inputs[2]); Ll.new(mx.outputs[0], out.inputs[0])
        if m and "bulb" in m.name:
            for n in m.node_tree.nodes:
                if n.type == "BSDF_PRINCIPLED":
                    n.inputs["Emission Color"].default_value = (1.0, 0.62, 0.3, 1); n.inputs["Emission Strength"].default_value = 40.0
    # bulb centre
    cow, tri, mi, mats = mesh_world_arrays(lamp)
    bidx = [i for i, n in enumerate(mats) if "bulb" in n]
    sel = np.isin(mi, bidx)
    bulb_c = cow[np.unique(tri[sel])].mean(0) if sel.any() else np.array([LAMP_XY[0], LAMP_XY[1], 3.4])
    log("bulb centre", bulb_c)
    ld = bpy.data.lights.new("lamp_light", "POINT"); ld.energy = 750.0; ld.color = (1.0, 0.66, 0.36); ld.shadow_soft_size = 0.04
    li = link(bpy.data.objects.new("lamp_light", ld)); li.location = Vector(bulb_c)

    # trees
    tree_meshes = {}
    tf = append_objects(M + "fir_tree_01/fir_tree_01_2k.blend", ["fir_tree_01_%s_LOD%d" % (c, l) for c in "abc" for l in (0, 1)])
    ts = append_objects(M + "fir_sapling_medium/fir_sapling_medium_2k.blend", ["fir_sapling_medium_%s_LOD%d" % (c, l) for c in "abc" for l in (0, 1)])
    for k, o in list(tf.items()) + list(ts.items()):
        tree_meshes[k] = o.data
    trees = []
    pts = []
    cand = rng.uniform([-40, -7], [40, 95], size=(20000, 2))
    for c in cand:
        x, y = c
        if np.hypot(x - 0.5, y - 0.3) < 4.2: continue
        if y < 3.0 and abs(x - (-0.2)) < 2.4 + max(0, (y + 9)) * 0.12: continue
        if y < -6.0 and abs(x) < 5: continue
        dmin = 3.6 if y < 15 else 2.8
        if pts and (np.hypot(np.array(pts)[:, 0] - x, np.array(pts)[:, 1] - y) < dmin).any(): continue
        if abs(x) > 8 + (y + 9) * 0.75: continue      # outside the view cone: not needed
        pts.append((x, y))
        if len(pts) >= 330: break
    keys_big = ["fir_tree_01_a_LOD0", "fir_tree_01_b_LOD0", "fir_tree_01_c_LOD0"]
    keys_small = ["fir_sapling_medium_a_LOD0", "fir_sapling_medium_b_LOD0", "fir_sapling_medium_c_LOD0"]
    for i, (x, y) in enumerate(pts):
        small = (rng.random() < (0.65 if y < 14 else 0.35))
        key = keys_small[i % 3] if small else keys_big[i % 3]
        if y > 9: key = key.replace("LOD0", "LOD1")
        o = bpy.data.objects.new("tree_%02d" % i, tree_meshes[key]); link(o)
        s = rng.uniform(0.8, 1.15) if small else rng.uniform(0.6, 0.95)
        o.location = (x, y, float(terrain(x, y)) - 0.05); o.scale = (s, s, s); o.rotation_euler = (0, 0, rng.uniform(0, 6.28))
        o["tree_key"] = key
        trees.append(o)
    # a couple of saplings close to the set for depth
    for i, (x, y, s) in enumerate([(-3.7, 1.8, 0.55), (4.4, 2.2, 0.6), (-5.5, -3.0, 0.7)]):
        key = keys_small[i % 3]
        o = bpy.data.objects.new("sap_%d" % i, tree_meshes[key]); link(o)
        o.location = (x, y, float(terrain(x, y)) - 0.05); o.scale = (s, s, s); o.rotation_euler = (0, 0, i * 2.1)
        o["tree_key"] = key; trees.append(o)
    log("trees", len(trees))

    # camera
    cd = bpy.data.cameras.new("cam"); cd.lens = LENS; cd.sensor_width = 36
    cam = link(bpy.data.objects.new("cam", cd)); sc.camera = cam
    tgt = link(bpy.data.objects.new("cam_target", None)); tgt.location = (0.45, 0.3, 1.5)
    tc_ = cam.constraints.new("TRACK_TO"); tc_.target = tgt; tc_.track_axis = "TRACK_NEGATIVE_Z"; tc_.up_axis = "UP_Y"
    for f in range(1, NF + 1):
        cam.location = Vector(cam_pos((f - 1) / (NF - 1))); cam.keyframe_insert("location", frame=f)
    cd.dof.use_dof = True; cd.dof.focus_object = tgt; cd.dof.aperture_fstop = 3.2
    for fc in cam.animation_data.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"

    # snow objects (filled per frame)
    fm = flake_material(); smat = snow_material("snow_mat"); cmat = snow_material("clump_mat", alpha_from_cov=False)
    points_object("flakes", instance_gn("flake_inst", fm, True))
    points_object("tree_snow", instance_gn("clump_inst", cmat, False))

    # render settings
    cy = sc.cycles
    cy.device = "GPU"; cy.samples = 32; cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.02
    cy.use_denoising = True; cy.denoiser = "OPENIMAGEDENOISE"
    cy.max_bounces = 6; cy.diffuse_bounces = 2; cy.glossy_bounces = 2; cy.transmission_bounces = 4; cy.transparent_max_bounces = 24
    cy.caustics_reflective = False; cy.caustics_refractive = False
    cy.sample_clamp_indirect = 5.0
    sc.render.use_persistent_data = True
    sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = 1.15
    sc.view_layers[0].use_pass_mist = True
    w.mist_settings.start = 5.0; w.mist_settings.depth = 60.0; w.mist_settings.falloff = "QUADRATIC"
    sc.use_nodes = True
    nt = sc.node_tree; nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers"); co = nt.nodes.new("CompositorNodeComposite")
    mx = nt.nodes.new("CompositorNodeMixRGB"); mx.inputs[2].default_value = (0.105, 0.12, 0.17, 1)
    mm = nt.nodes.new("CompositorNodeMath"); mm.operation = "MULTIPLY"; mm.inputs[1].default_value = 1.0
    nt.links.new(rl.outputs["Mist"], mm.inputs[0]); nt.links.new(mm.outputs[0], mx.inputs[0])
    nt.links.new(rl.outputs["Image"], mx.inputs[1])
    gl = nt.nodes.new("CompositorNodeGlare"); gl.glare_type = "FOG_GLOW"
    try:
        gl.inputs["Threshold"].default_value = 2.0; gl.inputs["Strength"].default_value = 0.4; gl.inputs["Size"].default_value = 0.6
    except Exception as e:
        log("glare settings", e)
        try:
            gl.quality = "HIGH"; gl.threshold = 2.0; gl.size = 8; gl.mix = -0.6
        except Exception as e2:
            log("glare settings 2", e2)
    nt.links.new(mx.outputs[0], gl.inputs[0]); nt.links.new(gl.outputs[0], co.inputs[0])
    sc.render.film_transparent = False
    return dict(bench=bench, lamp=lamp, stump=stump, rocks=rock_list, trees=trees, cam=cam, smat=smat)


# ----------------------------------------------------------------------------------------------- support grids
def support_grid(obj, d):
    cow, tri, mi, mats = mesh_world_arrays(obj)
    verts = [Vector(v) for v in cow]
    bvh = BVHTree.FromPolygons(verts, tri.tolist())
    mn = cow.min(0); mx = cow.max(0)
    xs = np.arange(mn[0] - d, mx[0] + d, d); ys = np.arange(mn[1] - d, mx[1] + d, d)
    Lmax = 5
    Z = np.full((Lmax, len(xs), len(ys)), np.nan, np.float32); NZ = np.zeros_like(Z)
    top = mx[2] + 0.2
    down = Vector((0, 0, -1))
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            z0 = top; l = 0
            while l < Lmax:
                hit, nrm, idx, dist = bvh.ray_cast(Vector((x, y, z0)), down, 20.0)
                if hit is None: break
                if nrm.z > 0:     # only upward facing hits are supports (downward faces = undersides)
                    if l == 0 or Z[l - 1, i, j] - hit.z > 0.015:
                        Z[l, i, j] = hit.z; NZ[l, i, j] = nrm.z; l += 1
                z0 = hit.z - 0.004
    return dict(name=obj.name, x0=xs[0], y0=ys[0], d=d, Z=Z, NZ=NZ, nx=len(xs), ny=len(ys))


def tree_profiles(trees):
    prof = {}
    for o in trees:
        k = o["tree_key"]
        if k in prof: continue
        me = o.data
        co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
        zb = np.arange(0, co[:, 2].max() + 0.5, 0.5)
        r = np.hypot(co[:, 0], co[:, 1])
        pr = np.zeros(len(zb))
        b = np.clip((co[:, 2] / 0.5).astype(int), 0, len(zb) - 1)
        for i in range(len(zb)):
            rr = r[b == i]
            pr[i] = np.percentile(rr, 80) if len(rr) > 30 else 0.0
        pr = np.convolve(pr, np.ones(3) / 3, mode="same")
        prof[k] = pr.astype(np.float32)
    return prof


# ----------------------------------------------------------------------------------------------- simulation
class World:
    def __init__(self, grids, trees, prof):
        self.grids = grids
        self.tx = np.array([o[0] for o in trees]); self.ty = np.array([o[1] for o in trees])
        self.tz = np.array([o[2] for o in trees]); self.ts = np.array([o[3] for o in trees])
        keys = sorted(prof); self.keys = keys
        self.tk = np.array([keys.index(o[4]) for o in trees])
        mlen = max(len(prof[k]) for k in keys)
        self.prof = np.zeros((len(keys), mlen), np.float32)
        for i, k in enumerate(keys): self.prof[i, :len(prof[k])] = prof[k]
        # tree lookup grid (0.5 m)
        self.tg0 = np.array([-45.0, -20.0]); self.tgd = 0.5
        nx, ny = 200, 260
        best = np.full((nx, ny), 9e9); tid = np.full((nx, ny), -1, np.int32)
        cx = self.tg0[0] + (np.arange(nx) + 0.5) * self.tgd; cy = self.tg0[1] + (np.arange(ny) + 0.5) * self.tgd
        CX, CY = np.meshgrid(cx, cy, indexing="ij")
        for t in range(len(trees)):
            rmax = self.prof[self.tk[t]].max() * self.ts[t] + 0.4
            dd = np.hypot(CX - self.tx[t], CY - self.ty[t]) / rmax
            m = (dd < 1) & (dd < best)
            best[m] = dd[m]; tid[m] = t
        self.tid = tid
        self.lam = 0.45  # capture rate per metre of fall inside the canopy

    def step(self, P, V, vt, ph, fq, amp, t, dt):
        """advance particles one substep; returns (P0, P1, V)"""
        k = (G / vt)[:, None]
        W = wind(P, t)
        g = np.array([0, 0, -G])
        V = (V + dt * (g + k * W)) / (1 + k * dt)
        fl = np.stack([np.cos(6.283 * fq * t + ph), np.sin(6.283 * fq * t + 1.3 * ph), 0.0 * ph], 1) * amp[:, None]
        P1 = P + (V + fl) * dt
        return P1, V

    def collide(self, P0, P1, rand):
        """returns kind (0 none, 1 ground, 2 object, 3 tree, 4 object-steep), hz, extra index arrays"""
        n = len(P1)
        hz = np.full(n, -np.inf); kind = np.zeros(n, np.int8); gi = np.full(n, -1, np.int32); ci = np.full(n, -1, np.int64)
        for g_i, g in enumerate(self.grids):
            ix = np.rint((P1[:, 0] - g["x0"]) / g["d"]).astype(np.int64); iy = np.rint((P1[:, 1] - g["y0"]) / g["d"]).astype(np.int64)
            m = (ix >= 0) & (ix < g["nx"]) & (iy >= 0) & (iy < g["ny"]) & (P1[:, 2] < g["zmax"])
            if not m.any(): continue
            idx = np.nonzero(m)[0]
            zl = g["Z"][:, ix[idx], iy[idx]]  # (L, M)
            cond = (zl <= P0[idx, 2][None]) & (zl > P1[idx, 2][None])
            zc = np.where(cond, zl, -np.inf)
            lbest = np.argmax(zc, 0); zb = zc[lbest, np.arange(len(idx))]
            better = zb > hz[idx]
            sel = idx[better]
            hz[sel] = zb[better]; gi[sel] = g_i
            ci[sel] = (lbest[better] * g["nx"] + ix[sel]) * g["ny"] + iy[sel]
            nzv = g["NZ"][lbest[better], ix[sel], iy[sel]]
            kind[sel] = np.where(nzv > 0.5, 2, 4)
        hg = terrain(P1[:, 0], P1[:, 1])
        mg = (P1[:, 2] <= hg) & (hg > hz)
        kind[mg] = 1; hz[mg] = hg[mg]
        # porous canopies
        free = kind == 0
        ix = ((P1[:, 0] - self.tg0[0]) / self.tgd).astype(np.int64); iy = ((P1[:, 1] - self.tg0[1]) / self.tgd).astype(np.int64)
        m = free & (ix >= 0) & (ix < self.tid.shape[0]) & (iy >= 0) & (iy < self.tid.shape[1])
        idx = np.nonzero(m)[0]
        t = self.tid[ix[idx], iy[idx]]
        ok = t >= 0
        idx = idx[ok]; t = t[ok]
        if len(idx):
            zr = (P1[idx, 2] - self.tz[t]) / self.ts[t]
            zb = np.clip((zr / 0.5).astype(np.int64), 0, self.prof.shape[1] - 1)
            rmax = self.prof[self.tk[t], zb] * self.ts[t]
            r = np.hypot(P1[idx, 0] - self.tx[t], P1[idx, 1] - self.ty[t])
            inside = (r < rmax) & (zr > 0.3)
            dz = np.abs(P0[idx, 2] - P1[idx, 2])
            dens = 1.0 - (r / np.maximum(rmax, 1e-3)) ** 2 * 0.5
            cap = inside & (rand[idx] < 1 - np.exp(-self.lam * dens * dz))
            sel = idx[cap]
            kind[sel] = 3; gi[sel] = t[cap]; hz[sel] = P1[sel, 2]
        return kind, hz, gi, ci


def new_particles(n, xy, z, wscale=1.0):
    P = np.concatenate([xy, z[:, None]], 1)
    vt = rng.uniform(0.75, 1.3, n)
    V = np.zeros((n, 3)); V[:, 0] = WBASE[0]; V[:, 1] = WBASE[1]; V[:, 2] = -vt
    ph = rng.uniform(0, 6.283, n); fq = rng.uniform(0.6, 2.2, n); amp = rng.uniform(0.04, 0.2, n)
    return P, V, vt, ph, fq, amp


def rho_landing(x, y):
    """target sample density (particles per m2 of landing area) - importance sampling, weight = 1/rho"""
    ix = np.clip(np.searchsorted(GX, x), 1, len(GX) - 1); iy = np.clip(np.searchsorted(GY, y), 1, len(GY) - 1)
    area = (GX[ix] - GX[ix - 1]) * (GY[iy] - GY[iy - 1])
    r = 14.0 / area
    boost = (x > -2.6) & (x < 3.0) & (y > -1.6) & (y < 1.4)
    r = np.where(boost, np.maximum(r, 42000.0), r)
    boost2 = (np.hypot(x + 3.2, y - 2.6) < 1.0) | (np.hypot(x - 3.6, y - 3.0) < 1.1)
    r = np.where(boost2, np.maximum(r, 22000.0), r)
    return np.minimum(r, 60000.0)


def sample_deposit_particles(n_target_scale=1.0):
    # sample landing-estimate points from rho via a coarse lattice
    cx = np.arange(-45, 45, 0.1) + 0.05; cy = np.arange(-10, 100, 0.1) + 0.05
    CX, CY = np.meshgrid(cx, cy, indexing="ij")
    R = rho_landing(CX.ravel(), CY.ravel()) * n_target_scale
    cnt = rng.poisson(R * 0.01)
    tot = cnt.sum()
    cell = np.repeat(np.arange(len(R)), cnt)
    px = CX.ravel()[cell] + rng.uniform(-0.05, 0.05, tot); py = CY.ravel()[cell] + rng.uniform(-0.05, 0.05, tot)
    w = 1.0 / R[cell]
    z0 = rng.uniform(0.0, 11.0, tot)
    h = terrain(px, py)
    hgt = np.maximum(z0 - h, 0)
    # shift the start upwind so that the expected landing point is (px, py)
    x0 = px - WBASE[0] * hgt / 1.0; y0 = py - WBASE[1] * hgt / 1.0
    keep = z0 > h + 0.02
    return np.stack([x0, y0], 1)[keep], z0[keep], w[keep]


def _dep_chunk(args):
    global rng
    seed, xy, z0, w = args
    rng = np.random.default_rng(seed)
    with open(CACHE + "/world.pkl", "rb") as fh:
        world = World(*pickle.load(fh))
    ev = {1: [], 2: [], 3: []}
    N = len(z0)
    for c0 in [0]:
        sl = slice(0, N)
        P, V, vt, ph, fq, amp = new_particles(len(z0[sl]), xy[sl], z0[sl])
        W = w[sl].copy(); ids = np.arange(len(W))
        for f in range(1, NF + 1):
            for s in range(SUB):
                t = (f - 1) * DT + (s + 1) * DT / SUB
                P1, V = world.step(P, V, vt, ph, fq, amp, t, DT / SUB)
                kind, hz, gi, ci = world.collide(P, P1, rng.random(len(P1)))
                hit = kind > 0
                if hit.any():
                    hi = np.nonzero(hit)[0]
                    for kk in (1, 2, 3):
                        mk = hi[kind[hi] == kk]
                        if len(mk):
                            if kk == 1:
                                ix = np.clip(np.searchsorted((GX[1:] + GX[:-1]) / 2, P1[mk, 0]), 0, len(GX) - 1)
                                iy = np.clip(np.searchsorted((GY[1:] + GY[:-1]) / 2, P1[mk, 1]), 0, len(GY) - 1)
                                inb = (P1[mk, 0] > GX[0]) & (P1[mk, 0] < GX[-1]) & (P1[mk, 1] > GY[0]) & (P1[mk, 1] < GY[-1])
                                ev[1].append(np.stack([np.full(inb.sum(), f), iy[inb] * len(GX) + ix[inb], W[mk][inb]], 1))
                            elif kk == 2:
                                ev[2].append(np.stack([np.full(len(mk), f), gi[mk], ci[mk], W[mk]], 1))
                            else:
                                ev[3].append(np.stack([np.full(len(mk), f), gi[mk], P1[mk, 0], P1[mk, 1], P1[mk, 2], W[mk]], 1))
                    keep = ~hit
                    P, V, vt, ph, fq, amp, W = P1[keep], V[keep], vt[keep], ph[keep], fq[keep], amp[keep], W[keep]
                else:
                    P = P1
            if len(P) == 0: break
    out = {}
    for kk in ev:
        out[kk] = np.concatenate(ev[kk], 0) if ev[kk] else np.zeros((0, 3 if kk == 1 else (4 if kk == 2 else 6)))
    return out


def run_deposit_sim():
    import multiprocessing as mp
    xy, z0, w = sample_deposit_particles(QUICK)
    N = len(z0); log("deposit particles", N)
    K = 120
    jobs = [(1000 + i, xy[i::K], z0[i::K], w[i::K]) for i in range(K)]
    with mp.get_context("fork").Pool(60) as pool:
        res = pool.map(_dep_chunk, jobs)
    out = {kk: np.concatenate([r[kk] for r in res], 0) for kk in (1, 2, 3)}
    return out


def cam_matrices():
    sc = bpy.context.scene; cam = sc.camera
    mats = []
    for f in range(1, NF + 1):
        sc.frame_set(f)
        mats.append(np.array(cam.matrix_world))
    return np.array(mats)


def _flake_part(args):
    """visible falling snow: same physics, a box around the view with continuous inflow at the top."""
    global rng
    part, npart = args
    rng = np.random.default_rng(500 + part)
    with open(CACHE + "/world.pkl", "rb") as fh:
        world = World(*pickle.load(fh))
    cams = np.load(CACHE + "/cams.npy")
    box = np.array([[-24.0, 21.0], [-12.0, 34.0], [0.0, 11.0]])
    dens = 30.0 * FLAKEQ / npart
    tanh = 18.0 / LENS * 1.12; tanv = tanh * RES[1] / RES[0] * 1.05
    vol = np.prod(box[:, 1] - box[:, 0])
    n0 = int(dens * vol)
    xy = rng.uniform(box[:2, 0], box[:2, 1], size=(n0, 2)); z = rng.uniform(box[2, 0], box[2, 1], n0)
    P, V, vt, ph, fq, amp = new_particles(n0, xy, z)
    D = rng.lognormal(np.log(0.0055), 0.45, n0).clip(0.002, 0.014)
    area = (box[0, 1] - box[0, 0]) * (box[1, 1] - box[1, 0])
    for f in range(1, NF + 1):
        for s in range(SUB):
            t = (f - 1) * DT + (s + 1) * DT / SUB
            P1, V = world.step(P, V, vt, ph, fq, amp, t, DT / SUB)
            kind, hz, gi, ci = world.collide(P, P1, rng.random(len(P1)))
            keep = (kind == 0) & (P1[:, 0] > box[0, 0] - 2) & (P1[:, 0] < box[0, 1] + 4) & (P1[:, 1] > box[1, 0] - 2) & (P1[:, 1] < box[1, 1] + 4)
            P, V, vt, ph, fq, amp, D = P1[keep], V[keep], vt[keep], ph[keep], fq[keep], amp[keep], D[keep]
            # inflow through the top: flux = density * fall speed * area
            nin = rng.poisson(dens * 1.0 * area * DT / SUB)
            xy = rng.uniform(box[:2, 0], box[:2, 1], size=(nin, 2)); z = box[2, 1] - rng.uniform(0, 1.0 * DT / SUB, nin)
            p2 = new_particles(nin, xy, z)
            P = np.concatenate([P, p2[0]]); V = np.concatenate([V, p2[1]]); vt = np.concatenate([vt, p2[2]])
            ph = np.concatenate([ph, p2[3]]); fq = np.concatenate([fq, p2[4]]); amp = np.concatenate([amp, p2[5]])
            D = np.concatenate([D, rng.lognormal(np.log(0.0055), 0.45, nin).clip(0.002, 0.014)])
        # cull to the camera frustum
        Mw = cams[f - 1]; R = Mw[:3, :3]; T = Mw[:3, 3]
        pc = (P - T) @ R
        dz = -pc[:, 2]
        m = (dz > 0.12) & (dz < 45) & (np.abs(pc[:, 0]) < dz * tanh + 0.05) & (np.abs(pc[:, 1]) < dz * tanv + 0.05)
        # thin out only the far flakes (beyond 14 m) - they become faint grain
        far = dz > 14.0
        hsh = (np.abs(np.sin(ph * 12.9898 + fq * 78.233)) * 43758.5453) % 1.0
        m &= ~far | (hsh < (14.0 / np.maximum(dz, 1e-3)) ** 2)
        np.save(CACHE + "/flakes/%04d_%02d.npy" % (f, part), np.concatenate([P[m], V[m], D[m, None] * 0.5, dz[m, None]], 1).astype(np.float32))
        if f % 80 == 0 and part == 0:
            log("flake frame", f, "airborne", len(P), "visible", int(m.sum()))
    return 0


def run_flake_sim():
    import multiprocessing as mp
    os.makedirs(CACHE + "/flakes", exist_ok=True)
    NP = 24
    with mp.get_context("fork").Pool(NP) as pool:
        pool.map(_flake_part, [(i, NP) for i in range(NP)])


def build():
    os.makedirs(OUT, exist_ok=True); os.makedirs(CACHE, exist_ok=True)
    t0 = time.time()
    S = build_scene()
    grids = []
    for o, d in [(S["bench"], 0.02), (S["lamp"], 0.02), (S["stump"], 0.025)] + [(r, 0.03) for r in S["rocks"]]:
        g = support_grid(o, d); g["zmax"] = np.nanmax(g["Z"]) + 0.01 if np.isfinite(g["Z"]).any() else -1
        grids.append(g); log("grid", g["name"], g["nx"], g["ny"], "valid cells", int(np.isfinite(g["Z"]).sum()))
    prof = tree_profiles(S["trees"])
    tl = [(o.location.x, o.location.y, o.location.z, o.scale.x, o["tree_key"]) for o in S["trees"]]
    with open(CACHE + "/world.pkl", "wb") as fh:
        pickle.dump((grids, tl, prof), fh)
    cams = cam_matrices()
    np.save(CACHE + "/cams.npy", cams)
    log("setup done", time.time() - t0)
    import subprocess
    r = subprocess.run([PY, ROOT + "/make_scene.py", "sim"], env=dict(os.environ))
    assert r.returncode == 0
    with open(CACHE + "/events.pkl", "rb") as fh:
        ev = pickle.load(fh)
    log("deposit sim done", time.time() - t0, {k: len(v) for k, v in ev.items()})
    # tree snow clumps: subsample the captures that happened on trees near the camera, snap them onto the tree mesh
    e3 = ev[3]
    near = np.hypot(e3[:, 2], e3[:, 3] + 6) < 30 if len(e3) else np.zeros(0, bool)
    e3 = e3[near]
    # weight-proportional subsampling to ~45k clumps
    if len(e3):
        p = e3[:, 5] / e3[:, 5].sum() * 120000
        e3 = e3[rng.random(len(e3)) < p]
    bvhs = {}
    clump = []
    for t in np.unique(e3[:, 1]).astype(int) if len(e3) else []:
        o = S["trees"][t]
        k = o["tree_key"]
        if k not in bvhs:
            me = o.data; me.calc_loop_triangles()
            co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
            tri = np.empty(len(me.loop_triangles) * 3, np.int32); me.loop_triangles.foreach_get("vertices", tri)
            bvhs[k] = BVHTree.FromPolygons([Vector(v) for v in co], tri.reshape(-1, 3).tolist())
        Mi = o.matrix_world.inverted(); Mw = o.matrix_world
        for row in e3[e3[:, 1] == t]:
            loc, nrm, idx, dist = bvhs[k].find_nearest(Mi @ Vector(row[2:5]), 1.0)
            if loc is None: continue
            pw = Mw @ loc
            clump.append((row[0], pw.x, pw.y, pw.z + 0.008))
    clump = np.array(clump, np.float32).reshape(-1, 4)
    # calibrate the volume per unit weight from the open ground (no shelter) at the last frame
    e1 = ev[1]
    nx, ny = len(GX), len(GY)
    ax = np.gradient(GX); ay = np.gradient(GY)
    area = (ay[:, None] * ax[None, :]).ravel()
    vol = np.bincount(e1[:, 1].astype(np.int64), e1[:, 2], minlength=nx * ny)
    XX, YY = np.meshgrid(GX, GY)
    openm = ((np.abs(XX + 0.8) < 1.2) & (YY > -4.5) & (YY < -1.5)).ravel()
    dens_open = (vol[openm] / area[openm]).mean()
    vscale = TARGET_OPEN_DEPTH / dens_open
    log("volume scale", vscale, "open raw", dens_open)
    np.savez_compressed(CACHE + "/deposit.npz", e1=e1.astype(np.float32), e2=ev[2].astype(np.float64), clump=clump, vscale=vscale)
    with open(CACHE + "/grids.pkl", "wb") as fh:
        pickle.dump(grids, fh)
    # shells for object snow
    for g in grids:
        make_shell(g, S["smat"])
    apply_frame(NF, init=True)
    add_handler()
    bpy.ops.wm.save_as_mainfile(filepath=OUT + "/scene.blend")
    log("saved scene", time.time() - t0)


# ----------------------------------------------------------------------------------------------- object snow shells
def shell_topology(g):
    Z = g["Z"]; NZ = g["NZ"]; L_, nx, ny = Z.shape
    valid = np.isfinite(Z) & (NZ > 0.5)
    vid = np.full(Z.shape, -1, np.int64)
    vid[valid] = np.arange(valid.sum())
    faces = []
    for l in range(L_):
        for dl in range(L_):  # allow neighbours on different layer indices if heights match
            pass
    # quads on the same layer index
    for l in range(L_):
        a = vid[l, :-1, :-1]; b = vid[l, 1:, :-1]; c = vid[l, 1:, 1:]; d = vid[l, :-1, 1:]
        za = Z[l, :-1, :-1]; zb = Z[l, 1:, :-1]; zc = Z[l, 1:, 1:]; zd = Z[l, :-1, 1:]
        ok = (a >= 0) & (b >= 0) & (c >= 0) & (d >= 0)
        zz = np.stack([za, zb, zc, zd]); ok &= (np.nanmax(zz, 0) - np.nanmin(zz, 0)) < 0.035
        faces.append(np.stack([a[ok], b[ok], c[ok], d[ok]], 1))
    faces = np.concatenate(faces)
    used = np.zeros(valid.sum(), bool); used[faces.ravel()] = True
    inc = np.bincount(faces.ravel(), minlength=valid.sum())
    li, xi, yi = np.nonzero(valid)
    return valid, vid, faces, inc, (li, xi, yi)


def make_shell(g, mat):
    valid, vid, faces, inc, (li, xi, yi) = shell_topology(g)
    verts = np.stack([g["x0"] + xi * g["d"], g["y0"] + yi * g["d"], g["Z"][li, xi, yi] + 0.002], 1)
    me = make_grid_mesh("snow_" + g["name"], verts, faces)
    set_attr(me, "cov", np.zeros(len(verts)))
    o = link(bpy.data.objects.new("snow_" + g["name"], me))
    me.materials.append(mat)
    o.visible_shadow = True


# ----------------------------------------------------------------------------------------------- per-frame update
_C = {}


def load_cache():
    if _C: return _C
    d = np.load(CACHE + "/deposit.npz")
    _C["e1"] = d["e1"]; _C["e2"] = d["e2"]; _C["clump"] = d["clump"]; _C["vscale"] = float(d["vscale"])
    with open(CACHE + "/grids.pkl", "rb") as fh:
        _C["grids"] = pickle.load(fh)
    for g in _C["grids"]:
        g["topo"] = shell_topology(g)
    ax = np.gradient(GX); ay = np.gradient(GY)
    _C["area"] = (ay[:, None] * ax[None, :]).ravel()
    XX, YY = np.meshgrid(GX, GY)
    _C["base"] = np.stack([XX.ravel(), YY.ravel(), terrain(XX, YY).ravel()], 1)
    _C["cams"] = np.load(CACHE + "/cams.npy")
    return _C


def blur2(a, n=1):
    for _ in range(n):
        b = a.copy()
        b[1:-1] = 0.25 * a[:-2] + 0.5 * a[1:-1] + 0.25 * a[2:]
        c = b.copy()
        c[:, 1:-1] = 0.25 * b[:, :-2] + 0.5 * b[:, 1:-1] + 0.25 * b[:, 2:]
        a = c
    return a


def smooth01(x):
    x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


def ground_depth(f):
    C = load_cache(); e1 = C["e1"]
    m = e1[:, 0] <= f
    nx, ny = len(GX), len(GY)
    vol = np.bincount(e1[m, 1].astype(np.int64), e1[m, 2].astype(np.float64), minlength=nx * ny)
    dep = (vol * C["vscale"]) / C["area"]
    dep = blur2(dep.reshape(ny, nx), 1).ravel()
    return dep


def object_depth(gi, f):
    C = load_cache(); g = C["grids"][gi]; e2 = C["e2"]
    m = (e2[:, 0] <= f) & (e2[:, 1] == gi)
    L_, nx, ny = g["Z"].shape
    vol = np.bincount(e2[m, 2].astype(np.int64), e2[m, 3], minlength=L_ * nx * ny).reshape(L_, nx, ny)
    valid, vid, faces, inc, (li, xi, yi) = g["topo"]
    dep = vol[li, xi, yi] * C["vscale"] / (g["d"] ** 2)
    # smoothing over the connected shell (mass preserving neighbour averaging, 2 passes)
    nv = len(dep)
    e = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 3]], faces[:, [3, 0]]])
    e = np.unique(np.sort(e, 1), axis=0)
    for _ in range(2):
        s = np.bincount(e[:, 0], dep[e[:, 1]], nv) + np.bincount(e[:, 1], dep[e[:, 0]], nv)
        c = np.bincount(e[:, 0], minlength=nv) + np.bincount(e[:, 1], minlength=nv)
        dep = (dep + s) / (1 + c)
    # edges: snow thins to zero at the rim of each support surface (rounded cushion, no floating sheet)
    rim = (inc < 4).astype(float)
    near = np.bincount(e[:, 0], rim[e[:, 1]], nv) + np.bincount(e[:, 1], rim[e[:, 0]], nv)
    fac = np.where(inc < 4, 0.15, np.where(near > 0, 0.6, 1.0))
    return dep, dep * fac, (li, xi, yi)


def apply_frame(f, init=False):
    C = load_cache()
    sc = bpy.context.scene
    # ground
    dep = ground_depth(f)
    gme = bpy.data.objects["ground"].data
    P = C["base"].copy(); P[:, 2] += dep * 0.9
    gme.vertices.foreach_set("co", P.astype(np.float32).ravel())
    set_attr(gme, "cov", smooth01(dep / DFULL))
    gme.update()
    # object shells
    for gi, g in enumerate(C["grids"]):
        o = bpy.data.objects.get("snow_" + g["name"])
        if o is None: continue
        dep_raw, dep_s, (li, xi, yi) = object_depth(gi, f)
        P = np.stack([g["x0"] + xi * g["d"], g["y0"] + yi * g["d"], g["Z"][li, xi, yi] + 0.0015 + dep_s], 1)
        o.data.vertices.foreach_set("co", P.astype(np.float32).ravel())
        set_attr(o.data, "cov", smooth01(dep_raw / DFULL))
        o.data.update()
    # tree snow clumps (each one = snow caught by the canopy at that place and time)
    cl = C["clump"]; m = cl[:, 0] <= f
    n = int(m.sum())
    sz = (0.013 + 0.016 * ((np.arange(n) * 0.618) % 1.0)).astype(np.float32)
    fill_points(bpy.data.objects["tree_snow"], cl[m, 1:4], {"size": ("FLOAT", sz)})
    # falling flakes
    import glob
    F = np.concatenate([np.load(p) for p in sorted(glob.glob(CACHE + "/flakes/%04d_*.npy" % f))], 0)
    P, V, r, dz = F[:, :3], F[:, 3:6], F[:, 6], F[:, 7]
    px = dz * (36.0 / LENS) / RES[0]          # metres per pixel at that distance
    rmin = 0.6 * px
    op = np.clip((r / np.maximum(rmin, 1e-6)) ** 2, 0.08, 1.0)
    rr = np.maximum(r, rmin)
    fill_points(bpy.data.objects["flakes"], P, {"size": ("FLOAT", rr), "vel": ("FLOAT_VECTOR", V), "opacity": ("FLOAT", op)})
    return dep


HANDLER = '''# re-applies the simulated snow state (flakes, deposit depths, tree snow) for the current frame
import bpy, sys
def _snow_frame(scene, *args):
    g = {"__name__": "snow_lib"}
    if "snow_lib" not in bpy.app.driver_namespace:
        sys_argv = sys.argv; sys.argv = ["x", "--", "lib"]
        exec(open("%s/make_scene.py").read(), g); sys.argv = sys_argv
        bpy.app.driver_namespace["snow_lib"] = g
    bpy.app.driver_namespace["snow_lib"]["apply_frame"](scene.frame_current)
bpy.app.handlers.frame_change_pre[:] = [h for h in bpy.app.handlers.frame_change_pre if h.__name__ != "_snow_frame"]
bpy.app.handlers.frame_change_pre.append(_snow_frame)
''' % ROOT


def add_handler():
    t = bpy.data.texts.get("snow_frame_handler.py") or bpy.data.texts.new("snow_frame_handler.py")
    t.clear(); t.write(HANDLER); t.use_module = True


def render(a, b, step):
    sc = bpy.context.scene
    pr = bpy.context.preferences.addons["cycles"].preferences
    pr.compute_device_type = "OPTIX"; pr.get_devices()
    for d in pr.devices:
        d.use = d.type == "OPTIX"
    sc.cycles.device = "GPU"
    if len(argv) > 4:
        sc.cycles.samples = int(argv[4])
    os.makedirs(OUT + "/frames", exist_ok=True)
    for f in (range(a, b + 1, step) if step > 0 else range(a, b - 1, step)):
        fn = OUT + "/frames/%04d.png" % f
        if os.path.exists(fn) or os.path.exists(fn[:-4] + "_tmp.png"): continue
        try:   # claim the frame so that several workers can share one range
            os.close(os.open(fn[:-4] + ".claim", os.O_CREAT | os.O_EXCL))
        except FileExistsError:
            continue
        t0 = time.time()
        sc.frame_set(f)
        apply_frame(f)
        sc.render.filepath = fn[:-4] + "_tmp.png"
        bpy.ops.render.render(write_still=True)
        os.replace(fn[:-4] + "_tmp.png", fn)
        if os.path.exists(fn[:-4] + ".claim"): os.remove(fn[:-4] + ".claim")
        log("frame", f, "%.1fs" % (time.time() - t0))


def sim():
    t0 = time.time()
    ev = run_deposit_sim()
    log("deposit sim", time.time() - t0, {k: len(v) for k, v in ev.items()})
    with open(CACHE + "/events.pkl", "wb") as fh:
        pickle.dump(ev, fh)
    run_flake_sim()
    log("flake sim", time.time() - t0)


if STAGE == "sim":
    sim()
elif STAGE == "handler":
    add_handler(); bpy.ops.wm.save_mainfile()
elif STAGE == "video":
    os.system("ffmpeg -y -loglevel error -framerate 24 -i %s/frames/%%04d.png -c:v libx264 -pix_fmt yuv420p -crf 18 %s/video.mp4" % (OUT, OUT))
elif STAGE == "build":
    build()
elif STAGE == "render":
    render(int(argv[1]), int(argv[2]), int(argv[3]))
