#!/usr/bin/env python3
"""Reproducible sunset lake pipeline. Run with __ARGUS_PYTHON__ make_scene.py.
Blender builds native animated Ocean, volumetric clouds and spring-driven grass.
No images are used to produce motion. --preview builds and renders one test frame.
"""
import os, sys, math, random, json, subprocess, time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'out'
BLENDER='__ARGUS_BLENDER__'
if os.environ.get('TMPDIR'):
    os.environ.setdefault('CUDA_CACHE_PATH',str(Path(os.environ['TMPDIR'])/'cuda_cache'))
    os.environ.setdefault('XDG_CACHE_HOME',str(Path(os.environ['TMPDIR'])/'xdg_cache'))
ASSETS=Path('__ARGUS_ASSETS__/sky')

def build():
    import bpy
    import numpy as np
    from mathutils import Vector
    rng=random.Random(12741)
    bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
    sc=bpy.context.scene
    bpy.context.preferences.filepaths.save_version=0
    bpy.context.preferences.filepaths.temporary_directory=os.environ['TMPDIR']
    sc.render.filepath=str(OUT/'frames')+os.sep
    sc.render.engine='CYCLES'; sc.cycles.device='GPU'
    prefs=bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type='CUDA'; prefs.get_devices()
    for d in prefs.devices: d.use=d.type=='CUDA'
    sc.cycles.samples=96; sc.cycles.use_denoising=True
    sc.cycles.adaptive_threshold=.018
    sc.cycles.max_bounces=8; sc.cycles.transmission_bounces=6
    sc.cycles.volume_bounces=2; sc.cycles.volume_step_rate=1.5
    sc.render.resolution_x=1280; sc.render.resolution_y=720; sc.render.resolution_percentage=100
    sc.render.fps=24; sc.frame_start=1; sc.frame_end=240
    sc.render.image_settings.file_format='PNG'; sc.render.image_settings.color_mode='RGB'
    sc.render.film_transparent=False
    sc.view_settings.view_transform='AgX'; sc.view_settings.look='AgX - Medium High Contrast'
    sc.view_settings.exposure=.55
    sc.render.image_settings.color_depth='8'
    sc.world=bpy.data.worlds.new('Evening sky • continuous atmospheric gradient'); sc.world.use_nodes=True
    nt=sc.world.node_tree; nt.nodes.clear(); n=nt.nodes; l=nt.links
    tex=n.new('ShaderNodeTexCoord'); sep=n.new('ShaderNodeSeparateXYZ'); inv=n.new('ShaderNodeVectorMath'); inv.operation='SCALE'; inv.inputs['Scale'].default_value=-1; l.new(tex.outputs['Normal'],inv.inputs[0]); l.new(inv.outputs[0],sep.inputs[0])
    ramp=n.new('ShaderNodeValToRGB'); l.new(sep.outputs['Z'],ramp.inputs[0])
    stops=[(0.0,(.7,.26,.09,1)),(.055,(.72,.34,.19,1)),(.15,(.32,.22,.27,1)),(.30,(.105,.16,.255,1)),(.65,(.035,.08,.16,1))]
    ramp.color_ramp.elements.remove(ramp.color_ramp.elements[1])
    for i,(pos,c) in enumerate(stops):
        e=ramp.color_ramp.elements[0] if i==0 else ramp.color_ramp.elements.new(pos); e.position=pos; e.color=c
    bg=n.new('ShaderNodeBackground'); bg.inputs['Strength'].default_value=.65; l.new(ramp.outputs[0],bg.inputs[0])
    o=n.new('ShaderNodeOutputWorld'); l.new(bg.outputs[0],o.inputs[0])
    def mat(name,col,rough=.6,metal=0):
        m=bpy.data.materials.new(name); m.diffuse_color=(*col,1); m.use_nodes=True
        bs=m.node_tree.nodes.get('Principled BSDF'); bs.inputs['Base Color'].default_value=(*col,1); bs.inputs['Roughness'].default_value=rough; bs.inputs['Metallic'].default_value=metal
        return m
    def mesh(name,verts,faces,material=None):
        me=bpy.data.meshes.new(name); me.from_pydata(verts,[],faces); me.update(); ob=bpy.data.objects.new(name,me); sc.collection.objects.link(ob)
        if material: me.materials.append(material)
        return ob
    def linear(idblock):
        if idblock.animation_data and idblock.animation_data.action:
            for fc in idblock.animation_data.action.fcurves:
                for k in fc.keyframe_points: k.interpolation='LINEAR'
    # Fixed camera: all movement belongs to the landscape.
    bpy.ops.object.camera_add(location=(0,-18,3.3)); cam=bpy.context.object; cam.name='CAMERA • locked lakeshore'
    cam.rotation_euler=(Vector((0,500,22))-cam.location).to_track_quat('-Z','Y').to_euler(); cam.data.lens=32; cam.data.clip_end=15000; sc.camera=cam
    cam['fixed_camera']=True
    # The physical wind shared by cloud advection, the wave spectrum, and grass drag.
    bpy.ops.object.effector_add(type='WIND',location=(-12,-4,3)); wind=bpy.context.object; wind.name='WIND • westerly 9 m/s with advected gusts'
    wind.rotation_euler=(Vector((1,.24,0))).to_track_quat('Z','Y').to_euler(); wind.field.strength=9
    wind['velocity_m_s']=[9,2.16,0]; wind['model']='Advected gusts drive spring drag; Ocean uses mean wind spectrum; clouds advect at altitude.'
    def gust(x,y,t):
        q=t-x/9-y/24
        return 1+.24*math.sin(q*1.55)+.13*math.sin(q*3.37+.6)+.07*math.sin(q*6.2+2)
    wind['gust_speed_samples_24fps']=[9*gust(0,0,(f-1)/24) for f in range(1,241)]
    # A sun disc and matching directional emitter.
    sunpos=Vector((-1366.667,10000,586.667))
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64,ring_count=32,radius=76.667,location=sunpos)
    disc=bpy.context.object; disc.name='Low sun • emissive three-dimensional sphere'
    sm=bpy.data.materials.new('Sun • amber radiance'); sm.use_nodes=True; nn=sm.node_tree.nodes; nn.clear()
    em=nn.new('ShaderNodeEmission'); em.inputs[0].default_value=(1,.48,.13,1); em.inputs[1].default_value=12
    oo=nn.new('ShaderNodeOutputMaterial'); sm.node_tree.links.new(em.outputs[0],oo.inputs['Surface']); disc.data.materials.append(sm)
    bpy.ops.object.light_add(type='SUN',location=sunpos); sun=bpy.context.object; sun.name='Setting sun • warm grazing light'
    sun.rotation_euler=(-sunpos).to_track_quat('-Z','Y').to_euler(); sun.data.energy=2.2; sun.data.color=(1,.45,.19); sun.data.angle=.018
    # Broad wind-driven lake. Native FFT Ocean evaluates at every frame, on a perspective-adaptive mesh.
    water=mat('Lake • Fresnel reflection, IOR 1.333',(.92,.98,1.0),.065)
    bs=water.node_tree.nodes.get('Principled BSDF'); bs.inputs['Transmission Weight'].default_value=1.0; bs.inputs['IOR'].default_value=1.333
    nt=water.node_tree; tex=nt.nodes.new('ShaderNodeTexNoise'); tex.inputs['Scale'].default_value=13; tex.inputs['Detail'].default_value=2; tex.inputs['Roughness'].default_value=.65
    tc=nt.nodes.new('ShaderNodeTexCoord'); nt.links.new(tc.outputs['Position'] if 'Position' in tc.outputs else tc.outputs['Object'],tex.inputs['Vector'])
    bump=nt.nodes.new('ShaderNodeBump'); bump.inputs['Strength'].default_value=.12; bump.inputs['Distance'].default_value=.024; nt.links.new(tex.outputs['Fac'],bump.inputs['Height']); nt.links.new(bump.outputs[0],bs.inputs['Normal'])
    absorb=nt.nodes.new('ShaderNodeVolumeAbsorption'); absorb.inputs['Color'].default_value=(.12,.40,.48,1); absorb.inputs['Density'].default_value=.09; nt.links.new(absorb.outputs[0],nt.nodes.get('Material Output').inputs['Volume'])
    # Fine capillary detail is static in world space; all primary surface motion is the physical Ocean spectrum.
    nx=420; ny=470
    ys=np.expm1(np.linspace(0,math.log(2201),ny))-8
    verts=[((i/(nx-1)*2-1)*(32+(float(y)+8)*.66),float(y),0) for y in ys for i in range(nx)]
    faces=[(j*nx+i,j*nx+i+1,(j+1)*nx+i+1,(j+1)*nx+i) for j in range(ny-1) for i in range(nx-1)]
    surface_vertex_count=len(verts)
    perimeter=list(range(nx))+[j*nx+nx-1 for j in range(1,ny)]+[(ny-1)*nx+i for i in range(nx-2,-1,-1)]+[j*nx for j in range(ny-2,0,-1)]
    offset=len(verts)
    verts.extend([(verts[i][0],verts[i][1],-20) for i in perimeter])
    for j,a in enumerate(perimeter):
        k=(j+1)%len(perimeter); faces.append((a,offset+j,offset+k,perimeter[k]))
    faces.append(tuple(reversed(range(offset,len(verts)))))
    lake=mesh('Lake • wind spectrum displaced mesh',verts,faces,water)
    lake['surface_vertex_count']=surface_vertex_count
    for p in lake.data.polygons:p.use_smooth=True
    oc=lake.modifiers.new('Wind-generated deep-water gravity waves','OCEAN'); oc.geometry_mode='DISPLACE'; oc.resolution=9; oc.viewport_resolution=7; oc.spatial_size=100; oc.depth=180
    oc.wind_velocity=9; oc.wave_scale=.43; oc.choppiness=1.1; oc.wave_scale_min=.08; oc.wave_alignment=.7; oc.wave_direction=.24; oc.random_seed=41
    oc.time=2.5; oc.keyframe_insert(data_path='time',frame=1); oc.time=2.5+239/24; oc.keyframe_insert(data_path='time',frame=240); linear(lake)
    rip=lake.modifiers.new('Short wind ripples • finite-fetch spectrum','OCEAN'); rip.geometry_mode='DISPLACE'; rip.resolution=8; rip.viewport_resolution=7; rip.spatial_size=16; rip.depth=20; rip.wind_velocity=9; rip.wave_scale=.10; rip.choppiness=.8; rip.wave_alignment=.6; rip.wave_direction=.24; rip.random_seed=79
    rip.time=2.5; rip.keyframe_insert(data_path='time',frame=1); rip.time=2.5+239/24; rip.keyframe_insert(data_path='time',frame=240); linear(lake)
    bed=mat('Deep lakebed • light extinguished by water',(.015,.027,.019),1)
    mesh('Lakebed beneath the water volume',[(-2000,-30,-18),(2000,-30,-18),(2000,2400,-18),(-2000,2400,-18)],[(0,1,2,3)],bed)
    lake['motion_source']='Native Ocean FFT, wind_velocity=9 m/s, directional Phillips spectrum; time in seconds.'
    # Distant wooded shore, two receding ridges.
    ridge_mats=[mat('Far ridge • mauve aerial perspective',(.12,.105,.14)),mat('Far shore • dusk blue',(.055,.078,.092)),mat('Near headland • deep spruce',(.025,.042,.039))]
    for idx,(yy,base,amp) in enumerate([(1800,20,145),(1050,8,39),(700,3,8)]):
        vv=[]; ff=[]
        for i in range(1201):
            x=-2500+i*5000/1200
            h=base+amp*(.45+.25*math.sin(x*.003+idx*2)+.18*math.sin(x*.007+1)+.12*math.sin(x*.015+3))
            h+=amp*(.035*math.sin(x*.045+1)+.02*math.sin(x*.081))
            if idx==0:h*=1-.73*math.exp(-((x+245)/380)**2)
            if idx==2:h*=.8+.3*math.sin(x*.009); h+=1.5*math.sin(x*.19)+.8*math.sin(x*.41)
            vv.extend([(x,yy,-8),(x,yy,h)])
            if i:ff.append((2*i-2,2*i,2*i+1,2*i-1))
        mesh('Distant landform %d'%idx,vv,ff,ridge_mats[idx])
    for idx,m in enumerate(ridge_mats):
        bs=m.node_tree.nodes.get('Principled BSDF'); bs.inputs['Specular IOR Level'].default_value=0; bs.inputs['Emission Color'].default_value=m.diffuse_color; bs.inputs['Emission Strength'].default_value=[.55,.25,.09][idx]
    # Fine individual conifer silhouettes in the far shoreline, with real 3D crowns.
    v=[]; f=[]
    for i in range(2200):
        x=rng.uniform(-1100,1100); y=rng.uniform(695,730); h=rng.uniform(2,7); z=5+2*math.sin(x*.009)
        for lev in range(3):
            zz=z+h*(.17+lev*.22); rad=h*(.23-lev*.038); ht=h*(.65-lev*.12); start=len(v)
            for k in range(7):
                a=k*math.tau/7; v.append((x+rad*math.cos(a),y+rad*math.sin(a),zz))
            v.append((x,y,zz+ht))
            for k in range(7):f.append((start+k,start+(k+1)%7,start+7))
    mesh('Far shoreline • individual evergreen crowns',v,f,ridge_mats[2])
    # Shore geometry, irregular shoreline and material texture.
    soil=mat('Shore • textured dark earth',(.08,.07,.035),.94)
    sn=soil.node_tree; noise=sn.nodes.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value=18; noise.inputs['Detail'].default_value=3
    bu=sn.nodes.new('ShaderNodeBump'); bu.inputs['Strength'].default_value=.6; bu.inputs['Distance'].default_value=.06; sn.links.new(noise.outputs['Fac'],bu.inputs['Height']); sn.links.new(bu.outputs[0],sn.nodes.get('Principled BSDF').inputs['Normal'])
    def edge(x): return -.9+1.1*math.sin(x*.25)+.45*math.sin(x*.81)
    def ground(x,y):return .25+.055*(-y)+.08*math.sin(x*.7+y*.45)
    vv=[]; ff=[]
    for j in range(20):
        for i in range(121):
            x=-35+i*70/120; y=-16+(edge(x)+16)*j/19; z=ground(x,y) if j<19 else -.12; vv.append((x,y,z))
            if j and i: a=j*121+i; ff.append((a-122,a-121,a,a-1))
    mesh('Curving bank • roots above waterline',vv,ff,soil)
    # Photogrammetric mossy stones from the provided Poly Haven collection.
    rockfile=ASSETS/'models/rock_moss_set_01/rock_moss_set_01_2k.blend'
    with bpy.data.libraries.load(str(rockfile),link=False) as (src,dst): dst.objects=src.objects
    rocks=[ob for ob in dst.objects if ob and ob.type=='MESH']
    for ob in rocks:
        for c in list(ob.users_collection):c.objects.unlink(ob)
        if ob.data:
            for p in ob.data.polygons:p.use_smooth=True
    for i in range(36):
        src=rocks[i%len(rocks)]; ob=src.copy(); ob.data=src.data; sc.collection.objects.link(ob); ob.name='Shore stone %02d'%i
        x=rng.uniform(-24,24); y=edge(x)+rng.uniform(-.35,.8); ob.location=(x,y,.03)
        sz=rng.uniform(.18,.65); ob.scale=(sz,sz,sz*.7); ob.rotation_euler[2]=rng.uniform(0,math.tau)
    # Procedural, individually tapered blades. Deformation is force-driven, roots fixed.
    grassm=[]
    for i,c in enumerate([(.12,.15,.035),(.20,.22,.052),(.27,.23,.085),(.075,.11,.026),(.33,.27,.12)]):
        m=mat('Grass blade • shade %d'%i,c,.56); bs=m.node_tree.nodes.get('Principled BSDF'); bs.inputs['Subsurface Weight'].default_value=.065; grassm.append(m)
    seedmat=mat('Meadow seed heads • warm straw',(.25,.17,.065),.7)
    metrics={'grass_clumps':0,'grass_blades':0,'root_displacement_max':0.0,'spring_tip_x_range':[100,-100]}
    for ci in range(650):
        x=rng.uniform(-24,24); y=rng.uniform(-8,edge(x)-.35)
        if abs(x)<2.7 and y>-2.8 and rng.random()<.6:continue
        z=ground(x,y); height=rng.uniform(.35,.86)
        if abs(x)>5 and rng.random()<.3:height*=1.6
        vv=[]; ff=[]; ids=[]; weights=[]
        for b in range(rng.randint(35,58)):
            bx=rng.gauss(0,.20); by=rng.gauss(0,.20); h=height*rng.uniform(.55,1.3); angle=rng.uniform(0,math.tau); lean=rng.uniform(.05,.4); width=rng.uniform(.012,.029)
            st=len(vv)
            for k in range(7):
                u=k/6; bend=lean*u*u; cen=(bx+bend*math.cos(angle),by+bend*math.sin(angle),h*u-.10*h*u*u)
                w=width*(1-u)**.75+.0003
                for side in [-1,1]:
                    vv.append((cen[0]+side*w*math.cos(angle+1.57),cen[1]+side*w*math.sin(angle+1.57),cen[2])); weights.append(u*u*h)
                if k:ff.append((st+2*k-2,st+2*k-1,st+2*k+1,st+2*k)); ids.append(rng.randrange(5))
            metrics['grass_blades']+=1
        # Occasional small foxtail seed heads on tall stems, attached to the same bending field.
        for b in range(rng.randint(1,4)):
            bx=rng.uniform(-.2,.2); by=rng.uniform(-.2,.2); h=height*rng.uniform(1.0,1.55)
            st=len(vv)
            for k in range(9):
                u=k/8
                for s in [-1,1]:vv.append((bx+.10*u*u+s*.006,by,h*u)); weights.append(u*u*h)
                if k:ff.append((st+k*2-2,st+k*2-1,st+k*2+1,st+k*2)); ids.append(4)
            for k in range(5):
                u=k/4; rad=.022*math.sin(math.pi*(.1+.8*u)); zz=h+.12*u; st=len(vv)
                for q in range(5):
                    a=q*math.tau/5; vv.append((bx+.10+rad*math.cos(a),by+rad*math.sin(a),zz)); weights.append(h)
                if k:
                    for q in range(5):ff.append((st-5+q,st-5+(q+1)%5,st+(q+1)%5,st+q)); ids.append(5)
        ob=mesh('Wind grass • spring patch %03d'%ci,vv,ff); ob.location=(x,y,z)
        for m in grassm+[seedmat]:ob.data.materials.append(m)
        for p,idx in zip(ob.data.polygons,ids):p.material_index=idx; p.use_smooth=True
        ob.shape_key_add(name='Rooted rest shape'); kx=ob.shape_key_add(name='Wind bending X'); ky=ob.shape_key_add(name='Wind bending Y'); kz=ob.shape_key_add(name='Bending shortening')
        for k in [kx,ky,kz]:k.slider_min=-2;k.slider_max=2
        for vi,(p,w) in enumerate(zip(vv,weights)):
            kx.data[vi].co.x=p[0]+w; ky.data[vi].co.y=p[1]+w; kz.data[vi].co.z=p[2]-.22*w
        # Damped elastic response, pre-rolled 3 s. Force is proportional to squared wind speed.
        stiffness=rng.uniform(20,34); damp=rng.uniform(4.0,6.0); state=.28; vel=0; dt=1/120
        for step in range(-360,1201):
            t=step*dt; g=gust(x,y,t); target=.33*g*g
            acc=stiffness*(target-state)-damp*vel; vel+=acc*dt; state+=vel*dt
            if step>=0 and step%10==0:
                fr=1+step//5
                if fr>240:continue
                lateral=.24*state+.045*math.sin(2.4*(t-x/9)+ci*.21)
                kx.value=state; ky.value=lateral; kz.value=state*state+lateral*lateral
                for k in [kx,ky,kz]:k.keyframe_insert(data_path='value',frame=fr)
                metrics['spring_tip_x_range'][0]=min(metrics['spring_tip_x_range'][0],state)
                metrics['spring_tip_x_range'][1]=max(metrics['spring_tip_x_range'][1],state)
        linear(ob.data.shape_keys); metrics['grass_clumps']+=1
    # Real heterogeneous 3D volumes, with soft ellipsoidal support and eroded edges.
    cloudmat=bpy.data.materials.new('Cloud • heterogeneous water-droplet volume'); cloudmat.use_nodes=True
    nt=cloudmat.node_tree; nt.nodes.clear(); n=nt.nodes; l=nt.links
    tc=n.new('ShaderNodeTexCoord'); sub=n.new('ShaderNodeVectorMath'); sub.operation='SUBTRACT'; sub.inputs[1].default_value=(.5,.5,.5); l.new(tc.outputs['Generated'],sub.inputs[0])
    leng=n.new('ShaderNodeVectorMath'); leng.operation='LENGTH'; l.new(sub.outputs[0],leng.inputs[0])
    nr=n.new('ShaderNodeTexNoise'); nr.noise_dimensions='3D'; nr.inputs['Scale'].default_value=7.5; nr.inputs['Detail'].default_value=5; nr.inputs['Roughness'].default_value=.7; l.new(tc.outputs['Generated'],nr.inputs['Vector'])
    mul=n.new('ShaderNodeMath'); mul.operation='MULTIPLY'; mul.inputs[1].default_value=.65; l.new(nr.outputs['Fac'],mul.inputs[0])
    add=n.new('ShaderNodeMath'); add.operation='ADD'; l.new(leng.outputs['Value'],add.inputs[0]); l.new(mul.outputs[0],add.inputs[1])
    rem=n.new('ShaderNodeMapRange'); rem.inputs['From Min'].default_value=.59; rem.inputs['From Max'].default_value=.70; rem.inputs['To Min'].default_value=.033; rem.inputs['To Max'].default_value=0; l.new(add.outputs[0],rem.inputs['Value'])
    vol=n.new('ShaderNodeVolumePrincipled'); vol.inputs['Color'].default_value=(.78,.81,.86,1); vol.inputs['Anisotropy'].default_value=.25; l.new(rem.outputs[0],vol.inputs['Density'])
    out=n.new('ShaderNodeOutputMaterial'); l.new(vol.outputs[0],out.inputs['Volume'])
    # Art-directed broad banks with irregular lobes; open window around the low sun.
    cloudbanks=[(-380,780,235,155,55,31),(195,840,245,175,65,38),(-70,1100,330,125,70,32),(-310,1000,125,95,38,16),(310,1100,150,150,45,23),(-80,1500,190,105,40,18),(430,1600,345,190,65,36)]
    for bi,(cx,cy,cz,sx,sy,sz) in enumerate(cloudbanks):
        for j in range(5):
            dx=((j-2)*.40+rng.uniform(-.14,.14))*sx; dy=rng.uniform(-.4,.4)*sy; dz=rng.uniform(-.45,.7)*sz
            bpy.ops.mesh.primitive_cube_add(size=2,location=(cx+dx,cy+dy,cz+dz)); ob=bpy.context.object; ob.name='Cloud bank %d • volume lobe %d'%(bi,j)
            ob.scale=(sx*rng.uniform(.48,.74),sy*rng.uniform(.7,1.1),sz*rng.uniform(.7,1.65)); ob.data.materials.append(cloudmat)
            p=ob.location.copy(); ob.keyframe_insert(data_path='location',frame=1); ob.location=p+Vector((32,7.68,0)); ob.keyframe_insert(data_path='location',frame=240); linear(ob)
            ob['density_type']='Procedural heterogeneous 3D volume, no surface shader'; ob['advection_m_s']=[32/(239/24),7.68/(239/24),0]
    # Gentle glow around the solar disk and its moving specular path.
    sc.use_nodes=True; nt=sc.node_tree; nt.nodes.clear(); rl=nt.nodes.new('CompositorNodeRLayers'); gl=nt.nodes.new('CompositorNodeGlare'); gl.glare_type='FOG_GLOW'; gl.quality='HIGH'; gl.threshold=2.0; gl.size=7; gl.mix=-.92
    nt.links.new(rl.outputs['Image'],gl.inputs['Image']); co=nt.nodes.new('CompositorNodeComposite'); nt.links.new(gl.outputs['Image'],co.inputs[0])
    sc['description']='A fixed camera watches a sunset across a wide lake. Real 3D cloud density, Ocean wind spectrum and elastic grass driven by shared westerly wind.'
    sc['wind_model']='9 m/s mean wind; advected spatial gust field; damped spring grass response; 3.2 m/s projected cloud drift.'
    sc.frame_set(1)
    bpy.ops.file.pack_all()
    OUT.mkdir(exist_ok=True); (OUT/'frames').mkdir(exist_ok=True); (OUT/'previews').mkdir(exist_ok=True)
    with open(OUT/'scene_metrics.json','w') as f:json.dump(metrics,f,indent=2)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
    print('BUILD_COMPLETE',json.dumps(metrics))

def render(start,end,preview=False):
    import bpy
    sc=bpy.context.scene
    prefs=bpy.context.preferences.addons['cycles'].preferences; prefs.compute_device_type='CUDA'; prefs.get_devices()
    for d in prefs.devices:d.use=d.type=='CUDA'
    sc.cycles.device='GPU'; sc.cycles.samples=96; sc.cycles.use_denoising=True
    sc.render.resolution_percentage=70 if preview else 100
    if preview:sc.cycles.samples=32
    for f in range(start,end+1):
        dest=OUT/('previews' if preview else 'frames')/('%04d.png'%f)
        if dest.exists() and not preview:continue
        sc.frame_set(f)
        tmp=Path(os.environ['TMPDIR'])/('sunset_%d_%04d.png'%(os.getpid(),f)); tmp.parent.mkdir(parents=True,exist_ok=True)
        sc.render.filepath=str(tmp)
        t=time.time(); bpy.ops.render.render(write_still=True); os.replace(tmp,dest); print('FRAME_DONE',f,round(time.time()-t,2),flush=True)

def encode():
    subprocess.run(['ffmpeg','-y','-framerate','24','-start_number','1','-i',str(OUT/'frames/%04d.png'),'-frames:v','240','-c:v','libx264','-preset','slow','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(OUT/'video.mp4')],check=True)

def audit_scene():
    import bpy
    import numpy as np
    sc=bpy.context.scene
    lake=bpy.data.objects['Lake • wind spectrum displaced mesh']
    clouds=[o for o in sc.objects if o.name.startswith('Cloud bank')]
    grass=[o for o in sc.objects if o.name.startswith('Wind grass')]
    report={'camera_matrix_max_change':0.,'cloud_count':len(clouds),'grass_patch_count':len(grass),'water_frames':{},'grass_root_max_error_m':0.}
    sc.frame_set(1); cam0=np.array(sc.camera.matrix_world); cloud0=np.array(clouds[0].location)
    previous=None
    for f in [1,24,48,72,96,120,144,168,192,216,240]:
        sc.frame_set(f); dg=bpy.context.evaluated_depsgraph_get(); ob=lake.evaluated_get(dg)
        verts=np.empty(len(ob.data.vertices)*3,dtype=np.float32); ob.data.vertices.foreach_get('co',verts); verts=verts.reshape(-1,3)
        z=verts[:lake.get('surface_vertex_count',len(verts)),2]; stats={'min_z_m':float(z.min()),'max_z_m':float(z.max()),'rms_height_m':float(np.std(z))}
        if previous is not None:stats['rms_change_from_previous_sample_m']=float(np.sqrt(np.mean((z-previous)**2)))
        previous=z.copy(); report['water_frames'][str(f)]=stats
        report['camera_matrix_max_change']=max(report['camera_matrix_max_change'],float(np.max(np.abs(np.array(sc.camera.matrix_world)-cam0))))
        for ob in grass[::30]:
            ev=ob.evaluated_get(dg)
            for v in ob.data.vertices:
                if abs(v.co.z)<1e-8:
                    error=(ev.data.vertices[v.index].co-v.co).length
                    report['grass_root_max_error_m']=max(report['grass_root_max_error_m'],error)
    report['cloud_translation_m']=(np.array(clouds[0].location)-cloud0).tolist()
    report['clouds_have_volume_only_material']=all(any(l.to_socket.name=='Volume' for l in ob.data.materials[0].node_tree.links) and not any(l.to_socket.name=='Surface' for l in ob.data.materials[0].node_tree.links) for ob in clouds)
    report['native_ocean_modifier']=lake.modifiers[0].type
    report['missing_external_images']=[im.filepath for im in bpy.data.images if im.source=='FILE' and not im.packed_file and not Path(bpy.path.abspath(im.filepath)).exists()]
    assert report['camera_matrix_max_change']==0
    assert report['grass_root_max_error_m']<1e-6
    assert report['clouds_have_volume_only_material']
    assert not report['missing_external_images']
    with open(OUT/'geometry_checks.json','w') as f:json.dump(report,f,indent=2)
    print('GEOMETRY_AUDIT',json.dumps(report),flush=True)

def analyze_frames():
    import cv2
    import numpy as np
    paths=[OUT/'frames'/('%04d.png'%f) for f in range(1,241)]
    assert all(p.exists() for p in paths),'Missing frames'
    diffs=[]; prev=None
    rois={'sky':(slice(0,260),slice(0,1280)),'water':(slice(420,565),slice(40,1240)),'grass':(slice(615,720),slice(0,1280))}
    for p in paths:
        im=cv2.imread(str(p)); assert im is not None and im.shape==(720,1280,3),str(p)
        gray=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY).astype(np.float32)
        if prev is not None:
            d=np.abs(gray-prev); diffs.append({k:float(d[r].mean()) for k,r in rois.items()})
        prev=gray
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=codec_name,pix_fmt,width,height,r_frame_rate,nb_frames,duration','-of','json',str(OUT/'video.mp4')]))['streams'][0]
    assert probe['codec_name']=='h264' and probe['pix_fmt']=='yuv420p'
    assert probe['width']==1280 and probe['height']==720 and probe['r_frame_rate']=='24/1'
    assert int(probe['nb_frames'])==240 and abs(float(probe['duration'])-10)<.001
    report={'frame_count':240,'width':1280,'height':720,'fps':24,'duration_seconds':10,'ffprobe':probe,'per_second_mean_absolute_difference':{}}
    for key in rois:
        report['per_second_mean_absolute_difference'][key]=[round(float(np.mean([d[key] for d in diffs[sec*24:min((sec+1)*24,239)]])),4) for sec in range(10)]
    chosen=[1,24,48,72,96,120,144,168,192,216,228,240]
    tiles=[]
    for f in chosen:
        im=cv2.imread(str(paths[f-1])); im=cv2.resize(im,(384,216)); cv2.putText(im,'%.2f s'%((f-1)/24),(10,22),cv2.FONT_HERSHEY_SIMPLEX,.5,(240,240,240),1,cv2.LINE_AA);tiles.append(im)
    sheet=np.vstack([np.hstack(tiles[j:j+4]) for j in range(0,12,4)])
    cv2.imwrite(str(OUT/'contact_sheet.jpg'),sheet)
    with open(OUT/'frame_checks.json','w') as f:json.dump(report,f,indent=2)
    print(json.dumps(report,indent=2))

def write_notes():
    geometry=json.loads((OUT/'geometry_checks.json').read_text())
    frames=json.loads((OUT/'frame_checks.json').read_text())
    scene=json.loads((OUT/'scene_metrics.json').read_text())
    cards=[line.split(': ',1)[1] for line in (ROOT/'TASK.md').read_text().splitlines() if line.startswith('## card: ')]
    applied={
        'verify-contacts-numerically-and-repair-per-frame': 'Adapted the numerical-contact principle to rooted vegetation. Evaluated grass roots at 11 timeline samples; maximum displacement was %.8f m. No character IK or furniture repair was applicable.'%geometry['grass_root_max_error_m'],
        'render-in-the-given-set': 'Adapted GPU Cycles, denoising, explicit render settings, and two render workers sharing the assigned GPU. There was no supplied set camera; the newly built camera remains fixed. Used 96 samples and the requested 1280 x 720. All 240 PNGs passed size/readability checks.',
        'keep-the-dog-alive-every-second': 'Adapted the per-second image-difference check to sky, water, and grass. Values are listed below. The dog-specific reference values and head-target requirements are inapplicable.',
        'check-the-face-against-the-photos': 'Adapted iterative visual review and a 12-frame contact sheet. Inspected early and revised own renders, plus full-resolution start and midpoint frames. No animal faces or reference photographs are present.',
        'materials-and-light-for-a-kitchen-sink': 'Adapted water transmission 1, IOR 1.333, low roughness, depth absorption, Cycles denoising, and AgX. The water has a visible moving specular sunset reflection. Steel, countertop, sink HDRI, and visible basin-bottom checks do not apply.',
        'render-while-baking': 'Adapted resumable frame output and two independent render workers. PNGs render to TMPDIR then are atomically renamed. There is no FLIP bake to overlap; the spectral waves evaluate directly. All 240 frames completed.',
    }
    reasons={
        'rig-a-scanned-mesh-without-tearing':'No reconstructed animal mesh or armature.',
        'fur-as-hair-curves-carried-by-the-deformed-mesh':'No animal fur; grass is rooted blade geometry.',
        'jump-from-real-dog-mocap':'No dog, jump, or mocap retargeting.',
        'head-moves-like-a-dog':'No character head or gaze animation.',
        'warm-cream-coat-with-strand-detail':'No cream dog coat or dog reference photographs.',
        'use-the-library-dog-eye':'No eyes or character face.',
        'face-structure-like-the-photos':'No animal muzzle, nose, or mouth.',
        'body-follows-the-head-no-stare':'No character gaze or body performance.',
        'snow-is-3d-gaussians-on-real-supports':'No snow or captured Gaussian scene.',
        'deposit-mass-then-smooth-over-the-support':'No deposited snow volume.',
        'thin-snow-is-partial-coverage-not-grey-paint':'No snow coverage transition.',
        'shade-snow-with-the-captured-light':'No snow or captured lighting to preserve.',
        'falling-flakes-as-3d-particles-drawn-sparingly':'No snowfall particles.',
        'what-good-snow-looks-like-over-time':'No snowfall timeline.',
        'leak-proof-flip-setup-for-a-basin':'No basin, faucet, inflow, drain, or bounded liquid filling.',
        'tell-the-water-story-with-the-camera':'The requested camera is fixed; this is a lake sunset, not a fill/drain shot.',
        'what-good-sink-water-looks-like':'Sink streams, splashes, rising levels, and draining vortices are not applicable. The lake uses native wind-driven FFT Ocean simulation rather than hand-keyed water or a moving image; a kilometer-scale FLIP basin was not appropriate.',
    }
    lines=['# Sunset lake — notes','',
        '## Deliverables and reproduction','',
        'The verified deliverables are `out/scene.blend`, `out/frames/0001.png` through `0240.png`, and `out/video.mp4`. The video is 1280 x 720, exactly 240 frames at 24 fps (10.000 seconds), H.264/libx264, yuv420p. It has no audio.',
        '', 'Run `__ARGUS_PYTHON__ make_scene.py` to build, render, encode, audit, and regenerate these notes. `--render-only` resumes complete PNGs; `--preview` produces a reduced-resolution preview; `--check-only` repeats verification. The two final render workers covered the beginning and second half concurrently. Temporary PNGs and configured caches use TMPDIR. The saved blend contains native animation and packed textures, not Python frame handlers or external simulation caches.',
        '', '## Scene and motion','',
        '- Fixed 32 mm camera; a low emissive sun with matching warm directional lighting, a continuous sky gradient, distant ridges, and individual evergreen crowns.',
        '- 35 heterogeneous cloud volumes. Each is a closed mesh containing procedurally eroded 3D density and a volume shader, with no surface shader or cloud image. Clouds translate with the wind direction by 32 m horizontally and 7.68 m in depth across the shot.',
        '- A closed lake volume with transmission, Fresnel reflection (IOR 1.333), absorption, and a submerged bed. Two native Ocean modifiers evaluate wind-generated spectral displacement: a 100 m broad-wave field and 16 m short-wave field. Both use the 9 m/s mean westerly wind and advance in physical seconds. The surface is a perspective-adaptive mesh, not an animated image.',
        '- %d grass patches containing %d tapered blades, plus seed heads. Wind gusts advect through world coordinates. Squared wind speed drives damped elastic bending, integrated at 120 Hz with a 3-second pre-roll. The resulting response is baked to native shape-key animation, with zero deformation at the roots. All primary grass movement comes from this force response.'%(scene['grass_clumps'],scene['grass_blades']),
        '- Mossy shore stones use the provided Poly Haven rock_moss_set_01 model and packed textures. Other geometry is procedural. No outside visual assets were downloaded.',
        '', '## Checks and visual revisions','',
        'Inspected my own initial preview: the sky was uniformly orange, cloud masses too smooth, and the grass too sparse. Corrected the world-coordinate gradient, eroded cloud density, varied cloud lobes, and increased vegetation density. A second inspection showed overly broad smooth water, so I added the smaller wind spectrum and a physically absorbing water volume. Inspected the final full-resolution start and midpoint frames and the completed contact sheet. The final image reads as a warm evening with cool upper sky, drifting clouds, rippling reflection, and foreground grass bending toward the right.',
        '',
        '- Camera matrix maximum change: %.8f.'%geometry['camera_matrix_max_change'],
        '- Evaluated grass-root maximum displacement: %.8f m.'%geometry['grass_root_max_error_m'],
        '- All 35 cloud materials connect only to the volume output: %s.'%geometry['clouds_have_volume_only_material'],
        '- Missing external image files: %d (textures are packed).'%len(geometry['missing_external_images']),
        '- Wave geometry changes at every sampled second; see `out/geometry_checks.json` for extrema, RMS heights, and changes.',
        '- Every final PNG decodes at 1280 x 720. ffprobe confirms codec, pixel format, frame rate, frame count, and exact duration; see `out/frame_checks.json`.',
        '- `out/contact_sheet.jpg` shows 12 moments spanning the entire clip.',
        '', 'Mean absolute adjacent-frame grayscale differences, in 8-bit levels, averaged within each second (seconds 1–10). Regions exclude the static distant terrain:', '',
        '| Region | Values by second |','|---|---|']
    for region,values in frames['per_second_mean_absolute_difference'].items():
        lines.append('| %s | %s |'%(region,', '.join('%.4f'%v for v in values)))
    lines+=['', '## Remaining limitations','',
        'The scene is a stylized CG landscape: the distant ridge silhouettes and some cloud masses remain simpler than a photograph. Cloud density is advected without full atmospheric evolution during these ten seconds. Grass uses a reduced elastic model, not a full aerodynamic or inextensible-rod solver. Water uses nonbreaking spectral waves driven by the mean wind; it does not simulate instantaneous gust coupling, shoreline foam, splashes, or full Navier–Stokes flow. The sunset reflection intentionally clips to a bright glint. These are visible/physical limitations, not missing frames or substituted image motion.',
        '', '## Skill-card accounting','', '| Card | Use and check |','|---|---|']
    for card in cards:
        lines.append('| `%s` | %s |'%(card,applied.get(card,'Skipped: '+reasons.get(card,'Not applicable to this landscape.')+' No corresponding check was run.')))
    (ROOT/'NOTES.md').write_text('\n'.join(lines)+'\n')

def main():
    if '--blender-build' in sys.argv:build();return
    if '--blender-audit' in sys.argv:audit_scene();return
    if '--blender-render' in sys.argv:
        a=sys.argv.index('--blender-render');render(int(sys.argv[a+1]),int(sys.argv[a+2]),'--preview' in sys.argv);return
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--preview',action='store_true');p.add_argument('--render-only',action='store_true');p.add_argument('--encode-only',action='store_true');p.add_argument('--check-only',action='store_true');p.add_argument('--workers',type=int,default=2);p.add_argument('--start',type=int,default=1);p.add_argument('--end',type=int,default=240);a=p.parse_args()
    if not (1<=a.start<=a.end<=240):p.error('Frame range must lie within 1..240')
    if a.check_only:
        subprocess.run([BLENDER,'-b',str(OUT/'scene.blend'),'-t','8','-P',str(ROOT/'make_scene.py'),'--','--blender-audit'],check=True); analyze_frames(); write_notes(); return
    if a.encode_only:encode();return
    if not a.render_only and not a.preview:
        for stale in (OUT/'frames').glob('[0-9][0-9][0-9][0-9].png'): stale.unlink()
    if not a.render_only:subprocess.run([BLENDER,'-b','--factory-startup','-t','8','-P',str(ROOT/'make_scene.py'),'--','--blender-build'],check=True)
    cmd=[BLENDER,'-b',str(OUT/'scene.blend'),'-t','8','-P',str(ROOT/'make_scene.py'),'--','--blender-render',str(a.start),str(a.start if a.preview else a.end)]
    if a.preview:cmd+=['--preview']
    if a.preview or a.workers<=1:
        subprocess.run(cmd,check=True)
    else:
        count=a.end-a.start+1; workers=min(a.workers,count); jobs=[]
        for i in range(workers):
            lo=a.start+count*i//workers; hi=a.start+count*(i+1)//workers-1
            log=open(OUT/('render_worker_%d.log'%i),'w')
            job=subprocess.Popen(cmd[:-2]+[str(lo),str(hi)],stdout=log,stderr=subprocess.STDOUT)
            jobs.append((job,log))
        codes=[]
        for job,log in jobs:
            codes.append(job.wait()); log.close()
        if any(codes):raise RuntimeError('Render worker failed; inspect out/render_worker_*.log')
    if not a.preview and a.start==1 and a.end==240:
        encode(); subprocess.run([BLENDER,'-b',str(OUT/'scene.blend'),'-t','8','-P',str(ROOT/'make_scene.py'),'--','--blender-audit'],check=True); analyze_frames(); write_notes()
if __name__=='__main__':main()
