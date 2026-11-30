"""F1 surgical scene repair; scan instances, retained optics/combustion, bounded mist."""
import bpy,math,random,json,sys
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
R=Path(__file__).resolve().parent;O=R/'out';CACHE=Path('@ARGUS_TMP@/argus_v62_campfire_push_r0_m2')
sys.path.insert(0,str(R));import make_scene as M

def patch(iteration=1):
 bpy.ops.wm.open_mainfile(filepath=str(O/'corridor_base.blend'),load_ui=False)
 s=bpy.context.scene;rng=random.Random(527);right=Vector((.936,.351,0));deep=Vector((-.351,.936,0));right.normalize();deep.normalize()
 for v in bpy.data.volumes:v.filepath=str(CACHE/'fire_f3'/Path(v.filepath).name)
 for o in s.objects:
  for mod in o.modifiers:
   if mod.type=='FLUID' and mod.fluid_type=='DOMAIN':mod.domain_settings.cache_directory=str(CACHE/'cache_f3')
 c=bpy.data.collections.new('F1 • Forest corridor and scanned foreground');s.collection.children.link(c)
 ground=bpy.data.objects['Undulating scanned forest floor'];dg=bpy.context.evaluated_depsgraph_get();eg=ground.evaluated_get(dg)
 def height(x,y):
  hit,loc,normal,idx=eg.ray_cast(Vector((x,y,6)),Vector((0,0,-1)))
  return loc.z if hit else M.terrain_z(x,y)
 def place(o,u,v,scale=None,rot=None):
  p=right*u+deep*v;o.location=(p.x,p.y,height(p.x,p.y)-.025)
  if scale is not None:o.scale=(scale,)*3
  o.rotation_euler=(0,0,rng.uniform(0,math.tau) if rot is None else rot)
 def dup(src,name):
  o=src.copy();o.data=src.data;o.animation_data_clear();c.objects.link(o);o.name=name;o.hide_render=False;o.hide_viewport=False;return o
 # Real scanned root mass; asymmetrical right foreground framing across the whole push.
 src=bpy.data.objects['Scanned stump 0'];anchor=dup(src,'F1 foreground scanned root');place(anchor,1.95,-1.65,1.2,2.35);anchor.scale.z=.95
 # Retain source geometry and shared UV/material data for an irregular fallen limb.
 branch=M.load_objects('pine_tree_01',['pine_tree_01_dead_branch_j'])[0]
 limb=dup(branch,'F1 fallen scanned limb toward hearth');p=right*1.55+deep*(-1.35);limb.location=(p.x,p.y,height(p.x,p.y)+.15)
 direction=(-right*.6+deep*.8+Vector((0,0,.03))).normalized();limb.rotation_euler=direction.to_track_quat('Z','Y').to_euler();limb.scale=(1.8,1.8,1.8)
 # Near edge trees remain as a framing strength. Reposition selected mid/distant groves.
 trees=sorted([o for o in s.objects if o.name.startswith('Composition grove')],key=lambda o:o.name)
 groups=[(-3.4,6,5),(4.3,7.5,4),(-3.0 if iteration==1 else -1.3,14.5,5),(6.4 if iteration==1 else 5.5,17,5),(-5.0 if iteration==1 else 1.3,28,6),(7.5,36,6)]
 assignments=[];idx=0
 for g,(u,v,num) in enumerate(groups):
  for j in range(num):
   o=trees[idx];idx+=1;du=rng.uniform(-1.25,1.25);dv=rng.uniform(-1.4,1.4);place(o,u+du,v+dv,rng.uniform(.78,1.25));assignments.append((o.name,g+1,u+du,v+dv));o['F1_depth_band']=1+g//2
 for o in trees[idx:]:
  # Preserve distant canopy, with a narrower S-shaped opening instead of an empty horizon.
  u=rng.choice([-1,1])*rng.uniform(8,21);v=rng.uniform(44,68);place(o,u,v,rng.uniform(.8,1.2))
 grass=[o for o in s.objects if o.name.startswith('Scanned grass tuft') and not o.hide_render]
 for j in range(155):
  if j<75:u,v=1.95+rng.gauss(0,.56),-1.65+rng.gauss(0,.45)
  else:
   _,g,u,v=assignments[(j-75)%len(assignments)];u+=rng.gauss(0,.4);v+=rng.gauss(0,.4)
  o=dup(grass[j%len(grass)],f'F1 root and grove contact grass {j:03d}');place(o,u,v,rng.uniform(.85,1.4))
 # Replace measured blanket; never stack a second fog volume.
 fog=bpy.data.objects['Depth stratified twilight mist'];fog.animation_data_clear();fog.data=fog.data.copy()
 for vtx in fog.data.vertices:vtx.co=Vector((math.copysign(35,vtx.co.x),math.copysign(33,vtx.co.y),math.copysign(8,vtx.co.z)))
 fog.scale=(1,1,1);fog.location=deep*34+Vector((0,0,7));fog.rotation_euler=(0,0,math.atan2(right.y,right.x))
 empty=bpy.data.objects.new('F1 unit-scale mist coordinates',None);c.objects.link(empty);empty.rotation_euler=fog.rotation_euler;empty.scale=(1,1,1)
 mat,n,l=M.material('F1 bounded depth feathered twilight atmosphere');fog.data.materials.clear();fog.data.materials.append(mat)
 def node(t,name):o=n.new(t);o.name=name;return o
 def mul(a,b,name):
  q=node('ShaderNodeMath',name);q.operation='MULTIPLY'
  for i,x in enumerate([a,b]):
   if isinstance(x,(float,int)):q.inputs[i].default_value=x
   else:l.new(x,q.inputs[i])
  return q.outputs[0]
 def remap(a,lo,hi,x,y,name):
  q=node('ShaderNodeMapRange',name);q.clamp=True;q.interpolation_type='SMOOTHSTEP';l.new(a,q.inputs[0]);q.inputs[1].default_value=lo;q.inputs[2].default_value=hi;q.inputs[3].default_value=x;q.inputs[4].default_value=y;return q.outputs[0]
 tc=node('ShaderNodeTexCoord','World metres from unit Empty');tc.object=empty
 sep=node('ShaderNodeSeparateXYZ','Camera-relative metres');l.new(tc.outputs['Object'],sep.inputs[0])
 no=node('ShaderNodeTexNoise','Organic multi-scale erosion');no.inputs['Scale'].default_value=.23;no.inputs['Detail'].default_value=4;no.inputs['Roughness'].default_value=.68;l.new(tc.outputs['Object'],no.inputs[0])
 den=mul(remap(no.outputs['Fac'],0,1,.35,1,'Noise density range'),.022,'Base extinction per metre')
 for axis,lo,hi,a,b,name in [('Y',1,5,0,1,'4 metre entrance feather'),('Y',60,67,1,0,'Far boundary feather'),('Z',2,14,1,0,'Height feather'),('Z',-1,0,0,1,'Lower boundary feather'),('X',-35,-31,0,1,'Left boundary feather'),('X',31,35,1,0,'Right boundary feather'),('Y',6,35,.5,1.4,'More haze in distant groups')]:den=mul(den,remap(sep.outputs[axis],lo,hi,a,b,name),name+' density')
 pv=node('ShaderNodeVolumePrincipled','Cool sky lit physical mist');pv.inputs['Color'].default_value=(.48,.63,.82,1);pv.inputs['Density Attribute'].default_value='';pv.inputs['Anisotropy'].default_value=.3;l.new(den,pv.inputs['Density']);out=node('ShaderNodeOutputMaterial','Volume output');l.new(pv.outputs['Volume'],out.inputs['Volume'])
 s.cycles.transparent_max_bounces=24;s.cycles.volume_bounces=2;s.cycles.samples=64;s.cycles.use_denoising=True;s.cycles.denoiser='OPTIX'
 s.render.resolution_x=1280;s.render.resolution_y=720;s.render.resolution_percentage=100
 s['F1_iteration']=iteration;s['F1_repair']='Scanned root foreground, three staggered tree depth bands, bounded feathered atmosphere; optics/fire/lights retained'
 if iteration>=2:
  # Targeted refinement after first native keyframe inspection.
  anchor.location+=right*.05+deep*.12
  p=right*2.05+deep*(-1.95);limb.location=(p.x,p.y,height(p.x,p.y)+.07);limb.scale=(.95,.95,.95)
  # Extend only distant terrain vertices to remove the exposed finite-ground horizon.
  for vert in ground.data.vertices:
   if vert.co.y>36:vert.co.y=36+(vert.co.y-36)*4
   if abs(vert.co.x)>32:vert.co.x=math.copysign(32+(abs(vert.co.x)-32)*3,vert.co.x)
  for vtx in fog.data.vertices:vtx.co.y=math.copysign(49.5,vtx.co.y)
  fog.location=deep*50.5+Vector((0,0,7))
  n['Far boundary feather'].inputs[1].default_value=90;n['Far boundary feather'].inputs[2].default_value=100
  n['Base extinction per metre'].inputs[1].default_value=.021
 if iteration>=3:
  # Final refinement after second keyframe comparison.
  anchor.scale.x*=1.18;anchor.scale.y*=1.18;anchor.location-=right*.18
  # Feather the vista into distant atmosphere; avoid a visible ground/sky silhouette.
  for vtx in fog.data.vertices:
   vtx.co.x=math.copysign(60,vtx.co.x);vtx.co.y=math.copysign(99.5,vtx.co.y);vtx.co.z=math.copysign(20.5,vtx.co.z)
  fog.location=deep*100.5+Vector((0,0,19.5))
  for name,lo,hi in [('Far boundary feather',185,200),('Height feather',12,40),('Left boundary feather',-60,-55),('Right boundary feather',55,60)]:
   n[name].inputs[1].default_value=lo;n[name].inputs[2].default_value=hi
  # Broad cool sky bounce restores readable foreground shadow detail after removing front fog.
  data=bpy.data.lights.new('F1 broad cool sky bounce','AREA');data.energy=750;data.color=(.40,.55,1);data.shape='DISK';data.size=9;data.specular_factor=.15
  light=bpy.data.objects.new('F1 broad cool sky bounce',data);c.objects.link(light);light.location=(3,-5,6);M.aim(light,(1,1,0))
  mat.cycles.volume_step_rate=4.0;s.cycles.volume_max_steps=1024
  # Distant optical depth hides the otherwise finite, nearly level terrain skyline.
  farfade=remap(sep.outputs['Y'],30,85,1,2.8,'Distant aerial extinction')
  l.new(mul(den,farfade,'Distant extinction density'),pv.inputs['Density'])
  for vert in ground.data.vertices:
   if vert.co.y>45:
    fade=min(1,(vert.co.y-45)/45);vert.co.z+=fade*(2.2*math.sin(vert.co.x*.08)+1.4*math.sin(vert.co.x*.19+.8))
  # A handful of actual scanned fir silhouettes softly close the remote vista.
  source=bpy.data.objects['Composition grove 1 tree 00']
  for j in range(9):
   o=dup(source,f'F1 distant corridor fir {j:02d}');place(o,-7+j*2.3+rng.uniform(-.7,.7),rng.uniform(48,68),rng.uniform(.8,1.2))
 projections=[]
 for f in [61,180,300]:
  s.frame_set(f);bpy.context.view_layer.update();row={'simulation':f,'output':f-60,'anchor':[],'groups':[]}
  for o in [anchor,limb]:
   pts=[world_to_camera_view(s,s.camera,o.matrix_world@Vector(v)) for v in o.bound_box];row['anchor'].append({'name':o.name,'bounds':[min(p.x for p in pts),min(p.y for p in pts),max(p.x for p in pts),max(p.y for p in pts)]})
  for name,g,u,v in assignments:
   o=bpy.data.objects[name];p=world_to_camera_view(s,s.camera,o.location);row['groups'].append({'name':name,'group':g,'depth':v,'xy':list(p)[:2]})
  projections.append(row)
 (O/f'corridor_projections_v{iteration}.json').write_text(json.dumps(projections,indent=2))
 s.frame_set(61);M.gpu();s.render.filepath=str(O/'frames/0001.png');bpy.context.preferences.filepaths.save_version=0;bpy.ops.wm.save_as_mainfile(filepath=str(O/'scene.blend'))
if __name__=='__main__':patch(int(sys.argv[-1]) if sys.argv[-1].isdigit() else 1)
