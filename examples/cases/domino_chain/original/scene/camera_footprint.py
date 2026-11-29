import bpy,json,os
from mathutils import Vector
s=bpy.context.scene;cam=s.camera;W,H=1280,720
report={}
for f in [1,120,240]:
 s.frame_set(f)
 def intersect(x,y):
  ray=cam.matrix_world.to_3x3()@Vector(((x/W-.5)*cam.data.sensor_width/1000,(.5-y/H)*cam.data.sensor_width/1000*H/W,-cam.data.lens/1000))
  return cam.location + ray*(-cam.location.z/ray.z)
 samples=[]
 for y in [400,500,600]:
  for x in [320,640,960]:
   q=intersect(x,y);dx=(intersect(x+1,y)-q).length;dy=(intersect(x,y+1)-q).length
   if abs(q.x)<1.175 and abs(q.y)<.95:samples.append({'pixel':[x,y],'m_per_pixel':[dx,dy],'target_texel_pitch_m':min(dx,dy)/2})
 report[str(f)]=samples
json.dump(report,open('out/camera_footprint.json','w'),indent=2);print(report)
