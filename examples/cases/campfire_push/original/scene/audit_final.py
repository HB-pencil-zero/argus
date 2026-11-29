import bpy,json,os
from pathlib import Path
R=Path(__file__).resolve().parent;O=R/'out'
bpy.ops.wm.open_mainfile(filepath=str(O/'scene.blend'),load_ui=False);s=bpy.context.scene
report=dict(engine=s.render.engine,device=s.cycles.device,samples=s.cycles.samples,denoising=s.cycles.use_denoising,denoiser=s.cycles.denoiser,view=s.view_settings.view_transform,look=s.view_settings.look,frames=[s.frame_start,s.frame_end],fps=s.render.fps,fps_base=s.render.fps_base,resolution=[s.render.resolution_x,s.render.resolution_y],motion_blur=s.render.use_motion_blur,dof=s.camera.data.dof.use_dof,volume_bounces=s.cycles.volume_bounces,adaptive_threshold=s.cycles.adaptive_threshold,objects=len(s.objects),lights=[],fluids=[],volumes=[],camera=[],asset_examples=[],missing_textures=[])
for o in s.objects:
 if o.type=='LIGHT':report['lights'].append(o.name)
 if o.type=='VOLUME':report['volumes'].append(dict(name=o.name,path=o.data.filepath,start=o.data.frame_start,offset=o.data.frame_offset,duration=o.data.frame_duration))
 for m in o.modifiers:
  if m.type=='FLUID':
   if m.fluid_type=='DOMAIN':report['fluids'].append(dict(name=o.name,type='DOMAIN',domain=m.domain_settings.domain_type,resolution=m.domain_settings.resolution_max,cache=m.domain_settings.cache_directory,offset=m.domain_settings.cache_frame_offset))
   else:report['fluids'].append(dict(name=o.name,type=m.fluid_type,flow=m.flow_settings.flow_type,behavior=m.flow_settings.flow_behavior))
 if o.name in ['Near woodland tree 0','Fire ring moss stone 00','Scanned stump 0','Close left pine trunk framing anchor']:
  report['asset_examples'].append(dict(name=o.name,dimensions=list(o.dimensions),origin=list(o.location)))
for i in [1,80,120,160,240]:
 s.frame_set(i+60);report['camera'].append(dict(output=i,scene=i+60,location=list(s.camera.location),rotation=list(s.camera.rotation_euler)))
for im in bpy.data.images:
 if im.source=='FILE' and not Path(bpy.path.abspath(im.filepath)).exists():report['missing_textures'].append(im.filepath)
assert report['samples']==64 and len(report['lights'])==6 and not report['missing_textures']
assert len([f for f in report['fluids'] if f['type']=='FLOW'])==4
assert report['frames']==[61,300]
(O/'final_scene_audit.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2),flush=True)
