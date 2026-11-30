import bpy,json
from pathlib import Path
R=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(R/'out/f3_base.blend'),load_ui=False)
s=bpy.context.scene
report={'render':{k:getattr(s.cycles,k) for k in ['samples','adaptive_threshold','adaptive_min_samples','max_bounces','volume_bounces','transparent_max_bounces','volume_step_rate']},'objects':[]}
for o in s.objects:
 if o.type=='VOLUME' or o.type=='LIGHT' or any(m.type=='FLUID' for m in o.modifiers):
  rec={'name':o.name,'type':o.type,'location':list(o.location),'dim':list(o.dimensions),'hide_render':o.hide_render}
  if o.type=='VOLUME':
   rec['path']=o.data.filepath;rec['sequence']=[o.data.frame_start,o.data.frame_offset,o.data.frame_duration];rec['material']=[m.name for m in o.data.materials]
  if o.type=='LIGHT':rec.update(energy=o.data.energy,color=list(o.data.color))
  for m in o.modifiers:
   if m.type=='FLUID':
    d=m.domain_settings if m.fluid_type=='DOMAIN' else m.flow_settings
    keys=['resolution_max','cache_directory','use_noise','noise_scale','burning_rate','beta','alpha','vorticity','flame_vorticity','time_scale','dissolve_speed'] if m.fluid_type=='DOMAIN' else ['fuel_amount','surface_distance','volume_density','density','temperature','velocity_coord']
    rec['fluid']={k:list(getattr(d,k)) if k=='velocity_coord' else getattr(d,k) for k in keys}
  report['objects'].append(rec)
(R/'out/f3_audit/scene.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report),flush=True)
