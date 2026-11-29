"""Surgical floor/fuel upgrade. All source assets and physical combustion retained."""
import bpy,bmesh,math,random,json,sys,os
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import make_scene as M
O=R/'out'
def patch(iteration=1):
 bpy.ops.wm.open_mainfile(filepath=str(O/'floor_base.blend'),load_ui=False)
 s=bpy.context.scene;rng=random.Random(931)
 # Relocate inherited references without opening the other attempt.
 for v in bpy.data.volumes:v.filepath=str(O/'fire_f3'/Path(v.filepath).name)
 for im in bpy.data.images:
  if im.filepath and '/out/' in im.filepath:im.filepath=str(O/im.filepath.split('/out/',1)[1])
 for ob in s.objects:
  for mod in ob.modifiers:
   if mod.type=='FLUID' and mod.fluid_type=='DOMAIN':mod.domain_settings.cache_directory=str(Path('@ARGUS_TMP@/argus_v62_campfire_push_r0_m2')/'cache_f3')
 ground=bpy.data.objects['Undulating scanned forest floor'];ground.data=ground.data.copy()
 bm=bmesh.new();bm.from_mesh(ground.data)
 edges=[e for e in bm.edges if all(-9<v.co.x<9 and -9<v.co.y<17 for v in e.verts) and e.calc_length()>.10]
 bmesh.ops.subdivide_edges(bm,edges=edges,cuts=9,use_grid_fill=True)
 # Irregular ash hills are part of the terrain, never a separate raised disk.
 for v in bm.verts:
  x,y,z=v.co;r=math.hypot(x,y)
  if r<.82:
   f=max(0,1-(r/.82)**6)
   v.co.z+=f*(-.018+.026*math.sin(15*x+3*y)*math.sin(17*y-x)+.014*math.sin(x*34-y*21))
 bm.to_mesh(ground.data);bm.free();ground.data.update()
 vg=ground.vertex_groups.new(name='Feathered relief excluding fixed hearth supports')
 for v in ground.data.vertices:
  x,y,z=v.co;r=math.hypot(x,y);edge=min(x+8.5,8.5-x,y+8.5,16.5-y)
  w=max(0,min(1,edge/1.8))*max(0,min(1,(r-1.02)/.7))
  if w>0:vg.add([v.index],w,'REPLACE')
 for name,scale,strength in [('Broad soil and root heave',.87,.30),('Litter depth and eroded clods',.19,.065)]:
  tex=bpy.data.textures.new(name,type='CLOUDS');tex.noise_scale=scale;tex.noise_depth=2
  d=ground.modifiers.new(name,'DISPLACE');d.texture=tex;d.direction='Z';d.texture_coords='GLOBAL';d.mid_level=.5;d.strength=strength;d.vertex_group=vg.name
 for p in ground.data.polygons:p.use_smooth=True
 bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get();ev=ground.evaluated_get(dg);me=ev.to_mesh()
 bvh=BVHTree.FromPolygons([v.co.copy() for v in me.vertices],[list(p.vertices) for p in me.polygons])
 zdelta=[me.vertices[i].co.z-v.co.z for i,v in enumerate(ground.data.vertices) if abs(v.co.x)<7 and -7<v.co.y<12 and v.co.xy.length>1.7];ev.to_mesh_clear()
 def height(x,y):
  hit=bvh.ray_cast(Vector((x,y,20)),Vector((0,0,-1)),80)[0]
  return hit.z if hit else M.terrain_z(x,y)
 # Seat existing grass, roots and debris against the evaluated floor, preserve stones exactly.
 seated=0
 for ob in s.objects:
  if ob.hide_render or ob.type!='MESH' or ob==ground:continue
  if any(k in ob.name.lower() for k in ['grass','stump','understory','clinker','charcoal fragment','woodland buried rock']):
   x,y=ob.location.x,ob.location.y
   if -8<x<8 and -8<y<16:
    dz=height(x,y)-M.terrain_z(x,y);ob.location.z+=dz;seated+=1
 # Needles follow ground; low microgeometry stays subordinate.
 for ob in s.objects:
  if 'needle' in ob.name.lower() and ob.type=='MESH' and not ob.hide_render:
   ob.data=ob.data.copy()
   for v in ob.data.vertices:
    x,y=v.co.x,v.co.y
    if -8<x<8 and -8<y<16:v.co.z=height(x,y)+.003
 # Broad organic soil patches interrupt the bright repeating leaf carpet.
 mat=ground.data.materials[0].copy();ground.data.materials[0]=mat;n=mat.node_tree.nodes;l=mat.node_tree.links
 out=next(x for x in n if x.type=='OUTPUT_MATERIAL');original=out.inputs['Surface'].links[0].from_socket
 coord=n.new('ShaderNodeTexCoord');noise=n.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=1.35;noise.inputs['Detail'].default_value=3;l.new(coord.outputs['Object'],noise.inputs['Vector'])
 ramp=n.new('ShaderNodeValToRGB');ramp.color_ramp.elements[0].position=.34;ramp.color_ramp.elements[0].color=(.04,.04,.04,1);ramp.color_ramp.elements[1].position=.66;ramp.color_ramp.elements[1].color=(.85,.85,.85,1);l.new(noise.outputs['Fac'],ramp.inputs[0])
 soil=n.new('ShaderNodeBsdfPrincipled');soil.inputs['Base Color'].default_value=(.032,.021,.013,1);soil.inputs['Roughness'].default_value=.91
 fine=n.new('ShaderNodeTexNoise');fine.inputs['Scale'].default_value=74;fine.inputs['Detail'].default_value=3;l.new(coord.outputs['Object'],fine.inputs[0]);bump=n.new('ShaderNodeBump');bump.inputs['Distance'].default_value=.004;bump.inputs['Strength'].default_value=.45;l.new(fine.outputs[0],bump.inputs['Height']);l.new(bump.outputs[0],soil.inputs['Normal'])
 # Exclude the protected ash blend from the soil patch layer.
 dist=n.new('ShaderNodeVectorMath');dist.operation='LENGTH';l.new(coord.outputs['Object'],dist.inputs[0]);fade=n.new('ShaderNodeMapRange');fade.inputs['From Min'].default_value=.92;fade.inputs['From Max'].default_value=1.5;l.new(dist.outputs['Value'],fade.inputs[0]);mult=n.new('ShaderNodeMath');mult.operation='MULTIPLY';l.new(fade.outputs[0],mult.inputs[0]);l.new(ramp.outputs[0],mult.inputs[1])
 mx=n.new('ShaderNodeMixShader');l.new(mult.outputs[0],mx.inputs[0]);l.new(original,mx.inputs[1]);l.new(soil.outputs[0],mx.inputs[2]);l.new(mx.outputs[0],out.inputs['Surface'])
 # Locally edited existing logs. All cuts recede into the previous fuel envelope:
 # no new collision volume is introduced into the preserved combustion cache.
 logs=sorted([o for o in s.objects if o.name.startswith('Fractured charred pine log')],key=lambda o:o.name)
 log_report=[]
 for i,ob in enumerate(logs):
  ob.data=ob.data.copy();N=36;K=20
  for j in range(K):
   t=j/(K-1)
   for k in range(N):
    v=ob.data.vertices[j*N+k];x,y,z=v.co;a=math.tau*k/N
    # 15–25 percent consumed radius variation; scalloped broken end wedges.
    loss=.14+.08*math.sin(t*14+i+math.sin(a*3))+.05*math.sin(a*7+t*9)
    channels=sum(.018*math.exp(-((math.atan2(math.sin(a-q-.07*math.sin(t*11)),math.cos(a-q-.07*math.sin(t*11))))/.105)**2) for q in [.4,1.2,2.35,3.8,5.3])
    rr=max(.025,math.hypot(y,z));fac=max(.40,1-loss-channels/rr)
    # Keep underside support contacts; withdraw upper and side faces.
    fac=1-(1-fac)*max(.08,min(1,(z/rr+.85)*1.2))
    v.co.y=y*fac+.009*math.sin(t*math.pi*2+i)*math.sin(t*math.pi)
    v.co.z=z*fac
    v.co.x=x*(.93+.025*math.sin(a*5+i)*abs(2*t-1)**5)
    if j in [0,K-1]:v.co.x+=(1 if j==0 else -1)*(.035+.04*(.5+.5*math.sin(a*4+i)))
  # Deepened broken end grain center stays recessed with the end ring.
  for v in list(ob.data.vertices)[N*K:]:v.co.x*=.88
  if iteration>=2:
   # Subdivide actual inherited faces and carve physical char plates into them.
   from mathutils.noise import noise_vector
   bm=bmesh.new();bm.from_mesh(ob.data)
   bmesh.ops.subdivide_edges(bm,edges=list(bm.edges),cuts=2,use_grid_fill=True)
   for v in bm.verts:
    x,y,z=v.co;rr=math.hypot(y,z)
    if rr>.035:
     erosion=.004+.009*(.5+.5*math.sin(x*79+math.sin(y*120)+math.sin(z*95)))
     fac=max(.65,1-erosion/rr);v.co.y*=fac;v.co.z*=fac
     v.co.z-=.014*(.5+.5*math.sin(x*24+i))*max(0,z/rr)
   bm.to_mesh(ob.data);bm.free()
  ob['repair']='Subtractive consumed envelope, 10–28% radial loss, recessed 18mm channels; original supports retained'
  log_report.append({'name':ob.name,'unchanged_transform':True,'base_vertices':len(ob.data.vertices)})
 # Cool charcoal/ash breakup with finely restrained, bed-facing inherited emission.
 char=bpy.data.materials['HERO fractured char plates, localized banked fissures'];n=char.node_tree.nodes;l=char.node_tree.links;p=n.get('Principled BSDF')
 tc=n.new('ShaderNodeTexCoord');vec=n.new('ShaderNodeVectorMath');vec.operation='MULTIPLY';vec.inputs[1].default_value=(.35,2,2);l.new(tc.outputs['Object'],vec.inputs[0])
 no=n.new('ShaderNodeTexNoise');no.inputs['Scale'].default_value=12;no.inputs['Detail'].default_value=4;l.new(vec.outputs[0],no.inputs[0]);cr=n.new('ShaderNodeValToRGB');cr.color_ramp.elements[0].position=.23;cr.color_ramp.elements[0].color=(.012,.014,.016,1);cr.color_ramp.elements[1].position=.79;cr.color_ramp.elements[1].color=(.19,.18,.16,1);el=cr.color_ramp.elements.new(.63);el.color=(.032,.028,.024,1);l.new(no.outputs[0],cr.inputs[0]);l.new(cr.outputs[0],p.inputs['Base Color']);p.inputs['Roughness'].default_value=.91
 for link in list(p.inputs['Roughness'].links):l.remove(link)
 fine=n.new('ShaderNodeTexNoise');fine.inputs['Scale'].default_value=190;fine.inputs['Detail'].default_value=3;l.new(tc.outputs['Object'],fine.inputs[0]);bu=n.new('ShaderNodeBump');bu.inputs['Distance'].default_value=.004;bu.inputs['Strength'].default_value=.5;l.new(fine.outputs[0],bu.inputs['Height']);l.new(p.inputs['Normal'].links[0].from_socket,bu.inputs['Normal']);l.new(bu.outputs[0],p.inputs['Normal'])
 end=bpy.data.materials['HERO exposed split end grain'];end.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value=(.037,.027,.019,1)
 if iteration>=2:
  cr.color_ramp.elements[-1].color=(.085,.080,.074,1)
  cr.color_ramp.elements[-1].position=.84
  end.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value=(.024,.022,.019,1)
  # Narrower soil patches retain more scanned litter and subtle damp variation.
  ramp.color_ramp.elements[1].color=(.70,.70,.70,1)
 # Scan-derived bark clasts/charcoal: real irregular scan topology, no round pebbles.
 src=bpy.data.objects['Fire ring moss stone 05'];clast=src.data.copy();clast.materials.clear();clast.materials.append(char)
 coords=[v.co.copy() for v in clast.vertices];lo=Vector(tuple(min(v[k] for v in coords) for k in range(3)));hi=Vector(tuple(max(v[k] for v in coords) for k in range(3)));center=(lo+hi)/2
 for v in clast.vertices:v.co=Vector(tuple((v.co[k]-center[k])/(hi[k]-lo[k]) for k in range(3)))
 for i in range(100):
  a=rng.random()*math.tau;r=.82*rng.random()**.5;x,y=r*math.cos(a),r*math.sin(a);ll=rng.uniform(.05,.14);ww=rng.uniform(.025,.075);hh=rng.uniform(.02,.055)
  ob=bpy.data.objects.new('Consumed charcoal bed %03d'%i,clast);s.collection.objects.link(ob);ob.scale=(ll,ww,hh);ob.rotation_euler.z=rng.random()*math.tau;ob.location=(x,y,height(x,y)+hh*.30)
 # Fallen bark islands, 3x denser beside roots and protected stones than worn areas.
 bark=M.basic('Damp broken pine bark fragments',(.042,.022,.010),.96);bn=bark.node_tree.nodes;bl=bark.node_tree.links;bp=bn.get('Principled BSDF');tex=bn.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(str(M.ASSET/'models/pine_tree_01/textures/pine_tree_01_bark_diff_1k.png'),check_existing=True);tex.projection='BOX';tex.projection_blend=.3
 tc=bn.new('ShaderNodeTexCoord');bl.new(tc.outputs['Generated'],tex.inputs[0]);mix=bn.new('ShaderNodeMixRGB');mix.blend_type='MULTIPLY';mix.inputs[0].default_value=1;mix.inputs[2].default_value=(.28,.25,.21,1);bl.new(tex.outputs[0],mix.inputs[1]);bl.new(mix.outputs[0],bp.inputs['Base Color'])
 debris=clast.copy();debris.materials.clear();debris.materials.append(bark)
 centers=[(-1.35,-.55),(1.55,-.35),(-2.3,-2.1),(2.3,-1.8),(1.7,2.4),(-3,2.5)]
 for i in range(430):
  if i%4:
   cx,cy=rng.choice(centers);x=rng.gauss(cx,.48);y=rng.gauss(cy,.46)
  else:x=rng.uniform(-5,5);y=rng.uniform(-5,8)
  if math.hypot(x,y)<1.16:continue
  ll=rng.uniform(.055,.19);ww=rng.uniform(.018,.065);hh=rng.uniform(.012,.040)
  ob=bpy.data.objects.new('Settled scanned bark litter %03d'%i,debris);s.collection.objects.link(ob);ob.scale=(ll,ww,hh);ob.rotation_euler=(rng.uniform(-.2,.2),rng.uniform(-.15,.15),rng.random()*math.tau);ob.location=(x,y,height(x,y)+hh*.28)
 if iteration>=3:
  # Small broken sticks retain the scanned pine topology and its original UVs.
  twig=bpy.data.objects['Charred scanned pine log 0'].data.copy();twig.materials.clear();twig.materials.append(bark)
  for i in range(150):
   cx,cy=rng.choice(centers);x=rng.gauss(cx,.6);y=rng.gauss(cy,.6)
   if math.hypot(x,y)<1.15:continue
   length=rng.uniform(.06,.20);radius=rng.uniform(.004,.009)
   ob=bpy.data.objects.new('Broken scanned pine twig %03d'%i,twig);s.collection.objects.link(ob);ob.scale=(radius/.095,radius/.095,length/1.85);ob.rotation_euler=(math.pi/2+rng.uniform(-.07,.07),0,rng.random()*math.tau);ob.location=(x,y,height(x,y)+radius*.7)
  # No cone scan is supplied: author overlapping woody scales at 8–12cm scale.
  vs=[];fs=[]
  for j in range(9):
   t=j/8;rad=.016*math.sin(math.pi*(.12+.8*t))
   for k in range(9):
    a=k*math.tau/9+j*.38;z=(t-.5)*.09;idx=len(vs)
    for aa,rr,zz in [(a-.21,rad*.6,z-.006),(a+.21,rad*.6,z-.006),(a+.30,rad,z+.004),(a,rad+.004,z+.009),(a-.30,rad,z+.004),(a,rad*.5,z+.001)]:vs.append((rr*math.cos(aa),rr*math.sin(aa),zz))
    fs.extend([(idx,idx+1,idx+5),(idx+1,idx+2,idx+3,idx+5),(idx+3,idx+4,idx,idx+5)])
  proto=M.mesh_obj('Fallen pine cone scale prototype',vs,fs);proto.data.materials.append(bark);proto.hide_render=True
  for i in range(38):
   cx,cy=rng.choice(centers);x=rng.gauss(cx,.40);y=rng.gauss(cy,.40)
   if math.hypot(x,y)<1.15:continue
   ob=M.instance(proto,'Fallen layered pine cone %02d'%i,(x,y,height(x,y)+.014),rng.uniform(.8,1.3),rng.random()*math.tau);ob.rotation_euler.x=1.4
 # Camera, lights, scanned ring, moss and volume transfer remain unchanged.
 s.cycles.samples=64;s.cycles.adaptive_threshold=.075;s.cycles.adaptive_min_samples=16;s.cycles.transparent_max_bounces=24;s.cycles.volume_bounces=2;s.cycles.glossy_bounces=3;s.cycles.transmission_bounces=6;s.cycles.max_bounces=8
 s.cycles.texture_limit='2048';s.cycles.volume_step_rate=1.5
 s.render.use_persistent_data=True;s.render.use_simplify=True;s.render.image_settings.compression=15
 s['floor_repair_iteration']=iteration;s['floor_repair']='6cm local grid, two masked physical displacements, raycast contacts, consumed log envelope, unchanged combustion/camera/ring/light'
 s['sampling_final']='64 max,16 min,adaptive .075,OPTIX,2048 textures,2 volume bounces,24 transparent bounces'
 (O/'floor_geometry.json').write_text(json.dumps({'iteration':iteration,'ground_vertices':len(ground.data.vertices),'displaced_z_minmax': [min(zdelta),max(zdelta)],'seated_objects':seated,'logs':log_report},indent=2))
 s.frame_set(61);M.gpu();bpy.ops.wm.save_as_mainfile(filepath=str(O/'scene.blend'))
if __name__=='__main__':patch(int(sys.argv[-1]) if sys.argv[-1].isdigit() else 1)
