import bpy, math, json, os
from mathutils import Vector
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
s=bpy.context.scene;s.frame_end=240;s.render.fps=24
# 300+ real dominoes, 50 x 25 x 8 mm
H=.05; W=.025; T=.008; step=.028
pts=[]; th=0.; turns=3.5; a=.08; b=.62/(turns*2*math.pi)
while th<turns*2*math.pi:
 r=a+b*th; p=Vector((r*math.cos(th),r*math.sin(th),0)); tangent=Vector((b*math.cos(th)-r*math.sin(th),b*math.sin(th)+r*math.cos(th),0)).normalized();pts.append((p,math.atan2(tangent.y,tangent.x)));th+=step/math.sqrt(r*r+b*b)
def cube(name,loc,dim):
 bpy.ops.mesh.primitive_cube_add(size=1,location=loc);o=bpy.context.object;o.name=name;o.dimensions=dim;bpy.ops.object.transform_apply(location=False,rotation=False,scale=True);return o
def rb(o,typ='ACTIVE',shape='BOX'):
 bpy.context.view_layer.objects.active=o;bpy.ops.rigidbody.object_add();o.rigid_body.type=typ;o.rigid_body.collision_shape=shape;o.rigid_body.use_margin=True;o.rigid_body.collision_margin=.0002;o.rigid_body.friction=.48;o.rigid_body.restitution=.02
floor=cube('table',(0,0,-.025),(2,1.5,.05));rb(floor,'PASSIVE')
objects=[]; paths=[]
for i,(p,ang) in enumerate(pts):
 o=cube('D%03d'%i,(p.x,p.y,H/2+.0003),(T,.060 if i in (120,210) else W,H));o.rotation_euler.z=ang;rb(o);o.rigid_body.mass=.012;o.rigid_body.use_deactivation=False;objects.append(o);paths.append({'name':o.name,'track':'main','i':i,'p':list(p),'a':ang})
 if i==0: o.rotation_euler.y=.38;o.location.z=.5*H*math.cos(.38)+.5*T*math.sin(.38)+.0003
for branch,idx,side in [(0,120,1),(1,210,-1)]:
 p,ang=pts[idx];d=Vector((math.cos(ang),math.sin(ang),0));n=Vector((-d.y,d.x,0))
 for j in range(25):
  q0,an=pts[idx+j+1];normal=Vector((-math.sin(an),math.cos(an),0));y=side*(.034+.026*(1-math.exp(-j/4)))
  q=q0+normal*y
  o=cube('B%d_%02d'%(branch,j),(q.x,q.y,H/2+.0003),(T,W,H));o.rotation_euler.z=an;rb(o);o.rigid_body.mass=.012;objects.append(o);paths.append({'name':o.name,'track':'branch%d'%branch,'i':j,'p':list(q),'a':an})
w=s.rigidbody_world;w.substeps_per_frame=12;w.solver_iterations=30;w.point_cache.frame_end=240
stats=[];events={}
for f in range(1,241):
 s.frame_set(f)
 fallen=[]
 for o in objects:
  up=o.matrix_world.to_quaternion()@Vector((0,0,1))
  if up.z<.8:
   fallen.append(o.name)
   if o.name not in events:events[o.name]=f
 if f%12==0:print('FRAME',f,'FALLEN',len(fallen),'MAIN',max([int(n[1:]) for n in fallen if n.startswith('D')],default=-1),flush=True)
json.dump({'paths':paths,'events':events,'main_count':len(pts)},open('physics_test.json','w'),indent=2)
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath('out/physics_test.blend'))
