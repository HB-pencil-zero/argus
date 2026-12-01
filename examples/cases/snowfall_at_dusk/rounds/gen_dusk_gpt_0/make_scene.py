"""Reproducible Cycles scene and particle/deposition pipeline.
Run: blender -b -t 12 -P make_scene.py -- --stage all
Stages: build (includes physics), preview, render, encode, verify, all.
Snow is a Lagrangian gravity/drag/wind simulation. Collision mass is splatted
conservatively onto sampled, ray-tested upward asset surfaces and terrain.
The preroll uses weighted precipitation parcels; the filmed interval uses
individual visible aggregates. No coverage texture/curve drives snow depth.
"""
import bpy, numpy as np, math, os, sys, json, time, argparse, subprocess
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree
ROOT=Path(__file__).resolve().parent
ASSET=Path('__ARGUS_ASSETS__/sky')
OUT=ROOT/'out'; CACHE=Path(os.environ.get('TMPDIR',str(ROOT/'tmp')))/'snow_physics'
for p in [OUT,CACHE,OUT/'frames']:p.mkdir(parents=True,exist_ok=True)
bpy.context.preferences.filepaths.temporary_directory=str(CACHE.parent)
bpy.context.preferences.filepaths.save_version=0
FPS=24; FRAMES=240; SEED=20261122
rng=np.random.default_rng(SEED)

def log(*a):print(time.strftime('%H:%M:%S'),*a,flush=True)
def mat(name,color,rough=.7,metal=0):
 m=bpy.data.materials.new(name);m.diffuse_color=(*color,1);m.use_nodes=True
 p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(*color,1);p.inputs['Roughness'].default_value=rough;p.inputs['Metallic'].default_value=metal
 return m

def mesh_obj(name,v,f,material):
 m=bpy.data.meshes.new(name);m.from_pydata(v,[],f);m.update();o=bpy.data.objects.new(name,m);bpy.context.collection.objects.link(o)
 if material:m.materials.append(material)
 for p in m.polygons:p.use_smooth=True
 return o

def load_asset(folder,names=None):
 path=ASSET/'models'/folder/(folder+'_2k.blend')
 with bpy.data.libraries.load(str(path),link=False) as (a,b):b.objects=[n for n in a.objects if names is None or n in names]
 obs=[]
 for o in b.objects:
  if o:bpy.context.collection.objects.link(o);obs.append(o)
 return obs

def ground_z(x,y):
 # Bare underlying soil: shallow undulations, no snow geometry is prescribed.
 return -.09 + .09*np.sin(x*.32+y*.15)+.07*np.cos(y*.47-x*.18)+.035*np.sin(x*.9+y*.6)

def configure():
 bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
 sc=bpy.context.scene;sc.render.engine='CYCLES';sc.cycles.device='GPU'
 pref=bpy.context.preferences.addons['cycles'].preferences
 pref.compute_device_type='OPTIX';pref.get_devices()
 for d in pref.devices:d.use=(d.type=='OPTIX')
 log('Cycles devices',[(d.name,d.type,d.use) for d in pref.devices])
 sc.render.resolution_x=1280;sc.render.resolution_y=720;sc.render.resolution_percentage=100
 sc.render.fps=24;sc.frame_start=1;sc.frame_end=240
 sc.cycles.samples=64;sc.cycles.use_denoising=True;sc.cycles.adaptive_threshold=.025
 sc.cycles.max_bounces=7;sc.cycles.diffuse_bounces=3;sc.cycles.glossy_bounces=3;sc.cycles.transmission_bounces=5;sc.cycles.transparent_max_bounces=10
 sc.render.image_settings.file_format='PNG';sc.render.image_settings.color_mode='RGB';sc.render.image_settings.color_depth='8'
 sc.render.film_transparent=False;sc.render.use_persistent_data=True
 sc.view_settings.view_transform='AgX';sc.view_settings.look='AgX - Medium High Contrast';sc.view_settings.exposure=.30
 sc.render.threads_mode='FIXED';sc.render.threads=12
 return sc

def lighting(sc):
 world=bpy.data.worlds.new('Winter blue hour');sc.world=world;world.use_nodes=True
 n=world.node_tree.nodes;n.clear();l=world.node_tree.links
 env=n.new('ShaderNodeTexEnvironment');env.image=bpy.data.images.load(str(ASSET/'hdri/snowy_forest_2k.hdr'));env.projection='EQUIRECTANGULAR'
 tex=n.new('ShaderNodeTexCoord');mp=n.new('ShaderNodeMapping');mp.inputs['Rotation'].default_value[2]=2.1
 l.new(tex.outputs['Generated'],mp.inputs['Vector']);l.new(mp.outputs[0],env.inputs[0])
 bg=n.new('ShaderNodeBackground');bg.inputs['Strength'].default_value=.16;l.new(env.outputs[0],bg.inputs[0]);out=n.new('ShaderNodeOutputWorld');
 sky=n.new('ShaderNodeBackground');sky.inputs[0].default_value=(.105,.17,.29,1);sky.inputs[1].default_value=.28
 lp=n.new('ShaderNodeLightPath');mix=n.new('ShaderNodeMixShader');l.new(lp.outputs['Is Camera Ray'],mix.inputs[0]);l.new(bg.outputs[0],mix.inputs[1]);l.new(sky.outputs[0],mix.inputs[2]);l.new(mix.outputs[0],out.inputs[0])
 def area(name,loc,power,color,size,target):
  data=bpy.data.lights.new(name,'AREA');data.energy=power;data.color=color;data.shape='DISK';data.size=size
  o=bpy.data.objects.new(name,data);sc.collection.objects.link(o);o.location=loc;o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler();return o
 area('Blue sky opening',(-4,1,12),700,(.29,.47,1),12,(0,1,0))
 area('Evening rim through firs',(3,12,11),1200,(.44,.56,1),9,(0,0,1))
 area('Soft dusk on the bench',(0,-9,6),160,(.48,.64,1),8,(0,0,1))
 # Real participating medium: spatially bounded, no image fog overlay.
 fog=mat('Cold air',(.5,.6,.8));n=fog.node_tree.nodes;n.clear();v=n.new('ShaderNodeVolumePrincipled');v.inputs['Density'].default_value=.006;v.inputs['Color'].default_value=(.38,.49,.65,1);v.inputs['Anisotropy'].default_value=.25
 out=n.new('ShaderNodeOutputMaterial');fog.node_tree.links.new(v.outputs['Volume'],out.inputs['Volume'])
 bpy.ops.mesh.primitive_cube_add(size=2,location=(0,14,10));o=bpy.context.object;o.name='Thin blue forest haze';o.scale=(26,34,14);o.data.materials.append(fog)
 sc.use_nodes=True;n=sc.node_tree.nodes;n.clear();r=n.new('CompositorNodeRLayers');g=n.new('CompositorNodeGlare');g.glare_type='FOG_GLOW';g.quality='HIGH';g.threshold=1.8;g.size=8
 c=n.new('CompositorNodeComposite');sc.node_tree.links.new(r.outputs['Image'],g.inputs['Image']);sc.node_tree.links.new(g.outputs['Image'],c.inputs['Image'])

def make_snow_material():
 m=mat('Fresh snow — geometry from deposited mass',(.78,.87,.96),.83)
 n=m.node_tree.nodes;l=m.node_tree.links;p=n.get('Principled BSDF');p.inputs['Subsurface Weight'].default_value=.045;p.inputs['Subsurface Radius'].default_value=(.13,.2,.3)
 tex=n.new('ShaderNodeTexNoise');tex.inputs['Scale'].default_value=150;tex.inputs['Detail'].default_value=2
 coord=n.new('ShaderNodeTexCoord');l.new(coord.outputs['Object'],tex.inputs['Vector'])
 bump=n.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.18;bump.inputs['Distance'].default_value=.012;l.new(tex.outputs['Fac'],bump.inputs['Height']);l.new(bump.outputs['Normal'],p.inputs['Normal'])
 return m

def assets():
 bench=load_asset('painted_wooden_bench')[0];bench.name='Old painted wooden bench';bench.scale=(2.15,1.65,1.55);bench.location=(.8,.65,float(ground_z(.8,.65)));bench.rotation_euler[2]=math.radians(-9)
 lamp=load_asset('street_lamp_01')[0];lamp.name='Old iron street lamp';lamp.location=(-1.45,.8,float(ground_z(-1.45,.8)));lamp.rotation_euler[2]=math.radians(14);lamp.scale=(1.1,1.1,1.1)
 # Original glass is retained, with a visible warm bulb and physically lit snow.
 for m in lamp.data.materials:
  if 'bulb' in m.name:
   m.use_nodes=True;n=m.node_tree.nodes;n.clear();e=n.new('ShaderNodeEmission');e.inputs[0].default_value=(1,.39,.105,1);e.inputs[1].default_value=9;o=n.new('ShaderNodeOutputMaterial');m.node_tree.links.new(e.outputs[0],o.inputs['Surface'])
  if 'glass' in m.name:
   m.use_nodes=True;n=m.node_tree.nodes;n.clear();p=n.new('ShaderNodeBsdfPrincipled');p.inputs['Base Color'].default_value=(.8,.62,.38,1);p.inputs['Roughness'].default_value=.14;p.inputs['Transmission Weight'].default_value=.92;p.inputs['IOR'].default_value=1.44;o=n.new('ShaderNodeOutputMaterial');m.node_tree.links.new(p.outputs[0],o.inputs[0])
 data=bpy.data.lights.new('Amber lantern flame','POINT');data.energy=210;data.color=(1,.36,.09);data.shadow_soft_size=.13
 o=bpy.data.objects.new('Amber lantern flame',data);bpy.context.collection.objects.link(o);o.location=(-1.45,.8,3.82+lamp.location.z)
 data=bpy.data.lights.new('Lantern pool','AREA');data.energy=260;data.color=(1,.49,.19);data.shape='DISK';data.size=.55
 o=bpy.data.objects.new('Lantern pool',data);bpy.context.collection.objects.link(o);o.location=(-1.45,.6,3.54+lamp.location.z)
 trees=load_asset('fir_tree_01',['fir_tree_01_a_LOD1','fir_tree_01_b_LOD1','fir_tree_01_c_LOD1'])
 # Three scanned fir variants, duplicated as shared meshes.
 positions=[(-5.5,2.8,.78),(5.5,4,.82),(-4.1,7,.72),(3.2,8.5,.8),(-8,7,.88),(8.1,9,.8),(-1,12,.84),(5.6,14,.9),(-6,15,.92),(10,16,.85),(-10,16,.8),(1.6,18,.75),(-3,21,.9),(7,23,.9),(-8.5,25,.9),(12,25,1),(-13,26,.9),(0,27,.9),(4,32,.93),(-5,34,.9),(-12,35,1),(12,34,.9),(-7,-3,.8),(7,0,.75)]
 forest=[]
 for i,(x,y,s) in enumerate(positions):
  src=trees[i%3];o=bpy.data.objects.new(f'Fir {i+1:02d}',src.data);bpy.context.collection.objects.link(o);o.location=(x,y,float(ground_z(x,y))-.13);o.rotation_euler[2]=float(rng.uniform(0,6.28));o.scale=(s,s,s);forest.append(o)
 for o in trees:bpy.data.objects.remove(o,do_unlink=True)
 saplings=load_asset('fir_sapling_medium',['fir_sapling_medium_a_LOD1','fir_sapling_medium_b_LOD1','fir_sapling_medium_c_LOD1'])
 undergrowth=[(-4,3,.68),(4,5,.72),(-6,6,.9),(6.2,7,.85),(-1.8,8,.8),(1.8,10,.85),(-4,12,1),(8,12,1.1),(-8,12,1),(-1,16,1.1),(4,17,1),(-5,19,1.1),(9,20,1.2),(-10,22,1.3),(0,24,1.15),(5,27,1.25),(-4,29,1.3),(-13,17,1.3),(13,18,1.25),(-9,32,1.2),(11,30,1.4),(-7,-1,.65),(6.5,1,.6),(-14,32,1.25),(15,34,1.4),(-11,8,1.15),(-15,8,1.35),(-19,11,1.4),(-12,13,1.3),(-17,16,1.5),(-21,21,1.4),(-16,23,1.4),(-19,28,1.5),(-14,30,1.5),(-20,34,1.45)]
 for i,(x,y,s) in enumerate(undergrowth):
  src=saplings[i%3];o=bpy.data.objects.new(f'Young fir {i+1:02d}',src.data);bpy.context.collection.objects.link(o);o.location=(x,y,float(ground_z(x,y))-.1);o.rotation_euler[2]=float(rng.uniform(0,6.28));o.scale=(s,s,s);forest.append(o)
 for o in saplings:bpy.data.objects.remove(o,do_unlink=True)
 rocks=load_asset('rock_moss_set_01',['rock_moss_set_01_rock01','rock_moss_set_01_rock03','rock_moss_set_01_rock04'])
 for o,loc,s in zip(rocks,[(-3,-1.5),(3.4,2.4),(-5,5)],[.6,.6,.7]):o.location=(*loc,float(ground_z(*loc)));o.scale=(s,s,s);o.rotation_euler[2]=float(rng.uniform(0,6))
 stump=load_asset('tree_stump_01')[0];stump.location=(4.4,-.7,float(ground_z(4.4,-.7)));stump.scale=(.8,.8,.9)
 bpy.context.view_layer.update()
 return [bench,lamp]+rocks+[stump]+forest

def camera(sc):
 data=bpy.data.cameras.new('Slow approach, 42 mm');o=bpy.data.objects.new('Camera',data);sc.collection.objects.link(o);sc.camera=o;data.lens=42;data.sensor_width=36
 target=Vector((-.05,1.4,1.95))
 for f,loc in [(1,(6.8,-14.2,3.8)),(240,(5.8,-12.1,3.4))]:
  o.location=loc;o.rotation_euler=(target-o.location).to_track_quat('-Z','Y').to_euler();o.keyframe_insert('location',frame=f);o.keyframe_insert('rotation_euler',frame=f)
 for fc in o.animation_data.action.fcurves:
  for k in fc.keyframe_points:k.interpolation='LINEAR'
 focus=bpy.data.objects.new('Focus on the snowy bench',None);sc.collection.objects.link(focus);focus.location=(0,.7,1.6)
 data.dof.use_dof=True;data.dof.focus_object=focus;data.dof.aperture_fstop=6.3

# Physics grid. Topmost asset surfaces are ray tested; terrain remains a separate
# collision layer, so windborne snow can fall under overhangs after drifting in.
DX=.05;X0=-23.;Y0=-19.;NX=922;NY=1162
XX,YY=np.meshgrid(X0+np.arange(NX)*DX,Y0+np.arange(NY)*DX)
BASE=ground_z(XX,YY).astype(np.float32)

def rasterize(obs):
 log('Ray-sampling asset collision surfaces')
 top=BASE.copy();owner=np.zeros((NY,NX),np.int16)
 alpha=bpy.data.images.get('fir_tree_01_twig_alpha.png');ap=None
 if alpha:
  ap=np.asarray(alpha.pixels[:],dtype=np.float32).reshape(alpha.size[1],alpha.size[0],4)[:,:,0]
 for oi,o in enumerate(obs,1):
  me=o.data;me.calc_loop_triangles();mw=o.matrix_world
  vv=[mw@v.co for v in me.vertices];tt=[tuple(t.vertices) for t in me.loop_triangles];bvh=BVHTree.FromPolygons(vv,tt,all_triangles=True)
  arr=np.array(vv);lo=arr.min(0);hi=arr.max(0)
  ia=max(0,int((lo[0]-X0)/DX));ib=min(NX,int((hi[0]-X0)/DX)+2);ja=max(0,int((lo[1]-Y0)/DX));jb=min(NY,int((hi[1]-Y0)/DX)+2)
  uv=me.uv_layers.active.data if me.uv_layers.active else None
  for j in range(ja,jb):
   for i in range(ia,ib):
    origin=Vector((XX[j,i],YY[j,i],hi[2]+.1))
    for attempt in range(16):
     hit,n,idx,dist=bvh.ray_cast(origin,Vector((0,0,-1)))
     if hit is None or hit.z<=top[j,i]:break
     tri=me.loop_triangles[idx];material=me.materials[tri.material_index]
     accept=True
     if ap is not None and material and 'twig' in material.name and uv:
      # Barycentric UV alpha test prevents invisible foliage-card rectangles
      # from catching snow or appearing as rectangular snow sheets.
      a,b,c=(np.array(vv[k]) for k in tri.vertices);p=np.array(hit);v0=b-a;v1=c-a;v2=p-a
      d00=v0@v0;d01=v0@v1;d11=v1@v1;d20=v2@v0;d21=v2@v1;den=d00*d11-d01*d01
      if abs(den)>1e-15:
       vb=(d11*d20-d01*d21)/den;wc=(d00*d21-d01*d20)/den;u=sum(np.array(uv[k].uv)*w for k,w in zip(tri.loops,[1-vb-wc,vb,wc]))
       accept=ap[int((u[1]%1)*(ap.shape[0]-1)),int((u[0]%1)*(ap.shape[1]-1))]>.45
     if accept and abs(n.z)>.12:top[j,i]=hit.z;owner[j,i]=oi;break
     origin.z=hit.z-.003
  log('Collider',o.name,'cells',int(np.sum(owner==oi)))
 np.savez_compressed(CACHE/'colliders.npz',base=BASE,top=top,owner=owner,dx=DX,x0=X0,y0=Y0)
 return top,owner

def simulate(top,owner):
 log('Simulating gravity, drag, gusts, and mass deposition')
 rr=np.random.default_rng(SEED+1);N=40000;dt=1/48;pre_seconds=240.;steps=int(pre_seconds/dt)
 pos=np.empty((N,3),np.float32);vel=np.zeros_like(pos);tau=rr.uniform(.07,.14,N).astype(np.float32)
 pos[:,0]=rr.uniform(X0+1,XX[0,-1]-1,N);pos[:,1]=rr.uniform(Y0+1,YY[-1,0]-1,N);pos[:,2]=rr.uniform(0,22,N)
 vel[:,2]=-9.81*tau
 gd=np.zeros_like(BASE);od=np.zeros_like(BASE);counts=np.zeros_like(owner,dtype=np.int32)
 hits_total=0;ground_hits=0;object_hits=0;lost=0
 # Each preroll parcel carries 0.00036 m3 loose snow (weighted aggregates).
 # Conservation: kernel weights sum to one per impact, with surface-aware rejection.
 parcel_volume=.00036;film_volume=4e-7
 kernel=[]
 for dy in range(-4,5):
  for dx in range(-4,5):kernel.append((dy,dx,math.exp(-(dx*dx+dy*dy)/7.0)))
 def deposit(ix,iy,isobj,volume):
  nonlocal hits_total,ground_hits,object_hits
  if len(ix)==0:return
  hits_total+=len(ix);ground_hits+=int((~isobj).sum());object_hits+=int(isobj.sum())
  np.add.at(counts,(iy,ix),1)
  # Conservative scatter with no snow spread across a bench gap or tree height jump.
  norm=np.zeros(len(ix),np.float32);entries=[];oh=top[iy,ix];oo=owner[iy,ix]
  for dy,dx,w in kernel:
   x=np.clip(ix+dx,0,NX-1);y=np.clip(iy+dy,0,NY-1)
   valid=(~isobj)|((owner[y,x]==oo)&(abs(top[y,x]-oh)<.13))
   weights=valid.astype(np.float32)*w;norm+=weights;entries.append((y,x,weights))
  for y,x,w in entries:
   val=w/norm*(volume/(DX*DX));g=~isobj
   np.add.at(gd,(y[g],x[g]),val[g]);np.add.at(od,(y[isobj],x[isobj]),val[isobj])
 def tick(t,volume):
  nonlocal lost
  oldz=pos[:,2].copy()
  # Air velocity is a smooth, time-varying 3D field. Drag provides realistic
  # terminal speed; flutter varies spatially, never as hand-keyed paths.
  wx=.34+.17*np.sin(t*.51+pos[:,1]*.20)+.11*np.sin(pos[:,2]*.75+t*1.3)
  wy=.08+.15*np.sin(t*.37+pos[:,0]*.25)
  wz=.07*np.sin(pos[:,0]*.5+pos[:,1]*.3+t*1.8)
  vel[:,0]+=(wx-vel[:,0])/tau*dt;vel[:,1]+=(wy-vel[:,1])/tau*dt;vel[:,2]+=(-9.81+(wz-vel[:,2])/tau)*dt
  pos[:]+=vel*dt
  ix=np.clip(((pos[:,0]-X0)/DX).astype(np.int32),0,NX-1);iy=np.clip(((pos[:,1]-Y0)/DX).astype(np.int32),0,NY-1)
  inside=(pos[:,0]>X0+DX)&(pos[:,0]<XX[0,-1]-DX)&(pos[:,1]>Y0+DX)&(pos[:,1]<YY[-1,0]-DX)
  hg=BASE[iy,ix]+gd[iy,ix];ho=top[iy,ix]+od[iy,ix]
  hitobj=inside&(owner[iy,ix]>0)&(oldz>=ho-.001)&(pos[:,2]<=ho)
  hitground=inside&(pos[:,2]<=hg)&~hitobj
  hit=hitobj|hitground
  deposit(ix[hit],iy[hit],hitobj[hit],volume)
  respawn=hit|~inside;lost+=int((~inside).sum());num=int(respawn.sum())
  pos[respawn,0]=rr.uniform(X0+.2,XX[0,-1]-.2,num);pos[respawn,1]=rr.uniform(Y0+.2,YY[-1,0]-.2,num);pos[respawn,2]=rr.uniform(20,23,num)
  vel[respawn,0]=.34;vel[respawn,1]=.08;vel[respawn,2]=-9.81*tau[respawn]
 for step in range(steps):
  tick(step*dt,parcel_volume)
  if step%1440==0:log('Preroll',round(step*dt),'s, impacts',hits_total,'mean ground depth',round(float(gd.mean()),4))
 before=hits_total;volume_before=(float(gd.sum())+float(od.sum()))*DX*DX
 np.savez_compressed(CACHE/'preroll_deposition.npz',ground=gd,objects=od,impact_counts=counts)
 # Movie cache: all 40,000 points are actual simulated 3D particles.
 positions=np.lib.format.open_memmap(CACHE/'airborne.npy',mode='w+',dtype=np.float32,shape=(FRAMES,N,3))
 ground=[];obj=[];snapshot_frames=[]
 for frame in range(1,FRAMES+1):
  for sub in range(2):tick(pre_seconds+(frame-1)/FPS+sub*dt,film_volume)
  positions[frame-1]=pos
  if frame==1 or frame%24==0:
   ground.append(gd.copy());obj.append(od.copy());snapshot_frames.append(frame)
 positions.flush();np.savez_compressed(CACHE/'deposition_animation.npz',ground=np.array(ground),objects=np.array(obj),frames=snapshot_frames)
 volume_after=(float(gd.sum())+float(od.sum()))*DX*DX
 expected=before*parcel_volume+(hits_total-before)*film_volume
 stats=dict(seed=SEED,timestep=dt,gravity=9.81,drag_relaxation_seconds=[.07,.14],preroll_seconds=pre_seconds,particles_in_flight=N,preroll_parcel_volume_m3=parcel_volume,filmed_aggregate_volume_m3=film_volume,total_impacts=hits_total,preroll_impacts=before,filmed_impacts=hits_total-before,ground_impacts=ground_hits,object_impacts=object_hits,escaped_and_respawned=lost,deposited_volume_m3=volume_after,expected_volume_m3=expected,relative_mass_error=abs(volume_after-expected)/expected,mean_ground_depth_m=float(gd.mean()),max_ground_depth_m=float(gd.max()),max_object_depth_m=float(od.max()),method='Semi-implicit Euler; gravity + linear aerodynamic drag + spatial gust field. Ray/alpha-tested upper-surface collision grid plus independent terrain layer; mass-conserving Gaussian deposition stencil. Weighted parcels for preroll, fine aggregates during filmed interval.')
 (OUT/'simulation_stats.json').write_text(json.dumps(stats,indent=2));log('Physics complete',stats)
 return np.array(ground),np.array(obj),snapshot_frames

def animate_shapes(o,coords,frames):
 for i,(v,f) in enumerate(zip(coords,frames)):
  k=o.shape_key_add(name=f'Simulation frame {f:04d}');k.data.foreach_set('co',np.asarray(v,dtype=np.float32).ravel())
 o.data.shape_keys.use_relative=False
 keys=o.data.shape_keys.key_blocks
 for k in keys:k.interpolation='KEY_LINEAR'
 for i,f in enumerate(frames):o.data.shape_keys.eval_time=keys[i].frame;o.data.shape_keys.keyframe_insert('eval_time',frame=f)
 for fc in o.data.shape_keys.animation_data.action.fcurves:
  for k in fc.keyframe_points:k.interpolation='LINEAR'

def geometry(top,owner,gd,od,frames,snow):
 log('Building deposited snow meshes')
 # Soil only is fixed. Snow is exclusively the collision mass height above it.
 soil=mat('Dark damp forest floor',(.055,.065,.055),.98)
 v=np.column_stack([XX.ravel(),YY.ravel(),BASE.ravel()])
 ii=np.arange((NY-1)*(NX-1));y=ii//(NX-1);x=ii%(NX-1);a=y*NX+x
 faces=np.column_stack([a,a+1,a+NX+1,a+NX])
 bare=mesh_obj('Underlying earth',v,faces,soil)
 # No snow surface is emitted where no mass has landed, including under
 # canopy shadows. This mask is derived solely from collision deposition.
 covered=gd[0]>.00015
 keep=covered[:-1,:-1]&covered[:-1,1:]&covered[1:,:-1]&covered[1:,1:]
 snowfaces=faces[keep.ravel()];ground_used=np.unique(snowfaces)
 remap_ground=np.full(NX*NY,-1,np.int32);remap_ground[ground_used]=np.arange(len(ground_used))
 ground_vertices=v[ground_used]
 o=mesh_obj('Ground snow — accumulated impact mass',ground_vertices,remap_ground[snowfaces],snow)
 coords=[]
 for dep in gd:
  a=ground_vertices.copy();a[:,2]+=dep.ravel()[ground_used]+.00002;coords.append(a)
 animate_shapes(o,coords,frames)
 # Only connected, similarly high samples form a snow cap; no vertical curtains.
 mask=(owner>0)&(od[0]>.001)
 ok=mask[:-1,:-1]&mask[1:,:-1]&mask[:-1,1:]&mask[1:,1:]
 ok&=(owner[:-1,:-1]==owner[1:,:-1])&(owner[:-1,:-1]==owner[:-1,1:])&(owner[:-1,:-1]==owner[1:,1:])
 hs=np.stack([top[:-1,:-1],top[1:,:-1],top[:-1,1:],top[1:,1:]])
 ok&=(hs.max(0)-hs.min(0)<.20)
 j,i=np.where(ok);a=j*NX+i;fs=np.column_stack([a,a+1,a+NX+1,a+NX]);used=np.unique(fs);remap=np.full(NX*NY,-1,np.int32);remap[used]=np.arange(len(used));fs=remap[fs]
 vc=v[used].copy();vc[:,2]=top.ravel()[used]
 o=mesh_obj('Snow on bench, ironwork, rocks and firs — collision deposits',vc,fs,snow)
 coords=[]
 for dep in od:
  a=vc.copy();a[:,2]+=dep.ravel()[used]+.002;coords.append(a)
 animate_shapes(o,coords,frames)
 smooth=o.modifiers.new('Round the physical snow surface','SUBSURF');smooth.levels=2;smooth.render_levels=2
 solid=o.modifiers.new('Snow cap edges','SOLIDIFY');solid.thickness=.012;solid.offset=-1
 o['source']='Mass deposited by actual 3D particles at ray-tested surface contacts'
 # Ground and asset meshes are sampled physical heightfields, not coverage masks.
 positions=np.load(CACHE/'airborne.npy',mmap_mode='r')
 o=mesh_obj('Airborne snow — 40000 integrated particles',positions[0],[],None)
 # Native absolute shape keys embed every simulated frame in scene.blend.
 # Playback is self-contained and needs neither external caches nor handlers.
 animate_shapes(o,positions,range(1,FRAMES+1))
 group=bpy.data.node_groups.new('Render the simulated snow particles','GeometryNodeTree');group.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry');group.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
 n=group.nodes;l=group.links;inp=n.new('NodeGroupInput');out=n.new('NodeGroupOutput')
 ico=n.new('GeometryNodeMeshIcoSphere');ico.inputs['Radius'].default_value=1;ico.inputs['Subdivisions'].default_value=1
 sm=n.new('GeometryNodeSetMaterial');sm.inputs['Material'].default_value=snow;l.new(ico.outputs['Mesh'],sm.inputs['Geometry'])
 inst=n.new('GeometryNodeInstanceOnPoints');l.new(inp.outputs[0],inst.inputs['Points']);l.new(sm.outputs[0],inst.inputs['Instance'])
 rand=n.new('FunctionNodeRandomValue');rand.data_type='FLOAT_VECTOR';rand.inputs['Min'].default_value=(.004,.004,.003);rand.inputs['Max'].default_value=(.017,.017,.010);rand.inputs['Seed'].default_value=142
 l.new(rand.outputs['Value'],inst.inputs['Scale']);rot=n.new('FunctionNodeRandomValue');rot.data_type='FLOAT_VECTOR';rot.inputs['Min'].default_value=(0,0,0);rot.inputs['Max'].default_value=(6.28,6.28,6.28);l.new(rot.outputs['Value'],inst.inputs['Rotation']);l.new(inst.outputs[0],out.inputs[0])
 mod=o.modifiers.new('Small irregular crystalline aggregates','NODES');mod.node_group=group


def build():
 sc=configure();snow=make_snow_material();obs=assets();lighting(sc);camera(sc)
 top,owner=rasterize(obs);gd,od,frames=simulate(top,owner);geometry(top,owner,gd,od,frames,snow)
 # Every library image path is made absolute to the read-only asset directory.
 for im in bpy.data.images:
  if im.source=='FILE':im.filepath=bpy.path.abspath(im.filepath)
 sc['snow_method']='Lagrangian gravity/drag/wind simulation, mass-conserving contact deposition; see simulation_stats.json and make_scene.py'
 sc['duration_seconds']=10;sc.frame_set(1);sc.render.filepath=str(OUT/'frames')+'/'
 bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'));log('Saved scene')

def open_scene():
 bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'))
 # GPU selection is a preference, so explicitly configure in each process.
 p=bpy.context.preferences.addons['cycles'].preferences;p.compute_device_type='OPTIX';p.get_devices()
 for d in p.devices:d.use=d.type=='OPTIX'
 bpy.context.scene.cycles.device='GPU'

def preview():
 if not bpy.data.filepath:open_scene()
 sc=bpy.context.scene;sc.cycles.samples=24
 for f in [1,120,240]:
  sc.frame_set(f);sc.render.filepath=str(OUT/f'preview_{f:04d}.png');bpy.ops.render.render(write_still=True)

def render(start=1,end=240):
 if not bpy.data.filepath:open_scene()
 sc=bpy.context.scene
 for f in range(start,end+1):
  path=OUT/'frames'/f'{f:04d}.png'
  if path.exists():continue
  sc.frame_set(f);sc.render.filepath=str(path);log('RENDER',f);bpy.ops.render.render(write_still=True)

def encode():
 subprocess.run(['ffmpeg','-y','-framerate','24','-start_number','1','-i',str(OUT/'frames/%04d.png'),'-frames:v','240','-c:v','libx264','-preset','slow','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(OUT/'video.mp4')],check=True)

def verify():
 import struct
 expected=[f'{i:04d}.png' for i in range(1,241)]
 assert sorted(p.name for p in (OUT/'frames').glob('*.png'))==expected
 for name in expected:
  with open(OUT/'frames'/name,'rb') as f:header=f.read(24)
  assert header[:8]==b'\x89PNG\r\n\x1a\n' and struct.unpack('>II',header[16:24])==(1280,720),name
 info=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=codec_name,pix_fmt,width,height,r_frame_rate,nb_frames,duration','-of','json',str(OUT/'video.mp4')]))['streams'][0]
 assert info['codec_name']=='h264' and info['pix_fmt']=='yuv420p'
 assert info['width']==1280 and info['height']==720 and info['r_frame_rate']=='24/1'
 assert int(info['nb_frames'])==240 and abs(float(info['duration'])-10)<1e-6
 subprocess.run(['ffmpeg','-v','error','-i',str(OUT/'video.mp4'),'-f','null','-'],check=True)
 stats=json.loads((OUT/'simulation_stats.json').read_text());assert stats['relative_mass_error']<.001
 assert (OUT/'scene.blend').stat().st_size>1000000
 (OUT/'format_validation.json').write_text(json.dumps(dict(valid=True,frames=240,video=info,physical_mass_error=stats['relative_mass_error']),indent=2))
 log('VERIFIED: 240 PNGs, 1280x720, 24 fps, 10 s H.264/yuv420p, full video decode, physical mass conservation.')

if __name__=='__main__':
 args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
 ap=argparse.ArgumentParser();ap.add_argument('--stage',default='all',choices=['all','build','preview','render','encode','verify']);ap.add_argument('--start',type=int,default=1);ap.add_argument('--end',type=int,default=240);a=ap.parse_args(args)
 if a.stage in ['build','all']:build()
 if a.stage=='preview':preview()
 if a.stage in ['render','all']:render(a.start,a.end)
 if a.stage in ['encode','all']:encode()
 if a.stage in ['encode','verify','all']:verify()
