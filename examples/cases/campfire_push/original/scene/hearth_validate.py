import bpy,json,hashlib,math
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
R=Path(__file__).resolve().parent;O=R/'out'
def protected(path):
 bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False);s=bpy.context.scene;result={}
 for fr in [61,180,262,300]:
  s.frame_set(fr)
  for o in s.objects:
   if o.type in ['CAMERA','LIGHT'] or 'ember' in o.name.lower() or 'contact grass' in o.name.lower():
    d={'matrix':[list(row) for row in o.matrix_world]}
    if o.type=='LIGHT':d.update(energy=o.data.energy,color=list(o.data.color))
    if o.type=='CAMERA':d.update(lens=o.data.lens,dof=o.data.dof.aperture_fstop)
    result[f'{fr}:{o.name}']=d
 return result
before=protected(O/'forest_set.blend');after=protected(O/'scene.blend');changes=[k for k,v in before.items() if after.get(k)!=v]
s=bpy.context.scene;root=bpy.data.objects['F4 reclined scanned root'];cut=[p for p in root.data.polygons if p.normal.z>.6 and p.center.z>.10 and p.center.xy.length<.36];areas=[]
for fr in [61,180,262,300]:
 s.frame_set(fr);total=0
 for p in cut:
  pts=[world_to_camera_view(s,s.camera,root.matrix_world@root.data.vertices[v].co) for v in p.vertices]
  # Sum projected upper-facing scan triangles, a conservative upper bound (no occlusion).
  total+=abs(sum(a.x*b.y-b.x*a.y for a,b in zip(pts,pts[1:]+pts[:1])))*.5
 areas.append({'output':fr-60,'central_cut_region_projection_upper_bound_percent':total*100})
images=[]
for im in bpy.data.images:
 if im.source=='FILE' and not im.packed_file and im.filepath:
  p=Path(bpy.path.abspath(im.filepath));images.append((im.name,str(p),p.exists()))
cache=Path(s['cache_root']);report={'protected_samples':len(before),'changed_protected_samples':changes,'root_upper_surface_projection':areas,'missing_images':[x for x in images if not x[2]],'volume_paths':[o.data.filepath for o in s.objects if o.type=='VOLUME'],'cache_root':str(cache),'raw_frames':len(list((cache/'raw/data').glob('*.vdb'))),'playback_frames':len(list((cache/'playback').glob('fire_*.vdb'))),'samples':s.cycles.samples,'minimum_samples':s.cycles.adaptive_min_samples,'time_limit':s.cycles.time_limit,'volume_bounces':s.cycles.volume_bounces,'transparent_bounces':s.cycles.transparent_max_bounces,'render_border':s.render.use_border,'resolution':[s.render.resolution_x,s.render.resolution_y],'rollback_objects':len(bpy.data.collections['ROLLBACK original hearth and foreground root'].objects)}
(O/'hearth_scene_validation.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2));assert not changes
