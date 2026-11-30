import bpy,json,sys
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import collision_pipeline as C
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);s=bpy.context.scene
v=bpy.data.objects['Mantaflow VDB playback'];d=bpy.data.objects['Verified Mantaflow collision domain'].modifiers[0].domain_settings
report={'configuration_hash':s['configuration_hash'],'frames':[s.frame_start,s.frame_end],'fps':s.render.fps,'resolution':[s.render.resolution_x,s.render.resolution_y],'device':s.cycles.device,'samples_max':s.cycles.samples,'sampling_time_limit':s.cycles.time_limit,'denoiser':s.cycles.denoiser,'transparent_max_bounces':s.cycles.transparent_max_bounces,'cache_directory':d.cache_directory,'domain_resolution':d.resolution_max,'effector_group':d.effector_group.name,'effectors':len(d.effector_group.objects),'delete_in_obstacle':d.delete_in_obstacle,'volume':{'filepath':v.data.filepath,'frame_start':v.data.frame_start,'duration':v.data.frame_duration,'offset':v.data.frame_offset},'loaded_samples':[]}
for f in [61,180,260,261,262,263,264,300]:
 s.frame_set(f);v.data.grids.load();report['loaded_samples'].append({'scene':f,'delivery':f-60,'grids':[g.name for g in v.data.grids]});assert {'flame','density'}<=set(g.name for g in v.data.grids)
assert report['configuration_hash']==C.CONFIG_HASH and report['effectors']==19 and report['delete_in_obstacle'] and report['transparent_max_bounces']>=24
(R/'out/collision_scene_validation.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
