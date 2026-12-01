import bpy, glob, mathutils
A="__ARGUS_ASSETS__/sky/models/"
for f in sorted(glob.glob(A+"*/*.blend")):
    if "sapling" in f or "grass" in f or "dandelion" in f: continue
    with bpy.data.libraries.load(f) as (src, dst):
        dst.objects = src.objects; dst.collections=src.collections
    print("==", f.split("/")[-1], [c.name for c in dst.collections if c])
    for o in dst.objects:
        if o is None or "twig" in o.name or "needle" in o.name or "dead_branch" in o.name: continue
        if o.type=="MESH":
            bb=[o.matrix_world @ mathutils.Vector(c) for c in o.bound_box]
            mn=[min(v[i] for v in bb) for i in range(3)]; mx=[max(v[i] for v in bb) for i in range(3)]
            print("  ", o.name, len(o.data.polygons), "min",[round(x,2) for x in mn],"max",[round(x,2) for x in mx], [m.name for m in o.data.materials if m], [md.type for md in o.modifiers], o.parent.name if o.parent else "")
        else: print("  ", o.name, o.type)
