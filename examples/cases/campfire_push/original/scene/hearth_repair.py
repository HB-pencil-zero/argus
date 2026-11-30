"""Surgical scan-derived stone and fractured-fuel replacement; metric geometry."""
import bpy,bmesh,math,random,json,sys
from pathlib import Path
from mathutils import Vector
R=Path(__file__).resolve().parent;O=R/'out';A=Path('@ARGUS_ASSETS@/sky')
def patch():
 bpy.ops.wm.open_mainfile(filepath=str(O/'forest_set.blend'),load_ui=False);s=bpy.context.scene;s.frame_set(61);rng=random.Random(217)
 hero=bpy.data.collections.new('F4 Scan hearth replacement');s.collection.children.link(hero)
 rollback=bpy.data.collections.new('ROLLBACK original hearth and foreground root');s.collection.children.link(rollback);rollback.hide_render=True;rollback.hide_viewport=True
 def retain(o):
  for c in list(o.users_collection):c.objects.unlink(o)
  rollback.objects.link(o)
 def mesh(name,vs,fs,mats=[]):
  me=bpy.data.meshes.new(name);me.from_pydata(vs,[],fs);me.update();ob=bpy.data.objects.new(name,me);hero.objects.link(ob)
  for m in mats:me.materials.append(m)
  return ob
 def mat(name,color,rough):
  m=bpy.data.materials.new(name);m.use_nodes=True;p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(*color,1);p.inputs['Roughness'].default_value=rough;return m
 # Keep every protected object and its animation byte-identical in the authored set.
 oldstones=sorted([o for o in s.objects if o.name.startswith('Fire ring moss stone')],key=lambda o:o.name)
 olds=sorted([o for o in s.objects if o.name.startswith('Fractured charred pine log')],key=lambda o:o.name)
 path=next((A/'models/rock_moss_set_01').glob('*.blend'))
 with bpy.data.libraries.load(str(path),link=False) as (src,dst):dst.objects=sorted(src.objects)
 scans=dst.objects;stone_report=[];new=[]
 # Preserve real scan topology and UVs. Sculpt away planar quarried-looking extremes,
 # retaining asymmetry and high frequency surface detail rather than subdividing.
 for k,src in enumerate(scans):
  me=src.data.copy();coords=[v.co.copy() for v in me.vertices];lo=Vector([min(v[j] for v in coords) for j in range(3)]);hi=Vector([max(v[j] for v in coords) for j in range(3)]);center=(lo+hi)*.5;extent=(hi-lo)*.5
  for v in me.vertices:
   q=Vector([(v.co[j]-center[j])/extent[j] for j in range(3)]);r=q.length
   if r>0:
    # Rounded fieldstone contour, with retained scan chips and uneven lobes.
    q*=.48+.52/r
   for j in range(3):v.co[j]=q[j]*extent[j]
  src.data=me
 for i,old in enumerate(oldstones):
  src=scans[[3,0,5,2,4,1,5,3,0,4,2,1,3,5,0][i]]
  ob=bpy.data.objects.new('Hearth weathered scan stone %02d'%i,src.data);hero.objects.link(ob)
  ob.rotation_euler=(math.radians(rng.uniform(8,25))*(-1 if i%2 else 1),math.radians(rng.uniform(-20,20)),rng.uniform(0,math.tau))
  # True widths .26-.40m; natural scan proportions, subtle unequal scaling.
  width=rng.uniform(.29,.39);factor=width/max(src.dimensions.x,src.dimensions.y)
  ob.scale=(factor*rng.uniform(.94,1.06),factor, factor*rng.uniform(1.1,1.45));ob.location=old.location.copy();bpy.context.view_layer.update()
  pts=[ob.matrix_world@v.co for v in ob.data.vertices];low=min(v.z for v in pts);high=max(v.z for v in pts)
  terrain=.045*math.sin(ob.location.x*.6)*math.cos(ob.location.y*.45)+.045*math.sin(ob.location.y*.18+ob.location.x*.3)
  bury=rng.uniform(.18,.28);ob.location.z+=terrain-low-bury*(high-low)
  for p in ob.data.polygons:p.use_smooth=True
  ob['scan_source']=src.name;ob['buried_fraction']=bury;ob['sculpt']='52 percent radial erosion of scan planar extremes; original UV and topology retained'
  stone_report.append({'name':ob.name,'source':src.name,'width_m':width,'buried_fraction':bury,'tilt_degrees':[math.degrees(v) for v in ob.rotation_euler[:2]]});new.append(ob);retain(old)
 # Correct scan PBR links while retaining authored UVs.
 for m in set(m for o in new for m in o.data.materials if m):
  n=m.node_tree.nodes;l=m.node_tree.links;p=next((x for x in n if x.type=='BSDF_PRINCIPLED'),None)
  if not p:continue
  for t in [x for x in n if x.type=='TEX_IMAGE' and x.image]:
   path=t.image.filepath
   if 'assets_scenes/sky/' in path:t.image.filepath=str(A/path.split('assets_scenes/sky/',1)[1])
   name=t.image.name.lower()
   if 'diff' in name:l.new(t.outputs['Color'],p.inputs['Base Color'])
   elif 'rough' in name:t.image.colorspace_settings.name='Non-Color';l.new(t.outputs['Color'],p.inputs['Roughness'])
   elif 'nor' in name:
    t.image.colorspace_settings.name='Non-Color';nm=n.new('ShaderNodeNormalMap');nm.inputs['Strength'].default_value=.65;l.new(t.outputs['Color'],nm.inputs['Color']);l.new(nm.outputs[0],p.inputs['Normal'])
 char=mat('F4 matte fractured charcoal outer plates',(.015,.011,.008),.87);n=char.node_tree.nodes;l=char.node_tree.links;p=n.get('Principled BSDF')
 tc=n.new('ShaderNodeTexCoord');mul=n.new('ShaderNodeVectorMath');mul.operation='MULTIPLY';mul.inputs[1].default_value=(3,22,22);l.new(tc.outputs['Object'],mul.inputs[0]);noise=n.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=9;noise.inputs['Detail'].default_value=4;l.new(mul.outputs[0],noise.inputs[0]);r=n.new('ShaderNodeValToRGB');r.color_ramp.elements[0].color=(.006,.005,.004,1);r.color_ramp.elements[1].color=(.065,.049,.035,1);l.new(noise.outputs['Fac'],r.inputs[0]);l.new(r.outputs[0],p.inputs['Base Color']);b=n.new('ShaderNodeBump');b.inputs['Strength'].default_value=.55;b.inputs['Distance'].default_value=.003;l.new(noise.outputs['Fac'],b.inputs['Height']);l.new(b.outputs[0],p.inputs['Normal'])
 end=mat('F4 splintered dark endgrain',(.032,.019,.010),.94)
 n=end.node_tree.nodes;l=end.node_tree.links;p=n.get('Principled BSDF');tc=n.new('ShaderNodeTexNoise');tc.inputs['Scale'].default_value=82;tc.inputs['Detail'].default_value=3;b=n.new('ShaderNodeBump');b.inputs['Distance'].default_value=.002;b.inputs['Strength'].default_value=.6;l.new(tc.outputs['Fac'],b.inputs['Height']);l.new(b.outputs[0],p.inputs['Normal'])
 recess=mat('F4 recessed ember fissures 1000K',(.009,.004,.002),.9);n=recess.node_tree.nodes;l=recess.node_tree.links;p=n.get('Principled BSDF');bb=n.new('ShaderNodeBlackbody');bb.inputs[0].default_value=1000;l.new(bb.outputs[0],p.inputs['Emission Color']);p.inputs['Emission Strength'].default_value=.65
 dark=mat('F4 broken wedge shadow walls',(.005,.004,.003),.95)
 log_report=[]
 arrangements=[(-.15,-.23,.115,-.91,-.04,.83,.10),(.13,.20,.155,-2.07,.08,.81,.095),(.04,.015,.285,.32,-.23,.85,.086),(-.29,.03,.115,1.33,.025,.62,.079)]
 for i,(x,y,z,az,tilt,length,rad) in enumerate(arrangements):
  N=20;K=12;vs=[];fs=[];mi=[];angles=[math.tau*k/N+rng.uniform(-.045,.045) for k in range(N)];radius=[rng.uniform(.80,1.18) for k in range(N)];cuts={(3+i*3)%N,(11+i*2)%N}
  for j in range(K):
   t=j/(K-1);ax=(t-.5)*length
   for k,a in enumerate(angles):
    rr=rad*radius[k]*(1-.16*t+.07*math.sin(j*1.9+k*.8));notch=.025 if k in cuts else 0;rr-=notch
    jag=rng.uniform(-.028,.028) if j in (0,K-1) else rng.uniform(-.008,.008)
    vs.append((ax+jag,rr*math.cos(a)+.012*math.sin(t*4+i),rr*math.sin(a)+.009*math.sin(t*7+i)))
  for j in range(K-1):
   for k in range(N):fs.append((j*N+k,j*N+(k+1)%N,(j+1)*N+(k+1)%N,(j+1)*N+k));mi.append(3 if k in cuts else 0)
  for j in [0,K-1]:
   center=len(vs);vs.append(((j/(K-1)-.5)*length+(.019 if j==0 else -.019),.003,-.008))
   for k in range(N):
    fs.append((center,j*N+(k+1)%N,j*N+k) if j==0 else (center,j*N+k,j*N+(k+1)%N));mi.append(3 if k in cuts or (k+1)%N in cuts else 1)
  ob=mesh('Hearth broken char timber %02d'%i,vs,fs,[char,end,recess,dark]);ob.location=(x,y,z);ob.rotation_euler=(rng.uniform(-.25,.25),tilt,az)
  for p,idx in zip(ob.data.polygons,mi):p.material_index=idx;p.use_smooth=False
  bevel=ob.modifiers.new('Fractured plate micro edges','BEVEL');bevel.width=.0015;bevel.segments=2
  # Recessed narrow strips are real faces set 4 mm inside adjacent char surface.
  cvs=[];cfs=[]
  for k in [1,6,9,14,18]:
   for j in range(2,K-3):
    if rng.random()<.3:continue
    a=Vector(vs[j*N+k]);b=Vector(vs[(j+1)*N+k]);a.yz if False else None
    for q in (a,b):
     rr=math.hypot(q.y,q.z);q.y*=1-.004/rr;q.z*=1-.004/rr
    tangent=Vector((0,-math.sin(angles[k]),math.cos(angles[k])))*.0017
    idx=len(cvs);cvs.extend([a-tangent,a+tangent,b+tangent,b-tangent]);cfs.append((idx,idx+1,idx+2,idx+3))
  co=mesh('Hearth recessed cracks %02d'%i,cvs,cfs,[recess]);co.matrix_world=ob.matrix_world.copy()
  new.append(ob);retain(olds[i]);log_report.append({'name':ob.name,'length_m':length,'diameter_m':rad*2,'radial_vertices':N,'axial_sections':K,'wedge_depth_m':.025,'crack_recess_m':.004})
 # Preserve the original root, but rotate its replacement cut plane away and settle it.
 old=bpy.data.objects['F1 foreground scanned root'];root=old.copy();root.data=old.data;hero.objects.link(root);root.name='F4 reclined scanned root';retain(old)
 root.rotation_euler.x=math.radians(32);root.rotation_euler.y=math.radians(-24);root.rotation_euler.z+=.38;root.location.z-=.13
 root['purpose']='Cut face tilted away, buried into retained contact foliage'
 for im in bpy.data.images:
  if im.source=='FILE' and 'assets_scenes/sky/' in im.filepath:im.filepath=str(A/im.filepath.split('assets_scenes/sky/',1)[1])
 # Rebuild watertight low-cost collision proxies from the exact replacement geometry.
 spec=json.loads((O/'collision_config.json').read_text());spec['colliders']=[]
 bpy.context.view_layer.update()
 for ob in new:
  bm=bmesh.new()
  for v in ob.data.vertices:bm.verts.new(ob.matrix_world@v.co)
  res=bmesh.ops.convex_hull(bm,input=list(bm.verts),use_existing_faces=False);bmesh.ops.delete(bm,geom=list(set(res.get('geom_interior',[])+res.get('geom_unused',[]))),context='VERTS');bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.verts.ensure_lookup_table();bm.verts.index_update()
  spec['colliders'].append(dict(name='Collision '+ob.name,source=ob.name,vertices=[list(v.co) for v in bm.verts],faces=[[v.index for v in f.verts] for f in bm.faces],watertight=all(e.is_manifold for e in bm.edges),surface_distance=.5,subframes=0));bm.free()
 spec['repair']='scan-derived rounded stones and irregular fractured timbers';spec['domain']['settings']['resolution_max']=88;spec['voxel_m']=2.4/88
 (O/'collision_config.json').write_text(json.dumps(spec,indent=2,sort_keys=True));(O/'hearth_geometry.json').write_text(json.dumps({'stones':stone_report,'logs':log_report,'rollback':rollback.name},indent=2))
 s.cycles.samples=64;s.cycles.use_adaptive_sampling=True;s.cycles.adaptive_min_samples=48;s.cycles.adaptive_threshold=.05;s.cycles.time_limit=0;s.cycles.use_denoising=True;s.cycles.denoiser='OPTIX';s.cycles.volume_bounces=2;s.cycles.transparent_max_bounces=24;s.cycles.glossy_bounces=3;s.cycles.transmission_bounces=6;s.cycles.texture_limit='2048';s.render.use_simplify=True;s.render.use_border=False;s.render.use_crop_to_border=False;s.cycles.volume_step_rate=2;s.cycles.volume_max_steps=512;s.render.use_persistent_data=True
 s['hearth_repair']='Scan silhouettes, varied buried stones, 4 irregular 0.62–0.85m timbers, reclined root';s.frame_set(61)
 bpy.ops.wm.save_as_mainfile(filepath=str(O/'hearth_set.blend'))
 print('HEARTH_READY',len(new),flush=True)
if __name__=='__main__':patch()
