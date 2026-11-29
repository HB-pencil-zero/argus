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
   if mod.type=='FLUID' and mod.fluid_type=='DOMAIN':mod.domain_settings.cache_directory=str(ROOT/'tmp/cache_refined')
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


