import bpy,sys,os,json
sys.path.insert(0,os.getcwd());import make_scene as m
bpy.ops.wm.open_mainfile(filepath=m.BLEND);s=bpy.context.scene
r={'frame_range':[s.frame_start,s.frame_end],'fps':s.render.fps,'resolution':[s.render.resolution_x,s.render.resolution_y],'cycles':{n:getattr(s.cycles,n) for n in ['samples','use_denoising','denoiser','max_bounces','transmission_bounces','glossy_bounces','transparent_max_bounces','volume_bounces']},'color_management':{'view':s.view_settings.view_transform,'look':s.view_settings.look,'exposure':s.view_settings.exposure},'objects':[],'domains':[]}
for ob in s.objects:
 r['objects'].append({'name':ob.name,'origin_m':list(ob.location),'dimensions_m':list(ob.dimensions),'render_hidden':ob.hide_render})
 for md in ob.modifiers:
  if md.type=='FLUID' and md.fluid_type=='DOMAIN':
   d=md.domain_settings;p=bpy.path.abspath(d.cache_directory);r['domains'].append({'name':ob.name,'cache':p,'resolution':d.resolution_max,'mesh_scale':d.mesh_scale,'data_baked':d.has_cache_baked_data,'mesh_baked':d.has_cache_baked_mesh,'mesh_file_count':len(os.listdir(os.path.join(p,'mesh'))),'data_file_count':len(os.listdir(os.path.join(p,'data')))})
json.dump(r,open(os.path.join(m.OUT,'scene_audit.json'),'w'),indent=2)
print(json.dumps({k:v for k,v in r.items() if k!='objects'},indent=2))
