import bpy
for me in bpy.data.meshes:
    if 'Nurbs' in me.name or 'fir' in me.name.lower():
        print(me.name, len(me.polygons), [(a.name,a.domain,a.data_type) for a in me.attributes], [u.name for u in me.uv_layers], [m.name for m in me.materials])
