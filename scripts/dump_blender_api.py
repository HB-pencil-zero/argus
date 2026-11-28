"""Run inside Blender 4.5 (background, factory startup): dump RNA property / operator / node-socket names + descriptions.
Usage: blender -b --factory-startup -P scripts/dump_blender_api.py -- argus/search/data/blender45_api.json
(the file read offline by argus/search/api_check.py)."""
import json
import sys
import bpy

out = {"version": bpy.app.version_string, "props": {}, "ops": {}, "types": [], "sockets": {}}
def _all_structs():
    seen, stack = {}, [bpy.types.bpy_struct]
    while stack:
        c = stack.pop()
        for sc in c.__subclasses__():
            if sc.__name__ not in seen:
                seen[sc.__name__] = sc
                stack.append(sc)
    for name in dir(bpy.types):
        seen.setdefault(name, getattr(bpy.types, name, None))
    return seen


STRUCTS = _all_structs()
for name, t in STRUCTS.items():
    rna = getattr(t, "bl_rna", None)
    if rna is None:
        continue
    out["types"].append(name)
    for p in rna.properties:
        if p.identifier == "rna_type":
            continue
        d = out["props"].setdefault(p.identifier, [])
        if len(d) < 6:
            enum = [i.identifier for i in p.enum_items] if p.type == "ENUM" else []
            d.append({"type": name, "desc": (p.description or p.name)[:200], "enum": enum[:30]})
        if p.type == "ENUM":
            out.setdefault("enums", {}).setdefault(p.identifier, set()).update(i.identifier for i in p.enum_items)
    for f in getattr(rna, "functions", []):
        out["props"].setdefault(f.identifier, []).append({"type": name, "desc": "(function) " + (f.description or "")[:160]}) if len(out["props"].get(f.identifier, [])) < 6 else None
for mod in dir(bpy.ops):
    if mod.startswith("_"):
        continue
    for op in dir(getattr(bpy.ops, mod)):
        try:
            rna = getattr(getattr(bpy.ops, mod), op).get_rna_type()
            out["ops"][f"{mod}.{op}"] = (rna.description or "")[:160]
        except Exception:
            out["ops"][f"{mod}.{op}"] = ""
for tree_type, prefix in (("ShaderNodeTree", "ShaderNode"), ("GeometryNodeTree", "GeometryNode"), ("CompositorNodeTree", "CompositorNode")):
    tree = bpy.data.node_groups.new("dump", tree_type)
    for name in out["types"]:
        if not (name.startswith(prefix) or (prefix == "GeometryNode" and name.startswith("FunctionNode"))) or name.endswith("Tree"):
            continue
        if name in ("ShaderNode", "FunctionNode", "GeometryNode", "CompositorNode") or "CustomGroup" in name or "Slots" in name:
            continue
        try:
            n = tree.nodes.new(name)
        except Exception:
            continue
        out["sockets"][name] = {"in": sorted({s.name for s in n.inputs} | {s.identifier for s in n.inputs}),
                                "out": sorted({s.name for s in n.outputs} | {s.identifier for s in n.outputs})}
import bmesh, mathutils
py = set()
for name in out["types"]:
    py.update(a for a in dir(STRUCTS[name]) if not a.startswith("_"))
for modu in (bmesh.types, mathutils, bpy.app, bpy.path, bpy.utils, bpy.props):
    for cname in dir(modu):
        py.add(cname)
        try:
            py.update(a for a in dir(getattr(modu, cname)) if not a.startswith("_"))
        except Exception:
            pass
out["pyattrs"] = sorted(py)
out["enums"] = {k: sorted(v) for k, v in out.get("enums", {}).items()}
json.dump(out, open(sys.argv[sys.argv.index("--") + 1], "w"))
print("RNA dump:", len(out["props"]), "props", len(out["ops"]), "ops", len(out["sockets"]), "nodes")
