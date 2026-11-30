import bpy,json,os
from pathlib import Path
R=Path(__file__).resolve().parent;O=R/'out';A=Path('@ARGUS_ASSETS@/sky')
bpy.ops.wm.open_mainfile(filepath=str(O/'scene.blend'),load_ui=False);s=bpy.context.scene
bad=[];missing=[]
for im in bpy.data.images:
 if im.source=='FILE':
  p=Path(bpy.path.abspath(im.filepath))
  if not (p.is_relative_to(R) or p.is_relative_to(A)):bad.append(str(p))
  elif not p.exists():missing.append(str(p))
volumes=[];fluids=[]
for o in s.objects:
 if o.type=='VOLUME':volumes.append({'name':o.name,'path':o.data.filepath,'start':o.data.frame_start,'duration':o.data.frame_duration,'offset':o.data.frame_offset})
 for m in o.modifiers:
  if m.type=='FLUID':
   if m.fluid_type=='DOMAIN':
    d=m.domain_settings;fluids.append({'name':o.name,'type':'GAS','resolution':d.resolution_max,'cache':d.cache_directory,'range':[d.cache_frame_start,d.cache_frame_end],'noise':d.use_noise,'modular':d.cache_type})
   else:fluids.append({'name':o.name,'type':m.flow_settings.flow_type,'behavior':m.flow_settings.flow_behavior,'surface_distance':m.flow_settings.surface_distance,'volume_density':m.flow_settings.volume_density})
for v in volumes:
 if not Path(v['path']).is_relative_to(R):bad.append(v['path'])
for f in fluids:
 if 'cache' in f and not Path(f['cache']).is_relative_to(R):bad.append(f['cache'])
report={'engine':s.render.engine,'device':s.cycles.device,'samples':s.cycles.samples,'denoising':s.cycles.use_denoising,'transparent_bounces':s.cycles.transparent_max_bounces,'volume_bounces':s.cycles.volume_bounces,'view':[s.view_settings.view_transform,s.view_settings.look],'motion_blur':s.render.use_motion_blur,'dof':s.camera.data.dof.use_dof,'frame_range':[s.frame_start,s.frame_end],'resolution':[s.render.resolution_x,s.render.resolution_y],'fps':s.render.fps,'volumes':volumes,'fluids':fluids,'forbidden_references':bad,'missing_images':missing}
(O/'f3_final_audit.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2));assert not bad and not missing
