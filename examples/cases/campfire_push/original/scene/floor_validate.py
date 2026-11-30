import bpy,json,sys,hashlib,math
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
R=Path(__file__).resolve().parent;O=R/'out'
def snapshot(path):
 bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False);s=bpy.context.scene
 def rec(ob):
  r={'matrix':[list(x) for x in ob.matrix_world],'materials':[m.name for m in ob.data.materials] if ob.type in ['MESH','VOLUME'] else [],'hidden':ob.hide_render}
  if ob.animation_data and ob.animation_data.action:r['curves']=[(fc.data_path,fc.array_index,[(list(k.co),k.interpolation) for k in fc.keyframe_points]) for fc in ob.animation_data.action.fcurves]
  if ob.type=='LIGHT':
   r['light']=[ob.data.energy,list(ob.data.color)]
   if ob.data.animation_data and ob.data.animation_data.action:r['light_curves']=[(fc.data_path,[(list(k.co),k.interpolation) for k in fc.keyframe_points]) for fc in ob.data.animation_data.action.fcurves]
  return r
 s.frame_set(61);bpy.context.view_layer.update()
 obs={ob.name:rec(ob) for ob in s.objects if ob.type in ['LIGHT','CAMERA','VOLUME'] or ob.name.startswith(('Fire ring moss stone','Drifting ember')) or 'mist' in ob.name.lower()}
 cams=[]
 for i in [1,60,120,180,240]:s.frame_set(i+60);bpy.context.view_layer.update();cams.append([i,list(s.camera.location),list(s.camera.rotation_euler),s.camera.data.lens])
 return obs,cams
base,c0=snapshot(O/'floor_base.blend');final,c1=snapshot(O/'scene.blend');differences={k:{'base':v,'final':final.get(k)} for k,v in base.items() if final.get(k)!=v}
s=bpy.context.scene;s.frame_set(180);bpy.context.view_layer.update()
g=bpy.data.objects['Undulating scanned forest floor'];dg=bpy.context.evaluated_depsgraph_get();ge=g.evaluated_get(dg);me=ge.to_mesh()
# Rasterize actual displaced terrain triangles at 720p, testing >=1 cm displacement.
import numpy as np
try:import cv2
except ImportError:cv2=None
pts=[];changed=[]
for i,v in enumerate(me.vertices):
 p=world_to_camera_view(s,s.camera,ge.matrix_world@v.co);pts.append((int(p.x*1280),int((1-p.y)*720),p.z));changed.append(abs(v.co.z-g.data.vertices[i].co.z)>.01)
triangles=[]
for poly in me.polygons:
 ids=list(poly.vertices)
 if any(changed[i] for i in ids) and all(pts[i][2]>0 for i in ids):triangles.append([[pts[i][0],pts[i][1]] for i in ids])
ge.to_mesh_clear()
(O/'floor_projection_polygons.json').write_text(json.dumps(triangles))
paths=[]
for v in bpy.data.volumes:paths.append(v.filepath)
for im in bpy.data.images:
 if im.filepath:paths.append(bpy.path.abspath(im.filepath))
invalid=[p for p in paths if not (str(R) in p or '/assets_scenes/sky/' in p)]
report={'protected_count':len(base),'protected_differences':differences,'camera_path_equal':c0==c1,'invalid_paths':invalid,'settings':{k:getattr(s.cycles,k) for k in ['samples','adaptive_threshold','adaptive_min_samples','volume_bounces','transparent_max_bounces','volume_step_rate']},'scene_frame_range':[s.frame_start,s.frame_end],'resolution':[s.render.resolution_x,s.render.resolution_y],'volume_paths':[v.filepath for v in bpy.data.volumes]}
(O/'floor_preservation.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
