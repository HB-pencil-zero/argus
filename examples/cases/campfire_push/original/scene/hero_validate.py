import bpy,json,hashlib,math
from pathlib import Path
R=Path(__file__).resolve().parent;O=R/'out'
bpy.ops.wm.open_mainfile(filepath=str(O/'scene.blend'),load_ui=False);s=bpy.context.scene
report={'paths':[],'logs':[],'stones':[],'camera':[],'volumes':[],'preserved':{},'settings':{}}
for im in bpy.data.images:
 if im.source=='FILE':
  p=Path(bpy.path.abspath(im.filepath)).resolve();assert str(p).startswith(str(R)) or str(p).startswith('@ARGUS_ASSETS@/sky/'),p
  assert p.exists(),p
for o in s.objects:
 if o.type=='VOLUME':
  p=Path(o.data.filepath).resolve();assert str(p).startswith(str(R)),p
  report['volumes'].append({'name':o.name,'path':str(p),'start':o.data.frame_start,'offset':o.data.frame_offset,'duration':o.data.frame_duration})
 if o.name.startswith('Fractured charred'):report['logs'].append({'name':o.name,'vertices':len(o.data.vertices),'length':o['length_m'],'radius':o['radius_m'],'open_wedges':o['open_end_wedges']})
 if o.name.startswith('Fire ring moss'):report['stones'].append({'name':o.name,'position':list(o.location),'dimensions':list(o.dimensions)})
for i in [1,80,120,160,240]:
 s.frame_set(i+60);report['camera'].append({'output':i,'location':list(s.camera.location),'rotation':list(s.camera.rotation_euler)})
report['settings']={'samples':s.cycles.samples,'threshold':s.cycles.adaptive_threshold,'minimum':s.cycles.adaptive_min_samples,'volume_bounces':s.cycles.volume_bounces,'dof':s.camera.data.dof.use_dof,'motion_blur':s.render.use_motion_blur,'view':s.view_settings.view_transform,'look':s.view_settings.look,'engine':s.render.engine,'device':s.cycles.device}
report['cache_files']=len(list((O/'fire_refined').glob('*.vdb')))
report['cache_hashes']=[hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((O/'fire_refined').glob('*.vdb'))]
assert report['cache_files']==240
bpy.ops.wm.open_mainfile(filepath=str(O/'hero_base.blend'),load_ui=False);s=bpy.context.scene
for row in report['camera']:
 s.frame_set(row['output']+60);assert max(abs(a-b) for a,b in zip(row['location'],s.camera.location))<1e-6
 assert max(abs(a-b) for a,b in zip(row['rotation'],s.camera.rotation_euler))<1e-6
report['preserved']['camera_exact']=True
(O/'hero_validation.json').write_text(json.dumps(report,indent=2));print('HERO VALIDATED')
