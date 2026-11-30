import bpy,os,json,math
import numpy as np
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
ROOT=os.path.dirname(os.path.abspath(__file__))
scene=bpy.context.scene
cam=scene.camera
shards=[o for o in scene.objects if o.name.startswith('Porcelain shard')]
frames=[1,40,49,65,80,84,88,100,120,159,240]
points={}
boxes={}
local={}
scene.frame_set(1)
graph=bpy.context.evaluated_depsgraph_get()
for obj in shards:
    evaluated=obj.evaluated_get(graph)
    coords=np.empty(len(evaluated.data.vertices)*3,dtype=np.float32)
    evaluated.data.vertices.foreach_get('co',coords)
    local[obj.name]=coords.reshape(-1,3)
for frame in range(1,241):
    scene.frame_set(frame)
    graph=bpy.context.evaluated_depsgraph_get()
    corners=[];vertices=[]
    for obj in shards:
        evaluated=obj.evaluated_get(graph)
        matrix=np.asarray(evaluated.matrix_world)
        corners.append(np.asarray(evaluated.bound_box)@matrix[:3,:3].T+matrix[:3,3])
        if frame in frames:vertices.append(local[obj.name]@matrix[:3,:3].T+matrix[:3,3])
    boxes[frame]=np.concatenate(corners)
    if frame in frames:points[frame]=np.concatenate(vertices)
np.savez_compressed('@ARGUS_TMP@/argus_v64_vase_shatter_r1_m1/envelope.npz',**{'v'+str(f):p for f,p in points.items()},**{'b'+str(f):p for f,p in boxes.items()})
cam.animation_data_clear();cam.data.lens=60.2;cam.data.sensor_fit='HORIZONTAL';cam.data.shift_x=0
aspect=1280/720;sensor_y=cam.data.sensor_width/aspect
H=.64;guess=cam.data.lens*H/(.5*sensor_y)
print('FRONTOPARALLEL INITIAL DISTANCE',guess,flush=True)
# Preserve the baseline azimuth, with modest trial variation to retain the near pier.
def project(p,loc,target,shift=0):
    rot=(Vector(target)-Vector(loc)).to_track_quat('-Z','Y').to_matrix()
    local=(p-np.asarray(loc))@np.asarray(rot)
    z=-local[:,2]
    return np.column_stack([.5+local[:,0]/z*cam.data.lens/36-shift,.5+local[:,1]/z*cam.data.lens/sensor_y])
def bounds(p,loc,target,shift=0):
    uv=project(p,loc,target,shift)
    return [float(uv[:,0].min()),float(uv[:,0].max()),float(uv[:,1].min()),float(uv[:,1].max())]
initial_center=(points[1].min(axis=0)+points[1].max(axis=0))/2
initial_center[2]=1.12
for distance in [3.5,3.7,3.9,4.1]:
    loc=initial_center+np.array([.43,-.903,0])*distance;loc[2]=.42
    b=bounds(points[1],loc,initial_center,.10)
    foreground=bounds(np.array([(-1.775,-1.275,0),(-1.585,-.925,3.3)]),loc,initial_center,.10)
    print('OPENING',distance,'loc',loc.tolist(),'aim',initial_center.tolist(),'bbox',b,'foreground',foreground,flush=True)
# Fit impact and settling jointly, using every frame's conservative evaluated bounds.
post=np.concatenate([boxes[f] for f in range(84,241)])
for distance in [3.8,4.1,4.4,4.7]:
    target=np.array([.25,-.10,.22]);loc=target+np.array([.43,-.903,0])*distance;loc[2]=.42
    b=bounds(post,loc,target,0)
    print('IMPACT',distance,'loc',loc.tolist(),'aim',target.tolist(),'union',b,flush=True)
