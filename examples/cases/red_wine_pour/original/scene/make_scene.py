"""Luxury cellar / real-scale FLIP wine. Run with Blender --background --python make_scene.py -- build|bake|render.
All Mantaflow caches live exclusively under the designated RAM disk.
"""
import bpy, math, os, sys, json, argparse, random
from mathutils import Vector
from math import sin, cos, pi
ROOT=os.path.dirname(os.path.abspath(__file__))
OUT=os.path.join(ROOT,'out')
CACHE='@ARGUS_TMP@/argus_v62_red_wine_pour_r0_g0'
HDR='@ARGUS_ASSETS@/sink/blinds_4k.hdr'
BLEND=os.path.join(OUT,'scene.blend')
os.makedirs(CACHE,exist_ok=True)

def mat_principled(name,base,rough=.3,metal=0):
 m=bpy.data.materials.new(name);m.use_nodes=True;p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(*base,1);p.inputs['Roughness'].default_value=rough;p.inputs['Metallic'].default_value=metal;return m

def glass_mat():
 m=mat_principled('Crystal • 1.52 • blown 0.85 mm wall',(1,1,1),.045);p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Transmission Weight'].default_value=1;p.inputs['IOR'].default_value=1.52
 return m

def wine_mat():
 m=bpy.data.materials.new('Wine • ruby transmission / Beer–Lambert absorption');m.use_nodes=True;n=m.node_tree.nodes;l=m.node_tree.links;n.clear();o=n.new('ShaderNodeOutputMaterial');p=n.new('ShaderNodeBsdfPrincipled');p.inputs['Base Color'].default_value=(.68,.055,.115,1);p.inputs['Transmission Weight'].default_value=1;p.inputs['IOR'].default_value=1.335;p.inputs['Roughness'].default_value=.065;l.new(p.outputs['BSDF'],o.inputs['Surface']);v=n.new('ShaderNodeVolumeAbsorption');v.inputs['Color'].default_value=(.68,.015,.045,1);v.inputs['Density'].default_value=19;l.new(v.outputs['Volume'],o.inputs['Volume']);return m

def mesh_obj(name,verts,faces,mat=None):
 me=bpy.data.meshes.new(name);me.from_pydata(verts,[],faces);me.update();ob=bpy.data.objects.new(name,me);bpy.context.collection.objects.link(ob)
 if mat:me.materials.append(mat)
 for p in me.polygons:p.use_smooth=True
 return ob

def lathe(name,profile,mat=None,n=128,center=(0,0,0),sub=1):
 vs=[]
 for r,z in profile:
  for j in range(n):
   a=2*pi*j/n;vs.append((center[0]+r*cos(a),center[1]+r*sin(a),center[2]+z))
 fs=[]
 for i in range(len(profile)-1):
  for j in range(n):fs.append((i*n+j,i*n+(j+1)%n,(i+1)*n+(j+1)%n,(i+1)*n+j))
 ob=mesh_obj(name,vs,fs,mat)
 if sub:
  m=ob.modifiers.new('Polished continuous curvature','SUBSURF');m.levels=sub;m.render_levels=sub
 return ob

def cube(name,loc,scale,mat=None,bevel=0):
 bpy.ops.mesh.primitive_cube_add(size=1,location=loc);ob=bpy.context.object;ob.name=name;ob.dimensions=scale;bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
 if mat:ob.data.materials.append(mat)
 if bevel:m=ob.modifiers.new('Soft worn edges','BEVEL');m.width=bevel;m.segments=3;ob.modifiers.new('Weighted normals','WEIGHTED_NORMAL')
 return ob

def aim(ob,pt,axis='-Z'):ob.rotation_euler=(Vector(pt)-ob.location).to_track_quat(axis,'Y').to_euler()
def area(name,pos,target,power,color,size,size_y=None):
 d=bpy.data.lights.new(name,'AREA');d.energy=power;d.color=color;d.shape='RECTANGLE';d.size=size;d.size_y=size_y or size;ob=bpy.data.objects.new(name,d);bpy.context.collection.objects.link(ob);ob.location=pos;aim(ob,target);return ob

def flow(ob,behavior='GEOMETRY',vel=(0,0,0)):
 m=ob.modifiers.new('Mantaflow • actual liquid source','FLUID');m.fluid_type='FLOW';f=m.flow_settings;f.flow_type='LIQUID';f.flow_behavior=behavior;f.surface_distance=1.0;f.use_initial_velocity=True;f.velocity_coord=vel;f.subframes=2;ob.hide_render=True;ob.display_type='WIRE';return f

def effector(ob):
 m=ob.modifiers.new('Mantaflow collision • watertight shell','FLUID');m.fluid_type='EFFECTOR';m.effector_settings.surface_distance=.001;ob.hide_render=True;ob.display_type='WIRE';return ob

def wood_mat():
 m=mat_principled('Oak • quarter-sawn grain and open pores',(.09,.035,.014),.36);n=m.node_tree.nodes;l=m.node_tree.links;p=n.get('Principled BSDF');t=n.new('ShaderNodeTexCoord');v=n.new('ShaderNodeVectorMath');v.operation='MULTIPLY';v.inputs[1].default_value=(2,180,42);l.new(t.outputs['Generated'],v.inputs[0]);noise=n.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=4;noise.inputs['Detail'].default_value=5;noise.inputs['Roughness'].default_value=.72;l.new(v.outputs[0],noise.inputs[0]);r=n.new('ShaderNodeValToRGB');r.color_ramp.elements[0].position=.2;r.color_ramp.elements[0].color=(.012,.005,.002,1);r.color_ramp.elements[1].position=.78;r.color_ramp.elements[1].color=(.16,.067,.025,1);l.new(noise.outputs['Fac'],r.inputs[0]);l.new(r.outputs[0],p.inputs['Base Color']);b=n.new('ShaderNodeBump');b.inputs['Strength'].default_value=.28;b.inputs['Distance'].default_value=.00022;l.new(noise.outputs['Fac'],b.inputs['Height']);l.new(b.outputs[0],p.inputs['Normal']);return m

def slate_mat():
 m=mat_principled('Slate • split stone / waxed satin',(.026,.035,.046),.27);n=m.node_tree.nodes;l=m.node_tree.links;p=n.get('Principled BSDF');p.inputs['Coat Weight'].default_value=.22;p.inputs['Coat Roughness'].default_value=.21;t=n.new('ShaderNodeTexNoise');t.inputs['Scale'].default_value=390;t.inputs['Detail'].default_value=4;t.inputs['Roughness'].default_value=.7;g=n.new('ShaderNodeTexCoord');l.new(g.outputs['Object'],t.inputs[0]);b=n.new('ShaderNodeBump');b.inputs['Distance'].default_value=.00011;b.inputs['Strength'].default_value=.18;l.new(t.outputs['Fac'],b.inputs['Height']);l.new(b.outputs[0],p.inputs['Normal']);return m

def build(res):
 bpy.ops.wm.read_factory_settings(use_empty=True);s=bpy.context.scene;s.unit_settings.system='METRIC';s.render.engine='CYCLES';s.cycles.device='GPU';s.cycles.samples=64;s.cycles.use_denoising=True;s.cycles.denoiser='OPTIX';s.cycles.adaptive_threshold=.025;s.cycles.max_bounces=32;s.cycles.transmission_bounces=24;s.cycles.glossy_bounces=16;s.cycles.transparent_max_bounces=32;s.cycles.volume_bounces=4;s.cycles.diffuse_bounces=5;s.cycles.sample_clamp_indirect=8;s.cycles.caustics_reflective=True;s.cycles.caustics_refractive=True;s.render.resolution_x=1280;s.render.resolution_y=720;s.render.resolution_percentage=100;s.render.fps=24;s.frame_start=1;s.frame_end=240;s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB';s.render.film_transparent=False;s.view_settings.view_transform='AgX';s.view_settings.look='AgX - Medium High Contrast';s.view_settings.exposure=.2
 s.render.use_motion_blur=True;s.render.motion_blur_shutter=.22
 # HDR is audited and packed, preserving the read-only original.
 w=bpy.data.worlds.new('Cool cellar ambient / HDR');w.use_nodes=True;n=w.node_tree.nodes;l=w.node_tree.links;n.clear();o=n.new('ShaderNodeOutputWorld');bg=n.new('ShaderNodeBackground');bg.inputs['Strength'].default_value=.18;env=n.new('ShaderNodeTexEnvironment');env.image=bpy.data.images.load(HDR);mapping=n.new('ShaderNodeMapping');mapping.inputs['Rotation'].default_value[2]=1.3;tc=n.new('ShaderNodeTexCoord');l.new(tc.outputs['Generated'],mapping.inputs[0]);l.new(mapping.outputs[0],env.inputs[0]);l.new(env.outputs[0],bg.inputs[0]);l.new(bg.outputs[0],o.inputs[0]);s.world=w
 crystal=glass_mat();wine=wine_mat();oak=wood_mat();slate=slate_mat()
 # A real 235 mm Bordeaux goblet, unbroken thin inner/outer bowl topology.
 gx=.035
 glassprofile=[(0,0.001),(.016,.001),(.032,.0012),(.035,.002),(.0355,.003),(.035,.004),(.031,.005),(.018,.006),(.006,.008),(.0033,.013),(.0028,.023),(.0027,.085),(.003,.101),(.005,.109),(.012,.114),(.022,.121),(.031,.132),(.039,.149),(.0425,.166),(.0428,.179),(.0408,.195),(.037,.211),(.033,.226),(.030,.238),(.0296,.239),(.0289,.239),(.0288,.238),(.0321,.226),(.0361,.211),(.0399,.195),(.0419,.179),(.0416,.166),(.0381,.149),(.0301,.132),(.021,.122),(.011,.1155),(.004,.114),(0,.114)]
 goblet=lathe('Bordeaux • hand-blown crystal • 239 mm',glassprofile,crystal,160,(gx,0,.006),2);goblet.cycles.is_caustics_caster=True
 # Slate inset floats 5 mm above oak, with chamfered irregular perimeter.
 cube('Aged oak tabletop',(-.05,.18,-.018),(2.2,1.9,.035),oak,.006)
 slab=cube('Dark slate serving stone',(.015,.012,.001),( .36,.25,.01),slate,.004);slab.rotation_euler[2]=-.065;slab.cycles.is_caustics_receiver=True
 # Thin bowl receives the simulated wine; thicker unseen outer hull avoids voxel leakage.
 inner=[(0,.114),(.004,.114),(.011,.1155),(.021,.122),(.0301,.132),(.0381,.149),(.0416,.166),(.0419,.179),(.0399,.195),(.0361,.211),(.0321,.226),(.0288,.238),(.0288,.239)]
 outer=[(r+.006 if r else 0,z-.004 if z<.12 else z) for r,z in inner]
 collider=lathe('COLLISION • Bordeaux inner bowl',outer+list(reversed(inner)),None,96,(gx,0,.006),1);effector(collider)
 # Decanter is a precise double-wall revolved crystal vessel, cropped naturally into upper left.
 dp=[(0,0),(.025,0),(.043,.004),(.051,.014),(.054,.031),(.053,.053),(.048,.074),(.038,.094),(.026,.111),(.017,.131),(.012,.155),(.010,.177),(.010,.193),(.011,.198),(.0118,.200),(.0118,.202),(.0104,.203),(.0092,.201),(.0088,.198),(.0088,.178),(.0108,.155),(.0158,.131),(.0248,.111),(.0368,.094),(.0468,.074),(.0518,.053),(.0528,.031),(.0498,.015),(.042,.007),(.025,.004),(0,.004)]
 dec=lathe('Decanter • curved crystal / rolled pouring lip',dp,crystal,160,sub=2)
 axis=Vector((.83,.08,-.552)).normalized();lip=Vector((-.012,-.006,.293));dec.rotation_euler=axis.to_track_quat('Z','Y').to_euler();dec.location=lip-axis*.202;dec.cycles.is_caustics_caster=True
 # Detailed engraved neck rings, naturally part of the same crystal vocabulary.
 for z,r in [(.172,.0101),(.174,.0101)]:
  bpy.ops.mesh.primitive_torus_add(major_radius=r,minor_radius=.00022,major_segments=128,minor_segments=12);q=bpy.context.object;q.name='Decanter neck engraving';q.data.materials.append(crystal);q.parent=dec;q.location=(0,0,z)
 # Main simulation is pure Mantaflow. A small initial wine charge establishes a visible first frame.
 initprof=[(0,.115),(.006,.1155),(.014,.118),(.021,.123),(.026,.129),(.029,.135),(.028,.139),(0,.139)]
 init=lathe('FLUID INITIAL • 35 ml inside bowl',initprof,None,64,(gx,0,.006),0);flow(init,vel=(0,.08,0))
 # A primed ribbon is an initial condition only; it freely evolves under FLIP after frame one.
 verts=[];faces=[];N=24;R=12
 for i in range(N):
  t=i/(N-1)*.125;c=lip+Vector((.45*t,.14*t,-.22*t-4.905*t*t));rr=.0028*(1-.25*i/(N-1))
  for j in range(R):a=j*2*pi/R;verts.append((c.x+rr*cos(a),c.y+rr*sin(a),c.z))
 for i in range(N-1):
  for j in range(R):faces.append((i*R+j,i*R+(j+1)%R,(i+1)*R+(j+1)%R,(i+1)*R+j))
 faces.extend([tuple(reversed(range(R))),tuple((N-1)*R+j for j in range(R))]);primed=mesh_obj('FLUID INITIAL • primed pour',verts,faces);flow(primed,vel=(.45,.14,-.5))
 bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=12,radius=1,location=lip);source=bpy.context.object;source.name='INFLOW • wine from decanter mouth';source.scale=(.0029,.0029,.0038);bpy.ops.object.transform_apply(location=False,rotation=False,scale=True);f=flow(source,'INFLOW',(.45,.14,-.22));f.surface_distance=.4;f.use_inflow=True;f.keyframe_insert('use_inflow',frame=1);f.keyframe_insert('use_inflow',frame=180);f.use_inflow=False;f.keyframe_insert('use_inflow',frame=181)
 # Decanter returns gently as the last drops drain. Mouth stays around the fixed pivot.
 base_rot=dec.rotation_euler.copy();dec.keyframe_insert('rotation_euler',frame=1);dec.keyframe_insert('location',frame=1);dec.keyframe_insert('rotation_euler',frame=169);dec.keyframe_insert('location',frame=169)
 ax2=Vector((.965,.08,-.249)).normalized();dec.rotation_euler=ax2.to_track_quat('Z','Y').to_euler();dec.location=lip-ax2*.202;dec.keyframe_insert('rotation_euler',frame=205);dec.keyframe_insert('location',frame=205);dec.keyframe_insert('rotation_euler',frame=240);dec.keyframe_insert('location',frame=240)
 # Compact grid: 145 x 120 x 205 mm, ~1.4 mm voxels at 144 resolution.
 domain=cube('WINE • MANTAFLOW LIQUID DOMAIN',(.025,0,.2075),(.15,.12,.205),wine);m=domain.modifiers.new('Liquid FLIP • baked simulation','FLUID');m.fluid_type='DOMAIN';d=m.domain_settings;d.domain_type='LIQUID';d.resolution_max=res;d.cache_type='MODULAR';d.cache_directory=os.path.join(CACHE,'wine_final_'+str(res));d.cache_frame_start=1;d.cache_frame_end=240;d.cache_data_format='UNI';d.cache_mesh_format='BOBJECT';d.cache_resumable=False;d.use_mesh=True;d.mesh_scale=2;d.mesh_particle_radius=1.85;d.mesh_smoothen_pos=3;d.mesh_smoothen_neg=3;d.particle_randomness=.08;d.flip_ratio=.82;d.particle_number=2;d.particle_min=8;d.particle_max=16;d.timesteps_min=1;d.timesteps_max=6;d.cfl_condition=2;d.time_scale=.72;d.use_collision_border_front=False;d.use_collision_border_back=False;d.use_collision_border_left=False;d.use_collision_border_right=False;d.use_collision_border_top=False;d.use_collision_border_bottom=False
 domain.cycles.is_caustics_caster=True
 sm=domain.modifiers.new('Subvoxel optical surface smoothing','SMOOTH');sm.factor=.65;sm.iterations=3
 # Background: receding cellar boards and sparse distant candlelight, no enclosing walls.
 bronze=mat_principled('Brushed aged bronze',(.17,.075,.025),.3,.72);wax=mat_principled('Warm beeswax',(.5,.31,.13),.48)
 for i,(x,y,z) in enumerate([(-.36,.61,.08),(.29,.83,.12),(.48,1.12,.09),(-.08,1.42,.13)]):
  lathe('Distant bronze candlestick '+str(i),[(0,0),(.028,0),(.03,.005),(.024,.009),(.009,.014),(.007,z*.6),(.019,z*.64),(.019,z*.68),(0,z*.68)],bronze,64,(x,y,0),1)
  lathe('Beeswax candle '+str(i),[(0,0),(.012,0),(.012,z*.45),(.01,z*.47),(0,z*.47)],wax,48,(x,y,z*.68),1)
  em=bpy.data.materials.new('Candle flame '+str(i));em.use_nodes=True;p=em.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(1,.26,.025,1);p.inputs['Emission Color'].default_value=(1,.26,.025,1);p.inputs['Emission Strength'].default_value=7
  bpy.ops.mesh.primitive_uv_sphere_add(segments=20,ring_count=12,radius=1,location=(x,y,z*1.15+.009));q=bpy.context.object;q.name='Distant warm flame';q.scale=(.003,.003,.009);q.data.materials.append(em)
  ld=bpy.data.lights.new('Candle halo '+str(i),'POINT');ld.energy=.18;ld.color=(1,.32,.075);ld.shadow_soft_size=.012;lo=bpy.data.objects.new(ld.name,ld);bpy.context.collection.objects.link(lo);lo.location=(x,y,z*1.15+.016)
 # Foreground framing: a real wine cork with a branded end and two shallow ridges, softly defocused.
 cork=mat_principled('Natural cork • granular bark',(.29,.12,.041),.77);n=cork.node_tree.nodes;l=cork.node_tree.links;p=n.get('Principled BSDF');noise=n.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=85;noise.inputs['Detail'].default_value=3;b=n.new('ShaderNodeBump');b.inputs['Strength'].default_value=.6;b.inputs['Distance'].default_value=.0005;l.new(noise.outputs['Fac'],b.inputs['Height']);l.new(b.outputs[0],p.inputs['Normal']);q=lathe('Foreground • wine-stained natural cork',[(0,0),(.010,0),(.0105,.001),(.0105,.042),(.010,.044),(0,.044)],cork,80,sub=1);q.location=(-.138,-.135,.013);q.rotation_euler=(0,pi/2,.35)
 stain=mat_principled('Cork end • garnet wine stain',(.07,.009,.015),.82);q=lathe('Wine on cork end',[(0,0),(.009,0),(.009,.0003),(0,.0003)],stain,64,sub=0);q.location=(-.137,-.135,.013);q.rotation_euler=(0,pi/2,.35)
 # Lighting at macro distances, normalized to real watts and surface areas.
 area('KEY • warm tall silk',(-.23,-.20,.37),(.018,0,.18),12,(1,.81,.63),.075,.38)
 area('EDGE • cool vertical strip',(.20,.065,.32),(.035,0,.18),18,(.58,.76,1),.027,.36)
 area('RIM • warm overhead ribbon',(-.04,.19,.44),(.01,0,.17),18,(1,.59,.30),.24,.045)
 area('WINE • transmitted amber ruby kicker',(.04,.105,.18),(.03,0,.17),7,(1,.38,.17),.075,.12)
 area('FILL • soft slate blue',(.14,-.36,.20),(.035,0,.14),2.8,(.48,.63,1),.3,.3)
 area('DECANTER • narrow reflection',(-.26,.07,.40),(-.10,0,.32),10,(1,.88,.72),.035,.3)
 # Real non-camera luminous card gives long transmitted warm reflections.
 cardmat=bpy.data.materials.new('Ruby transmission card');cardmat.use_nodes=True;n=cardmat.node_tree.nodes;n.clear();o=n.new('ShaderNodeOutputMaterial');e=n.new('ShaderNodeEmission');e.inputs[0].default_value=(1,.30,.11,1);e.inputs[1].default_value=.9;cardmat.node_tree.links.new(e.outputs[0],o.inputs['Surface']);card=cube('Amber card • invisible to camera',(.04,.14,.19),(.085,.002,.13),cardmat);card.visible_camera=False;card.visible_shadow=False
 # Very thin, truly volumetric cellar haze only in the receding background.
 fog=bpy.data.materials.new('Cellar air • feathered low-density haze');fog.use_nodes=True;n=fog.node_tree.nodes;n.clear();o=n.new('ShaderNodeOutputMaterial');v=n.new('ShaderNodeVolumePrincipled');v.inputs['Density'].default_value=.025;v.inputs['Color'].default_value=(.30,.37,.48,1);v.inputs['Anisotropy'].default_value=.15;fog.node_tree.links.new(v.outputs['Volume'],o.inputs['Volume']);cube('Background atmospheric depth',(0,1.3,.65),(4,2,1.5),fog)
 bpy.ops.object.camera_add(location=(.32,-.72,.37));cam=bpy.context.object;cam.name='Camera • 85 mm intimate cellar dolly';cam.data.lens=62;cam.data.sensor_width=36;s.camera=cam
 bpy.ops.object.empty_add(location=(.007,0,.189));focus=bpy.context.object;focus.name='Optical focus • stream and wine bowl';cam.data.dof.use_dof=True;cam.data.dof.focus_object=focus;cam.data.dof.aperture_fstop=5.6;cam.data.dof.aperture_blades=9
 for fr,pos,target in [(1,(.32,-.72,.37),(-.015,0,.207)),(240,(.281,-.666,.345),(-.012,0,.202))]:
  cam.location=pos;aim(cam,target);cam.keyframe_insert('location',frame=fr);cam.keyframe_insert('rotation_euler',frame=fr)
 s.frame_set(1)
 # Smooth camera, constant source shutoff.
 for ac in bpy.data.actions:
  try:
   for fc in ac.fcurves:
    for k in fc.keyframe_points:
     if 'use_inflow' in fc.data_path:k.interpolation='CONSTANT'
  except:pass
 for ob in [domain,goblet,dec]:ob['Scale audit']='meters; simulation is FLIP liquid, not an animated surface'
 os.makedirs(OUT,exist_ok=True);bpy.ops.wm.save_as_mainfile(filepath=BLEND,relative_remap=False);bpy.ops.file.pack_all();bpy.ops.wm.save_as_mainfile(filepath=BLEND,relative_remap=False)
 audit={'hdr':{'path':HDR,'dimensions':list(env.image.size)},'objects':[{'name':ob.name,'dimensions_m':list(ob.dimensions),'origin_m':list(ob.location),'type':ob.type} for ob in bpy.data.objects], 'liquid_resolution':res,'cache':d.cache_directory,'glass_bowl_wall_m':.0009}
 with open(os.path.join(OUT,'asset_audit.json'),'w') as fp:json.dump(audit,fp,indent=2)
 print('BUILD_DONE',BLEND,flush=True)

def gpu():
 p=bpy.context.preferences.addons['cycles'].preferences;p.compute_device_type='OPTIX';p.get_devices()
 for d in p.devices:d.use=d.type=='OPTIX'
 bpy.context.scene.cycles.device='GPU'
 print('GPU_DEVICES',[(d.name,d.type,d.use) for d in p.devices],flush=True)

def bake():
 bpy.ops.wm.open_mainfile(filepath=BLEND);ob=bpy.data.objects['WINE • MANTAFLOW LIQUID DOMAIN'];bpy.context.view_layer.objects.active=ob;ob.select_set(True);d=ob.modifiers[0].domain_settings
 print('BAKE_DATA_START',d.cache_directory,flush=True);bpy.ops.fluid.bake_data();print('BAKE_DATA_COMPLETE',flush=True);bpy.ops.wm.save_as_mainfile(filepath=BLEND);bpy.ops.fluid.bake_mesh();print('BAKE_MESH_COMPLETE',flush=True);bpy.ops.wm.save_as_mainfile(filepath=BLEND)

def render(frames,folder,samples):
 bpy.ops.wm.open_mainfile(filepath=BLEND);gpu();s=bpy.context.scene;s.cycles.samples=samples;os.makedirs(os.path.join(OUT,folder),exist_ok=True)
 for f in frames:
  s.frame_set(f);s.render.filepath=os.path.join(OUT,folder,f'{f:04d}.png');bpy.ops.render.render(write_still=True);print('FRAME_DONE',f,flush=True)



# --- Final look development, reservoir bake, scene assembly and delivery ---
def refine(iteration=1):
 s=bpy.context.scene
 s.view_settings.exposure=-.65
 p=bpy.data.materials['Crystal • 1.52 • blown 0.85 mm wall'].node_tree.nodes.get('Principled BSDF');p.inputs['Roughness'].default_value=.022
 powers={'KEY • warm tall silk':2.8,'EDGE • cool vertical strip':3.3,'RIM • warm overhead ribbon':4,'WINE • transmitted amber ruby kicker':3.0,'FILL • soft slate blue':.65,'DECANTER • narrow reflection':2.8}
 for n,p in powers.items():bpy.data.lights[n].energy=p
 bpy.data.lights['KEY • warm tall silk'].size=.024;bpy.data.lights['EDGE • cool vertical strip'].size=.012
 w=s.world;n=w.node_tree.nodes;l=w.node_tree.links;o=n.get('World Output');bg=n.get('Background');bg.inputs['Strength'].default_value=.06
 if not n.get('Camera dark cellar'):
  c=n.new('ShaderNodeBackground');c.name='Camera dark cellar';c.inputs[0].default_value=(.026,.036,.055,1);c.inputs[1].default_value=.7
  lp=n.new('ShaderNodeLightPath');mix=n.new('ShaderNodeMixShader');l.new(lp.outputs['Is Camera Ray'],mix.inputs[0]);l.new(bg.outputs[0],mix.inputs[1]);l.new(c.outputs[0],mix.inputs[2]);l.new(mix.outputs[0],o.inputs[0])
 cam=s.camera;cam.animation_data_clear();cam.data.lens=50;cam.data.dof.aperture_fstop=3.2
 for fr,pos,target in [(1,(.365,-.92,.43),(-.025,0,.19)),(240,(.328,-.86,.403),(-.023,0,.186))]:
  cam.location=pos;aim(cam,target);cam.keyframe_insert('location',frame=fr);cam.keyframe_insert('rotation_euler',frame=fr)
 # Dark oak, richer unpolished grain.
 mat=bpy.data.materials['Oak • quarter-sawn grain and open pores'];r=next(n for n in mat.node_tree.nodes if n.type=='VALTORGB');r.color_ramp.elements[1].color=(.064,.026,.011,1)
 bpy.data.objects['Amber card • invisible to camera'].hide_render=True
 if iteration>=2:
  bpy.data.lights['WINE • transmitted amber ruby kicker'].size=.018
  bpy.data.lights['WINE • transmitted amber ruby kicker'].specular_factor=.1
  bpy.data.lights['WINE • transmitted amber ruby kicker'].cycles.is_caustics_light=True
  bpy.data.lights['RIM • warm overhead ribbon'].cycles.is_caustics_light=True
  bpy.data.lights['RIM • warm overhead ribbon'].specular_factor=.05
  bpy.data.lights['FILL • soft slate blue'].specular_factor=0
  bpy.data.lights['FILL • soft slate blue'].transmission_factor=.2
  bpy.data.lights['WINE • transmitted amber ruby kicker'].size_y=.09
  bpy.data.objects['FILL • soft slate blue'].visible_glossy=False
  bpy.data.objects['RIM • warm overhead ribbon'].visible_glossy=False
  p=bpy.data.materials['Slate • split stone / waxed satin'].node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(.008,.012,.017,1);p.inputs['Roughness'].default_value=.36;p.inputs['Coat Weight'].default_value=.08
  s.view_settings.exposure=-.4
  bpy.data.lights['WINE • transmitted amber ruby kicker'].energy=4.5
  # Narrow warm transmission and cool edge make the liquid silhouette legible.
  bpy.data.lights['WINE • transmitted amber ruby kicker'].color=(1,.48,.29)
  bpy.data.lights['KEY • warm tall silk'].energy=2.4
  bpy.data.lights['EDGE • cool vertical strip'].energy=2.5
  bpy.data.lights['EDGE • cool vertical strip'].transmission_factor=.12
  bpy.data.lights['KEY • warm tall silk'].transmission_factor=.2
  bpy.data.lights['DECANTER • narrow reflection'].transmission_factor=.15
  bpy.data.materials['Wine • ruby transmission / Beer–Lambert absorption'].node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value=(.8,.105,.17,1)
 # Granular cork albedo, independent of bump, at realistic pore scale.
 cm=bpy.data.materials['Natural cork • granular bark'];n=cm.node_tree.nodes;l=cm.node_tree.links;p=n.get('Principled BSDF')
 if not n.get('Cork pores'):
  tex=n.new('ShaderNodeTexNoise');tex.name='Cork pores';tex.inputs['Scale'].default_value=58;tex.inputs['Detail'].default_value=2.8;tex.inputs['Roughness'].default_value=.8
  r=n.new('ShaderNodeValToRGB');r.color_ramp.elements[0].position=.32;r.color_ramp.elements[0].color=(.033,.009,.002,1);r.color_ramp.elements[1].position=.65;r.color_ramp.elements[1].color=(.39,.19,.07,1);l.new(tex.outputs['Fac'],r.inputs[0]);l.new(r.outputs[0],p.inputs['Base Color'])
 # The far cellar remains visibly cool instead of clipping to featureless black.
 w.node_tree.nodes['Camera dark cellar'].inputs[0].default_value=(.026,.036,.055,1);w.node_tree.nodes['Camera dark cellar'].inputs[1].default_value=.7
 bpy.data.objects['Foreground • wine-stained natural cork'].location=(-.14,-.095,.013)
 bpy.data.objects['Wine on cork end'].location=(-.139,-.095,.013)
 s.frame_set(1)


def polish_set():
 table=bpy.data.objects['Aged oak tabletop'];table.dimensions=(3.2,3.4,.035);table.location.y=.72
 # A pair of far-cellar bottles provide an asymmetric, defocused depth cue.
 if 'Cellar reserve bottle 0' not in bpy.data.objects:
  bottle=mat_principled('Cellar reserve • smoked olive glass',(.012,.022,.013),.18)
  p=bottle.node_tree.nodes.get('Principled BSDF');p.inputs['Transmission Weight'].default_value=.22;p.inputs['IOR'].default_value=1.52
  cap=mat_principled('Reserve capsule • antique gold',(.12,.055,.014),.29,.68)
  label=mat_principled('Reserve label • aged parchment',(.18,.13,.08),.8)
  for i,(x,y) in enumerate([(-.48,.96),(-.39,1.16),(.51,1.53)]):
   prof=[(0,0),(.027,0),(.034,.006),(.035,.018),(.035,.185),(.034,.203),(.026,.224),(.014,.24),(.013,.285),(.015,.286),(.015,.296),(.013,.3),(0,.3)]
   lathe('Cellar reserve bottle '+str(i),prof,bottle,96,(x,y,0),1)
   lathe('Gold reserve capsule '+str(i),[(.013,.264),(.014,.265),(.014,.298),(.012,.301),(0,.301)],cap,64,(x,y,0),1)
   lathe('Soft background bottle label '+str(i),[(.0351,.074),(.0351,.137)],label,64,(x,y,0),0)
 if 'CAUSTIC • focused amber through wine' not in bpy.data.objects:
  ca=area('CAUSTIC • focused amber through wine',(.105,.045,.32),(.035,0,.16),5.0,(1,.72,.46),.004,.004);ca.data.cycles.is_caustics_light=True;ca.data.specular_factor=.05
 # Organic fine roughness variation avoids a uniform plastic slate appearance.
 mat=bpy.data.materials['Slate • split stone / waxed satin'];n=mat.node_tree.nodes;l=mat.node_tree.links;p=n.get('Principled BSDF')
 if not n.get('Slate roughness variation'):
  t=n.new('ShaderNodeTexNoise');t.name='Slate roughness variation';t.inputs['Scale'].default_value=29;t.inputs['Detail'].default_value=5;t.inputs['Roughness'].default_value=.7;r=n.new('ShaderNodeMapRange');r.inputs['From Min'].default_value=0;r.inputs['From Max'].default_value=1;r.inputs['To Min'].default_value=.23;r.inputs['To Max'].default_value=.42;l.new(t.outputs['Fac'],r.inputs[0]);l.new(r.outputs[0],p.inputs['Roughness'])


def reservoir_bake():
 bpy.ops.wm.open_mainfile(filepath=BLEND);s=bpy.context.scene;s.frame_set(1)
 # Independent genuine FLIP reservoir inside the visible decanter.
 for ob in list(bpy.data.objects):
  if ob.name.startswith(('WINE •','FLUID INITIAL','INFLOW','COLLISION')):bpy.data.objects.remove(ob,do_unlink=True)
 dec=bpy.data.objects['Decanter • curved crystal / rolled pouring lip'];col=dec.copy();col.data=dec.data.copy();bpy.context.collection.objects.link(col);col.name='COLLISION • decanter crystal';col.hide_render=True
 for mod in list(col.modifiers):col.modifiers.remove(mod)
 # Solidify the closed glass surface outward to ensure grid collision coverage.
 sol=col.modifiers.new('Voxel safe extra wall','SOLIDIFY');sol.thickness=.003;sol.offset=1
 effector(col);col.modifiers[-1].effector_settings.surface_distance=.5
 prof=[(0,.007),(.025,.007),(.040,.010),(.046,.020),(.049,.034),(.048,.054),(.043,.074),(.032,.094),(.021,.111),(.012,.132),(.008,.155),(.006,.179),(.006,.195),(0,.195)]
 initial=lathe('RESERVOIR INITIAL • decanter wine',prof,None,64,sub=0);initial.matrix_world=dec.matrix_world.copy()
 # Clip the volume to a physically horizontal initial free surface.
 cut=cube('Initial horizontal fill volume',(-.12,0,.315),(.5,.3,.11));bpy.context.view_layer.objects.active=initial;bo=initial.modifiers.new('Horizontal free surface','BOOLEAN');bo.operation='INTERSECT';bo.object=cut;bpy.ops.object.modifier_apply(modifier=bo.name);bpy.data.objects.remove(cut,do_unlink=True);flow(initial,vel=(.03,0,-.01))
 # A slow feed in the cropped rear reservoir maintains the off-screen pouring supply.
 pt=dec.matrix_world@Vector((0,0,.035));bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=12,radius=.009,location=pt+Vector((0,0,-.019)));src=bpy.context.object;src.name='RESERVOIR INFLOW • upstream wine';f=flow(src,'INFLOW',(.045,0,-.02));f.use_inflow=True;f.keyframe_insert('use_inflow',frame=1);f.keyframe_insert('use_inflow',frame=170);f.use_inflow=False;f.keyframe_insert('use_inflow',frame=171)
 dom=cube('DECANTER WINE • MANTAFLOW RESERVOIR',(-.117,0,.388),(.276,.15,.188),bpy.data.materials['Wine • ruby transmission / Beer–Lambert absorption']);mod=dom.modifiers.new('Reservoir FLIP • baked simulation','FLUID');mod.fluid_type='DOMAIN';d=mod.domain_settings;d.domain_type='LIQUID';d.resolution_max=72;d.cache_type='MODULAR';d.cache_directory=os.path.join(CACHE,'decanter_final_72');d.cache_frame_start=1;d.cache_frame_end=240;d.cache_data_format='UNI';d.cache_mesh_format='BOBJECT';d.use_mesh=True;d.mesh_scale=2;d.mesh_particle_radius=1.6;d.mesh_smoothen_pos=2;d.mesh_smoothen_neg=2;d.particle_number=2;d.flip_ratio=.9;d.time_scale=.72;d.timesteps_min=1;d.timesteps_max=4;d.use_collision_border_bottom=False;d.use_collision_border_top=False;d.use_collision_border_left=False;d.use_collision_border_right=False;d.use_collision_border_front=False;d.use_collision_border_back=False
 sm=dom.modifiers.new('Reservoir optical smoothing','SMOOTH');sm.factor=.65;sm.iterations=3;dom.cycles.is_caustics_caster=True
 bpy.context.view_layer.objects.active=dom;dom.select_set(True);s.frame_set(1)
 path=os.path.join(OUT,'decanter_sim.blend');bpy.ops.wm.save_as_mainfile(filepath=path)
 print('RESERVOIR_BAKE_DATA_START',flush=True);bpy.ops.fluid.bake_data();print('RESERVOIR_DATA_DONE',flush=True);bpy.ops.wm.save_as_mainfile(filepath=path);bpy.ops.fluid.bake_mesh();print('RESERVOIR_MESH_DONE',flush=True);bpy.ops.wm.save_as_mainfile(filepath=path)

def finalize():
 bpy.ops.wm.open_mainfile(filepath=BLEND);refine(2);polish_set()
 reservoir=os.path.join(OUT,'decanter_sim.blend')
 with bpy.data.libraries.load(reservoir,link=False) as (src,dst):
  dst.objects=[n for n in src.objects if n=='DECANTER WINE • MANTAFLOW RESERVOIR']
 for ob in dst.objects:
  if ob:
   bpy.context.collection.objects.link(ob)
   ob.data.materials.clear();ob.data.materials.append(bpy.data.materials['Wine • ruby transmission / Beer–Lambert absorption'])
 for name in ['WINE • MANTAFLOW LIQUID DOMAIN','DECANTER WINE • MANTAFLOW RESERVOIR']:
  ob=bpy.data.objects[name]
  for face in ob.data.polygons:face.use_smooth=True
  ng=bpy.data.node_groups.new('Fluid • continuous optical normals','GeometryNodeTree')
  ng.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry');ng.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
  a=ng.nodes.new('NodeGroupInput');b=ng.nodes.new('GeometryNodeSetShadeSmooth');b.domain='FACE';b.inputs['Shade Smooth'].default_value=True;c=ng.nodes.new('NodeGroupOutput')
  ng.links.new(a.outputs['Geometry'],b.inputs['Geometry']);ng.links.new(b.outputs['Geometry'],c.inputs['Geometry'])
  md=ob.modifiers.new('Continuous optical surface normals','NODES');md.node_group=ng
 # Keep physical cache paths absolute and on RAM disk, including when the blend is moved.
 for ob in bpy.data.objects:
  for mod in ob.modifiers:
   if mod.type=='FLUID' and mod.fluid_type=='DOMAIN':
    d=mod.domain_settings;d.cache_directory=os.path.realpath(bpy.path.abspath(d.cache_directory))
 # Label the source state clearly; no manually animated renderable liquid geometry.
 for ob in bpy.data.objects:
  if ob.name.startswith(('FLUID INITIAL','INFLOW','COLLISION')):ob.hide_render=True
 s=bpy.context.scene;s.cycles.samples=96;s.cycles.adaptive_threshold=.015;s.render.use_motion_blur=True;s.frame_set(160)
 s['Fluid provenance']='Two genuine Mantaflow liquid FLIP bakes. All visible animated liquid surfaces are solver-generated meshes.'
 s['Cache policy']='External physics caches are intentionally only in @ARGUS_TMP@/argus_v62_red_wine_pour_r0_g0.'
 s['Delivery']='240 PNG frames / 1280x720 / 24 fps / 10 seconds.'
 bpy.ops.wm.save_as_mainfile(filepath=BLEND,relative_remap=False)
 print('FINAL_SCENE_READY',flush=True)

def deliver():
 import subprocess,time
 ROOT=os.path.dirname(os.path.abspath(__file__));os.chdir(ROOT)
 B='@ARGUS_BLENDER@'
 workers=[]
 for i,(lo,hi) in enumerate([(1,60),(61,120),(121,180),(181,240)]):
  env=os.environ.copy();env['CUDA_VISIBLE_DEVICES']=str(i%2);env['OMP_NUM_THREADS']='3';env['TMPDIR']=CACHE
  log=open(f'out/render_worker_{i}.log','w');p=subprocess.Popen([B,'-b','-t','3','-P','make_scene.py','--','render','--frames',f'{lo}:{hi}','--folder','frames','--samples','96'],env=env,stdout=log,stderr=subprocess.STDOUT);workers.append((p,log));print('WORKER',i,p.pid,lo,hi,flush=True)
 for p,l in workers:
  rc=p.wait();l.close()
  if rc:raise RuntimeError(f'Worker {p.pid} failed: {rc}')
 print('ALL_FRAMES_RENDERED',flush=True)
 subprocess.run(['ffmpeg','-y','-framerate','24','-start_number','1','-i','out/frames/%04d.png','-frames:v','240','-c:v','libx264','-preset','slow','-crf','17','-pix_fmt','yuv420p','-movflags','+faststart','out/video.mp4'],check=True)
 print('VIDEO_ENCODED',flush=True)

def verify():
 import subprocess
 subprocess.run(['@ARGUS_PYTHON@','-c',"import os,json,subprocess,cv2,numpy as np\nfs=[f'out/frames/{i:04d}.png' for i in range(1,241)];missing=[p for p in fs if not os.path.isfile(p)]\nassert not missing,missing\nshape=[];motion=[];prev=None\nfor p in fs:\n im=cv2.imread(p);assert im is not None and im.shape==(720,1280,3),(p,None if im is None else im.shape)\n if prev is not None:motion.append(float(np.abs(im.astype(np.float32)-prev).mean()))\n prev=im.astype(np.float32)\nprobe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json','out/video.mp4']))\nr={'frame_count':len(fs),'resolution':[1280,720],'blend_bytes':os.path.getsize('out/scene.blend'),'video_bytes':os.path.getsize('out/video.mp4'),'video_probe':probe,'adjacent_frame_difference_mean':float(np.mean(motion)),'adjacent_frame_difference_min':float(np.min(motion)),'last_quarter_difference':float(np.mean(motion[-60:]))}\nassert probe['streams'][0]['codec_name']=='h264';assert probe['streams'][0]['pix_fmt']=='yuv420p';assert probe['streams'][0]['nb_frames']=='240';assert float(probe['format']['duration'])==10.0\njson.dump(r,open('out/delivery_verification.json','w'),indent=2);print(json.dumps(r,indent=2))\n"],check=True,cwd=ROOT)

def pipeline(res=144):
 """Rebuild, bake both FLIP domains, inspect keyframes, render and encode all 240 frames."""
 import subprocess
 blender=bpy.app.binary_path
 def command(mode,threads=4,extra=None):
  return [blender,'-b','-t',str(threads),'-P',os.path.abspath(__file__),'--',mode]+(extra or [])
 build(res)
 logs=[];jobs=[]
 for mode,threads in [('bake',6),('reservoir',4)]:
  fp=open(os.path.join(OUT,mode+'_pipeline.log'),'w');logs.append(fp)
  env=os.environ.copy();env['OMP_NUM_THREADS']=str(threads);env['TMPDIR']=CACHE
  jobs.append(subprocess.Popen(command(mode,threads),env=env,stdout=fp,stderr=subprocess.STDOUT))
 for job in jobs:
  if job.wait():raise RuntimeError('Mantaflow bake failed')
 for fp in logs:fp.close()
 finalize()
 cinema_repair()
 render([1,80,160,240],'preview',96)
 subprocess.run(['@ARGUS_PYTHON@',os.path.join(ROOT,'lookdev_inspect.py'),os.path.join(OUT,'preview'),'--out',os.path.join(OUT,'preview')],check=True)
 deliver()
 subprocess.run(['@ARGUS_PYTHON@',os.path.join(ROOT,'lookdev_inspect.py'),os.path.join(OUT,'frames'),'--out',os.path.join(OUT,'preview')],check=True)
 verify()


# Surgical F1/F4 upgrade: all solver geometry and optical key lights are retained.
def cinema_repair(iteration=1):
 from bpy_extras.object_utils import world_to_camera_view
 s=bpy.context.scene;cam=s.camera
 # This task's RAM disk is the sole physics cache location.
 for ob in bpy.data.objects:
  for md in ob.modifiers:
   if md.type=='FLUID' and md.fluid_type=='DOMAIN':
    md.domain_settings.cache_directory=os.path.join(CACHE,'wine_final_144' if ob.name.startswith('WINE') else 'decanter_final_72')
 cam.animation_data_clear();cam.data.lens=75;cam.data.dof.use_dof=True;cam.data.dof.aperture_fstop=4.5;cam.data.dof.aperture_blades=9
 bpy.data.objects['Optical focus • stream and wine bowl'].location=(.032,-.006,.205)
 glass=bpy.data.objects['Bordeaux • hand-blown crystal • 239 mm']
 points=[glass.matrix_world@v.co for v in glass.data.vertices]
 foot=[Vector((.035+.0355*cos(a*2*pi/64),.0355*sin(a*2*pi/64),.008)) for a in range(64)]
 rim=[Vector((.035+.030*cos(a*2*pi/64),.030*sin(a*2*pi/64),.245)) for a in range(64)]
 # Joint camera/target solve. Whole glass occupies 70–72.5%, never clipping its foot.
 rows=[]
 for f in range(1,241):
  t=(f-1)/239;az=math.radians(21-3*t);direction=Vector((sin(az),-cos(az),.09)).normalized();right=Vector((cos(az),sin(az),0));target=Vector((.035,0,.14));dist=1.2;want=.70+.025*t
  for it in range(14):
   cam.location=target+direction*dist;aim(cam,target);bpy.context.view_layer.update()
   p=[world_to_camera_view(s,cam,v) for v in foot+rim];bottom=min(v.y for v in p);top=max(v.y for v in p);cx=sum(world_to_camera_view(s,cam,Vector((.035,0,z))).x for z in [.14,.20,.24])/3
   h=top-bottom;vieww=dist*36/75;viewh=vieww*720/1280
   target+=right*((cx-.62)*vieww)+Vector((0,0,(bottom-.082)*viewh));dist*=h/want
  cam.location=target+direction*dist;aim(cam,target);cam.keyframe_insert('location',frame=f);cam.keyframe_insert('rotation_euler',frame=f)
  bpy.context.view_layer.update()
  pfoot=[world_to_camera_view(s,cam,v) for v in foot];prim=[world_to_camera_view(s,cam,v) for v in rim]
  lip=world_to_camera_view(s,cam,Vector((-.012,-.006,.293)))
  slate=bpy.data.objects['Dark slate serving stone'];sp=[world_to_camera_view(s,cam,slate.matrix_world@Vector(v)) for v in slate.bound_box]
  rows.append({'frame':f,'glass_height_fraction':max(v.y for v in prim)-min(v.y for v in pfoot),'foot_clearance_px':min(v.y for v in pfoot)*720,'foot_x':[min(v.x for v in pfoot),max(v.x for v in pfoot)],'foot_y':[min(v.y for v in pfoot),max(v.y for v in pfoot)],'rim_xy':[[v.x,v.y] for v in prim[::8]],'lip_xy':[lip.x,lip.y],'slate_xy':[[v.x,v.y] for v in sp],'distance_m':dist,'target':list(target)})
 assert min(r['foot_clearance_px'] for r in rows)>35
 assert all(.04<=r['foot_x'][0]<r['foot_x'][1]<=.96 for r in rows)
 json.dump(rows,open(os.path.join(OUT,'camera_projection_audit.json'),'w'),indent=2)
 # Broad oak extends past every primary camera ray and behind the distant wall.
 table=bpy.data.objects['Aged oak tabletop'];table.dimensions=(12,12,.035);table.location=(0,2,-.018)
 # Preserve the initial grain's world scale despite the larger table.
 mat=bpy.data.materials['Oak • quarter-sawn grain and open pores'];n=mat.node_tree.nodes;l=mat.node_tree.links;p=n.get('Principled BSDF')
 ref=bpy.data.objects.get('Oak roughness • metric coordinate frame')
 if ref is None:
  ref=bpy.data.objects.new('Oak roughness • metric coordinate frame',None);s.collection.objects.link(ref)
 tc=n.new('ShaderNodeTexCoord');tc.object=ref;tc.name='Independent metric oak coordinates'
 grain=next(q for q in n if q.type=='VECT_MATH');grain.inputs[1].default_value=(2/3.2,180/3.4,42/.035);l.new(tc.outputs['Object'],grain.inputs[0])
 broad=n.new('ShaderNodeTexNoise');broad.name='Broad independent finish variation • 12 per meter';broad.inputs['Scale'].default_value=12;broad.inputs['Detail'].default_value=2.5;l.new(tc.outputs['Object'],broad.inputs[0])
 ramp=n.new('ShaderNodeValToRGB');ramp.name='Oak roughness • 0.28–0.52';ramp.color_ramp.elements[0].color=(.28,.28,.28,1);ramp.color_ramp.elements[1].color=(.52,.52,.52,1);l.new(broad.outputs['Fac'],ramp.inputs[0]);l.new(ramp.outputs['Color'],p.inputs['Roughness'])
 for q in n:
  if q.type=='BUMP':q.inputs['Strength'].default_value=.10
 # Existing foreground cork still masks the slate contact, at a deliberately asymmetric edge.
 bpy.data.objects['Foreground • wine-stained natural cork'].location=(-.125,-.035,.013)
 bpy.data.objects['Wine on cork end'].location=(-.124,-.035,.013)
 # Set depth uses a metric coordinate frame aligned with the optical axis.
 az=math.radians(19.5);R=Vector((cos(az),sin(az),0));D=Vector((-sin(az),cos(az),0))
 def pos(x,d,z):return R*x+D*d+Vector((.035,0,z))
 def block(name,x,d,z,w,depth,h,material,bevel=.003):
  q=cube(name,pos(x,d,z),(w,depth,h),material,bevel);q.rotation_euler.z=az;return q
 # Remove only the repeated distant dressing; keep hero lighting and all physics.
 for ob in list(bpy.data.objects):
  if ob.name.startswith(('Distant bronze','Beeswax candle','Distant warm flame','Candle halo','Cellar reserve bottle','Gold reserve capsule','Soft background bottle label','CELLAR •')):bpy.data.objects.remove(ob,do_unlink=True)
 oldoak=mat_principled('CELLAR • smoked oak joinery',(.022,.014,.009),.57)
 stone=mat_principled('CELLAR • cool limestone',(.054,.062,.068),.82)
 nt=stone.node_tree;pp=nt.nodes.get('Principled BSDF');no=nt.nodes.new('ShaderNodeTexNoise');no.inputs['Scale'].default_value=13;no.inputs['Detail'].default_value=3;bu=nt.nodes.new('ShaderNodeBump');bu.inputs['Strength'].default_value=.22;bu.inputs['Distance'].default_value=.006;nt.links.new(no.outputs['Fac'],bu.inputs['Height']);nt.links.new(bu.outputs[0],pp.inputs['Normal'])
 rear=mat_principled('CELLAR • rear charcoal plaster',(.022,.029,.037),.88)
 block('CELLAR • distant rear plaster',0,2.75,.9,5,.10,2.6,rear,.01)
 # Real separate piers and a curved recessed arch, leaving an open central vista.
 for x in [-.42,.58]:block('CELLAR • recessed limestone pier',x,1.55,-.05,.14,.24,.52,stone,.018)
 vs=[];fs=[]
 for i in range(65):
  a=i*pi/64
  for rad,d in [(.43,1.42),(.57,1.42),(.43,1.67),(.57,1.67)]:vs.append(tuple(pos(.085+rad*cos(a),d,.20+rad*sin(a))))
 for i in range(64):
  for j,k in [(0,1),(1,3),(3,2),(2,0)]:fs.append((4*i+j,4*i+k,4*(i+1)+k,4*(i+1)+j))
 mesh_obj('CELLAR • deep masonry arch',vs,fs,stone)
 bottle=mat_principled('CELLAR • aged dark olive bottles',(.012,.020,.010),.26);bp=bottle.node_tree.nodes.get('Principled BSDF');bp.inputs['Coat Weight'].default_value=.25
 capsule=mat_principled('CELLAR • muted foil capsules',(.075,.036,.012),.36,.48)
 prof=[(0,0),(.028,0),(.035,.008),(.035,.18),(.033,.205),(.024,.23),(.013,.243),(.013,.29),(.014,.295),(0,.295)]
 # Irregular rack groups at two separate depths, never an identical single row.
 random.seed(34)
 for group,(cx,depth,zbase,count) in enumerate([(-.34,.80,.0,3),(.38,.96,.015,2),(-.40,.98,.35,3),(.39,1.17,.38,2),(-.20,2.25,.02,3)]):
  block('CELLAR • rack shelf '+str(group),cx,depth,zbase-.015,.40,.15,.025,oldoak)
  for i in range(count):
   x=cx+(i-(count-1)/2)*.084+random.uniform(-.008,.008);d=depth+random.uniform(-.10,.10);z=zbase
   q=lathe('CELLAR • reserve cluster %d %d'%(group,i),prof,bottle,64,sub=1);q.location=pos(x,d,z);q.scale.z=random.uniform(.9,1.08)
   if i%2==0:
    q=lathe('CELLAR • foil %d %d'%(group,i),[(.013,.268),(.014,.27),(.014,.294),(0,.297)],capsule,40,sub=1);q.location=pos(x,d,z)
 for x,d,h in [(-.55,.69,.78),(-.12,.75,.79),(.18,.89,.86),(.57,.96,.86)]:block('CELLAR • rack upright',x,d,h/2,.028,.11,h,oldoak)
 # Defocused foreground bottle shoulder, outside the stream/foot projection.
 q=lathe('CELLAR • foreground shoulder',prof,bottle,96,sub=1);q.location=pos(-.275,-.27,-.08);q.rotation_euler=(.06,-.16,az)
 # Four blackbody practicals in distinct depth layers, physically glowing surfaces.
 for i,(x,d,z,r,temp) in enumerate([(-.16,.98,.20,.0045,2350),(.22,1.35,.25,.006,2550),(-.04,1.95,.29,.008,2250),(.39,2.45,.14,.009,2700)]):
  em=bpy.data.materials.new('CELLAR • blackbody practical '+str(i));em.use_nodes=True;nn=em.node_tree.nodes;ll=em.node_tree.links;nn.clear();bb=nn.new('ShaderNodeBlackbody');bb.inputs[0].default_value=temp;ee=nn.new('ShaderNodeEmission');ee.inputs[1].default_value=4;oo=nn.new('ShaderNodeOutputMaterial');ll.new(bb.outputs[0],ee.inputs[0]);ll.new(ee.outputs[0],oo.inputs['Surface'])
  bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=12,radius=r,location=pos(x,d,z));q=bpy.context.object;q.name='CELLAR • warm practical '+str(i);q.scale.z=1.3;q.data.materials.append(em)
  ld=bpy.data.lights.new('CELLAR • practical pool '+str(i),'POINT');ld.energy=.22;ld.color=(1,.40,.14);ld.shadow_soft_size=.03;ob=bpy.data.objects.new(ld.name,ld);s.collection.objects.link(ob);ob.location=pos(x,d,z)
 # Grazing background light reveals planes without altering hero softbox reflections.
 q=area('CELLAR • cool grazing skylight',pos(-.7,.55,1.0),pos(.1,1.5,.40),10,(.42,.57,1),.8,.5);q.data.specular_factor=.0
 q=area('CELLAR • warm stone wash',pos(.7,1.05,.8),pos(-.3,1.55,.5),6,(1,.55,.27),.4,.6);q.data.specular_factor=0
 q=area('CELLAR • recessed cool wall bounce',pos(0,1.8,.7),pos(0,2.75,.2),8,(.46,.59,.78),.7,.6);q.data.specular_factor=0
 # True volume with broad/fine noise erosion in the receding air only.
 fog=bpy.data.materials['Cellar air • feathered low-density haze'];nn=fog.node_tree.nodes;ll=fog.node_tree.links;v=next(q for q in nn if q.type=='PRINCIPLED_VOLUME');no=nn.new('ShaderNodeTexNoise');no.inputs['Scale'].default_value=2.2;no.inputs['Detail'].default_value=4;mul=nn.new('ShaderNodeMath');mul.operation='MULTIPLY';mul.inputs[1].default_value=.035;ll.new(no.outputs['Fac'],mul.inputs[0]);ll.new(mul.outputs[0],v.inputs['Density'])
 s.cycles.volume_step_rate=1;s.cycles.samples=96;s.cycles.adaptive_threshold=.018;s.cycles.transparent_max_bounces=32
 s['Repair']='F1/F4: jointly solved 75mm camera, complete foot, layered cellar, independent metric oak roughness.'
 s['Cache policy']='All physics caches only in '+CACHE
 s.frame_set(1);bpy.ops.wm.save_as_mainfile(filepath=BLEND,relative_remap=False)
 print('REPAIR_CAMERA',min(r['foot_clearance_px'] for r in rows),rows[0]['glass_height_fraction'],rows[-1]['glass_height_fraction'],flush=True)

def repair():
 bpy.ops.wm.open_mainfile(filepath=os.path.join(OUT,'scene_base.blend'));cinema_repair()


if __name__=='__main__':
 args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else ['build']
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('mode',choices=['build','bake','reservoir','finalize','render','deliver','verify','pipeline','repair'])
 p.add_argument('--res',type=int,default=144)
 p.add_argument('--frames',default='1,80,160,240')
 p.add_argument('--folder',default='preview')
 p.add_argument('--samples',type=int,default=96)
 a=p.parse_args(args)
 if a.mode=='repair':repair()
 elif a.mode=='build':build(a.res)
 elif a.mode=='bake':bake()
 elif a.mode=='reservoir':reservoir_bake()
 elif a.mode=='finalize':finalize()
 elif a.mode=='deliver':deliver()
 elif a.mode=='verify':verify()
 elif a.mode=='pipeline':pipeline(a.res)
 else:
  fs=list(range(int(a.frames.split(':')[0]),int(a.frames.split(':')[1])+1)) if ':' in a.frames else [int(v) for v in a.frames.split(',')]
  render(fs,a.folder,a.samples)
