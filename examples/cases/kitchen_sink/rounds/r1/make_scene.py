#!/usr/bin/env python3
"""Build, bake, render, inspect and encode a genuine Mantaflow sink shot.
Run with python make_scene.py --pipeline.
All transient simulation data live under TMPDIR; the blend stores that cache path.
"""
import os, sys, math, json, time, argparse, subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'out'
TMP = Path(os.environ.get('TMPDIR', str(ROOT / 'tmp')))
BLENDER = os.environ.get("ARGUS_BLENDER", "blender")  # repo: was a fixed server path
HDR = os.path.join(os.environ.get("ARGUS_ASSETS", os.path.join(os.environ.get("ARGUS_WORKSPACE", "workspace"), "assets_scenes")), "sink", "blinds_4k.hdr")  # repo: was a fixed server path
FRAMES = 444

def args_parse():
    argv = sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else sys.argv[1:]
    p=argparse.ArgumentParser()
    p.add_argument('--mode',default='build',choices=['build','bake','render','analyze','still','verify','verify_scene'])
    p.add_argument('--preview',action='store_true')
    p.add_argument('--resolution',type=int,default=160)
    p.add_argument('--samples',type=int,default=128)
    p.add_argument('--start',type=int,default=1)
    p.add_argument('--end',type=int,default=FRAMES)
    p.add_argument('--stride',type=int,default=1)
    p.add_argument('--pipeline',action='store_true')
    return p.parse_args(argv)

def setup_gpu(bpy):
    pref=bpy.context.preferences.addons['cycles'].preferences
    pref.compute_device_type='OPTIX'
    pref.get_devices()
    for d in pref.devices: d.use=(d.type=='OPTIX')
    bpy.context.scene.cycles.device='GPU'

def build(a):
    import bpy
    from mathutils import Vector
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    s=bpy.context.scene
    s.unit_settings.system='METRIC'
    s.render.engine='CYCLES'; setup_gpu(bpy)
    s.cycles.samples=a.samples
    s.cycles.use_adaptive_sampling=True; s.cycles.adaptive_threshold=.035
    s.cycles.use_denoising=True
    s.cycles.max_bounces=20; s.cycles.transmission_bounces=16
    s.cycles.transparent_max_bounces=16; s.cycles.glossy_bounces=8
    s.cycles.diffuse_bounces=4
    s.render.resolution_x=1280; s.render.resolution_y=720; s.render.resolution_percentage=100
    s.render.fps=24; s.frame_start=1; s.frame_end=a.end
    s.render.image_settings.file_format='PNG'; s.render.image_settings.color_mode='RGB'
    s.render.threads_mode='FIXED'; s.render.threads=8
    s.view_settings.view_transform='AgX'; s.view_settings.look='AgX - Medium High Contrast'
    s.render.film_transparent=False
    s.view_settings.exposure=-1.25
    def mat(name,color,metal=0,rough=.3):
        m=bpy.data.materials.new(name); m.use_nodes=True
        p=m.node_tree.nodes.get('Principled BSDF'); p.inputs['Base Color'].default_value=(*color,1)
        p.inputs['Metallic'].default_value=metal; p.inputs['Roughness'].default_value=rough
        return m,p
    steel,p=mat('Brushed stainless · anisotropic',(.43,.47,.50),1,.22)
    p.inputs['Anisotropic'].default_value=.6
    n=steel.node_tree.nodes; l=steel.node_tree.links
    tc=n.new('ShaderNodeTexCoord'); mp=n.new('ShaderNodeVectorMath'); mp.operation='MULTIPLY'; mp.inputs[1].default_value=(1800,35,35); l.new(tc.outputs['Generated'],mp.inputs[0])
    noise=n.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value=1; noise.inputs['Detail'].default_value=2; l.new(mp.outputs[0],noise.inputs['Vector'])
    bump=n.new('ShaderNodeBump'); bump.inputs['Strength'].default_value=.13; bump.inputs['Distance'].default_value=.00035; l.new(noise.outputs['Fac'],bump.inputs['Height']); l.new(bump.outputs[0],p.inputs['Normal'])
    tangent=n.new('ShaderNodeTangent'); tangent.direction_type='RADIAL'; tangent.axis='Z'; l.new(tangent.outputs[0],p.inputs['Tangent'])
    chrome,p=mat('Polished chrome',(.72,.76,.8),1,.05)
    black,p=mat('Black rubber and drain darkness',(.009,.012,.014),0,.3)
    quartz,p=mat('Charcoal quartz · mineral flecks',(.033,.039,.045),0,.35)
    p.inputs['Specular IOR Level'].default_value=.22
    n=quartz.node_tree.nodes; l=quartz.node_tree.links
    tex=n.new('ShaderNodeTexNoise'); tex.inputs['Scale'].default_value=1100; tex.inputs['Detail'].default_value=2
    tc=n.new('ShaderNodeTexCoord'); l.new(tc.outputs['Object'],tex.inputs['Vector'])
    ramp=n.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].position=.64; ramp.color_ramp.elements[0].color=(.006,.008,.011,1); ramp.color_ramp.elements[1].position=.74; ramp.color_ramp.elements[1].color=(.13,.15,.17,1)
    l.new(tex.outputs['Fac'],ramp.inputs[0]); l.new(ramp.outputs[0],p.inputs['Base Color'])
    bump=n.new('ShaderNodeBump'); bump.inputs['Strength'].default_value=.12; bump.inputs['Distance'].default_value=.0005; l.new(tex.outputs['Fac'],bump.inputs['Height']); l.new(bump.outputs[0],p.inputs['Normal'])
    tile,p=mat('Warm white glazed ceramic',(.73,.75,.73),0,.18)
    grout,p=mat('Fine warm grey grout',(.39,.41,.40),0,.8)
    wood,p=mat('Oak cabinetry',(.18,.105,.052),0,.4)
    soap,p=mat('Amber glass soap bottle',(.19,.071,.018),0,.17); p.inputs['Transmission Weight'].default_value=.65; p.inputs['IOR'].default_value=1.47
    water,p=mat('Water · IOR 1.333',(.96,.99,1),0,.015); p.inputs['Transmission Weight'].default_value=1; p.inputs['IOR'].default_value=1.333
    ab=water.node_tree.nodes.new('ShaderNodeVolumeAbsorption'); ab.inputs['Color'].default_value=(.35,.77,.92,1); ab.inputs['Density'].default_value=.22
    water.node_tree.links.new(ab.outputs[0],water.node_tree.nodes.get('Material Output').inputs['Volume'])
    foam,p=mat('Microbubble glints',(.82,.92,.96),0,.16); p.inputs['Transmission Weight'].default_value=.3
    def assign(o,m): o.data.materials.append(m); return o
    def cube(name,loc,scale,m=None,bevel=0):
        bpy.ops.mesh.primitive_cube_add(size=1,location=loc); o=bpy.context.object; o.name=name; o.dimensions=scale
        bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
        if bevel:
            mod=o.modifiers.new('Soft machined edges','BEVEL'); mod.width=bevel; mod.segments=4
            bpy.context.view_layer.objects.active=o; bpy.ops.object.modifier_apply(modifier=mod.name)
        if m: assign(o,m)
        return o
    def cyl(name,loc,r,depth,m=None,vertices=64):
        bpy.ops.mesh.primitive_cylinder_add(vertices=vertices,radius=r,depth=depth,location=loc); o=bpy.context.object; o.name=name
        if m: assign(o,m)
        for p in o.data.polygons:p.use_smooth=True
        return o
    def boolean(o,c):
        bpy.context.view_layer.objects.active=o
        mod=o.modifiers.new('Watertight cut','BOOLEAN'); mod.operation='DIFFERENCE'; mod.solver='EXACT'; mod.object=c
        bpy.ops.object.modifier_apply(modifier=mod.name)
    def rr(w,h,r,z):
        points=[]
        for cx,cy,deg in [(w/2-r,h/2-r,0),(-w/2+r,h/2-r,90),(-w/2+r,-h/2+r,180),(w/2-r,-h/2+r,270)]:
            for i in range(12):
                an=math.radians(deg+i*90/11); points.append((cx+r*math.cos(an),cy+r*math.sin(an),z))
        return points
    rings=[(.35,.25,.035,.720),(.387,.287,.042,.725),(.418,.318,.05,.740),(.439,.339,.055,.765),(.460,.360,.058,.880),(.460,.360,.058,1.25)]
    verts=[]
    for r in rings:verts.extend(rr(*r))
    N=48; faces=[tuple(range(N-1,-1,-1))]
    for k in range(len(rings)-1):
        for j in range(N): faces.append((k*N+j,k*N+(j+1)%N,(k+1)*N+(j+1)%N,(k+1)*N+j))
    faces.append(tuple(range((len(rings)-1)*N,len(rings)*N)))
    me=bpy.data.meshes.new('Basin cavity solid'); me.from_pydata(verts,[],faces); me.update()
    cavity=bpy.data.objects.new('Cavity tool',me); s.collection.objects.link(cavity)
    bore=cyl('Bore tool',(.075,.035,.69),.041,.20)
    solid=cube('SIM · solid counter minus cavity and drain',(0,0,.705),(.75,.66,.35))
    boolean(solid,cavity); boolean(solid,bore)
    solid.hide_render=True; solid.display_type='WIRE'
    mod=solid.modifiers.new('Mantaflow solid basin','FLUID'); mod.fluid_type='EFFECTOR'; mod.effector_settings.surface_distance=.001
    basin=cube('Brushed steel basin',(0,0,.785),(.508,.408,.190),steel,.008)
    boolean(basin,cavity); boolean(basin,bore)
    for p in basin.data.polygons:p.use_smooth=True
    wn=basin.modifiers.new('Weighted metal normals','WEIGHTED_NORMAL'); wn.keep_sharp=True; wn.weight=40
    bpy.data.objects.remove(cavity,do_unlink=True); bpy.data.objects.remove(bore,do_unlink=True)
    counter=cube('Quartz countertop',(0,0,.866),(2.6,1.22,.035),quartz,.008)
    opening=cube('Sink opening',(0,0,.87),(.498,.398,.25),None,.012); boolean(counter,opening); bpy.data.objects.remove(opening,do_unlink=True)
    cube('Cabinet fascia',(0,-.555,.43),(2.5,.035,.83),wood,.004)
    # Doors and shadow gaps are subordinate to the water.
    for x in [-.92,-.31,.31,.92]:cube('Oak front panel',(x,-.563,.43),(.598,.018,.79),wood,.003)
    cube('Tile grout backing',(0,.605,1.30),(4.6,.035,1.12),grout)
    for row in range(10):
        for col in range(23):
            x=(col-11)*.204+(row%2)*.102
            cube('Subway tile',(x,.578,.925+row*.085),(.200,.014,.081),tile,.002)
    # Drain lip: open torus, not a surface across the opening.
    bpy.ops.mesh.primitive_torus_add(major_segments=64,minor_segments=12,location=(.075,.035,.723),major_radius=.042,minor_radius=.003)
    assign(bpy.context.object,chrome); bpy.context.object.name='Drain polished rim'
    cyl('Dark drain pipe beneath the outflow',(.075,.035,.590),.041,.025,black)
    # Stopper is both the visible plug and an animated collision object.
    stopper=cyl('Pop-up stopper · animated collision',(.075,.035,.714),.046,.019,chrome)
    bevel=stopper.modifiers.new('Stopper rounded edge','BEVEL'); bevel.width=.002; bevel.segments=3
    bpy.context.view_layer.objects.active=stopper; bpy.ops.object.modifier_apply(modifier=bevel.name)
    mod=stopper.modifiers.new('Animated drain seal','FLUID'); mod.fluid_type='EFFECTOR'; mod.effector_settings.surface_distance=0; mod.effector_settings.subframes=1
    for fr,z in [(1,.714),(255,.714),(274,.890),(FRAMES,.890)]:stopper.location.z=z; stopper.keyframe_insert(data_path='location',frame=fr)
    stem=cyl('Stopper lifting stem',(.075,.035,.690),.004,.075,chrome); stem.parent=stopper; stem.matrix_parent_inverse=stopper.matrix_world.inverted()
    # Sink strainer tube, visible inside the bore.
    bpy.ops.mesh.primitive_torus_add(major_segments=64,minor_segments=12,location=(.075,.035,.690),major_radius=.040,minor_radius=.0015)
    assign(bpy.context.object,steel)
    outflow=cyl('SIM · drain outflow',(.075,.035,.650),.039,.072)
    outflow.hide_render=True; outflow.display_type='WIRE'
    mod=outflow.modifiers.new('Remove liquid below drain','FLUID'); mod.fluid_type='FLOW'; fs=mod.flow_settings; fs.flow_type='LIQUID'; fs.flow_behavior='OUTFLOW'; fs.surface_distance=0
    # Faucet tube with a flowing continuous circular bend.
    points=[(-.080,.252,.895),(-.080,.252,1.090)]
    for i in range(31):
        th=math.pi-i*math.pi/30
        points.append((-.080,.132+.120*math.cos(th),1.090+.120*math.sin(th)))
    # Traverse back to front (y .252 to .012) over the arch.
    points=[(-.080,.252,.895),(-.080,.252,1.090)]+[(-.080,.132+.120*math.cos(i*math.pi/30),1.090+.120*math.sin(i*math.pi/30)) for i in range(31)]+[(-.080,.012,1.070)]
    cu=bpy.data.curves.new('Swan neck path','CURVE'); cu.dimensions='3D'; cu.resolution_u=16; cu.bevel_depth=.013; cu.bevel_resolution=6
    spl=cu.splines.new('POLY'); spl.points.add(len(points)-1)
    for p,co in zip(spl.points,points):p.co=(*co,1)
    faucet=bpy.data.objects.new('Chrome swan-neck tap',cu); s.collection.objects.link(faucet); assign(faucet,chrome)
    cyl('Faucet mounting collar',(-.080,.252,.895),.026,.025,chrome)
    cyl('Aerator sleeve',(-.080,.012,1.073),.0155,.020,chrome)
    cyl('Aerator dark inner opening',(-.080,.012,1.0628),.0125,.001,black)
    handle=cube('Tap lever',(-.015,.25,.935),(.065,.014,.014),chrome,.005)
    handle.rotation_euler.y=0; handle.keyframe_insert(data_path='rotation_euler',frame=1)
    handle.rotation_euler.y=-.45; handle.keyframe_insert(data_path='rotation_euler',frame=13); handle.keyframe_insert(data_path='rotation_euler',frame=224)
    handle.rotation_euler.y=0; handle.keyframe_insert(data_path='rotation_euler',frame=233)
    source=cyl('SIM · tap inflow',(-.080,.012,1.067),.012,.006)
    source.hide_render=True; source.display_type='WIRE'
    mod=source.modifiers.new('Tap FLIP source','FLUID'); mod.fluid_type='FLOW'; fs=mod.flow_settings; fs.flow_type='LIQUID'; fs.flow_behavior='INFLOW'; fs.flow_source='MESH'; fs.surface_distance=0; fs.use_initial_velocity=True; fs.velocity_coord=(0,0,-1.0); fs.subframes=1
    for fr,on in [(1,False),(12,False),(13,True),(229,True),(230,False),(FRAMES,False)]:fs.use_inflow=on; fs.keyframe_insert(data_path='use_inflow',frame=fr)
    # Modest tangible props set scale, away from the sink.
    cyl('Amber hand-soap bottle',(.39,.26,.945),.030,.125,soap)
    cyl('Soap pump collar',(.39,.26,1.013),.015,.022,black)
    cube('Soap pump',(.405,.26,1.03),(.063,.012,.012),black,.004)
    # Folded linen towel.
    linen,p=mat('Sage linen',(.17,.24,.21),0,.93)
    for k in range(3):cube('Folded hand towel',(-.41,.17,.896+k*.005),(.15,.23,.008),linen,.006)
    # Liquid domain: only the basin and falling stream.
    domain=cube('WATER · Mantaflow FLIP liquid',(0,0,.873),(.552,.452,.466),water)
    for p in domain.data.polygons:p.use_smooth=True
    mod=domain.modifiers.new('Real FLIP fluid simulation','FLUID'); mod.fluid_type='DOMAIN'; ds=mod.domain_settings
    ds.domain_type='LIQUID'; ds.resolution_max=a.resolution; ds.cache_type='MODULAR'
    ds.cache_frame_start=1; ds.cache_frame_end=a.end; ds.cache_directory=str(TMP/('cache_preview' if a.preview else 'cache_final'))
    ds.cache_data_format='UNI'; ds.cache_mesh_format='BOBJECT'
    ds.use_mesh=True; ds.mesh_scale=2; ds.mesh_smoothen_pos=2; ds.mesh_smoothen_neg=2
    ds.mesh_particle_radius=1.6; ds.flip_ratio=.97; ds.particle_randomness=.1
    ds.timesteps_min=8; ds.timesteps_max=8; ds.time_scale=1
    ds.use_fractions=False; ds.particle_number=2; ds.particle_min=8; ds.particle_max=16
    # Real secondary particles from the FLIP surface are optional; the final mesh carries splashes.
    ds.use_spray_particles=True; ds.use_foam_particles=True; ds.use_bubble_particles=True
    ds.sndparticle_life_min=.2; ds.sndparticle_life_max=1.2
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1,radius=1,location=(0,0,-5))
    droplet=bpy.context.object; droplet.name='Whitewater instance · simulated secondary particles'; assign(droplet,foam)
    for ps in domain.particle_systems:
        if ps.settings.type in {'FOAM','BUBBLE','SPRAY'}:
            ps.settings.render_type='OBJECT'; ps.settings.instance_object=droplet; ps.settings.particle_size=.00055; ps.settings.size_random=.35
    ds.use_collision_border_bottom=False
    for fr,hidden in [(1,True),(12,True),(13,False),(FRAMES,False)]:
        domain.hide_render=hidden;domain.keyframe_insert(data_path='hide_render',frame=fr)
    # A localized weak vortex initiates angular momentum only when the stopper opens.
    bpy.ops.object.effector_add(type='VORTEX',location=(.075,.035,.722)); vortex=bpy.context.object; vortex.name='Drain circulation · physical force field'
    vortex.field.shape='POINT'; vortex.field.falloff_power=2; vortex.field.use_max_distance=True; vortex.field.distance_max=.14
    for fr,strength in [(1,0),(255,0),(280,.045),(340,.025),(370,0),(444,0)]:vortex.field.strength=strength; vortex.field.keyframe_insert(data_path='strength',frame=fr)
    # World and the soft window reflection.
    w=bpy.data.worlds.new('Blinds daylight'); w.use_nodes=True; s.world=w
    n=w.node_tree.nodes; l=w.node_tree.links; env=n.new('ShaderNodeTexEnvironment'); env.image=bpy.data.images.load(HDR); env.image.pack()
    l.new(env.outputs['Color'],n.get('Background').inputs['Color']); n.get('Background').inputs['Strength'].default_value=.45
    def aim(o,pt):o.rotation_euler=(Vector(pt)-o.location).to_track_quat('-Z','Y').to_euler()
    def area(name,loc,power,color,size,sizey,target):
        d=bpy.data.lights.new(name,'AREA'); d.energy=power; d.color=color; d.shape='RECTANGLE'; d.size=size; d.size_y=sizey
        o=bpy.data.objects.new(name,d); s.collection.objects.link(o); o.location=loc; aim(o,target)
    area('Window softbox',(-.65,-.25,1.8),150,(1,.93,.83),1.2,.8,(0,0,.78))
    area('Long reflection on steel',(.5,.33,1.5),70,(.80,.9,1),.65,.14,(0,0,.8))
    def camera(name,loc,target,lens):
        d=bpy.data.cameras.new(name); o=bpy.data.objects.new(name,d); s.collection.objects.link(o); o.location=loc; d.lens=lens; d.clip_start=.01; aim(o,target); return o
    c1=camera('01 · filling / low three-quarter',(.65,-.91,1.40),(-.012,.025,.97),42)
    c1.keyframe_insert(data_path='location',frame=1); c1.keyframe_insert(data_path='rotation_euler',frame=1)
    c1.location=(.55,-.88,1.37); aim(c1,(-.01,.025,.96)); c1.keyframe_insert(data_path='location',frame=254); c1.keyframe_insert(data_path='rotation_euler',frame=254)
    c2=camera('02 · draining / overhead',(.25,-.36,1.58),(.025,.01,.76),49)
    c2.keyframe_insert(data_path='location',frame=255); c2.keyframe_insert(data_path='rotation_euler',frame=255)
    c2.location=(.19,-.31,1.53); aim(c2,(.035,.015,.75)); c2.keyframe_insert(data_path='location',frame=444); c2.keyframe_insert(data_path='rotation_euler',frame=444)
    s.camera=c1
    marker=s.timeline_markers.new('FILL · tap opens',frame=1); marker.camera=c1
    marker=s.timeline_markers.new('DRAIN · stopper lifts',frame=255); marker.camera=c2
    for ob in [c1,c2,stopper,handle]:
        if ob.animation_data and ob.animation_data.action:
            for fc in ob.animation_data.action.fcurves:
                for kp in fc.keyframe_points:kp.interpolation='LINEAR'
    s['simulation_notes']='True Mantaflow FLIP. Solid basin obstacle; fixed 8 substeps; animated collision stopper; cylindrical drain outflow; physically simulated vortex force.'
    s['timeline']='13–229 tap on; 230 tap off; 255 overhead cut; 255–274 stopper lifts; 444 end.'
    s.frame_set(1)
    OUT.mkdir(exist_ok=True); (OUT/'frames').mkdir(exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/('preview.blend' if a.preview else 'scene.blend')),relative_remap=False)

def domain(bpy):return bpy.data.objects['WATER · Mantaflow FLIP liquid']
def load(a):
    import bpy
    bpy.ops.wm.open_mainfile(filepath=str(OUT/('preview.blend' if a.preview else 'scene.blend')))
    return bpy

def bake(a):
    bpy=load(a); s=bpy.context.scene
    bpy.context.preferences.filepaths.save_version=0
    o=domain(bpy); bpy.context.view_layer.objects.active=o; o.select_set(True)
    ds=o.modifiers['Real FLIP fluid simulation'].domain_settings
    # A combined ALL bake produces each liquid mesh while the solver proceeds.
    ds.cache_type='ALL'
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/('preview.blend' if a.preview else 'scene.blend')),relative_remap=False)
    bpy.ops.fluid.bake_all()
    s.frame_set(min(240,s.frame_end))
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/('preview.blend' if a.preview else 'scene.blend')),relative_remap=False)
    (TMP/('preview.done' if a.preview else 'final.done')).write_text('complete\n')

def import_fluid_surface(bpy, frame):
    """Read the solver's bobj surface while baking, before baked flags are saved."""
    import gzip, struct
    import numpy as np
    o=domain(bpy); ds=o.modifiers['Real FLIP fluid simulation'].domain_settings
    path=Path(bpy.path.abspath(ds.cache_directory))/'mesh'/f'fluid_mesh_{frame:04d}.bobj.gz'
    with gzip.open(path,'rb') as f:
        count=struct.unpack('<i',f.read(4))[0]
        verts=np.frombuffer(f.read(count*12),dtype='<f4').reshape(-1,3).copy()
        count=struct.unpack('<i',f.read(4))[0]; f.read(count*12)
        count=struct.unpack('<i',f.read(4))[0]
        faces=np.frombuffer(f.read(count*12),dtype='<i4').reshape(-1,3).copy()
    old=bpy.data.objects.get('Baked FLIP surface · live cache reader')
    if old:
        oldmesh=old.data; bpy.data.objects.remove(old,do_unlink=True); bpy.data.meshes.remove(oldmesh)
    me=bpy.data.meshes.new('Mantaflow solver surface')
    me.from_pydata(verts.tolist(),[],faces.tolist()); me.update()
    ob=bpy.data.objects.new('Baked FLIP surface · live cache reader',me); bpy.context.scene.collection.objects.link(ob)
    ob.location=(0,0,.873); ob.scale=(.552,)*3
    ob.data.materials.append(bpy.data.materials['Water · IOR 1.333'])
    for p in me.polygons:p.use_smooth=True
    o.hide_render=True
    import_secondary_particles(bpy, frame, ds)
    return ob

def import_secondary_particles(bpy, frame, ds):
    """Instance tiny glints at actual Mantaflow foam/bubble/spray cache positions."""
    import gzip, struct
    import numpy as np
    path=Path(bpy.path.abspath(ds.cache_directory))/'particles'/f'ppSnd_{frame:04d}.uni'
    name='Baked whitewater · live cache reader'
    if bpy.data.materials.get('Microbubble glints') is None:
        foam=bpy.data.materials.new('Microbubble glints');foam.use_nodes=True
        p=foam.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(.82,.92,.96,1);p.inputs['Roughness'].default_value=.16;p.inputs['Transmission Weight'].default_value=.3
    old=bpy.data.objects.get(name)
    if old:
        me=old.data; bpy.data.objects.remove(old,do_unlink=True); bpy.data.meshes.remove(me)
    if not path.exists():return
    with gzip.open(path,'rb') as f:raw=f.read()
    if raw[:4]!=b'PB02':return
    count,nx,ny,nz,kind,stride=struct.unpack('<6i',raw[4:28])
    if count==0:return
    data=np.frombuffer(raw[292:],dtype=np.dtype([('pos','<f4',3),('flag','<i4')]))
    # Particle positions are in solver-cell coordinates. No invented trajectories.
    pos=data['pos'].astype(float)*(.552/nx)+np.array([-.276,-.226,.640])
    keep=(pos[:,2]>.723)&(abs(pos[:,0])<.225)&(abs(pos[:,1])<.173)
    pos=pos[keep][::3]
    me=bpy.data.meshes.new('Secondary particle points');me.from_pydata(pos.tolist(),[],[]);me.update()
    ob=bpy.data.objects.new(name,me);bpy.context.scene.collection.objects.link(ob)
    ng=bpy.data.node_groups.get('Small simulated whitewater instances')
    if ng is None:
        ng=bpy.data.node_groups.new('Small simulated whitewater instances','GeometryNodeTree')
        ng.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry')
        ng.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
        nodes=ng.nodes; links=ng.links
        inp=nodes.new('NodeGroupInput');out=nodes.new('NodeGroupOutput')
        pts=nodes.new('GeometryNodeMeshToPoints');pts.mode='VERTICES';links.new(inp.outputs['Geometry'],pts.inputs['Mesh'])
        ico=nodes.new('GeometryNodeMeshIcoSphere');ico.inputs['Radius'].default_value=.00055;ico.inputs['Subdivisions'].default_value=1
        mat=nodes.new('GeometryNodeSetMaterial');mat.inputs['Material'].default_value=bpy.data.materials['Microbubble glints'];links.new(ico.outputs['Mesh'],mat.inputs['Geometry'])
        inst=nodes.new('GeometryNodeInstanceOnPoints');links.new(pts.outputs['Points'],inst.inputs['Points']);links.new(mat.outputs['Geometry'],inst.inputs['Instance']);links.new(inst.outputs['Instances'],out.inputs['Geometry'])
    mod=ob.modifiers.new('Real secondary particle instances','NODES');mod.node_group=ng

def render(a):
    bpy=load(a); s=bpy.context.scene; setup_gpu(bpy)
    s.cycles.samples=a.samples; s.render.threads=4
    s.render.use_persistent_data=True
    staging=TMP/'render_staging';staging.mkdir(parents=True,exist_ok=True)
    ds=domain(bpy).modifiers['Real FLIP fluid simulation'].domain_settings
    cache=Path(bpy.path.abspath(ds.cache_directory))
    for frame in range(a.start,a.end+1,a.stride):
        dest=OUT/'frames'/f'{frame:04d}.png'
        if dest.exists():continue
        mesh=cache/'mesh'/f'fluid_mesh_{frame:04d}.bobj.gz'
        while not mesh.exists():time.sleep(2)
        # Wait until gzip has been closed, then advance through the cache.
        last=-1
        for _ in range(120):
            size=mesh.stat().st_size
            if size==last and size>20:break
            last=size;time.sleep(.5)
        s.frame_set(frame); import_fluid_surface(bpy, frame); bpy.context.view_layer.update()
        tmp=staging/f'{frame:04d}.tmp.png'; s.render.filepath=str(tmp)
        bpy.ops.render.render(write_still=True); tmp.replace(dest)
        print('FRAME_DONE',frame,flush=True)

def analyze(a):
    import gzip, struct
    import numpy as np
    bpy=load(a); o=domain(bpy)
    ds=o.modifiers['Real FLIP fluid simulation'].domain_settings
    cache=Path(bpy.path.abspath(ds.cache_directory))
    rows=[]
    for fr in sorted(set([1,13,229,254,274,a.end]+list(range(24,a.end+1,24)))):
        path=cache/'mesh'/f'fluid_mesh_{fr:04d}.bobj.gz'
        if not path.exists():continue
        with gzip.open(path,'rb') as f:
            count=struct.unpack('<i',f.read(4))[0]
            v=np.frombuffer(f.read(count*12),'<f4').reshape(-1,3).astype(np.float64)*.552+np.array([0,0,.873])
            count=struct.unpack('<i',f.read(4))[0];f.read(count*12)
            count=struct.unpack('<i',f.read(4))[0];t=np.frombuffer(f.read(count*12),'<i4').reshape(-1,3)
        vol=abs(np.einsum('ij,ij->i',v[t[:,0]],np.cross(v[t[:,1]],v[t[:,2]])).sum()/6)*1000
        leaks=int(np.count_nonzero((v[:,2]<.708)&(((v[:,0]-.075)**2+(v[:,1]-.035)**2)>.050**2)))
        central=v[(abs(v[:,0])<.16)&(abs(v[:,1])<.11)&(v[:,2]<.89)]
        rows.append(dict(frame=fr,seconds=round(fr/24,3),litres=round(vol,4),vertices=len(v),leak_vertices=leaks,central_z90=round(float(np.quantile(central[:,2],.9)),4) if len(central) else None))
    dest=OUT/('volumes_preview.json' if a.preview else 'volumes.json');dest.write_text(json.dumps(rows,indent=2));print(json.dumps(rows,indent=2))

def still(a):
    bpy=load(a); s=bpy.context.scene; setup_gpu(bpy); s.cycles.samples=a.samples
    s.frame_set(a.start); import_fluid_surface(bpy, a.start); s.render.filepath=str(OUT/f'check_{"preview" if a.preview else "final"}_{a.start:04d}.png'); bpy.ops.render.render(write_still=True)

def verify_scene(a):
    bpy=load(a);s=bpy.context.scene;o=domain(bpy);d=o.modifiers['Real FLIP fluid simulation'].domain_settings
    assert d.has_cache_baked_data and d.has_cache_baked_mesh and d.has_cache_baked_particles
    assert d.domain_type=='LIQUID' and o.data.shape_keys is None
    report={'native_baked_data':d.has_cache_baked_data,'native_baked_mesh':d.has_cache_baked_mesh,'native_baked_particles':d.has_cache_baked_particles,'resolution':d.resolution_max,'mesh_scale':d.mesh_scale,'fixed_substeps':[d.timesteps_min,d.timesteps_max],'cache_directory':bpy.path.abspath(d.cache_directory),'native_mesh_vertices':{}}
    for frame in (1,240,300,444):
        s.frame_set(frame);ev=o.evaluated_get(bpy.context.evaluated_depsgraph_get());me=ev.to_mesh()
        report['native_mesh_vertices'][str(frame)]=len(me.vertices);ev.to_mesh_clear()
    assert report['native_mesh_vertices']['1'] in (0,8)
    assert report['native_mesh_vertices']['240']>1000
    flow=bpy.data.objects['SIM · tap inflow'].modifiers['Tap FLIP source'].flow_settings
    report['tap_enabled']={}
    for frame,expected in ((12,False),(13,True),(229,True),(230,False)):
        s.frame_set(frame);assert flow.use_inflow==expected;report['tap_enabled'][str(frame)]=flow.use_inflow
    report['packed_environment']=bool(bpy.data.images.get('blinds_4k.hdr').packed_file)
    assert report['packed_environment']
    (OUT/'native_scene_verification.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))

def verify(a):
    from PIL import Image, ImageDraw
    missing=[]
    for frame in range(1,FRAMES+1):
        p=OUT/'frames'/f'{frame:04d}.png'
        if not p.exists():missing.append(frame);continue
        with Image.open(p) as im:
            if im.size!=(1280,720):raise RuntimeError(f'Wrong frame size: {p}')
            im.verify()
    if missing:raise RuntimeError(f'Missing frames: {missing}')
    beats=[1,48,120,216,240,274,312,384,444]
    sheet=Image.new('RGB',(1440,879),(24,28,31));draw=ImageDraw.Draw(sheet)
    for index,frame in enumerate(beats):
        with Image.open(OUT/'frames'/f'{frame:04d}.png') as im:
            im.thumbnail((480,270));x=(index%3)*480;y=(index//3)*293
            sheet.paste(im,(x,y));draw.text((x+10,y+274),f'Frame {frame:04d}  |  {(frame-1)/24:.2f} s',fill=(235,237,239))
    sheet.save(OUT/'contact_sheet.jpg',quality=94)
    result=subprocess.run(['ffprobe','-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=codec_name,width,height,pix_fmt,avg_frame_rate,nb_read_frames,duration','-of','json',str(OUT/'video.mp4')],check=True,capture_output=True,text=True)
    report=json.loads(result.stdout);stream=report['streams'][0]
    assert stream['codec_name']=='h264' and stream['pix_fmt']=='yuv420p'
    assert int(stream['width'])==1280 and int(stream['height'])==720
    assert stream['avg_frame_rate']=='24/1' and int(stream['nb_read_frames'])==FRAMES
    report['png_frames_verified']=FRAMES;report['contact_sheet_frames']=beats
    (OUT/'verification.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))

def pipeline(a):
    OUT.mkdir(exist_ok=True); TMP.mkdir(parents=True,exist_ok=True)
    def command(mode,*more):return [BLENDER,'-b','--python-exit-code','1','-t','8','-P',str(Path(__file__).resolve()),'--','--mode',mode,*more]
    subprocess.run(command('build','--resolution',str(a.resolution),'--samples',str(a.samples)),check=True)
    with open(OUT/'bake.log','w') as log:
        baker=subprocess.Popen(command('bake'),stdout=log,stderr=subprocess.STDOUT)
        time.sleep(4)
        workers=[]; logs=[]
        for start in (1,2):
            lg=open(OUT/f'render_{start}.log','w'); logs.append(lg)
            workers.append(subprocess.Popen(command('render','--start',str(start),'--stride','2','--samples',str(a.samples)),stdout=lg,stderr=subprocess.STDOUT))
        for worker in workers:
            if worker.wait()!=0:raise RuntimeError('Render worker failed')
        if baker.wait()!=0:raise RuntimeError('Bake failed')
        for lg in logs:lg.close()
    subprocess.run(command('analyze'),check=True)
    subprocess.run(command('verify_scene'),check=True)
    subprocess.run(['ffmpeg','-y','-framerate','24','-i',str(OUT/'frames/%04d.png'),'-c:v','libx264','-preset','slow','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(OUT/'video.mp4')],check=True)
    verify(a)

if __name__=='__main__':
    a=args_parse()
    if a.pipeline:pipeline(a)
    else:globals()[a.mode](a)
