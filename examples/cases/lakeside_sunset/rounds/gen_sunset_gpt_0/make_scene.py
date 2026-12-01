#!/usr/bin/env python3
"""Build, render and encode Wind on the Lake.

Full pipeline: __ARGUS_PYTHON__ make_scene.py
Build only:   blender -b -t 12 -P make_scene.py -- --build
Preview:      blender -b -t 12 -P make_scene.py -- --preview
Render:       blender -b -t 12 out/scene.blend -P make_scene.py -- --render --start 1 --end 240
All animation is saved as Geometry Nodes and simple scene drivers.
Verify scene: __ARGUS_PYTHON__ make_scene.py --check
Verify files: __ARGUS_PYTHON__ make_scene.py --validate
No external handlers, image backgrounds, animated image textures or simulation caches.
"""
from pathlib import Path
import os, sys, math, random, argparse, subprocess, time, json, struct
ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'out'
ASSETS = Path('__ARGUS_ASSETS__/sky')
BLENDER = '__ARGUS_BLENDER__'
# Keep all writes inside the task folder, including application temporary files.
os.environ['TMPDIR'] = str(ROOT / '.tmp')
os.environ['TEMP'] = os.environ['TMPDIR']
os.environ['TMP'] = os.environ['TMPDIR']
os.environ['XDG_CACHE_HOME'] = str(ROOT / '.tmp' / 'cache')
os.environ['CUDA_CACHE_PATH'] = str(ROOT / '.tmp' / 'cuda')
for p in [OUT, OUT/'frames', OUT/'previews', ROOT/'.tmp']:
    p.mkdir(parents=True, exist_ok=True)

try:
    import bpy
except ImportError:
    bpy = None


def encode():
    subprocess.run(['ffmpeg','-y','-framerate','24','-start_number','1','-i',str(OUT/'frames/%04d.png'),
        '-frames:v','240','-c:v','libx264','-preset','slow','-crf','18','-pix_fmt','yuv420p',
        '-movflags','+faststart',str(OUT/'video.mp4')], check=True)

def verify_outputs():
    import cv2, numpy as np, hashlib
    paths=sorted((OUT/'frames').glob('*.png'))
    expected=[f'{i:04d}.png' for i in range(1,241)]
    assert [p.name for p in paths]==expected, 'Missing or unexpected frame filenames'
    hashes=[]
    for p in paths:
        with p.open('rb') as f: header=f.read(24)
        assert header[:8]==b'\x89PNG\r\n\x1a\n', str(p)
        assert struct.unpack('>II',header[16:24])==(1280,720), str(p)
        pixels=cv2.imread(str(p),cv2.IMREAD_COLOR)
        assert pixels is not None and pixels.shape==(720,1280,3), str(p)
        hashes.append(hashlib.sha256(pixels.tobytes()).hexdigest())
    assert len(set(hashes))==240, 'Unexpected duplicate rendered frames'
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
        '-count_frames','-show_entries','stream=codec_name,width,height,pix_fmt,r_frame_rate,nb_read_frames,duration',
        '-of','json',str(OUT/'video.mp4')]))['streams'][0]
    assert probe['codec_name']=='h264' and probe['pix_fmt']=='yuv420p'
    assert (probe['width'],probe['height'])==(1280,720)
    assert probe['r_frame_rate']=='24/1' and probe['nb_read_frames']=='240'
    assert abs(float(probe['duration'])-10)<.001
    subprocess.run(['ffmpeg','-v','error','-i',str(OUT/'video.mp4'),'-f','null','-'],check=True)
    report={'png_count':len(paths),'png_resolution':[1280,720],'unique_frames':len(set(hashes)),'video':probe,'decode_check':'passed'}
    tiles=[]
    for number in [1,48,96,144,192,240]:
        im=cv2.imread(str(OUT/'frames'/f'{number:04d}.png'))
        im=cv2.resize(im,(640,360),interpolation=cv2.INTER_AREA)
        tile=np.full((388,640,3),22,dtype=np.uint8); tile[28:]=im
        cv2.putText(tile,f'Frame {number:04d} | {(number-1)/24:.2f} s',(12,20),cv2.FONT_HERSHEY_SIMPLEX,.5,(220,220,220),1,cv2.LINE_AA)
        tiles.append(tile)
    sheet=np.vstack([np.hstack(tiles[:3]),np.hstack(tiles[3:])])
    cv2.imwrite(str(OUT/'contact_sheet.jpg'),sheet,[cv2.IMWRITE_JPEG_QUALITY,94])
    (OUT/'validation.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))


if bpy:
    from mathutils import Vector

    def node(tree, kind, name=None):
        n = tree.nodes.new(kind)
        if name: n.name = n.label = name
        return n

    def wire(tree, source, inp):
        if hasattr(source, 'is_output'):
            tree.links.new(source, inp)
        else:
            inp.default_value = source

    def mathnode(tree, op, a, b=None, name=None):
        n = node(tree, 'ShaderNodeMath', name)
        n.operation = op
        wire(tree, a, n.inputs[0])
        if b is not None: wire(tree,b,n.inputs[1])
        return n.outputs[0]

    def vecnode(tree, op, a, b=None, name=None):
        n = node(tree,'ShaderNodeVectorMath',name)
        n.operation=op
        wire(tree,a,n.inputs[0])
        if b is not None: wire(tree,b,n.inputs[3] if op=='SCALE' else n.inputs[1])
        return n.outputs['Value' if op in ['LENGTH','DOT_PRODUCT','DISTANCE'] else 'Vector']

    def combine(tree, x=0.,y=0.,z=0.):
        n=node(tree,'ShaderNodeCombineXYZ')
        for v,s in zip((x,y,z),n.inputs): wire(tree,v,s)
        return n.outputs[0]

    def mat_principled(name, color, rough=.7):
        m=bpy.data.materials.new(name); m.use_nodes=True
        p=m.node_tree.nodes.get('Principled BSDF')
        p.inputs['Base Color'].default_value=(*color,1)
        p.inputs['Roughness'].default_value=rough
        return m,p

    def mesh_obj(name, vertices, faces, mat=None):
        m=bpy.data.meshes.new(name); m.from_pydata(vertices,[],faces); m.update()
        o=bpy.data.objects.new(name,m); bpy.context.collection.objects.link(o)
        if mat: m.materials.append(mat)
        return o

    def smooth(o):
        for p in o.data.polygons: p.use_smooth=True

    def aim(obj, target):
        obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()

    def gn_base(obj, name):
        g=bpy.data.node_groups.new(name,'GeometryNodeTree')
        g.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry')
        g.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
        i=node(g,'NodeGroupInput'); o=node(g,'NodeGroupOutput')
        s=node(g,'GeometryNodeSetPosition')
        g.links.new(i.outputs['Geometry'],s.inputs['Geometry']); g.links.new(s.outputs['Geometry'],o.inputs['Geometry'])
        mod=obj.modifiers.new(name,'NODES'); mod.node_group=g
        return g,s

    def driver_time(socket, rate=1.0, wind=None):
        d=socket.driver_add('default_value').driver
        d.expression=f'(frame-1)/24*{rate:.8f}'
        if wind:
            v=d.variables.new(); v.name='wind_speed'; v.type='SINGLE_PROP'
            v.targets[0].id=wind; v.targets[0].data_path='field.strength'
            d.expression+='*wind_speed/5.5'

    def wind_input(tree, wind):
        n=node(tree,'ShaderNodeValue','Shared WIND strength / reference wind')
        d=n.outputs[0].driver_add('default_value').driver
        v=d.variables.new(); v.name='wind_speed'; v.type='SINGLE_PROP'
        v.targets[0].id=wind; v.targets[0].data_path='field.strength'
        d.expression='wind_speed/5.5'
        return n.outputs[0]

    def set_gpu(scene):
        prefs=bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type='OPTIX'; prefs.get_devices()
        for d in prefs.devices: d.use=d.type=='OPTIX'
        scene.cycles.device='GPU'
        print('CYCLES DEVICES',[(d.name,d.type,d.use) for d in prefs.devices], flush=True)

    def audit_scene(s):
        import numpy as np
        lake=bpy.data.objects['Lake • wind-driven gravity-wave surface']
        grass=bpy.data.objects['Meadow • individually rooted wind-bent grass blades']
        wind=bpy.data.objects['WIND • WSW gusts • shared physical driver']
        cloud=bpy.data.objects['Cloud bank 00 • advected by wind']
        def coords(obj):
         d=bpy.context.evaluated_depsgraph_get(); obj=obj.evaluated_get(d); mesh=obj.to_mesh()
         arr=np.empty(len(mesh.vertices)*3,dtype=np.float32); mesh.vertices.foreach_get('co',arr)
         obj.to_mesh_clear();return arr.reshape(-1,3)
        def state(frame):
         s.frame_set(frame);bpy.context.view_layer.update()
         return coords(lake),coords(grass),np.array(cloud.matrix_world.translation),np.array(s.camera.matrix_world)
        original_frame=s.frame_current
        original_wind=wind.field.strength
        a=state(1);b=state(120);c=state(240)
        weights=np.empty(len(grass.data.vertices),dtype=np.float32)
        grass.data.attributes['root_flex'].data.foreach_get('value',weights)
        roots=weights==0
        report={
         'frame_range':[s.frame_start,s.frame_end], 'fps':s.render.fps,
         'resolution':[s.render.resolution_x,s.render.resolution_y],
         'camera_fixed':bool(np.array_equal(a[3],b[3]) and np.array_equal(a[3],c[3])),
         'sun_casts_shadow':bool(bpy.data.objects['Sun • glowing sphere low over the far shore'].visible_shadow),
         'water_vertices':len(a[0]),'grass_vertices':len(a[1]),'root_vertices':int(roots.sum()),
         'water_rms_motion_m':float(np.sqrt(np.mean((a[0]-b[0])**2))),
         'grass_max_motion_m':float(np.linalg.norm(a[1]-b[1],axis=1).max()),
         'grass_root_max_motion_m':float(np.linalg.norm(a[1][roots]-b[1][roots],axis=1).max()),
         'cloud_travel_m':list((c[2]-a[2]).astype(float)),
         'cloud_volume_objects':sum('participating volume' in o.name for o in s.objects),
         'animated_image_textures':sum(i.source in ['MOVIE','SEQUENCE'] for i in bpy.data.images),
         'packed_images':sum(bool(i.packed_file) for i in bpy.data.images),
         'unpacked_file_images':sum(i.source=='FILE' and bool(i.filepath) and not i.packed_file for i in bpy.data.images),
         'cycles_device':s.cycles.device,'samples':s.cycles.samples,
        }
        wind.field.strength=0
        zeroa=state(1);zerob=state(120)
        report['zero_wind_water_motion_m']=float(np.abs(zeroa[0]-zerob[0]).max())
        report['zero_wind_grass_motion_m']=float(np.abs(zeroa[1]-zerob[1]).max())
        report['zero_wind_cloud_motion_m']=float(np.abs(zeroa[2]-zerob[2]).max())
        wind.field.strength=original_wind
        s.frame_set(original_frame)
        bpy.context.view_layer.update()
        assert report['camera_fixed']
        assert not report['sun_casts_shadow']
        assert report['water_rms_motion_m']>.01
        assert report['grass_max_motion_m']>.05
        assert report['grass_root_max_motion_m']==0
        assert report['zero_wind_water_motion_m']==0
        assert report['zero_wind_grass_motion_m']==0
        assert report['zero_wind_cloud_motion_m']==0
        assert report['animated_image_textures']==0
        assert report['unpacked_file_images']==0
        (OUT/'scene_checks.json').write_text(json.dumps(report,indent=2))
        return report

    def build_scene():
        random.seed(20261122)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene=bpy.context.scene
        scene.render.engine='CYCLES'; set_gpu(scene)
        scene.render.resolution_x=1280; scene.render.resolution_y=720
        scene.render.resolution_percentage=100
        scene.render.fps=24; scene.frame_start=1; scene.frame_end=240
        scene.cycles.samples=64
        scene.cycles.use_adaptive_sampling=True; scene.cycles.adaptive_threshold=.02
        scene.cycles.use_denoising=True
        scene.cycles.max_bounces=7; scene.cycles.diffuse_bounces=2; scene.cycles.glossy_bounces=4
        scene.cycles.transmission_bounces=3; scene.cycles.volume_bounces=2
        scene.cycles.transparent_max_bounces=8
        scene.cycles.volume_step_rate=.7
        scene.cycles.volume_preview_step_rate=3
        scene.render.use_persistent_data=True
        scene.render.image_settings.file_format='PNG'; scene.render.image_settings.color_mode='RGB'
        scene.render.image_settings.color_depth='8'; scene.render.image_settings.compression=35
        scene.render.film_transparent=False
        scene.view_settings.view_transform='AgX'
        scene.view_settings.look='AgX - Medium High Contrast'
        scene.view_settings.exposure=0
        scene.render.filepath=str(OUT/'frames/')
        scene['Title']='Wind on the Lake'
        scene['Description']='A fixed lakeshore view. Wind advects 3D clouds, excites gravity waves and bends rooted grass.'
        scene['Wind model']='Wind from WSW; coherent gust field; gravity waves obey omega = sqrt(g*k).'
        scene['Frame range']='1–240, 24 fps, 10 seconds'

        # Fixed eye-level camera, with open water down the center of a shallow cove.
        bpy.ops.object.camera_add(location=(0,-12,3.25))
        cam=bpy.context.object; cam.name='Camera • locked lakeshore view'
        cam.data.lens=32; cam.data.sensor_width=36
        cam.data.clip_end=10000; cam.data.clip_start=.1
        aim(cam,(0,300,12))
        scene.camera=cam

        # Analytic sky radiance, plus a real emissive solar sphere. Neither is an image.
        sun_az=math.radians(-10); sun_el=math.radians(3.5)
        sun_dir=Vector((math.sin(sun_az)*math.cos(sun_el),math.cos(sun_az)*math.cos(sun_el),math.sin(sun_el)))
        world=bpy.data.worlds.new('Evening • analytic atmospheric radiance'); scene.world=world; world.use_nodes=True
        wt=world.node_tree; wt.nodes.clear()
        tc=node(wt,'ShaderNodeTexCoord'); direction=vecnode(wt,'SCALE',tc.outputs['Normal'],-1)
        sep=node(wt,'ShaderNodeSeparateXYZ'); wt.links.new(direction,sep.inputs[0])
        ramp=node(wt,'ShaderNodeValToRGB','Dusk • amber horizon to blue zenith')
        colors=[(0,(.62,.19,.055,1)),(.045,(.80,.30,.12,1)),(.11,(.45,.21,.20,1)),
                (.23,(.19,.20,.30,1)),(.43,(.075,.135,.24,1)),(1,(.025,.055,.13,1))]
        cr=ramp.color_ramp; cr.interpolation='EASE'
        cr.elements.remove(cr.elements[1]); cr.elements[0].position=colors[0][0]; cr.elements[0].color=colors[0][1]
        for position,color in colors[1:]: cr.elements.new(position).color=color
        wt.links.new(sep.outputs['Z'],ramp.inputs[0])
        dot=vecnode(wt,'DOT_PRODUCT',direction,tuple(sun_dir))
        halo=mathnode(wt,'POWER',mathnode(wt,'MAXIMUM',dot,0),80)
        glow=vecnode(wt,'SCALE',(1.1,.40,.11),halo)
        color=vecnode(wt,'ADD',ramp.outputs['Color'],glow)
        bg=node(wt,'ShaderNodeBackground'); bg.inputs['Strength'].default_value=.65
        wt.links.new(color,bg.inputs['Color'])
        wo=node(wt,'ShaderNodeOutputWorld'); wt.links.new(bg.outputs[0],wo.inputs[0])
        bpy.ops.mesh.primitive_uv_sphere_add(segments=96,ring_count=48,radius=80,location=sun_dir*6500)
        solar=bpy.context.object; solar.name='Sun • glowing sphere low over the far shore'
        solar.visible_shadow=False  # The visible photosphere must not eclipse its matching sun lamp.
        sm=bpy.data.materials.new('Sun • warm visible photosphere'); sm.use_nodes=True
        st=sm.node_tree; st.nodes.clear(); em=node(st,'ShaderNodeEmission')
        em.inputs['Color'].default_value=(1,.48,.16,1); em.inputs['Strength'].default_value=12
        so=node(st,'ShaderNodeOutputMaterial'); st.links.new(em.outputs[0],so.inputs['Surface']); solar.data.materials.append(sm)
        bpy.ops.object.light_add(type='SUN',location=sun_dir*100)
        sun=bpy.context.object; sun.name='Low sun • warm light across the lake'
        sun.data.energy=2.1; sun.data.color=(1,.38,.13); sun.data.angle=math.radians(1.41)
        aim(sun,(0,0,0))
        bpy.ops.object.light_add(type='AREA',location=(-5,-5,15))
        fill=bpy.context.object; fill.name='Soft evening skylight on the bank'
        fill.data.energy=650; fill.data.shape='DISK'; fill.data.size=30; fill.data.color=(.42,.57,1)
        aim(fill,(0,12,0))

        # The wind controller records the common direction and strength for all systems.
        bpy.ops.object.effector_add(type='WIND',location=(0,-3,4))
        wind=bpy.context.object; wind.name='WIND • WSW gusts • shared physical driver'
        wind.field.strength=5.5; wind.field.noise=1.4
        wind.rotation_euler=Vector((.94,.34,0)).to_track_quat('Z','Y').to_euler()
        wind['speed_m_s']=5.5; wind['direction_xy']=[.94,.34]
        wind['gust_frequency_hz']=.28
        wind['Implementation']='Geometry Nodes sample an analytic, spatially coherent wind field. Roots remain fixed.'

        # Lake mesh with fine foreground sampling, gradually spaced out to the far shore.
        nx=361; ny=451
        vs=[]; fs=[]
        for j in range(ny):
            t=j/(ny-1)
            y=-7+1350*(math.exp(t*5.2)-1)/(math.exp(5.2)-1)
            width=22+.68*(y+12)
            for i in range(nx): vs.append(((i/(nx-1)*2-1)*width,y,0))
        for j in range(ny-1):
            for i in range(nx-1):
                a=j*nx+i; fs.append((a,a+1,a+1+nx,a+nx))
        wm,wp=mat_principled('Lake • deep teal water / moving capillary ripples',(.035,.075,.083),.105)
        wp.inputs['IOR'].default_value=1.333
        wp.inputs['Transmission Weight'].default_value=.15
        wp.inputs['Specular IOR Level'].default_value=.5
        lake=mesh_obj('Lake • wind-driven gravity-wave surface',vs,fs,wm); smooth(lake)
        lake['Mechanism']='Eight dispersive gravity-wave components aligned with the WSW wind; animated 3D vertices, plus small wind-advected capillary normals.'
        g,setpos=gn_base(lake,'WIND → dispersive lake waves')
        pos=node(g,'GeometryNodeInputPosition').outputs[0]
        seconds=node(g,'GeometryNodeInputSceneTime').outputs['Seconds']
        wind_gain=wind_input(g,wind)
        height=0.; dx=0.; dy=0.
        waves=[(8.7,.105,19,0.4),(4.1,.075,34,2.3),(2.35,.046,9,1.2),(1.35,.025,47,3.5),(.79,.013,26,5.1),(12.8,.055,4,2.6),(3.2,.034,-12,4.2),(.47,.006,67,.5)]
        sep=node(g,'ShaderNodeSeparateXYZ'); g.links.new(pos,sep.inputs[0])
        for length,amp,angle,phase in waves:
            k=2*math.pi/length; a=math.radians(angle); vx=math.cos(a); vy=math.sin(a)
            dot=vecnode(g,'DOT_PRODUCT',pos,(k*vx,k*vy,0))
            omega=math.sqrt(9.81*k)
            ph=mathnode(g,'ADD',mathnode(g,'SUBTRACT',dot,mathnode(g,'MULTIPLY',seconds,omega)),phase)
            # Fade the smallest geometry waves only beyond their useful screen resolution.
            fade=mathnode(g,'DIVIDE',1.,mathnode(g,'ADD',1.,mathnode(g,'MULTIPLY',sep.outputs['Y'],.0025/length)))
            s=mathnode(g,'MULTIPLY',mathnode(g,'SINE',ph),mathnode(g,'MULTIPLY',fade,amp))
            height=mathnode(g,'ADD',height,s)
            c=mathnode(g,'MULTIPLY',mathnode(g,'COSINE',ph),amp*.28)
            dx=mathnode(g,'ADD',dx,mathnode(g,'MULTIPLY',c,vx))
            dy=mathnode(g,'ADD',dy,mathnode(g,'MULTIPLY',c,vy))
        g.links.new(combine(g,mathnode(g,'MULTIPLY',dx,wind_gain),mathnode(g,'MULTIPLY',dy,wind_gain),mathnode(g,'MULTIPLY',height,wind_gain)),setpos.inputs['Offset'])
        # Micro-normal detail is procedural in world space and advected with the same wind.
        mt=wm.node_tree
        tc=node(mt,'ShaderNodeTexCoord')
        st=node(mt,'ShaderNodeValue','Wind travel, seconds'); driver_time(st.outputs[0],wind=wind)
        travel=combine(mt,mathnode(mt,'MULTIPLY',st.outputs[0],-.72),mathnode(mt,'MULTIPLY',st.outputs[0],-.26),0)
        coord=vecnode(mt,'ADD',tc.outputs['Object'],travel)
        stretched=vecnode(mt,'MULTIPLY',coord,(1.6,3.8,1))
        noise=node(mt,'ShaderNodeTexNoise','Wind ripples • 3D procedural'); noise.inputs['Scale'].default_value=5
        noise.inputs['Detail'].default_value=2.4; noise.inputs['Roughness'].default_value=.65
        mt.links.new(stretched,noise.inputs['Vector'])
        bump=node(mt,'ShaderNodeBump'); bump.inputs['Strength'].default_value=.27; bump.inputs['Distance'].default_value=.036
        mt.links.new(noise.outputs['Fac'],bump.inputs['Height']); mt.links.new(bump.outputs[0],wp.inputs['Normal'])

        # Far shore: low wooded hills, with layered atmospheric colors.
        def hillheight(x, layer):
            return [28,15,7][layer] + [16,8,4][layer]*math.sin(x*.007+layer*1.7) + [7,4,2.5][layer]*math.sin(x*.019+layer)+1.2*math.sin(x*.043)
        hillmats=[]
        for k,col in enumerate([(.085,.12,.14),(.052,.079,.078),(.018,.038,.030)]):
            m,p=mat_principled('Distant shore haze '+str(k),col,.95)
            p.inputs['Emission Color'].default_value=(*col,1); p.inputs['Emission Strength'].default_value=.20
            hillmats.append(m)
        for layer,basey in enumerate([1100,850,650]):
            verts=[]; faces=[]
            for j in range(12):
                y=basey+j*20
                for i in range(241):
                    x=-1200+i*10
                    h=max(.2,hillheight(x,layer)+4*math.sin(j/11*math.pi))
                    if j==0: h=.4
                    verts.append((x,y+12*math.sin(x*.013)+8*math.sin(x*.029),h))
            for j in range(11):
                for i in range(240):
                    q=j*241+i; faces.append((q,q+1,q+242,q+241))
            h=mesh_obj('Far shore • wooded ridge '+str(layer),verts,faces,hillmats[layer]); smooth(h)

        # Lightweight irregular evergreen silhouettes, actual 3D trees on the far shore.
        tv=[]; tf=[]
        for idx in range(1400):
            x=random.uniform(-900,900); y=random.uniform(658,765)
            z=max(.3,hillheight(x,2)*min(1,(y-650)/20))
            ht=random.uniform(3.5,8); rad=ht*random.uniform(.14,.25)
            for lev in range(5):
                zz=z+ht*(.12+lev*.15); rr=rad*(1-lev*.17)
                base=len(tv); n=9
                for q in range(n):
                    angle=q*math.tau/n
                    r=rr*random.uniform(.72,1.2)
                    tv.append((x+math.cos(angle)*r,y+math.sin(angle)*r,zz+random.uniform(-.35,.25)))
                tv.append((x+random.uniform(-.15,.15),y,zz+ht*.42))
                for q in range(n): tf.append((base+q,base+(q+1)%n,base+n))
        mesh_obj('Far shore • 1400 irregular conifers',tv,tf,hillmats[2])

        # Low foreground meadow makes a cove, leaving the middle unobstructed.
        def shore(x): return min(11.0,-5.0+.125*x*x+.7*math.sin(.55*x))
        def groundheight(x,y):
            inland=shore(x)-y
            return -.1 + .12*max(0,min(inland,5))+.065*math.sin(x*1.6+y*.6)+.025*math.sin(y*3+x)
        gm,gp=mat_principled('Bank • damp earth and moss',(.045,.057,.018),.91)
        gt=gm.node_tree; tex=node(gt,'ShaderNodeTexNoise'); tex.inputs['Scale'].default_value=4; tex.inputs['Detail'].default_value=4
        ramp=node(gt,'ShaderNodeValToRGB'); ramp.color_ramp.elements[0].color=(.014,.018,.009,1); ramp.color_ramp.elements[1].color=(.12,.105,.038,1)
        gt.links.new(tex.outputs['Fac'],ramp.inputs[0]); gt.links.new(ramp.outputs[0],gp.inputs['Base Color'])
        b=node(gt,'ShaderNodeBump'); b.inputs['Strength'].default_value=.5; b.inputs['Distance'].default_value=.11
        gt.links.new(tex.outputs['Fac'],b.inputs['Height']); gt.links.new(b.outputs[0],gp.inputs['Normal'])
        gv=[]; gf=[]; nxx=181; nyy=45
        for i in range(nxx):
            x=-36+72*i/(nxx-1)
            for j in range(nyy):
                y=-16+(shore(x)+16)*j/(nyy-1)
                gv.append((x,y,groundheight(x,y)))
        for i in range(nxx-1):
            for j in range(nyy-1):
                q=i*nyy+j; gf.append((q,q+nyy,q+nyy+1,q+1))
        bank=mesh_obj('Foreground • curving meadow bank',gv,gf,gm); smooth(bank)

        # Hand-built blades have width, a central fold and tapered tips. The mesh is bent
        # by the wind field at render time, with exactly zero displacement at the roots.
        grassmats=[]
        for i,col in enumerate([(.10,.145,.028),(.16,.18,.045),(.22,.19,.055),(.075,.12,.022),(.30,.24,.09),(.12,.17,.05)]):
            m,p=mat_principled('Grass • living green and late-season gold '+str(i),col,.48)
            p.inputs['Subsurface Weight'].default_value=.08
            p.inputs['Sheen Weight'].default_value=.15
            nt=m.node_tree
            tr=node(nt,'ShaderNodeBsdfTranslucent'); tr.inputs[0].default_value=(*col,1)
            mix=node(nt,'ShaderNodeMixShader'); mix.inputs[0].default_value=.3
            nt.links.new(p.outputs[0],mix.inputs[1]); nt.links.new(tr.outputs[0],mix.inputs[2]); nt.links.new(mix.outputs[0],nt.nodes.get('Material Output').inputs['Surface'])
            grassmats.append(m)
        verts=[]; faces=[]; weights=[]; mids=[]
        root_count=0
        for tuft in range(4600):
            x=random.uniform(-24,24); y=random.uniform(-7,14)
            if y>shore(x)-.18: continue
            if y<-3 and abs(x)<3: continue
            # Don't spend geometry behind the camera or far outside its view.
            if abs(x)>(y+12)*.68+3: continue
            root_count+=1
            for blade in range(random.randint(12,22)):
                xx=x+random.gauss(0,.13); yy=y+random.gauss(0,.13); zz=groundheight(xx,yy)
                ht=random.uniform(.40,1.15)*(1.2 if y<5 else .8)
                width=random.uniform(.009,.024)
                ang=random.uniform(0,math.tau); direction=Vector((math.cos(ang),math.sin(ang),0))
                side=Vector((-math.sin(ang),math.cos(ang),0))
                lean=random.uniform(.08,.40)
                start=len(verts); mi=random.randrange(len(grassmats))
                for k in range(7):
                    u=k/6
                    center=Vector((xx,yy,zz))+direction*(lean*ht*u*u)+Vector((.10*ht*u*u,0,ht*(u-.12*u*u)))
                    w=width*(1-u)**.75+.00015
                    for sidefactor in [-1,0,1]:
                        co=center+side*(w*sidefactor)
                        co.z += .12*w*(1-abs(sidefactor))
                        verts.append(tuple(co)); weights.append(u*u*ht)
                for k in range(6):
                    q=start+k*3
                    for a in range(2): faces.append((q+a,q+a+1,q+a+4,q+a+3)); mids.append(mi)
        grass=mesh_obj('Meadow • individually rooted wind-bent grass blades',verts,faces)
        for m in grassmats: grass.data.materials.append(m)
        for p,mi in zip(grass.data.polygons,mids): p.material_index=mi; p.use_smooth=True
        attr=grass.data.attributes.new('root_flex','FLOAT','POINT'); attr.data.foreach_set('value',weights)
        grass['Rooted tufts']=root_count; grass['Wind response']='Quadratic bending weight, zero at roots; advected gusts plus rapid flutter.'
        def grass_wind(obj):
            g,s=gn_base(obj,'WIND → rooted bending and flutter')
            p=node(g,'GeometryNodeInputPosition').outputs[0]; t=node(g,'GeometryNodeInputSceneTime').outputs['Seconds']
            att=node(g,'GeometryNodeInputNamedAttribute'); att.data_type='FLOAT'; att.inputs['Name'].default_value='root_flex'
            dot=vecnode(g,'DOT_PRODUCT',p,(.65,.34,0))
            gust=mathnode(g,'SINE',mathnode(g,'SUBTRACT',dot,mathnode(g,'MULTIPLY',t,1.85)))
            fine=mathnode(g,'SINE',mathnode(g,'ADD',vecnode(g,'DOT_PRODUCT',p,(2.3,-1.1,.8)),mathnode(g,'MULTIPLY',t,5.7)))
            force=mathnode(g,'ADD',.30,mathnode(g,'ADD',mathnode(g,'MULTIPLY',gust,.19),mathnode(g,'MULTIPLY',fine,.055)))
            bend=mathnode(g,'MULTIPLY',mathnode(g,'MULTIPLY',force,wind_input(g,wind)),att.outputs['Attribute'])
            offset=combine(g,mathnode(g,'MULTIPLY',bend,.94),mathnode(g,'MULTIPLY',bend,.34),mathnode(g,'MULTIPLY',bend,-.13))
            g.links.new(offset,s.inputs['Offset'])
        grass_wind(grass)

        # Tall marginal reeds with seed heads. Their stem and head share the bending field.
        rv=[]; rf=[]; rw=[]; rmi=[]
        for n in range(105):
            x=random.choice([-1,1])*random.uniform(5.0,14)
            y=shore(x)-random.uniform(.05,1.5)
            if y>15: continue
            z=groundheight(x,y); h=random.uniform(.9,1.9)
            angle=random.random()*math.tau; lx=math.cos(angle)*.18; ly=math.sin(angle)*.18
            # 6-sided stem, then an elongated dark tawny seed head.
            for ishead in [False,True]:
                start=len(rv); levels=9 if not ishead else 7
                for k in range(levels):
                    u=(k/(levels-1)) if not ishead else (1+k/(levels-1)*.16)
                    rad=.008 if not ishead else .025*max(.15,math.sin(math.pi*k/(levels-1)))
                    for side in range(6):
                        a=side/6*math.tau
                        rv.append((x+lx*u*u+math.cos(a)*rad,y+ly*u*u+math.sin(a)*rad,z+h*u))
                        rw.append(u*u*h)
                for k in range(levels-1):
                    for a in range(6):
                        q=start+k*6+a; qq=start+k*6+(a+1)%6
                        rf.append((q,qq,qq+6,q+6)); rmi.append(4 if ishead else 2)
        reeds=mesh_obj('Shore • swaying reed stems and seed heads',rv,rf)
        for m in grassmats: reeds.data.materials.append(m)
        for p,mi in zip(reeds.data.polygons,rmi): p.material_index=mi; p.use_smooth=True
        attr=reeds.data.attributes.new('root_flex','FLOAT','POINT'); attr.data.foreach_set('value',rw)
        grass_wind(reeds)

        # Poly Haven scanned rocks, with their original textures packed in the final blend.
        rockfile=ASSETS/'models/rock_moss_set_01/rock_moss_set_01_2k.blend'
        with bpy.data.libraries.load(str(rockfile),link=False) as (a,b):
            b.objects=[name for name in a.objects if name.startswith('rock_moss_set_01_rock')]
        rocks=[o for o in b.objects if o and o.type=='MESH']
        placements=[(-5.1,.6,.62),(-6.9,2.7,.78),(6.2,1.8,.66),(8.8,7.0,.8),(-10.6,9.4,1.0),(-4.6,-.8,.30),(5.1,.1,.29),(12,16,.8)]
        for idx,(x,y,scale) in enumerate(placements):
            template=rocks[idx%len(rocks)]
            o=bpy.data.objects.new('Shore rock • Poly Haven '+str(idx+1),template.data)
            bpy.context.collection.objects.link(o)
            o.location=(x,y,-.22); o.scale=(scale,scale,scale*.7); o.rotation_euler[2]=random.random()*math.tau
        for o in rocks: bpy.data.objects.remove(o)

        # True participating cloud volumes. Each envelope is a 3D ellipsoid filled
        # with a radial/noise density field. Puffs drift together in cloud-bank groups.
        cm=bpy.data.materials.new('Clouds • 3D turbulent water-droplet density'); cm.use_nodes=True
        ct=cm.node_tree; ct.nodes.clear()
        ctc=node(ct,'ShaderNodeTexCoord'); coord=ctc.outputs['Object']
        length=vecnode(ct,'LENGTH',coord)
        edge=mathnode(ct,'SUBTRACT',1.,length)
        objinfo=node(ct,'ShaderNodeObjectInfo')
        jitter=vecnode(ct,'SCALE',(13.7,7.9,18.2),objinfo.outputs['Random'])
        noisecoord=vecnode(ct,'ADD',coord,jitter)
        cn=node(ct,'ShaderNodeTexNoise','Internal turbulent density'); cn.noise_dimensions='3D'
        cn.inputs['Scale'].default_value=5.2; cn.inputs['Detail'].default_value=5; cn.inputs['Roughness'].default_value=.67
        ct.links.new(noisecoord,cn.inputs['Vector'])
        noiseamp=mathnode(ct,'MULTIPLY',mathnode(ct,'SUBTRACT',cn.outputs['Fac'],.48),3.6)
        interior=mathnode(ct,'MAXIMUM',mathnode(ct,'ADD',mathnode(ct,'SUBTRACT',mathnode(ct,'MULTIPLY',edge,1.4),.38),noiseamp),0)
        envelope=mathnode(ct,'MINIMUM',mathnode(ct,'MAXIMUM',mathnode(ct,'MULTIPLY',edge,8),0),1)
        density=mathnode(ct,'MULTIPLY',mathnode(ct,'MULTIPLY',interior,envelope),.32)
        vol=node(ct,'ShaderNodeVolumePrincipled'); vol.inputs['Color'].default_value=(.92,.94,1,1)
        vol.inputs['Anisotropy'].default_value=.32
        ct.links.new(density,vol.inputs['Density'])
        co=node(ct,'ShaderNodeOutputMaterial'); ct.links.new(vol.outputs['Volume'],co.inputs['Volume'])
        # Distributed across the view, with a clear opening above the setting sun.
        cloudbanks=[(-230,500,136,1.15,7),(105,420,128,1.4,8),
                    (270,780,130,.9,6),(-115,690,70,.75,5),(95,850,72,.8,7),
                    (-350,1100,94,1.0,8),(0,1100,120,.65,5)]
        # A reusable unit sphere bounds each volume, but has no surface shader.
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=16,radius=1)
        prototype=bpy.context.object; cloudmesh=prototype.data
        cloudmesh.materials.append(cm); bpy.data.objects.remove(prototype)
        for bankindex,(cx,cy,cz,sc,count) in enumerate(cloudbanks):
            parent=bpy.data.objects.new('Cloud bank %02d • advected by wind'%bankindex,None)
            bpy.context.collection.objects.link(parent); parent.location=(cx,cy,cz)
            # Cloud advection is directly linked to the common wind field's strength.
            for axis,base,direction in [(0,cx,.94),(1,cy,.34)]:
                d=parent.driver_add('location',axis).driver
                v=d.variables.new(); v.name='wind_speed'; v.type='SINGLE_PROP'
                v.targets[0].id=wind; v.targets[0].data_path='field.strength'
                d.expression=f'{base}+((frame-1)/24)*wind_speed*.4*{direction}'
            for j in range(count):
                puff=bpy.data.objects.new('Cloud %02d.%02d • participating volume'%(bankindex,j),cloudmesh)
                bpy.context.collection.objects.link(puff); puff.parent=parent
                puff.location=((j-(count-1)/2)*24*sc,random.uniform(-15,15)*sc,random.uniform(-7,9)*sc)
                puff.scale=(random.uniform(23,36)*sc,random.uniform(17,29)*sc,random.uniform(12,24)*sc)
                puff['Volume']='Procedural 3D density; lit/scattered in Cycles; no surface and no image.'

        # A faint participating air volume separates the distant shore from the bank.
        bpy.ops.mesh.primitive_cube_add(size=2,location=(0,780,130))
        air=bpy.context.object; air.name='Distance • subtle evening aerial haze'
        air.scale=(1600,730,150)
        am=bpy.data.materials.new('Air • sparse warm evening haze'); am.use_nodes=True
        at=am.node_tree; at.nodes.clear()
        scatter=node(at,'ShaderNodeVolumeScatter'); scatter.inputs['Color'].default_value=(.72,.81,1,1)
        scatter.inputs['Density'].default_value=.00016; scatter.inputs['Anisotropy'].default_value=.55
        ao=node(at,'ShaderNodeOutputMaterial'); at.links.new(scatter.outputs[0],ao.inputs['Volume'])
        air.data.materials.append(am)

        # Gentle optical bloom, no text overlays or camera motion.
        scene.use_nodes=True; nt=scene.node_tree; nt.nodes.clear()
        rl=node(nt,'CompositorNodeRLayers')
        glare=node(nt,'CompositorNodeGlare'); glare.glare_type='FOG_GLOW'; glare.quality='HIGH'
        glare.threshold=1.5; glare.size=7; glare.mix=-.92
        nt.links.new(rl.outputs['Image'],glare.inputs['Image'])
        composite=node(nt,'CompositorNodeComposite'); nt.links.new(glare.outputs['Image'],composite.inputs['Image'])
        # Organize nodes for readable inspection.
        for tree in [g for g in bpy.data.node_groups]+[m.node_tree for m in bpy.data.materials if m.use_nodes]+[world.node_tree]:
            for idx,n in enumerate(tree.nodes): n.location=((idx%7)*220,-(idx//7)*180)
        scene.frame_set(1)
        bpy.ops.file.pack_all()
        audit_scene(scene)
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
        print('BUILD COMPLETE',len(bpy.data.objects),'objects',flush=True)
        return scene

    def render_frames(scene, start, end, samples=None):
        set_gpu(scene)
        if samples: scene.cycles.samples=samples
        for frame in range(start,end+1):
            path=OUT/'frames'/f'{frame:04d}.png'
            if path.exists():
                print('SKIP',frame,flush=True); continue
            scene.frame_set(frame); scene.render.filepath=str(path)
            t=time.time(); bpy.ops.render.render(write_still=True)
            print(f'FRAME_DONE {frame} {time.time()-t:.2f}s',flush=True)


def main():
    args=sys.argv[sys.argv.index('--')+1:] if bpy and '--' in sys.argv else ([] if bpy else sys.argv[1:])
    parser=argparse.ArgumentParser()
    parser.add_argument('--build',action='store_true'); parser.add_argument('--preview',action='store_true')
    parser.add_argument('--render',action='store_true'); parser.add_argument('--encode',action='store_true')
    parser.add_argument('--check',action='store_true'); parser.add_argument('--validate',action='store_true')
    parser.add_argument('--start',type=int,default=1); parser.add_argument('--end',type=int,default=240)
    parser.add_argument('--samples',type=int,default=None)
    opts=parser.parse_args(args)
    if not bpy:
        if opts.validate: verify_outputs(); return
        if opts.check:
            subprocess.run([BLENDER,'-b','-t','8','--python-exit-code','1',str(OUT/'scene.blend'),'-P',str(Path(__file__).resolve()),'--','--check'],check=True)
            return
        if opts.encode: encode(); verify_outputs(); return
        cmd=[BLENDER,'-b','-t','12','--python-exit-code','1','-P',str(Path(__file__).resolve()),'--']
        if opts.preview: cmd+=['--preview']
        elif opts.build: cmd+=['--build']
        else: cmd+=['--build','--render','--start',str(opts.start),'--end',str(opts.end)]
        if opts.samples: cmd+=['--samples',str(opts.samples)]
        subprocess.run(cmd,check=True,env=os.environ.copy())
        if not (opts.preview or opts.build) and opts.start==1 and opts.end==240:
            encode(); verify_outputs()
        return
    if opts.build or opts.preview or not bpy.data.filepath:
        scene=build_scene()
    else:
        scene=bpy.context.scene
    if opts.check:
        print(json.dumps(audit_scene(scene),indent=2))
    if opts.preview:
        scene.cycles.samples=48; scene.render.resolution_percentage=75
        scene.render.filepath=str(OUT/'previews/preview_0001.png')
        bpy.ops.render.render(write_still=True)
    if opts.render:
        render_frames(scene,opts.start,opts.end,opts.samples)

if __name__=='__main__': main()
