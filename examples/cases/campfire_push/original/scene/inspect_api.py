import bpy,json
bpy.ops.mesh.primitive_cube_add();o=bpy.context.object
m=o.modifiers.new('Gas','FLUID');m.fluid_type='DOMAIN';d=m.domain_settings;d.domain_type='GAS'
for p in d.bl_rna.properties:
 if any(s in p.identifier for s in ['burn','flame','noise','vortic','time','cache','adapt','smoke','heat','alpha','beta','resolution']):
  try:print(p.identifier,repr(getattr(d,p.identifier)))
  except:pass
m=o.modifiers.new('flow','FLUID');m.fluid_type='FLOW';f=m.flow_settings
for p in f.bl_rna.properties:
 try:print('FLOW',p.identifier,repr(getattr(f,p.identifier)))
 except:pass
