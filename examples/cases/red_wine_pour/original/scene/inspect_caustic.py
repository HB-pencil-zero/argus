import bpy
bpy.ops.object.light_add(type='AREA');d=bpy.context.object.data
print([p.identifier for p in d.bl_rna.properties if any(k in p.identifier for k in ['caus','spec','trans','diff'])]);print([p.identifier for p in d.cycles.bl_rna.properties])
