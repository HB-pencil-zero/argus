import bpy, math, random, os, json, sys, argparse
import numpy as np
from mathutils import Vector, Matrix, Quaternion
ROOT=os.path.dirname(os.path.abspath(__file__))
TMP='@ARGUS_TMP@/argus_v64_vase_shatter_r1_m2'
HDR='@ARGUS_ASSETS@/sink/blinds_4k.hdr'
os.makedirs(TMP,exist_ok=True)
os.makedirs(ROOT+'/out/preview',exist_ok=True)
os.makedirs(ROOT+'/out/frames',exist_ok=True)
random.seed(19)

def mat(name,color,rough=.4,metal=0):
 m=bpy.data.materials.new(name); m.diffuse_color=(*color,1); m.use_nodes=True
 p=m.node_tree.nodes.get('Principled BSDF'); p.inputs['Base Color'].default_value=(*color,1); p.inputs['Roughness'].default_value=rough; p.inputs['Metallic'].default_value=metal
 return m

def noise(nt,scale,detail=3,rough=.65):
 n=nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value=scale;n.inputs['Detail'].default_value=detail;n.inputs['Roughness'].default_value=rough;return n

def cube(name,loc,scale,material,bevel=0):
 bpy.ops.mesh.primitive_cube_add(size=1,location=loc);o=bpy.context.object;o.name=name;o.dimensions=scale;bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
 if material:o.data.materials.append(material)
 if bevel: m=o.modifiers.new('Soft worked edges','BEVEL');m.width=bevel;m.segments=3;o.modifiers.new('Weighted surface normals','WEIGHTED_NORMAL')
 return o

def rb(o,typ='ACTIVE',shape='CONVEX_HULL',mass=1):
 bpy.context.view_layer.objects.active=o;o.select_set(True);bpy.ops.rigidbody.object_add();o.select_set(False)
 r=o.rigid_body;r.type=typ;r.collision_shape=shape;r.mass=mass;r.friction=.53;r.restitution=.12;r.use_margin=True;r.collision_margin=.0006
 return r

def aim(o,p):o.rotation_euler=(Vector(p)-o.location).to_track_quat('-Z','Y').to_euler()

def area(name,loc,target,power,color,size,shape='DISK',size_y=None):
 d=bpy.data.lights.new(name,'AREA');d.energy=power;d.color=color;d.shape=shape;d.size=size
 if size_y is not None:d.size_y=size_y
 o=bpy.data.objects.new(name,d);bpy.context.collection.objects.link(o);o.location=loc;aim(o,target);return o

# Smooth measured profile: height 64 cm; widest diameter 43 cm; wall 5 mm.
PROFILE=[(0,.0),(.006,.095),(.018,.117),(.045,.120),(.075,.136),(.12,.17),(.20,.207),(.29,.218),(.36,.206),(.42,.176),(.47,.132),(.51,.092),(.56,.078),(.60,.087),(.625,.105),(.64,.112)]
def rad(z):
 if z<=0:return .0
 for k in range(len(PROFILE)-1):
  a,ra=PROFILE[k];b,rb_=PROFILE[k+1]
  if z<=b:
   t=(z-a)/(b-a)
   m0=(rb_-PROFILE[max(0,k-1)][1])/(b-PROFILE[max(0,k-1)][0])
   m1=(PROFILE[min(len(PROFILE)-1,k+2)][1]-ra)/(PROFILE[min(len(PROFILE)-1,k+2)][0]-a)
   return (2*t**3-3*t*t+1)*ra+(t**3-2*t*t+t)*(b-a)*m0+(-2*t**3+3*t*t)*rb_+(t**3-t*t)*(b-a)*m1
 return PROFILE[-1][1]
CIRC=2*math.pi*.18

def surf(u,v,inner=False):
 z=max(0,min(.64,v));r=rad(z);theta=u/.18
 if inner:r=max(0,r-.005);z=z+.006*max(0,1-v/.035)
 return Vector((r*math.cos(theta),r*math.sin(theta),z-.30))

def clip(poly,nx,ny,c):
 out=[]
 for i,p in enumerate(poly):
  q=poly[(i+1)%len(poly)];dp=nx*p[0]+ny*p[1]-c;dq=nx*q[0]+ny*q[1]-c
  if dp<=1e-10:out.append(p)
  if (dp<0)!=(dq<0):
   t=dp/(dp-dq);out.append((p[0]+t*(q[0]-p[0]),p[1]+t*(q[1]-p[1])))
 return out

def cell_polys():
 # Large anatomical regions, intermediate shoulder/foot pieces, and fine impact chips.
 rng=random.Random(24)
 seeds=[]
 for z,count in [(.20,6),(.37,7),(.475,8),(.58,6),(.065,8)]:
  for k in range(count):
   seeds.append(((k+.25+rng.uniform(-.15,.15))*CIRC/count,z+rng.uniform(-.018,.018)))
 for k in range(38):
  seeds.append((rng.uniform(.43,.73),rng.uniform(.16,.36)))
 ext=[(x+shift,y,i) for i,(x,y) in enumerate(seeds) for shift in [-CIRC,0,CIRC]]
 regions=[]
 for sx,sy,cluster in ext:
  poly=[(0,0),(CIRC,0),(CIRC,.64),(0,.64)]
  for tx,ty,other in ext:
   if abs(tx-sx)+abs(ty-sy)<1e-9:continue
   poly=clip(poly,tx-sx,ty-sy,(tx*tx+ty*ty-sx*sx-sy*sy)/2)
   if not poly:break
  if len(poly)>2:regions.append((poly,cluster))
 cells=[]
 queue=regions[:]
 while queue:
  poly,cluster=queue.pop()
  lo_u=min(x for x,y in poly);hi_u=max(x for x,y in poly)
  lo_v=min(y for x,y in poly);hi_v=max(y for x,y in poly)
  radius=max(.065,rad((lo_v+hi_v)/2))
  width=(hi_u-lo_u)*radius/.18;height=hi_v-lo_v
  if max(width,height)<=.060:
   cells.append((poly,cluster));continue
  axis=0 if width>height else 1
  midpoint=sum(point[axis] for point in poly)/len(poly)
  normal=(1,0) if axis==0 else (0,1)
  left=clip(poly,*normal,midpoint);right=clip(poly,-normal[0],-normal[1],-midpoint)
  if len(left)<3 or len(right)<3:
   cells.append((poly,cluster));continue
  queue.extend([(left,cluster),(right,cluster)])

 return cells


def closed_volume(mesh):
 volume=0.0
 for face in mesh.polygons:
  points=[mesh.vertices[i].co for i in face.vertices]
  for k in range(1,len(points)-1):
   volume+=points[0].dot(points[k].cross(points[k+1]))/6
 return abs(volume)


def shared_boundaries(cells):
 # Group collinear edges, then intersect intervals, including periodic seam edges.
 lines={}
 for i,(poly,cluster) in enumerate(cells):
  for k,p in enumerate(poly):
   q=poly[(k+1)%len(poly)]
   a=Vector(p);b=Vector(q);axis=b-a
   if axis.length<1e-8:continue
   axis.normalize()
   if axis.x<-.000001 or (abs(axis.x)<.000001 and axis.y<0):axis=-axis
   normal=Vector((-axis.y,axis.x));offset=normal.dot(a)
   if abs(a.x-CIRC)<1e-7 and abs(b.x-CIRC)<1e-7:
    a.x-=CIRC;b.x-=CIRC;offset=normal.dot(a)
   key=(round(normal.x,5),round(normal.y,5),round(offset,5))
   low=min(axis.dot(a),axis.dot(b));high=max(axis.dot(a),axis.dot(b))
   lines.setdefault(key,[]).append((i,low,high,axis,normal,offset))
 bonds={}
 for edges in lines.values():
  for k,(i,low,high,axis,normal,offset) in enumerate(edges):
   for j,other_low,other_high,other_axis,other_normal,other_offset in edges[k+1:]:
    if i==j:continue
    start=max(low,other_low);end=min(high,other_high)
    if end-start<1e-7:continue
    midpoint=axis*((start+end)/2)+normal*offset
    outer=surf(*midpoint);inner=surf(*midpoint,True)
    length=(surf(*(axis*start+normal*offset))-surf(*(axis*end+normal*offset))).length
    bonds[tuple(sorted((i,j)))]=(tuple((outer+inner)/2),length*.005)
 return bonds


def bond_hierarchy(shards,cells,records,release):
 sc=bpy.context.scene;sc.frame_set(1);bpy.context.view_layer.update()
 boundaries=shared_boundaries(cells)
 masses={}
 for o,(_,cluster) in zip(shards,cells):masses[cluster]=masses.get(cluster,0)+o.rigid_body.mass
 median=float(np.median([area for center,area in boundaries.values()]))
 dt=sc.rigidbody_world.time_scale/sc.render.fps
 speed=(records[release-1].translation-records[release-2].translation).length/dt
 # Strong survivors include two curved body panels and the six neck sectors.
 protected={0,8,21,22,23,24,25,26}
 counts={'intracluster':0,'intercluster':0,'protected':0}
 for (i,j),(center,area) in boundaries.items():
  a=shards[i];b=shards[j];ca=cells[i][1];cb=cells[j][1]
  empty=bpy.data.objects.new('Fracture bond %03d-%03d'%(i,j),None)
  bpy.context.collection.objects.link(empty);empty.location=records[0]@Vector(center)
  bpy.context.view_layer.objects.active=empty;empty.select_set(True)
  bpy.ops.rigidbody.constraint_add();empty.select_set(False)
  constraint=empty.rigid_body_constraint;constraint.type='FIXED'
  constraint.object1=a;constraint.object2=b;constraint.enabled=True;constraint.disable_collisions=True
  same=ca==cb;strong=same and ca in protected
  constraint.use_breaking=not strong
  impulse=min(masses[ca],masses[cb])*speed
  weight=max(.25,min(3,area/median))
  constraint.breaking_threshold=max(.0001,impulse*weight*(.65 if same else .045))
  empty['boundary_area_m2']=area;empty['clusters']=[ca,cb];empty['protected_section']=strong
  counts['intracluster' if same else 'intercluster']+=1
  if strong:counts['protected']+=1
 sc['bond_calibration']=json.dumps({'impact_speed_guess_m_s':speed,'median_boundary_area_m2':median,'counts':counts,'protected_clusters':sorted(protected),'threshold_model':'J=m_cluster*v; weak .045 J weighted by shared area; intra .65 J; selected survivors unbreakable'})
 print('BOND HIERARCHY',sc['bond_calibration'],flush=True)
 return boundaries

def shard_mesh(poly,idx,mats,relief=False,fixed_center=None):
 verts=[];uvs=[];faces=[];mi=[]
 c=(sum(p[0] for p in poly)/len(poly),sum(p[1] for p in poly)/len(poly))
 # Tessellate curved surfaces, preserving exact Voronoi fracture boundary.
 def tri(a,b,c,inner):
  n=5;ids={}
  for i in range(n+1):
   for j in range(n+1-i):
    u=a[0]+(b[0]-a[0])*i/n+(c[0]-a[0])*j/n;v=a[1]+(b[1]-a[1])*i/n+(c[1]-a[1])*j/n
    ids[i,j]=len(verts);verts.append(surf(u,v,inner));uvs.append((u/CIRC,v/.64))
  for i in range(n):
   for j in range(n-i):
    f=(ids[i,j],ids[i+1,j],ids[i,j+1]);faces.append(f[::-1] if inner else f);mi.append(1 if inner else 0)
    if j<n-i-1:
     f=(ids[i+1,j],ids[i+1,j+1],ids[i,j+1]);faces.append(f[::-1] if inner else f);mi.append(1 if inner else 0)
 for k,a in enumerate(poly):
  b=poly[(k+1)%len(poly)];tri(c,a,b,False);tri(c,a,b,True)
  if not relief:
   for j in range(5):
    p=(a[0]+(b[0]-a[0])*j/5,a[1]+(b[1]-a[1])*j/5)
    q=(a[0]+(b[0]-a[0])*(j+1)/5,a[1]+(b[1]-a[1])*(j+1)/5)
    n=len(verts);verts.extend([surf(*p),surf(*q),surf(*q,True),surf(*p,True)])
    uvs.extend([(0,0)]*4);faces.append((n+1,n,n+3,n+2));mi.append(2)
  else:
   edge_length=(surf(*a)-surf(*b)).length
   steps=max(5,5*math.ceil(edge_length/.002/5));rows=[]
   for j in range(steps+1):
    t=j/steps;coarse=min(4,int(t*5));fraction=t*5-coarse
    p0=(a[0]+(b[0]-a[0])*coarse/5,a[1]+(b[1]-a[1])*coarse/5)
    p1=(a[0]+(b[0]-a[0])*(coarse+1)/5,a[1]+(b[1]-a[1])*(coarse+1)/5)
    outside=surf(*p0).lerp(surf(*p1),fraction)
    inside=surf(*p0,True).lerp(surf(*p1,True),fraction)
    u=a[0]+(b[0]-a[0])*t;v=a[1]+(b[1]-a[1])*t
    theta=u/.18
    tangent=Vector((-math.sin(theta),math.cos(theta),0))
    vertical=Vector((0,0,1))
    # Original-space deterministic relief is identical on both sides of a shared cut.
    field=math.sin(outside.x*340+outside.y*217+outside.z*491)*.65+math.sin(outside.x*811-outside.y*593+outside.z*677)*.35
    row=[]
    for r in range(5):
     depth=r/4;point=outside.lerp(inside,depth)
     taper=math.sin(math.pi*depth)
     point+=(tangent*field+vertical*math.sin(outside.x*639+outside.y*411+outside.z*733))*(.00038*taper)
     row.append(len(verts));verts.append(point);uvs.append((0,0))
    rows.append(row)
   for j in range(steps):
    for r in range(4):
     faces.append((rows[j+1][r],rows[j][r],rows[j][r+1],rows[j+1][r+1]));mi.append(2)
 center=fixed_center.copy() if fixed_center is not None else sum(verts,Vector())/len(verts)
 me=bpy.data.meshes.new('Curved ceramic Voronoi cell');me.from_pydata([v-center for v in verts],[],faces);me.materials.clear()
 for m in mats:me.materials.append(m)
 uv=me.uv_layers.new(name='Continuous painted surface')
 for p,idxmat in zip(me.polygons,mi):
  p.material_index=idxmat;p.use_smooth=idxmat<2
  for l in p.loop_indices:uv.data[l].uv=uvs[me.loops[l].vertex_index]
 # Analytical normals remove pre-fracture cell faceting.
 norms=[]
 for p in me.polygons:
  for li in p.loop_indices:
   vi=me.loops[li].vertex_index;u,v=uvs[vi]
   if p.material_index<2:
    z=v*.64;dr=(rad(min(.64,z+.0001))-rad(max(0,z-.0001)))/.0002
    theta=u*2*math.pi;normal=Vector((math.cos(theta),math.sin(theta),-dr)).normalized()
    if p.material_index==1:normal=-normal
    norms.append(normal)
   else:norms.append(p.normal)
 me.normals_split_custom_set(norms)
 o=bpy.data.objects.new('Porcelain shard %03d'%idx,me);bpy.context.collection.objects.link(o);o.location=center
 o['construction']='5 mm hollow curved ceramic; spatially graded Voronoi sections with separate convex components'
 o['geometric_cut_relief_m']=.00038 if relief else 0;o['local_center']=tuple(center)
 return o,center

def inset_collision_mesh(obj):
 scale=.97
 for vertex in obj.data.vertices:vertex.co*=scale
 group=bpy.data.node_groups.get('Full-scale porcelain presentation')
 if group is None:
  group=bpy.data.node_groups.new('Full-scale porcelain presentation','GeometryNodeTree')
  group.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry')
  group.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
  source=group.nodes.new('NodeGroupInput');target=group.nodes.new('NodeGroupOutput')
  transform=group.nodes.new('GeometryNodeTransform');transform.inputs['Scale'].default_value=(1/scale,)*3
  group.links.new(source.outputs['Geometry'],transform.inputs['Geometry'])
  group.links.new(transform.outputs['Geometry'],target.inputs['Geometry'])
 modifier=obj.modifiers.new('Full visual shell over conservative convex collider','NODES');modifier.node_group=group
 obj.rigid_body.mesh_source='BASE'
 obj['collision_inset_scale']=scale

def write_pose_keys(obj,matrices,center=None):
 # Bulk insertion preserves the same Bullet samples and avoids per-frame dependency updates.
 action=bpy.data.actions.new(obj.name+' | sampled Bullet motion')
 obj.animation_data_create();obj.animation_data.action=action
 values=[];previous=matrices[0].to_quaternion()
 for matrix in matrices:
  position=matrix@center if center is not None else matrix.translation
  rotation=matrix.to_quaternion()
  if rotation.dot(previous)<0:rotation.negate()
  values.append([*position,*rotation]);previous=rotation
 values=np.asarray(values);frames=np.arange(1,len(matrices)+1,dtype=float)
 for column in range(7):
  path='location' if column<3 else 'rotation_quaternion'
  index=column if column<3 else column-3
  curve=action.fcurves.new(data_path=path,index=index)
  curve.keyframe_points.add(len(matrices))
  curve.keyframe_points.foreach_set('co',np.column_stack((frames,values[:,column])).ravel())
  for key in curve.keyframe_points:key.interpolation='LINEAR'
  curve.update()
 if action.slots:obj.animation_data.action_slot=action.slots[0]

def setup_materials():
 porcelain=mat('Porcelain | hand-painted cobalt under a clear fired glaze',(.8,.84,.83),.19)
 nt=porcelain.node_tree;p=nt.nodes.get('Principled BSDF');p.inputs['IOR'].default_value=1.48;p.inputs['Coat Weight'].default_value=.3;p.inputs['Coat Roughness'].default_value=.13
 tex=nt.nodes.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(ROOT+'/porcelain_pattern.png');nt.links.new(tex.outputs['Color'],p.inputs['Base Color'])
 no=noise(nt,870,2);bum=nt.nodes.new('ShaderNodeBump');bum.inputs['Strength'].default_value=.13;bum.inputs['Distance'].default_value=.00013;nt.links.new(no.outputs['Fac'],bum.inputs['Height']);nt.links.new(bum.outputs['Normal'],p.inputs['Normal'])
 inner=mat('Interior | warm white translucent glaze',(.76,.79,.74),.24);inner.node_tree.nodes.get('Principled BSDF').inputs['Coat Weight'].default_value=.18
 raw=mat('Fracture faces | unglazed chalk-white ceramic',(.82,.79,.71),.76);nt=raw.node_tree;p=nt.nodes.get('Principled BSDF');no=noise(nt,1450,2);bu=nt.nodes.new('ShaderNodeBump');bu.inputs['Strength'].default_value=.45;bu.inputs['Distance'].default_value=.00035;nt.links.new(no.outputs['Fac'],bu.inputs['Height']);nt.links.new(bu.outputs['Normal'],p.inputs['Normal'])
 stone=mat('Honed graphite limestone | calcite veins and polish',(.15,.17,.18),.24)
 nt=stone.node_tree;p=nt.nodes.get('Principled BSDF');tex=nt.nodes.new('ShaderNodeTexCoord');no=noise(nt,.65,5);nt.links.new(tex.outputs['Object'],no.inputs['Vector'])
 ramp=nt.nodes.new('ShaderNodeValToRGB');ramp.color_ramp.elements[0].position=.2;ramp.color_ramp.elements[0].color=(.025,.035,.038,1);ramp.color_ramp.elements[1].position=.82;ramp.color_ramp.elements[1].color=(.115,.135,.14,1);nt.links.new(no.outputs['Fac'],ramp.inputs[0]);nt.links.new(ramp.outputs[0],p.inputs['Base Color'])
 fine=noise(nt,220,3);nt.links.new(tex.outputs['Object'],fine.inputs[0]);bu=nt.nodes.new('ShaderNodeBump');bu.inputs['Strength'].default_value=.18;bu.inputs['Distance'].default_value=.00024;nt.links.new(fine.outputs['Fac'],bu.inputs['Height']);nt.links.new(bu.outputs[0],p.inputs['Normal'])
 rough=nt.nodes.new('ShaderNodeMapRange');rough.inputs['From Min'].default_value=0;rough.inputs['From Max'].default_value=1;rough.inputs['To Min'].default_value=.19;rough.inputs['To Max'].default_value=.29;nt.links.new(no.outputs['Fac'],rough.inputs[0]);nt.links.new(rough.outputs[0],p.inputs['Roughness'])
 wood=mat('Quarter sawn smoked walnut | satin oil',(.12,.05,.021),.3);nt=wood.node_tree;p=nt.nodes.get('Principled BSDF');co=nt.nodes.new('ShaderNodeTexCoord');mp=nt.nodes.new('ShaderNodeVectorMath');mp.operation='MULTIPLY';mp.inputs[1].default_value=(13,13,.7);nt.links.new(co.outputs['Generated'],mp.inputs[0]);no=noise(nt,4,3);nt.links.new(mp.outputs[0],no.inputs[0]);ra=nt.nodes.new('ShaderNodeValToRGB');ra.color_ramp.elements[0].color=(.025,.009,.004,1);ra.color_ramp.elements[1].color=(.22,.09,.032,1);nt.links.new(no.outputs['Fac'],ra.inputs[0]);nt.links.new(ra.outputs[0],p.inputs['Base Color']);bu=nt.nodes.new('ShaderNodeBump');bu.inputs['Distance'].default_value=.0004;bu.inputs['Strength'].default_value=.24;nt.links.new(no.outputs['Fac'],bu.inputs['Height']);nt.links.new(bu.outputs[0],p.inputs['Normal'])
 return porcelain,inner,raw,stone,wood

def build():
 bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
 sc=bpy.context.scene;sc.frame_start=1;sc.frame_end=240;sc.render.fps=24
 sc.render.engine='CYCLES';sc.cycles.device='GPU';sc.cycles.samples=64;sc.cycles.use_denoising=True;sc.cycles.denoiser='OPTIX';sc.cycles.use_adaptive_sampling=True;sc.cycles.adaptive_threshold=.025
 sc.cycles.max_bounces=10;sc.cycles.diffuse_bounces=4;sc.cycles.glossy_bounces=6;sc.cycles.transmission_bounces=8;sc.cycles.transparent_max_bounces=32;sc.cycles.volume_bounces=2;sc.cycles.volume_step_rate=.75
 sc.render.resolution_x=1280;sc.render.resolution_y=720;sc.render.resolution_percentage=100;sc.render.image_settings.file_format='PNG';sc.render.image_settings.color_mode='RGB';sc.render.image_settings.color_depth='8'
 sc.view_settings.view_transform='AgX';sc.view_settings.look='AgX - Medium High Contrast';sc.view_settings.exposure=.25
 sc.render.film_transparent=False;sc.render.use_motion_blur=True;sc.render.motion_blur_shutter=.3
 pref=bpy.context.preferences.addons['cycles'].preferences;pref.compute_device_type='OPTIX';pref.get_devices()
 for d in pref.devices:d.use=d.type=='OPTIX'
 porcelain,inner,raw,stone,wood=setup_materials()
 floor=cube('Polished limestone floor | collision slab',(0,4,-.08),(100,100,.16),stone,.008);rb(floor,'PASSIVE','BOX')
 pedestal=cube('Walnut museum pedestal',(-.85,0,.425),(.68,.66,.85),wood,.012);rb(pedestal,'PASSIVE','BOX')
 brass=mat('Aged champagne bronze',(.26,.16,.065),.27,.78)
 cube('Bronze recessed pedestal foot',(-.85,0,.025),(.64,.62,.05),brass,.005)
 cube('Walnut top endgrain',(-.85,0,.847),(.69,.67,.018),wood,.006)
 # Architectural planes: asymmetrical near pier, lit middle arcade, long open gallery.
 plaster=mat('Warm limestone architecture',(.37,.32,.24),.71)
 dark=mat('Shadowed walnut wall panels',(.048,.036,.028),.45)
 for y in [3.8,7.5,11.2,14.9]:
  for x in [-3.6,3.6]:
   cube('Gallery limestone pier', (x,y,2.5),(.48,.6,5),plaster,.025)
   cube('Pier bronze reveal',(x,y-.31,1.9),(.015,.012,3.7),brass,.002)
  cube('Receding overhead lintel',(0,y,4.6),(7.6,.65,.42),plaster,.02)
 cube('Left gallery wall',(-4.05,7,2.6),(.25,23,5.2),plaster,.01)
 cube('Right distant wall',(4.05,10,2.6),(.25,20,5.2),dark,.01)
 cube('Far wall',(0,20,3),(8,.3,6),plaster,.02)
 # Long floor joints add real scale without distracting checkerboard.
 joint=mat('Stone slab fine recessed joints',(.018,.024,.025),.5)
 for y in [-2,0,2,4,6,8,10,12,14,16,18]:cube('Limestone joint',(0,y,.00015),(12,.002,.0003),joint)
 for x in [-4,-2,0,2,4]:cube('Limestone joint',(x,8,.0001),(.002,25,.0002),joint)
 cube('Foreground architectural reveal',(-2.15,-1.1,1.65),(.19,.35,3.3),dark,.01)
 cube('Foreground bronze edge',(-2.04,-1.28,1.65),(.014,.02,3.3),brass,.002)
 # Wall art and pools of warm light, kept behind the action.
 for y in [4.9,9,13]:
  cube('Recessed art surround',(-3.89,y,2.25),(.06,1.25,1.7),brass,.01)
  cube('Muted gallery canvas',(-3.85,y,2.25),(.04,1.17,1.62),dark,.002)
  area('Warm gallery wall wash',(-2.9,y,4.1),(-3.8,y,2.0),150,(1,.65,.35),1.2)
 world=bpy.data.worlds.new('Cool daylight from the grand hall');sc.world=world;world.use_nodes=True;nt=world.node_tree;nt.nodes.clear();env=nt.nodes.new('ShaderNodeTexEnvironment');env.image=bpy.data.images.load(HDR);bg=nt.nodes.new('ShaderNodeBackground');bg.inputs[1].default_value=.10;nt.links.new(env.outputs[0],bg.inputs[0]);out=nt.nodes.new('ShaderNodeOutputWorld');nt.links.new(bg.outputs[0],out.inputs[0])
 area('Large warm museum softbox',(-2,-2.4,4.2),(-.25,0,.65),950,(1,.81,.61),3.3)
 area('Cool long window rim',(1.5,2.0,3.3),(.1,0,.5),1250,(.57,.73,1),2.8,'RECTANGLE',1.3)
 area('Front porcelain silk',(1,-3,2),(-.2,0,.8),210,(.79,.87,1),2.2)
 area('Gallery depth pool',(0,9,4),(0,7,0),650,(1,.67,.36),3)
 # Very restrained true volume; noise erodes dust puffs separately at impact.
 fog=bpy.data.materials.new('Gallery air | subtle aerial depth');fog.use_nodes=True;nt=fog.node_tree;nt.nodes.clear();pv=nt.nodes.new('ShaderNodeVolumePrincipled');pv.inputs['Density'].default_value=.007;pv.inputs['Color'].default_value=(.52,.61,.72,1);pv.inputs['Anisotropy'].default_value=.25;out=nt.nodes.new('ShaderNodeOutputMaterial');nt.links.new(pv.outputs['Volume'],out.inputs['Volume']);cube('Atmospheric depth',(0,8,3),(12,30,7),fog)
 bpy.ops.object.camera_add(location=(2.4,-5.1,.80));cam=bpy.context.object;cam.name='Camera | floor-level gallery dolly';sc.camera=cam;cam.data.lens=43;cam.data.sensor_width=36;cam.data.dof.use_dof=True;cam.data.dof.aperture_fstop=5.6
 focus=bpy.data.objects.new('Focus | moving porcelain plane',None);bpy.context.collection.objects.link(focus);cam.data.dof.focus_object=focus
 for f,loc,target in [(1,(2.4,-5.1,.86),(-.04,.12,.63)),(90,(2.22,-4.9,.68),(.12,.10,.40)),(155,(2.12,-4.75,.55),(.3,.10,.23)),(240,(2.02,-4.62,.51),(.32,.10,.20))]:
  cam.location=loc;aim(cam,target);cam.keyframe_insert('location',frame=f);cam.keyframe_insert('rotation_euler',frame=f);focus.location=target;focus.keyframe_insert('location',frame=f)
 # intact physical proxy, real gravity toppling and contact
 verts=[];faces=[]
 for j in range(65):
  z=.64*j/64;r=rad(z)
  for i in range(96):t=i*2*math.pi/96;verts.append((r*math.cos(t),r*math.sin(t),z-.30))
 for j in range(64):
  for i in range(96):a=j*96+i;b=j*96+(i+1)%96;faces.append((a,b,b+96,a+96))
 faces.append(tuple(range(64*96,65*96)))
 me=bpy.data.meshes.new('Intact vase collision envelope');me.from_pydata(verts,[],faces);proxy=bpy.data.objects.new('Intact vase | simulated fall proxy',me);bpy.context.collection.objects.link(proxy)
 angle=.30;rot=Matrix.Rotation(angle,4,'Y');proxy.rotation_euler=(0,angle,0);proxy.location=Vector((-.54,0,.85+.12*math.sin(angle)))+rot.to_3x3()@Vector((0,0,.30))
 r=rb(proxy,mass=2.8);r.friction=.44;r.restitution=.05
 rw=sc.rigidbody_world;rw.substeps_per_frame=12;rw.solver_iterations=35;rw.time_scale=.34;rw.point_cache.frame_start=1;rw.point_cache.frame_end=240
 records=[];impact=None
 sc.frame_set(1)
 for f in range(1,241):
  sc.frame_set(f);bpy.context.view_layer.update();m=proxy.matrix_world.copy();records.append(m)
  lowest=min((m@Vector(v)).z for v in verts[::4])
  if f>5 and lowest<.012 and impact is None:impact=f
 if impact is None:raise RuntimeError('Vase did not reach floor')
 release=impact-6;print('PHYSICS intact impact',impact,'release',release,'location',tuple(records[release-1].translation),flush=True)
 with open(TMP+'/intact_trajectory.json','w') as h:json.dump({'impact_frame':impact,'matrices':[[list(row) for row in m] for m in records]},h)
 sc.frame_set(1);bpy.context.view_layer.objects.active=proxy;bpy.ops.rigidbody.object_remove();bpy.data.objects.remove(proxy,do_unlink=True)
 shards=[];cells=cell_polys();print('FRACTURE cells',len(cells),flush=True)
 volumes=[]
 for i,(poly,cluster) in enumerate(cells):
  o,c=shard_mesh(poly,i,(porcelain,inner,raw));shards.append(o);volumes.append(closed_volume(o.data));r=rb(o,mass=.01)
  o['fracture_cluster']=cluster
  inset_collision_mesh(o)
  r.friction=.42+random.random()*.12;r.restitution=.10+random.random()*.08;r.collision_margin=.00015;r.linear_damping=.10;r.angular_damping=.14;r.use_deactivation=True;r.deactivate_linear_velocity=.025;r.deactivate_angular_velocity=.06
  o.rotation_mode='QUATERNION'
  write_pose_keys(o,records[:release],c)
  r.kinematic=True;o.keyframe_insert('rigid_body.kinematic',frame=1);o.keyframe_insert('rigid_body.kinematic',frame=release)
  r.kinematic=False;o.keyframe_insert('rigid_body.kinematic',frame=release+1)
  o['physics']='Bullet rigid body, actual initial falling velocity, no hand animated flight'
 total_volume=sum(volumes);density=2.8/total_volume
 for o,volume in zip(shards,volumes):o.rigid_body.mass=max(.00001,density*volume)
 dt=rw.time_scale/sc.render.fps
 maximum_speed=4.8;alpha=.4;feature=.005
 baseline_steps=math.ceil(maximum_speed*dt/(alpha*feature))
 rw.substeps_per_frame=baseline_steps;rw.solver_iterations=60
 sc['density_kg_m3']=density;sc['ceramic_volume_m3']=total_volume
 boundaries=bond_hierarchy(shards,cells,records,release)
 # Source scene preserved before actual bake for reproducibility.
 sc['impact_frame']=impact;sc['fracture_count']=len(shards);sc['real_world_scale']='metres; vase 0.64 m height, 0.436 m max diameter; ceramic wall 0.005 m';sc['simulation_time_scale']=.34
 bpy.context.preferences.filepaths.save_version=0
 bpy.ops.wm.save_as_mainfile(filepath=ROOT+'/out/physics_source.blend')
 import subprocess
 env=os.environ.copy();env['TMPDIR']=TMP
 control=subprocess.run([bpy.app.binary_path,'-b',ROOT+'/out/physics_source.blend','-t','6','-P',ROOT+'/audit_control.py'],stdout=open(ROOT+'/out/repaired_control.log','w'),stderr=subprocess.STDOUT,env=env)
 if control.returncode:raise RuntimeError('Contact-free control process failed')
 check=json.load(open(ROOT+'/out/repaired_control.json'))
 if max(sample['relative_energy_excess'] for sample in check['samples'])>.05:raise RuntimeError('Contact-free control exceeded 5 percent kinetic energy tolerance')
 def simulate(steps,label,end_frame=240):
  rw.substeps_per_frame=steps
  bpy.ops.ptcache.free_bake_all()
  sc.frame_set(1);result={o.name:[] for o in shards}
  for f in range(1,end_frame+1):
   sc.frame_set(f);bpy.context.view_layer.update()
   for o in shards:result[o.name].append(o.matrix_world.copy())
   if f%24==0:print(label,'RIGID BAKE',f,flush=True)
  return result
 coarse=simulate(baseline_steps,'BASELINE',90)
 baked=simulate(baseline_steps*2,'DOUBLED')
 compare=[]
 for f in [release,release+1,impact,impact+8,impact+25]:
  distance=[(coarse[o.name][f-1].translation-baked[o.name][f-1].translation).length for o in shards]
  compare.append({'raw_frame':f,'mean_position_delta_m':float(np.mean(distance)),'max_position_delta_m':max(distance)})
 final_groups={}
 for o in shards:final_groups.setdefault(o['fracture_cluster'],[]).append(o)
 survivors=[]
 for cluster,group in final_groups.items():
  if len(group)<2:continue
  first=group[0];m0=baked[first.name][0];mf=baked[first.name][-1]
  error=[]
  for o in group:
   relative=m0.inverted()@baked[o.name][0]
   error.append(((mf@relative).translation-baked[o.name][-1].translation).length)
  if max(error)<.004:
   survivors.append({'cluster':cluster,'convex_components':len(group),'max_relative_error_m':max(error)})
 validation={'resolution_comparison_raw_interval':[1,90],'baseline_substeps':baseline_steps,'final_substeps':baseline_steps*2,'solver_iterations':60,'feature_travel_alpha':alpha,'comparison':compare,'coherent_surviving_sections':survivors,'release_frame':release,'intact_contact_frame':impact,'fragment_count':len(shards),'volume_m3':total_volume,'density_kg_m3':density,'last_24_mean_displacement_m':float(np.mean([(baked[o.name][-1].translation-baked[o.name][-25].translation).length for o in shards]))}
 json.dump(validation,open(ROOT+'/out/physics_validation.json','w'),indent=2)
 print('PHYSICS VALIDATION',validation,flush=True)
 # Keep the doubled-resolution live setup for the independent no-contact control.
 sc.frame_set(1)
 bpy.ops.wm.save_as_mainfile(filepath=ROOT+'/out/physics_source.blend')
 import subprocess
 env=os.environ.copy();env['TMPDIR']=TMP
 control=subprocess.run([bpy.app.binary_path,'-b',ROOT+'/out/physics_source.blend','-t','6','-P',ROOT+'/audit_control.py'],stdout=open(ROOT+'/out/repaired_control.log','w'),stderr=subprocess.STDOUT,env=env)
 if control.returncode:raise RuntimeError('Contact-free repaired control failed')
 # Cache transforms in RAM, then embed physics-derived samples for deterministic render workers.
 with open(TMP+'/shard_trajectories.json','w') as h:json.dump({k:[[list(row) for row in m] for m in mm] for k,mm in baked.items()},h)
 for constraint_object in list(sc.objects):
  if constraint_object.rigid_body_constraint:bpy.data.objects.remove(constraint_object,do_unlink=True)
 for o,(poly,cluster) in zip(shards,cells):
  detailed,center=shard_mesh(poly,int(o.name.split()[-1]),(porcelain,inner,raw),relief=True,fixed_center=Vector(o['local_center']))
  for modifier in list(o.modifiers):o.modifiers.remove(modifier)
  old_mesh=o.data;o.data=detailed.data
  bpy.data.objects.remove(detailed,do_unlink=True);bpy.data.meshes.remove(old_mesh)
  o['geometric_cut_relief_m']=.00038
  o.animation_data_clear();bpy.context.view_layer.objects.active=o;bpy.ops.rigidbody.object_remove()
  write_pose_keys(o,baked[o.name])
 sc['bake_provenance']='All shard poses sampled from Bullet dynamics at 24 fps / time_scale .34. Source scene: physics_source.blend. Graded sections and local impulse-breakable FIXED bonds; activation six raw frames before intact contact. RAM trajectories: '+TMP
 # Impact dust: feathered, multi-scale procedural 3D volume, animated expansion only.
 random.seed(19)
 impact_pos=records[impact-1].translation;impact_pos.z=.04
 dust=bpy.data.materials.new('Airborne porcelain powder | eroded 3D density');dust.use_nodes=True;nt=dust.node_tree;nt.nodes.clear();out=nt.nodes.new('ShaderNodeOutputMaterial');pv=nt.nodes.new('ShaderNodeVolumePrincipled');pv.inputs['Color'].default_value=(.61,.65,.68,1);pv.inputs['Anisotropy'].default_value=.2;nt.links.new(pv.outputs['Volume'],out.inputs['Volume'])
 tex=nt.nodes.new('ShaderNodeTexCoord');sub=nt.nodes.new('ShaderNodeVectorMath');sub.operation='SUBTRACT';sub.inputs[1].default_value=(.5,.5,.5);nt.links.new(tex.outputs['Generated'],sub.inputs[0]);length=nt.nodes.new('ShaderNodeVectorMath');length.operation='LENGTH';nt.links.new(sub.outputs[0],length.inputs[0]);fall=nt.nodes.new('ShaderNodeMapRange');fall.clamp=True;fall.inputs['From Min'].default_value=.10;fall.inputs['From Max'].default_value=.50;fall.inputs['To Min'].default_value=1;fall.inputs['To Max'].default_value=0;nt.links.new(length.outputs['Value'],fall.inputs[0]);no=noise(nt,6,4,.75);nt.links.new(tex.outputs['Generated'],no.inputs[0]);mul=nt.nodes.new('ShaderNodeMath');mul.operation='MULTIPLY';nt.links.new(no.outputs['Fac'],mul.inputs[0]);nt.links.new(fall.outputs[0],mul.inputs[1]);density=nt.nodes.new('ShaderNodeMath');density.operation='MULTIPLY';nt.links.new(mul.outputs[0],density.inputs[0]);nt.links.new(density.outputs[0],pv.inputs['Density'])
 for f,val in [(1,0),(impact-1,0),(impact+3,1.7),(impact+30,.65),(impact+75,.08),(240,0)]:density.inputs[1].default_value=val;density.inputs[1].keyframe_insert('default_value',frame=f)
 for k in range(6):
  loc=impact_pos+Vector((random.uniform(-.18,.18),random.uniform(-.13,.13),.03));o=cube('Porcelain dust puff %02d'%k,loc,(1,1,1),dust)
  for f,scale,dx,dz in [(1,.001,0,0),(impact-1,.001,0,0),(impact+5,.23,.04,.02),(impact+34,.63,.22,.14),(impact+90,1.05,.38,.27),(240,1.35,.5,.32)]:
   o.scale=(scale*(1+random.random()*.2),scale*.7,scale*.45);o.location=loc+Vector((dx*(k-2.5)/3,0,dz));o.keyframe_insert('scale',frame=f);o.keyframe_insert('location',frame=f)
 # Discrete dust motes use ballistic particle dynamics; small ceramic chips are already rigid shards.
 sc.frame_set(1)
 for image in bpy.data.images:
  if image.source=='FILE':image.pack()
 text=bpy.data.texts.new('SIMULATION_README');text.write(sc['bake_provenance']+'\nThe hollow ceramic is Voronoi-fractured in cylindrical surface space. The intact tip/fall is simulated first. The constrained assembly activates before contact with inherited Bullet-derived motion. Local collision impulses fail weak FIXED bonds; selected curved sections remain bonded. No hand-authored shard trajectories. All physical simulation caches remain in /dev/shm.\n')
 bpy.ops.wm.save_as_mainfile(filepath=ROOT+'/out/scene.blend')
 audit={'vase_height_m':.64,'vase_max_diameter_m':.436,'wall_thickness_m':.005,'pedestal_dimensions_m':[.68,.66,.85],'shards':len(shards),'impact_frame':impact,'release_frame':release,'time_scale':.34,'gpu':os.environ.get('CUDA_VISIBLE_DEVICES'),'hdr':HDR}
 with open(ROOT+'/out/scene_audit.json','w') as h:json.dump(audit,h,indent=2)
 print('BUILD COMPLETE',audit,flush=True)


# Final look-development edits, embedded to make this pipeline reproducible.
import bpy,sys,os,math
from mathutils import Vector
ROOT=os.path.dirname(os.path.abspath(__file__))
def aim(o,p):o.rotation_euler=(Vector(p)-o.location).to_track_quat('-Z','Y').to_euler()
def refine(stage):
 sc=bpy.context.scene
 if stage==1:
  # Retime only physics-derived samples. Source 59 hits floor at output 88.
  source=[1,25,55,60,78,120,240];dest=[1,40,78,90,150,200,240]
  def warp(f):
   for i in range(len(source)-1):
    if f<=source[i+1]:return dest[i]+(f-source[i])/(source[i+1]-source[i])*(dest[i+1]-dest[i])
   return 240
  for o in bpy.data.objects:
   if o.name.startswith(('Porcelain shard','Porcelain dust puff')) and o.animation_data:
    for fc in o.animation_data.action.fcurves:
     for k in fc.keyframe_points:
      k.co.x=warp(k.co.x);k.handle_left.x=k.co.x;k.handle_right.x=k.co.x;k.interpolation='LINEAR'
  dust=bpy.data.materials['Airborne porcelain powder | eroded 3D density']
  for fc in dust.node_tree.animation_data.action.fcurves:
   for k in fc.keyframe_points:k.co.x=warp(k.co.x);k.handle_left.x=k.co.x;k.handle_right.x=k.co.x;k.interpolation='LINEAR'
  sc['presentation_impact_frame']=88;sc['time_remap']='Physical samples 1,25,55,60,78,120,240 -> screen frames 1,40,78,90,150,200,240. No resimulation or invented fragment movement.'
  sc.world.node_tree.nodes.get('Background').inputs[1].default_value=.014
  sc.view_settings.exposure=-.25
  for name,energy in [('Large warm museum softbox',650),('Cool long window rim',950),('Front porcelain silk',95),('Gallery depth pool',450)]:bpy.data.lights[name].energy=energy
  p=bpy.data.materials['Warm limestone architecture'].node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(.20,.17,.125,1)
  p=bpy.data.materials['Shadowed walnut wall panels'].node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(.025,.019,.015,1)
  bpy.data.materials['Gallery air | subtle aerial depth'].node_tree.nodes.get('Principled Volume').inputs['Density'].default_value=.0025
  sc.cycles.samples=48;sc.cycles.adaptive_threshold=.035;sc.cycles.volume_step_rate=1.5
  cam=sc.camera;cam.animation_data_clear();focus=bpy.data.objects['Focus | moving porcelain plane'];focus.animation_data_clear()
  for f,loc,target in [(1,(2.15,-4.85,.88),(-.08,.10,.65)),(65,(1.95,-4.5,.75),(.0,.1,.48)),(110,(1.68,-3.85,.62),(.12,.08,.24)),(175,(1.35,-3.2,.58),(.22,.08,.10)),(240,(1.12,-2.85,.55),(.25,.08,.08))]:
   cam.location=loc;aim(cam,target);cam.keyframe_insert('location',frame=f);cam.keyframe_insert('rotation_euler',frame=f);focus.location=target;focus.keyframe_insert('location',frame=f)
  # Hide invisible volume bounds after their density disappears, reducing unnecessary ray marching.
  for o in bpy.data.objects:
   if o.name.startswith('Porcelain dust puff'):
    o.hide_render=True;o.keyframe_insert('hide_render',frame=1);o.keyframe_insert('hide_render',frame=86);o.hide_render=False;o.keyframe_insert('hide_render',frame=87);o.keyframe_insert('hide_render',frame=225);o.hide_render=True;o.keyframe_insert('hide_render',frame=226)
  # Preserve an opening at the end of the gallery.
  wall=bpy.data.objects['Far wall'];wall.location.x=-3;wall.dimensions.x=2
  sc['lookdev_revision']=1
 if stage==2:
  # Keep HDR illumination but replace visible industrial HDR with a cool gallery vista.
  nt=sc.world.node_tree;out=next(n for n in nt.nodes if n.type=='OUTPUT_WORLD');original=nt.nodes.get('Background')
  camera_bg=nt.nodes.new('ShaderNodeBackground');camera_bg.name='Cool distant air';camera_bg.inputs[0].default_value=(.035,.055,.09,1);camera_bg.inputs[1].default_value=.45
  lp=nt.nodes.new('ShaderNodeLightPath');mix=nt.nodes.new('ShaderNodeMixShader');nt.links.new(lp.outputs['Is Camera Ray'],mix.inputs[0]);nt.links.new(original.outputs[0],mix.inputs[1]);nt.links.new(camera_bg.outputs[0],mix.inputs[2]);nt.links.new(mix.outputs[0],out.inputs[0])
  # Control softbox reflections and use a physically small micro-finish.
  for name,val in [('Cool long window rim',.32),('Large warm museum softbox',.6),('Front porcelain silk',.3)]:bpy.data.lights[name].specular_factor=val
  nt=bpy.data.materials['Honed graphite limestone | calcite veins and polish'].node_tree;p=nt.nodes.get('Principled BSDF')
  for n in nt.nodes:
   if n.type=='BUMP':n.inputs['Strength'].default_value=.035;n.inputs['Distance'].default_value=.000035
   if n.type=='MAP_RANGE':n.inputs['To Min'].default_value=.17;n.inputs['To Max'].default_value=.23
  # Non-periodic calcite threads in the polished stone, no image tiling.
  no=nt.nodes.new('ShaderNodeTexNoise');no.inputs['Scale'].default_value=1.35;no.inputs['Detail'].default_value=5;no.inputs['Roughness'].default_value=.7;no.inputs['Distortion'].default_value=2.3
  coord=next(n for n in nt.nodes if n.type=='TEX_COORD');nt.links.new(coord.outputs['Object'],no.inputs['Vector'])
  ramp=nt.nodes.new('ShaderNodeValToRGB');cr=ramp.color_ramp;cr.elements[0].position=.48;cr.elements[0].color=(0,0,0,1);cr.elements[1].position=.492;cr.elements[1].color=(.22,.22,.22,1);e=cr.elements.new(.502);e.color=(0,0,0,1);nt.links.new(no.outputs['Fac'],ramp.inputs[0])
  old=p.inputs['Base Color'].links[0].from_socket;mixc=nt.nodes.new('ShaderNodeMixRGB');mixc.blend_type='MIX';nt.links.new(ramp.outputs[0],mixc.inputs[0]);nt.links.new(old,mixc.inputs[1]);mixc.inputs[2].default_value=(.22,.25,.25,1);nt.links.new(mixc.outputs[0],p.inputs['Base Color'])
  bpy.data.objects['Foreground architectural reveal'].location.x=-1.68;bpy.data.objects['Foreground bronze edge'].location.x=-1.57
  # Warm grazed stone texture, imperceptible at distance but breaks pristine CG flats.
  nt=bpy.data.materials['Warm limestone architecture'].node_tree;p=nt.nodes.get('Principled BSDF');n=nt.nodes.new('ShaderNodeTexNoise');n.inputs['Scale'].default_value=38;n.inputs['Detail'].default_value=3;b=nt.nodes.new('ShaderNodeBump');b.inputs['Strength'].default_value=.13;b.inputs['Distance'].default_value=.001;nt.links.new(n.outputs['Fac'],b.inputs['Height']);nt.links.new(b.outputs[0],p.inputs['Normal'])
  sc.cycles.samples=64;sc.cycles.adaptive_threshold=.025
  sc['lookdev_revision']=2
 sc.frame_set(1);bpy.ops.wm.save_as_mainfile(filepath=ROOT+'/out/scene.blend')

def polish_final():
 sc=bpy.context.scene
 # Glossy rays see a controlled cool environment; the supplied HDR still illuminates diffuse paths.
 nt=sc.world.node_tree;lp=next(n for n in nt.nodes if n.type=='LIGHT_PATH');mix=next(n for n in nt.nodes if n.type=='MIX_SHADER');add=nt.nodes.new('ShaderNodeMath');add.operation='MAXIMUM';nt.links.new(lp.outputs['Is Camera Ray'],add.inputs[0]);nt.links.new(lp.outputs['Is Glossy Ray'],add.inputs[1]);nt.links.new(add.outputs[0],mix.inputs[0])
 sc.cycles.sample_clamp_indirect=3;sc.cycles.sample_clamp_direct=12;sc.cycles.blur_glossy=1;sc.cycles.caustics_reflective=False;sc.cycles.caustics_refractive=False
 sc.cycles.use_denoising=True
 sc.view_layers[0].cycles.use_denoising=True
 sc.view_layers[0].cycles.denoising_store_passes=True
 sc.use_nodes=True;nt=sc.node_tree;nt.nodes.clear();rl=nt.nodes.new('CompositorNodeRLayers');dn=nt.nodes.new('CompositorNodeDenoise');dn.prefilter='ACCURATE';nt.links.new(rl.outputs['Image'],dn.inputs['Image']);nt.links.new(rl.outputs['Denoising Normal'],dn.inputs['Normal']);nt.links.new(rl.outputs['Denoising Albedo'],dn.inputs['Albedo']);out=nt.nodes.new('CompositorNodeComposite');nt.links.new(dn.outputs['Image'],out.inputs[0])
 sc['lookdev_revision']=3
 bpy.ops.wm.save_as_mainfile(filepath=os.path.dirname(os.path.abspath(__file__))+'/out/scene.blend')

def optimize_delivery():
 sc=bpy.context.scene
 sc.cycles.volume_step_rate=4
 sc.cycles.samples=64
 sc.cycles.adaptive_threshold=.025
 sc.render.use_persistent_data=True
 mat=bpy.data.materials['Airborne porcelain powder | eroded 3D density']
 # End the fading powder at 7.7 seconds instead of marching invisible bounds to 9.4 s.
 fc=mat.node_tree.animation_data.action.fcurves[0]
 for idx in range(len(fc.keyframe_points)-1,-1,-1):
  if fc.keyframe_points[idx].co.x>=175:fc.keyframe_points.remove(fc.keyframe_points[idx])
 fc.keyframe_points.insert(175,.05);fc.keyframe_points.insert(185,0);fc.keyframe_points.insert(240,0)
 for k in fc.keyframe_points:k.interpolation='LINEAR'
 for o in bpy.data.objects:
  if o.name.startswith('Porcelain dust puff'):
   for fc2 in o.animation_data.action.fcurves:
    if fc2.data_path=='hide_render':
     for idx in range(len(fc2.keyframe_points)-1,-1,-1):
      if fc2.keyframe_points[idx].co.x>87:fc2.keyframe_points.remove(fc2.keyframe_points[idx])
   o.hide_render=False;o.keyframe_insert('hide_render',frame=174);o.hide_render=True;o.keyframe_insert('hide_render',frame=175)
 sc['delivery_optimization']='64 samples; OPTIX plus compositor OIDN; volume step rate 4; powder fades to zero at frame 185; persistent data.'
 sc.frame_set(1)
 bpy.ops.wm.save_as_mainfile(filepath=os.path.dirname(os.path.abspath(__file__))+'/out/scene.blend')

def cinema_refine(stage):
 sc=bpy.context.scene
 if stage==1:
  # Subject-led warm key, restrained cool fill, and nonperiodic stone polish.
  for name,power in [('Large warm museum softbox',760),('Cool long window rim',1080),('Front porcelain silk',65)]:
   bpy.data.lights[name].energy=power
  key=bpy.data.lights['Large warm museum softbox'];key.size=2.4;key.color=(1,.76,.52)
  bpy.data.lights['Cool long window rim'].specular_factor=.45
  sc.view_settings.exposure=-.35
  nt=bpy.data.materials['Honed graphite limestone | calcite veins and polish'].node_tree
  p=nt.nodes.get('Principled BSDF');coord=next(n for n in nt.nodes if n.type=='TEX_COORD')
  direction=nt.nodes.new('ShaderNodeVectorMath');direction.operation='MULTIPLY';direction.inputs[1].default_value=(1.1,9,1)
  nt.links.new(coord.outputs['Object'],direction.inputs[0])
  polish=noise(nt,3.2,3,.65);nt.links.new(direction.outputs[0],polish.inputs['Vector'])
  rough=nt.nodes.new('ShaderNodeMapRange');rough.inputs['To Min'].default_value=.22;rough.inputs['To Max'].default_value=.33
  nt.links.new(polish.outputs['Fac'],rough.inputs[0]);nt.links.new(rough.outputs[0],p.inputs['Roughness'])
  for n in nt.nodes:
   if n.type=='VALTORGB' and len(n.color_ramp.elements)==3:
    n.color_ramp.elements[1].color=(.48,.48,.48,1)
  sc['cinema_repair_revision']=1
 if stage==2:
  # A lower aftermath view keeps large curved pieces readable while the arcade recedes.
  cam=sc.camera;focus=bpy.data.objects['Focus | moving porcelain plane']
  cam.animation_data_clear();focus.animation_data_clear()
  for f,loc,target in [(1,(2.15,-4.85,.88),(-.08,.10,.65)),(65,(1.95,-4.5,.75),(0,.1,.48)),(110,(1.68,-3.85,.62),(.12,.08,.24)),(175,(1.30,-3.05,.52),(.26,.10,.16)),(240,(1.04,-2.60,.48),(.32,.12,.13))]:
   cam.location=loc;aim(cam,target);cam.keyframe_insert('location',frame=f);cam.keyframe_insert('rotation_euler',frame=f)
   focus.location=target;focus.keyframe_insert('location',frame=f)
  cam.data.dof.aperture_fstop=6.3
  raw=bpy.data.materials['Fracture faces | unglazed chalk-white ceramic'].node_tree.nodes.get('Principled BSDF')
  raw.inputs['Roughness'].default_value=.8;raw.inputs['Coat Weight'].default_value=0
  sc.cycles.volume_step_rate=4
  sc.cycles.samples=64;sc.cycles.adaptive_threshold=.025
  quaternion_sign_fixes=0
  for obj in sc.objects:
   if not obj.name.startswith('Porcelain shard') or not obj.animation_data:continue
   curves=sorted([c for c in obj.animation_data.action.fcurves if c.data_path=='rotation_quaternion'],key=lambda c:c.array_index)
   previous=Quaternion([curve.keyframe_points[0].co.y for curve in curves])
   for k in range(1,len(curves[0].keyframe_points)):
    rotation=Quaternion([curve.keyframe_points[k].co.y for curve in curves])
    if rotation.dot(previous)<0:
     rotation.negate();quaternion_sign_fixes+=1
     for curve,value in zip(curves,rotation):curve.keyframe_points[k].co.y=value
    previous=rotation
   for curve in curves:curve.update()
  sc['quaternion_hemisphere_fixes']=quaternion_sign_fixes
  sc['cinema_repair_revision']=2
 if stage==3:
  nt=bpy.data.materials['Porcelain | hand-painted cobalt under a clear fired glaze'].node_tree
  p=nt.nodes.get('Principled BSDF');uv=nt.nodes.new('ShaderNodeUVMap');uv.uv_map='Continuous painted surface'
  for node in nt.nodes:
   if node.type=='TEX_NOISE':nt.links.new(uv.outputs['UV'],node.inputs['Vector'])
  fired=noise(nt,44,3,.62);nt.links.new(uv.outputs['UV'],fired.inputs['Vector'])
  rough=nt.nodes.new('ShaderNodeMapRange');rough.inputs['To Min'].default_value=.14;rough.inputs['To Max'].default_value=.22
  nt.links.new(fired.outputs['Fac'],rough.inputs[0]);nt.links.new(rough.outputs[0],p.inputs['Roughness'])
  coat=nt.nodes.new('ShaderNodeMapRange');coat.inputs['To Min'].default_value=.09;coat.inputs['To Max'].default_value=.16
  nt.links.new(fired.outputs['Fac'],coat.inputs[0]);nt.links.new(coat.outputs[0],p.inputs['Coat Roughness'])
  nt=bpy.data.materials['Honed graphite limestone | calcite veins and polish'].node_tree
  for node in nt.nodes:
   if node.type=='VALTORGB' and len(node.color_ramp.elements)==3:node.color_ramp.elements[1].color=(.28,.28,.28,1)
  # A constant submillimetric presentation offset compensates the conservative hull inset.
  offset=.0007-sc.get('presentation_floor_clearance_offset_m',0)
  for obj in sc.objects:
   if obj.name.startswith('Porcelain shard') and obj.animation_data:
    for curve in obj.animation_data.action.fcurves:
     if curve.data_path=='location' and curve.array_index==2:
      for key in curve.keyframe_points:
       key.co.y+=offset;key.handle_left.y+=offset;key.handle_right.y+=offset
      curve.update()
  sc['presentation_floor_clearance_offset_m']=.0007
  sc['cinema_repair_revision']=3
 if stage==4:
  cam=sc.camera;focus=bpy.data.objects['Focus | moving porcelain plane']
  sc.frame_set(240);cam.location=(1.15,-2.40,.45);target=(.28,.12,.13);aim(cam,target)
  cam.keyframe_insert('location',frame=240);cam.keyframe_insert('rotation_euler',frame=240)
  focus.location=target;focus.keyframe_insert('location',frame=240)
  cam.data.dof.aperture_fstop=7.1
  bpy.data.lights['Cool long window rim'].specular_factor=.50
  sc.render.motion_blur_shutter=.25
  sc.cycles.samples=48;sc.cycles.adaptive_threshold=.03;sc.cycles.volume_step_rate=12
  sc['cinema_repair_revision']=4
 sc.frame_set(1);bpy.context.preferences.filepaths.save_version=0
 bpy.ops.wm.save_as_mainfile(filepath=ROOT+'/out/scene.blend')

def manufactured_stone_floor(revision=1):
    """Change only the floor UVs and shader, retaining the verified physical scene."""
    scene = bpy.context.scene
    floor = bpy.data.objects['Polished limestone floor | collision slab']
    material = floor.data.materials[0]
    height = PROFILE[-1][0]
    # Rectangular cuts subdivide the preserved 2 m joint grid without geometry edits.
    slab_a = 2.0
    slab_b = 2.0 if revision == 1 else 1.0
    joint_width = 0.002 * height
    wavelength = 0.50 if revision >= 3 else 0.42
    uv_layer = floor.data.uv_layers.get('StonePlanar')
    if uv_layer is None:
        uv_layer = floor.data.uv_layers.new(name='StonePlanar')
    for loop in floor.data.loops:
        world = floor.matrix_world @ floor.data.vertices[loop.vertex_index].co
        uv_layer.data[loop.index].uv = (world.x / slab_a, world.y / slab_b)

    tree = material.node_tree
    tree.nodes.clear()
    nodes, links = tree.nodes, tree.links
    output = nodes.new('ShaderNodeOutputMaterial')
    principled = nodes.new('ShaderNodeBsdfPrincipled')
    principled.inputs['Metallic'].default_value = 0
    principled.inputs['IOR'].default_value = 1.5
    principled.inputs['Specular IOR Level'].default_value = 0.5
    principled.inputs['Coat Weight'].default_value = 0
    links.new(principled.outputs['BSDF'], output.inputs['Surface'])
    uv = nodes.new('ShaderNodeUVMap')
    uv.uv_map = 'StonePlanar'
    separate = nodes.new('ShaderNodeSeparateXYZ')
    links.new(uv.outputs['UV'], separate.inputs[0])
    slab_coordinates = nodes.new('ShaderNodeCombineXYZ')
    boundary_masks = []
    for axis, dimension in [('X', slab_a), ('Y', slab_b)]:
        fraction = nodes.new('ShaderNodeMath')
        fraction.operation = 'FRACT'
        links.new(separate.outputs[axis], fraction.inputs[0])
        links.new(fraction.outputs[0], slab_coordinates.inputs[axis])
        remaining = nodes.new('ShaderNodeMath')
        remaining.operation = 'SUBTRACT'
        remaining.inputs[0].default_value = 1
        links.new(fraction.outputs[0], remaining.inputs[1])
        distance = nodes.new('ShaderNodeMath')
        distance.operation = 'MINIMUM'
        links.new(fraction.outputs[0], distance.inputs[0])
        links.new(remaining.outputs[0], distance.inputs[1])
        boundary = nodes.new('ShaderNodeMath')
        boundary.operation = 'LESS_THAN'
        boundary.inputs[1].default_value = joint_width / dimension
        links.new(distance.outputs[0], boundary.inputs[0])
        boundary_masks.append(boundary)
    joints = nodes.new('ShaderNodeMath')
    joints.operation = 'MAXIMUM'
    links.new(boundary_masks[0].outputs[0], joints.inputs[0])
    links.new(boundary_masks[1].outputs[0], joints.inputs[1])

    cell_index = nodes.new('ShaderNodeVectorMath')
    cell_index.operation = 'SUBTRACT'
    links.new(uv.outputs[0], cell_index.inputs[0])
    links.new(slab_coordinates.outputs[0], cell_index.inputs[1])
    slab_seed = nodes.new('ShaderNodeTexWhiteNoise')
    links.new(cell_index.outputs[0], slab_seed.inputs['Vector'])
    cut_angle = nodes.new('ShaderNodeMapRange')
    cut_angle.inputs['To Min'].default_value = 0.35
    cut_angle.inputs['To Max'].default_value = 0.70
    links.new(slab_seed.outputs['Value'], cut_angle.inputs['Value'])
    rotated = nodes.new('ShaderNodeVectorRotate')
    rotated.rotation_type = 'AXIS_ANGLE'
    rotated.inputs['Axis'].default_value = (0, 0, 1)
    links.new(cut_angle.outputs['Result'], rotated.inputs['Angle'])
    physical_aspect = nodes.new('ShaderNodeVectorMath')
    physical_aspect.operation = 'MULTIPLY'
    physical_aspect.inputs[1].default_value = (1, slab_b / slab_a, 1)
    links.new(slab_coordinates.outputs[0], physical_aspect.inputs[0])
    links.new(physical_aspect.outputs[0], rotated.inputs['Vector'])
    phase = nodes.new('ShaderNodeVectorMath')
    phase.operation = 'MULTIPLY'
    phase.inputs[1].default_value = (4, 4, 0)
    links.new(slab_seed.outputs['Color'], phase.inputs[0])
    cut_field = nodes.new('ShaderNodeVectorMath')
    cut_field.operation = 'ADD'
    links.new(rotated.outputs[0], cut_field.inputs[0])
    links.new(phase.outputs[0], cut_field.inputs[1])

    erosion = noise(tree, slab_a / wavelength if revision == 1 else 2.2, 3, 0.65)
    erosion.name = 'Coordinate erosion | winding mineral ribbons'
    links.new(cut_field.outputs[0], erosion.inputs['Vector'])
    centered = nodes.new('ShaderNodeVectorMath')
    centered.operation = 'SUBTRACT'
    centered.inputs[1].default_value = (0.5, 0.5, 0.5)
    links.new(erosion.outputs['Color'], centered.inputs[0])
    warp = nodes.new('ShaderNodeVectorMath')
    warp.operation = 'MULTIPLY'
    warp_amplitude = 0.1 * wavelength if revision == 1 else 0.18
    warp.inputs[1].default_value = (warp_amplitude / slab_a, warp_amplitude / slab_a, 0)
    links.new(centered.outputs[0], warp.inputs[0])
    distorted = nodes.new('ShaderNodeVectorMath')
    distorted.operation = 'ADD'
    links.new(cut_field.outputs[0], distorted.inputs[0])
    links.new(warp.outputs[0], distorted.inputs[1])
    wave = nodes.new('ShaderNodeTexWave')
    wave.name = 'Mineral ribbons | calibrated physical spacing'
    wave.wave_type = 'BANDS'
    wave.bands_direction = 'X'
    wave.wave_profile = 'SIN'
    # A rendered 4 m strip measured 0.628125 m at Scale 1 in these UVs.
    wave.inputs['Scale'].default_value = 0.628125 / wavelength
    wave.inputs['Distortion'].default_value = 3 if revision == 1 else 9
    wave.inputs['Detail'].default_value = 3
    wave.inputs['Detail Scale'].default_value = 3.5 if revision >= 3 else 1.8
    links.new(distorted.outputs[0], wave.inputs['Vector'])
    mineral = nodes.new('ShaderNodeValToRGB')
    mineral.name = 'Narrow graphite cores and pale calcite shoulders'
    ramp = mineral.color_ramp
    ramp.elements.remove(ramp.elements[1])
    colors = [(0, (.025, .031, .033, 1)), (.008, (.030, .037, .039, 1)),
              (.025, (.095, .109, .112, 1)), (.09, (.18, .19, .186, 1)),
              (.23, (.145, .156, .153, 1)), (1, (.135, .146, .143, 1))]
    if revision >= 3:
        colors = [(0, (.04, .047, .047, 1)), (.004, (.045, .052, .052, 1)),
                  (.025, (.095, .109, .108, 1)), (.09, (.16, .173, .167, 1)),
                  (.23, (.13, .143, .137, 1)), (1, (.12, .133, .127, 1))]
    for index, (position, color) in enumerate(colors):
        element = ramp.elements[0] if index == 0 else ramp.elements.new(position)
        element.position, element.color = position, color
    links.new(wave.outputs['Fac'], mineral.inputs[0])
    joint_color = nodes.new('ShaderNodeMixRGB')
    joint_color.inputs[2].default_value = (.038, .043, .043, 1)
    links.new(joints.outputs[0], joint_color.inputs[0])
    if revision >= 2:
        secondary = nodes.new('ShaderNodeTexWave')
        secondary.name = 'Subordinate oblique mineral threads'
        secondary.wave_type = 'BANDS'
        secondary.bands_direction = 'Y'
        secondary.inputs['Scale'].default_value = 2.8
        secondary.inputs['Distortion'].default_value = 12
        secondary.inputs['Detail'].default_value = 4
        links.new(distorted.outputs[0], secondary.inputs['Vector'])
        secondary_color = nodes.new('ShaderNodeValToRGB')
        secondary_color.color_ramp.elements[0].position = 0.015
        secondary_color.color_ramp.elements[0].color = (.035, .045, .045, 1)
        secondary_color.color_ramp.elements[1].position = 0.15
        secondary_color.color_ramp.elements[1].color = (.145, .156, .153, 1)
        links.new(secondary.outputs['Fac'], secondary_color.inputs[0])
        mineral_mix = nodes.new('ShaderNodeMixRGB')
        mineral_mix.inputs[0].default_value = 0.1
        links.new(mineral.outputs[0], mineral_mix.inputs[1])
        links.new(secondary_color.outputs[0], mineral_mix.inputs[2])
        links.new(mineral_mix.outputs[0], joint_color.inputs[1])
    else:
        links.new(mineral.outputs[0], joint_color.inputs[1])
    if revision >= 3:
        stone_color = joint_color.inputs[1].links[0].from_socket
        slab_tint = nodes.new('ShaderNodeMapRange')
        slab_tint.inputs['To Min'].default_value = 0.92
        slab_tint.inputs['To Max'].default_value = 1.06
        links.new(slab_seed.outputs['Value'], slab_tint.inputs['Value'])
        tint = nodes.new('ShaderNodeMixRGB')
        tint.blend_type = 'MULTIPLY'
        tint.inputs[0].default_value = 1
        links.new(stone_color, tint.inputs[1])
        links.new(slab_tint.outputs['Result'], tint.inputs[2])
        links.new(tint.outputs[0], joint_color.inputs[1])
    links.new(joint_color.outputs[0], principled.inputs['Base Color'])

    polish = noise(tree, 55, 2, 0.55)
    polish.name = 'Independent microscopic polish'
    links.new(cut_field.outputs[0], polish.inputs['Vector'])
    roughness = nodes.new('ShaderNodeMapRange')
    mean_roughness = 0.14 if revision == 1 else 0.12
    roughness.inputs['To Min'].default_value = mean_roughness - 0.015
    roughness.inputs['To Max'].default_value = mean_roughness + 0.015
    links.new(polish.outputs['Fac'], roughness.inputs['Value'])
    links.new(roughness.outputs['Result'], principled.inputs['Roughness'])
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.05
    bump.inputs['Distance'].default_value = 0.00003 * height
    links.new(polish.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], principled.inputs['Normal'])
    material['slab_dimensions_m'] = (slab_a, slab_b)
    material['joint_width_m'] = joint_width
    material['nominal_vein_spacing_m'] = wavelength
    material['polish_roughness_range'] = (mean_roughness - 0.015, mean_roughness + 0.015)
    scene['floor_repair_revision'] = revision
    scene.frame_set(1)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=ROOT + '/out/scene.blend')

def measured_camera_revision(revision=3):
    """Fit the preserved Bullet envelope, changing only shot controls and a static return."""
    from bpy_extras.object_utils import world_to_camera_view
    scene = bpy.context.scene
    camera = scene.camera
    shards = [obj for obj in scene.objects if obj.name.startswith('Porcelain shard')]
    height = PROFILE[-1][0]
    scene.frame_set(1)
    graph = bpy.context.evaluated_depsgraph_get()
    opening_vertices = []
    front_candidates = []
    for obj in shards:
        evaluated = obj.evaluated_get(graph)
        coordinates = np.empty(len(evaluated.data.vertices) * 3, dtype=np.float32)
        evaluated.data.vertices.foreach_get('co', coordinates)
        coordinates = coordinates.reshape(-1, 3)
        matrix = np.asarray(evaluated.matrix_world)
        world = coordinates @ matrix[:3, :3].T + matrix[:3, 3]
        opening_vertices.append(world)
        # A real decorated surface sample follows the intact simulation until the focus handoff.
        for index in np.flatnonzero((world[:, 2] > 1.10) & (world[:, 2] < 1.24)):
            front_candidates.append((world[index, 1], obj.name, coordinates[index].copy()))
    opening_vertices = np.concatenate(opening_vertices)
    center = (opening_vertices.min(axis=0) + opening_vertices.max(axis=0)) * 0.5
    front_sample = min(front_candidates, key=lambda sample: sample[0])
    focus_shard = bpy.data.objects[front_sample[1]]
    focus_local = Vector(front_sample[2])
    camera.animation_data_clear()
    camera.data.animation_data_clear()
    camera.data.lens = 1.4 * 43.0
    camera.data.sensor_fit = 'HORIZONTAL'
    camera.data.shift_y = 0
    sensor_height = camera.data.sensor_width * scene.render.resolution_y / scene.render.resolution_x
    distance_guess = camera.data.lens * height / (0.5 * sensor_height)
    # Projection trials refine the frontoparallel distance to 3.90 m and the postcontact union to 4.20 m.
    opening_aim = Vector((center[0], center[1], center[2] - 0.12 * height))
    opening_location = Vector((center[0] + 0.43 * 3.90, center[1] - 0.903 * 3.90, 0.65625 * height))
    impact_location = Vector((2.056, -3.8926, 0.65625 * height))
    impact_aim = Vector((0.25, -0.10, 0.18))
    scene.frame_set(88)
    graph = bpy.context.evaluated_depsgraph_get()
    contact_vertices = [obj.evaluated_get(graph).matrix_world @ Vector(corner) for obj in shards for corner in obj.evaluated_get(graph).bound_box]
    contact_center = (np.min(contact_vertices, axis=0) + np.max(contact_vertices, axis=0)) * 0.5
    impact_focus = Vector((contact_center[0], contact_center[1] - 0.10, 0.04))
    focus = bpy.data.objects.get('ShotFocus')
    if focus is None:
        focus = bpy.data.objects.new('ShotFocus', None)
        bpy.context.collection.objects.link(focus)
    focus.animation_data_clear()
    camera.data.dof.focus_object = focus
    camera.data.dof.use_dof = True
    camera.data.dof.aperture_fstop = 4.0 if revision < 3 else 5.656854249
    camera.data.dof.aperture_blades = 9
    def smooth_progress(frame, start, end):
        progress = max(0.0, min(1.0, (frame - start) / (end - start)))
        return progress * progress * (3.0 - 2.0 * progress)
    transformation_log = []
    for frame in range(1, 241):
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        dolly = smooth_progress(frame, 36, 80)
        pan = smooth_progress(frame, 45, 80)
        handoff = smooth_progress(frame, 60, 80)
        camera.location = opening_location.lerp(impact_location, dolly)
        target = opening_aim.lerp(impact_aim, pan)
        camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()
        camera.data.shift_x = 0.10 * (1.0 - dolly)
        decorated_front = focus_shard.evaluated_get(graph).matrix_world @ focus_local
        focus.location = decorated_front.lerp(impact_focus, handoff)
        camera.keyframe_insert('location', frame=frame)
        camera.keyframe_insert('rotation_euler', frame=frame)
        camera.data.keyframe_insert('shift_x', frame=frame)
        focus.keyframe_insert('location', frame=frame)
        transformation_log.append({'frame': frame, 'location': list(camera.location), 'rotation_euler': list(camera.rotation_euler), 'shift_x': camera.data.shift_x, 'focus': list(focus.location)})
    for animated in [camera, camera.data, focus]:
        for curve in animated.animation_data.action.fcurves:
            for key in curve.keyframe_points:
                key.interpolation = 'LINEAR'
    scene.frame_set(1)
    # A static near return replaces the natural masking lost to the tighter field of view.
    # It stays outside the swept debris and contributes only to camera rays.
    return_name = 'Shot framing return | render only'
    framing = bpy.data.objects.get(return_name)
    if revision >= 2:
        if framing is None:
            framing = cube(return_name, (0, 0, 1.5), (0.08, 0.06, 3.2), bpy.data.materials['Shadowed walnut wall panels'], 0.004)
        rotation = camera.rotation_euler.to_matrix()
        right = rotation @ Vector((1, 0, 0))
        forward = rotation @ Vector((0, 0, -1))
        depth = 1.5
        horizontal = (0.025 - 0.5 + camera.data.shift_x) * depth * camera.data.sensor_width / camera.data.lens
        position = camera.location + forward * depth + right * horizontal
        framing.location = position
        framing.dimensions = (0.13, 0.06, 2.0)
        framing.rotation_euler = (camera.rotation_euler.to_quaternion() @ Quaternion((1, 0, 0), math.pi / 2)).to_euler()
        framing.visible_camera = True
        framing.visible_shadow = False
        framing.visible_diffuse = False
        framing.visible_glossy = False
        framing.visible_transmission = False
        framing.visible_volume_scatter = False
        framing['render_only_framing'] = True
        # Solve the actual evaluated projected right edge to 7% coverage.
        for iteration in range(6):
            bpy.context.view_layer.update()
            projected = [world_to_camera_view(scene, camera, framing.matrix_world @ Vector(corner)) for corner in framing.bound_box]
            upper_x = max(point.x for point in projected)
            correction = (0.07 - upper_x) * depth * camera.data.sensor_width / camera.data.lens
            framing.location += right * correction
        framing['opening_edge_coverage'] = upper_x
    elif framing is not None:
        bpy.data.objects.remove(framing, do_unlink=True)
    scene['camera_repair_revision'] = revision
    scene['camera_frontoparallel_distance_guess_m'] = distance_guess
    scene['camera_transition_end_frame'] = 80
    scene['camera_dolly_displacement_m'] = (impact_location - opening_location).length
    json.dump(transformation_log, open(ROOT + '/out/camera_transformation_log.json', 'w'), indent=2)
    scene.frame_set(1)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=ROOT + '/out/scene.blend')

def gallery_construction_revision(revision=3):
    """Repair the camera-visible gallery around the preserved physical shot."""
    scene = bpy.context.scene
    scene.frame_set(1)
    prefix = 'Gallery repair |'
    for obj in list(scene.objects):
        if obj.name.startswith((prefix, 'Gallery light |')):
            bpy.data.objects.remove(obj, do_unlink=True)
    for material in list(bpy.data.materials):
        if material.name.startswith(prefix) and material.users == 0:
            bpy.data.materials.remove(material)
    receivers = bpy.data.collections.get('GalleryReceivers')
    if receivers is None:
        receivers = bpy.data.collections.new('GalleryReceivers')
        scene.collection.children.link(receivers)
    for obj in list(receivers.objects):
        receivers.objects.unlink(obj)

    pale = mat(prefix + 'lime plaster', (.34, .31, .265), .5)
    stone = mat(prefix + 'blue-grey honed stone', (.075, .085, .10), .2)
    wood = mat(prefix + 'walnut frame satin', (.075, .035, .016), .3)
    wood_tree = wood.node_tree
    geometry = wood_tree.nodes.new('ShaderNodeNewGeometry')
    stretch = wood_tree.nodes.new('ShaderNodeVectorMath')
    stretch.operation = 'MULTIPLY'
    stretch.inputs[1].default_value = (18, 2, .7)
    wood_tree.links.new(geometry.outputs['Position'], stretch.inputs[0])
    grain = noise(wood_tree, 2, 2, .6)
    wood_tree.links.new(stretch.outputs['Vector'], grain.inputs['Vector'])
    tint = wood_tree.nodes.new('ShaderNodeValToRGB')
    tint.color_ramp.elements[0].color = (.048, .021, .009, 1)
    tint.color_ramp.elements[1].color = (.095, .046, .022, 1)
    wood_tree.links.new(grain.outputs['Fac'], tint.inputs[0])
    wood_tree.links.new(tint.outputs['Color'], wood_tree.nodes.get('Principled BSDF').inputs['Base Color'])
    if revision >= 3:
        plaster_tree = pale.node_tree
        surface = plaster_tree.nodes.get('Principled BSDF')
        position = plaster_tree.nodes.new('ShaderNodeNewGeometry')
        texture = noise(plaster_tree, 110, 2, .6)
        plaster_tree.links.new(position.outputs['Position'], texture.inputs['Vector'])
        finish = plaster_tree.nodes.new('ShaderNodeMapRange')
        finish.inputs['To Min'].default_value = .46
        finish.inputs['To Max'].default_value = .56
        plaster_tree.links.new(texture.outputs['Fac'], finish.inputs[0])
        plaster_tree.links.new(finish.outputs[0], surface.inputs['Roughness'])
        bump = plaster_tree.nodes.new('ShaderNodeBump')
        bump.inputs['Distance'].default_value = .00007
        bump.inputs['Strength'].default_value = .05
        plaster_tree.links.new(texture.outputs['Fac'], bump.inputs['Height'])
        plaster_tree.links.new(bump.outputs['Normal'], surface.inputs['Normal'])
    deep = mat(prefix + 'deep recess mineral', (.065, .085, .11) if revision >= 2 else (.09, .115, .14), .5)

    def construction(name, location, dimensions, material, bevel=.006):
        obj = cube(prefix + name, location, dimensions, material, bevel)
        receivers.objects.link(obj)
        obj['gallery_construction'] = True
        return obj

    # Existing support, impact floor, foreground masking and lights stay intact.
    for obj in scene.objects:
        if obj.name.startswith(('Recessed art surround', 'Muted gallery canvas')):
            obj.hide_render = True
        if obj.name.startswith(('Gallery limestone pier', 'Pier bronze reveal')) and obj.location.x < 0:
            obj.hide_render = obj.location.y > 4
            if not obj.hide_render:
                obj.data.materials.clear()
                obj.data.materials.append(stone if obj.name.startswith('Gallery limestone pier') else wood)
                receivers.objects.link(obj)
        if obj.name.startswith('Receding overhead lintel'):
            obj.hide_render = obj.location.y > 4
            if not obj.hide_render:
                obj.data.materials.clear()
                obj.data.materials.append(pale)
                receivers.objects.link(obj)
    wall = bpy.data.objects['Left gallery wall']
    wall.location.x = -4.92
    wall.data.materials.clear()
    wall.data.materials.append(pale)
    receivers.objects.link(wall)
    bpy.data.objects['Far wall'].hide_render = True

    hall_width = 7.2
    recess_depth = .12 * hall_width
    ceiling_depth = .08 * hall_width
    # Broad load-bearing faces and side returns establish actual wall depth.
    construction('near lime wall face', (-3.98, -.7, 2.35), (.24, 8.0, 4.7), pale)
    construction('near walnut dado', (-3.84, -.7, .46), (.045, 8.0, .86), wood)
    construction('near stone skirting', (-3.79, -.7, .085), (.09, 8.0, .17), stone)
    construction('continuous near dado rail', (-3.78, -.7, .91), (.085, 8.0, .075), wood)
    # Different bay widths share continuous, construction-scale trim.
    for index, (start, end, height) in enumerate([(3.4, 7.35, 3.72), (7.35, 12.55, 3.40)]):
        width = end - start
        trim_width = .04 * width
        reveal_depth = .02 * width
        back_x = -3.98 - recess_depth
        center = (start + end) / 2
        construction('bay %d recessed plaster' % index, (back_x, center, height / 2), (.12, width, height), pale)
        for side, y in [('near', start), ('far', end)]:
            construction('bay %d %s deep stone jamb' % (index, side), (-4.38, y, height / 2), (recess_depth, .22, height), stone)
            construction('bay %d %s walnut stile' % (index, side), (back_x + .10, y + (trim_width / 2 if side == 'near' else -trim_width / 2), height / 2), (reveal_depth, trim_width, height), wood)
        for label, z in [('sill', .24), ('head', height - trim_width / 2)]:
            construction('bay %d walnut %s' % (index, label), (back_x + .10, center, z), (reveal_depth, width, trim_width), wood)
        construction('bay %d deep stone soffit' % index, (-4.38, center, height + .11), (recess_depth, width, .22), stone)
        construction('bay %d walnut lower field' % index, (back_x + .08, center, .60), (.08, width - 2 * trim_width, .62), wood)
        construction('bay %d stone base' % index, (-4.36, center, .09), (recess_depth, width, .18), stone)
    # Continuous ceiling levels replace a row of equally spaced lintels.
    construction('upper recessed ceiling', (0, 8.1, 4.98), (7.8, 10, .20), pale)
    construction('left ceiling return fascia', (-3.83, 8.0, 4.65), (.32, 9.5, ceiling_depth), stone)
    construction('left ceiling return soffit', (-3.43, 8.0, 4.35), (1.1, 9.5, .10), pale)
    construction('continuous walnut cornice', (-3.08, 8.0, 4.29), (.12, 9.5, .10), wood)
    construction('terminal lowered ceiling', (-.7, 15.0, 3.97), (6.2, 5.4, .20), pale)
    construction('ceiling transition riser', (-.7, 12.28, 4.46), (6.2, .24, .96), stone)

    # The offset portal opens into a broad recessed hall with a side passage.
    swept_end = .648835957
    available_depth = 20.0 - swept_end
    terminal_y = swept_end + .7 * available_depth
    portal_left, portal_right = -3.42, .80
    portal_height = 3.62
    construction('terminal left wall', (-3.74, terminal_y, 1.97), (.64, .34, 3.94), pale)
    construction('terminal right wall', (2.33, terminal_y, 1.97), (3.06, .34, 3.94), pale)
    construction('terminal upper wall', (-.10, terminal_y, 4.34), (7.6, .34, .86), pale)
    for side, x in [('left', portal_left), ('right', portal_right)]:
        construction('terminal %s stone reveal' % side, (x, terminal_y + .29, portal_height / 2), (.22, .98, portal_height), stone)
        construction('terminal %s walnut edge' % side, (x + (.13 if side == 'left' else -.13), terminal_y - .20, portal_height / 2), (.075, .10, portal_height), wood)
    construction('terminal stone header', ((portal_left + portal_right) / 2, terminal_y + .29, portal_height + .11), (portal_right - portal_left + .22, .98, .22), stone)
    construction('recess rear plane with side opening', (-.65, 18.45, 1.95), (3.35, .24, 3.90), deep)
    construction('side passage left return', (-3.62, 19.75, 1.95), (.22, 7.1, 3.90), stone)
    construction('side passage distant plane', (-2.97, 23.15, 1.95), (1.45, .24, 3.90), deep)
    construction('side passage ceiling', (-2.95, 20.3, 3.99), (1.52, 6.0, .16), pale)
    construction('rear stone skirting', (-.65, 18.27, .11), (3.35, .12, .22), stone)
    if revision >= 2:
        construction('rear plane lower recessed field', (-.65, 18.23, .75), (3.35, .18, 1.05), stone)
        construction('rear plane walnut material boundary', (-.65, 18.10, 1.30), (3.35, .075, .065), wood)

    warm_power = {1: 170, 2: 230}.get(revision, 300)
    cool_power = {1: 85, 2: 70}.get(revision, 80)
    warm = area('Gallery light | middle warm reveal', (-2.9, 7.7, 3.32), (-4.55, 8.0, 1.7), warm_power, (1, .80, .59) if revision >= 3 else (1, .85, .7), 2.3)
    cool = area('Gallery light | deeper cool recess', (-2.55, 16.8, 3.45), (-.90, 18.40, 1.9), cool_power, (.68, .82, 1) if revision >= 3 else (.8, .9, 1), 1.9)
    for emitter in [warm, cool]:
        emitter.light_linking.receiver_collection = receivers
        emitter.data.specular_factor = .30
    for material in list(bpy.data.materials):
        if material.name.startswith(prefix) and material.users == 0:
            bpy.data.materials.remove(material)
    for light in list(bpy.data.lights):
        if light.name.startswith('Gallery light |') and light.users == 0:
            bpy.data.lights.remove(light)
    scene['gallery_repair_revision'] = revision
    scene['gallery_construction_dimensions_m'] = json.dumps({'hall_width':hall_width,'wall_recess_depth':recess_depth,'ceiling_return_depth':ceiling_depth,'terminal_y':terminal_y,'available_depth_behind_shards':available_depth})
    scene['gallery_preservation'] = 'Embedded Bullet poses, pedestal and floor collider, porcelain shaders, camera, HDR, hero emitters and powder unchanged.'
    scene.frame_set(1)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=ROOT + '/out/scene.blend')


PAINT_SCRIPT="import cv2, numpy as np, random, math\nrandom.seed(18)\nW,H=4096,2048\nim=np.full((H,W,3),(224,232,232),np.uint8)\n# Hand painted cobalt botanical ornament, deliberately varied brush opacity.\ndef line(points,width=3,col=(110,57,21)):\n cv2.polylines(im,[np.array(points,np.int32)],False,col,width,cv2.LINE_AA)\ndef circle(p,r,col,w=2):cv2.circle(im,tuple(map(int,p)),int(r),col,w,cv2.LINE_AA)\nfor v in [.035,.055,.115,.133,.745,.77,.916,.932,.972,.984]:\n y=int((1-v)*H);cv2.line(im,(0,y),(W,y),(110,50,17),5 if v not in [.745,.916] else 10,cv2.LINE_AA)\nfor band in [.086,.758,.952]:\n y=(1-band)*H\n xs=np.arange(W);ys=y+12*np.sin(xs*2*np.pi/95)\n line(list(zip(xs,ys)),4)\n for x in range(0,W,96):circle((x,y),5,(125,68,24),-1)\nfor unit in range(9):\n cx=(unit+.5)*W/9;cy=H*.52+random.uniform(-45,45)\n # curved branches and leaves\n for side in [-1,1]:\n  pts=[]\n  for t in np.linspace(0,1,100):pts.append((cx+side*(30+125*t+24*math.sin(t*5)),H*.85-t*H*.54))\n  line(pts,6,(121,63,22))\n  for j in range(8):\n   t=.12+j*.105;x=cx+side*(30+125*t+24*math.sin(t*5));y=H*.85-t*H*.54\n   for s in [-1,1]:\n    ang=side*.4+s*.8;dx=math.cos(ang)*side*57;dy=-math.sin(abs(ang))*45\n    leaf=np.array([(x,y),(x+dx*.45-s*12,y+dy*.45+8),(x+dx,y+dy),(x+dx*.42+s*12,y+dy*.45-9)],np.int32)\n    cv2.fillPoly(im,[leaf],(145+random.randint(-12,12),78,28),cv2.LINE_AA);line([(x,y),(x+dx,y+dy)],2,(103,43,15))\n for bx,by,r in [(cx,cy,89),(cx-110,cy-220,54),(cx+112,cy+215,62)]:\n  for ring,sz,count in [(1,1,17),(2,.65,13),(3,.36,9)]:\n   for k in range(count):\n    a=2*math.pi*k/count+ring*.21\n    pts=[]\n    for t in np.linspace(0,2*math.pi,45):\n     rr=r*sz*(.58+.38*math.cos(t));tang=r*sz*.20*math.sin(t)\n     pts.append((bx+rr*math.cos(a)-tang*math.sin(a),by+rr*math.sin(a)+tang*math.cos(a)))\n    line(pts,4 if ring==1 else 3,(119+random.randint(-15,15),54,18))\n  circle((bx,by),9,(112,50,17),-1)\n # shoulder petal pendants\n for dx in [-165,-82,0,82,165]:\n  x=cx+dx;y=H*.21;pts=[]\n  for t in np.linspace(0,2*math.pi,65):pts.append((x+26*math.sin(t)*(1+.35*math.cos(t)),y+55*(1-math.cos(t))))\n  line(pts,4)\nnoise=np.random.default_rng(3).normal(0,.9,(H,W,1))\nim=np.clip(im.astype(float)+noise,0,255).astype(np.uint8)\ncv2.imwrite('porcelain_pattern.png',im)\n"

def render_sequence(workers=6):
 import subprocess
 jobs=[]
 for i in range(workers):
  log=open(ROOT+'/out/render_worker_%d.log'%i,'w')
  env=os.environ.copy();env['TMPDIR']=TMP;env['OMP_NUM_THREADS']='6'
  jobs.append(subprocess.Popen([bpy.app.binary_path,'-b',ROOT+'/out/scene.blend','-P',__file__,'--','render','out/frames',str(1+i*240//workers),str((i+1)*240//workers)],stdout=log,stderr=subprocess.STDOUT,env=env))
 for j in jobs:
  if j.wait():raise RuntimeError('Render worker failed')
 subprocess.run(['ffmpeg','-y','-framerate','24','-i',ROOT+'/out/frames/%04d.png','-c:v','libx264','-preset','slow','-crf','17','-pix_fmt','yuv420p','-movflags','+faststart',ROOT+'/out/video.mp4'],check=True)

if __name__=='__main__':
 args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
 if not args or args[0] in ['build','all']:
  import subprocess
  subprocess.run(['@ARGUS_PYTHON@','-c',PAINT_SCRIPT],cwd=ROOT,check=True)
  build();refine(1);refine(2);polish_final();optimize_delivery();cinema_refine(1);cinema_refine(2);cinema_refine(3);cinema_refine(4);manufactured_stone_floor(3);measured_camera_revision(3);gallery_construction_revision(3)
  if args and args[0]=='all':render_sequence()
 elif args[0]=='cinema':cinema_refine(int(args[1]))
 elif args[0]=='floor':manufactured_stone_floor(int(args[1]))
 elif args[0]=='camera':measured_camera_revision(int(args[1]) if len(args)>1 else 3)
 elif args[0]=='gallery':gallery_construction_revision(int(args[1]) if len(args)>1 else 3)
 elif args[0]=='render':
  pref=bpy.context.preferences.addons['cycles'].preferences;pref.compute_device_type='OPTIX';pref.get_devices()
  for d in pref.devices:d.use=d.type=='OPTIX'
  sc=bpy.context.scene;sc.cycles.device='GPU';sc.render.threads_mode='FIXED';sc.render.threads=6
  folder=args[1];frames=[int(x) for x in args[2].split(',')] if ',' in args[2] else list(range(int(args[2]),int(args[3])+1))
  for f in frames:sc.frame_set(f);sc.render.filepath=ROOT+'/'+folder+'/%04d.png'%f;bpy.ops.render.render(write_still=True)
