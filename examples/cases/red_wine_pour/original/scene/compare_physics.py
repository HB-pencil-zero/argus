import bpy,os,json,hashlib
r={}
for label,file in [('base','out/scene_base.blend'),('rebake','out/fresh_sim.blend')]:
 bpy.ops.wm.open_mainfile(filepath=os.path.abspath(file));s=bpy.context.scene;s.frame_set(1);rows={}
 for ob in s.objects:
  if ob.type=='MESH' and ob.name.startswith(('WINE •','INFLOW','FLUID INITIAL','COLLISION • Bordeaux')):
   data={'location':list(ob.location),'scale':list(ob.scale),'mesh_sha':hashlib.sha256(str([tuple(round(c,7) for c in v.co) for v in ob.data.vertices]).encode()).hexdigest()}
   for md in ob.modifiers:
    if md.type=='FLUID':
     if md.fluid_type=='DOMAIN':data['domain']={k:getattr(md.domain_settings,k) for k in ['resolution_max','mesh_scale','mesh_particle_radius','mesh_smoothen_pos','mesh_smoothen_neg','flip_ratio','particle_randomness','particle_number','time_scale','timesteps_min','timesteps_max','cfl_condition']}
     if md.fluid_type=='FLOW':data['flow']={k:list(getattr(md.flow_settings,k)) if k=='velocity_coord' else getattr(md.flow_settings,k) for k in ['flow_behavior','surface_distance','velocity_coord','subframes']}
   rows[ob.name]=data
 r[label]=rows
r['identical_main_physics']=r['base']==r['rebake'];json.dump(r,open('out/physics_preservation_audit.json','w'),indent=2);print('IDENTICAL_MAIN_PHYSICS',r['identical_main_physics'])
for name in r['base']:
 if r['base'][name]!=r['rebake'].get(name):print('DIFFERENCE',name,r['base'][name],r['rebake'].get(name))
