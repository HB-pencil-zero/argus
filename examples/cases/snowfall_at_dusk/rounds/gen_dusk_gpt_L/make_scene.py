#!/usr/bin/env python3
"""Dusk snowfall. Full pipeline: python make_scene.py
Blender stages: --stage build | render --start 1 --end 240 | preview.
Snow uses gravity/drag integration and collisions with ray-sampled real geometry.
All settled geometry is built from conserved particle landing volume, including preroll.
"""
import os, sys, math, json, time, argparse, subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'out'; OUT.mkdir(exist_ok=True)
BLENDER='__ARGUS_BLENDER__'
ASSET=Path('__ARGUS_ASSETS__/sky')
TMP=Path(os.environ.get('TMPDIR',str(ROOT/'tmp'))); TMP.mkdir(parents=True,exist_ok=True)

def arguments():
 a=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else sys.argv[1:]
 p=argparse.ArgumentParser(); p.add_argument('--stage',default='all');p.add_argument('--start',type=int,default=1);p.add_argument('--end',type=int,default=240);p.add_argument('--samples',type=int,default=64)
 return p.parse_args(a)
def verify_outputs():
 import cv2
 import numpy as np
 paths=[OUT/'frames'/f'{f:04d}.png' for f in range(1,241)]
 assert all(p.exists() for p in paths), 'Missing final frames'
 frames=[];white=[];deltas=[];prev=None
 for i,p in enumerate(paths):
  im=cv2.imread(str(p));assert im is not None and im.shape==(720,1280,3), str(p)
  gray=cv2.resize(cv2.cvtColor(im,cv2.COLOR_BGR2GRAY),(320,180)).astype(float)
  if prev is not None:deltas.append(float(np.abs(gray-prev).mean()))
  prev=gray
  if i==0 or (i+1)%24==0:
   hsv=cv2.cvtColor(im,cv2.COLOR_BGR2HSV);a=hsv[int(720*.62):];white.append({'frame':i+1,'white_fraction':float(((a[:,:,2]>200)&(a[:,:,1]<40)).mean())})
  if i in [0,23,47,71,95,119,143,167,191,215,227,239]:
   thumb=cv2.resize(im,(384,216));cv2.putText(thumb,f'{(i+1)/24:.2f} s',(10,24),cv2.FONT_HERSHEY_SIMPLEX,.55,(235,235,235),1,cv2.LINE_AA);frames.append(thumb)
 sheet=np.vstack([np.hstack(frames[i:i+3]) for i in range(0,12,3)]);cv2.imwrite(str(OUT/'contact_sheet.jpg'),sheet)
 blobs=[]
 for f in [48,120,192]:
  base=cv2.imread(str(OUT/'checks'/f'base_{f:04d}.png'));im=cv2.imread(str(paths[f-1]))
  if base is None:continue
  diff=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY).astype(float)-cv2.cvtColor(base,cv2.COLOR_BGR2GRAY).astype(float)
  mask=(diff[:396]>25).astype(np.uint8);n,labels,st,ct=cv2.connectedComponentsWithStats(mask)
  blobs.append({'frame':f,'blobs_upper_55_percent':n-1,'blobs_over_9_pixels':int((st[1:,cv2.CC_STAT_AREA]>9).sum())})
 report={'frames':240,'resolution':[1280,720],'fps':24,'duration_seconds':10,'white_fraction_per_second':white,'mean_frame_difference_per_second':[float(np.mean(deltas[i:i+24])) for i in range(0,239,24)],'flake_counts':blobs}
 probe=subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=codec_name,pix_fmt,width,height,r_frame_rate,nb_frames,duration','-of','json',str(OUT/'video.mp4')],capture_output=True,text=True,check=True)
 report['video']=json.loads(probe.stdout)
 stream=report['video']['streams'][0]
 assert stream['codec_name']=='h264' and stream['pix_fmt']=='yuv420p'
 assert (stream['width'],stream['height'])==(1280,720)
 assert stream['r_frame_rate']=='24/1' and int(stream['nb_frames'])==240
 assert abs(float(stream['duration'])-10)<.001
 assert min(deltas)>0, 'Repeated consecutive frames'
 json.dump(report,open(OUT/'validation.json','w'),indent=2);print(json.dumps(report,indent=2))

ARGS=arguments()
if ARGS.stage=='verify':
 verify_outputs();sys.exit(0)
if 'bpy' not in sys.modules:
 try: import bpy
 except ImportError:
  def run(stage,*extra):subprocess.run([BLENDER,'-b','-t','12','-P',str(ROOT/'make_scene.py'),'--','--stage',stage,*extra],check=True)
  if ARGS.stage=='all':
   run('build');run('render','--samples',str(ARGS.samples));run('checks','--samples',str(ARGS.samples));
   subprocess.run(['ffmpeg','-y','-framerate','24','-i',str(OUT/'frames/%04d.png'),'-c:v','libx264','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(OUT/'video.mp4')],check=True)
   verify_outputs()
  else:run(ARGS.stage,'--start',str(ARGS.start),'--end',str(ARGS.end),'--samples',str(ARGS.samples))
  sys.exit(0)
import bpy
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
rng=np.random.default_rng(41283)

def mat(name,color,rough=.7,metal=0):
 m=bpy.data.materials.new(name);m.diffuse_color=(*color,1);m.use_nodes=True
 p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(*color,1);p.inputs['Roughness'].default_value=rough;p.inputs['Metallic'].default_value=metal
 return m

def mesh(name,verts,faces,material=None):
 m=bpy.data.meshes.new(name);m.from_pydata(verts,[],faces);m.update();o=bpy.data.objects.new(name,m);bpy.context.collection.objects.link(o)
 if material:m.materials.append(material)
 return o

def asset(name,select):
 folder=ASSET/'models'/name;f=next(folder.glob('*.blend'))
 with bpy.data.libraries.load(str(f),link=False) as (a,b):b.objects=[n for n in a.objects if select(n)]
 obs=[]
 for o in b.objects:
  if o:
   bpy.context.collection.objects.link(o);o.hide_render=False;o.hide_viewport=False
   for c in o.users_collection:
    if c!=bpy.context.collection:c.objects.unlink(o)
   obs.append(o)
 return obs

def point(name,loc,power,color,radius):
 d=bpy.data.lights.new(name,'POINT');d.energy=power;d.color=color;d.shadow_soft_size=radius;o=bpy.data.objects.new(name,d);bpy.context.collection.objects.link(o);o.location=loc;return o

def aim(o,target):o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler()

def setup_render(samples=64):
 s=bpy.context.scene;s.render.engine='CYCLES';s.cycles.samples=samples;s.cycles.use_denoising=True;s.cycles.adaptive_threshold=.018
 prefs=bpy.context.preferences.addons['cycles'].preferences
 prefs.compute_device_type='CUDA';prefs.get_devices()
 for d in prefs.devices:d.use=d.type=='CUDA'
 s.cycles.device='GPU';s.cycles.max_bounces=6;s.cycles.diffuse_bounces=3;s.cycles.glossy_bounces=3;s.cycles.transmission_bounces=4;s.cycles.transparent_max_bounces=12;s.cycles.volume_bounces=1
 s.render.resolution_x=1280;s.render.resolution_y=720;s.render.resolution_percentage=100;s.render.fps=24
 s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB';s.render.film_transparent=False
 s.render.use_persistent_data=True;s.render.use_file_extension=True
 s.view_settings.view_transform='AgX';s.view_settings.look='AgX - Medium High Contrast';s.view_settings.exposure=.35
 s.render.image_settings.color_depth='8';s.render.fps=24;s.frame_start=1;s.frame_end=240
 s.render.use_motion_blur=False

def ground_z(x,y):
 return -.035 + .045*np.sin(x*.47+y*.28)+.025*np.cos(y*.8-x*.33)+.012*np.sin(x*2.4+y*.7)

def build():
 for stale in (OUT/'frames').glob('*.png') if (OUT/'frames').exists() else []:stale.unlink()
 bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
 s=bpy.context.scene;setup_render()
 # Ground material retains real soil relief under the deposited snow.
 earth=mat('Cold forest earth',(.09,.075,.055))
 nt=earth.node_tree;n=nt.nodes;l=nt.links;p=n.get('Principled BSDF')
 tex=n.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(str(ASSET/'textures/brown_mud_leaves_01/textures/brown_mud_leaves_01_diff_2k.jpg'))
 coord=n.new('ShaderNodeTexCoord');mapping=n.new('ShaderNodeVectorMath');mapping.operation='SCALE';mapping.inputs[3].default_value=.32;l.new(coord.outputs['Object'],mapping.inputs[0]);l.new(mapping.outputs[0],tex.inputs['Vector']);l.new(tex.outputs['Color'],p.inputs['Base Color'])
 noise=n.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=65;bump=n.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.3;bump.inputs['Distance'].default_value=.018;l.new(noise.outputs['Fac'],bump.inputs['Height']);l.new(bump.outputs[0],p.inputs['Normal'])
 step=.10;gx=np.arange(-17,17.001,step);gy=np.arange(-15,29.001,step);X,Y=np.meshgrid(gx,gy);Z=ground_z(X,Y);ny,nx=X.shape
 faces=[(j*nx+i,j*nx+i+1,(j+1)*nx+i+1,(j+1)*nx+i) for j in range(ny-1) for i in range(nx-1)]
 ground=mesh('Forest floor / collision terrain',np.c_[X.ravel(),Y.ravel(),Z.ravel()],faces,earth)
 snow=mat('Fresh snow / ice microstructure',(.79,.86,.92),.82)
 p=snow.node_tree.nodes.get('Principled BSDF');p.inputs['Subsurface Weight'].default_value=.065;p.inputs['Subsurface Radius'].default_value=(.07,.12,.18)
 nt=snow.node_tree;noise=nt.nodes.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=180;noise.inputs['Detail'].default_value=2
 bump=nt.nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.20;bump.inputs['Distance'].default_value=.006;nt.links.new(noise.outputs['Fac'],bump.inputs['Height']);nt.links.new(bump.outputs[0],p.inputs['Normal'])
 bench=asset('painted_wooden_bench',lambda n:n=='painted_wooden_bench')[0];bench.location=(.65,.7,.015);bench.scale=(1.65,1.45,1.25);bench.rotation_euler.z=math.radians(-10)
 lamp=asset('street_lamp_01',lambda n:n=='street_lamp_01')[0];lamp.location=(-1.2,1.05,.0)
 # Warm filament behind the supplied old metal lantern and glass.
 for m in lamp.data.materials:
  if 'bulb' in m.name:
   p=m.node_tree.nodes.get('Principled BSDF')
   if p:p.inputs['Emission Color'].default_value=(1,.46,.12,1);p.inputs['Emission Strength'].default_value=7
  if 'glass' in m.name:
   p=m.node_tree.nodes.get('Principled BSDF')
   if p:p.inputs['Roughness'].default_value=.15;p.inputs['Transmission Weight'].default_value=1
 point('Lantern / amber pool',(-1.2,1.05,3.30),260,(1,.48,.18),.10)
 point('Lantern / lower fill',(-1.2,1.05,3.02),140,(1,.48,.18),.20)
 trees=asset('fir_tree_01',lambda n:n in ['fir_tree_01_a_LOD1','fir_tree_01_b_LOD1','fir_tree_01_c_LOD1'])
 saplings=asset('fir_sapling_medium',lambda n:n in ['fir_sapling_medium_a_LOD1','fir_sapling_medium_b_LOD1','fir_sapling_medium_c_LOD1'])
 treeobs=[]
 placements=[(-5,3,.65),(4.8,4.4,.61),(-3.9,8,.8),(4.1,9,.85),(-7,9,.8),(7.6,11,.85),(-1,13,.68),(1.8,17,.84),(-8,17,1),(9,19,.8),(-5,21,.95),(5,23,1),(-11,7,.9),(12,7,.9),(-9,-1,.7),(8,-1,.75)]
 placements +=[(float(rng.uniform(-16,16)),float(rng.uniform(20,28)),float(rng.uniform(.6,1.05))) for _ in range(15)]
 for i,(x,y,sc) in enumerate(placements):
  src=trees[i%len(trees)];o=src.copy();o.data=src.data;bpy.context.collection.objects.link(o);o.name=f'Fir canopy {i:02}';o.location=(x,y,float(ground_z(x,y)));o.scale=(sc,sc,sc);o.rotation_euler.z=float(rng.uniform(0,6.28));treeobs.append(o)
 for i,(x,y,sc) in enumerate([(-3.5,3.4,.43),(3.8,2.5,.42),(-5,-1,.55),(5,8,.5),(-2.8,10,.6),(6.6,1,.55)]):
  src=saplings[i%len(saplings)];o=src.copy();o.data=src.data;bpy.context.collection.objects.link(o);o.name=f'Young fir {i}';o.location=(x,y,float(ground_z(x,y)));o.scale=(sc,sc,sc);o.rotation_euler.z=float(rng.uniform(0,6.28));treeobs.append(o)
 for o in trees+saplings:bpy.data.objects.remove(o,do_unlink=True)
 rocks=asset('rock_moss_set_01',lambda n:n.endswith('rock03') or n.endswith('rock06'))
 rockobs=[]
 for i,(x,y,sc) in enumerate([(-3,-.25,.48),(2.8,2,.42),(4.2,-2.2,.38),(-4.2,4.7,.65)]):
  src=rocks[i%2];o=src.copy();o.data=src.data;bpy.context.collection.objects.link(o);o.location=(x,y,float(ground_z(x,y))+.07);o.scale=(sc,sc,sc);o.rotation_euler.z=i;rockobs.append(o)
 for o in rocks:bpy.data.objects.remove(o,do_unlink=True)
 stump=asset('tree_stump_01',lambda n:n=='tree_stump_01')[0];stump.location=(2.65,-.7,0);stump.scale=(.5,.5,.7)
 # Background is the supplied winter environment, gently cooled by blue-hour fill.
 w=bpy.data.worlds.new('Winter evening sky');w.use_nodes=True;s.world=w;n=w.node_tree.nodes;l=w.node_tree.links;n.clear();out=n.new('ShaderNodeOutputWorld');bg=n.new('ShaderNodeBackground');bg.inputs['Strength'].default_value=.22;env=n.new('ShaderNodeTexEnvironment');env.image=bpy.data.images.load(str(ASSET/'hdri/snowy_forest_2k.hdr'));tint=n.new('ShaderNodeMixRGB');tint.blend_type='MULTIPLY';tint.inputs[0].default_value=1;tint.inputs[2].default_value=(.33,.51,.85,1);l.new(env.outputs[0],tint.inputs[1]);l.new(tint.outputs[0],bg.inputs[0]);l.new(bg.outputs[0],out.inputs[0])
 d=bpy.data.lights.new('Blue hour / sky softbox','AREA');d.energy=280;d.color=(.40,.57,1);d.shape='DISK';d.size=16;o=bpy.data.objects.new(d.name,d);bpy.context.collection.objects.link(o);o.location=(0,2,10)
 # Thin cold air for depth and a physically scattered lantern halo.
 bpy.ops.mesh.primitive_cube_add(size=2, location=(0,7,9))
 fog=bpy.context.object;fog.name='Cold forest air';fog.scale=(22,28,12)
 air=bpy.data.materials.new('Very light dusk atmosphere');air.use_nodes=True
 nn=air.node_tree.nodes;nn.clear();vo=nn.new('ShaderNodeOutputMaterial');vs=nn.new('ShaderNodeVolumeScatter');vs.inputs['Color'].default_value=(.72,.82,1,1);vs.inputs['Density'].default_value=.006;vs.inputs['Anisotropy'].default_value=.20;air.node_tree.links.new(vs.outputs[0],vo.inputs['Volume']);fog.data.materials.append(air)
 # Camera dolly, fixed focal length and gently converging target.
 d=bpy.data.cameras.new('Dolly camera');cam=bpy.data.objects.new(d.name,d);bpy.context.collection.objects.link(cam);s.camera=cam;d.lens=43;d.sensor_width=36
 for f,loc,target in [(1,(5.8,-11.9,3.55),(-.05,1.7,1.95)),(240,(4.95,-10.15,3.2),(-.05,1.7,1.96))]:
  cam.location=loc;aim(cam,target);cam.keyframe_insert(data_path='location',frame=f);cam.keyframe_insert(data_path='rotation_euler',frame=f)
 for fc in cam.animation_data.action.fcurves:
  for k in fc.keyframe_points:k.interpolation='LINEAR'
 d.dof.use_dof=True;d.dof.focus_distance=13;d.dof.aperture_fstop=7.1
 s.use_nodes=True;n=s.node_tree.nodes;n.clear();r=n.new('CompositorNodeRLayers');gl=n.new('CompositorNodeGlare');gl.glare_type='FOG_GLOW';gl.quality='HIGH';gl.threshold=1.8;gl.size=7;gl.mix=-.90;out=n.new('CompositorNodeComposite');s.node_tree.links.new(r.outputs['Image'],gl.inputs['Image']);s.node_tree.links.new(gl.outputs['Image'],out.inputs['Image'])
 bpy.context.view_layer.update()
 # Per-object upward support grids. Ground and bench remain separate layers.
 supports=[]
 def support(o,cell,kind):
  verts=[o.matrix_world@v.co for v in o.data.vertices];polys=[tuple(p.vertices) for p in o.data.polygons];bvh=BVHTree.FromPolygons(verts,polys,all_triangles=False)
  b=np.array(verts);lo=b.min(0);hi=b.max(0);xs=np.arange(lo[0]+cell/2,hi[0],cell);ys=np.arange(lo[1]+cell/2,hi[1],cell)
  xx,yy=np.meshgrid(xs,ys);zz=np.full(xx.shape,np.nan,np.float32)
  # Leaf cards contain transparent margins: sample actual alpha at hit UV.
  alpha={}
  for mi,m in enumerate(o.data.materials):
   if m and ('twig' in m.name):
    candidates=[nd.image for nd in m.node_tree.nodes if nd.type=='TEX_IMAGE' and nd.image and ('alpha' in nd.image.name)]
    if candidates:
     im=candidates[0];a=np.array(im.pixels[:],np.float32).reshape(im.size[1],im.size[0],4);alpha[mi]=a[:,:,0]
  uv=o.data.uv_layers.active
  def opaque(pi,loc):
   p=o.data.polygons[pi]
   if p.material_index not in alpha or not uv:return True
   from mathutils.geometry import barycentric_transform
   vs=list(p.vertices);ls=list(p.loop_indices)
   # Project barycentric UV from first triangle (cards are planar).
   if len(vs)<3:return False
   q=barycentric_transform(loc,verts[vs[0]],verts[vs[1]],verts[vs[2]],Vector((*uv.data[ls[0]].uv,0)),Vector((*uv.data[ls[1]].uv,0)),Vector((*uv.data[ls[2]].uv,0)))
   a=alpha[p.material_index];return a[int(q.y%1*a.shape[0])%a.shape[0],int(q.x%1*a.shape[1])%a.shape[1]]>.5
  for j in range(len(ys)):
   for i in range(len(xs)):
    z=float(hi[2]+.2)
    for _ in range(12):
     loc,n,pi,dist=bvh.ray_cast(Vector((xs[i],ys[j],z)),Vector((0,0,-1)),max(0,z-lo[2]+.2))
     if loc is None:break
     if (abs(n.z)>.40 if kind=='tree' else n.z>.45) and opaque(pi,loc):zz[j,i]=loc.z;break
     z=loc.z-.003
  if not np.isfinite(zz).any():return
  supports.append(dict(name=o.name,kind=kind,cell=cell,x0=float(xs[0]),y0=float(ys[0]),h=zz,vol=np.zeros_like(zz),x=xx,y=yy))
  print('SUPPORT',o.name,zz.shape,int(np.isfinite(zz).sum()),flush=True)
 for o in [bench,lamp,*rockobs,stump]:support(o,.010 if o==bench else .035,'prop')
 for o in treeobs:
  if o.location.y<19:support(o,.12,'tree')
 supports.sort(key=lambda q:float(np.nanmax(q['h'])),reverse=True)
 # Fine ground support vertices; exactly the same terrain function as collision mesh.
 cell=.075;xx,yy=np.meshgrid(np.arange(-15,15.001,cell),np.arange(-13,27.001,cell));zz=ground_z(xx,yy).astype(np.float32)
 supports.append(dict(name='Forest ground',kind='ground',cell=cell,x0=float(xx[0,0]),y0=float(yy[0,0]),h=zz,vol=np.zeros_like(zz),x=xx,y=yy))
 simulate(supports,snow)
 # Embed physical provenance and parameters in the delivered scene.
 s['snow_method']='3D Lagrangian gravity + aerodynamic drag + wind; swept vertical support collision; conserved landing volume; no coverage animation.'
 s['snow_preroll_seconds']=300.;s['snow_gravity_m_s2']=9.81;s['snow_parcel_flakes']=3
 s.frame_set(1);bpy.ops.file.pack_all();store=bpy.data.texts.get('PIPELINE_SOURCE.py') or bpy.data.texts.new('PIPELINE_SOURCE.py');store.clear();store.write(Path(__file__).read_text());bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'),compress=True)
 print('BUILD COMPLETE',flush=True)

def simulate(supports,snow):
 N=104000;dt=1/72;preroll=300.;mult=3.;pack=.60
 pos=np.c_[rng.uniform(-15,15,N),rng.uniform(-13,27,N),rng.uniform(.02,17,N)].astype(np.float32)
 rad=np.clip(rng.lognormal(math.log(.007),.38,N),.002,.014).astype(np.float32)
 terminal=np.clip(.75+rad*60,.7,1.5);vel=np.zeros_like(pos);vel[:,2]=-terminal
 phase=rng.uniform(0,6.28,(N,2)).astype(np.float32);volume=4/3*np.pi*rad**3*mult/pack
 stats=[];total_landed=0;total_volume=0.
 # Fixed geometry point cloud; 240 absolute shape keys carry the simulated coordinates.
 flake=mesh('Falling snow / physical particle cache',pos,[])
 attr=flake.data.attributes.new('flake_radius','FLOAT','POINT');attr.data.foreach_set('value',rad)
 ng=bpy.data.node_groups.new('Instance crystalline snow grains','GeometryNodeTree');ng.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry');ng.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
 n=ng.nodes;l=ng.links;inp=n.new('NodeGroupInput');out=n.new('NodeGroupOutput');ico=n.new('GeometryNodeMeshIcoSphere');ico.inputs['Radius'].default_value=1;ico.inputs['Subdivisions'].default_value=1;sm=n.new('GeometryNodeSetMaterial');sm.inputs['Material'].default_value=snow;l.new(ico.outputs['Mesh'],sm.inputs['Geometry']);inst=n.new('GeometryNodeInstanceOnPoints');l.new(inp.outputs[0],inst.inputs['Points']);l.new(sm.outputs[0],inst.inputs['Instance']);named=n.new('GeometryNodeInputNamedAttribute');named.data_type='FLOAT';named.inputs['Name'].default_value='flake_radius';l.new(named.outputs['Attribute'],inst.inputs['Scale']);l.new(inst.outputs['Instances'],out.inputs[0]);mod=flake.modifiers.new('World-space snow particles','NODES');mod.node_group=ng
 # Build upward-only support-connected snow surfaces. Zero deposit stays inside its support.
 for q in supports:
  h=q['h'];ny,nx=h.shape;valid=np.isfinite(h);z=np.where(valid,h,0);v=np.c_[q['x'].ravel(),q['y'].ravel(),z.ravel()-.003]
  fs=[]
  for j in range(ny-1):
   for i in range(nx-1):
    hh=h[j:j+2,i:i+2]
    if np.isfinite(hh).all() and np.ptp(hh)<(q['cell']*2.5 if q['kind']!='ground' else .15):fs.append((j*nx+i,j*nx+i+1,(j+1)*nx+i+1,(j+1)*nx+i))
  # Close the deposit down to the true support height; no hovering sheets.
  edge_counts={}
  for face in fs:
   for a,b in zip(face,face[1:]+face[:1]):
    e=tuple(sorted((a,b)));edge_counts[e]=edge_counts.get(e,0)+1
  nv=len(v);sides=[(a,b,b+nv,a+nv) for (a,b),count in edge_counts.items() if count==1]
  closed=fs+[tuple(i+nv for i in reversed(face)) for face in fs]+sides
  o=mesh('Deposited snow / '+q['name'],np.vstack([v,v]),closed,snow)
  if q['kind']!='ground':
   sub=o.modifiers.new('Round deposited snow edges','SUBSURF');sub.levels=1;sub.render_levels=1

  for p in o.data.polygons:p.use_smooth=True
  q['obj']=o;q['base']=v.astype(np.float32)
  q['initial_key']=None
  q['edge_x']=np.isfinite(h[:,:-1])&np.isfinite(h[:,1:])&(np.abs(h[:,:-1]-h[:,1:])<.085)
  q['edge_y']=np.isfinite(h[:-1,:])&np.isfinite(h[1:,:])&(np.abs(h[:-1,:]-h[1:,:])<.085)
  q['depth']=np.zeros_like(h)
 def smooth_deposit():
  for q in supports:
   a=q['vol'].copy()
   rounds=90 if q['cell']<.02 else (24 if q['kind']=='prop' else 5)
   for _ in range(rounds):
    dx=(a[:,1:]-a[:,:-1])*.20*q['edge_x'];dy=(a[1:,:]-a[:-1,:])*.20*q['edge_y']
    a[:,:-1]+=dx;a[:,1:]-=dx;a[:-1,:]+=dy;a[1:,:]-=dy
   q['depth']=a/(q['cell']**2)

 def integrate(t,step):
  nonlocal total_landed,total_volume,pos,vel
  old=pos.copy()
  wind=np.array([.28+.15*math.sin(t*.37),.08+.12*math.sin(t*.23),0],np.float32)
  acc=(wind-vel)*(9.81/terminal[:,None]);acc[:,2]-=9.81
  acc[:,0]+=.48*np.sin(t*2.2+phase[:,0]);acc[:,1]+=.37*np.cos(t*1.7+phase[:,1])
  vel+=acc*step;pos+=vel*step
  dead=np.zeros(N,bool)
  # Object layers are tested before the ground. A collision transfers the parcel's entire mass once.
  for q in supports:
   h=q['h'];c=q['cell'];ny,nx=h.shape
   ii=np.floor((pos[:,0]-q['x0'])/c+.5).astype(np.int32);jj=np.floor((pos[:,1]-q['y0'])/c+.5).astype(np.int32)
   inside=(ii>=0)&(ii<nx)&(jj>=0)&(jj<ny)&(~dead)
   ix=np.where(inside)[0]
   if not len(ix):continue
   a=ii[ix];b=jj[ix];top=h[b,a]+q['depth'][b,a]
   hit=(pos[ix,2]<=top+rad[ix]*.4)&(old[ix,2]>=top-.01)&np.isfinite(top)
   ids=ix[hit]
   if not len(ids):continue
   # Compact, mass-preserving redistribution on the same support only.
   a=ii[ids];b=jj[ids];landing=h[b,a];weights=[];den=np.zeros(len(ids),np.float32)
   for dx,dy,w in [(0,0,4),(-1,0,1),(1,0,1),(0,-1,1),(0,1,1)]:
    ai=np.clip(a+dx,0,nx-1);bj=np.clip(b+dy,0,ny-1);ok=np.isfinite(h[bj,ai])&(np.abs(h[bj,ai]-landing)<.08);ww=ok*w;weights.append((ai,bj,ww));den+=ww
   for ai,bj,ww in weights:np.add.at(q['vol'],(bj,ai),volume[ids]*ww/den)
   dead[ids]=True;total_landed+=len(ids);total_volume+=float(volume[ids].sum())
  escaped=(pos[:,0]<-15)|(pos[:,0]>15)|(pos[:,1]<-13)|(pos[:,1]>27)|(pos[:,2]<-.3)
  ids=np.where(dead|escaped)[0]
  if len(ids):
   pos[ids,0]=rng.uniform(-15,15,len(ids));pos[ids,1]=rng.uniform(-13,27,len(ids));pos[ids,2]=rng.uniform(16.5,17,len(ids));vel[ids]=wind;vel[ids,2]=-terminal[ids]
 def key(o,coords,f):
  k=o.shape_key_add(name=f'Physical state {f:04d}');k.data.foreach_set('co',coords.ravel());k.interpolation='KEY_LINEAR'
  o.data.shape_keys.use_relative=False
  return k
 print('SIMULATION pre-roll 300 s',flush=True)
 # Coarser stable integration for storm history; shot uses 72 Hz.
 for j in range(int(preroll*12)):
  integrate(j/12,1/12)
  if j%12==0:smooth_deposit()
  if j%360==0:print('PRE-ROLL',j/12,'landed',total_landed,flush=True)
 smooth_deposit()
 for f in range(1,241):
  for sub in range(3):integrate(preroll+(f-1)/24+sub*dt,dt)
  key(flake,pos,f)
  if f==1 or f%6==0 or f==240:
   smooth_deposit()
   for q in supports:
    v=q['base'].copy();dep=q['depth'].ravel();v[:,2]+=dep
    k=key(q['obj'],np.vstack([v,q['base']]),f);keys=q['obj'].data.shape_keys;keys.eval_time=k.frame;keys.keyframe_insert(data_path='eval_time',frame=f)
  keys=flake.data.shape_keys;keys.eval_time=keys.key_blocks[-1].frame;keys.keyframe_insert(data_path='eval_time',frame=f)
  if f==1 or f%24==0:
   rec={'frame':f,'landed_parcels':int(total_landed),'landed_bulk_volume_m3':total_volume,'stored_bulk_volume_m3':sum(float(q['vol'].sum()) for q in supports),'airborne':N}
   stats.append(rec);print('SHOT',rec,flush=True)
 for o in [flake]+[q['obj'] for q in supports]:
  if o.data.shape_keys.animation_data:
   for fc in o.data.shape_keys.animation_data.action.fcurves:
    for k in fc.keyframe_points:k.interpolation='LINEAR'
 json.dump({'seed':41283,'gravity':9.81,'dt':dt,'preroll_seconds':preroll,'parcel_flakes':mult,'packing':pack,'stats':stats,'supports':[{'name':q['name'],'kind':q['kind'],'cell_m':q['cell'],'volume_m3':float(q['vol'].sum()),'mean_depth_mm':float(np.nanmean(np.where(np.isfinite(q['h']),q['vol']/q['cell']**2,np.nan))*1000)} for q in supports]},open(OUT/'simulation.json','w'),indent=2)

def render(preview=False):
 bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'));setup_render(ARGS.samples)
 s=bpy.context.scene
 if preview:
  s.render.resolution_percentage=70;s.cycles.samples=24
  for f in [1,240]:s.frame_set(f);s.render.filepath=str(OUT/f'preview_{f:04}.png');bpy.ops.render.render(write_still=True)
 else:
  (OUT/'frames').mkdir(exist_ok=True)
  for f in range(ARGS.start,ARGS.end+1):
   p=OUT/'frames'/f'{f:04}.png'
   if p.exists():continue
   s.frame_set(f);s.render.filepath=str(TMP/f'render_{os.getpid()}_{f:04d}.png');t=time.time();bpy.ops.render.render(write_still=True);os.replace(s.render.filepath,p);print('FRAME_DONE',f,round(time.time()-t,2),flush=True)
def checks():
 bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'));setup_render(ARGS.samples)
 s=bpy.context.scene;(OUT/'checks').mkdir(exist_ok=True)
 flake=bpy.data.objects['Falling snow / physical particle cache'];flake.hide_render=True
 for f in [48,120,192]:
  s.frame_set(f);s.render.filepath=str(OUT/'checks'/f'base_{f:04d}.png');bpy.ops.render.render(write_still=True)
 metrics={};mins=[]
 for o in bpy.data.objects:
  if not o.name.startswith('Deposited snow / '):continue
  keys=o.data.shape_keys.key_blocks;nv=len(o.data.vertices)//2;prev=None;small=0.;maxdepth=0.
  for k in keys:
   a=np.empty((len(o.data.vertices),3),np.float32);k.data.foreach_get('co',a.ravel());dep=a[:nv,2]-a[nv:,2]
   if prev is not None:small=min(small,float((dep-prev).min()))
   prev=dep;maxdepth=max(maxdepth,float(dep.max()))
  metrics[o.name]={'minimum_depth_change_m':small,'max_depth_m':maxdepth,'stored_states':len(keys)};mins.append(small)
 a=np.empty((len(flake.data.vertices),3),np.float32);b=np.empty_like(a);flake.data.shape_keys.key_blocks[100].data.foreach_get('co',a.ravel());flake.data.shape_keys.key_blocks[101].data.foreach_get('co',b.ravel());v=(b-a)*24;ok=np.linalg.norm(v,axis=1)<4
 report={'deposition_surfaces':metrics,'minimum_depth_change_m':min(mins),'median_fall_speed_m_s':float(np.median(-v[ok,2])),'median_wind_speed_m_s':float(np.median(np.linalg.norm(v[ok,:2],axis=1))),'camera_travel_m':float((Vector((5.8,-11.9,3.55))-Vector((4.95,-10.15,3.2))).length)}
 json.dump(report,open(OUT/'physics_checks.json','w'),indent=2)
if ARGS.stage=='build':build()
elif ARGS.stage=='preview':render(True)
elif ARGS.stage=='render':render()
elif ARGS.stage=='checks':checks()
elif ARGS.stage=='package':
 bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'));bpy.ops.file.pack_all();store=bpy.data.texts.get('PIPELINE_SOURCE.py') or bpy.data.texts.new('PIPELINE_SOURCE.py');store.clear();store.write(Path(__file__).read_text());bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'),compress=True)
else:raise RuntimeError('Use __ARGUS_PYTHON__ make_scene.py for the complete pipeline.')
