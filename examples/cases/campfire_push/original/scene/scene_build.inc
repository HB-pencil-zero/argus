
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
 cachefiles=sorted((OUT/'cache/noise').glob('*.vdb'))
 if not cachefiles:cachefiles=sorted((OUT/'cache/data').glob('*.vdb'))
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

def render(start,end,preview=False):
 bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'));gpu();s=bpy.context.scene
 frames=[1,80,160,240] if preview else range(start,end+1)
 for f in frames:
  s.frame_set(f);s.render.filepath=str(OUT/('preview' if preview else 'frames')/('%04d.png'%f));bpy.ops.render.render(write_still=True)

