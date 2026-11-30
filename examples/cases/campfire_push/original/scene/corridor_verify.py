import bpy,json,hashlib
from pathlib import Path
R=Path(__file__).resolve().parent;O=R/'out'
def protected():
 s=bpy.context.scene;rows={}
 for f in [61,120,180,240,300]:
  s.frame_set(f)
  for o in s.objects:
   if o.type in ['CAMERA','LIGHT','VOLUME'] or o.name.startswith(('Drifting ember','Fire ring','Fractured charred','Fire focus')):
    d={'matrix':[round(x,7) for row in o.matrix_world for x in row],'hidden':o.hide_render}
    if o.type=='CAMERA':d.update(lens=o.data.lens,fstop=o.data.dof.aperture_fstop,dof=o.data.dof.use_dof,focus=o.data.dof.focus_object.name)
    if o.type=='LIGHT':d.update(energy=o.data.energy,color=list(o.data.color))
    if o.type=='VOLUME':d.update(start=o.data.frame_start,offset=o.data.frame_offset,duration=o.data.frame_duration)
    rows[f'{f}:{o.name}']=d
 return rows
bpy.ops.wm.open_mainfile(filepath=str(O/'corridor_base.blend'),load_ui=False);a=protected()
bpy.ops.wm.open_mainfile(filepath=str(O/'scene.blend'),load_ui=False);b=protected();changes=[k for k,v in a.items() if b.get(k)!=v]
s=bpy.context.scene
report={'protected_samples':len(a),'changed':changes,'settings':{k:getattr(s.cycles,k) for k in ['samples','adaptive_threshold','adaptive_min_samples','transparent_max_bounces','volume_bounces','volume_step_rate','use_denoising','denoiser']},'resolution':[s.render.resolution_x,s.render.resolution_y], 'view':[s.view_settings.view_transform,s.view_settings.look],'fps':s.render.fps,'motion_blur':s.render.use_motion_blur,'cache_paths':[],'missing_images':[]}
for o in s.objects:
 if o.type=='VOLUME':report['cache_paths'].append(o.data.filepath)
 for m in o.modifiers:
  if m.type=='FLUID' and m.fluid_type=='DOMAIN':report['cache_paths'].append(m.domain_settings.cache_directory)
for im in bpy.data.images:
 if im.source=='FILE' and not im.packed_file and not Path(bpy.path.abspath(im.filepath)).exists():report['missing_images'].append(im.filepath)
(O/'corridor_preservation.json').write_text(json.dumps(report,indent=2));print(report)
