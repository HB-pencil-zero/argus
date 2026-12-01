#!/usr/bin/env python3
"""Reproducible Cycles sunset. Run with __ARGUS_PYTHON__ make_scene.py.
Blender stages: --build, --render --start N --end N, --preview --frame N.
All animation is stored as native modifiers, geometry nodes, shader drivers and keyframes.
"""
import os, sys, math, random, time, json, argparse, subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'out'
ASSETS=Path('__ARGUS_ASSETS__/sky')
BLENDER='__ARGUS_BLENDER__'
TMP=Path(os.environ.get('TMPDIR',str(ROOT/'tmp')))
for p in [OUT/'frames',OUT/'checks',TMP]: p.mkdir(parents=True,exist_ok=True)
try:
 import bpy
except ImportError:
 bpy=None

def host():
 ap=argparse.ArgumentParser();ap.add_argument('--workers',type=int,default=2);ap.add_argument('--skip-build',action='store_true');args=ap.parse_args()
 if not args.skip_build: subprocess.run([BLENDER,'-b','-t','8','-P',str(__file__),'--','--build'],check=True,cwd=ROOT)
 workers=[]
 for i in range(args.workers):
  log=open(OUT/f'render_{i}.log','w')
  p=subprocess.Popen([BLENDER,'-b',str(OUT/'scene.blend'),'-t','8','-P',str(__file__),'--','--render','--start',str(i+1),'--step',str(args.workers)],stdout=log,stderr=subprocess.STDOUT,cwd=ROOT)
  workers.append((p,log))
 for p,log in workers:
  if p.wait()!=0: raise RuntimeError('Render worker failed; inspect out/render_*.log')
  log.close()
 subprocess.run(['ffmpeg','-y','-framerate','24','-start_number','1','-i',str(OUT/'frames/%04d.png'),'-frames:v','240','-c:v','libx264','-threads','4','-preset','slow','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(OUT/'video.mp4')],check=True)
 validate()

def validate():
 import cv2, numpy as np
 files=[OUT/'frames'/f'{i:04d}.png' for i in range(1,241)]
 assert all(p.exists() for p in files)
 # Fixed ROIs avoid the large tree when measuring the sky and water.
 regions={'sky':(slice(20,340),slice(550,1260)), 'lake':(slice(440,550),slice(460,1240)), 'grass':(slice(610,715),slice(20,1260)), 'tree':(slice(170,470),slice(80,390))}
 diffs={k:[] for k in regions};flows={k:[] for k in regions};prev=None;measure=[]
 for i,p in enumerate(files,1):
  im=cv2.imread(str(p));assert im.shape==(720,1280,3)
  g=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
  if prev is not None:
   for k,roi in regions.items():
    a=prev[roi];b=g[roi];diffs[k].append(float(np.mean(np.abs(a.astype(float)-b.astype(float)))))
    if i%12==0:
     f=cv2.calcOpticalFlowFarneback(a,b,None,.5,3,15,3,5,1.2,0);flows[k].append(float(np.mean(np.linalg.norm(f,axis=2))))
  prev=g
  if i in [1,120,240]:
   rgb=im[:,:,::-1];lake=im[regions['lake']];sky=rgb[regions['sky']]
   measure.append({'frame':i,'sky_mean_rgb':sky.mean(axis=(0,1)).tolist(),'water_v_gt220_percent':float((lake.max(axis=2)>220).mean()*100),'white_clipped_percent':float((im.min(axis=2)>245).mean()*100),'foreground_mean_v':float(im[regions['grass']].max(axis=2).mean())})
 report={'frame_count':240,'resolution':[1280,720],'fps':24,'duration_seconds':10,'lighting':measure,'motion':{k:{'mean_absolute_difference':float(np.mean(v)),'minimum_adjacent_difference':float(np.min(v)),'per_second':[float(np.mean(v[s*24:min((s+1)*24,len(v))])) for s in range(10)],'mean_optical_flow_px':float(np.mean(flows[k]))} for k,v in diffs.items()}}
 (OUT/'checks/metrics.json').write_text(json.dumps(report,indent=2))
 thumbs=[]
 for i in [1,22,44,66,88,110,132,154,176,198,220,240]:
  im=cv2.resize(cv2.imread(str(files[i-1])),(426,240));cv2.putText(im,f'{i:04d}  {(i-1)/24:.2f}s',(12,24),cv2.FONT_HERSHEY_SIMPLEX,.55,(240,240,240),1,cv2.LINE_AA);thumbs.append(im)
 cv2.imwrite(str(OUT/'checks/contact_sheet.jpg'),np.vstack([np.hstack(thumbs[j:j+3]) for j in range(0,12,3)]))
 print(json.dumps(report,indent=2))

if bpy:
 from mathutils import Vector
 def node(nt,typ,name=None):
  n=nt.nodes.new(typ)
  if name:n.name=name;n.label=name
  return n
 def setin(nt,n,key,v):
  if hasattr(v,'is_output'):nt.links.new(v,n.inputs[key])
  else:n.inputs[key].default_value=v
 def mathn(nt,op,a,b=None):
  n=node(nt,'ShaderNodeMath');n.operation=op;setin(nt,n,0,a)
  if b is not None:setin(nt,n,1,b)
  return n.outputs[0]
 def vec(nt,op,a,b):
  n=node(nt,'ShaderNodeVectorMath');n.operation=op;setin(nt,n,0,a);setin(nt,n,1,b);return n.outputs[0]
 def combine(nt,x=0,y=0,z=0):
  n=node(nt,'ShaderNodeCombineXYZ')
  for k,v in enumerate([x,y,z]):setin(nt,n,k,v)
  return n.outputs[0]
 def drive(socket,expression):
  socket.driver_add('default_value').driver.expression=expression
 def value(nt,expression,name='Wind time'):
  n=node(nt,'ShaderNodeValue',name);drive(n.outputs[0],expression);return n.outputs[0]
 def noise(nt,coord,scale,detail=3,w=0):
  n=node(nt,'ShaderNodeTexNoise');n.noise_dimensions='4D';setin(nt,n,'Vector',coord);n.inputs['Scale'].default_value=scale;n.inputs['Detail'].default_value=detail;n.inputs['Roughness'].default_value=.56;setin(nt,n,'W',w);return n.outputs['Fac']
 def smooth(nt,x,lo,hi):
  n=node(nt,'ShaderNodeMapRange');n.interpolation_type='SMOOTHSTEP';setin(nt,n,'Value',x);n.inputs['From Min'].default_value=lo;n.inputs['From Max'].default_value=hi;return n.outputs[0]
 def mat(name,color,rough=.6):
  m=bpy.data.materials.new(name);m.use_nodes=True;p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(*color,1);p.inputs['Roughness'].default_value=rough;return m
 def mesh(name,verts,faces,material=None):
  m=bpy.data.meshes.new(name);m.from_pydata(verts,[],faces);m.update();o=bpy.data.objects.new(name,m);bpy.context.collection.objects.link(o)
  if material:o.data.materials.append(material)
  return o
 def gpu():
  pref=bpy.context.preferences.addons['cycles'].preferences
  try:pref.compute_device_type='OPTIX'
  except:pref.compute_device_type='CUDA'
  pref.get_devices()
  for d in pref.devices:d.use=d.type==pref.compute_device_type
  bpy.context.scene.cycles.device='GPU'
  print('GPU:',[(d.name,d.type,d.use) for d in pref.devices],flush=True)
 def linear(id):
  if id.animation_data and id.animation_data.action:
   for fc in id.animation_data.action.fcurves:
    for kp in fc.keyframe_points:kp.interpolation='LINEAR'
 def sun(name,elev,az,energy,color):
  d=bpy.data.lights.new(name,'SUN');d.energy=energy;d.color=color;d.angle=math.radians(.9)
  o=bpy.data.objects.new(name,d);bpy.context.collection.objects.link(o)
  direct=Vector((math.cos(elev)*math.cos(az),math.cos(elev)*math.sin(az),math.sin(elev)))
  o.rotation_euler=(-direct).to_track_quat('-Z','Y').to_euler();return o
 def append(name,objects):
  p=ASSETS/'models'/name/f'{name}_2k.blend'
  with bpy.data.libraries.load(str(p),link=False) as (src,dst):dst.objects=objects
  return dst.objects
 def gn(o,name):
  ng=bpy.data.node_groups.new(name,'GeometryNodeTree');ng.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry');ng.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
  mod=o.modifiers.new(name,'NODES');mod.node_group=ng
  i=node(ng,'NodeGroupInput');out=node(ng,'NodeGroupOutput');return ng,i,out
 def windfield(nt,pos,phase=0):
  # The same 4.5 m/s travelling gust fronts drive all vegetation.
  t=value(nt,'(frame-1)/24')
  moving=vec(nt,'ADD',pos,combine(nt,mathn(nt,'MULTIPLY',t,-4.5),mathn(nt,'MULTIPLY',t,-1.0),0))
  gust=noise(nt,moving,.22,2,mathn(nt,'MULTIPLY',t,.065))
  harmonic=mathn(nt,'ADD',value(nt,f'sin(1.4*(frame-1)/24+{phase})'),mathn(nt,'MULTIPLY',value(nt,f'sin(3.1*(frame-1)/24+{phase})'),.4))
  return mathn(nt,'ADD',mathn(nt,'MULTIPLY',gust,.8),mathn(nt,'MULTIPLY',harmonic,.22))
 def bend(o,height,amplitude,phase=0,tree=False):
  nt,i,out=gn(o,'Wind • pinned roots, travelling gusts, elastic sway')
  p=node(nt,'GeometryNodeInputPosition').outputs[0];sep=node(nt,'ShaderNodeSeparateXYZ');nt.links.new(p,sep.inputs[0]);z=mathn(nt,'MAXIMUM',sep.outputs['Z'],0)
  weight=mathn(nt,'POWER',mathn(nt,'DIVIDE',z,height),2)
  world=vec(nt,'ADD',p,tuple(o.location));g=windfield(nt,world,phase)
  disp=mathn(nt,'MULTIPLY',mathn(nt,'MULTIPLY',g,weight),amplitude)
  off=combine(nt,disp,mathn(nt,'MULTIPLY',disp,.25),mathn(nt,'MULTIPLY',disp,-.1))
  if tree:
   flutter=noise(nt,p,4.5,2,value(nt,'(frame-1)/24*1.8'))
   flutter=mathn(nt,'MULTIPLY',mathn(nt,'SUBTRACT',flutter,.5),mathn(nt,'MULTIPLY',weight,.075))
   off=vec(nt,'ADD',off,combine(nt,flutter,mathn(nt,'MULTIPLY',flutter,.7),flutter))
  s=node(nt,'GeometryNodeSetPosition');nt.links.new(i.outputs['Geometry'],s.inputs['Geometry']);nt.links.new(off,s.inputs['Offset']);nt.links.new(s.outputs[0],out.inputs[0])
 def edge(x):return 5.2+1.6*math.sin(.21*x)+.65*math.sin(.62*x+1)
 def ground(x,y):return .12+.065*(edge(x)-y)+.06*math.sin(.8*x+.45*y)

 def build():
  random.seed(23);bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
  sc=bpy.context.scene;sc.render.engine='CYCLES';gpu();sc.cycles.samples=40;sc.cycles.use_denoising=True;sc.cycles.denoiser='OPTIX';sc.cycles.adaptive_threshold=.035
  sc.cycles.max_bounces=8;sc.cycles.diffuse_bounces=3;sc.cycles.glossy_bounces=4;sc.cycles.transmission_bounces=6;sc.cycles.transparent_max_bounces=12;sc.cycles.volume_bounces=6
  sc.cycles.volume_step_rate=1.0;sc.cycles.volume_max_steps=1024
  sc.render.resolution_x=1280;sc.render.resolution_y=720;sc.render.resolution_percentage=100;sc.render.fps=24;sc.frame_start=1;sc.frame_end=240
  sc.render.image_settings.file_format='PNG';sc.render.image_settings.color_mode='RGB';sc.render.image_settings.color_depth='8';sc.render.image_settings.compression=10
  sc.render.film_transparent=False;sc.render.use_persistent_data=True
  sc.view_settings.view_transform='AgX';sc.view_settings.look='AgX - Medium High Contrast';sc.view_settings.exposure=-.35
  sc.render.threads_mode='FIXED';sc.render.threads=8
  sc['wind_speed_m_s']=9.0;sc['gust_travel_m_s']=4.5;sc['description']='Wind at the last light. Physical sky, 3D cloud extinction, JONSWAP waves, rooted living meadow.'
  # Fixed, gently upward-looking shoreline camera.
  d=bpy.data.cameras.new('Lake overlook • fixed 32 mm');cam=bpy.data.objects.new('Camera',d);sc.collection.objects.link(cam);cam.location=(0,-12,2.7);cam.rotation_euler=Vector((0,1,.052)).to_track_quat('-Z','Y').to_euler();d.lens=32;d.clip_end=60000;sc.camera=cam
  # Sky camera rays alone include the solar disc; reflective rays see sun-free sky.
  w=bpy.data.worlds.new('Nishita • low amber sun');w.use_nodes=True;sc.world=w;nt=w.node_tree;nt.nodes.clear()
  sky=node(nt,'ShaderNodeTexSky','Visible sun, elevation 2.1 degrees');sky.sky_type='NISHITA';sky.sun_elevation=math.radians(2.1);sky.sun_rotation=math.radians(10);sky.altitude=.03;sky.dust_density=2.4;sky.ozone_density=1.2;sky.sun_disc=True;sky.sun_size=math.radians(.545)
  sk2=node(nt,'ShaderNodeTexSky','Lighting sky without solar disc');sk2.sky_type='NISHITA';sk2.sun_elevation=sky.sun_elevation;sk2.sun_rotation=sky.sun_rotation;sk2.altitude=.03;sk2.dust_density=2.4;sk2.ozone_density=1.2;sk2.sun_disc=False
  a=node(nt,'ShaderNodeBackground');a.inputs['Strength'].default_value=.35;nt.links.new(sk2.outputs[0],a.inputs[0]);b=node(nt,'ShaderNodeBackground');b.inputs['Strength'].default_value=.28;nt.links.new(sky.outputs[0],b.inputs[0])
  path=node(nt,'ShaderNodeLightPath');reflection=node(nt,'ShaderNodeBackground','Softer sky radiance for lake reflections');reflection.inputs['Strength'].default_value=.16;nt.links.new(sk2.outputs[0],reflection.inputs['Color']);r_mix=node(nt,'ShaderNodeMixShader');nt.links.new(path.outputs['Is Glossy Ray'],r_mix.inputs[0]);nt.links.new(a.outputs[0],r_mix.inputs[1]);nt.links.new(reflection.outputs[0],r_mix.inputs[2]);mix=node(nt,'ShaderNodeMixShader');nt.links.new(path.outputs['Is Camera Ray'],mix.inputs[0]);nt.links.new(r_mix.outputs[0],mix.inputs[1]);nt.links.new(b.outputs[0],mix.inputs[2]);out=node(nt,'ShaderNodeOutputWorld');nt.links.new(mix.outputs[0],out.inputs[0])
  main=sun('Sun • warm diffuse, no mirror stripe',math.radians(2.1),math.radians(80),3,(1,.52,.26));main.visible_glossy=False;main.data.specular_factor=0
  glint=sun('Sun • golden water sparkles only',math.radians(2.1),math.radians(80),.008,(1,.66,.32));glint.data.diffuse_factor=0;glint.data.volume_factor=0;glint.data.specular_factor=.025;glint.data.angle=math.radians(.9)
  # Cloud material: genuine 3D density, no surface and no composited image.
  bpy.ops.mesh.primitive_cube_add(size=2,location=(0,10300,2100));cloud=bpy.context.object;cloud.name='Clouds • 30 × 19.4 × 1.6 km volumetric stratocumulus';cloud.scale=(15000,9700,800);bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
  cm=bpy.data.materials.new('Cloud extinction • billows, flat bases, erosion');cm.use_nodes=True;nt=cm.node_tree;nt.nodes.clear();cloud.data.materials.append(cm)
  tex=node(nt,'ShaderNodeTexCoord');coord=vec(nt,'MULTIPLY',tex.outputs['Generated'],(30000,19400,1600));coord=vec(nt,'ADD',coord,(-15000,600,1300));sep=node(nt,'ShaderNodeSeparateXYZ');nt.links.new(tex.outputs['Generated'],sep.inputs[0])
  drift=combine(nt,value(nt,'-22*(frame-1)/24'),value(nt,'-5*(frame-1)/24'),0);p=vec(nt,'ADD',coord,drift);p=vec(nt,'MULTIPLY',p,(1,1,2.2))
  broad=noise(nt,p,1/2500,7,value(nt,'.37+(frame-1)/24*.012'));fine=noise(nt,p,1/420,3,value(nt,'1.7+(frame-1)/24*.018'))
  density=mathn(nt,'SUBTRACT',broad,mathn(nt,'MULTIPLY',mathn(nt,'SUBTRACT',fine,.5),.22))
  # Higher threshold at the top naturally rounds billowing cloud tops.
  top=mathn(nt,'MULTIPLY',smooth(nt,sep.outputs['Z'],.32,.96),.14);density=mathn(nt,'SUBTRACT',density,top);density=smooth(nt,density,.53,.60)
  base=smooth(nt,sep.outputs['Z'],.035,.16);topfade=mathn(nt,'SUBTRACT',1,smooth(nt,sep.outputs['Z'],.75,.98));density=mathn(nt,'MULTIPLY',density,mathn(nt,'MULTIPLY',base,topfade))
  for axis in ['X','Y']:
   border=mathn(nt,'MULTIPLY',smooth(nt,sep.outputs[axis],0,.055),mathn(nt,'SUBTRACT',1,smooth(nt,sep.outputs[axis],.945,1)));density=mathn(nt,'MULTIPLY',density,border)
  density=mathn(nt,'MULTIPLY',density,.005)
  vol=node(nt,'ShaderNodeVolumePrincipled');vol.inputs['Color'].default_value=(.94,.96,1,1);vol.inputs['Anisotropy'].default_value=.35;nt.links.new(density,vol.inputs['Density']);out=node(nt,'ShaderNodeOutputMaterial');nt.links.new(vol.outputs['Volume'],out.inputs['Volume'])
  if hasattr(cm.cycles,'volume_step_rate'):cm.cycles.volume_step_rate=.25
  under=sun('Clouds • amber underlighting',math.radians(-2.5),math.radians(80),5.0,(1,.36,.14));under.visible_glossy=False;under.data.specular_factor=0;under.data.diffuse_factor=0
  linked=bpy.data.collections.new('Cloud light receivers');linked.objects.link(cloud);under.light_linking.receiver_collection=linked
  # Perspective-adaptive lake mesh receives the real FFT ocean displacement.
  nx,ny=520,420;verts=[];faces=[]
  for j in range(ny+1):
   y=-18+((math.exp(j/ny*math.log(1+5000/25))-1)*25);half=max(28,(y+16)*.74)
   for i in range(nx+1):verts.append(((i/nx*2-1)*half,y,0))
  for j in range(ny):
   for i in range(nx):a=j*(nx+1)+i;faces.append((a,a+1,a+nx+2,a+nx+1))
  water=mat('Lake • dark water with wind microfacets',(.006,.012,.014),.008);nt=water.node_tree;bs=nt.nodes.get('Principled BSDF');bs.inputs['IOR'].default_value=1.333;bs.inputs['Transmission Weight'].default_value=.15
  tex=node(nt,'ShaderNodeTexCoord');p=vec(nt,'ADD',tex.outputs['Object'],combine(nt,value(nt,'-1.2*(frame-1)/24'),value(nt,'-.28*(frame-1)/24'),0));p=vec(nt,'MULTIPLY',p,(.55,1.7,1))
  rip=noise(nt,p,8,3,value(nt,'(frame-1)/24*.4'));bump=node(nt,'ShaderNodeBump');bump.inputs['Strength'].default_value=.3;bump.inputs['Distance'].default_value=.018;nt.links.new(rip,bump.inputs['Height']);nt.links.new(bump.outputs[0],bs.inputs['Normal'])
  gust=noise(nt,vec(nt,'ADD',tex.outputs['Object'],combine(nt,value(nt,'-4.5*(frame-1)/24'),value(nt,'-(frame-1)/24'),0)),.15,2,value(nt,'(frame-1)/24*.065'));rough=mathn(nt,'ADD',.008,mathn(nt,'MULTIPLY',gust,.025));nt.links.new(rough,bs.inputs['Roughness'])
  lake=mesh('Lake • wind-driven JONSWAP surface',verts,faces,water)
  for p in lake.data.polygons:p.use_smooth=True
  ocean=lake.modifiers.new('Wind 9 m/s • finite-depth JONSWAP spectrum','OCEAN');ocean.geometry_mode='DISPLACE';ocean.spectrum='JONSWAP';ocean.resolution=10;ocean.viewport_resolution=10;ocean.spatial_size=70;ocean.wind_velocity=9;ocean.choppiness=.9;ocean.wave_scale=.18;ocean.wave_scale_min=.015;ocean.wave_alignment=.3;ocean.wave_direction=math.radians(14);ocean.depth=18;ocean.random_seed=23
  ocean.time=1.0;ocean.keyframe_insert('time',frame=1);ocean.time=1+239/24;ocean.keyframe_insert('time',frame=240);linear(lake)
  # Three silhouetted ridgelines, softly lightened with distance.
  for layer,(dist,height,col) in enumerate([(5600,140,(.105,.125,.15)),(4000,90,(.055,.075,.085)),(2550,32,(.018,.029,.026))]):
   vs=[];fs=[]
   for k in range(451):
    x=-6000+k*12000/450;z=height*(.42+.22*math.sin(x*.0019+layer)+.17*math.sin(x*.0041+2)+.08*math.sin(x*.009))
    if layer==2:z+=random.uniform(0,5)
    vs.extend([(x,dist,-4),(x,dist,z)])
    if k:fs.append((2*k-2,2*k,2*k+1,2*k-1))
   m=mat(f'Far shore atmospheric layer {layer}',col)
   bs=m.node_tree.nodes.get('Principled BSDF');bs.inputs['Emission Color'].default_value=(*col,1);bs.inputs['Emission Strength'].default_value=.3
   mesh(f'Distant wooded ridge {layer}',vs,fs,m)
  # Irregular, gentle grassy bank.
  vs=[];fs=[];gx,gy=160,60
  for j in range(gy+1):
   for i in range(gx+1):
    x=-30+60*i/gx;y=-16+(edge(x)+16)*j/gy;vs.append((x,y,ground(x,y)))
  for j in range(gy):
   for i in range(gx):a=j*(gx+1)+i;fs.append((a,a+1,a+gx+2,a+gx+1))
  soil=mat('Shore • moss and dry earth',(.035,.045,.018),.95);nt=soil.node_tree;bs=nt.nodes.get('Principled BSDF');tex=node(nt,'ShaderNodeTexNoise');tex.inputs['Scale'].default_value=4;bu=node(nt,'ShaderNodeBump');bu.inputs['Strength'].default_value=.65;bu.inputs['Distance'].default_value=.06;nt.links.new(tex.outputs['Fac'],bu.inputs['Height']);nt.links.new(bu.outputs[0],bs.inputs['Normal']);mesh('Gently sloping meadow bank',vs,fs,soil)
  # Grass sources live outside the scene collection: they render only as instances.
  sources=bpy.data.collections.new('Poly Haven • meadow clump library')
  names=['grass_medium_02_e','grass_medium_02_d','grass_medium_02_c']
  grasses=append('grass_medium_02',names)
  for idx,o in enumerate(grasses):
   o.location=(0,0,0);o.rotation_euler=(0,0,0);sources.objects.link(o);bend(o,.4,.15,idx*1.6)
  vs=[]
  # ~14 clumps/m², planted densely inside the near shoreline camera frustum.
  for j in range(80):
   for i in range(170):
    x=-23+(i+random.random())*.27;y=-14+(j+random.random())*.27
    if y<edge(x)-.1 and abs(x)<(y+12)*.68+3 and y>-10:vs.append((x,y,ground(x,y)-.015))
  meadow=mesh('Meadow • rooted Poly Haven grass, 14 clumps per square metre',vs,[]);meadow['clumps']=len(vs)
  nt,i,out=gn(meadow,'Meadow • travelling wind fronts and varied clumps');ci=node(nt,'GeometryNodeCollectionInfo');ci.inputs['Collection'].default_value=sources;ci.inputs['Separate Children'].default_value=True;ci.inputs['Reset Children'].default_value=True
  inst=node(nt,'GeometryNodeInstanceOnPoints');nt.links.new(i.outputs[0],inst.inputs['Points']);nt.links.new(ci.outputs['Instances'],inst.inputs['Instance']);inst.inputs['Pick Instance'].default_value=True
  rand=node(nt,'FunctionNodeRandomValue');rand.data_type='FLOAT';rand.inputs['Min'].default_value=0;rand.inputs['Max'].default_value=6.283
  pos=node(nt,'GeometryNodeInputPosition').outputs[0];gust=windfield(nt,pos);rot=combine(nt,mathn(nt,'MULTIPLY',gust,.08),mathn(nt,'MULTIPLY',gust,.32),rand.outputs['Value']);nt.links.new(rot,inst.inputs['Rotation'])
  scale=node(nt,'FunctionNodeRandomValue');scale.data_type='FLOAT';scale.inputs['Min'].default_value=1.35;scale.inputs['Max'].default_value=2.25;nt.links.new(scale.outputs['Value'],inst.inputs['Scale']);nt.links.new(inst.outputs[0],out.inputs[0])
  tree=append('island_tree_01',['island_tree_01_LOD1'])[0];bpy.context.collection.objects.link(tree);tree.name='Shoreline tree • Poly Haven island_tree_01';tree.location=(-6.5,4.0,ground(-6.5,4.0));tree.scale=(1.55,1.55,1.55);tree.rotation_euler.z=.4;bend(tree,5,.55,.8,True)
  # Fine seed stalks break the bank edge into a natural airy silhouette.
  reedmat=mat('Meadow seedheads • tawny stems',(.12,.075,.026),.8)
  vs=[];fs=[]
  for k in range(180):
   x=random.uniform(-18,18);y=random.uniform(-1,edge(x)-.2);z=ground(x,y);h=random.uniform(.45,1.05)
   start=len(vs);lean=random.uniform(.08,.25)
   for j in range(7):
    t=j/6;cx=x+lean*t*t;cy=y+.08*t*t;rad=.009*(1-.65*t)
    for a in range(3):vs.append((cx+rad*math.cos(a*2.094),cy+rad*math.sin(a*2.094),z+h*t))
   for j in range(6):
    for a in range(3):q=start+j*3;fs.append((q+a,q+(a+1)%3,q+3+(a+1)%3,q+3+a))
   # Narrow tapered seed spike, not a solid cattail.
   st=len(vs)
   for j in range(5):
    t=j/4;rad=.022*math.sin(math.pi*t)+.003
    for a in range(5):vs.append((x+lean+.06*t+rad*math.cos(a*1.256),y+.08+rad*math.sin(a*1.256),z+h+.16*t))
   for j in range(4):
    for a in range(5):q=st+j*5;fs.append((q+a,q+(a+1)%5,q+5+(a+1)%5,q+5+a))
  reeds=mesh('Wind-tossed meadow seed stalks',vs,fs,reedmat)
  # Attribute records exact root elevation, keeping each stem fixed to its own support.
  attr=reeds.data.attributes.new('root_z','FLOAT','POINT')
  for k in range(180):
   base=k*46;rz=vs[base][2]
   for q in range(base,min(base+46,len(vs))):attr.data[q].value=rz
  nt,i,out=gn(reeds,'Seed stalks • anchored bending');pos=node(nt,'GeometryNodeInputPosition').outputs[0];sep=node(nt,'ShaderNodeSeparateXYZ');nt.links.new(pos,sep.inputs[0]);root=node(nt,'GeometryNodeInputNamedAttribute');root.data_type='FLOAT';root.inputs['Name'].default_value='root_z';h=mathn(nt,'MAXIMUM',mathn(nt,'SUBTRACT',sep.outputs['Z'],root.outputs['Attribute']),0);strength=mathn(nt,'MULTIPLY',mathn(nt,'POWER',h,2),mathn(nt,'MULTIPLY',windfield(nt,pos),.27));s=node(nt,'GeometryNodeSetPosition');nt.links.new(i.outputs[0],s.inputs[0]);nt.links.new(combine(nt,strength,mathn(nt,'MULTIPLY',strength,.2),0),s.inputs['Offset']);nt.links.new(s.outputs[0],out.inputs[0])
  # Cycles direct-light sampling needs light linking as well as ray visibility.
  receivers=bpy.data.collections.new('Sun diffuse receivers • exclude lake')
  for ob in list(sc.objects):
   if ob.type=='MESH' and ob != lake:receivers.objects.link(ob)
  main.light_linking.receiver_collection=receivers
  # Resolve asset texture paths then pack everything into the deliverable.
  paths={p.name:p for p in ASSETS.rglob('*') if p.is_file()}
  for im in bpy.data.images:
   if im.source=='FILE':
    name=Path(bpy.path.abspath(im.filepath)).name
    if name in paths:im.filepath=str(paths[name])
  sc.frame_set(1);bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'));bpy.ops.file.pack_all();bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
  print('BUILD COMPLETE. Grass clumps:',len(meadow.data.vertices),flush=True)
  audit_scene()

 def audit_scene():
  import numpy as np
  out=OUT/'checks'
  sc=bpy.context.scene
  report={'camera_transforms':[], 'geometry':{},'clouds':{},'assets_packed':all(im.packed_file or im.source!='FILE' for im in bpy.data.images)}
  objs=[o for o in sc.objects if o.name.startswith(('Lake •','Shoreline tree','Wind-tossed'))]
  points={o.name:[] for o in objs}
  for f in [1,120,240]:
   sc.frame_set(f);dg=bpy.context.evaluated_depsgraph_get();report['camera_transforms'].append([list(r) for r in sc.camera.matrix_world])
   for o in objs:
    ev=o.evaluated_get(dg);m=ev.to_mesh();a=np.empty(len(m.vertices)*3,dtype=np.float32);m.vertices.foreach_get('co',a);a=a.reshape(-1,3);points[o.name].append(a[::max(1,len(a)//2000)].copy());ev.to_mesh_clear()
  for name,seq in points.items():
   report['geometry'][name]={'sample_count':len(seq[0]),'start_to_middle_mean_displacement_m':float(np.linalg.norm(seq[1]-seq[0],axis=1).mean()),'start_to_end_mean_displacement_m':float(np.linalg.norm(seq[2]-seq[0],axis=1).mean())}
  report['camera_fixed']=all(report['camera_transforms'][0]==v for v in report['camera_transforms'])
  report.pop('camera_transforms')
  cloud=next(o for o in sc.objects if o.name.startswith('Clouds •'))
  report['clouds']={'dimensions_m':list(cloud.dimensions),'volume_shader':any(n.type=='PRINCIPLED_VOLUME' for n in cloud.active_material.node_tree.nodes),'has_surface_shader':any(n.type=='BSDF_PRINCIPLED' for n in cloud.active_material.node_tree.nodes),'drift_m_s':[22,5,0]}
  report['ocean']={k:getattr(next(o for o in objs if o.name.startswith('Lake')).modifiers[0],k) for k in ['spectrum','wind_velocity','spatial_size','resolution','choppiness','wave_scale','depth']}
  (out/'scene_audit.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))

 def render(args):
  sc=bpy.context.scene;gpu();sc.render.resolution_percentage=100;sc.cycles.samples=args.samples;sc.cycles.use_denoising=True;sc.cycles.denoiser='OPTIX'
  if args.preview:
   sc.frame_set(args.frame);sc.render.filepath=str(OUT/'checks'/f'preview_{args.frame:04d}.png');t=time.time();bpy.ops.render.render(write_still=True);print('RENDER_SECONDS',time.time()-t,flush=True)
  else:
   for f in range(args.start,args.end+1,args.step):
    target=OUT/'frames'/f'{f:04d}.png'
    if target.exists():continue
    sc.frame_set(f);sc.render.filepath=str(TMP/f'frame_{f:04d}_{os.getpid()}.png');t=time.time();bpy.ops.render.render(write_still=True);os.replace(sc.render.filepath,target);print('FRAME_DONE',f,round(time.time()-t,3),flush=True)

if __name__=='__main__':
 if bpy:
  argv=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
  ap=argparse.ArgumentParser();ap.add_argument('--build',action='store_true');ap.add_argument('--audit',action='store_true');ap.add_argument('--render',action='store_true');ap.add_argument('--preview',action='store_true');ap.add_argument('--frame',type=int,default=1);ap.add_argument('--start',type=int,default=1);ap.add_argument('--end',type=int,default=240);ap.add_argument('--step',type=int,default=1);ap.add_argument('--samples',type=int,default=40);args=ap.parse_args(argv)
  if args.build:build()
  if args.audit:audit_scene()
  if args.preview or args.render:render(args)
 else:host()
