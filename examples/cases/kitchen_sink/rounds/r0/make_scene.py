#!/usr/bin/env python3
"""Build, bake and render a genuine Mantaflow sink scene.
Run: python make_scene.py
Stages: --stage build|bake|polish|inspect|preview|render|encode|verify|all
All geometry is procedural. Fluid cache lives in TMPDIR, never on the root disk.
"""
import os, sys, math, argparse, subprocess, json, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'out'
TMP = Path(os.environ.get('TMPDIR', str(ROOT / 'tmp')))
BLENDER = os.environ.get("ARGUS_BLENDER", "blender")  # repo: was a fixed server path
HDR = os.path.join(os.environ.get("ARGUS_ASSETS", os.path.join(os.environ.get("ARGUS_WORKSPACE", "workspace"), "assets_scenes")), "sink", "blinds_4k.hdr")  # repo: was a fixed server path
NFRAMES = 480

def build():
    import bpy
    from mathutils import Vector
    bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
    for datablock in bpy.data.materials: bpy.data.materials.remove(datablock)
    scene=bpy.context.scene
    scene.frame_start=1; scene.frame_end=NFRAMES; scene.render.fps=24
    scene.render.engine='CYCLES'; scene.cycles.samples=32; scene.cycles.use_denoising=True
    scene.cycles.max_bounces=10; scene.cycles.transmission_bounces=8
    scene.cycles.transparent_max_bounces=8
    scene.render.resolution_x=1280; scene.render.resolution_y=720; scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'; scene.render.image_settings.color_mode='RGB'
    scene.render.film_transparent=False
    scene.view_settings.view_transform='AgX'
    scene.render.fps_base=1
    def mat(name,color,metal=0,rough=.4):
        m=bpy.data.materials.new(name); m.diffuse_color=(*color,1); m.use_nodes=True
        p=m.node_tree.nodes.get('Principled BSDF'); p.inputs['Base Color'].default_value=(*color,1); p.inputs['Metallic'].default_value=metal; p.inputs['Roughness'].default_value=rough
        return m
    steel=mat('Brushed satin stainless steel',(.45,.51,.54),1,.24)
    chrome=mat('Polished chrome',(.72,.78,.80),1,.14)
    black=mat('Black rubber',(.014,.02,.019),0,.34)
    stone=mat('Warm limestone',(.58,.52,.42),0,.52)
    nt=stone.node_tree; p=nt.nodes.get('Principled BSDF'); n=nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value=95; n.inputs['Detail'].default_value=2
    bump=nt.nodes.new('ShaderNodeBump'); bump.inputs['Strength'].default_value=.19; bump.inputs['Distance'].default_value=.018; nt.links.new(n.outputs['Fac'],bump.inputs['Height']); nt.links.new(bump.outputs['Normal'],p.inputs['Normal'])
    sage=mat('Glazed sage tile',(.19,.30,.26),0,.23)
    grout=mat('Warm grout',(.39,.40,.33),0,.8)
    wood=mat('Oak cabinet',(.27,.14,.065),0,.46)
    nt=wood.node_tree; p=nt.nodes.get('Principled BSDF'); tex=nt.nodes.new('ShaderNodeTexNoise'); tex.inputs['Scale'].default_value=5
    mapping=nt.nodes.new('ShaderNodeVectorMath'); mapping.operation='MULTIPLY'; mapping.inputs[1].default_value=(3,3,.11)
    coord=nt.nodes.new('ShaderNodeTexCoord'); nt.links.new(coord.outputs['Generated'],mapping.inputs[0]); nt.links.new(mapping.outputs[0],tex.inputs['Vector'])
    ramp=nt.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].color=(.10,.041,.015,1); ramp.color_ramp.elements[1].color=(.38,.21,.09,1); nt.links.new(tex.outputs['Fac'],ramp.inputs[0]); nt.links.new(ramp.outputs[0],p.inputs['Base Color'])
    water=mat('Water — IOR 1.333',(.90,.975,.985),0,.045)
    wp=water.node_tree.nodes.get('Principled BSDF'); wp.inputs['Transmission Weight'].default_value=1; wp.inputs['IOR'].default_value=1.333
    absorption=water.node_tree.nodes.new('ShaderNodeVolumeAbsorption'); absorption.inputs['Color'].default_value=(.30,.77,.83,1); absorption.inputs['Density'].default_value=.20
    water.node_tree.links.new(absorption.outputs[0],water.node_tree.nodes.get('Material Output').inputs['Volume'])
    def finish(obj,name,material,bevel=0,smooth=False):
        obj.name=name
        if material: obj.data.materials.append(material)
        if bevel:
            m=obj.modifiers.new('Soft manufactured edges','BEVEL'); m.width=bevel; m.segments=3
            m=obj.modifiers.new('Weighted corner normals','WEIGHTED_NORMAL')
        if smooth:
            for poly in obj.data.polygons: poly.use_smooth=True
        return obj
    def cube(name,loc,scale,material,bevel=0):
        bpy.ops.mesh.primitive_cube_add(size=1,location=loc); o=bpy.context.object; o.dimensions=scale; bpy.ops.object.transform_apply(location=False,rotation=False,scale=True); return finish(o,name,material,bevel)
    def cyl(name,loc,r,depth,material,verts=64):
        bpy.ops.mesh.primitive_cylinder_add(vertices=verts,radius=r,depth=depth,location=loc); return finish(bpy.context.object,name,material,.008,True)
    def tube(name,points,r,material):
        c=bpy.data.curves.new(name,'CURVE'); c.dimensions='3D'; c.resolution_u=16; c.bevel_depth=r; c.bevel_resolution=5
        s=c.splines.new('POLY'); s.points.add(len(points)-1)
        for p,co in zip(s.points,points): p.co=(*co,1)
        o=bpy.data.objects.new(name,c); scene.collection.objects.link(o); o.data.materials.append(material); return o
    def effector(o):
        m=o.modifiers.new('Mantaflow collision','FLUID'); m.fluid_type='EFFECTOR'; m.effector_settings.surface_distance=.001
        return m
    # Continuous thick basin with a real round hole through the floor.
    verts=[]; faces=[]; count=128
    profiles=[('circle',.125,.125,.45),('circle',.125,.125,.58),('rect',.70,.46,.58),('rect',.775,.535,.625),('rect',.87,.63,1.105),('rect',.895,.655,1.135),('rect',.97,.73,1.135),('rect',.97,.73,.45)]
    for typ,a,b,z in profiles:
        for i in range(count):
            t=2*math.pi*i/count; co=math.cos(t); si=math.sin(t)
            x=a*co if typ=='circle' else a*math.copysign(abs(co)**(1/3),co)
            y=b*si if typ=='circle' else b*math.copysign(abs(si)**(1/3),si)
            verts.append((x,y,z))
    for j in range(len(profiles)):
        for i in range(count):
            k=(i+1)%count; jj=(j+1)%len(profiles)
            faces.append((j*count+i,j*count+k,jj*count+k,jj*count+i))
    mesh=bpy.data.meshes.new('Watertight basin shell with drain'); mesh.from_pydata(verts,[],faces); mesh.update()
    basin=bpy.data.objects.new('SINK • real open drain',mesh); scene.collection.objects.link(basin); finish(basin,basin.name,steel,0,True)
    bpy.context.view_layer.objects.active=basin; basin.select_set(True); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.mesh.normals_make_consistent(inside=False); bpy.ops.object.mode_set(mode='OBJECT'); basin.select_set(False)
    effector(basin)
    # Counter surrounds the basin; the cavity stays open.
    cube('Counter left',(-1.91,0,1.065),(1.88,2.54,.13),stone,.025)
    cube('Counter right',(1.91,0,1.065),(1.88,2.54,.13),stone,.025)
    cube('Counter front',(0,-1.0,1.065),(1.97,.54,.13),stone,.025)
    cube('Counter back',(0,1.0,1.065),(1.97,.54,.13),stone,.025)
    cube('Cabinet body',(0,.07,.35),(5.6,2.26,1.33),wood,.025)
    # Cabinet lies below floor of basin; carve its upper cavity using a hidden exact cutter.
    body=bpy.data.objects['Cabinet body']; cutter=cube('cavity cutter',(0,0,1),(2.05,1.61,1.18),None)
    bo=body.modifiers.new('Sink cavity','BOOLEAN'); bo.object=cutter; bo.operation='DIFFERENCE'; bpy.context.view_layer.objects.active=body; bpy.ops.object.modifier_apply(modifier=bo.name); bpy.data.objects.remove(cutter,do_unlink=True)
    for x in [-2.1,-.7,.7,2.1]:
        cube('Oak door',(x,-1.075,.28),(1.37,.055,1.14),wood,.018)
        cube('Dark recessed handle',(x,-1.117,.71),(.39,.035,.025),black,.01)
    cube('Grout backing',(0,1.29,2.04),(6.6,.12,1.8),grout)
    for row in range(5):
        for col in range(12):
            x=(col-5.5)*.56 + (.28 if row%2 else 0)
            cube('Sage tile',(x,1.214,1.32+row*.32),(.545,.045,.305),sage,.012)
    # Faucet: sweep a bent chrome pipe, with downward-facing outlet.
    cyl('Faucet escutcheon',(0,.89,1.16),.145,.06,chrome)
    pts=[(0,.89,1.18),(0,.89,1.87)]
    for i in range(33):
        a=math.pi*i/32; pts.append((0,.57+.32*math.cos(a),1.87+.32*math.sin(a)))
    pts.append((0,.25,1.73))
    tube('Arched kitchen mixer',pts,.09,chrome)
    cyl('Aerator',(0,.25,1.715),.096,.065,steel)
    cyl('Dark aerator outlet',(0,.25,1.679),.075,.012,black)
    handle=cube('Mixer lever',(.21,.89,1.43),(.32,.072,.06),chrome,.025)
    handle.rotation_euler[1]=-.25
    for frame,angle in [(1,.22),(8,-.30),(201,-.30),(211,.22)]:
        handle.rotation_euler[1]=angle; handle.keyframe_insert(data_path='rotation_euler',frame=frame)
    # Drain rim and perforated basket, both below the removable stopper.
    bpy.ops.mesh.primitive_torus_add(major_radius=.145,minor_radius=.016,major_segments=96,minor_segments=12,location=(0,0,.59)); finish(bpy.context.object,'Drain flange',chrome,0,True)
    cyl('Dark drain throat',(0,0,.445),.122,.012,black)
    for i in range(4):
        y=(i-1.5)*.045; cube('Drain basket slot',(0,y,.46),(.18,.012,.014),chrome,.003)
    plug=cyl('PULL PLUG • animated solid collider',(0,0,.588),.143,.095,black)
    effector(plug)
    top=cyl('Stopper polished cap',(0,0,.643),.142,.022,chrome); top.parent=plug; top.matrix_parent_inverse=plug.matrix_world.inverted()
    bpy.ops.mesh.primitive_torus_add(major_radius=.040,minor_radius=.009,major_segments=32,minor_segments=10,location=(0,0,.69),rotation=(math.pi/2,0,0)); loop=finish(bpy.context.object,'Stopper pull ring',chrome,0,True); loop.parent=plug; loop.matrix_parent_inverse=plug.matrix_world.inverted()
    for f,loc in [(1,(0,0,.588)),(238,(0,0,.588)),(252,(0,0,.95)),(281,(1.18,.48,1.181)),(NFRAMES,(1.18,.48,1.181))]:
        plug.location=loc; plug.keyframe_insert(data_path='location',frame=f)
    # Fine pull chain; each frame recomputes a sagging line of actual torus links.
    for i in range(38):
        u=i/37
        bpy.ops.mesh.primitive_torus_add(major_radius=.023,minor_radius=.0045,major_segments=12,minor_segments=6)
        link=finish(bpy.context.object,'Pull chain link %02d'%i,chrome,0,True)
        for f,loc in [(1,(0,0,.588)),(238,(0,0,.588)),(252,(0,0,.95)),(281,(1.18,.48,1.181)),(NFRAMES,(1.18,.48,1.181))]:
            start=Vector((loc[0],loc[1],loc[2]+.115)); end=Vector((.94,.58,1.16))
            co=start.lerp(end,u); co.z-=(.22 if f<281 else .022)*math.sin(math.pi*u)
            link.location=co; link.rotation_euler=(math.pi/2 if i%2 else 0,.35, -.5)
            link.keyframe_insert(data_path='location',frame=f)
    # Restrained countertop props.
    ceramic=mat('Ivory ceramic',(.81,.77,.65),0,.24)
    amber=mat('Amber soap bottle',(.20,.075,.018),.05,.20)
    cyl('Soap bottle',(-1.48,.68,1.37),.14,.46,amber)
    cyl('Soap collar',(-1.48,.68,1.62),.075,.05,black)
    cube('Soap pump',(-1.41,.68,1.69),(.26,.055,.05),black,.018)
    label=cube('Soap label',(-1.48,.544,1.39),(.17,.006,.19),ceramic,.008)
    dish=cube('Ceramic tray',(-1.48,.66,1.16),(.51,.46,.045),ceramic,.07)
    clothmat=mat('Linen cloth',(.48,.23,.10),0,.95)
    for i in range(4): cube('Folded terracotta linen',(1.55,-.23,1.15+i*.023),(.58,.69,.022),clothmat,.022)
    cube('Rear wall',(0,1.4,3.0),(8,.20,4),ceramic)
    # Mantaflow domain and flow sources. No surface animation is used.
    domain=cube('WATER • Mantaflow liquid domain',(0,0,1.09),(2.10,1.62,1.74),water)
    bpy.context.view_layer.objects.active=domain
    mod=domain.modifiers.new('Liquid simulation','FLUID'); mod.fluid_type='DOMAIN'; d=mod.domain_settings; d.domain_type='LIQUID'
    d.resolution_max=128; d.cache_frame_start=1; d.cache_frame_end=NFRAMES; d.cache_type='ALL'; d.cache_resumable=True; d.cache_directory=str(TMP/'sink_liquid_cache_complete')
    d.use_mesh=True; d.mesh_scale=2; d.mesh_particle_radius=1.8; d.mesh_smoothen_pos=2; d.mesh_smoothen_neg=2
    d.timesteps_min=2; d.timesteps_max=12; d.cfl_condition=2; d.flip_ratio=.97
    d.particle_number=3; d.particle_min=8; d.particle_max=24
    d.use_fractions=False
    for p in domain.data.polygons: p.use_smooth=True
    bpy.ops.mesh.primitive_cylinder_add(vertices=48,radius=.055,depth=.065,location=(0,.25,1.655)); source=bpy.context.object; source.name='Tap water • liquid inflow'; source.hide_render=True; source.display_type='WIRE'
    f=source.modifiers.new('Actual liquid inflow','FLUID'); f.fluid_type='FLOW'; s=f.flow_settings; s.flow_type='LIQUID'; s.flow_behavior='INFLOW'; s.use_initial_velocity=True; s.velocity_coord=(0,0,-1.6); s.subframes=2
    for fr,on in [(1,False),(8,True),(204,True),(205,False)]: s.use_inflow=on; s.keyframe_insert(data_path='use_inflow',frame=fr)
    outflow=cube('Drain outflow below basin',(0,0,.34),(.35,.35,.18),None); outflow.hide_render=True; outflow.display_type='WIRE'
    m=outflow.modifiers.new('Liquid exits the drain','FLUID'); m.fluid_type='FLOW'; m.flow_settings.flow_type='LIQUID'; m.flow_settings.flow_behavior='OUTFLOW'
    for fr,on in [(1,False),(238,False),(239,True)]:
        m.flow_settings.use_inflow=on; m.flow_settings.keyframe_insert(data_path='use_inflow',frame=fr)
    for fr,hidden in [(1,True),(7,True),(8,False)]:
        domain.hide_render=hidden; domain.keyframe_insert(data_path='hide_render',frame=fr)
    # Broad illumination and a real HDR reflection environment.
    world=bpy.data.worlds.new('Window daylight'); world.use_nodes=True; scene.world=world
    nt=world.node_tree; env=nt.nodes.new('ShaderNodeTexEnvironment'); env.image=bpy.data.images.load(HDR); env.image.pack(); nt.links.new(env.outputs['Color'],nt.nodes.get('Background').inputs['Color']); nt.nodes.get('Background').inputs['Strength'].default_value=.32
    def area(name,loc,power,color,size,target,shape='DISK',size_y=None):
        data=bpy.data.lights.new(name,'AREA'); data.energy=power; data.color=color; data.shape=shape; data.size=size
        if size_y is not None: data.size_y=size_y
        o=bpy.data.objects.new(name,data); scene.collection.objects.link(o); o.location=loc; o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler()
    area('Large soft window',(-3,-2.0,4.5),650,(.80,.90,1),3.1,(0,0,.8),'RECTANGLE',2.3)
    area('Warm cabinet bounce',(2,1.0,3.6),360,(1,.77,.51),2.0,(0,0,.7))
    area('Long reflected strip',(0,-1,4.2),180,(1,1,1),2.3,(0,0,.5),'RECTANGLE',.28)
    bpy.ops.object.camera_add(location=(3.05,-4.2,4.5)); camera=bpy.context.object; camera.name='Hero camera'; camera.rotation_euler=(Vector((0,.15,1.04))-camera.location).to_track_quat('-Z','Y').to_euler(); camera.data.type='PERSP'; camera.data.lens=48; scene.camera=camera
    camera.data.dof.use_dof=False
    scene['simulation_description']='Real Mantaflow FLIP liquid, inflow frames 8–204, physical stopper lifted frames 238–281, open bottom drain with outflow below.'
    scene['cache_location']=str(TMP/'sink_liquid_cache_complete')
    scene.timeline_markers.new('TAP OPENS',frame=8); scene.timeline_markers.new('TAP CLOSES',frame=205); scene.timeline_markers.new('PLUG PULLED',frame=239); scene.timeline_markers.new('DRAINED',frame=NFRAMES)
    scene.frame_set(1)
    OUT.mkdir(exist_ok=True); (OUT/'frames').mkdir(exist_ok=True); TMP.mkdir(parents=True,exist_ok=True)
    polish()
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))

def polish():
    import bpy
    from mathutils import Vector
    # A seamless countertop with a matching rounded opening.
    for name in ['Counter left','Counter right','Counter front','Counter back','Seamless limestone counter']:
        o=bpy.data.objects.get(name)
        if o: bpy.data.objects.remove(o,do_unlink=True)
    bpy.ops.mesh.primitive_cube_add(size=1,location=(0,0,1.065))
    counter=bpy.context.object; counter.name='Seamless limestone counter'; counter.dimensions=(6.8,2.54,.13); bpy.ops.object.transform_apply(location=False,rotation=False,scale=True); counter.data.materials.append(bpy.data.materials['Warm limestone'])
    vs=[]; fs=[]; n=128
    for z in [.85,1.3]:
        for i in range(n):
            a=2*math.pi*i/n; c=math.cos(a); t=math.sin(a); vs.append((.92*math.copysign(abs(c)**(1/3),c),.68*math.copysign(abs(t)**(1/3),t),z))
    fs.append(tuple(reversed(range(n)))); fs.append(tuple(range(n,2*n)))
    for i in range(n):
        j=(i+1)%n; fs.append((i,j,n+j,n+i))
    me=bpy.data.meshes.new('Counter opening cutter'); me.from_pydata(vs,[],fs); me.update(); cutter=bpy.data.objects.new('Counter opening cutter',me); bpy.context.collection.objects.link(cutter)
    mod=counter.modifiers.new('Rounded sink opening','BOOLEAN'); mod.operation='DIFFERENCE'; mod.object=cutter; bpy.context.view_layer.objects.active=counter; bpy.ops.object.modifier_apply(modifier=mod.name); bpy.data.objects.remove(cutter,do_unlink=True)
    mod=counter.modifiers.new('Stone edge','BEVEL'); mod.width=.012; mod.segments=3; counter.modifiers.new('Stone normals','WEIGHTED_NORMAL')
    cam=bpy.context.scene.camera; cam.data.lens=48; cam.rotation_euler=(Vector((0,.15,1.19))-cam.location).to_track_quat('-Z','Y').to_euler()
    # Extend the kitchen wall beyond the view.
    bpy.data.objects['Rear wall'].dimensions=(20,.20,7)
    bpy.data.objects['Rear wall'].location.z=2
    bpy.data.materials['Brushed satin stainless steel'].node_tree.nodes.get('Principled BSDF').inputs['Roughness'].default_value=.29
    for node in bpy.data.materials['Water — IOR 1.333'].node_tree.nodes:
        if node.type=='VOLUME_ABSORPTION': node.inputs['Density'].default_value=.45
    if not bpy.data.objects.get('Kitchen floor'):
        bpy.ops.mesh.primitive_cube_add(size=1,location=(0,0,-.36)); floor=bpy.context.object; floor.name='Kitchen floor'; floor.dimensions=(30,30,.08); floor.data.materials.append(bpy.data.materials['Warm limestone'])

def gpu():
    import bpy
    p=bpy.context.preferences.addons['cycles'].preferences
    p.compute_device_type='OPTIX'; p.get_devices()
    for device in p.devices: device.use=device.type=='OPTIX'
    bpy.context.scene.cycles.device='GPU'

def inside(stage):
    import bpy
    if stage=='build': build(); return
    bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'))
    s=bpy.context.scene
    if stage=='bake':
        o=bpy.data.objects['WATER • Mantaflow liquid domain']; bpy.context.view_layer.objects.active=o; o.select_set(True)
        bpy.ops.fluid.bake_all(); bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
    elif stage=='polish':
        polish(); gpu(); s.frame_set(200); s.render.filepath=str(OUT/'frames/')
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
    elif stage in ('preview','render'):
        polish(); gpu()
        frames=[int(x) for x in os.environ.get('PREVIEW_FRAMES','1,90,200,255,360,480').split(',')] if stage=='preview' else range(int(os.environ.get('START_FRAME','1')),int(os.environ.get('END_FRAME',str(NFRAMES)))+1)
        if stage=='preview': (OUT/'previews').mkdir(exist_ok=True)
        for frame in frames:
            path=OUT/('previews' if stage=='preview' else 'frames')/('%04d.png'%frame)
            if stage=='render' and path.exists(): continue
            # A renderer may follow an ongoing bake, but never reads an unfinished cache.
            cache=Path(bpy.path.abspath(bpy.data.objects['WATER • Mantaflow liquid domain'].modifiers[0].domain_settings.cache_directory))/'mesh'
            ready=cache/('fluid_mesh_%04d.bobj.gz'%min(frame+1,NFRAMES))
            deadline=time.monotonic()+7200
            while not ready.exists():
                if time.monotonic()>deadline: raise RuntimeError('Timed out waiting for fluid cache: '+str(ready))
                time.sleep(2)
            s.frame_set(frame); s.render.filepath=str(path); bpy.ops.render.render(write_still=True)
    elif stage=='inspect':
        import numpy as np
        report={}
        o=bpy.data.objects['WATER • Mantaflow liquid domain']
        for f in [1,20,60,100,150,200,230,238,260,300,340,384,430,480]:
            s.frame_set(f); ev=o.evaluated_get(bpy.context.evaluated_depsgraph_get()); me=ev.to_mesh()
            verts=np.empty(len(me.vertices)*3,dtype=np.float32); me.vertices.foreach_get('co',verts); verts=verts.reshape(-1,3)
            transform=np.array(o.matrix_world); verts=verts@transform[:3,:3].T+transform[:3,3]
            me.calc_loop_triangles(); triangles=np.empty(len(me.loop_triangles)*3,dtype=np.int32); me.loop_triangles.foreach_get('vertices',triangles); triangles=triangles.reshape(-1,3)
            volume=abs(float(np.einsum('ij,ij->i',verts[triangles[:,0]],np.cross(verts[triangles[:,1]],verts[triangles[:,2]])).sum()/6)) if len(triangles) else 0
            patch=verts[(verts[:,0]>.30)&(verts[:,0]<.60)&(verts[:,1]>-.25)&(verts[:,1]<-.05)&(verts[:,2]>.59)&(verts[:,2]<1.12)]
            report[f]={'vertices':len(verts),'hidden':o.hide_render,'liquid_mesh_volume_m3':0 if o.hide_render else volume,'water_level_patch_z90':float(np.percentile(patch[:,2],90)) if len(patch) else None}
            ev.to_mesh_clear()
        (OUT/'simulation_check.json').write_text(json.dumps(report,indent=2)); print(json.dumps(report,indent=2))

def encode():
    missing=[f for f in range(1,NFRAMES+1) if not (OUT/'frames'/('%04d.png'%f)).exists()]
    if missing: raise RuntimeError('Cannot encode an incomplete sequence; missing frames: '+str(missing))
    subprocess.run(['ffmpeg','-y','-framerate','24','-start_number','1','-i',str(OUT/'frames/%04d.png'),'-c:v','libx264','-preset','slow','-threads','8','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(OUT/'video.mp4')],check=True)

def verify():
    from PIL import Image, ImageOps, ImageDraw
    frames=sorted((OUT/'frames').glob('*.png'))
    expected=['%04d.png'%i for i in range(1,NFRAMES+1)]
    assert [p.name for p in frames]==expected, 'Missing or unexpected numbered frames'
    for p in frames:
        with Image.open(p) as im:
            assert im.size==(1280,720), (p,im.size)
            im.verify()
    result=subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=codec_name,pix_fmt,width,height,r_frame_rate,nb_frames,duration','-of','json',str(OUT/'video.mp4')],check=True,capture_output=True,text=True)
    metadata=json.loads(result.stdout); stream=metadata['streams'][0]
    assert stream['codec_name']=='h264' and stream['pix_fmt']=='yuv420p'
    assert stream['r_frame_rate']=='24/1' and int(stream['nb_frames'])==NFRAMES
    assert abs(float(stream['duration'])-NFRAMES/24)<.001
    assert (int(stream['width']),int(stream['height']))==(1280,720)
    metadata['verified_png_count']=len(frames)
    cache=TMP/'sink_liquid_cache_complete'
    for f in range(1,NFRAMES+1):
        for kind,name in [('mesh','fluid_mesh_%04d.bobj.gz'%f),('data','fluid_data_%04d.vdb'%f)]:
            q=cache/kind/name
            assert q.exists() and q.stat().st_size>0, 'Missing fluid cache: '+str(q)
    metadata['verified_liquid_mesh_cache_frames']=NFRAMES
    metadata['verified_liquid_data_cache_frames']=NFRAMES
    metadata['fluid_cache_directory']=str(cache)
    subprocess.run(['ffmpeg','-v','error','-i',str(OUT/'video.mp4'),'-f','null','-'],check=True)
    metadata['full_video_decode_passed']=True
    evidence=json.loads((OUT/'simulation_check.json').read_text())
    peak=evidence['238']['liquid_mesh_volume_m3']
    last=evidence[str(NFRAMES)]['liquid_mesh_volume_m3']
    assert peak>evidence['60']['liquid_mesh_volume_m3']*1.5, 'No measurable fill'
    assert last<peak*.25, 'Insufficient drainage'
    metadata['liquid_volume_reduction_after_unplugging_percent']=100*(1-last/peak)
    (OUT/'validation.json').write_text(json.dumps(metadata,indent=2))
    sheet=Image.new('RGB',(1280,4*385),(24,30,31)); draw=ImageDraw.Draw(sheet)
    for i,f in enumerate([1,50,100,200,238,280,380,480]):
        im=Image.open(OUT/'frames'/('%04d.png'%f)).resize((640,360))
        x=(i%2)*640; y=(i//2)*385; sheet.paste(im,(x,y)); draw.text((x+12,y+365),'FRAME %04d  |  %.2f s'%(f,(f-1)/24),fill=(220,228,228))
    sheet.save(OUT/'contact_sheet.jpg',quality=94)
    print(json.dumps(metadata,indent=2))

def main():
    p=argparse.ArgumentParser(); p.add_argument('--stage',default='all',choices=['all','build','bake','preview','render','inspect','polish','encode','verify']); p.add_argument('--inside',action='store_true')
    args=p.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else None)
    if args.inside: inside(args.stage); return
    stages=['build','bake','polish','inspect','preview','render','encode','verify'] if args.stage=='all' else [args.stage]
    for stage in stages:
        if stage=='encode': encode()
        elif stage=='verify': verify()
        else: subprocess.run([BLENDER,'-b','-t','8','-P',str(Path(__file__).resolve()),'--','--inside','--stage',stage],check=True,env={**os.environ,'TMPDIR':str(TMP)})
if __name__=='__main__': main()
