import bpy
bpy.ops.mesh.primitive_cube_add()
o=bpy.context.object
m=o.modifiers.new('f','FLUID');m.fluid_type='DOMAIN';d=m.domain_settings;d.domain_type='LIQUID'
for p in d.bl_rna.properties:
 if any(k in p.identifier for k in ['cache','mesh','particle','tim','visc','surface','flip','resol','gravity']):
  try: print(p.identifier, getattr(d,p.identifier))
  except:pass
bpy.ops.mesh.primitive_uv_sphere_add();o=bpy.context.object;m=o.modifiers.new('f','FLUID');m.fluid_type='FLOW';d=m.flow_settings
for p in d.bl_rna.properties:
 try: print('FLOW',p.identifier, getattr(d,p.identifier))
 except:pass
