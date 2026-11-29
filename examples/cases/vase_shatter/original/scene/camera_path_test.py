import bpy,os,sys,json,math
import numpy as np
from mathutils import Vector
scene=bpy.context.scene;cam=scene.camera
cache=np.load('@ARGUS_TMP@/argus_v64_vase_shatter_r1_m1/envelope.npz')
cam.animation_data_clear();cam.data.lens=60.2;cam.data.sensor_fit='HORIZONTAL'
opening=np.array([1.2192557,-3.5217067,.42]);opening_aim=np.array([-.4577443,0,1.12])
impact=np.array([2.056,-3.8926,.42]);impact_aim=np.array([.25,-.10,.18])
sy=36/(1280/720)
def project(p,loc,target,shift):
    rot=np.asarray((Vector(target)-Vector(loc)).to_track_quat('-Z','Y').to_matrix())
    v=(p-loc)@rot;depth=-v[:,2]
    uv=np.column_stack([.5+v[:,0]/depth*60.2/36-shift,.5+v[:,1]/depth*60.2/sy])
    return [float(uv[:,0].min()),float(uv[:,0].max()),float(uv[:,1].min()),float(uv[:,1].max())]
results=[]
for frame in range(1,241):
    t=max(0,min(1,(frame-36)/(80-36)));t=t*t*(3-2*t)
    loc=opening*(1-t)+impact*t
    pan=max(0,min(1,(frame-45)/(80-45)));pan=pan*pan*(3-2*pan)
    target=opening_aim*(1-pan)+impact_aim*pan;shift=.1*(1-t)
    b=project(cache['b'+str(frame)],loc,target,shift)
    results.append({'frame':frame,'bbox':b,'loc':loc.tolist(),'target':target.tolist(),'shift':shift})
print('MIN BOUNDS',np.min([r['bbox'] for r in results],axis=0),'MAX BOUNDS',np.max([r['bbox'] for r in results],axis=0),flush=True)
for r in results:
    if r['frame'] in [1,36,40,49,65,76,80,84,88,100,159,240]:print(r,flush=True)
json.dump(results,open('out/camera_path_initial.json','w'),indent=2)
