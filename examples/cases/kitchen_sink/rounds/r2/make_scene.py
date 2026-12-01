#!/usr/bin/env python3
"""Build, bake, render and encode a physically simulated sink film.
Run with python make_scene.py all.
Blender stages are dispatched automatically; all caches live under TMPDIR.
"""
import os, sys, json, time, math, argparse, subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'out'
TMP=Path(os.environ.get('TMPDIR',str(ROOT/'tmp')))
BLENDER=os.environ.get('ARGUS_BLENDER','blender')  # repo: was a fixed server path
HDR=os.path.join(os.environ.get('ARGUS_ASSETS',os.path.join(os.environ.get('ARGUS_WORKSPACE','workspace'),'assets_scenes')),'sink','blinds_4k.hdr')  # repo: was a fixed server path
END=444
os.environ.setdefault('XDG_CACHE_HOME',str(TMP/'xdg_cache'))
os.environ.setdefault('CUDA_CACHE_PATH',str(TMP/'cuda_cache'))
os.environ.setdefault('OPTIX_CACHE_PATH',str(TMP/'optix_cache'))

def argsparse():
    argv=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else sys.argv[1:]
    p=argparse.ArgumentParser(); p.add_argument('stage',nargs='?',default='all')
    p.add_argument('--preview',action='store_true'); p.add_argument('--worker',type=int,default=0)
    p.add_argument('--frame',type=int,default=210); p.add_argument('--resolution',type=int,default=160)
    return p.parse_args(argv)

def build(a):
    import bpy
    from mathutils import Vector
    bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
    s=bpy.context.scene; s.frame_start=1; s.frame_end=END; s.render.fps=24
    s.unit_settings.system='METRIC'; s.gravity=(0,0,-9.81)
    def mat(name,color,metal=0,rough=.3):
        m=bpy.data.materials.new(name); m.diffuse_color=(*color,1); m.use_nodes=True
        p=m.node_tree.nodes.get('Principled BSDF'); p.inputs['Base Color'].default_value=(*color,1); p.inputs['Metallic'].default_value=metal; p.inputs['Roughness'].default_value=rough
        return m,p
    steel,p=mat('Brushed stainless steel',(.48,.53,.57),1,.22); p.inputs['Anisotropic'].default_value=.6
    n=steel.node_tree.nodes; l=steel.node_tree.links
    tex=n.new('ShaderNodeTexNoise'); tex.inputs['Scale'].default_value=360; tex.inputs['Detail'].default_value=2
    coord=n.new('ShaderNodeTexCoord'); mapping=n.new('ShaderNodeVectorMath'); mapping.operation='MULTIPLY'; mapping.inputs[1].default_value=(1,70,3)
    l.new(coord.outputs['Generated'],mapping.inputs[0]); l.new(mapping.outputs[0],tex.inputs['Vector'])
    bump=n.new('ShaderNodeBump'); bump.inputs['Strength'].default_value=.12; bump.inputs['Distance'].default_value=.00015; l.new(tex.outputs['Fac'],bump.inputs['Height']); l.new(bump.outputs[0],p.inputs['Normal'])
    chrome,p=mat('Polished chrome',(.70,.76,.80),1,.055)
    quartz,p=mat('Graphite quartz',(.028,.033,.037),0,.35)
    n=quartz.node_tree.nodes; l=quartz.node_tree.links; tex=n.new('ShaderNodeTexNoise'); tex.inputs['Scale'].default_value=330
    ramp=n.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].position=.57; ramp.color_ramp.elements[0].color=(.009,.012,.016,1); ramp.color_ramp.elements[1].position=.74; ramp.color_ramp.elements[1].color=(.12,.14,.15,1)
    l.new(tex.outputs['Fac'],ramp.inputs[0]); l.new(ramp.outputs[0],p.inputs['Base Color'])
    bump=n.new('ShaderNodeBump'); bump.inputs['Strength'].default_value=.15; bump.inputs['Distance'].default_value=.0003; l.new(tex.outputs['Fac'],bump.inputs['Height']); l.new(bump.outputs[0],p.inputs['Normal'])
    water,p=mat('Water • IOR 1.333',(.96,.99,1),0,.015); p.inputs['Transmission Weight'].default_value=1; p.inputs['IOR'].default_value=1.333
    n=water.node_tree.nodes; l=water.node_tree.links; absorb=n.new('ShaderNodeVolumeAbsorption'); absorb.inputs['Color'].default_value=(.64,.87,.95,1); absorb.inputs['Density'].default_value=.35; l.new(absorb.outputs[0],n.get('Material Output').inputs['Volume'])
    tile,p=mat('Ivory glazed ceramic',(.82,.83,.78),0,.19)
    grout,p=mat('Warm grey grout',(.29,.31,.30),0,.8)
    black,p=mat('Drain shadow',(.012,.015,.017),.3,.27)
    brass,p=mat('Muted brass soap pump',(.43,.27,.09),.8,.22)
    soap,p=mat('Olive glass soap bottle',(.15,.22,.13),0,.25)
    def cube(name,loc,scale,material=None,bevel=0):
        bpy.ops.mesh.primitive_cube_add(size=1,location=loc); o=bpy.context.object; o.name=name; o.dimensions=scale; bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
        if bevel:
            m=o.modifiers.new('Soft manufactured edges','BEVEL'); m.width=bevel; m.segments=5; bpy.context.view_layer.objects.active=o; bpy.ops.object.modifier_apply(modifier=m.name)
        if material:o.data.materials.append(material)
        return o
    def cyl(name,loc,r,depth,material=None):
        bpy.ops.mesh.primitive_cylinder_add(vertices=64,radius=r,depth=depth,location=loc); o=bpy.context.object; o.name=name
        if material:o.data.materials.append(material)
        for f in o.data.polygons:f.use_smooth=(len(f.vertices)==4)
        return o
    def difference(o,c):
        bpy.context.view_layer.objects.active=o; m=o.modifiers.new('Machined cavity','BOOLEAN'); m.operation='DIFFERENCE'; m.solver='EXACT'; m.object=c; bpy.ops.object.modifier_apply(modifier=m.name)
    def effector(o):
        m=o.modifiers.new('Liquid collision','FLUID'); m.fluid_type='EFFECTOR'; m.effector_settings.surface_distance=.001; m.effector_settings.subframes=1
        return m
    def invisible(o):
        for key in ['visible_camera','visible_diffuse','visible_glossy','visible_transmission','visible_volume_scatter','visible_shadow']:setattr(o,key,False)
    # Keep simulation inputs active in render evaluation, but invisible to rays.
    # Solid boolean obstacle, entirely separate from the visible steel.
    cavity=cube('Basin cavity tool',(0,0,.255),(.42,.30,.47),bevel=.034)
    bore=cyl('Bore tool',(.105,.025,-.025),.024,.30)
    obstacle=cube('SIM • solid countertop minus cavity and bore',(0,0,.005),(.90,.66,.29))
    difference(obstacle,cavity); difference(obstacle,bore); effector(obstacle); invisible(obstacle); obstacle.display_type='WIRE'
    basin=cube('Deep drawn stainless basin',(0,0,.076),(.458,.338,.148),steel,.025); difference(basin,cavity); difference(basin,bore)
    for p in basin.data.polygons:p.use_smooth=True
    bevel=basin.modifiers.new('Rim edge glint','BEVEL'); bevel.width=.0015; bevel.segments=3
    norm=basin.modifiers.new('Weighted surface normals','WEIGHTED_NORMAL')
    counter=cube('Quartz worktop',(0,0,.126),(2.6,1.2,.045),quartz,.008)
    hole=cube('Counter cutout',(0,0,.16),(.444,.324,.25),bevel=.026); difference(counter,hole)
    for o in [cavity,bore,hole]:bpy.data.objects.remove(o,do_unlink=True)
    # The real drain opens when this small collision disc lifts by 22 mm.
    drain=cyl('Drain flange',(.105,.025,.023),.033,.004,chrome)
    cut=cyl('Flange hole',(.105,.025,.023),.024,.04); difference(drain,cut); bpy.data.objects.remove(cut,do_unlink=True)
    tube=cyl('Drain throat',(.105,.025,-.020),.024,.080,steel); cut=cyl('Tube hollow',(.105,.025,-.020),.0218,.10); difference(tube,cut); bpy.data.objects.remove(cut,do_unlink=True)
    cyl('Dark pipe interior',(.105,.025,-.065),.022,.003,black)
    stopper=cyl('Pop-up stopper • animated collision',(.105,.025,.029),.0258,.016,chrome); effector(stopper)
    stopper.keyframe_insert(data_path='location',frame=1); stopper.keyframe_insert(data_path='location',frame=248); stopper.location.z+=.022; stopper.keyframe_insert(data_path='location',frame=264)
    stem=cyl('Stopper stem',(.105,.025,.014),.003,.045,chrome); stem.parent=stopper; stem.matrix_parent_inverse=stopper.matrix_world.inverted()
    # Curved gooseneck faucet, made from a smooth beveled path.
    def pipe(name,points,r,material):
        cu=bpy.data.curves.new(name,'CURVE'); cu.dimensions='3D'; cu.resolution_u=24; cu.bevel_depth=r; cu.bevel_resolution=5
        sp=cu.splines.new('BEZIER'); sp.bezier_points.add(len(points)-1)
        for b,co in zip(sp.bezier_points,points):b.co=co; b.handle_left_type='AUTO'; b.handle_right_type='AUTO'
        ob=bpy.data.objects.new(name,cu); s.collection.objects.link(ob); ob.data.materials.append(material); return ob
    cyl('Faucet foot',(-.075,.225,.153),.032,.010,chrome)
    pipe('Chrome swan-neck tap',[(-.075,.225,.15),(-.075,.225,.33),(-.075,.205,.415),(-.075,.12,.445),(-.075,.045,.407),(-.075,.035,.332)],.014,chrome)
    cyl('Aerator collar',(-.075,.035,.330),.016,.025,chrome)
    cyl('Aerator black screen',(-.075,.035,.317),.012,.001,black)
    cyl('Tap control base',(.015,.225,.16),.019,.024,chrome)
    lever=pipe('Tap lever',[(.015,.225,.175),(.015,.221,.225),(.055,.215,.235)],.006,chrome)
    # Secondary kitchen details, kept out of the basin silhouette.
    cube('Tile backing',(0,.46,.44),(3.3,.025,.62),grout)
    for row in range(5):
        for col in range(16):
            x=-1.5+col*.20+(row%2)*.10
            cube('Glazed subway tile',(x,.442,.20+row*.105),(.195,.018,.100),tile,.003)
    bottle=cube('Olive soap dispenser',(.37,.24,.215),(.070,.070,.13),soap,.015)
    cyl('Soap neck',(.37,.24,.292),.013,.025,brass)
    pipe('Soap pump',[(.37,.24,.306),(.37,.22,.310),(.37,.195,.310)],.006,brass)
    # A real FLIP inflow, restricted to the aerator opening.
    inflow=cyl('SIM • faucet inflow',(-.075,.035,.315),.0075,.006)
    m=inflow.modifiers.new('Faucet liquid inflow','FLUID'); m.fluid_type='FLOW'; f=m.flow_settings; f.flow_type='LIQUID'; f.flow_behavior='INFLOW'; f.surface_distance=0; f.use_initial_velocity=True; f.velocity_coord=(.12,.08,-1.0); f.subframes=1
    for frame,on in [(1,False),(12,False),(13,True),(227,True),(228,False),(END,False)]:f.use_inflow=on; f.keyframe_insert(data_path='use_inflow',frame=frame)
    invisible(inflow); inflow.display_type='WIRE'
    outflow=cyl('SIM • outflow inside drain bore',(.105,.025,-.065),.021,.060)
    m=outflow.modifiers.new('Drain liquid outflow','FLUID'); m.fluid_type='FLOW'; m.flow_settings.flow_type='LIQUID'; m.flow_settings.flow_behavior='OUTFLOW'; m.flow_settings.surface_distance=0
    invisible(outflow); outflow.display_type='WIRE'
    domain=cube('WATER • Mantaflow FLIP domain',(0,.015,.1425),(.54,.43,.485),water)
    m=domain.modifiers.new('Baked liquid surface','FLUID'); m.fluid_type='DOMAIN'; d=m.domain_settings; d.domain_type='LIQUID'
    d.resolution_max=80 if a.preview else a.resolution; d.cache_type='ALL'; d.cache_frame_start=1; d.cache_frame_end=END; d.cache_directory=str(TMP/('cache_preview_v4' if a.preview else 'cache_final'))
    d.cache_data_format='UNI'; d.cache_mesh_format='BOBJECT'; d.cache_resumable=False
    d.use_mesh=True; d.mesh_scale=2; d.mesh_smoothen_pos=2; d.mesh_smoothen_neg=2; d.mesh_particle_radius=1.6; d.particle_radius=1.0; d.flip_ratio=.97
    d.use_adaptive_timesteps=True; d.timesteps_min=8; d.timesteps_max=8
    for frame,speed in [(1,.8),(228,.8),(244,1.0),(264,1.25),(END,1.25)]:d.time_scale=speed; d.keyframe_insert(data_path='time_scale',frame=frame)
    for p in domain.data.polygons:p.use_smooth=True
    # Lighting: supplied HDR plus a broad warm window reflection.
    world=bpy.data.worlds.new('Blinds daylight'); s.world=world; world.use_nodes=True; n=world.node_tree.nodes; l=world.node_tree.links
    env=n.new('ShaderNodeTexEnvironment'); env.image=bpy.data.images.load(HDR); l.new(env.outputs[0],n.get('Background').inputs['Color']); n.get('Background').inputs['Strength'].default_value=.35
    def area(name,loc,power,size,size_y,color,target):
        bpy.ops.object.light_add(type='AREA',location=loc); o=bpy.context.object; o.name=name; o.data.energy=power; o.data.shape='RECTANGLE'; o.data.size=size; o.data.size_y=size_y; o.data.color=color; o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler()
    area('Soft window',(-.55,-.10,1.05),65,1.2,.8,(1,.88,.74),(0,0,.07))
    area('Cool edge reflection',(.48,.20,.80),25,.65,.22,(.78,.88,1),(0,0,.10))
    def camera(name,loc,target,lens):
        bpy.ops.object.camera_add(location=loc); o=bpy.context.object; o.name=name; o.data.lens=lens; o.data.clip_start=.01; o.data.clip_end=50; o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler(); return o
    cam=camera('01 • Fill / three-quarter',(.70,-.91,.74),(0,.035,.235),47); s.camera=cam
    cam.keyframe_insert(data_path='location',frame=1); cam.keyframe_insert(data_path='rotation_euler',frame=1)
    cam.location=(.62,-.91,.73); cam.rotation_euler=(Vector((0,.035,.230))-cam.location).to_track_quat('-Z','Y').to_euler(); cam.keyframe_insert(data_path='location',frame=243); cam.keyframe_insert(data_path='rotation_euler',frame=243)
    cam2=camera('02 • Drain / overhead',(.38,-.46,.88),(.015,0,.06),49)
    cam2.keyframe_insert(data_path='location',frame=244); cam2.keyframe_insert(data_path='rotation_euler',frame=244)
    cam2.location=(.32,-.43,.84); cam2.rotation_euler=(Vector((.025,0,.045))-cam2.location).to_track_quat('-Z','Y').to_euler(); cam2.keyframe_insert(data_path='location',frame=END); cam2.keyframe_insert(data_path='rotation_euler',frame=END)
    for frame,camx,label in [(1,cam,'FILL'),(244,cam2,'DRAIN')]:mark=s.timeline_markers.new(label,frame=frame); mark.camera=camx
    s.render.engine='CYCLES'; s.cycles.device='GPU'; s.cycles.samples=32 if a.preview else 128; s.cycles.use_adaptive_sampling=True; s.cycles.adaptive_threshold=.05; s.cycles.use_denoising=True
    s.cycles.max_bounces=20; s.cycles.transmission_bounces=16; s.cycles.transparent_max_bounces=16; s.cycles.glossy_bounces=8
    s.render.resolution_x=1280; s.render.resolution_y=720; s.render.resolution_percentage=100
    s.render.image_settings.file_format='PNG'; s.render.image_settings.color_mode='RGB'; s.render.image_settings.color_depth='8'; s.render.film_transparent=False
    s.view_settings.view_transform='AgX'; s.view_settings.look='AgX - Medium High Contrast'; s.view_settings.exposure=-.9
    s.render.threads_mode='FIXED'; s.render.threads=8
    s['simulation_description']='Real Mantaflow FLIP; solid boolean obstacle; downward inflow; physically opening 51.6 mm drain stopper; bore outflow.'
    s['timeline']='Tap 13–227; camera cut 244; stopper lifts 248–264; 444 frames / 24 fps.'
    s.frame_set(1); OUT.mkdir(exist_ok=True); (OUT/'frames').mkdir(exist_ok=True)
    revise_scene(s)
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/('preview.blend' if a.preview else 'scene.blend')))

def revise_scene(s):
    """Fit a shallow prep-sink rim to the unchanged lower collision cavity.
    The conservative obstacle extends above the lip; liquid stays below it.
    This changes only solid set geometry, never the simulated liquid surface.
    """
    import bpy
    if s.get('prep_sink_rim_revision'):return
    basin=bpy.data.objects['Deep drawn stainless basin']
    bpy.ops.mesh.primitive_cube_add(size=1,location=(0,0,1.105)); cutter=bpy.context.object; cutter.name='Rim trimming tool'; cutter.dimensions=(2,2,2)
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    bpy.context.view_layer.objects.active=basin
    m=basin.modifiers.new('Trim to prep sink rim','BOOLEAN');m.operation='DIFFERENCE';m.solver='EXACT';m.object=cutter
    while basin.modifiers.find(m.name)>0:bpy.ops.object.modifier_move_up(modifier=m.name)
    bpy.ops.object.modifier_apply(modifier=m.name);bpy.data.objects.remove(cutter,do_unlink=True)
    for name in ['Quartz worktop','Faucet foot','Tap control base','Tap lever','Olive soap dispenser','Soap neck','Soap pump','Tile backing']:
        bpy.data.objects[name].location.z-=.045
    for o in bpy.data.objects:
        if o.name.startswith('Glazed subway tile'):o.location.z-=.045
    bpy.ops.mesh.primitive_cylinder_add(vertices=64,radius=.014,depth=.050,location=(-.075,.225,.128))
    o=bpy.context.object;o.name='Faucet lower pedestal';o.data.materials.append(bpy.data.materials['Polished chrome'])
    for p in o.data.polygons:p.use_smooth=(len(p.vertices)==4)
    from mathutils import Vector
    cam=bpy.data.objects['01 • Fill / three-quarter']; cam.animation_data_clear(); cam.data.lens=44
    for frame,loc,target in [(1,(.70,-.91,.74),(0,.035,.215)),(243,(.48,-.91,.72),(0,.035,.205))]:
        cam.location=loc;cam.rotation_euler=(Vector(target)-cam.location).to_track_quat('-Z','Y').to_euler()
        cam.keyframe_insert(data_path='location',frame=frame);cam.keyframe_insert(data_path='rotation_euler',frame=frame)
    cam2=bpy.data.objects['02 • Drain / overhead'];cam2.animation_data_clear();cam2.data.lens=44
    for frame,loc in [(244,(.38,-.46,.88)),(END,(.32,-.43,.88))]:
        cam2.location=loc;cam2.rotation_euler=(Vector((.025,0,.045))-cam2.location).to_track_quat('-Z','Y').to_euler()
        cam2.keyframe_insert(data_path='location',frame=frame);cam2.keyframe_insert(data_path='rotation_euler',frame=frame)
    from bpy_extras.object_utils import world_to_camera_view
    original_frame=s.frame_current
    rim=[Vector((x,y,.105)) for x in [-.229,.229] for y in [-.169,.169]]
    for camera,frames,points in [(cam,[1,243],rim+[Vector((-.075,.12,.459))]),(cam2,[244,END],rim)]:
        scale=1.0
        for frame in frames:
            s.frame_set(frame);bpy.context.view_layer.update()
            for point in points:
                q=world_to_camera_view(s,camera,point);scale=max(scale,abs(q.x-.5)/.475,abs(q.y-.5)/.475)
        camera.data.lens/=scale
    s.frame_set(original_frame)
    s['prep_sink_rim_revision']=True
    s['visible_basin_depth_m']=.085

def gpu():
    import bpy
    pref=bpy.context.preferences.addons['cycles'].preferences
    for backend in ['OPTIX','CUDA']:
        try:
            pref.compute_device_type=backend; pref.get_devices()
            for d in pref.devices:d.use=d.type==backend
            if any(d.use for d in pref.devices):print('GPU:',[(d.name,d.type,d.use) for d in pref.devices],flush=True); return
        except Exception as e:print(e,flush=True)
    raise RuntimeError('No Cycles GPU available')

def load(a):
    import bpy
    bpy.ops.wm.open_mainfile(filepath=str(OUT/('preview.blend' if a.preview else 'scene.blend')))
    revise_scene(bpy.context.scene)
    return bpy.context.scene

def bake(a):
    import bpy
    s=load(a); domain=bpy.data.objects['WATER • Mantaflow FLIP domain']; bpy.context.view_layer.objects.active=domain; domain.select_set(True)
    print('BAKE START',time.time(),flush=True); bpy.ops.fluid.bake_all(); print('BAKE DONE',time.time(),flush=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/('preview.blend' if a.preview else 'scene.blend')))
    (OUT/('preview.done' if a.preview else 'bake.done')).write_text(str(time.time()))

def cache_surface(frame, preview=False):
    """Read the actual Mantaflow BOBJ mesh; never interpolate or animate water."""
    import bpy, gzip, struct, numpy as np
    domain=bpy.data.objects['WATER • Mantaflow FLIP domain']
    path=Path(bpy.path.abspath(domain.modifiers[0].domain_settings.cache_directory))/'mesh'/f'fluid_mesh_{frame:04d}.bobj.gz'
    with gzip.open(path,'rb') as f:
        count=struct.unpack('<i',f.read(4))[0]; vertices=np.frombuffer(f.read(count*12),dtype='<f4').reshape(-1,3).copy()
        normals=struct.unpack('<i',f.read(4))[0]; f.read(normals*12)
        faces=struct.unpack('<i',f.read(4))[0]; triangles=np.frombuffer(f.read(faces*12),dtype='<i4').reshape(-1,3)
    # Mantaflow serializes coordinates normalized by the longest domain side.
    vertices=vertices*.54+np.array(domain.location)
    mesh=bpy.data.meshes.new(f'FLIP cache surface {frame:04d}')
    mesh.from_pydata(vertices.tolist(),[],triangles.tolist()); mesh.materials.append(domain.data.materials[0])
    for p in mesh.polygons:p.use_smooth=True
    return mesh

def render(a):
    import bpy
    s=load(a); gpu()
    domain=bpy.data.objects['WATER • Mantaflow FLIP domain']; domain.hide_render=True
    display=bpy.data.objects.new('Rendered Mantaflow cache',bpy.data.meshes.new('Empty liquid')); s.collection.objects.link(display)
    frames=[a.frame] if a.stage=='still' else range(1+a.worker,END+1,2)
    cache=TMP/('cache_preview_v4' if a.preview else 'cache_final')/'mesh'
    for frame in frames:
        dest=OUT/(f'preview_{frame:04d}.png' if a.stage=='still' else f'frames/{frame:04d}.png')
        if dest.exists():continue
        while True:
            files=list(cache.glob(f'*_{frame:04d}.*'))
            later=list(cache.glob(f'*_{min(frame+2,END):04d}.*'))
            done=(OUT/('preview.done' if a.preview else 'bake.done')).exists()
            if files and (later or done):break
            time.sleep(2)
        s.frame_set(frame); old=display.data; display.data=cache_surface(frame,a.preview); bpy.data.meshes.remove(old)
        s.render.filepath=str(dest.with_name(dest.stem+'.tmp.png'))
        bpy.ops.render.render(write_still=True); os.replace(s.render.filepath,dest)
        print('FRAME DONE',frame,time.time(),flush=True)

def measure(a):
    import bpy, bmesh
    s=load(a); o=bpy.data.objects['WATER • Mantaflow FLIP domain']; rows=[]
    for frame in sorted(set([1,228,236,248,264,END]+list(range(24,END+1,24)))):
        s.frame_set(frame); me=cache_surface(frame,a.preview); bm=bmesh.new(); bm.from_mesh(me)
        verts=[v.co for v in bm.verts]; volume=abs(bm.calc_volume(signed=True)) if len(verts)>8 else 0
        below=[v for v in verts if v.z<.01 and (v.x-.105)**2+(v.y-.025)**2>.037**2]
        rows.append({'frame':frame,'seconds':round(frame/24,3),'liters':round(volume*1000,4),'vertices':len(verts),'leak_vertices':len(below),'zmax':round(max((v.z for v in verts),default=0),4)})
        bm.free(); bpy.data.meshes.remove(me)
    path=OUT/('preview_volumes.json' if a.preview else 'volumes.json'); path.write_text(json.dumps(rows,indent=2)); print(json.dumps(rows,indent=2),flush=True)
    if not a.preview:
        s.frame_set(216); bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))

def verify_scene(a):
    """Check that the saved native Blender liquid cache renders independently."""
    import bpy,bmesh
    s=load(a);s.frame_set(216);gpu()
    domain=bpy.data.objects['WATER • Mantaflow FLIP domain'];d=domain.modifiers[0].domain_settings
    ob=domain.evaluated_get(bpy.context.evaluated_depsgraph_get());mesh=ob.to_mesh()
    bm=bmesh.new();bm.from_mesh(mesh);bm.transform(ob.matrix_world)
    result={'frame':216,'vertices':len(mesh.vertices),'liters':abs(bm.calc_volume(signed=True))*1000,'has_baked_data':d.has_cache_baked_data,'has_baked_mesh':d.has_cache_baked_mesh,'resolution':d.resolution_max,'mesh_scale':d.mesh_scale,'fixed_substeps':[d.timesteps_min,d.timesteps_max],'cache_directory':bpy.path.abspath(d.cache_directory),'prep_sink_depth_m':s.get('visible_basin_depth_m')}
    bm.free();ob.to_mesh_clear()
    assert result['vertices']>1000 and result['has_baked_mesh'] and result['has_baked_data']
    (OUT/'scene_check.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2),flush=True)
    s.render.filepath=str(OUT/'scene_check.png');bpy.ops.render.render(write_still=True)

def spawn(stage,preview=False,extra=(),threads=8):
    command=[BLENDER,'-b','--python-exit-code','1','-t',str(threads),'-P',str(ROOT/'make_scene.py'),'--',stage]+(['--preview'] if preview else [])+list(extra)
    log=open(OUT/(stage+('_preview' if preview else '')+('_'+str(extra[-1]) if extra else '')+'.log'),'w')
    env=os.environ.copy(); env['OMP_NUM_THREADS']=str(threads); env['TMPDIR']=str(TMP)
    return subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT,env=env)

def prepare_run(preview=False):
    """Clear only this pipeline's generated outputs before a fresh bake.
    Use Blender's render stage directly to resume interrupted rendering.
    """
    import shutil
    cache=TMP/('cache_preview_v4' if preview else 'cache_final')
    if cache.exists():shutil.rmtree(cache)
    (OUT/('preview.done' if preview else 'bake.done')).unlink(missing_ok=True)
    for path in (OUT.glob('preview_*.png') if preview else (OUT/'frames').glob('*.png')):path.unlink()

def encode():
    subprocess.run(['ffmpeg','-y','-framerate','24','-i',str(OUT/'frames/%04d.png'),'-c:v','libx264','-preset','slow','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(OUT/'video.mp4')],check=True)

def audit():
    """Verify delivery format and make a visual review sheet from actual frames."""
    from PIL import Image, ImageDraw
    missing=[i for i in range(1,END+1) if not (OUT/f'frames/{i:04d}.png').exists()]
    if missing:raise RuntimeError(f'Missing frames: {missing}')
    for i in range(1,END+1):
        with Image.open(OUT/f'frames/{i:04d}.png') as im:
            if im.size!=(1280,720):raise RuntimeError(f'Wrong frame dimensions: {i}')
            im.verify()
    sheet=Image.new('RGB',(1280,1140),(20,24,28)); draw=ImageDraw.Draw(sheet)
    for k,frame in enumerate([48,144,228,264,320,432]):
        im=Image.open(OUT/f'frames/{frame:04d}.png').resize((640,360))
        x=(k%2)*640; y=(k//2)*380; sheet.paste(im,(x,y+20)); draw.text((x+10,y+4),f'{frame:04d}  |  {frame/24:.1f} s',fill='white')
    sheet.save(OUT/'contact_sheet.jpg',quality=94)
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=codec_name,pix_fmt,width,height,r_frame_rate,nb_read_frames,duration','-of','json',str(OUT/'video.mp4')]))
    v=probe['streams'][0]
    assert (v['width'],v['height'])==(1280,720) and v['pix_fmt']=='yuv420p' and v['r_frame_rate']=='24/1' and int(v['nb_read_frames'])==END
    if (OUT/'volumes.json').exists():
        rows=json.loads((OUT/'volumes.json').read_text())
        probe['liquid_checks']={'peak_liters':max(r['liters'] for r in rows),'final_liters':rows[-1]['liters'],'leak_vertices_in_sampled_frames':sum(r['leak_vertices'] for r in rows)}
        os.environ.setdefault('MPLCONFIGDIR',str(TMP/'matplotlib'))
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        fig,ax=plt.subplots(figsize=(8,4),layout='constrained')
        ax.plot([r['seconds'] for r in rows],[r['liters'] for r in rows],color='#167b9a',marker='o',markersize=3)
        ax.axvline(228/24,color='#777777',linestyle='--',linewidth=1,label='Tap closes')
        ax.axvline(248/24,color='#b87d32',linestyle='--',linewidth=1,label='Stopper begins lifting')
        ax.set(xlabel='Time (s)',ylabel='Reconstructed liquid volume (L)',title='Mantaflow fill and drain',xlim=(0,18.5),ylim=(0,None))
        ax.grid(alpha=.2); ax.legend(frameon=False); fig.savefig(OUT/'volume_curve.png',dpi=160); plt.close(fig)
    (OUT/'validation.json').write_text(json.dumps(probe,indent=2))
    print(json.dumps(probe,indent=2))

def main():
    a=argsparse(); TMP.mkdir(exist_ok=True,parents=True); OUT.mkdir(exist_ok=True)
    if a.stage=='build':build(a)
    elif a.stage=='bake':bake(a)
    elif a.stage in ['render','still']:render(a)
    elif a.stage=='measure':measure(a)
    elif a.stage=='verify_scene':verify_scene(a)
    elif a.stage=='encode':encode()
    elif a.stage=='audit':audit()
    elif a.stage=='finish_existing':
        workers=[spawn('render',extra=['--worker',str(i)],threads=6) for i in range(2)]
        while not (OUT/'bake.done').exists():time.sleep(2)
        assert spawn('measure').wait()==0
        for w in workers:assert w.wait()==0
        encode(); audit()
    elif a.stage=='preview':
        prepare_run(True)
        assert spawn('build',True).wait()==0
        assert spawn('bake',True,threads=12).wait()==0
        assert spawn('measure',True).wait()==0
        for frame in [120,228,320,420]:assert spawn('still',True,['--frame',str(frame)]).wait()==0
    elif a.stage in ['all','final']:
        if a.stage=='all':assert subprocess.call([sys.executable,str(ROOT/'make_scene.py'),'preview'])==0
        prepare_run(False)
        assert spawn('build').wait()==0
        baker=spawn('bake',threads=12)
        workers=[spawn('render',extra=['--worker',str(i)],threads=6) for i in range(2)]
        assert baker.wait()==0
        assert spawn('measure').wait()==0
        for w in workers:assert w.wait()==0
        encode(); audit()
if __name__=='__main__':main()
