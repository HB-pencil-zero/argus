#!/usr/bin/env python3
"""Reproducible winter shot. Run with __ARGUS_PYTHON__ make_scene.py all.
Stages: Blender build -> NumPy physical snow bake -> Blender attach -> render -> ffmpeg.
All generated scratch/cache files live in TMPDIR. Assets are read-only.
"""
import os,sys,json,math,time,struct,subprocess
sys.dont_write_bytecode=True
from pathlib import Path
ROOT=Path(__file__).resolve().parent
ASSETS=Path('__ARGUS_ASSETS__/sky')
OUT=ROOT/'out'; TMP=Path(os.environ.get('TMPDIR',str(ROOT/'tmp')))
BLENDER='__ARGUS_BLENDER__'
PYTHON='__ARGUS_PYTHON__'
for p in [OUT,OUT/'frames',OUT/'checks',TMP]:p.mkdir(parents=True,exist_ok=True)
for key,folder in [('CUDA_CACHE_PATH','cuda'),('OPTIX_CACHE_PATH','optix'),('XDG_CACHE_HOME','xdg')]:
    cache=TMP/folder;cache.mkdir(exist_ok=True);os.environ[key]=str(cache)
import numpy as np
SEED=82117
FPS=24; FRAMES=240

def terrain(x,y):
    # Entire landscape is existing winter snow, with a compressed walking trail.
    path=0.65*np.sin(y*.22)-.25
    d=x-path
    return (.11*np.sin(x*.24+y*.13)+.075*np.sin(y*.55-x*.19)
            +.045*np.sin(x*.83+y*.63)-.10*np.exp(-(d/1.03)**4)
            +.0018*np.sin(x*35)*np.sin(y*29))

def build():
    import bpy
    from mathutils import Vector,Matrix
    from mathutils.bvhtree import BVHTree
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    sc=bpy.context.scene
    sc.render.engine='CYCLES';sc.cycles.samples=24;sc.cycles.use_denoising=True
    sc.cycles.adaptive_threshold=.05
    sc.cycles.max_bounces=7;sc.cycles.diffuse_bounces=3;sc.cycles.glossy_bounces=3
    sc.cycles.transparent_max_bounces=12;sc.cycles.volume_bounces=1
    sc.render.resolution_x=1280;sc.render.resolution_y=720;sc.render.resolution_percentage=100
    sc.render.fps=FPS;sc.frame_start=1;sc.frame_end=FRAMES
    sc.render.image_settings.file_format='PNG';sc.render.image_settings.color_mode='RGB'
    sc.render.image_settings.color_depth='8';sc.render.film_transparent=False
    sc.render.use_file_extension=True;sc.render.use_persistent_data=True
    sc.render.threads_mode='FIXED';sc.render.threads=12
    sc.view_settings.view_transform='AgX';sc.view_settings.look='AgX - Medium High Contrast'
    sc.view_settings.exposure=.40
    sc.render.use_motion_blur=True;sc.render.motion_blur_shutter=.45
    sc.world=bpy.data.worlds.new('Winter evening • blue hour')
    sc.world.use_nodes=True;n=sc.world.node_tree.nodes;l=sc.world.node_tree.links;n.clear()
    tex=n.new('ShaderNodeTexEnvironment');tex.image=bpy.data.images.load(str(ASSETS/'hdri/winter_evening_2k.hdr'))
    sat=n.new('ShaderNodeHueSaturation');sat.inputs['Saturation'].default_value=.4;l.new(tex.outputs['Color'],sat.inputs['Color'])
    tint=n.new('ShaderNodeMixRGB');tint.blend_type='MULTIPLY';tint.inputs[0].default_value=1;tint.inputs[2].default_value=(.55,.68,1,1);l.new(sat.outputs[0],tint.inputs[1])
    sky=n.new('ShaderNodeMixRGB');sky.blend_type='ADD';sky.inputs[0].default_value=1;sky.inputs[2].default_value=(.08,.15,.28,1);l.new(tint.outputs[0],sky.inputs[1]);bg=n.new('ShaderNodeBackground');bg.inputs['Strength'].default_value=.60;l.new(sky.outputs[0],bg.inputs[0]);wo=n.new('ShaderNodeOutputWorld');lp=n.new('ShaderNodeLightPath');back=n.new('ShaderNodeBackground');back.inputs['Color'].default_value=(.07,.12,.22,1);back.inputs['Strength'].default_value=.6;mx=n.new('ShaderNodeMixShader');l.new(lp.outputs['Is Camera Ray'],mx.inputs[0]);l.new(bg.outputs[0],mx.inputs[1]);l.new(back.outputs[0],mx.inputs[2]);l.new(mx.outputs[0],wo.inputs[0])
    def mat(name,color,rough=.6):
        m=bpy.data.materials.new(name);m.use_nodes=True;p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(*color,1);p.inputs['Roughness'].default_value=rough;return m
    snow=mat('Powder • snow_02 PBR • ice microfacets',(.82,.89,.98),.65)
    n=snow.node_tree.nodes;l=snow.node_tree.links;p=n.get('Principled BSDF')
    p.inputs['Subsurface Weight'].default_value=.055;p.inputs['Subsurface Radius'].default_value=(.045,.075,.11)
    tc=n.new('ShaderNodeTexCoord');mapping=n.new('ShaderNodeVectorMath');mapping.operation='SCALE';mapping.inputs[3].default_value=.32;l.new(tc.outputs['Object'],mapping.inputs[0])
    for kind in ['diff','rough','nor_gl']:
        t=n.new('ShaderNodeTexImage');t.label='Triplanar snow PBR'
        filename=ASSETS/'textures/snow_02/textures'/f'snow_02_{kind}_2k.{"exr" if kind=="nor_gl" else "jpg"}'
        t.image=bpy.data.images.load(str(filename));t.projection='BOX';t.projection_blend=.25;l.new(mapping.outputs[0],t.inputs['Vector'])
        if kind=='diff':
            mix=n.new('ShaderNodeMixRGB');mix.blend_type='MIX';mix.inputs[0].default_value=.55;mix.inputs[2].default_value=(.86,.92,1,1);l.new(t.outputs[0],mix.inputs[1]);l.new(mix.outputs[0],p.inputs['Base Color'])
        elif kind=='rough':
            t.image.colorspace_settings.name='Non-Color';l.new(t.outputs[0],p.inputs['Roughness'])
        else:
            t.image.colorspace_settings.name='Non-Color';nm=n.new('ShaderNodeNormalMap');nm.inputs['Strength'].default_value=.28;l.new(t.outputs[0],nm.inputs['Color']);l.new(nm.outputs[0],p.inputs['Normal'])
    noise=n.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=260;l.new(tc.outputs['Object'],noise.inputs[0])
    ramp=n.new('ShaderNodeValToRGB');ramp.color_ramp.elements[0].position=.6;ramp.color_ramp.elements[0].color=(.65,.65,.65,1);ramp.color_ramp.elements[1].position=.74;ramp.color_ramp.elements[1].color=(.26,.26,.26,1);l.new(noise.outputs['Fac'],ramp.inputs[0]);l.new(ramp.outputs[0],p.inputs['Roughness'])
    def mesh_obj(name,verts,faces,material):
        me=bpy.data.meshes.new(name);me.from_pydata(verts,[],faces);me.update();ob=bpy.data.objects.new(name,me);sc.collection.objects.link(ob)
        if material:me.materials.append(material)
        for f in me.polygons:f.use_smooth=True
        return ob
    # Fine continuous heightfield; compressed path has genuine shallow relief.
    gx=np.linspace(-40,40,501);gy=np.linspace(-15,90,601);xx,yy=np.meshgrid(gx,gy,indexing='ij');zz=terrain(xx,yy)
    # Old footfalls: depression geometry, fully snow covered, no texture overlay.
    for i,y in enumerate(np.arange(-7,11,.62)):
        x=.65*np.sin(y*.22)-.25+(.17 if i%2 else -.17)
        zz-=.027*np.exp(-((xx-x)/.105)**4-((yy-y)/.21)**4)
    verts=np.column_stack([xx.ravel(),yy.ravel(),zz.ravel()])
    a=np.arange((len(gx)-1)*len(gy)).reshape(-1,len(gy))[:,:-1].ravel();faces=np.column_stack([a,a+len(gy),a+len(gy)+1,a+1])
    ground=mesh_obj('Winter terrain • compressed winding footpath',verts,faces,snow)
    def load(name,select):
        path=ASSETS/'models'/name/f'{name}_2k.blend'
        with bpy.data.libraries.load(str(path),link=False) as (a,b):b.objects=[x for x in a.objects if select(x)]
        for o in b.objects:
            sc.collection.objects.link(o);o.hide_render=False;o.hide_viewport=False
            o.location=(0,0,0)
            for im in bpy.data.images:
                if im.source=='FILE' and not os.path.isfile(bpy.path.abspath(im.filepath)):
                    cand=ASSETS/'models'/name/'textures'/Path(im.filepath).name
                    if cand.exists():im.filepath=str(cand)
        return b.objects
    def winterize(m,amount=1):
        if not m or m.get('winterized'):return
        m['winterized']=True
        n=m.node_tree.nodes;l=m.node_tree.links
        # Mix base colours before the original transparent alpha stage so needles stay needles.
        for p in list(n):
            if p.type!='BSDF_PRINCIPLED':continue
            old=p.inputs['Base Color'].links[0].from_socket if p.inputs['Base Color'].is_linked else None
            base=p.inputs['Base Color'].default_value[:]
            geo=n.new('ShaderNodeNewGeometry');sep=n.new('ShaderNodeSeparateXYZ');l.new(geo.outputs['Normal'],sep.inputs[0])
            ramp=n.new('ShaderNodeMapRange');ramp.inputs['From Min'].default_value=.03 if 'fir' in m.name else .18;ramp.inputs['From Max'].default_value=.30 if 'fir' in m.name else .62;ramp.clamp=True;l.new(sep.outputs['Z'],ramp.inputs[0])
            ao=n.new('ShaderNodeAmbientOcclusion');ao.inputs['Distance'].default_value=1.1;ao.samples=4;ao.only_local=True
            mul=n.new('ShaderNodeMath');mul.operation='MULTIPLY';l.new(ramp.outputs[0],mul.inputs[0]);l.new(ao.outputs['AO'],mul.inputs[1])
            noise=n.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=12;l.new(geo.outputs['Position'],noise.inputs[0])
            breakup=n.new('ShaderNodeMapRange');breakup.inputs['To Min'].default_value=.65;breakup.inputs['To Max'].default_value=1;l.new(noise.outputs['Fac'],breakup.inputs[0])
            mult=n.new('ShaderNodeMath');mult.operation='MULTIPLY';l.new(mul.outputs[0],mult.inputs[0]);l.new(breakup.outputs[0],mult.inputs[1])
            mix=n.new('ShaderNodeMixRGB');mix.inputs[1].default_value=base;mix.inputs[2].default_value=(.88,.95,1,1)
            if old:l.new(old,mix.inputs[1])
            l.new(mult.outputs[0],mix.inputs[0]);l.new(mix.outputs[0],p.inputs['Base Color'])
            p.inputs['Roughness'].default_value=.72
    firs=load('fir_tree_01',lambda x:x in ['fir_tree_01_a_LOD1','fir_tree_01_b_LOD1','fir_tree_01_c_LOD1'])
    for o in firs:
        for m in o.data.materials:winterize(m)
    rng=np.random.default_rng(SEED)
    tree_info=[]
    positions=[(-4.6,.3,.73),(-6.5,6,.87),(6.8,5,.78),(-4.8,11,.68),(5.4,12,.73),(-9,1,1.05),(9,9,.9)]
    while len(positions)<400:
        x=rng.uniform(-43,43);y=rng.uniform(7,88)
        if (y<18 and -4<x<6) or (abs(x-.65*np.sin(y*.22))<1.5 and y<34):continue
        positions.append((x,y,rng.uniform(.55,1.14)))
    for i,(x,y,s) in enumerate(positions):
        src=firs[i%3];ob=src if i<3 else bpy.data.objects.new(f'Fir {i:03d}',src.data)
        if i>=3:sc.collection.objects.link(ob)
        ob.name=f'Fir {i:03d} • snow on sky-facing needles';ob.location=(x,y,float(terrain(x,y))-.03);ob.scale=(s,s,s*rng.uniform(.95,1.08));ob.rotation_euler[2]=rng.uniform(0,math.tau)
        tree_info.append([x,y,s,ob.scale.z,i%3])
    saplings=load('fir_sapling_medium',lambda x:x=='fir_sapling_medium_c_LOD1')
    for m in saplings[0].data.materials:winterize(m)
    for i,(x,y,s) in enumerate([(-2.9,-1.6,.25),(-3.8,4.5,.4),(5.2,.4,.27),(4.2,9,.35),(-6.1,10,.35)]):
        ob=saplings[0] if i==0 else bpy.data.objects.new(f'Sapling {i}',saplings[0].data)
        if i:sc.collection.objects.link(ob)
        ob.location=(x,y,float(terrain(x,y)));ob.scale=(s,s,s);ob.rotation_euler[2]=i*1.3
    bench=load('painted_wooden_bench',lambda x:x=='painted_wooden_bench')[0]
    bench.name='Painted wooden bench • weathered turquoise';bench.location=(2.75,3.5,float(terrain(2.75,3.5)));bench.scale=(1.65,1.35,1.18);bench.rotation_euler[2]=-.13
    lamp=load('street_lamp_01',lambda x:x=='street_lamp_01')[0];lamp.location=(1.15,3.7,float(terrain(1.15,3.7)));lamp.rotation_euler[2]=.2
    for m in lamp.data.materials:
        if 'glass' in m.name:
            n=m.node_tree.nodes;l=m.node_tree.links;n.clear();p=n.new('ShaderNodeBsdfPrincipled');p.inputs['Base Color'].default_value=(.9,.55,.16,1);p.inputs['Roughness'].default_value=.22;p.inputs['Transmission Weight'].default_value=.5;p.inputs['Emission Color'].default_value=(1,.48,.1,1);p.inputs['Emission Strength'].default_value=2.8;o=n.new('ShaderNodeOutputMaterial');l.new(p.outputs[0],o.inputs[0])
        if 'bulb' in m.name:
            for p in m.node_tree.nodes:
                if p.type=='BSDF_PRINCIPLED':p.inputs['Emission Color'].default_value=(1,.48,.12,1);p.inputs['Emission Strength'].default_value=12
    def light(name,typ,loc,energy,color,size):
        d=bpy.data.lights.new(name,typ);o=bpy.data.objects.new(name,d);sc.collection.objects.link(o);o.location=loc;d.energy=energy;d.color=color
        if typ=='POINT':d.shadow_soft_size=size
        else:d.shape='DISK';d.size=size
        return o
    light('2700 K • lantern practical','POINT',(1.15,3.7,lamp.location.z+3.35),670,(1,.49,.15),.17)
    # Warm downlight passes the opaque antique housing; physically motivated light under the lamp.
    light('Amber light below lantern housing','POINT',(1.15,3.7,lamp.location.z+2.98),225,(1,.47,.13),.30)
    rocks=load('rock_moss_set_01',lambda x:x.endswith(('rock01','rock03','rock04')))
    rloc=[(-1.35,-3.0,.95),(-2.2,-1.2,.58),(-2.8,1.3,.30)]
    props=[bench,lamp]
    for i,(o,(x,y,s)) in enumerate(zip(rocks,rloc)):
        o.location=(x,y,float(terrain(x,y))+.07);o.scale=(s,s,s);o.rotation_euler[2]=i*1.7;props.append(o)
        for m in o.data.materials:winterize(m)
    # Sparse buried rocks near the lamp and farther along the path.
    for i,(x,y,s) in enumerate([(4.25,4,.35),(-2.7,8,.3),(4.7,11,.45)]):
        o=bpy.data.objects.new(f'Bank stone {i}',rocks[i%3].data);sc.collection.objects.link(o);o.location=(x,y,float(terrain(x,y)));o.scale=(s,s,s);o.rotation_euler[2]=i;props.append(o)
    # Homogeneous corridor fog, lit by blue sky and the practical lantern.
    fogmat=bpy.data.materials.new('Blue-hour air • homogeneous 0.010 m^-1');fogmat.use_nodes=True;n=fogmat.node_tree.nodes;l=fogmat.node_tree.links;n.clear();v=n.new('ShaderNodeVolumePrincipled');v.inputs['Density'].default_value=.012;v.inputs['Color'].default_value=(.62,.73,.93,1);v.inputs['Anisotropy'].default_value=.55;o=n.new('ShaderNodeOutputMaterial');l.new(v.outputs[0],o.inputs['Volume'])
    bpy.ops.mesh.primitive_cube_add(size=1,location=(0,30,12));fog=bpy.context.object;fog.name='Blue atmospheric depth • 150 × 150 × 30 m';fog.scale=(150,150,30);fog.data.materials.append(fogmat)
    bpy.ops.object.camera_add(location=(0,-6.8,1.72));cam=bpy.context.object;cam.name='Camera • slow winter dolly';sc.camera=cam;cam.data.lens=30;cam.data.sensor_width=36;cam.data.clip_end=180
    focus=bpy.data.objects.new('Focus • lantern and bench',None);sc.collection.objects.link(focus);focus.location=(1.2,3.7,2)
    cam.data.dof.use_dof=True;cam.data.dof.focus_object=focus;cam.data.dof.aperture_fstop=2.2;cam.data.dof.aperture_blades=9
    for f,loc,target in [(1,(0,-6.8,1.72),(.65,4,1.95)),(240,(.1,-4.5,1.70),(.80,4,1.90))]:
        cam.location=loc;cam.rotation_euler=(Vector(target)-cam.location).to_track_quat('-Z','Y').to_euler();cam.keyframe_insert('location',frame=f);cam.keyframe_insert('rotation_euler',frame=f)
    for fc in cam.animation_data.action.fcurves:
        for kp in fc.keyframe_points:kp.interpolation='LINEAR'
    # Mild optical glare only, never snow drawn in compositing.
    sc.use_nodes=True;n=sc.node_tree.nodes;n.clear();l=sc.node_tree.links;rl=n.new('CompositorNodeRLayers');gl=n.new('CompositorNodeGlare');gl.glare_type='FOG_GLOW';gl.quality='HIGH';gl.threshold=1.3;gl.size=7;gl.mix=-.90;comp=n.new('CompositorNodeComposite');l.new(rl.outputs['Image'],gl.inputs['Image']);l.new(gl.outputs['Image'],comp.inputs[0])
    bpy.context.view_layer.update()
    # Sample real evaluated triangles. Each object has its own support layer, not a single top-map.
    supports=[]
    x0=-29;y0=-10;dx=.13;nx=447;ny=425
    sx=x0+np.arange(nx)*dx;sy=y0+np.arange(ny)*dx;xx,yy=np.meshgrid(sx,sy,indexing='ij');h=terrain(xx,yy)
    for i,y in enumerate(np.arange(-7,11,.62)):
        x=.65*np.sin(y*.22)-.25+(.17 if i%2 else -.17)
        h-=.027*np.exp(-((xx-x)/.105)**4-((yy-y)/.21)**4)
    supports.append(dict(name='Terrain',x0=x0,y0=y0,dx=dx,h=h.astype('f4'),valid=np.ones(h.shape,bool),normal=np.ones(h.shape,'f4'),base=0.0))
    deps=bpy.context.evaluated_depsgraph_get()
    for ob in props:
        ev=ob.evaluated_get(deps);me=ev.to_mesh();w=ob.matrix_world
        vs=[w@v.co for v in me.vertices];fs=[p.vertices[:] for p in me.polygons];bvh=BVHTree.FromPolygons(vs,fs)
        bounds=np.array([list(v) for v in vs]);lo=bounds.min(0);hi=bounds.max(0)
        dx=.025 if ob in [bench,lamp] else .045
        sx=np.arange(lo[0],hi[0]+dx,dx);sy=np.arange(lo[1],hi[1]+dx,dx)
        h=np.full((len(sx),len(sy)),-999.,'f4');norm=np.zeros_like(h)
        for i,x in enumerate(sx):
            for j,y in enumerate(sy):
                hit,no,idx,dist=bvh.ray_cast(Vector((x,y,hi[2]+1)),Vector((0,0,-1)))
                if hit is not None and no.z>.5:h[i,j]=hit.z;norm[i,j]=no.z
        ev.to_mesh_clear()
        valid=h>-900
        supports.append(dict(name=ob.name,x0=float(sx[0]),y0=float(sy[0]),dx=dx,h=h,valid=valid,normal=norm,base=.014 if ob==bench else (.018 if ob==lamp else 0.0)))
        print('SUPPORT',ob.name,h.shape,int(valid.sum()),flush=True)
    data={};meta=[]
    for i,s in enumerate(supports):
        for k in ['h','valid','normal']:data[f'{k}{i}']=s[k]
        meta.append({k:v for k,v in s.items() if k not in ['h','valid','normal']})
    data['trees']=np.asarray(tree_info,'f4');np.savez(TMP/'supports.npz',**data)
    (TMP/'supports.json').write_text(json.dumps(meta,indent=2))
    sc['Simulation']='Gravity + terminal drag + spatial curl wind; collision-driven mass-conserving surface deposition.'
    sc['Asset source']='Poly Haven • CC0 • supplied assets_scenes/sky'
    sc['Cache directory']=str(TMP)
    sc.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'base.blend'))
    print('BUILD COMPLETE',flush=True)

def simulate():
    from scipy.ndimage import gaussian_filter
    rng=np.random.default_rng(SEED)
    dat=np.load(TMP/'supports.npz');meta=json.loads((TMP/'supports.json').read_text())
    supports=[]
    for i,m in enumerate(meta):
        m.update(h=dat[f'h{i}'],valid=dat[f'valid{i}'],normal=dat[f'normal{i}']);m['volume']=np.zeros_like(m['h'],dtype='f8');supports.append(m)
    trees=dat['trees']
    N=800000
    # Reservoir extends above/upwind of the rendered corridor. No recycling jumps.
    pos=np.column_stack([rng.uniform(-29,24,N),rng.uniform(-9,40,N),rng.uniform(.1,22,N)]).astype('f4')
    radii=np.clip(rng.lognormal(np.log(.0066),.27,N),.0035,.0085).astype('f4')
    terminal=rng.uniform(.7,1.45,N).astype('f4')
    phase=rng.uniform(0,2*np.pi,N).astype('f4')
    vel=np.zeros((N,3),'f4');vel[:,0]=.85;vel[:,1]=.10;vel[:,2]=-terminal
    alive=np.ones(N,bool);death=np.full(N,10000,'f4')
    # Flake is a porous crystal aggregate: solid ice is 8% of bounding ellipsoid.
    solid_volume=4/3*np.pi*radii.astype('f8')**3*.38*.08
    packing=.60;dt=1/96;warmsteps=288;steps=FRAMES*4
    # Broadphase canopy interception field, sampled from actual fir extents. Branch supports are
    # porous, tiered crown envelopes. The hero props use real triangle ray casts above.
    canh=np.full(supports[0]['h'].shape,-999,'f4');s0=supports[0]
    xx=s0['x0']+np.arange(canh.shape[0])[:,None]*s0['dx'];yy=s0['y0']+np.arange(canh.shape[1])[None,:]*s0['dx']
    for x,y,s,sz,variant in trees:
        if x<-32 or x>32 or y>49:continue
        radius=2.5*s;height=[18.8,14.,14.45][int(variant)]*sz
        radial=np.sqrt((xx-x)**2+(yy-y)**2)
        cap=terrain(x,y)+height*(1-radial/(radius*1.25))
        canh=np.maximum(canh,np.where(radial<radius,cap,-999))
    stats=[];dep_frames=[]
    # Conservative bilateral diffusion matrix: all transfers stay on the same support and conserve mass.
    def smooth_mass(s):
        v=s['volume'].copy();valid=s['valid'];h=s['h']
        for _ in range(3):
            for axis in (0,1):
                a=[slice(None),slice(None)];b=a.copy();a[axis]=slice(None,-1);b[axis]=slice(1,None);a=tuple(a);b=tuple(b)
                mask=valid[a]&valid[b]&(np.abs(h[a]-h[b])<.10)
                flux=.16*(v[b]-v[a])*mask;v[a]+=flux;v[b]-=flux
        return v/(s['dx']**2*packing)
    mdd=open(TMP/'snow_particles.mdd','wb');mdd.write(struct.pack('>2i',FRAMES,N));mdd.write((np.arange(FRAMES,dtype='f4')/FPS).astype('>f4').tobytes())
    total_landed=0;canopy_landed=0
    start=time.time()
    for step in range(-warmsteps,steps):
        t=step*dt
        if step<0 and step%96==0:print('PREROLL',step,flush=True)
        # Curl of a smooth vector potential, plus a steady wind and low-frequency gust.
        px=pos[:,0];py=pos[:,1];pz=pos[:,2]
        wx=1.0+.5*np.sin(.5*t)+.18*np.cos(py*.71+t*.65)+.12*np.sin(pz*.93-t*.74+phase)
        wy=.08+.19*np.sin(px*.47-t*.38)+.12*np.cos(pz*.63+t*.7+phase)
        wz=.16*np.cos(px*.47+py*.71+t*.6)+.07*np.sin(phase+t*2.2)
        # Linear air drag in xy, quadratic drag in z. dvz/dt=-g+g*(relative/vt)^2.
        vel[:,0]+=(wx-vel[:,0])*2.1*dt;vel[:,1]+=(wy-vel[:,1])*2.1*dt
        rel=vel[:,2]-wz;vel[:,2]+=(-9.81-9.81*rel*np.abs(rel)/(terminal*terminal))*dt
        prevz=pos[:,2].copy();pos[alive]+=vel[alive]*dt
        # First find earliest/highest support crossed, then deposit exactly once.
        hit_z=np.full(N,-1000,'f4');hit_layer=np.full(N,-1,'i2');hit_cell=np.zeros(N,'i4')
        for si,s in enumerate(supports):
            ix=((pos[:,0]-s['x0'])/s['dx']).astype('i4');iy=((pos[:,1]-s['y0'])/s['dx']).astype('i4')
            inside=alive&(ix>=0)&(iy>=0)&(ix<s['h'].shape[0])&(iy<s['h'].shape[1]);ids=np.flatnonzero(inside)
            ix=ix[ids];iy=iy[ids];hs=s['h'][ix,iy]+s['base']+s['volume'][ix,iy]/(s['dx']**2*packing)
            yes=s['valid'][ix,iy]&(prevz[ids]>=hs)&(pos[ids,2]<=hs)&(hs>hit_z[ids]);ids2=ids[yes]
            hit_z[ids2]=hs[yes];hit_layer[ids2]=si;hit_cell[ids2]=ix[yes]*s['h'].shape[1]+iy[yes]
        # A sparse porous canopy catches particles before the terrain; no deposit through fir crowns.
        ix=((pos[:,0]-s0['x0'])/s0['dx']).astype('i4');iy=((pos[:,1]-s0['y0'])/s0['dx']).astype('i4')
        inside=alive&(ix>=0)&(iy>=0)&(ix<canh.shape[0])&(iy<canh.shape[1]);ids=np.flatnonzero(inside);hs=canh[ix[ids],iy[ids]]
        yes=(prevz[ids]>=hs)&(pos[ids,2]<=hs)&(hs>hit_z[ids])&((np.sin(phase[ids]*37)>-.35))
        ic=ids[yes];hit_layer[ic]=-2;hit_z[ic]=hs[yes]
        hit=alive&((hit_layer>=0)|(hit_layer==-2));ids=np.flatnonzero(hit)
        for si,s in enumerate(supports):
            ii=np.flatnonzero(hit_layer==si)
            np.add.at(s['volume'].ravel(),hit_cell[ii],solid_volume[ii])
        canopy_landed+=int(np.sum(hit_layer==-2));total_landed+=len(ids)
        alive[ids]=False;death[ids]=max(0,t);pos[ids,2]=hit_z[ids]
        # Remove landed particles at the frame of contact via fixed death-time attributes in GN.
        if step>=0 and step%4==0:
            frame=step//4
            mdd.write(pos.astype('>f4').tobytes())
            depths=[smooth_mass(s).astype('f4') for s in supports]
            np.savez(TMP/f'deposit_{frame+1:04d}.npz',**{f'd{i}':d for i,d in enumerate(depths)})
            if frame%24==0 or frame==239:
                row={'frame':frame+1,'time':frame/24,'landed':total_landed,'canopy_landed':canopy_landed,'airborne':int(alive.sum()),'solid_volume_m3':float(sum(s['volume'].sum() for s in supports)),'max_fresh_depth_m':float(max(d.max() for d in depths)),'surface_volumes_m3':{s['name']:float(s['volume'].sum()) for s in supports}}
                stats.append(row);print('SIM',json.dumps(row), 'elapsed',round(time.time()-start),flush=True)
    mdd.close()
    np.savez(TMP/'particle_attributes.npz',radii=radii,death=death,phase=phase)
    (OUT/'simulation_stats.json').write_text(json.dumps(stats,indent=2))
    print('SIMULATION COMPLETE',time.time()-start,flush=True)

def simulate_gpu(ROOT,TMP,OUT,SEED,FPS,FRAMES,terrain):
 import torch
 torch.set_num_threads(4);torch.set_num_interop_threads(2)
 device='cuda';rng=np.random.default_rng(SEED)
 dat=np.load(TMP/'supports.npz');meta=json.loads((TMP/'supports.json').read_text())
 supports=[];offsets=[];off=0
 for i,m in enumerate(meta):
  m.update(h=dat[f'h{i}'],valid=dat[f'valid{i}'],normal=dat[f'normal{i}']);supports.append(m);offsets.append(off);off+=m['h'].size
 area=np.concatenate([np.full(s['h'].size,s['dx']**2*.60,'f4') for s in supports])
 volumes=torch.zeros(off,device=device);areas=torch.from_numpy(area).to(device)
 # Fine top support raster stores the ID of the original independent support cell.
 rx=-30.;ry=-10.;rd=.025;rnx=2401;rny=2201
 top=np.full((rnx,rny),-999,'f4');cell=np.zeros((rnx,rny),'i4')
 for si,s in enumerate(supports[1:],1):
  i0=max(0,int((s['x0']-rx)/rd));i1=min(rnx,int((s['x0']+s['h'].shape[0]*s['dx']-rx)/rd)+1)
  j0=max(0,int((s['y0']-ry)/rd));j1=min(rny,int((s['y0']+s['h'].shape[1]*s['dx']-ry)/rd)+1)
  ix=np.clip(((rx+np.arange(i0,i1)*rd-s['x0'])/s['dx']).astype(int),0,s['h'].shape[0]-1)
  iy=np.clip(((ry+np.arange(j0,j1)*rd-s['y0'])/s['dx']).astype(int),0,s['h'].shape[1]-1)
  hs=s['h'][ix[:,None],iy[None,:]]+s['base'];v=s['valid'][ix[:,None],iy[None,:]];old=top[i0:i1,j0:j1];yes=v&(hs>old)
  old[yes]=hs[yes];ids=offsets[si]+ix[:,None]*s['h'].shape[1]+iy[None,:];cell[i0:i1,j0:j1][yes]=ids[yes]
 s0=supports[0];canh=np.full(s0['h'].shape,-999,'f4');tiers=[np.full_like(canh,-999) for _ in range(3)]
 xx=s0['x0']+np.arange(canh.shape[0])[:,None]*s0['dx'];yy=s0['y0']+np.arange(canh.shape[1])[None,:]*s0['dx']
 for x,y,s,sz,variant in dat['trees']:
  if x<-32 or x>32 or y>49:continue
  rad=np.sqrt((xx-x)**2+(yy-y)**2);radius=2.5*s;height=[18.8,14.,14.45][int(variant)]*sz
  cap=terrain(x,y)+height*(1-rad/(radius*1.25));canh=np.maximum(canh,np.where(rad<radius,cap,-999))
  for ti,(level,extent) in enumerate([(.28,1.0),(.48,.82),(.68,.58)]):
   tier=terrain(x,y)+height*(level+.045*(1-rad/radius));tiers[ti]=np.maximum(tiers[ti],np.where(rad<radius*extent,tier,-999))
 def gpu(a):return torch.from_numpy(np.asarray(a)).to(device)
 topg=gpu(top.ravel());cellg=gpu(cell.ravel().astype('i8'));groundg=gpu(s0['h'].ravel());canopyg=[gpu(c.ravel()) for c in [canh]+tiers]
 N=800000
 positions=np.column_stack([rng.uniform(-29,24,N),rng.uniform(-9,40,N),rng.uniform(.1,24,N)]).astype('f4')
 positions[:600000,0]=rng.uniform(-19,11,600000);positions[:600000,1]=rng.uniform(-9,16,600000)
 radii=np.clip(rng.lognormal(np.log(.0066),.27,N),.0035,.0085).astype('f4');terminal=rng.uniform(.7,1.45,N).astype('f4');phase=rng.uniform(0,2*np.pi,N).astype('f4')
 pos=gpu(positions);vt=gpu(terminal);ph=gpu(phase);vel=torch.zeros_like(pos);vel[:,0]=.85;vel[:,1]=.10;vel[:,2]=-vt
 alive=torch.ones(N,dtype=torch.bool,device=device);death=torch.full((N,),10000.,device=device)
 mass=gpu((4/3*np.pi*radii**3*.38*.08).astype('f4'))
 dt=1/96;warmsteps=288;stats=[];total=torch.zeros((),device=device);canopy_total=torch.zeros((),device=device)
 def smooth_mass(v,s):
  v=v.copy();valid=s['valid'];h=s['h']
  for _ in range(3):
   for axis in (0,1):
    a=[slice(None),slice(None)];b=a.copy();a[axis]=slice(None,-1);b[axis]=slice(1,None);a=tuple(a);b=tuple(b)
    mask=valid[a]&valid[b]&(np.abs(h[a]-h[b])<.10);flux=.16*(v[b]-v[a])*mask;v[a]+=flux;v[b]-=flux
  return v/(s['dx']**2*.60)
 start=time.time()
 with open(TMP/'snow_particles.mdd','wb') as out:
  out.write(struct.pack('>2i',FRAMES,N));out.write((np.arange(FRAMES,dtype='f4')/FPS).astype('>f4').tobytes())
  for step in range(-warmsteps,FRAMES*4):
   t=step*dt
   if step<0 and step%96==0:print('GPU PREROLL',step,'elapsed',round(time.time()-start,1),flush=True)
   px=pos[:,0];py=pos[:,1];pz=pos[:,2]
   wx=1+.5*np.sin(.5*t)+.18*torch.cos(py*.71+t*.65)+.12*torch.sin(pz*.93-t*.74+ph)
   wy=.08+.19*torch.sin(px*.47-t*.38)+.12*torch.cos(pz*.63+t*.7+ph)
   wz=.16*torch.cos(px*.47+py*.71+t*.6)+.07*torch.sin(ph+t*2.2)
   vel[:,0]+=(wx-vel[:,0])*2.1*dt;vel[:,1]+=(wy-vel[:,1])*2.1*dt
   rel=vel[:,2]-wz;vel[:,2]+=(-9.81-9.81*rel*rel.abs()/(vt*vt))*dt
   prevz=pos[:,2].clone();pos+=vel*dt*alive[:,None]
   # Ground contact, with the accumulated physical powder height included in the collider.
   ix=((pos[:,0]-s0['x0'])/s0['dx']).long();iy=((pos[:,1]-s0['y0'])/s0['dx']).long()
   inside=(ix>=0)&(iy>=0)&(ix<s0['h'].shape[0])&(iy<s0['h'].shape[1])
   gc=(ix.clamp(0,s0['h'].shape[0]-1)*s0['h'].shape[1]+iy.clamp(0,s0['h'].shape[1]-1))
   gh=groundg[gc]+volumes[gc]/areas[gc]
   groundhit=inside&(prevz>=gh)&(pos[:,2]<=gh)
   hx=torch.where(groundhit,gh,-1000.);ids=gc
   # Object supports supersede ground only if this falling segment crosses that layer.
   ix=((pos[:,0]-rx)/rd).long();iy=((pos[:,1]-ry)/rd).long();inside2=(ix>=0)&(iy>=0)&(ix<rnx)&(iy<rny)
   c=ix.clamp(0,rnx-1)*rny+iy.clamp(0,rny-1);pc=cellg[c];phit=topg[c]+volumes[pc]/areas[pc]
   objhit=inside2&(prevz>=phit)&(pos[:,2]<=phit)&(phit>hx)
   hx=torch.where(objhit,phit,hx);ids=torch.where(objhit,pc,ids)
   canopyhit=torch.zeros_like(alive);ch=torch.full_like(prevz,-1000.)
   for ci,layer in enumerate(canopyg):
    candidate=layer[gc];cross=inside&(prevz>=candidate)&(pos[:,2]<=candidate)&(candidate>hx)&(candidate>ch)&(torch.sin(ph*37+ci*1.97)>-.35)
    canopyhit|=cross;ch=torch.where(cross,candidate,ch)
   landed=alive&(groundhit|objhit|canopyhit);surfacehit=landed&~canopyhit
   volumes.scatter_add_(0,ids,mass*surfacehit)
   total+=landed.sum();canopy_total+=(landed&canopyhit).sum()
   pos[:,2]=torch.where(landed,torch.where(canopyhit,ch,hx),pos[:,2]);death=torch.where(landed,torch.full_like(death,max(0,t)),death);alive&=~landed
   if step>=0 and step%4==0:
    frame=step//4;out.write(pos.cpu().numpy().astype('>f4').tobytes())
    vol=volumes.cpu().numpy();depths=[smooth_mass(vol[offsets[i]:offsets[i]+s['h'].size].reshape(s['h'].shape),s).astype('f4') for i,s in enumerate(supports)]
    np.savez(TMP/f'deposit_{frame+1:04d}.npz',**{f'd{i}':d for i,d in enumerate(depths)})
    if frame%24==0 or frame==239:
     row={'frame':frame+1,'time':frame/24,'landed':int(total.item()),'canopy_landed':int(canopy_total.item()),'airborne':int(alive.sum().item()),'solid_volume_m3':float(vol.sum()),'max_fresh_depth_m':float(max(d.max() for d in depths)),'surface_volumes_m3':{s['name']:float(vol[offsets[i]:offsets[i]+s['h'].size].sum()) for i,s in enumerate(supports)}}
     stats.append(row);print('GPU SIM',json.dumps(row),'elapsed',round(time.time()-start),flush=True)
 np.savez(TMP/'particle_attributes.npz',radii=radii,death=death.cpu().numpy(),phase=phase)
 (OUT/'simulation_stats.json').write_text(json.dumps(stats,indent=2));print('SIMULATION COMPLETE',time.time()-start,flush=True)

def attach():
    import bpy
    bpy.ops.wm.open_mainfile(filepath=str(OUT/'base.blend'))
    sc=bpy.context.scene
    sc.cycles.device='GPU';sc.render.filepath=str(OUT/'frames')+'/'
    sc.view_settings.exposure=.40;sc.cycles.samples=8
    bpy.data.lights['Amber light below lantern housing'].energy=225
    sc.cycles.max_bounces=4;sc.cycles.diffuse_bounces=2;sc.cycles.glossy_bounces=2;sc.cycles.transmission_bounces=2;sc.cycles.transparent_max_bounces=8;sc.cycles.adaptive_threshold=.08
    dat=np.load(TMP/'supports.npz');meta=json.loads((TMP/'supports.json').read_text())
    # Accumulation is baked as real per-vertex surface displacement with MDD, not a coverage curve.
    for i,m in enumerate(meta):
        h=dat[f'h{i}'];valid=dat[f'valid{i}'];nx,ny=h.shape
        if i>=3:
            # Fresh powder on rocks displaces the real scanned support mesh, avoiding
            # faceted heightfield skirts. Its existing winter shader supplies the seasonal coat.
            rock=bpy.data.objects[m['name']];base=np.array([v.co[:] for v in rock.data.vertices],dtype='f4')
            from mathutils import Vector
            world=np.array([rock.matrix_world@Vector(v) for v in base],dtype='f4')
            ix=np.clip(((world[:,0]-m['x0'])/m['dx']).astype(int),0,nx-1);iy=np.clip(((world[:,1]-m['y0'])/m['dx']).astype(int),0,ny-1)
            normal=np.array([(rock.matrix_world.to_3x3()@v.normal).normalized().z for v in rock.data.vertices])
            mask=(normal>.5)&valid[ix,iy]
            path=TMP/f'rock_growth_{i}.mdd'
            with open(path,'wb') as out:
                out.write(struct.pack('>2i',FRAMES,len(base)));out.write((np.arange(FRAMES,dtype='f4')/FPS).astype('>f4').tobytes())
                for f in range(1,FRAMES+1):
                    d=np.load(TMP/f'deposit_{f:04d}.npz')[f'd{i}'];co=base.copy();co[:,2]+=d[ix,iy]*mask/rock.scale.z;out.write(co.astype('>f4').tobytes())
            mod=rock.modifiers.new('Landed powder displaces the scanned rock surface','MESH_CACHE');mod.cache_format='MDD';mod.filepath=str(path);mod.frame_start=1
            rock['Snow accumulation']='Real landed volume sampled on upward-facing scanned vertices; no floating cap mesh.'
            continue
        xx,yy=np.meshgrid(m['x0']+np.arange(nx)*m['dx'],m['y0']+np.arange(ny)*m['dx'],indexing='ij')
        keep=valid[:-1,:-1]&valid[1:,:-1]&valid[1:,1:]&valid[:-1,1:]
        # Avoid bridges across slat gaps/steep edges.
        keep&=(np.abs(h[:-1,:-1]-h[1:,1:])<.10)
        a=(np.arange((nx-1)*ny).reshape(-1,ny)[:,:-1])[keep];faces=np.column_stack([a,a+ny,a+ny+1,a+1])
        used=np.unique(faces);mapping=np.full(h.size,-1,'i4');mapping[used]=np.arange(len(used));faces=mapping[faces]
        co=np.column_stack([xx.ravel()[used],yy.ravel()[used],h.ravel()[used]+m['base']+.0015])
        me=bpy.data.meshes.new('Landed powder support');me.from_pydata(co,[],faces);me.update();ob=bpy.data.objects.new('Deposited powder • '+m['name'],me);sc.collection.objects.link(ob);me.materials.append(bpy.data.materials['Powder • snow_02 PBR • ice microfacets'])
        for p in me.polygons:p.use_smooth=True
        path=TMP/f'deposit_surface_{i}.mdd'
        with open(path,'wb') as out:
            out.write(struct.pack('>2i',FRAMES,len(used)));out.write((np.arange(FRAMES,dtype='f4')/FPS).astype('>f4').tobytes())
            for f in range(1,FRAMES+1):
                d=np.load(TMP/f'deposit_{f:04d}.npz')[f'd{i}'];co[:,2]=h.ravel()[used]+m['base']+.0015+d.ravel()[used];out.write(co.astype('>f4').tobytes())
        mod=ob.modifiers.new('Collision-integrated snow volume','MESH_CACHE');mod.cache_format='MDD';mod.filepath=str(path);mod.frame_start=1;mod.frame_scale=1
        if i>0:
            shell=ob.modifiers.new('Powder edge reaches its real support','SOLIDIFY');shell.thickness=m['base']+.002;shell.offset=-1
            bevel=ob.modifiers.new('Soft powder edges','BEVEL');bevel.width=.006;bevel.segments=2
        ob['Support']='Upward-facing triangles, independent support layer';ob['Depth']='Landed solid volume / (cell area × 0.60 packing); conservative support-aware smoothing'
    attrs=np.load(TMP/'particle_attributes.npz');N=len(attrs['radii'])
    with open(TMP/'snow_particles.mdd','rb') as f:f.seek(8+4*FRAMES);co=np.frombuffer(f.read(N*12),dtype='>f4').astype('f4').reshape(N,3)
    me=bpy.data.meshes.new('800000 physically integrated 3D particle centers');me.vertices.add(N);me.vertices.foreach_set('co',co.ravel());me.update()
    ob=bpy.data.objects.new('Falling snow • gravity, drag, curl wind',me);sc.collection.objects.link(ob)
    for name,val in [('radius',attrs['radii']),('death_time',attrs['death']),('phase',attrs['phase'])]:
        a=me.attributes.new(name,'FLOAT','POINT');a.data.foreach_set('value',val)
    mod=ob.modifiers.new('Baked 96 Hz physical trajectories','MESH_CACHE');mod.cache_format='MDD';mod.filepath=str(TMP/'snow_particles.mdd');mod.frame_start=1
    mat=bpy.data.materials.new('Translucent snow crystal aggregates');mat.use_nodes=True;p=mat.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(.86,.93,1,1);p.inputs['Roughness'].default_value=.5;p.inputs['Subsurface Weight'].default_value=.08;p.inputs['Transmission Weight'].default_value=.08
    ng=bpy.data.node_groups.new('Snowflakes • physical points to tumbling ice crystals','GeometryNodeTree');ng.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry');ng.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
    n=ng.nodes;l=ng.links;inp=n.new('NodeGroupInput');out=n.new('NodeGroupOutput');ico=n.new('GeometryNodeMeshIcoSphere');ico.inputs['Radius'].default_value=1;ico.inputs['Subdivisions'].default_value=1
    sm=n.new('GeometryNodeSetMaterial');sm.inputs['Material'].default_value=mat;l.new(ico.outputs['Mesh'],sm.inputs['Geometry'])
    ins=n.new('GeometryNodeInstanceOnPoints');l.new(inp.outputs[0],ins.inputs['Points']);l.new(sm.outputs[0],ins.inputs['Instance'])
    rad=n.new('GeometryNodeInputNamedAttribute');rad.data_type='FLOAT';rad.inputs['Name'].default_value='radius';scale=n.new('ShaderNodeVectorMath');scale.operation='SCALE';scale.inputs[0].default_value=(1,.80,.42);l.new(rad.outputs['Attribute'],scale.inputs[3]);l.new(scale.outputs[0],ins.inputs['Scale'])
    death=n.new('GeometryNodeInputNamedAttribute');death.data_type='FLOAT';death.inputs['Name'].default_value='death_time';tm=n.new('GeometryNodeInputSceneTime');cmp=n.new('ShaderNodeMath');cmp.operation='GREATER_THAN';l.new(death.outputs[0],cmp.inputs[0]);offset=n.new('ShaderNodeMath');offset.operation='SUBTRACT';offset.inputs[1].default_value=1/24;l.new(tm.outputs['Seconds'],offset.inputs[0]);l.new(offset.outputs[0],cmp.inputs[1]);l.new(cmp.outputs[0],ins.inputs['Selection'])
    rand=n.new('FunctionNodeRandomValue');rand.data_type='FLOAT_VECTOR';rand.inputs['Min'].default_value=(0,0,0);rand.inputs['Max'].default_value=(6.28,6.28,6.28)
    spin=n.new('ShaderNodeVectorMath');spin.operation='SCALE';spin.inputs[0].default_value=(.37,.21,.13);l.new(tm.outputs['Seconds'],spin.inputs[3]);add=n.new('ShaderNodeVectorMath');add.operation='ADD';l.new(rand.outputs['Value'],add.inputs[0]);l.new(spin.outputs[0],add.inputs[1]);l.new(add.outputs[0],ins.inputs['Rotation']);l.new(ins.outputs[0],out.inputs[0])
    # Only near, resolvable crystals need polygon instances. Far crystals are native Cycles
    # 3D sphere primitives, retaining every simulated flake, perspective, shading and occlusion.
    po=n.new('GeometryNodeInputPosition');ci=n.new('GeometryNodeObjectInfo');ci.inputs['Object'].default_value=sc.camera
    delta=n.new('ShaderNodeVectorMath');delta.operation='SUBTRACT';l.new(po.outputs[0],delta.inputs[0]);l.new(ci.outputs['Location'],delta.inputs[1])
    distance=n.new('ShaderNodeVectorMath');distance.operation='LENGTH';l.new(delta.outputs[0],distance.inputs[0])
    near=n.new('ShaderNodeMath');near.operation='LESS_THAN';l.new(distance.outputs['Value'],near.inputs[0]);near.inputs[1].default_value=6
    nearalive=n.new('ShaderNodeMath');nearalive.operation='MULTIPLY';l.new(near.outputs[0],nearalive.inputs[0]);l.new(cmp.outputs[0],nearalive.inputs[1]);l.new(nearalive.outputs[0],ins.inputs['Selection'])
    far=n.new('ShaderNodeMath');far.operation='SUBTRACT';far.inputs[0].default_value=1;l.new(near.outputs[0],far.inputs[1])
    faralive=n.new('ShaderNodeMath');faralive.operation='MULTIPLY';l.new(far.outputs[0],faralive.inputs[0]);l.new(cmp.outputs[0],faralive.inputs[1])
    pts=n.new('GeometryNodeMeshToPoints');pts.mode='VERTICES';l.new(inp.outputs[0],pts.inputs['Mesh']);l.new(faralive.outputs[0],pts.inputs['Selection']);l.new(rad.outputs[0],pts.inputs['Radius'])
    pm=n.new('GeometryNodeSetMaterial');pm.inputs['Material'].default_value=mat;l.new(pts.outputs[0],pm.inputs[0]);join=n.new('GeometryNodeJoinGeometry');l.new(pm.outputs[0],join.inputs[0]);l.new(ins.outputs[0],join.inputs[0]);l.new(join.outputs[0],out.inputs[0])
    mod=ob.modifiers.new('True 3D icy flakes • depth of field and motion blur','NODES');mod.node_group=ng
    ob['Integrator']='96 Hz, gravity 9.81 m/s², quadratic vertical drag, 0.7–1.45 m/s terminal velocity, wind 1+0.5sin(0.5t), spatial turbulence'
    ob['Emission']='800000 reservoir particles; 3 s pre-roll; upper/upwind reservoir provides continuous inflow without recycling'
    # Exposed branch tips retain a visible winter coat; AO still darkens sheltering branches.
    for material in bpy.data.materials:
        if not material.get('winterized'):continue
        nt=material.node_tree
        for ao in [n for n in nt.nodes if n.type=='AMBIENT_OCCLUSION']:
            links=list(ao.outputs['AO'].links)
            floor=nt.nodes.new('ShaderNodeMapRange');floor.inputs['To Min'].default_value=.55;floor.inputs['To Max'].default_value=1
            coord=nt.nodes.new('ShaderNodeTexCoord');sep=nt.nodes.new('ShaderNodeSeparateXYZ');nt.links.new(coord.outputs['Generated'],sep.inputs[0]);nt.links.new(sep.outputs['Z'],floor.inputs[0])
            for link in links:nt.links.new(floor.outputs[0],link.to_socket)
    sc.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
    print('ATTACH COMPLETE',flush=True)

def gpu():
    import bpy
    prefs=bpy.context.preferences.addons['cycles'].preferences
    try:prefs.compute_device_type=os.environ.get('SNOW_RENDER_DEVICE','CUDA')
    except: prefs.compute_device_type='CUDA'
    prefs.get_devices()
    for d in prefs.devices:d.use=d.type in {'CUDA','OPTIX'}
    bpy.context.scene.cycles.device='GPU'
    print('DEVICES',[(d.name,d.type,d.use) for d in prefs.devices],flush=True)

def render(args):
    import bpy
    source=OUT/('base.blend' if '--base' in args else 'scene.blend');bpy.ops.wm.open_mainfile(filepath=str(source));gpu();sc=bpy.context.scene
    sc.render.threads_mode='FIXED';sc.render.threads=10
    sc.cycles.samples=8
    if '--preview' in args:
        sc.render.resolution_percentage=70;sc.cycles.samples=24
    if '--samples' in args:sc.cycles.samples=int(args[args.index('--samples')+1])
    if '--no-snow' in args:
        o=bpy.data.objects.get('Falling snow • gravity, drag, curl wind')
        if o:o.hide_render=True
    start=int(args[0]) if args and args[0].isdigit() else 1
    end=int(args[1]) if len(args)>1 and args[1].isdigit() else start
    stride=int(args[2]) if len(args)>2 and args[2].isdigit() else 1
    for f in range(start,end+1,stride):
        preview='--preview' in args or '--base' in args or '--no-snow' in args
        path=(OUT/'checks'/f'{"base" if "--base" in args else "clean" if "--no-snow" in args else "preview"}_{f:04d}.png') if preview else OUT/'frames'/f'{f:04d}.png'
        if path.exists() and not preview:continue
        settings=OUT/'render_settings.json'
        if settings.exists() and not preview:sc.cycles.samples=int(json.loads(settings.read_text()).get('samples',8))
        sc.frame_set(f);temporary=TMP/f'render_{os.getpid()}_{f:04d}.png';sc.render.filepath=str(temporary)
        t=time.time();bpy.ops.render.render(write_still=True);os.replace(temporary,path);print('FRAME_DONE',f,round(time.time()-t,2),flush=True)

def validate():
    import os,json,subprocess
    from pathlib import Path
    import numpy as np
    import cv2
    R=Path(__file__).resolve().parent;O=R/'out';T=Path(os.environ['TMPDIR'])
    frames=sorted((O/'frames').glob('*.png'))
    report={'frame_count':len(frames),'missing_frames':[i for i in range(1,241) if not (O/'frames'/f'{i:04d}.png').exists()]}
    rows=[];thumbs=[]
    for i in [1,24,48,72,96,120,144,168,192,216,240]:
     im=cv2.imread(str(O/'frames'/f'{i:04d}.png'))
     if im is None:continue
     hsv=cv2.cvtColor(im,cv2.COLOR_BGR2HSV);ground=im[int(im.shape[0]*.70):]
     white=(hsv[int(im.shape[0]*.62):,:,2]>200)&(hsv[int(im.shape[0]*.62):,:,1]<40)
     rows.append({'frame':i,'mean_RGB':im.mean((0,1))[::-1].round(2).tolist(),'lower30pct_RGB':ground.mean((0,1))[::-1].round(2).tolist(),'bottom38_white_fraction':float(white.mean())})
     thumb=cv2.resize(im,(426,240));cv2.putText(thumb,f'{(i-1)/24:.2f} s | frame {i}',(12,23),cv2.FONT_HERSHEY_SIMPLEX,.5,(240,240,240),1,cv2.LINE_AA);thumbs.append(thumb)
    report['per_second']=rows
    if thumbs:
     while len(thumbs)%3:thumbs.append(np.zeros_like(thumbs[0]))
     sheet=np.vstack([np.hstack(thumbs[i:i+3]) for i in range(0,len(thumbs),3)]);cv2.imwrite(str(O/'checks/contact_sheet.jpg'),sheet)
    counts=[]
    for i in [48,120,192]:
     im=cv2.imread(str(O/'frames'/f'{i:04d}.png'));clean=cv2.imread(str(O/'checks'/f'clean_{i:04d}.png'))
     if im is None or clean is None:continue
     if clean.shape!=im.shape:clean=cv2.resize(clean,(im.shape[1],im.shape[0]))
     g=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY).astype(float);b=cv2.cvtColor(clean,cv2.COLOR_BGR2GRAY).astype(float)
     mask=((g-b)>25).astype('uint8');mask[int(im.shape[0]*.55):]=0
     n,labels,stats,cents=cv2.connectedComponentsWithStats(mask)
     counts.append({'frame':i,'blobs':n-1,'blobs_gt9px':int((stats[1:,cv2.CC_STAT_AREA]>9).sum())})
     cv2.imwrite(str(O/'checks'/f'flakes_mask_{i:04d}.png'),mask*255)
    report['snow_blobs']=counts
    sim=json.loads((O/'simulation_stats.json').read_text());v=np.array([r['solid_volume_m3'] for r in sim]);report['volume_monotone']=bool(np.all(np.diff(v)>=0));report['initial_and_final_volume_m3']=[float(v[0]),float(v[-1])]
    # Full cache checks: topology, finite positions, monotonic deposits, and conserved smoothing volume.
    with open(T/'snow_particles.mdd','rb') as f:
     header=np.frombuffer(f.read(8),dtype='>i4');report['particle_cache_frames_points']=header.tolist()
    meta=json.loads((T/'supports.json').read_text());prev=None;worst=0.;min_depth=1.;depth_rows=[]
    for f in range(1,241):
     d=np.load(T/f'deposit_{f:04d}.npz');arrays=[d[f'd{i}'] for i in range(len(meta))]
     if prev is not None:worst=min(worst,min(float((a-b).min()) for a,b in zip(arrays,prev)))
     min_depth=min(min_depth,min(float(a.min()) for a in arrays));prev=arrays
     if f in [1,72,144,216,240]:depth_rows.append({'frame':f,'max_depth_m':[float(a.max()) for a in arrays],'volume_m3':sum(float(a.sum())*m['dx']**2*.60 for a,m in zip(arrays,meta))})
    report['min_deposit_increment_m']=worst;report['min_depth_m']=min_depth;report['depth_samples']=depth_rows
    report['smoothing_mass_relative_error']=abs(depth_rows[-1]['volume_m3']-sim[-1]['solid_volume_m3'])/sim[-1]['solid_volume_m3']
    # Sample all trajectory intervals: physical particles never recycle or teleport.
    N=int(report['particle_cache_frames_points'][1]);cache=np.memmap(T/'snow_particles.mdd',dtype='>f4',mode='r',offset=8+4*240,shape=(240,N,3))
    attrs=np.load(T/'particle_attributes.npz');sample=np.arange(0,N,79);peak=0.;fall=[]
    for f in range(1,240):
        delta=np.asarray(cache[f,sample],dtype='f4')-np.asarray(cache[f-1,sample],dtype='f4')
        active=attrs['death'][sample]>f/24
        if active.any():
            vv=delta[active]*24;peak=max(peak,float(np.linalg.norm(vv,axis=1).max()))
            if f in [48,120,192]:fall.append({'frame':f+1,'downward_speed_quantiles_m_s':np.quantile(-vv[:,2],[.01,.5,.99]).tolist()})
    report['sampled_max_speed_m_s']=peak;report['fall_speed_samples']=fall;report['flake_radius_range_m']=[float(attrs['radii'].min()),float(attrs['radii'].max())]
    # Independently recover deposited particle mass from cached contact positions.
    last=np.asarray(cache[-1],dtype='f4');landed=attrs['death']<=239/24+.000001;contact=np.zeros(N,bool)
    supports=np.load(T/'supports.npz')
    for i,m in enumerate(meta):
        h=supports[f'h{i}'];valid=supports[f'valid{i}'];ix=((last[:,0]-m['x0'])/m['dx']).astype('i4');iy=((last[:,1]-m['y0'])/m['dx']).astype('i4')
        inside=landed&~contact&(ix>=0)&(iy>=0)&(ix<h.shape[0])&(iy<h.shape[1]);ids=np.flatnonzero(inside)
        for ox,oy in ([(0,0)] if i==0 else [(x,y) for x in [-1,0,1] for y in [-1,0,1]]):
            ax=np.clip(ix[ids]+ox,0,h.shape[0]-1);ay=np.clip(iy[ids]+oy,0,h.shape[1]-1)
            yes=valid[ax,ay]&(np.abs(last[ids,2]-h[ax,ay]-m['base'])<.002);contact[ids[yes]]=True
    mass=4/3*np.pi*attrs['radii'].astype('f8')**3*.38*.08
    report['cached_contact_mass']={'support_contact_count':int(contact.sum()),'remaining_canopy_contacts':int((landed&~contact).sum()),'reported_canopy_contacts':sim[-1]['canopy_landed'],'support_solid_volume_m3':float(mass[contact].sum()),'canopy_solid_volume_m3':float(mass[landed&~contact].sum()),'support_volume_relative_error':float(abs(mass[contact].sum()-sim[-1]['solid_volume_m3'])/sim[-1]['solid_volume_m3'])}
    audit_path=O/'checks/scene_audit.json'
    if audit_path.exists():
        audit=json.loads(audit_path.read_text());report['scene_audit']={k:v for k,v in audit.items() if k!='camera_locations'};probes=[]
        for row in audit['sample_projections']:
            im=cv2.imread(str(O/'frames'/f"{row['frame']:04d}.png"))
            if im is None:continue
            im=im[:,:,::-1];probe={'frame':row['frame']};scale=10.5720575/row['focus_distance_m']
            for name,half in [('lantern',(20,30)),('warm_snow',(15,15))]:
                x,y=row[name];hx,hy=[round(a*scale) for a in half];rgb=im[y-hy:y+hy+1,x-hx:x+hx+1].mean((0,1));probe[name+'_RGB']=rgb.round(2).tolist();probe[name+'_R_minus_B']=round(float(rgb[0]-rgb[2]),2)
            probes.append(probe)
        report['lighting_probes']=probes
    report['png_dimensions']=sorted(set(tuple(cv2.imread(str(f)).shape[:2][::-1]) for f in frames))
    if (O/'video.mp4').exists():
     p=subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=codec_name,width,height,pix_fmt,r_frame_rate,nb_frames,duration','-of','json',str(O/'video.mp4')],capture_output=True,text=True);report['video']=json.loads(p.stdout)
    # Compare the visible clearing with the modeled fir canopy footprints.
    D=np.load(T/'supports.npz');m=meta[0];can=np.full(D['h0'].shape,-999.)
    xx=m['x0']+np.arange(can.shape[0])[:,None]*m['dx'];yy=m['y0']+np.arange(can.shape[1])[None,:]*m['dx']
    for x,y,scale,sz,var in D['trees']:
        if x<-32 or x>32 or y>49:continue
        rr=np.sqrt((xx-x)**2+(yy-y)**2);height=[18.8,14,14.45][int(var)]*sz
        can=np.maximum(can,np.where(rr<2.5*scale,terrain(x,y)+height*(1-rr/(2.5*scale*1.25)),-999))
    d=np.load(T/'deposit_0240.npz')['d0'];region=(xx>-8)&(xx<8)&(yy>-3)&(yy<15);under=region&(can>2);opened=region&(can<0)
    report['canopy_exposure']={'open_mean_depth_mm':float(d[opened].mean()*1000),'under_canopy_mean_depth_mm':float(d[under].mean()*1000),'under_to_open_ratio':float(d[under].mean()/d[opened].mean())}
    # Wind displaces the shelter footprint: classify exposure independently of measured depth.
    X,Y=np.broadcast_arrays(xx,yy);X=X[region];Y=Y[region];Z=terrain(X,Y);expos=[]
    for wind in [.6,1.,1.4]:
        exposure=np.ones(X.shape)
        for x,y,scale,sz,var in D['trees']:
            if x<-32 or x>20 or y>40:continue
            height=[18.8,14,14.45][int(var)]*sz
            for level,extent in [(.28,1),(.48,.82),(.68,.58)]:
                dz=terrain(x,y)+height*(level+.02)-Z;xr=X-wind*dz/1.05;yr=Y-.08*dz/1.05
                hit=((xr-x)**2+(yr-y)**2<(2.5*scale*extent)**2)&(dz>0);exposure[hit]*=.35
        expos.append(exposure)
    exposure=np.mean(expos,axis=0);exposed=exposure>.65;sheltered=exposure<.15
    fresh=(d-np.load(T/'deposit_0001.npz')['d0'])[region]
    report['wind_shelter']={'exposed_cells':int(exposed.sum()),'sheltered_cells':int(sheltered.sum()),'fresh_exposed_depth_mm':float(fresh[exposed].mean()*1000),'fresh_sheltered_depth_mm':float(fresh[sheltered].mean()*1000),'fresh_sheltered_to_exposed':float(fresh[sheltered].mean()/fresh[exposed].mean())}
    panels=[]
    for f in [1,72,144,216,240]:
        dep=np.load(T/f'deposit_{f:04d}.npz')['d0'];img=cv2.applyColorMap(np.clip(dep/.0001*255,0,255).astype('uint8'),cv2.COLORMAP_VIRIDIS);img=cv2.resize(img,(360,360));bar=np.full((36,360,3),24,'uint8');cv2.putText(bar,f'{(f-1)/24:.2f} s | depth: 0 - 0.1 mm',(8,24),cv2.FONT_HERSHEY_SIMPLEX,.5,(240,240,240),1,cv2.LINE_AA);panels.append(np.vstack([bar,img]))
    cv2.imwrite(str(O/'checks/deposition_depths.jpg'),np.hstack(panels))
    (O/'checks/validation.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))

def audit():
    import bpy
    from mathutils import Vector
    from bpy_extras.object_utils import world_to_camera_view
    bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'));sc=bpy.context.scene;cam=sc.camera
    curves=cam.animation_data.action.fcurves
    loc=np.array([[curves.find('location',index=i).evaluate(f) for i in range(3)] for f in range(1,241)])
    step=np.linalg.norm(np.diff(loc,axis=0),axis=1)
    report={'camera_locations':loc.tolist(),'total_dolly_m':float(step.sum()),'speed_range_m_s':[float(step.min()*24),float(step.max()*24)],'all_camera_keys_linear':all(k.interpolation=='LINEAR' for fc in curves for k in fc.keyframe_points),'lens_mm':cam.data.lens,'f_stop':cam.data.dof.aperture_fstop,'shutter':sc.render.motion_blur_shutter,'fir_count':sum(o.name.startswith('Fir ') for o in sc.objects),'cache_checks':[],'sample_projections':[]}
    for ob in sc.objects:
        for mod in ob.modifiers:
            if mod.type=='MESH_CACHE':
                path=Path(bpy.path.abspath(mod.filepath))
                with open(path,'rb') as handle:frames,points=struct.unpack('>2i',handle.read(8))
                report['cache_checks'].append({'object':ob.name,'exists':path.exists(),'frames':frames,'points':points,'topology_matches':points==len(ob.data.vertices)})
    lamp=bpy.data.objects['street_lamp_01']
    for frame in [1,120,240]:
        sc.frame_set(frame)
        row={'frame':frame,'focus_distance_m':float((bpy.data.objects['Focus • lantern and bench'].location-cam.location).length)}
        for name,point in [('lantern',lamp.location+Vector((0,0,3.35))),('warm_snow',lamp.location+Vector((.4,-.1,0)))]:
            ndc=world_to_camera_view(sc,cam,point);row[name]=[round(ndc.x*1280),round((1-ndc.y)*720)]
        report['sample_projections'].append(row)
    (OUT/'checks/scene_audit.json').write_text(json.dumps(report,indent=2))
    print('SCENE AUDIT',report['total_dolly_m'],report['speed_range_m_s'],len(report['cache_checks']),flush=True)

def detail():
    import bpy
    from mathutils import Vector
    bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'));gpu();sc=bpy.context.scene;sc.frame_set(1)
    sc.render.resolution_x=512;sc.render.resolution_y=512;sc.render.resolution_percentage=100;sc.cycles.samples=16;sc.render.use_motion_blur=False
    bpy.data.objects['Falling snow • gravity, drag, curl wind'].hide_render=True
    cam=sc.camera;cam.animation_data_clear();cam.data.dof.use_dof=False
    for name,loc,target,lens in [('boulder',(-1.2,-5.2,1.15),(-1.2,-2.7,.55),42),('bench',(1,0,1.6),(2.75,3.5,.65),42),('fir',(-2,-3,5),(-4.6,.3,7.5),38)]:
        cam.location=loc;cam.rotation_euler=(Vector(target)-cam.location).to_track_quat('-Z','Y').to_euler();cam.data.lens=lens
        temporary=TMP/f'detail_{name}.png';sc.render.filepath=str(temporary);bpy.ops.render.render(write_still=True);os.replace(temporary,OUT/'checks'/f'detail_{name}.png')

def finalize():
    import bpy
    bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'))
    sc=bpy.context.scene;sc.cycles.samples=8;sc.cycles.device='GPU';sc.render.filepath=str(OUT/'frames')+'/'
    sc['Final rendering']='Cycles CUDA GPU, 8 samples with denoising, 1280 × 720, 24 fps.'
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))

def encode():
    subprocess.run(['ffmpeg','-y','-framerate','24','-start_number','1','-i',str(OUT/'frames/%04d.png'),'-c:v','libx264','-preset','slow','-threads','8','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(OUT/'video.mp4')],check=True)

if __name__=='__main__':
    args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else sys.argv[1:]
    mode=args[0] if args else 'all'
    if mode=='build':build()
    elif mode=='simulate':
        simulate_gpu(ROOT,TMP,OUT,SEED,FPS,FRAMES,terrain)
    elif mode=='attach':attach()
    elif mode=='render':render(args[1:])
    elif mode=='encode':encode()
    elif mode=='finalize':finalize()
    elif mode=='detail':detail()
    elif mode=='validate':validate()
    elif mode=='audit':audit()
    elif mode=='all':
        for m in ['build','simulate','attach','audit']:
            cmd=([PYTHON,str(ROOT/'make_scene.py'),'simulate'] if m=='simulate' else [BLENDER,'-b','-t','12','-P',str(ROOT/'make_scene.py'),'--',m])
            subprocess.run(cmd,check=True,cwd=ROOT)
        workers=[]
        for start in [1,2]:
            if start==2:time.sleep(15)
            log=open(OUT/f'render_worker_{start}.log','w')
            workers.append(subprocess.Popen([BLENDER,'-b','-t','10','-P',str(ROOT/'make_scene.py'),'--','render',str(start),'240','2'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT))
        for worker in workers:
            if worker.wait()!=0:raise RuntimeError('Render worker failed; restart render to resume existing frames.')
        encode()
        validate()
