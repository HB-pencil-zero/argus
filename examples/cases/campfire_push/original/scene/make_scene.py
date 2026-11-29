"""Reproducible campfire pipeline, including the current surgical hearth repair.
Run in Blender with -- --stage hearth-regenerate for a fresh scan replacement,
collision bake, complete OPTIX sequence and H.264 delivery. The authored forest
set and authorized read-only assets are preserved. --stage deliver resumes
missing full-frame PNGs from out/scene.blend. Simulation uses frames61..300
following sixty warm-up frames. All physics caches live in the task RAM disk.
"""
import bpy, math, random, os, sys, json, argparse, time, subprocess
from pathlib import Path
from mathutils import Vector
ROOT=Path(__file__).resolve().parent
ASSET=Path('@ARGUS_ASSETS@/sky')
OUT=ROOT/'out'
import hashlib
configuration_hash=hashlib.sha256(json.dumps(json.loads((OUT/'collision_config.json').read_text()),sort_keys=True).encode()).hexdigest()[:16]
CACHE=Path(os.environ['TMPDIR'])/'campfire_cache'/configuration_hash;CACHE.mkdir(parents=True,exist_ok=True)
for p in ['preview','frames','logs']:(OUT/p).mkdir(exist_ok=True,parents=True)
random.seed(41)

def clear():
 bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
 for b in bpy.data.materials:
  if not b.users:bpy.data.materials.remove(b)

def material(name):
 m=bpy.data.materials.new(name);m.use_nodes=True;m.node_tree.nodes.clear();return m,m.node_tree.nodes,m.node_tree.links

def mesh_obj(name,verts,faces):
 me=bpy.data.meshes.new(name);me.from_pydata(verts,[],faces);me.update();o=bpy.data.objects.new(name,me);bpy.context.collection.objects.link(o);return o

def cube(name,loc,scale):
 bpy.ops.mesh.primitive_cube_add(size=1,location=loc);o=bpy.context.object;o.name=name;o.scale=scale;bpy.ops.object.transform_apply(location=False,rotation=False,scale=True);return o

def aim(o,p):o.rotation_euler=(Vector(p)-o.location).to_track_quat('-Z','Y').to_euler()

def gpu():
 prefs=bpy.context.preferences.addons['cycles'].preferences
 prefs.compute_device_type='OPTIX';prefs.get_devices()
 opts=[d for d in prefs.devices if d.type=='OPTIX']
 assert opts, 'No visible OPTIX device available'
 # CUDA_VISIBLE_DEVICES already filters/remaps the enumerated device list.
 chosen=opts[0]
 # This Blender build exposes both PCI devices despite CUDA visibility. Match
 # the allocation by PCI identity, never by indexing Blender's device array.
 visible=os.environ.get('CUDA_VISIBLE_DEVICES','').split(',')[0]
 if visible and len(opts)>1:
  bus=subprocess.check_output(['nvidia-smi','-i',visible,'--query-gpu=pci.bus_id','--format=csv,noheader'],text=True).strip().lower()
  suffix=bus.split(':',1)[1].replace('.0','')
  matches=[d for d in opts if suffix in d.id.lower()]
  assert len(matches)==1,(bus,[(d.name,d.id) for d in opts])
  chosen=matches[0]
 for d in prefs.devices:d.use=(d==chosen)
 bpy.context.scene.cycles.device='GPU'
 print('GPU DEVICES',[(d.name,d.id,d.type,d.use) for d in prefs.devices],flush=True)

def simulation():
 """Authoritative source rig: configuration-hashed collision bake, 60 warm-up frames."""
 sys.path.insert(0,str(ROOT))
 import collision_pipeline as C
 C.bake(300)


def load_objects(asset,names):
 path=next((ASSET/'models'/asset).glob('*.blend'))
 with bpy.data.libraries.load(str(path),link=False) as (src,dst):dst.objects=names
 result=[]
 for o in dst.objects:
  if o:
   o.location=(0,0,0);o.hide_render=False;o.hide_viewport=False
   for mod in list(o.modifiers):
    if mod.type=='NODES':o.modifiers.remove(mod)
   result.append(o)
 return result

def instance(src,name,loc,scale=1,rot=0):
 o=bpy.data.objects.new(name,src.data);bpy.context.collection.objects.link(o);o.location=loc;o.scale=(scale,)*3;o.rotation_euler[2]=rot
 return o

def terrain_z(x,y):
 r=math.sqrt(x*x+y*y)
 return .045*math.sin(x*.6)*math.cos(y*.45)+max(0,r-4)*.011+.045*math.sin(y*.18+x*.3)

def basic(name,col,rough=.7):
 m=bpy.data.materials.new(name);m.diffuse_color=(*col,1);m.use_nodes=True;p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(*col,1);p.inputs['Roughness'].default_value=rough;return m

def build(iteration=0):
 clear();s=bpy.context.scene;s.unit_settings.system='METRIC';s.render.engine='CYCLES';gpu()
 s.cycles.samples=64;s.cycles.use_denoising=True;s.cycles.denoiser='OPTIX';s.cycles.adaptive_threshold=.04
 s.cycles.max_bounces=8;s.cycles.diffuse_bounces=3;s.cycles.glossy_bounces=3;s.cycles.transmission_bounces=4;s.cycles.transparent_max_bounces=12;s.cycles.volume_bounces=2;s.cycles.volume_step_rate=.75
 s.cycles.sample_clamp_indirect=4;s.render.resolution_x=1280;s.render.resolution_y=720;s.render.resolution_percentage=100
 s.render.fps=24;s.frame_start=1;s.frame_end=240;s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB';s.render.image_settings.color_depth='8';s.render.film_transparent=False
 s.render.use_motion_blur=True;s.render.motion_blur_shutter=.35
 s.view_settings.view_transform='AgX';s.view_settings.look='AgX - Medium High Contrast';s.view_settings.exposure=.3
 s.render.use_persistent_data=True
 # twilight HDR plus cool ambient, filtered by a real forest canopy
 world=bpy.data.worlds.new('Winter evening blue hour');s.world=world;world.use_nodes=True;n=world.node_tree.nodes;l=world.node_tree.links;n.clear()
 env=n.new('ShaderNodeTexEnvironment');env.image=bpy.data.images.load(str(ASSET/'hdri/winter_evening_2k.hdr'))
 bg=n.new('ShaderNodeBackground');bg.inputs['Strength'].default_value=.22
 hue=n.new('ShaderNodeMixRGB');hue.blend_type='MULTIPLY';hue.inputs[0].default_value=.75;hue.inputs[2].default_value=(.22,.43,.9,1);l.new(env.outputs['Color'],hue.inputs[1]);l.new(hue.outputs[0],bg.inputs['Color'])
 wo=n.new('ShaderNodeOutputWorld');l.new(bg.outputs[0],wo.inputs['Surface'])
 # forest floor: real scanned leaf litter, object-space projection prevents UV seams
 m,n,l=material('Damp scanned leaf litter with ash clearing');out=n.new('ShaderNodeOutputMaterial');p=n.new('ShaderNodeBsdfPrincipled');l.new(p.outputs[0],out.inputs['Surface']);p.inputs['Roughness'].default_value=.86
 geo=n.new('ShaderNodeNewGeometry');mapping=n.new('ShaderNodeVectorMath');mapping.operation='SCALE';mapping.inputs[3].default_value=.24;l.new(geo.outputs['Position'],mapping.inputs[0])
 texdir=ASSET/'textures/brown_mud_leaves_01/textures'
 images={}
 for kind,filename in [('diff','brown_mud_leaves_01_diff_2k.jpg'),('rough','brown_mud_leaves_01_rough_2k.exr'),('normal','brown_mud_leaves_01_nor_gl_2k.exr')]:
  t=n.new('ShaderNodeTexImage');t.image=bpy.data.images.load(str(texdir/filename));t.projection='BOX';t.projection_blend=.2;l.new(mapping.outputs[0],t.inputs['Vector']);images[kind]=t
  if kind!='diff':t.image.colorspace_settings.name='Non-Color'
 noise=n.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=.6;noise.inputs['Detail'].default_value=3;l.new(geo.outputs['Position'],noise.inputs['Vector'])
 mul=n.new('ShaderNodeMixRGB');mul.blend_type='MULTIPLY';mul.inputs[0].default_value=.35;l.new(images['diff'].outputs['Color'],mul.inputs[1]);l.new(noise.outputs['Fac'],mul.inputs[2]);l.new(mul.outputs[0],p.inputs['Base Color']);l.new(images['rough'].outputs[0],p.inputs['Roughness'])
 normal=n.new('ShaderNodeNormalMap');normal.inputs['Strength'].default_value=.7;l.new(images['normal'].outputs[0],normal.inputs['Color']);l.new(normal.outputs[0],p.inputs['Normal'])
 verts=[];faces=[];N=161
 for j in range(N):
  y=-20+j*.6
  for i in range(N):
   x=-48+i*.6;verts.append((x,y,terrain_z(x,y)))
 for j in range(N-1):
  for i in range(N-1):a=j*N+i;faces.append((a,a+1,a+1+N,a+N))
 ground=mesh_obj('Undulating scanned forest floor',verts,faces);ground.data.materials.append(m)
 for p in ground.data.polygons:p.use_smooth=True
 # charred soil, gently uneven elliptical ash bed
 ash=basic('Grey wood ash and charcoal earth',(.025,.021,.018),.97)
 n=ash.node_tree.nodes;l=ash.node_tree.links;p=n.get('Principled BSDF');no=n.new('ShaderNodeTexNoise');no.inputs['Scale'].default_value=36;no.inputs['Detail'].default_value=5
 ramp=n.new('ShaderNodeValToRGB');ramp.color_ramp.elements[0].color=(.007,.006,.005,1);ramp.color_ramp.elements[1].color=(.14,.12,.10,1);l.new(no.outputs['Fac'],ramp.inputs[0]);l.new(ramp.outputs[0],p.inputs['Base Color']);bu=n.new('ShaderNodeBump');bu.inputs['Strength'].default_value=.6;bu.inputs['Distance'].default_value=.03;l.new(no.outputs['Fac'],bu.inputs['Height']);l.new(bu.outputs[0],p.inputs['Normal'])
 vs=[(0,0,.015)];fs=[]
 for i in range(80):a=i*math.tau/80;r=.83+random.uniform(-.06,.06);vs.append((r*math.cos(a),r*math.sin(a),.014))
 for i in range(80):fs.append((0,i+1,(i+1)%80+1))
 bed=mesh_obj('Irregular old fire pit ash bed',vs,fs);bed.data.materials.append(ash)
 # moss rocks: all six scanned shapes, varied angles and proportions, settled in soil
 rocks=load_objects('rock_moss_set_01',['rock_moss_set_01_rock%02d'%i for i in range(1,7)])
 for i in range(15):
  a=math.tau*i/15+random.uniform(-.055,.055);r=.97+random.uniform(-.04,.05);o=instance(random.choice(rocks),'Fire ring moss stone %02d'%i,(r*math.cos(a),r*math.sin(a),-.035),random.uniform(.135,.17),random.uniform(0,6.28));o.rotation_euler[0]=random.uniform(-.12,.12)
 for i in range(27):
  x=random.uniform(-12,12);y=random.uniform(-5,24)
  if math.hypot(x,y)<2.5:continue
  o=instance(random.choice(rocks),'Woodland buried rock %02d'%i,(x,y,terrain_z(x,y)-.12),random.uniform(.17,.42),random.uniform(0,6.28))
 st=load_objects('tree_stump_01',['tree_stump_01'])[0]
 for i,(x,y,k) in enumerate([(2.25,1.65,.8),(-3.15,3.3,1.15),(6,9,.95)]):instance(st,'Scanned stump %d'%i,(x,y,terrain_z(x,y)-.03),k,i*1.9)
 # scan-derived logs: cut real pine trunk topology, retain UV bark, carbonize surface
 import bmesh
 trunk=load_objects('pine_tree_01',['pine_tree_01_trunk_a'])[0]
 logmesh=trunk.data.copy();bm=bmesh.new();bm.from_mesh(logmesh)
 bmesh.ops.bisect_plane(bm,geom=list(bm.verts)+list(bm.edges)+list(bm.faces),dist=.0001,plane_co=(0,0,2.4),plane_no=(0,0,1),clear_inner=True)
 bmesh.ops.bisect_plane(bm,geom=list(bm.verts)+list(bm.edges)+list(bm.faces),dist=.0001,plane_co=(0,0,4.25),plane_no=(0,0,1),clear_outer=True)
 boundary=[e for e in bm.edges if e.is_boundary];bmesh.ops.holes_fill(bm,edges=boundary,sides=0)
 for v in bm.verts:v.co.z-=3.325
 bm.to_mesh(logmesh);bm.free()
 char,n,l=material('Scanned bark carbonized with glowing fissures');out=n.new('ShaderNodeOutputMaterial');p=n.new('ShaderNodeBsdfPrincipled');l.new(p.outputs[0],out.inputs[0]);p.inputs['Roughness'].default_value=.88
 bark=n.new('ShaderNodeTexImage');bark.image=bpy.data.images.load(str(ASSET/'models/pine_tree_01/textures/pine_tree_01_trunk_a_diff_1k.png'))
 mix=n.new('ShaderNodeMixRGB');mix.blend_type='MULTIPLY';mix.inputs[0].default_value=1;mix.inputs[2].default_value=(.065,.055,.05,1);l.new(bark.outputs[0],mix.inputs[1]);l.new(mix.outputs[0],p.inputs['Base Color'])
 coord=n.new('ShaderNodeTexCoord');mapn=n.new('ShaderNodeVectorMath');mapn.operation='MULTIPLY';mapn.inputs[1].default_value=(12,12,4);l.new(coord.outputs['Object'],mapn.inputs[0]);vor=n.new('ShaderNodeTexVoronoi');vor.feature='DISTANCE_TO_EDGE';vor.inputs['Scale'].default_value=3;l.new(mapn.outputs[0],vor.inputs['Vector'])
 ramp=n.new('ShaderNodeValToRGB');ramp.color_ramp.elements[0].position=.005;ramp.color_ramp.elements[0].color=(1,.06,.001,1);ramp.color_ramp.elements[1].position=.025;ramp.color_ramp.elements[1].color=(0,0,0,1);l.new(vor.outputs['Distance'],ramp.inputs[0]);l.new(ramp.outputs[0],p.inputs['Emission Color']);p.inputs['Emission Strength'].default_value=2.6
 bu=n.new('ShaderNodeBump');bu.inputs['Strength'].default_value=.8;bu.inputs['Distance'].default_value=.035;l.new(vor.outputs[0],bu.inputs['Height']);l.new(bu.outputs[0],p.inputs['Normal']);logmesh.materials.clear();logmesh.materials.append(char)
 for i,(loc,rot,sc) in enumerate([((-.1,-.28,.22),(1.45,.17,.55),.64),((.07,.24,.26),(1.65,-.2,-.65),.66),((.02,.0,.42),(1.1,.1,1.9),.58),((-.2,.03,.21),(1.5,.0,2.5),.55)]):
  o=bpy.data.objects.new('Charred scanned pine log %d'%i,logmesh);bpy.context.collection.objects.link(o);o.location=loc;o.rotation_euler=rot;o.scale=(sc,sc,sc)
 # small irregular charcoal fragments, glow concentrated in the bed
 coal=basic('Banked ember coals',(.035,.008,.001),.9);p=coal.node_tree.nodes.get('Principled BSDF');p.inputs['Emission Color'].default_value=(1,.034,.0005,1);p.inputs['Emission Strength'].default_value=.7
 for i in range(55):
  a=random.random()*math.tau;r=random.random()**.5*.68
  o=instance(random.choice(rocks),'Charcoal fragment %02d'%i,(r*math.cos(a),r*math.sin(a),.028),random.uniform(.012,.03),random.random()*6.28);o.data=o.data.copy();o.data.materials.clear();o.data.materials.append(coal if i%3 else ash)
 # tree layers preserve the meter-scale mature trees; high detail close, LOD1 deep
 pine=load_objects('pine_tree_01',['pine_tree_01_b_LOD1','pine_tree_01_c_LOD1'])
 fir=load_objects('fir_tree_01',['fir_tree_01_b_LOD1','fir_tree_01_c_LOD1'])
 near=load_objects('fir_tree_01',['fir_tree_01_c_LOD0'])[0]
 sap=load_objects('fir_sapling_medium',['fir_sapling_medium_c_LOD0'])[0]
 placements=[(-3.4,-1.0,1.04),(4.9,2,1),(-5,5,1.05),(-2.8,7,.88),(5.5,9,1.04),(8,5,1.1),(-7,1,1)]
 for i,(x,y,k) in enumerate(placements):instance(near if i==0 else random.choice(pine+fir),'Near woodland tree %d'%i,(x,y,terrain_z(x,y)-.05),k,random.random()*6.28)
 for i in range(115):
  x=random.uniform(-35,35);y=random.uniform(10,70)
  # open winding depth corridor beyond fire; keep a vista between trunks
  if y<30 and abs(x-(2.2+.13*y))<2.1:continue
  instance(random.choice(pine+fir),'Deep woodland tree %03d'%i,(x,y,terrain_z(x,y)-.08),random.uniform(.8,1.25),random.random()*6.28)
 for i,(x,y,k) in enumerate([(-4,-2,.8),(5.4,-.8,.85),(-5,7,.9),(8,13,1),(-8,14,1)]):instance(sap,'Fir understory %d'%i,(x,y,terrain_z(x,y)),k,random.random()*6.28)
 # real grass tufts: light sparse foreground and denser island patches
 grass=load_objects('grass_medium_01',['grass_medium_01_mid_a_LOD0','grass_medium_01_mid_b_LOD0','grass_medium_01_tall_a_LOD0','grass_medium_01_large_b_LOD0'])
 grass+=load_objects('grass_medium_02',['grass_medium_02_b','grass_medium_02_c','grass_medium_02_e'])
 for i in range(1900):
  x=random.uniform(-14,14);y=random.uniform(-8,28);r=math.hypot(x,y)
  if r<1.35 or (r<2.0 and random.random()<.65):continue
  if random.random()>.45+.25*math.sin(x*1.2+y*.3)*math.sin(y*1.2):continue
  o=instance(random.choice(grass),'Scanned grass tuft %04d'%i,(x,y,terrain_z(x,y)),random.uniform(.65,1.3),random.random()*6.28)
  if i%13==0:
   for f in [1,61,121,181,240]:o.rotation_euler[1]=.035*math.sin(f*.032+i);o.keyframe_insert('rotation_euler',frame=f)
 # thousands of tapered fallen needles at true 3-7 cm length
 mats=[basic('Fallen pine needles %d'%i,c,.88) for i,c in enumerate([(.11,.047,.014),(.18,.087,.027),(.062,.033,.014),(.22,.12,.043)])]
 vs=[];fs=[]
 for i in range(14000):
  x=random.uniform(-10,10);y=random.uniform(-7,14)
  if math.hypot(x,y)<1.1:continue
  a=random.random()*6.28;ll=random.uniform(.028,.085);w=random.uniform(.0007,.0014);z=terrain_z(x,y)+.008;dx=math.cos(a);dy=math.sin(a);k=len(vs)
  vs.extend([(x-dx*ll/2,y-dy*ll/2,z),(x-dy*w,y+dx*w,z+.001),(x+dx*ll/2,y+dy*ll/2,z+.001),(x+dy*w,y-dx*w,z)])
  fs.append((k,k+1,k+2,k+3))
 needles=mesh_obj('Scattered fallen pine needle carpet',vs,fs)
 for m in mats:needles.data.materials.append(m)
 for p in needles.data.polygons:p.material_index=random.randrange(4)
 # simulation playback, starts 2.5 seconds into the real bake
 cachefiles=sorted((CACHE/'cache/noise').glob('*.vdb'))
 if not cachefiles:cachefiles=sorted((CACHE/'cache/data').glob('*.vdb'))
 if cachefiles:
  v=bpy.data.volumes.new('Mantaflow cached flame density heat');v.filepath=str(cachefiles[0]);v.is_sequence=True;v.frame_start=1;v.frame_duration=300;v.frame_offset=60;v.sequence_mode='CLIP'
  o=bpy.data.objects.new('Real 3D Mantaflow fire and wind-drifting smoke',v);bpy.context.collection.objects.link(o)
  fm,n,l=material('Physical fire volume from Mantaflow grids');out=n.new('ShaderNodeOutputMaterial');p=n.new('ShaderNodeVolumePrincipled');l.new(p.outputs[0],out.inputs['Volume']);p.inputs['Color'].default_value=(.30,.33,.38,1);p.inputs['Anisotropy'].default_value=.15
  den=n.new('ShaderNodeAttribute');den.attribute_name='density';mult=n.new('ShaderNodeMath');mult.operation='MULTIPLY';mult.inputs[1].default_value=1.2;l.new(den.outputs['Fac'],mult.inputs[0]);l.new(mult.outputs[0],p.inputs['Density']);p.inputs['Density Attribute'].default_value=''
  flame=n.new('ShaderNodeAttribute');flame.attribute_name='flame';power=n.new('ShaderNodeMath');power.operation='MULTIPLY';power.inputs[1].default_value=4.5;l.new(flame.outputs['Fac'],power.inputs[0]);l.new(power.outputs[0],p.inputs['Blackbody Intensity'])
  p.inputs['Temperature'].default_value=1550;p.inputs['Temperature Attribute'].default_value='';p.inputs['Blackbody Tint'].default_value=(1,.72,.38,1)
  o.data.materials.append(fm)
 # seamless height-faded 3D ground mist, object-space noise advects gently
 fog=cube('Depth stratified twilight mist',(0,24,7),(100,110,18));fog.location.z=7
 fm,n,l=material('Smooth blue atmospheric volume');out=n.new('ShaderNodeOutputMaterial');v=n.new('ShaderNodeVolumePrincipled');v.inputs['Color'].default_value=(.48,.63,.82,1);v.inputs['Anisotropy'].default_value=.25;l.new(v.outputs[0],out.inputs['Volume']);v.inputs['Density Attribute'].default_value=''
 geo=n.new('ShaderNodeNewGeometry');sep=n.new('ShaderNodeSeparateXYZ');l.new(geo.outputs['Position'],sep.inputs[0]);height=n.new('ShaderNodeMapRange');height.clamp=True;height.inputs['From Min'].default_value=.3;height.inputs['From Max'].default_value=9;height.inputs['To Min'].default_value=.024;height.inputs['To Max'].default_value=.004;l.new(sep.outputs['Z'],height.inputs[0]);l.new(height.outputs[0],v.inputs['Density']);fog.data.materials.append(fm)
 # low patchy wisps, smoothly modulated with no visible box boundaries
 # lights: warm fire practicals; specular reduced to avoid white rock glints
 def light(name,typ,loc,col,power,size):
  data=bpy.data.lights.new(name,typ);data.energy=power;data.color=col
  if typ=='AREA':data.shape='DISK';data.size=size
  else:data.shadow_soft_size=size
  ob=bpy.data.objects.new(name,data);s.collection.objects.link(ob);ob.location=loc;return ob
 for i,(loc,power) in enumerate([((-.2,-.1,.6),165),((.2,.15,.8),115),((0,0,.28),70)]):
  ob=light('Flickering fire bounce %d'%i,'POINT',loc,(1,.21,.035),power,.33);ob.data.specular_factor=.2
  for f in range(1,241,3):ob.data.energy=power*(1+.13*math.sin(f*.48+i)+.12*math.sin(f*.91+i*2));ob.data.keyframe_insert('energy',frame=f)
 key=light('Cool sky opening','AREA',(0,9,12),(.26,.48,1),1100,12);aim(key,(0,0,0))
 fill=light('Soft twilight canopy fill','AREA',(1,-4,8),(.29,.49,1),380,10);aim(fill,(0,1,0))
 rim=light('Far forest atmosphere','AREA',(5,25,10),(.30,.48,1),1700,15);aim(rim,(2,6,0))
 # buoyant sparks with different ages/heights and curved trajectories; tiny real geometry
 sparkmat=basic('Incandescent floating ember',(.13,.025,.002),.8);p=sparkmat.node_tree.nodes.get('Principled BSDF');p.inputs['Emission Color'].default_value=(1,.22,.014,1);p.inputs['Emission Strength'].default_value=9
 bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1,radius=1);sp=bpy.context.object;sp.data.materials.append(sparkmat);sparkmesh=sp.data;bpy.data.objects.remove(sp,do_unlink=True)
 for i in range(46):
  ob=bpy.data.objects.new('Drifting ember %02d'%i,sparkmesh);s.collection.objects.link(ob);phase=random.randrange(82);period=random.randint(65,106);r=random.uniform(.12,.4);angle=random.random()*6.28;size=random.uniform(.002,.006)
  for f in range(1,241):
   age=((f+phase)%period)/period;z=.4+age*random.uniform(2.8,2.8);x=r*math.cos(angle)+age*.45+math.sin(age*8+i)*.12*age;y=r*math.sin(angle)+age*.12+math.cos(age*6+i)*.1*age
   ob.location=(x,y,z);fade=math.sin(math.pi*age)**.6;ob.scale=(size*fade,size*fade,size*(1.4+age)*fade)
   ob.keyframe_insert('location',frame=f);ob.keyframe_insert('scale',frame=f)
 # camera, optical falloff and gentle push with small foreground parallax
 bpy.ops.object.empty_add(location=(.1,.1,.65));focus=bpy.context.object;focus.name='Fire focus plane'
 bpy.ops.object.camera_add(location=(3.35,-7.4,2.25));cam=bpy.context.object;cam.name='Cinematic slow dolly';s.camera=cam;cam.data.lens=47;cam.data.sensor_width=36;cam.data.clip_end=180;cam.data.dof.use_dof=True;cam.data.dof.focus_object=focus;cam.data.dof.aperture_fstop=5.6;cam.data.dof.aperture_blades=7
 for f,loc,target in [(1,(3.35,-7.4,2.25),(.50,.35,1.0)),(240,(2.75,-6.25,2.00),(.48,.35,1.04))]:
  cam.location=loc;aim(cam,target);cam.keyframe_insert('location',frame=f);cam.keyframe_insert('rotation_euler',frame=f)
 for fc in cam.animation_data.action.fcurves:
  for kp in fc.keyframe_points:kp.interpolation='LINEAR'
 # restrained optical glow, no artificial flame cards
 s.use_nodes=True;n=s.node_tree.nodes;n.clear();l=s.node_tree.links;rl=n.new('CompositorNodeRLayers');gl=n.new('CompositorNodeGlare');gl.glare_type='FOG_GLOW';gl.quality='HIGH';gl.threshold=1.5;gl.size=6;gl.mix=-.93;comp=n.new('CompositorNodeComposite');l.new(rl.outputs['Image'],gl.inputs['Image']);l.new(gl.outputs['Image'],comp.inputs[0])
 # resolve and verify every external bitmap before saving; no asset mutation
 for im in bpy.data.images:
  if im.source=='FILE':
   im.filepath=bpy.path.abspath(im.filepath)
   if not os.path.isfile(im.filepath):print('MISSING IMAGE',im.name,im.filepath,flush=True)
 s.frame_set(1);s.render.filepath=str(OUT/'frames/0001.png');s['asset_audit']='out/asset_audit.json';s['simulation']='Mantaflow gas combustion; 104 base, 2x wavelet noise, 60-frame preroll';s['lookdev_iteration']=iteration
 bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
 print('SCENE BUILD COMPLETE',len(s.objects),flush=True)

def repair():
 """Surgical delivery repair of the supplied art-directed scene and baked simulation."""
 bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'),load_ui=False)
 s=bpy.context.scene
 # All caches are local. Never follow stale paths into the parent attempt.
 for o in s.objects:
  if o.type=='VOLUME':
   o.data.filepath=str(OUT/'fire_stable/fire_0001.vdb')
   o.data.frame_start=61;o.data.frame_offset=0;o.data.frame_duration=240
  for m in o.modifiers:
   if m.type=='FLUID' and m.fluid_type=='DOMAIN':
    m.domain_settings.cache_directory=str(CACHE/'cache_stable')
    m.domain_settings.cache_frame_offset=0
    o.hide_render=True;o.hide_viewport=True
 # Shift each action exactly once: dolly, practical flicker, embers, grass and fog.
 if not s.get('delivery_time_mapping'):
  for action in bpy.data.actions:
   for fc in action.fcurves:
    for kp in fc.keyframe_points:
     kp.co.x+=60;kp.handle_left.x+=60;kp.handle_right.x+=60
    fc.update()
 # Embed the actual source-bearing simulation rig for inspection and rebaking.
 for o in list(s.objects):
  if any(m.type=='FLUID' for m in o.modifiers):bpy.data.objects.remove(o,do_unlink=True)
 with bpy.data.libraries.load(str(OUT/'simulation_stable.blend'),link=False) as (src,dst):dst.objects=src.objects
 coll=bpy.data.collections.new('INSPECTABLE Mantaflow source rig - rendered through VDB');s.collection.children.link(coll)
 for o in dst.objects:
  if not o:continue
  coll.objects.link(o);o.hide_render=True;o.hide_viewport=True
  for m in o.modifiers:
   if m.type=='FLUID' and m.fluid_type=='DOMAIN':
    m.domain_settings.cache_directory=str(CACHE/'cache_stable');m.domain_settings.cache_frame_offset=0
 coll.hide_render=True;coll.hide_viewport=True
 s.frame_start=61;s.frame_end=300;s.render.fps=24;s.render.fps_base=1
 s.render.resolution_x=1280;s.render.resolution_y=720;s.render.resolution_percentage=100
 s.cycles.samples=64;s.cycles.use_denoising=True;s.cycles.denoiser='OPTIX'
 s.view_settings.view_transform='AgX';s.view_settings.look='AgX - Medium High Contrast'
 s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB'
 s['delivery_time_mapping']='output i=1..240 -> scene i+60; VDB start=61, offset=0'
 s['simulation']='Mantaflow stable gas/fire+smoke 128 resolution; 300 baked frames; source rig embedded; 60-frame preroll; cache_stable and fire_stable local'
 s['temporary_directory']=str(ROOT/'tmp')
 s.frame_set(61);gpu();bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))


def png_valid(path):
 if not path.exists():return False
 try:
  im=bpy.data.images.load(str(path),check_existing=False)
  ok=tuple(im.size)==(1280,720) and len(im.pixels)==1280*720*4
  bpy.data.images.remove(im);return ok
 except Exception:return False


def render(start,end,preview=False,keys=None):
 bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'),load_ui=False);gpu();s=bpy.context.scene
 frames=keys if keys is not None else ([1,80,120,160,240] if preview else range(start,end+1))
 begun=time.monotonic();progress=[]
 for i in frames:
  path=OUT/('preview' if preview else 'frames')/f'{i:04d}.png'
  if not preview and png_valid(path):continue
  s.frame_set(i+60);s.render.filepath=str(path)
  t=time.monotonic();bpy.ops.render.render(write_still=True)
  assert png_valid(path),f'Invalid rendered PNG: {path}'
  row=dict(output=i,scene=i+60,seconds=round(time.monotonic()-t,3),elapsed=round(time.monotonic()-begun,3))
  progress.append(row);print('FRAME_COMPLETE',json.dumps(row),flush=True)
  (OUT/'logs'/f'progress_{start}_{end}_{"preview" if preview else "full"}.json').write_text(json.dumps(progress,indent=2))


def recompose(iteration=4):
 """F1 surgical camera/vegetation repair, always starting from the preserved base."""
 from bpy_extras.object_utils import world_to_camera_view
 bpy.ops.wm.open_mainfile(filepath=str(OUT/'composition_base.blend'),load_ui=False)
 s=bpy.context.scene;cam=s.camera;rng=random.Random(41)
 ring=[o for o in s.objects if o.name.startswith('Fire ring moss stone')]
 logs=[o for o in s.objects if o.name.startswith('Charred scanned pine log')]
 trunk=bpy.data.objects['Close left pine trunk framing anchor']
 def project(objects):
  dg=bpy.context.evaluated_depsgraph_get();pts=[]
  for ob in objects:
   ob=ob.evaluated_get(dg)
   pts += [world_to_camera_view(s,cam,ob.matrix_world@Vector(c)) for c in ob.bound_box]
  return [min(p.x for p in pts),min(p.y for p in pts),max(p.x for p in pts),max(p.y for p in pts)]
 def sample():
  rows=[]
  for i in [1,60,120,180,240]:
   s.frame_set(i+60);bpy.context.view_layer.update();b=project(ring);lb=project(logs)
   rp=[world_to_camera_view(s,cam,o.matrix_world@v.co) for o in ring for v in list(o.data.vertices)[::8]]
   silhouette=[min(p.x for p in rp),min(p.y for p in rp),max(p.x for p in rp),max(p.y for p in rp)]
   # Actual lower trunk mesh silhouette, not the complete 12m bounding box.
   p=[world_to_camera_view(s,cam,trunk.matrix_world@v.co) for v in trunk.data.vertices if -.1<(trunk.matrix_world@v.co).z<3.5]
   p=[v for v in p if v.z>0]
   left=max(0,min(v.x for v in p));right=min(1,max(v.x for v in p));width=max(0,right-left)
   overlap=max(0,min(right,lb[2])-max(left,lb[0]))
   rows.append(dict(output=i,ring_bounds=b,ring_width=b[2]-b[0],ring_silhouette_bounds=silhouette,ring_silhouette_width=silhouette[2]-silhouette[0],trunk_coverage=width,trunk_log_overlap=overlap,camera=list(cam.location),distance=cam.location.length))
  return rows
 before=sample();cam.animation_data_clear();cam.data.lens=47
 # A fixed lens and physically translated endpoints keep the continuous approach.
 for frame,w in [(61,.425),(300,.54)]:
  lo,hi=.5,1.3
  for _ in range(25):
   k=(lo+hi)/2;cam.location=(3.35*k,-7.4*k,.65+1.30*k)
   aim(cam,(.45,.20,.76 if iteration==1 else .58));bpy.context.view_layer.update()
   b=project(ring)
   if b[2]-b[0]>w:lo=k
   else:hi=k
  cam.keyframe_insert('location',frame=frame);cam.keyframe_insert('rotation_euler',frame=frame)
 for fc in cam.animation_data.action.fcurves:
  for kp in fc.keyframe_points:kp.interpolation='LINEAR'
 focus=bpy.data.objects['Fire focus plane'];focus.location=(.05,-.2,.33)
 cam.data.dof.focus_object=focus;cam.data.dof.aperture_fstop=5.6
 # Camera-oriented coordinates make the open corridor deliberate at all depths.
 right=Vector((.912,.410,0));deep=Vector((-.410,.912,0))
 def place(o,u,v,scale=None):
  p=right*u+deep*v;o.location=(p.x,p.y,terrain_z(p.x,p.y)-.035)
  if scale is not None:o.scale=(scale,)*3
  o.rotation_euler.z=rng.uniform(0,math.tau)
 # Slim edge anchor moves outside the hero silhouette, retaining foreground parallax.
 place(trunk,-2.15 if iteration==1 else -2.35,-2.1)
 # Five staggered groves, with an open winding corridor between them.
 groups=[(-3.4,4.0,5), (4.7 if iteration==1 else 5.3,8.0 if iteration==1 else 9.3,7),(-4.5,16.0,12),(7.7,27.0,15),(-8.0,43.0,18)]
 trees=sorted([o for o in s.objects if o.name.startswith(('Near woodland tree','Deep woodland tree'))],key=lambda o:o.name)
 sources=[o for o in trees if o.name.startswith('Near')]
 for o in trees:o.hide_render=True
 positions=[];gi=0
 for g,(u,v,count) in enumerate(groups):
  for j in range(count):
   for attempt in range(300):
    du=rng.uniform(-1.8,1.8);dv=rng.uniform(-1.8,1.8)
    a,b=u+du,v+dv
    if all(math.hypot(a-x,b-y)>.75 for x,y in positions):break
   positions.append((a,b));src=sources[(g+j)%len(sources)]
   o=src.copy();o.data=src.data;o.name=f'Composition grove {g+1} tree {j:02d}';s.collection.objects.link(o);o.hide_render=False
   place(o,a,b,rng.uniform(.8,1.25));gi+=1
 # A few distant silhouettes extend the corridor to the haze horizon.
 for j,o in enumerate(trees[-18:]):
  o.hide_render=False;place(o,rng.uniform(-21,21),rng.uniform(54,85),rng.uniform(.8,1.25))
 # Scanned understory overlaps near/middle/far groves without closing the fire opening.
 saplings=sorted([o for o in s.objects if o.name.startswith('Fir understory')],key=lambda o:o.name)
 for o,(u,v,k) in zip(saplings,[(-2.8,2.6,.85),(3.7 if iteration==1 else 4.4,4.8 if iteration==1 else 6.2,.9),(-3.2,10.5,1.1),(5.7,19,1),(-6,31,1.2)]):place(o,u,v,k)
 stumps=sorted([o for o in s.objects if o.name.startswith('Scanned stump')],key=lambda o:o.name)
 for o,(u,v,k) in zip(stumps,[(2.5,1.5,.85),(-2.7,4.2,1.05),(4.2,9,.95)]):place(o,u,v,k)
 grass=[o for o in s.objects if o.name.startswith(('Scanned grass tuft','Foreground grass fringe'))]
 islands=[(-2.15,-2.1),(2.2,-1.7),(-2.5,1.7),(2.5,1.5),(-2.7,4.2),(3.4,5),(-3.4,8),(4.2,9),(-3.5,14),(5,19)]
 for j,o in enumerate(grass):
  u,v=islands[j%len(islands)];a=u+rng.gauss(0,.43);b=v+rng.gauss(0,.62)
  if math.hypot(a,b)<1.55:a=math.copysign(1.65,a)
  place(o,a,b,rng.uniform(.75,1.3))
 # Additional linked scanned tufts around the near tree/root contacts.
 for j in range(40):
  src=grass[j%len(grass)];o=src.copy();o.data=src.data;o.animation_data_clear();s.collection.objects.link(o);o.name=f'Root contact tuft {j:02d}'
  u,v=islands[j%4];place(o,u+rng.gauss(0,.3),v+rng.gauss(0,.4),rng.uniform(.8,1.3))
 # Cluster existing physical needles while preserving their true 3–8cm size.
 needle=bpy.data.objects.get('Scattered fallen pine needle carpet')
 if needle:
  for poly in needle.data.polygons:
   verts=[needle.data.vertices[ix] for ix in poly.vertices];c=sum((v.co for v in verts),Vector())/len(verts)
   if rng.random()<.62:
    u,v=islands[rng.randrange(len(islands))];p=right*(u+rng.gauss(0,.65))+deep*(v+rng.gauss(0,.85));shift=Vector((p.x,p.y,terrain_z(p.x,p.y)+.009))-c
    for vert in verts:vert.co+=shift
 # Low-frequency roughness only; scanned albedo and normals remain untouched.
 mat=bpy.data.materials['Damp scanned leaf litter with ash clearing'];n=mat.node_tree.nodes;l=mat.node_tree.links;p=n.get('Principled BSDF')
 tc=n.new('ShaderNodeTexCoord');noise=n.new('ShaderNodeTexNoise');noise.name='Clearing moisture variation';noise.inputs['Scale'].default_value=1.1;noise.inputs['Detail'].default_value=3
 remap=n.new('ShaderNodeMapRange');remap.inputs['To Min'].default_value=.65;remap.inputs['To Max'].default_value=.95;l.new(tc.outputs['Object'],noise.inputs['Vector']);l.new(noise.outputs['Fac'],remap.inputs['Value']);l.new(remap.outputs['Result'],p.inputs['Roughness'])
 if iteration>=3:
  s.cycles.adaptive_threshold=.06;s.cycles.adaptive_min_samples=16;s.cycles.volume_bounces=2
 after=sample();distance_reduction=1-after[-1]['distance']/after[0]['distance']
 report={'iteration':iteration,'before':before,'after':after,'distance_reduction':distance_reduction,'groups':groups,'unchanged':'Fire position, combustion grids, six lights and their curves, ember animation, atmosphere, AgX, 64 samples'}
 (OUT/f'composition_measurements_v{iteration}.json').write_text(json.dumps(report,indent=2))
 print('COMPOSITION',json.dumps(report),flush=True)
 s['composition_repair']=f'F1 five asymmetrical groves, visible ring approximately 38–48%, iteration {iteration}'
 s.frame_set(61);gpu();bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))


def repair_hero(iteration=3):
 """Metric fractured logs, integrated ash, and thermally stratified scanned stones.
 Reproducible surgical pass from the task-local preserved scene; no fluid rebake.
 """
 import bmesh
 from mathutils import Matrix
 bpy.ops.wm.open_mainfile(filepath=str(OUT/'hero_base.blend'),load_ui=False)
 s=bpy.context.scene;rng=random.Random(913)
 # Rebase inherited strings BEFORE touching grids or loading images.
 for o in s.objects:
  if o.type=='VOLUME':o.data.filepath=str(OUT/'fire_refined/fire_0001.vdb')
  for mod in o.modifiers:
   if mod.type=='FLUID' and mod.fluid_type=='DOMAIN':mod.domain_settings.cache_directory=str(CACHE/'cache_refined')
 for im in bpy.data.images:
  if im.source=='FILE' and 'assets_scenes/sky/' in im.filepath:im.filepath=str(ASSET/im.filepath.split('assets_scenes/sky/',1)[1])
 def node(n,t,**kw):
  a=n.new(t)
  for k,v in kw.items():setattr(a,k,v)
  return a
 def mathn(n,l,op,a,b):
  x=node(n,'ShaderNodeMath',operation=op)
  for j,v in enumerate((a,b)):
   if isinstance(v,(float,int)):x.inputs[j].default_value=v
   else:l.new(v,x.inputs[j])
  return x.outputs[0]
 def remap(n,l,a,lo,hi,outlo=0,outhi=1):
  x=node(n,'ShaderNodeMapRange');x.clamp=True
  for k,v in [('From Min',lo),('From Max',hi),('To Min',outlo),('To Max',outhi)]:x.inputs[k].default_value=v
  l.new(a,x.inputs[0]);return x.outputs[0]
 # The long axis of new log geometry is metric local X.
 char,n,l=material('HERO fractured char plates, localized banked fissures')
 out=node(n,'ShaderNodeOutputMaterial');p=node(n,'ShaderNodeBsdfPrincipled');l.new(p.outputs[0],out.inputs[0])
 tc=node(n,'ShaderNodeTexCoord');v=node(n,'ShaderNodeVectorMath',operation='MULTIPLY');v.inputs[1].default_value=(7,12,12);l.new(tc.outputs['Object'],v.inputs[0])
 vor=node(n,'ShaderNodeTexVoronoi');vor.voronoi_dimensions='3D';vor.feature='DISTANCE_TO_EDGE';vor.inputs['Scale'].default_value=3;l.new(v.outputs[0],vor.inputs['Vector'])
 plate=remap(n,l,vor.outputs['Distance'],.008,.035)
 no=node(n,'ShaderNodeTexNoise');no.inputs['Scale'].default_value=7;no.inputs['Detail'].default_value=3;l.new(tc.outputs['Object'],no.inputs[0])
 height=mathn(n,l,'MULTIPLY',plate,remap(n,l,no.outputs['Fac'],0,1,.55,1))
 bump=node(n,'ShaderNodeBump');bump.inputs['Distance'].default_value=.002;bump.inputs['Strength'].default_value=.48;l.new(height,bump.inputs['Height']);l.new(bump.outputs[0],p.inputs['Normal'])
 ramp=node(n,'ShaderNodeValToRGB');ramp.color_ramp.elements[0].color=(.008,.007,.006,1);ramp.color_ramp.elements[1].color=(.042,.034,.027,1);l.new(height,ramp.inputs[0]);l.new(ramp.outputs[0],p.inputs['Base Color']);l.new(remap(n,l,plate,0,1,.9,.62),p.inputs['Roughness'])
 attr=node(n,'ShaderNodeAttribute');attr.attribute_name='burn_mask'
 glow=mathn(n,l,'MULTIPLY',mathn(n,l,'SUBTRACT',1,plate),attr.outputs['Fac']);glow=mathn(n,l,'MULTIPLY',glow,remap(n,l,no.outputs['Fac'],.54,.69));glow=mathn(n,l,'MULTIPLY',glow,.65)
 bb=node(n,'ShaderNodeBlackbody');bb.inputs[0].default_value=1050;l.new(bb.outputs[0],p.inputs['Emission Color']);l.new(glow,p.inputs['Emission Strength'])
 end=basic('HERO exposed split end grain',(.045,.024,.012),.87);n=end.node_tree.nodes;l=end.node_tree.links;p=n.get('Principled BSDF')
 tc=node(n,'ShaderNodeTexCoord');sep=node(n,'ShaderNodeSeparateXYZ');l.new(tc.outputs['Object'],sep.inputs[0]);r=mathn(n,l,'SQRT',mathn(n,l,'ADD',mathn(n,l,'MULTIPLY',sep.outputs['Y'],sep.outputs['Y']),mathn(n,l,'MULTIPLY',sep.outputs['Z'],sep.outputs['Z'])),0)
 rings=mathn(n,l,'SINE',mathn(n,l,'MULTIPLY',r,700),0);bump=node(n,'ShaderNodeBump');bump.inputs['Distance'].default_value=.0015;bump.inputs['Strength'].default_value=.5;l.new(rings,bump.inputs['Height']);l.new(bump.outputs[0],p.inputs['Normal'])
 split=basic('HERO deep radial fracture walls',(.004,.003,.002),.96)
 logs=sorted([o for o in s.objects if o.name.startswith('Charred scanned pine log')],key=lambda o:o.name)
 log_report=[]
 for i,old in enumerate(logs):
  length=[1.08,1.10,1.04,.96][i];rad=[.089,.092,.083,.085][i];N=36;K=20;verts=[];faces=[];mi=[]
  # Three deep missing angular wedges at both ends form open split silhouettes.
  cuts={2,3,14,15,25};cuts={(k+i*3)%N for k in cuts}
  def add(f,idx=0):faces.append(f);mi.append(idx)
  for j in range(K):
   t=j/(K-1);xx=(t-.5)*length
   for k in range(N):
    a=math.tau*k/N;rv=rad*(1+.10*math.sin(a*5+i)+.055*math.sin(a*9+t*5)+.035*math.sin(t*17+a*3))
    x=xx+(.024*math.sin(a*3+i)+.011*math.sin(a*7))*(abs(2*t-1)**7)
    if j in (0,K-1) and k in cuts:rv*=.40;x+=.045 if j==0 else -.045
    verts.append((x,rv*math.cos(a)+.016*math.sin(t*math.pi),rv*math.sin(a)+.018*math.sin(t*5+i)))
  for j in range(K-1):
   for k in range(N):add((j*N+k,j*N+(k+1)%N,(j+1)*N+(k+1)%N,(j+1)*N+k),2 if k in cuts and j in (0,K-2) else 0)
  for j,sgn in [(0,1),(K-1,-1)]:
   center=len(verts);verts.append(((j/(K-1)-.5)*length+sgn*.012,0,.018*math.sin(j/(K-1)*5+i)))
   for k in range(N):
    if k in cuts:continue
    add((center,j*N+(k+1)%N,j*N+k) if j==0 else (center,j*N+k,j*N+(k+1)%N),1)
  ob=mesh_obj('Fractured charred pine log %d'%i,verts,faces)
  for m in [char,end,split]:ob.data.materials.append(m)
  for poly,idx in zip(ob.data.polygons,mi):
   poly.material_index=idx;poly.use_smooth=(idx==0)
  # Preserve the original plan direction and occupied combustion region; settle lower supports.
  direction=old.rotation_euler.to_matrix()@Vector((0,0,1));direction.z=[.09,-.08,.24,.04][i];direction.normalize()
  ob.rotation_euler=direction.to_track_quat('X','Z').to_euler();ob.location=old.location.copy();ob.location.z=[.14,.21,.32,.13][i]
  burn=ob.data.attributes.new('burn_mask','FLOAT','POINT')
  for j,vtx in enumerate(ob.data.vertices):burn.data[j].value=max(0,1-abs(vtx.co.x)/(.48*length))*(.5+.5*math.sin(vtx.co.y*18+1))
  bevel=ob.modifiers.new('Two millimetre chipped char edges','BEVEL');bevel.width=.002;bevel.segments=2
  ob['length_m']=length;ob['radius_m']=rad;ob['open_end_wedges']=3
  old.hide_render=True;old.hide_viewport=True;old.display_type='WIRE';old['role']='Retained original simulation/collision proxy'
  log_report.append({'name':ob.name,'length':length,'radius':rad,'axial_rings':K,'angular_vertices':N})
 # Remove the cut-out disk and refine the actual surrounding terrain surface.
 bpy.data.objects['Irregular old fire pit ash bed'].hide_render=True
 ground=bpy.data.objects['Undulating scanned forest floor'];ground.data=ground.data.copy();bm=bmesh.new();bm.from_mesh(ground.data)
 edges=[e for e in bm.edges if all(v.co.xy.length<2.6 for v in e.verts)]
 bmesh.ops.subdivide_edges(bm,edges=edges,cuts=8,use_grid_fill=True)
 for vtx in bm.verts:
  x,y=vtx.co.x,vtx.co.y;r=math.hypot(x,y)
  if r<1.45:
   fade=max(0,min(1,(1.45-r)/.35));vtx.co.z+=fade*(.010+.005*math.sin(x*31+y*13)+.004*math.sin(x*71-y*53))
 bm.to_mesh(ground.data);bm.free()
 mat=ground.data.materials[0].copy();ground.data.materials[0]=mat;n=mat.node_tree.nodes;l=mat.node_tree.links
 output=next(x for x in n if x.type=='OUTPUT_MATERIAL');original=output.inputs['Surface'].links[0].from_socket
 geo=node(n,'ShaderNodeNewGeometry');distance=node(n,'ShaderNodeVectorMath',operation='DISTANCE');l.new(geo.outputs['Position'],distance.inputs[0]);distance.inputs[1].default_value=(0,0,0)
 noise=node(n,'ShaderNodeTexNoise');noise.inputs['Scale'].default_value=7;noise.inputs['Detail'].default_value=3;l.new(geo.outputs['Position'],noise.inputs[0]);jitter=mathn(n,l,'MULTIPLY',mathn(n,l,'SUBTRACT',noise.outputs['Fac'],.5),.24)
 mask=remap(n,l,mathn(n,l,'ADD',distance.outputs['Value'],jitter),.62,1.04,1,0)
 ash=node(n,'ShaderNodeBsdfPrincipled');ash.inputs['Roughness'].default_value=.97
 fine=node(n,'ShaderNodeTexNoise');fine.inputs['Scale'].default_value=180;fine.inputs['Detail'].default_value=2;l.new(geo.outputs['Position'],fine.inputs[0])
 ramp=node(n,'ShaderNodeValToRGB');ramp.color_ramp.elements[0].color=(.018,.020,.023,1);ramp.color_ramp.elements[1].color=(.14,.145,.15,1);l.new(mathn(n,l,'MULTIPLY',fine.outputs['Fac'],remap(n,l,noise.outputs['Fac'],.25,.75,.18,1.4)),ramp.inputs[0]);l.new(ramp.outputs[0],ash.inputs['Base Color'])
 bu=node(n,'ShaderNodeBump');bu.inputs['Distance'].default_value=.002;bu.inputs['Strength'].default_value=.5;l.new(fine.outputs[0],bu.inputs['Height']);l.new(bu.outputs[0],ash.inputs['Normal'])
 mix=node(n,'ShaderNodeMixShader');l.new(mask,mix.inputs[0]);l.new(original,mix.inputs[1]);l.new(ash.outputs[0],mix.inputs[2]);l.new(mix.outputs[0],output.inputs['Surface'])
 # Scanned rocks maintain all original topology/textures; metric tangential packing.
 stones=sorted([o for o in s.objects if o.name.startswith('Fire ring moss stone')],key=lambda o:o.name)
 for i,o in enumerate(stones):
  a=math.tau*i/len(stones)+.018*math.sin(i*3);r=.96+.015*math.sin(i*5)
  o.data=o.data.copy();coords=[v.co for v in o.data.vertices];center=(Vector(tuple(min(v[k] for v in coords) for k in range(3)))+Vector(tuple(max(v[k] for v in coords) for k in range(3))))/2
  for vtx in o.data.vertices:vtx.co-=center
  dims=[max(v.co[k] for v in o.data.vertices)-min(v.co[k] for v in o.data.vertices) for k in range(3)]
  height=.18+.055*math.sin(i*2.1);o.scale=((.30+.045*math.sin(i*3))/dims[0],(.36+.025*math.sin(i*4))/dims[1],height/dims[2]);o.rotation_euler=(.07*math.sin(i),.06*math.cos(i*2),a)
  o.location=(r*math.cos(a),r*math.sin(a),terrain_z(r*math.cos(a),r*math.sin(a))+height*.29)
  exterior=o.data.attributes.new('cool_exterior','FLOAT','POINT')
  for vtx in o.data.vertices:exterior.data[vtx.index].value=max(0,min(1,(vtx.co.x/dims[0]+.15)*2))
  rock=o.data.materials[0].copy();o.data.materials[0]=rock;n=rock.node_tree.nodes;l=rock.node_tree.links;output=next(x for x in n if x.type=='OUTPUT_MATERIAL');original=output.inputs[0].links[0].from_socket
  geo=node(n,'ShaderNodeNewGeometry');dot=node(n,'ShaderNodeVectorMath',operation='DOT_PRODUCT');l.new(geo.outputs['Normal'],dot.inputs[0]);dot.inputs[1].default_value=(0,0,1)
  attr=node(n,'ShaderNodeAttribute');attr.attribute_name='cool_exterior'
  no=node(n,'ShaderNodeTexNoise');no.inputs['Scale'].default_value=32;no.inputs['Detail'].default_value=3;l.new(geo.outputs['Position'],no.inputs[0])
  mossmask=mathn(n,l,'MULTIPLY',remap(n,l,dot.outputs['Value'],.2,.75),attr.outputs['Fac']);mossmask=mathn(n,l,'MULTIPLY',mossmask,remap(n,l,no.outputs['Fac'],.43,.63))
  moss=node(n,'ShaderNodeBsdfPrincipled');moss.inputs['Base Color'].default_value=(.027,.053,.009,1);moss.inputs['Roughness'].default_value=.94
  bu=node(n,'ShaderNodeBump');bu.inputs['Distance'].default_value=.0018;bu.inputs['Strength'].default_value=.6;l.new(no.outputs[0],bu.inputs['Height']);l.new(bu.outputs[0],moss.inputs['Normal'])
  scorch=node(n,'ShaderNodeBsdfPrincipled');scorch.inputs['Base Color'].default_value=(.025,.023,.022,1);scorch.inputs['Roughness'].default_value=.84
  mx=node(n,'ShaderNodeMixShader');l.new(remap(n,l,attr.outputs['Fac'],0,.75,.65,0),mx.inputs[0]);l.new(original,mx.inputs[1]);l.new(scorch.outputs[0],mx.inputs[2])
  mx2=node(n,'ShaderNodeMixShader');l.new(mossmask,mx2.inputs[0]);l.new(mx.outputs[0],mx2.inputs[1]);l.new(moss.outputs[0],mx2.inputs[2]);l.new(mx2.outputs[0],output.inputs[0])
 # Small clinker particles follow the same ragged radial extent, not a polygon disk.
 coal=bpy.data.materials['Banked ember coals'];cp=coal.node_tree.nodes.get('Principled BSDF');cp.inputs['Emission Strength'].default_value=.3
 for o in s.objects:
  if o.name.startswith('Charcoal fragment'):
   o.scale*=.60;o.location.z=terrain_z(o.location.x,o.location.y)+.016
 clinker=basic('HERO cooled charcoal and ash clinker',(.018,.019,.021),.96)
 src=stones[5]
 for i in range(190):
  a=rng.random()*math.tau;r=1.07*rng.random()**.5
  if r>.85+.12*math.sin(a*7)+rng.random()*.12:continue
  x,y=r*math.cos(a),r*math.sin(a);ob=instance(src,'Ash clinker %03d'%i,(x,y,terrain_z(x,y)+.014),rng.uniform(.0015,.004),rng.random()*math.tau)
  ob.data=src.data.copy();ob.data.materials.clear();ob.data.materials.append(clinker)
 # Rebalance the existing broad cool fill, retaining the practicals and their flicker.
 s.cycles.adaptive_threshold=.05;s.cycles.adaptive_min_samples=16;s.cycles.samples=64;s.cycles.volume_bounces=2
 bpy.data.objects['Soft twilight canopy fill'].data.energy=260 if iteration==1 else 290
 if iteration>=3:
  # Measured metric bark noise preserves small charcoal breakup beyond large plate cells.
  n=char.node_tree.nodes;l=char.node_tree.links;p=n.get('Principled BSDF')
  tc=node(n,'ShaderNodeTexCoord');fine=node(n,'ShaderNodeTexNoise');fine.inputs['Scale'].default_value=180;fine.inputs['Detail'].default_value=3;l.new(tc.outputs['Object'],fine.inputs[0])
  bump=node(n,'ShaderNodeBump');bump.inputs['Distance'].default_value=.0008;bump.inputs['Strength'].default_value=.4;l.new(fine.outputs[0],bump.inputs['Height']);l.new(p.inputs['Normal'].links[0].from_socket,bump.inputs['Normal']);l.new(bump.outputs[0],p.inputs['Normal'])
 if iteration>=2:
  # Narrow fissure highlights and slightly brighter neutral end grain keep fractures readable.
  ep=end.node_tree.nodes.get('Principled BSDF');ep.inputs['Base Color'].default_value=(.065,.039,.020,1)
  cp.inputs['Emission Strength'].default_value=.18
 s['hero_repair_iteration']=iteration;s['hero_repair']='Metric open fractured logs, 2mm bevel, painted crack-only coals, terrain ash, heat-excluded scanned stone moss'
 (OUT/f'hero_geometry_v{iteration}.json').write_text(json.dumps({'logs':log_report,'stone_count':len(stones),'ground_vertices':len(ground.data.vertices),'sampling':{'max':64,'minimum':16,'threshold':.05}},indent=2))
 s.frame_set(61);gpu();bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))


def f3(stage,iteration=0):
 ns={'__file__':str(ROOT/'f3_combustion.py')}
 exec(compile((ROOT/'f3_combustion.py').read_text(),str(ROOT/'f3_combustion.py'),'exec'),ns)
 if stage=='f3-test':ns['bake'](100)
 elif stage=='f3-bake':ns['bake'](300,True)
 else:
  ns['patch'](iteration)
  exec(compile((ROOT/'f3_refine.py').read_text(),str(ROOT/'f3_refine.py'),'exec'),{'__file__':str(ROOT/'f3_refine.py')})
  exec(compile((ROOT/'f3_finalize.py').read_text(),str(ROOT/'f3_finalize.py'),'exec'),{'__file__':str(ROOT/'f3_finalize.py')})
  for script in ['f3_budget_finalize.py','f3_speed.py','f3_sampling.py']:
   exec(compile((ROOT/script).read_text(),str(ROOT/script),'exec'),{'__file__':str(ROOT/script)})

if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--stage',default='deliver');ap.add_argument('--start',type=int,default=1);ap.add_argument('--end',type=int,default=240);ap.add_argument('--iteration',type=int,default=0)
 args=ap.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
 if args.stage=='hearth-regenerate':
  sys.path.insert(0,str(ROOT));import hearth_repair;hearth_repair.patch()
  import collision_pipeline as C;C.bake(300);C.convert()
  import runpy
  for script in ['hearth_assemble.py','hearth_refine.py','hearth_polish.py','hearth_surface.py','hearth_final_save.py']:runpy.run_path(str(ROOT/script),run_name='__main__')
  subprocess.run(['@ARGUS_PYTHON@',str(ROOT/'hearth_delivery.py')],check=True)
 elif args.stage=='hearth':
  sys.path.insert(0,str(ROOT));import hearth_repair;hearth_repair.patch()
 elif args.stage in ['regenerate','collision-bake','collision-assemble','collision-convert']:
  sys.path.insert(0,str(ROOT));import collision_pipeline as C
  if args.stage=='collision-bake':C.bake(300)
  elif args.stage=='collision-convert':C.convert()
  elif args.stage=='collision-assemble':C.assemble()
  else:
   C.bake(300);C.convert();C.assemble()
   import shutil;shutil.copy2(OUT/'scene_candidate.blend',OUT/'scene.blend')
   subprocess.run(['@ARGUS_PYTHON@',str(ROOT/'collision_delivery.py')],check=True)
 elif args.stage=='corridor':
  sys.path.insert(0,str(ROOT))
  import corridor_repair
  corridor_repair.patch(args.iteration or 3)
 elif args.stage=='floor':
  sys.path.insert(0,str(ROOT))
  import floor_repair
  floor_repair.patch(args.iteration or 3)
 elif args.stage.startswith('f3-'):f3(args.stage,args.iteration)
 elif args.stage=='sim':
  sys.path.insert(0,str(ROOT));import collision_pipeline as C;C.bake(300)
 elif args.stage=='build':build(args.iteration)
 elif args.stage=='repair':repair()
 elif args.stage=='hero':repair_hero(args.iteration or 3)
 elif args.stage=='compose':recompose(args.iteration or 4)
 elif args.stage=='preview':render(1,240,True)
 elif args.stage=='render':render(args.start,args.end)
 elif args.stage=='key':render(args.start,args.end,True,[args.start])
 elif args.stage=='audit':exec(compile((ROOT/'audit_final.py').read_text(),str(ROOT/'audit_final.py'),'exec'))
 elif args.stage=='sim-refined':exec(compile((ROOT/'rebake_refined.py').read_text(),str(ROOT/'rebake_refined.py'),'exec'))
 elif args.stage=='cache-refined':exec(compile((ROOT/'process_refined_fire.py').read_text(),str(ROOT/'process_refined_fire.py'),'exec'))
 elif args.stage=='deliver':subprocess.run(['@ARGUS_PYTHON@',str(ROOT/'hearth_delivery.py'),'--resume'],check=True)
