"""Procedural macro domino film. Run with Blender -b -P make_scene.py -- build.
All physics caches and large temporary files are kept on the local RAM disk.
"""
import bpy, math, os, sys, json, time, argparse, subprocess
from mathutils import Vector, Matrix, Quaternion
import numpy as np
from pathlib import Path
ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'out'
CACHE = Path('@ARGUS_TMP@/case_domino_chain_r0_m1')
CACHE.mkdir(parents=True,exist_ok=True)
os.environ['TMPDIR']=str(CACHE)
bpy.context.preferences.filepaths.save_version=0
bpy.context.preferences.filepaths.temporary_directory=str(CACHE)
HDR = '@ARGUS_ASSETS@/sink/blinds_4k.hdr'
H, W, D = .042, .021, .007
TABLE_Z = .76

def args():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else ['build']
    p = argparse.ArgumentParser()
    p.add_argument('mode', choices=['physics', 'build', 'render', 'diagnose', 'orientation', 'deliver', 'endpoint', 'repair', 'verify', 'manufacture'])
    p.add_argument('--frames', default='1,80,160,240')
    p.add_argument('--samples', type=int, default=192)
    p.add_argument('--output', default='preview')
    p.add_argument('--start', type=int, default=1)
    p.add_argument('--end', type=int, default=240)
    p.add_argument('--sharp', action='store_true')
    p.add_argument('--grazing', action='store_true')
    return p.parse_args(argv)

def activate(obj):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

def rigid(obj, passive=False, shape='BOX', mass=.010):
    activate(obj)
    bpy.ops.rigidbody.object_add()
    rb=obj.rigid_body
    rb.type='PASSIVE' if passive else 'ACTIVE'
    rb.collision_shape=shape
    rb.mass=mass
    rb.friction=.42
    rb.restitution=.03
    rb.use_margin=True
    rb.collision_margin=.00015
    rb.use_deactivation=False
    return rb

def cube(name, dims, loc, mat=None, bevel=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj=bpy.context.object
    obj.name=name
    obj.dimensions=dims
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    if mat: obj.data.materials.append(mat)
    if bevel:
        mod=obj.modifiers.new('Precision rounded edges','BEVEL'); mod.width=bevel; mod.segments=3
        mod=obj.modifiers.new('Weighted corner normals','WEIGHTED_NORMAL')
    return obj

def chain_layout():
    th=np.linspace(0,6*math.pi,10001)
    rad=.675-(.545)*th/(6*math.pi)
    xx=rad*np.cos(th); yy=rad*np.sin(th)
    arc=np.r_[0,np.cumsum(np.hypot(np.diff(xx),np.diff(yy)))]
    s=np.linspace(0,arc[-1],305)
    x=np.interp(s,arc,xx); y=np.interp(s,arc,yy)
    pts=np.c_[x,y]
    tang=np.gradient(pts,axis=0); tang/=np.linalg.norm(tang,axis=1)[:,None]
    layout=[('main',i,p,t) for i,(p,t) in enumerate(zip(pts,tang))]
    # The first branch piece clips only the lateral edge of the falling splitter.
    for branch,idx in enumerate([12,55]):
        p=pts[idx]; t=tang[idx]; outward=np.array([t[1],-t[0]])
        a=math.radians(49)
        d=t*math.cos(a)+outward*math.sin(a)
        start=p+t*.026+outward*.0215
        for j in range(26):
            # A shallow curve keeps branch tracks outside the spiral.
            bend=math.radians(18)*j/25
            v=d*math.cos(bend)+outward*math.sin(bend)
            v/=np.linalg.norm(v)
            bp=start+d*(.025*j)+outward*(.0015*j*j/25)
            layout.append((f'branch_{branch+1}',j,bp,v))
    return layout,pts,tang

def physics_scene():
    bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
    scene=bpy.context.scene
    scene.frame_start=1; scene.frame_end=240; scene.render.fps=24
    scene.unit_settings.system='METRIC'
    table=cube('Walnut tabletop | 2.35 x 2.10 m', (2.35,2.10,.065),(0,0,TABLE_Z-.0325),bevel=.008)
    rigid(table,True)
    layout,pts,tang=chain_layout()
    bpy.ops.mesh.primitive_cube_add(size=1)
    src=bpy.context.object
    src.dimensions=(W,D,H)
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    mesh=src.data.copy(); bpy.data.objects.remove(src,do_unlink=True)
    dom=[]
    for k,(track,i,p,t) in enumerate(layout):
        obj=bpy.data.objects.new(f'Domino_{k+1:03d}_{track}_{i:03d}',mesh)
        scene.collection.objects.link(obj)
        obj.location=(float(p[0]),float(p[1]),TABLE_Z+H/2+.00012)
        obj.rotation_euler.z=math.atan2(float(t[1]),float(t[0]))-math.pi/2
        if k==0:
            angle=math.radians(14)
            obj.rotation_euler=(Matrix.Rotation(obj.rotation_euler.z,4,'Z') @ Matrix.Rotation(-angle,4,'X')).to_euler()
            obj.location.x+=float(t[0])*H/2*math.sin(angle)
            obj.location.y+=float(t[1])*H/2*math.sin(angle)
            obj.location.z=TABLE_Z+H/2*math.cos(angle)+D/2*math.sin(angle)+.00015
        if track=='main' and i in [12,55]:
            obj.data=mesh.copy()
            for vertex in obj.data.vertices: vertex.co.x*=1.90
        rigid(obj)
        obj['track']=track; obj['track_index']=i
        dom.append(obj)
    end=Vector((float(pts[-1,0]),float(pts[-1,1]),TABLE_Z))
    t=Vector((float(tang[-1,0]),float(tang[-1,1]),0))
    marble_pos=end+t*.032+Vector((0,0,.00915))
    bpy.ops.mesh.primitive_uv_sphere_add(segments=40,ring_count=24,radius=.009,location=marble_pos)
    marble=bpy.context.object; marble.name='Glass marble | physical trigger'; rigid(marble,shape='SPHERE',mass=.008)
    marble.rigid_body.friction=.035
    for side in [-1,1]:
        rail=cube(f'Brass guide rail {side}',(.003,.065,.003),end+t*.064+Vector((-t.y,t.x,0))*.0135*side+Vector((0,0,.0015)),bevel=.001)
        rail.rotation_euler.z=math.atan2(t.y,t.x)-math.pi/2
        rigid(rail,True)
        rail['tangent']=list(t); rail['end']=list(end)
    world=scene.rigidbody_world
    world.substeps_per_frame=12
    world.solver_iterations=40
    world.point_cache.frame_start=1; world.point_cache.frame_end=240
    scene.frame_set(1)
    return dom,pts,tang

def bake_and_measure(dom):
    scene=bpy.context.scene
    CACHE.mkdir(parents=True,exist_ok=True)
    scene.rigidbody_world.point_cache.use_disk_cache=False
    print('BAKE_BEGIN',flush=True)
    with bpy.context.temp_override(point_cache=scene.rigidbody_world.point_cache):
        bpy.ops.ptcache.bake(bake=True)
    dg=bpy.context.evaluated_depsgraph_get()
    first={}; trace=[]
    for frame in range(1,241):
        scene.frame_set(frame)
        record=[]
        for obj in dom:
            m=obj.evaluated_get(dg).matrix_world
            tilt=math.acos(max(-1,min(1,(m.to_quaternion() @ Vector((0,0,1))).z)))
            if tilt>math.radians(35) and obj.name not in first: first[obj.name]=frame
            record.append([*m.translation,*m.to_quaternion()])
        trace.append(record)
    marble=bpy.data.objects['Glass marble | physical trigger']
    marble_trace=[]
    for frame in range(1,241):
        scene.frame_set(frame); marble_trace.append(list(marble.evaluated_get(dg).matrix_world.translation))
    report={'count':len(dom),'fallen_count':len(first),'first_fall':first,'marble_trace':marble_trace,'main_last_fall':first.get(dom[304].name),'branch_last_falls':[first.get(dom[330].name),first.get(dom[356].name)],'main_pitch_m':float(np.linalg.norm(np.array(dom[1].location[:2])-np.array(dom[2].location[:2]))),'substeps':scene.rigidbody_world.substeps_per_frame,'solver_iterations':scene.rigidbody_world.solver_iterations}
    if bpy.data.objects.get('Tipped porcelain receiving cup'):
        report['endpoint']=measure_endpoint()
    baseline_path=OUT/'endpoint_baseline.json'
    if baseline_path.exists() and 'endpoint' in report:
        baseline=json.loads(baseline_path.read_text())
        differences=[(Vector(a['marble_center_m'])-Vector(b['marble_center_m'])).length for a,b in zip(baseline['rows'],report['endpoint']['rows'])]
        report['endpoint']['baseline_max_position_delta_m']=max(differences)
        report['endpoint']['baseline_event_frame_deltas']={name:report['endpoint'][name]-baseline[name] for name in ['contact_frame','movement_frame','mouth_crossing_frame','fully_inside_frame']}
        if 'first_fall' in baseline:
            report['preservation']={'all_first_fall_frames_identical':first==baseline['first_fall'],'branch_events_identical':report['branch_last_falls']==baseline['branch_last_falls'],'time_scale':scene.rigidbody_world.time_scale,'domino_rotation_keyframes':sum(bool(obj.animation_data) for obj in dom),'marble_travel_keyframes':bool(marble.animation_data),'material_animation_count':sum(bool(mat.animation_data) for mat in bpy.data.materials)}
    # Quantify grounded overlap and the largest one-frame displacement for audit.
    positions=np.array([[row[:3] for row in frame] for frame in trace])
    report['motion_audit']={'max_domino_center_step_m':float(np.max(np.linalg.norm(np.diff(positions,axis=0),axis=2))),'lowest_domino_center_m':float(positions[:,:,2].min()),'minimum_rest_center_above_table_m':float(positions[-1,:,2].min()-TABLE_Z)}
    (OUT/'physics_report.json').write_text(json.dumps(report,indent=2))
    # Small JSON audit trajectory, not a physics cache, lives on RAM disk.
    (CACHE/'trajectory.json').write_text(json.dumps(trace))
    print('PHYSICS_REPORT',json.dumps({k:v for k,v in report.items() if k not in ['first_fall','marble_trace','endpoint']}),flush=True)
    scene.frame_set(1)
    return report

def measure_endpoint():
    """Measure evaluated rigid bodies and the actual open-mouth plane at every frame."""
    scene=bpy.context.scene
    marble=bpy.data.objects['Glass marble | physical trigger']
    last=bpy.data.objects['Domino_305_main_304']
    cup=bpy.data.objects['Tipped porcelain receiving cup']
    scene.frame_set(1)
    radius=.009
    mouth=cup.matrix_world @ Vector((0,0,.053))
    inward=-(cup.matrix_world.to_quaternion() @ Vector((0,0,1)))
    previous=None; rows=[]; movement=None; contact=None; entry=None; contained=None
    for frame in range(1,241):
        scene.frame_set(frame)
        depsgraph=bpy.context.evaluated_depsgraph_get()
        position=marble.evaluated_get(depsgraph).matrix_world.translation.copy()
        matrix=last.evaluated_get(depsgraph).matrix_world.copy()
        local=matrix.inverted() @ position
        closest=Vector((max(-W/2,min(W/2,local.x)),max(-D/2,min(D/2,local.y)),max(-H/2,min(H/2,local.z))))
        gap=(local-closest).length-radius
        velocity=Vector((0,0,0)) if previous is None else scene.render.fps*(position-previous)
        distance=(position-mouth).dot(inward)
        transverse=(position-mouth-inward*distance).length
        if movement is None and previous is not None and (position-previous).length>.05*radius: movement=frame
        if contact is None and gap<=.00035: contact=frame
        if entry is None and distance>=0 and transverse+radius<.0294: entry=frame
        if contained is None and distance>=radius and transverse+radius<.0294: contained=frame
        rows.append({'frame':frame,'marble_center_m':list(position),'velocity_m_s':list(velocity),'last_center_m':list(matrix.translation),'last_quaternion_wxyz':list(matrix.to_quaternion()),'strike_gap_m':gap,'mouth_distance_m':distance,'mouth_radial_m':transverse})
        previous=position
    initial_gap=rows[0]['strike_gap_m']
    prestrike=max((Vector(row['marble_center_m'])-Vector(rows[0]['marble_center_m'])).length for row in rows[:max(1,(contact or 240)-1)])
    passes=bool(contact and movement and entry and contact<=movement<entry<240 and prestrike<=.05*radius and initial_gap>0)
    classification='correct physics hidden by framing' if passes else ('initial overlap' if initial_gap<0 else 'absent impulse' if movement is None else 'cup-mouth blockage')
    result={'classification':classification,'passes':passes,'radius_m':radius,'contact_frame':contact,'movement_frame':movement,'mouth_crossing_frame':entry,'fully_inside_frame':contained,'initial_strike_clearance_m':initial_gap,'prestrike_max_displacement_m':prestrike,'mouth_center_m':list(mouth),'inward_axis':list(inward),'max_speed_m_s':max(Vector(row['velocity_m_s']).length for row in rows),'rows':rows}
    scene.frame_set(1)
    print('ENDPOINT_REPORT',json.dumps({k:v for k,v in result.items() if k!='rows'}),flush=True)
    return result


def endpoint_diagnostics(report,samples,folder):
    scene=bpy.context.scene
    render_settings(samples)
    scene.render.use_motion_blur=False
    endpoint=report['endpoint']
    frames=sorted(set([endpoint['contact_frame']-2,endpoint['contact_frame'],endpoint['movement_frame']+1,endpoint['mouth_crossing_frame'],endpoint['fully_inside_frame']]))
    production=scene.camera
    data=bpy.data.cameras.new('Sharp endpoint diagnostic lens')
    camera=bpy.data.objects.new('Static side-view endpoint diagnostic',data)
    scene.collection.objects.link(camera)
    _,pts,tang=chain_layout()
    end=Vector((float(pts[-1,0]),float(pts[-1,1]),TABLE_Z))
    direction=Vector((float(tang[-1,0]),float(tang[-1,1]),0))
    target=end+direction*.075+Vector((0,0,.018))
    camera.location=target+Vector((.26,-.11,.080))
    point_at(camera,target)
    data.lens=58; data.dof.use_dof=False
    scene.camera=camera
    for frame in frames:
        scene.frame_set(frame)
        scene.render.filepath=str(OUT/folder/f'{frame:04d}.png')
        bpy.ops.render.render(write_still=True)
    scene.camera=production


def main():
    a=args(); OUT.mkdir(exist_ok=True)
    if a.mode=='physics':
        dom,pts,tang=physics_scene(); bake_and_measure(dom)
        bpy.ops.wm.save_as_mainfile(filepath=str(CACHE/'physics.blend'))
    elif a.mode=='build':
        dom,pts,tang=physics_scene(); add_art(dom,pts,tang); report=bake_and_measure(dom); animate_camera(dom,pts,tang,report); render_settings(a.samples)
        manufacture_heroes()
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
    elif a.mode=='render':
        bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend')); render_settings(a.samples)
        sc=bpy.context.scene
        if a.sharp:
            sc.camera.data.dof.use_dof=False
            sc.render.use_motion_blur=False
        frames=range(a.start,a.end+1) if a.output=='frames' else [int(f) for f in a.frames.split(',')]
        for frame in frames:
            sc.frame_set(frame)
            if a.grazing:
                focus=sc.camera.data.dof.focus_object.matrix_world.translation
                light=area('Temporary grazing diagnostic',focus+Vector((.09,-.07,.06)),focus,.7,(1,.90,.78),.06,.18)
            sc.render.filepath=str(OUT/a.output/f'{frame:04d}.png'); bpy.ops.render.render(write_still=True)
            if a.grazing: bpy.data.objects.remove(light,do_unlink=True)
    elif a.mode=='diagnose':
        bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'))
        audit_scene(); diagnostic_passes()
    elif a.mode=='orientation':
        bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend')); orientation_sweep()
    elif a.mode=='deliver':
        deliver(a.samples)
    elif a.mode=='endpoint':
        bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'))
        audit_scene()
        report=json.loads((OUT/'physics_report.json').read_text())
        report['endpoint']=measure_endpoint()
        baseline=dict(report['endpoint'])
        for name in ['first_fall','branch_last_falls','main_last_fall','substeps','solver_iterations']:
            baseline[name]=report[name]
        (OUT/'endpoint_baseline.json').write_text(json.dumps(baseline,indent=2))
        endpoint_diagnostics(report,a.samples,a.output)
    elif a.mode=='repair':
        bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'))
        report=json.loads((OUT/'physics_report.json').read_text())
        report['endpoint']=measure_endpoint()
        dom=sorted((o for o in bpy.context.scene.objects if o.rigid_body and o.name.startswith('Domino_')),key=lambda o:o.name)
        _,pts,tang=chain_layout()
        animate_camera(dom,pts,tang,report)
        render_settings(a.samples)
        bpy.context.scene['physics_cache_location']=str(CACHE)
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
    elif a.mode=='verify':
        bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'))
        audit_scene()
        verify_delivery_scene()
        if bpy.context.scene.get('manufactured_hero_version'):
            verify_manufacturing_preservation()
    elif a.mode=='manufacture':
        bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'))
        if not bpy.context.scene.get('manufactured_hero_version'):
            baseline=manufacturing_snapshot()
            np.savez(CACHE/'manufacturing_baseline.npz',**baseline)
        manufacture_heroes()
        render_settings(a.samples)
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
        verify_manufacturing_preservation()

def material(name, color, rough=.35, metal=0, coat=0):
    mat=bpy.data.materials.new(name); mat.use_nodes=True
    bs=mat.node_tree.nodes.get('Principled BSDF')
    bs.inputs['Base Color'].default_value=(*color,1)
    bs.inputs['Roughness'].default_value=rough
    bs.inputs['Metallic'].default_value=metal
    bs.inputs['Coat Weight'].default_value=coat
    bs.inputs['Coat Roughness'].default_value=.20
    return mat

def noise_finish(mat, scale=500, amount=.035):
    ns=mat.node_tree.nodes; ls=mat.node_tree.links
    tex=ns.new('ShaderNodeTexNoise'); tex.inputs['Scale'].default_value=scale; tex.inputs['Detail'].default_value=3
    coord=ns.new('ShaderNodeTexCoord'); ls.new(coord.outputs['Object'],tex.inputs['Vector'])
    ramp=ns.new('ShaderNodeMapRange'); ramp.inputs['From Min'].default_value=0; ramp.inputs['From Max'].default_value=1
    ramp.inputs['To Min'].default_value=.30-amount; ramp.inputs['To Max'].default_value=.30+amount
    ls.new(tex.outputs['Fac'],ramp.inputs['Value']); ls.new(ramp.outputs['Result'],ns.get('Principled BSDF').inputs['Roughness'])
    bump=ns.new('ShaderNodeBump'); bump.inputs['Strength'].default_value=.12; bump.inputs['Distance'].default_value=.000008
    ls.new(tex.outputs['Fac'],bump.inputs['Height']); ls.new(bump.outputs['Normal'],ns.get('Principled BSDF').inputs['Normal'])

def image_from_array(name,array, noncolor=False):
    image=bpy.data.images.new(name,width=array.shape[1],height=array.shape[0],alpha=False,float_buffer=False)
    rgba=np.ones((*array.shape[:2],4),np.float32)
    if array.ndim==2: rgba[:,:,:3]=array[:,:,None]
    else: rgba[:,:,:3]=array[:,:,:3]
    image.colorspace_settings.name='Non-Color'
    image.pixels.foreach_set(rgba.ravel()); image.update()
    image.pack()
    return image

def walnut_material():
    # One nonperiodic distorted growth field drives pigment, pores, and signed fibers.
    n=3072
    xx=np.linspace(-1.175,1.175,n,dtype=np.float32)[None,:]
    yy=np.linspace(-1.05,1.05,n,dtype=np.float32)[:,None]
    wy=yy+.011*np.sin(xx*18.5+yy*2.1)+.006*np.sin(xx*35.7-yy*8.3)+.004*np.sin(xx*8.1+yy*13.8)
    wz=.135+.011*np.sin(xx*11.2+yy*2.3)+.003*np.cos(xx*23.9+yy*9.7)
    radius=np.sqrt((wy+.38)**2+wz**2)
    growth=radius/.0047+1.2*np.sin(radius*113)+.5*np.sin(radius*67+xx*3.6)+.60*np.sin(xx*2.2+yy*14)
    phase=(growth%1)
    rings=np.exp(-((phase-.18)/.085)**2)
    broad=.43+.085*np.sin(radius*24+xx*.8)+.04*np.sin(xx*2.6+yy*3.5)
    grain=broad-.085*rings+.016*np.sin(growth*math.tau*3.1)
    # Long pores are phase-weighted, subtle and never displaced collision geometry.
    rng=np.random.default_rng(233)
    pores=rng.random((n,n),dtype=np.float32)
    pores=(pores>.997).astype(np.float32)*(1-rings*.6)
    col=np.empty((n,n,3),np.float32)
    col[:,:,0]=.023+.105*grain; col[:,:,1]=.010+.052*grain; col[:,:,2]=.006+.029*grain
    col-=pores[:,:,None]*.009
    dwy_dx=.011*18.5*np.cos(xx*18.5+yy*2.1)+.006*35.7*np.cos(xx*35.7-yy*8.3)+.004*8.1*np.cos(xx*8.1+yy*13.8)
    dwy_dy=1+.011*2.1*np.cos(xx*18.5+yy*2.1)-.006*8.3*np.cos(xx*35.7-yy*8.3)+.004*13.8*np.cos(xx*8.1+yy*13.8)
    slope=-dwy_dx/dwy_dy; denom=np.sqrt(1+slope*slope)
    fiber=np.zeros((n,n,3),np.float32); fiber[:,:,0]=1/denom; fiber[:,:,1]=slope/denom
    fiber=(fiber+1)/2
    albedo=image_from_array('Walnut continuous distorted-growth albedo | 3072 square',col,True)
    tangent=image_from_array('Walnut signed fiber vectors | OBJECT space',fiber,True)
    height=image_from_array('Walnut subordinate phase pores',.52-.055*rings-.16*pores,True)
    mat=material('Oiled European walnut | coherent fiber reflectance',(.10,.042,.020),.43,0,.25)
    ns=mat.node_tree.nodes; ls=mat.node_tree.links; bs=ns.get('Principled BSDF')
    bs.inputs['Anisotropic'].default_value=.45
    tc=ns.new('ShaderNodeTexCoord')
    for im,socket in [(albedo,'Base Color'),(height,None),(tangent,'Tangent')]:
        tx=ns.new('ShaderNodeTexImage'); tx.image=im; tx.interpolation='Linear'; tx.extension='EXTEND'; ls.new(tc.outputs['UV'],tx.inputs['Vector'])
        if socket=='Base Color': ls.new(tx.outputs['Color'],bs.inputs['Base Color'])
        elif socket=='Tangent':
            mul=ns.new('ShaderNodeVectorMath'); mul.operation='SCALE'; mul.inputs[3].default_value=2
            add=ns.new('ShaderNodeVectorMath'); add.operation='ADD'; add.inputs[1].default_value=(-1,-1,-1)
            trans=ns.new('ShaderNodeVectorTransform'); trans.vector_type='VECTOR'; trans.convert_from='OBJECT'; trans.convert_to='WORLD'
            ls.new(tx.outputs['Color'],mul.inputs[0]); ls.new(mul.outputs['Vector'],add.inputs[0]); ls.new(add.outputs['Vector'],trans.inputs['Vector']); ls.new(trans.outputs['Vector'],bs.inputs['Tangent'])
        else:
            bump=ns.new('ShaderNodeBump'); bump.inputs['Strength'].default_value=.30; bump.inputs['Distance'].default_value=.000065
            ls.new(tx.outputs['Color'],bump.inputs['Height'])
            fine=ns.new('ShaderNodeTexNoise'); fine.inputs['Scale'].default_value=1700; fine.inputs['Detail'].default_value=2
            stretch=ns.new('ShaderNodeVectorMath'); stretch.operation='MULTIPLY'; stretch.inputs[1].default_value=(.10,1,1)
            ls.new(tc.outputs['Object'],stretch.inputs[0]); ls.new(stretch.outputs['Vector'],fine.inputs['Vector'])
            bump2=ns.new('ShaderNodeBump'); bump2.inputs['Strength'].default_value=.16; bump2.inputs['Distance'].default_value=.000028
            ls.new(bump.outputs['Normal'],bump2.inputs['Normal']); ls.new(fine.outputs['Fac'],bump2.inputs['Height']); ls.new(bump2.outputs['Normal'],bs.inputs['Normal'])
            rm=ns.new('ShaderNodeMapRange'); rm.inputs['To Min'].default_value=.38; rm.inputs['To Max'].default_value=.50
            ls.new(fine.outputs['Fac'],rm.inputs['Value']); ls.new(rm.outputs['Result'],bs.inputs['Roughness'])
    return mat

def pip_pattern(n,center):
    a=.0045; b=.0045
    patterns={0:[],1:[(0,0)],2:[(-a,-b),(a,b)],3:[(-a,-b),(0,0),(a,b)],4:[(-a,-b),(a,-b),(-a,b),(a,b)],5:[(-a,-b),(a,-b),(0,0),(-a,b),(a,b)],6:[(-a,-b),(a,-b),(-a,0),(a,0),(-a,b),(a,b)]}
    return [(x,z+center) for x,z in patterns[n]]

def domino_mesh(top,bottom,body,pip,wide=False):
    width=W*(1.9 if wide else 1)
    obj=cube('Engraved die prototype',(width,D,H),(0,0,0),body,bevel=.00075)
    activate(obj)
    for mod in list(obj.modifiers): bpy.ops.object.modifier_apply(modifier=mod.name)
    cutters=[]; disks=[]
    points=pip_pattern(top,H*.25)+pip_pattern(bottom,-H*.25)
    for side in [-1,1]:
        for x,z in points:
            bpy.ops.mesh.primitive_cylinder_add(vertices=24,radius=.00128,depth=.0008,location=(x,side*(D/2-.00016),z),rotation=(math.pi/2,0,0))
            cutters.append(bpy.context.object)
            bpy.ops.mesh.primitive_cylinder_add(vertices=24,radius=.00117,depth=.00007,location=(x,side*(D/2-.00051),z),rotation=(math.pi/2,0,0))
            disk=bpy.context.object; disk.data.materials.append(pip); disks.append(disk)
        groove=cube('Divider groove cutter',(width-.0016,.0006,.00026),(0,side*(D/2-.00003),0))
        cutters.append(groove)
    bpy.ops.object.select_all(action='DESELECT')
    for cut in cutters: cut.select_set(True)
    bpy.context.view_layer.objects.active=cutters[0]; bpy.ops.object.join(); cutter=bpy.context.object
    activate(obj); mod=obj.modifiers.new('True recessed pips and center engravings','BOOLEAN'); mod.operation='DIFFERENCE'; mod.solver='EXACT'; mod.object=cutter
    bpy.ops.object.modifier_apply(modifier=mod.name); bpy.data.objects.remove(cutter,do_unlink=True)
    bpy.ops.object.select_all(action='DESELECT'); obj.select_set(True)
    for disk in disks: disk.select_set(True)
    bpy.context.view_layer.objects.active=obj; bpy.ops.object.join()
    # Flat faces retain precision. Bevel and pip walls use true geometry.
    obj.data.name=f'Engraved {top}-{bottom} | {"wide splitter" if wide else "standard"}'
    mesh=obj.data; bpy.data.objects.remove(obj,do_unlink=True)
    return mesh

def cylinder(name,radius,depth,loc,mat,vertices=64):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices,radius=radius,depth=depth,location=loc)
    o=bpy.context.object; o.name=name; o.data.materials.append(mat)
    bevel=o.modifiers.new('Machined edge','BEVEL'); bevel.width=min(.0015,depth*.1); bevel.segments=3
    for p in o.data.polygons: p.use_smooth=True
    o.modifiers.new('Weighted normals','WEIGHTED_NORMAL')
    return o

def point_at(obj,target): obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()

def area(name,loc,target,energy,color,size,size_y=None):
    data=bpy.data.lights.new(name,'AREA'); data.energy=energy; data.color=color
    data.shape='RECTANGLE'; data.size=size; data.size_y=size_y or size
    obj=bpy.data.objects.new(name,data); bpy.context.scene.collection.objects.link(obj); obj.location=loc; point_at(obj,target)
    return obj

def cup_mesh(end,t,ceramic):
    # Lathed open cup, lying on its side. The closed bottom and hollow wall collide as MESH.
    profile=[(.0,.0),(.0,.025),(.003,.0295),(.008,.030),(.045,.030),(.052,.030),(.053,.0298),(.053,.0293),(.052,.0294),(.008,.0294),(.007,.0290),(.007,0)]
    verts=[]; faces=[]; n=96
    for axial,radius in profile:
        for i in range(n):
            a=2*math.pi*i/n; verts.append((radius*math.cos(a),radius*math.sin(a),axial))
    for j in range(len(profile)-1):
        for i in range(n): faces.append((j*n+i,j*n+(i+1)%n,(j+1)*n+(i+1)%n,(j+1)*n+i))
    mesh=bpy.data.meshes.new('Hollow porcelain cup | 1.7 mm rim'); mesh.from_pydata(verts,[],faces); mesh.materials.append(ceramic)
    obj=bpy.data.objects.new('Tipped porcelain receiving cup',mesh); bpy.context.scene.collection.objects.link(obj)
    # Local axis points from base toward the mouth, opposite marble travel.
    cup_angle=math.radians(0)
    axis=-t*math.cos(cup_angle)+Vector((0,0,math.sin(cup_angle)))
    obj.rotation_euler=axis.to_track_quat('Z','Y').to_euler()
    rest_height=max(radius*math.cos(cup_angle)-axial*math.sin(cup_angle) for axial,radius in profile)+.00010
    obj.location=end+t*.153+Vector((0,0,rest_height))
    for p in mesh.polygons: p.use_smooth=True
    rigid(obj,True,'MESH'); obj.rigid_body.restitution=0; obj.rigid_body.friction=.80
    # Handle is a physically joined visual ear, offset to the right and above contact path.
    bpy.ops.mesh.primitive_torus_add(major_radius=.018,minor_radius=.003,major_segments=64,minor_segments=16,location=(0,0,0))
    handle=bpy.context.object; handle.name='Porcelain cup handle'; handle.data.materials.append(ceramic)
    handle.parent=obj; handle.location=(.036,0,.027); handle.rotation_euler=(0,math.pi/2,0)
    for p in handle.data.polygons: p.use_smooth=True
    return obj

def manufactured_finish(mat, reference, feature_length, low, high, coat):
    """Calibrated metre-space reflectance without generic isotropic bump."""
    nodes=mat.node_tree.nodes; links=mat.node_tree.links
    bs=nodes.get('Principled BSDF')
    for link in list(mat.node_tree.links):
        if link.to_node==bs and link.to_socket.name in ['Roughness','Normal']:
            links.remove(link)
    coord=nodes.new('ShaderNodeTexCoord'); coord.object=reference
    coord.label='Unscaled metre-space reference'
    scale=nodes.new('ShaderNodeVectorMath'); scale.operation='SCALE'
    scale.inputs['Scale'].default_value=1/feature_length
    noise=nodes.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value=1
    noise.inputs['Detail'].default_value=2
    mapping=nodes.new('ShaderNodeMapRange')
    mapping.inputs['To Min'].default_value=low; mapping.inputs['To Max'].default_value=high
    links.new(coord.outputs['Object'],scale.inputs[0]); links.new(scale.outputs['Vector'],noise.inputs['Vector'])
    links.new(noise.outputs['Fac'],mapping.inputs['Value']); links.new(mapping.outputs['Result'],bs.inputs['Roughness'])
    bs.inputs['Coat Weight'].default_value=coat; bs.inputs['Coat Roughness'].default_value=.09
    if 'porcelain' in mat.name:
        broad=nodes.new('ShaderNodeTexNoise'); broad.inputs['Scale'].default_value=1; broad.inputs['Detail'].default_value=2
        broad_scale=nodes.new('ShaderNodeVectorMath'); broad_scale.operation='SCALE'; broad_scale.inputs['Scale'].default_value=1/.023
        glaze=nodes.new('ShaderNodeMapRange'); glaze.inputs['To Min'].default_value=.16; glaze.inputs['To Max'].default_value=.25
        links.new(coord.outputs['Object'],broad_scale.inputs[0]); links.new(broad_scale.outputs['Vector'],broad.inputs['Vector'])
        links.new(broad.outputs['Fac'],glaze.inputs['Value']); links.new(glaze.outputs['Result'],bs.inputs['Coat Weight'])
    mat['fine_feature_length_m']=feature_length; mat['roughness_range']=[low,high]


def manufactured_domino_mesh(top,bottom,body,pip,wide=False):
    """Subtractive spherical engraving and a recessed, gently dished enamel floor."""
    width=W*(1.9 if wide else 1)
    obj=cube('Manufactured visual template',(width,D,H),(0,0,0),body,bevel=.00075)
    activate(obj)
    for mod in list(obj.modifiers): bpy.ops.object.modifier_apply(modifier=mod.name)
    cuts=[]; points=pip_pattern(top,H*.25)+pip_pattern(bottom,-H*.25)
    sphere_radius=.0024; sphere_offset=.00180
    for side in [-1,1]:
        for x,z in points:
            bpy.ops.mesh.primitive_uv_sphere_add(segments=40,ring_count=24,radius=sphere_radius,location=(x,side*(D/2+sphere_offset),z))
            cuts.append(bpy.context.object)
        cuts.append(cube('Retained divider engraving',(width-.0016,.0006,.00026),(0,side*(D/2-.00003),0)))
    bpy.ops.object.select_all(action='DESELECT')
    for cut in cuts: cut.select_set(True)
    bpy.context.view_layer.objects.active=cuts[0]; bpy.ops.object.join(); cutter=bpy.context.object
    activate(obj); mod=obj.modifiers.new('Engraved pips','BOOLEAN')
    mod.operation='DIFFERENCE'; mod.solver='EXACT'; mod.object=cutter
    bpy.ops.object.modifier_apply(modifier=mod.name); bpy.data.objects.remove(cutter,do_unlink=True)
    bevel=obj.modifiers.new('Rounded lacquer engraving lips','BEVEL'); bevel.width=.00010; bevel.segments=3
    bevel.limit_method='ANGLE'; bevel.angle_limit=.35
    bpy.ops.object.modifier_apply(modifier=bevel.name)
    # Smooth only the curved boolean walls. Broad lacquer faces stay flat.
    for face in obj.data.polygons:
        face.use_smooth=abs(face.normal.y)<.995 and abs(face.center.y)>D/2-.0008
    verts=[]; faces=[]; segments=40; rings=7; enamel_radius=.00138
    for side in [-1,1]:
        for x,z in points:
            start=len(verts)
            for ring in range(rings+1):
                radius=enamel_radius*ring/rings
                inset=sphere_offset-math.sqrt(sphere_radius*sphere_radius-radius*radius)+.000045
                for i in range(segments):
                    angle=2*math.pi*i/segments
                    verts.append((x+radius*math.cos(angle),side*(D/2+inset),z+radius*math.sin(angle)))
            for ring in range(rings):
                for i in range(segments):
                    a=start+ring*segments+i; b=start+ring*segments+(i+1)%segments
                    faces.append((a,b,b+segments,a+segments))
    mesh=bpy.data.meshes.new('Dished enamel floors'); mesh.from_pydata(verts,[],faces); mesh.materials.append(pip)
    inlays=bpy.data.objects.new('Below-mouth enamel inlays',mesh); bpy.context.scene.collection.objects.link(inlays)
    for face in mesh.polygons: face.use_smooth=True
    import bmesh
    bm=bmesh.new(); bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm,verts=list(bm.verts),dist=.0000001)
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces)); bm.to_mesh(mesh); bm.free()
    activate(obj); inlays.select_set(True); bpy.ops.object.join()
    obj.data.name=f'Manufactured {top}-{bottom} | {"wide" if wide else "standard"} | {body.name}'
    obj.data['pip_mouth_diameter_m']=2*math.sqrt(sphere_radius**2-sphere_offset**2)
    obj.data['pip_enamel_center_setback_m']=.000555
    obj.data['pip_enamel_edge_setback_m']=.0001185
    obj.data['lip_rounding_m']=.00010
    mesh=obj.data; bpy.data.objects.remove(obj,do_unlink=True)
    return mesh


def manufactured_cup_mesh(proxy,ceramic):
    """One support-looped vessel and bridged handle surface, with ceramic thickness."""
    n=64
    profile=[(0,.001),(0,.020),(0,.025),(.002,.028),(.004,.0296),(.007,.0299),
             (.010,.0300),(.012,.0301),(.018,.03025),(.024,.03045),(.030,.03065),
             (.036,.03085),(.042,.0310),(.044,.0311),(.048,.0312),(.0523,.0312),(.0532,.0312)]
    verts=[]; faces=[]; wall_weights=[]
    handle_angle=math.radians(0)
    for axial,radius in profile:
        for i in range(n):
            angle=2*math.pi*i/n+handle_angle
            # Keep the circular inner aperture and its original tabletop clearance.
            # The lower contact arc has a thinner wall, while the visible rim is stout.
            lower=max(0,min(1,(-math.sin(angle)-.55)/.45))
            thickness=.0018-.0012*lower*lower*(3-2*lower)
            if axial>=.010: radius=.0294+thickness
            verts.append((radius*math.cos(angle),radius*math.sin(angle),axial))
            wall_weights.append(thickness/.0018)
    for j in range(len(profile)-1):
        for i in range(n):
            # These side-wall openings are the connected extrusion roots.
            if j in [7,11] and i in [0,n-1]: continue
            faces.append((j*n+i,j*n+(i+1)%n,(j+1)*n+(i+1)%n,(j+1)*n+i))
    faces.append(tuple(reversed(range(n))))
    lower=[7*n+n-1,7*n,7*n+1,8*n+1,8*n,8*n+n-1]
    upper=[12*n+n-1,12*n,12*n+1,11*n+1,11*n,11*n+n-1]
    path=[(.0301,0,.015),(.033,0,.015),(.037,-.006,.013),(.039,-.014,.014),
          (.040,-.019,.022),(.040,-.019,.031),(.040,-.014,.041),(.039,-.004,.046),
          (.037,.006,.045),(.034,.008,.041),(.033,0,.039),(.0318,0,.039),(.03085,0,.039)]
    section=[(-1,-1),(0,-1),(1,-1),(1,1),(0,1),(-1,1)]
    loops=[lower]; previous_tangent=Vector((1,0,0)); normal=Vector((0,0,1)); frames=[]
    for j in range(1,len(path)-1):
        tangent=(Vector(path[j+1])-Vector(path[j-1])).normalized()
        normal=previous_tangent.rotation_difference(tangent) @ normal
        frames.append((tangent,normal.copy())); previous_tangent=tangent
    target_normal=Vector((0,0,-1))
    tangent,normal=frames[-1]
    twist=math.atan2(tangent.dot(normal.cross(target_normal)),normal.dot(target_normal))
    for j,(tangent,normal) in enumerate(frames,1):
        center=Vector(path[j])
        normal=Quaternion(tangent,twist*j/len(frames)) @ normal
        binormal=normal.cross(tangent).normalized()
        # A swept ear turns into profile while its extruded roots remain on the vessel wall.
        half_y=.00405 if j in [1,len(path)-2] else .0035
        half_normal=.0036 if j in [1,len(path)-2] else .0027
        loop=[]
        for y,z in section:
            loop.append(len(verts))
            point=center+binormal*(y*half_y)+normal*(z*half_normal)
            verts.append(tuple(point)); wall_weights.append(1.0)
        loops.append(loop)
    loops.append(upper)
    for first,second in zip(loops,loops[1:]):
        for i in range(6): faces.append((first[i],first[(i+1)%6],second[(i+1)%6],second[i]))
    mesh=bpy.data.meshes.new('Continuous tapered ceramic shell and bridged D handle')
    mesh.from_pydata(verts,[],faces); mesh.materials.append(ceramic); mesh.update()
    import bmesh
    bm=bmesh.new(); bm.from_mesh(mesh); bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces)); bm.to_mesh(mesh); bm.free()
    visual=bpy.data.objects.new('Manufactured porcelain cup | connected handle roots',mesh)
    bpy.context.scene.collection.objects.link(visual); visual.parent=proxy; visual.matrix_basis=Matrix.Identity(4)
    group=visual.vertex_groups.new(name='Ceramic thickness at tabletop contact')
    for i,weight in enumerate(wall_weights): group.add([i],weight,'REPLACE')
    wall=visual.modifiers.new('Ceramic wall','SOLIDIFY'); wall.thickness=.0018; wall.offset=-1; wall.use_even_offset=True
    wall.vertex_group=group.name; wall.thickness_vertex_group=0
    smooth=visual.modifiers.new('Support-looped ceramic smoothing','SUBSURF'); smooth.levels=2; smooth.render_levels=2
    for face in mesh.polygons: face.use_smooth=True
    visual['wall_thickness_m']=.0018; visual['handle_projection_m']=.022
    visual['handle_section_m']=[.0054,.007]
    return visual


def manufacture_heroes():
    scene=bpy.context.scene; scene.frame_set(1)
    if scene.get('manufactured_hero_version'): return
    dom=sorted((o for o in scene.objects if o.rigid_body and o.name.startswith('Domino_')),key=lambda o:o.name)
    reference=bpy.data.objects.new('Manufactured finishes | unscaled metre coordinates',None)
    scene.collection.objects.link(reference); reference.empty_display_size=.02
    pip=bpy.data.materials['Recessed ivory-white ceramic pips']
    ceramic=bpy.data.materials['Warm white glazed porcelain']
    manufactured_finish(pip,reference,.00012,.22,.30,.20)
    manufactured_finish(ceramic,reference,.0009,.14,.24,.22)
    templates={}
    for k,proxy in enumerate(dom):
        wide=proxy['track']=='main' and proxy['track_index'] in [12,55]
        top,bottom=(6,6) if wide else ((k*5+3)%7,(((k*5+3)%7)*3+5)%7)
        body=proxy.data.materials[0]
        key=(top,bottom,body.name,wide)
        if key not in templates: templates[key]=manufactured_domino_mesh(top,bottom,body,pip,wide)
        visual=bpy.data.objects.new(proxy.name+' | manufactured face',templates[key])
        scene.collection.objects.link(visual); visual.parent=proxy; visual.matrix_basis=Matrix.Identity(4)
        proxy.hide_render=True
    proxy=bpy.data.objects['Tipped porcelain receiving cup']
    visual=manufactured_cup_mesh(proxy,ceramic)
    proxy.hide_render=True
    bpy.data.objects['Porcelain cup handle'].hide_render=True
    scene['manufactured_hero_version']=1; scene['physics_cache_location']=str(CACHE)
    scene.frame_set(1); bpy.context.view_layer.update()
    evaluated=visual.evaluated_get(bpy.context.evaluated_depsgraph_get())
    (OUT/'geometry_report.json').write_text(json.dumps({'visual_domino_count':len(dom),'shared_templates':len(templates),
        'pip_mouth_diameter_mm':3.1749,'enamel_center_setback_mm':.555,'enamel_edge_setback_mm':.1185,'lip_rounding_mm':.10,
        'cup_connected_shell':True,'cup_wall_mm':1.8,'cup_handle_projection_mm':22,'cup_subdivision':2,
        'cup_visual_dimensions_m':list(evaluated.dimensions),'proxy_meshes_retained':True},indent=2))


def manufacturing_snapshot():
    """Capture evaluated motion and the unchanged physics inputs over all 240 samples."""
    import hashlib
    scene=bpy.context.scene
    bodies=sorted((o for o in scene.objects if o.rigid_body),key=lambda o:o.name)
    inputs=[]; motion=[]; camera=[]
    for obj in bodies:
        rb=obj.rigid_body
        coordinates=np.array([list(v.co) for v in obj.data.vertices],dtype=np.float32)
        inputs.append({'name':obj.name,'origin':list(obj.location),'rotation':list(obj.rotation_euler),'scale':list(obj.scale),
            'dimensions':list(obj.dimensions),'vertices_sha256':hashlib.sha256(coordinates.tobytes()).hexdigest(),
            'type':rb.type,'shape':rb.collision_shape,'mass':rb.mass,'friction':rb.friction,'restitution':rb.restitution,
            'margin':rb.collision_margin,'animated':bool(obj.animation_data)})
    for frame in range(1,241):
        scene.frame_set(frame); dg=bpy.context.evaluated_depsgraph_get()
        matrices=[o.evaluated_get(dg).matrix_world for o in bodies]
        motion.append([[*m.translation,*m.to_quaternion()] for m in matrices])
        camera.append([*scene.camera.matrix_world.translation,*scene.camera.matrix_world.to_quaternion(),scene.camera.data.dof.aperture_fstop])
    scene.frame_set(1)
    return {'motion':np.array(motion),'camera':np.array(camera),'inputs':np.array(json.dumps(inputs,sort_keys=True))}


def verify_manufacturing_preservation():
    baseline_file=CACHE/'manufacturing_baseline.npz'
    if not baseline_file.exists(): return
    baseline=np.load(baseline_file); current=manufacturing_snapshot()
    delta=np.abs(current['motion']-baseline['motion'])
    visuals=[o for o in bpy.context.scene.objects if o.name.endswith(' | manufactured face')]
    attachment_error=0
    for frame in [1,80,160,211,214,240]:
        bpy.context.scene.frame_set(frame); dg=bpy.context.evaluated_depsgraph_get()
        for obj in visuals:
            a=obj.evaluated_get(dg).matrix_world; b=obj.parent.evaluated_get(dg).matrix_world
            attachment_error=max(attachment_error,max(abs(a[i][j]-b[i][j]) for i in range(4) for j in range(4)))
    result={'all_physics_inputs_identical':str(current['inputs'])==str(baseline['inputs']),
            'maximum_body_center_delta_m':float(delta[:,:,:3].max()),'maximum_quaternion_component_delta':float(delta[:,:,3:].max()),
            'maximum_camera_and_aperture_delta':float(np.abs(current['camera']-baseline['camera']).max()),
            'visual_parent_transform_maximum_delta':attachment_error,'visual_count':len(visuals),
            'visuals_have_no_rigid_body':all(o.rigid_body is None for o in visuals),
            'cache_baked':bpy.context.scene.rigidbody_world.point_cache.is_baked,
            'disk_cache':bpy.context.scene.rigidbody_world.point_cache.use_disk_cache}
    (OUT/'preservation_report.json').write_text(json.dumps(result,indent=2))
    bpy.context.scene.frame_set(1)
    if not result['all_physics_inputs_identical'] or delta.max()>1e-7 or attachment_error>1e-7 or not result['cache_baked']:
        raise RuntimeError('Manufactured visuals failed preservation checks')
    print('MANUFACTURING_PRESERVED',json.dumps(result),flush=True)
    audit_manufactured_geometry()


def audit_manufactured_geometry():
    import bmesh
    scene=bpy.context.scene; scene.frame_set(1)
    cup=bpy.data.objects['Manufactured porcelain cup | connected handle roots']
    evaluated=cup.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh=evaluated.to_mesh()
    mouth=[v.co for v in mesh.vertices if v.co.z>.052]
    handle_projection=max(math.hypot(v.co.x,v.co.y) for v in mesh.vertices)-.0312
    inner_radius=min(math.hypot(v.x,v.y) for v in mouth)
    mouth_axial=max(v.z for v in mouth)
    bottom=min((evaluated.matrix_world @ v.co).z for v in mesh.vertices)
    bm=bmesh.new(); bm.from_mesh(mesh)
    nonmanifold=sum(not edge.is_manifold for edge in bm.edges)
    bm.free(); evaluated.to_mesh_clear()
    bm=bmesh.new(); bm.from_mesh(cup.data)
    unseen=set(bm.verts); components=0
    while unseen:
        components+=1; pending=[unseen.pop()]
        while pending:
            vertex=pending.pop()
            for edge in vertex.link_edges:
                other=edge.other_vert(vertex)
                if other in unseen: unseen.remove(other); pending.append(other)
    bm.free()
    report=json.loads((OUT/'geometry_report.json').read_text())
    report.pop('handle_plane_degrees',None)
    report['cup_handle_projection_mm']=handle_projection*1000
    report.update({'cup_control_mesh_components':components,'cup_evaluated_nonmanifold_edges':nonmanifold,
        'cup_inner_mouth_radius_mm':inner_radius*1000,'cup_mouth_axial_maximum_mm':mouth_axial*1000,
        'cup_bottom_above_table_mm':(bottom-TABLE_Z)*1000,'cup_visual_dimensions_m':list(evaluated.dimensions),
        'handle_profile':'swept three-dimensional ear with flared connected roots','lower_contact_wall_mm':.6})
    (OUT/'geometry_report.json').write_text(json.dumps(report,indent=2))
    if components!=1 or nonmanifold or inner_radius<.0292 or bottom<TABLE_Z-.00015:
        raise RuntimeError('Cup shell failed geometry and clearance checks')


def make_book(name,loc,size,cover,paper,rotation=0,label=''):
    w,d,h=size
    core=cube(name+' | cream page block',(w-.006,d-.01,h-.008),loc,paper,bevel=.001)
    core.rotation_euler.z=rotation
    for side in [-1,1]:
        ob=cube(name+' | linen hardcover',(w,d,.003),(loc[0],loc[1],loc[2]+side*(h/2-.0015)),cover,bevel=.0007); ob.rotation_euler.z=rotation
    spine=cube(name+' | cloth spine',(w,.007,h),(loc[0],loc[1]-d/2+.0035,loc[2]),cover,bevel=.001); spine.rotation_euler.z=rotation
    if label:
        cu=bpy.data.curves.new(name+' foil lettering','FONT'); cu.body=label; cu.size=.008; cu.align_x='CENTER'; cu.extrude=.00001
        ob=bpy.data.objects.new(name+' title',cu); bpy.context.scene.collection.objects.link(ob); ob.location=(loc[0],loc[1]-d/2-.001,loc[2]-.002); ob.rotation_euler=(math.pi/2,0,rotation); cu.materials.append(bpy.data.materials['Aged brass'])

def add_art(dom,pts,tang):
    scene=bpy.context.scene
    teal=material('Deep teal lacquer | fixed dielectric pigment',(.008,.115,.122),.31,0,.46); noise_finish(teal,600,.022)
    red=material('Oxblood lacquer | branch accents',(.235,.012,.015),.31,0,.46); noise_finish(red,600,.022)
    white=material('Recessed ivory-white ceramic pips',(.83,.81,.75),.29,0,.20)
    walnut=walnut_material()
    table=bpy.data.objects['Walnut tabletop | 2.35 x 2.10 m']; table.data.materials.clear(); table.data.materials.append(walnut)
    # UVs use physical top-face coordinates, independent of the primitive cube unwrap.
    uv=table.data.uv_layers.active
    for face in table.data.polygons:
        for li in face.loop_indices:
            co=table.data.vertices[table.data.loops[li].vertex_index].co
            uv.data[li].uv=(co.x/2.35+.5,co.y/2.10+.5)
    proto={}
    for j in range(7):
        proto[j]=domino_mesh(j,(j*3+5)%7,teal,white)
    wide=domino_mesh(6,6,teal,white,True)
    for k,obj in enumerate(dom):
        obj.data=wide if obj['track']=='main' and obj['track_index'] in [12,55] else proto[(k*5+3)%7]
        # Each red body keeps identical topology and collision extents.
        if obj['track']!='main' or k%43==0:
            obj.data=obj.data.copy(); obj.data.materials[0]=red
    brass=material('Aged brass',(.31,.16,.055),.27,.78)
    for side in [-1,1]: bpy.data.objects[f'Brass guide rail {side}'].data.materials.append(brass)
    ceramic=material('Warm white glazed porcelain',(.76,.73,.64),.20,0,.32)
    end=Vector((float(pts[-1,0]),float(pts[-1,1]),TABLE_Z)); t=Vector((float(tang[-1,0]),float(tang[-1,1]),0))
    cup=cup_mesh(end,t,ceramic)
    glass=material('Amber-cored optical glass marble',(.88,.96,.97),.06)
    bs=glass.node_tree.nodes.get('Principled BSDF'); bs.inputs['Transmission Weight'].default_value=1; bs.inputs['IOR'].default_value=1.50
    marble=bpy.data.objects['Glass marble | physical trigger']; marble.data.materials.append(glass)
    for p in marble.data.polygons: p.use_smooth=True
    # A small curved colored core is fully embedded inside the physical glass sphere.
    core=material('Marble amber filament',(.33,.075,.010),.18,0,.15)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=16,radius=.003,location=(0,0,0))
    ob=bpy.context.object; ob.name='Internal amber marble core'; ob.data.materials.append(core); ob.parent=marble; ob.location=(0,0,0); ob.scale=(.45,.60,1.6)
    dark=material('Shadowed oak furniture',(.018,.013,.009),.38)
    for x in [-.95,.95]:
        for y in [-.80,.80]: cube('Table leg',(.070,.070,.73),(x,y,.365),dark,bevel=.008)
    floor=material('Soft limestone floor',(.12,.13,.135),.60)
    cube('Room floor | open background', (24,24,.10),(0,0,-.06),floor)
    wall=material('Warm mineral plaster',(.34,.30,.24),.78)
    cube('Distant plaster wall', (16,.16,6),(0,5,3),wall,bevel=.02)
    # Open side vista, far window openings and architecture sit well behind the tabletop.
    window_dark=material('Window aged painted frame',(.027,.032,.030),.43)
    window_glow=bpy.data.materials.new('Cool daylight beyond windows'); window_glow.use_nodes=True
    ns=window_glow.node_tree.nodes; ns.clear(); em=ns.new('ShaderNodeEmission'); em.inputs['Color'].default_value=(.48,.64,.86,1); em.inputs['Strength'].default_value=.9; output=ns.new('ShaderNodeOutputMaterial'); window_glow.node_tree.links.new(em.outputs[0],output.inputs['Surface'])
    for x in [-3.2,1.8]:
        cube('Distant tall window',(2,.03,2.8),(x,4.88,2.6),window_glow)
        for sx in [-1,0,1]: cube('Window mullion',(.045,.08,2.9),(x+sx,4.83,2.6),window_dark)
        for z in [1.15,2.6,4.05]: cube('Window cross rail',(2.05,.08,.04),(x,4.83,z),window_dark)
    console=cube('Background sideboard',(2.1,.45,.06),(-.15,1.65,.70),dark,bevel=.012)
    for x in [-1,.7]: cube('Sideboard leg',(.045,.045,.67),(x,1.65,.335),dark,bevel=.005)
    paper=material('Book paper | warm deckled edges',(.52,.46,.35),.72)
    linen=material('Book cover | deep olive linen',(.042,.061,.033),.61); noise_finish(linen,700,.045)
    rust=material('Book cover | terracotta cloth',(.20,.055,.027),.64)
    navy=material('Book cover | faded slate linen',(.035,.055,.068),.60)
    make_book('The architecture of quiet',(.48,1.57,.75),(.26,.19,.055),navy,paper,-.055,'THE ARCHITECTURE OF QUIET')
    make_book('Collected forms',(.45,1.58,.801),(.23,.17,.048),rust,paper,.07,'COLLECTED FORMS')
    make_book('Field notes',(.46,1.57,.842),(.215,.165,.034),linen,paper,-.025,'FIELD NOTES')
    # Desk lamp in background, with an actual shade, warm source, and brass joinery.
    lampbase=Vector((-.66,1.60,.73))
    cylinder('Lamp weighted base',.115,.025,lampbase+Vector((0,0,.0125)),brass)
    cylinder('Lamp upright stem',.007,.30,lampbase+Vector((0,0,.175)),brass)
    bpy.ops.mesh.primitive_cone_add(vertices=96,radius1=.175,radius2=.11,depth=.25,location=lampbase+Vector((0,0,.37)))
    shade=bpy.context.object; shade.name='Lamp linen shade'; shade.data.materials.append(material('Lamp woven ivory linen',(.44,.32,.18),.70))
    # Open cloth shell avoids an opaque plugged underside.
    import bmesh
    bm=bmesh.new(); bm.from_mesh(shade.data); bmesh.ops.delete(bm,geom=[f for f in bm.faces if len(f.verts)>4],context='FACES'); bm.to_mesh(shade.data); bm.free()
    solid=shade.modifiers.new('Shade cloth thickness','SOLIDIFY'); solid.thickness=.0012
    data=bpy.data.lights.new('Lamp practical | 2700 K','POINT'); data.energy=18; data.color=(1,.52,.23); data.shadow_soft_size=.055
    obj=bpy.data.objects.new('Lamp practical | 2700 K',data); scene.collection.objects.link(obj); obj.location=lampbase+Vector((0,0,.35))
    area('Warm softbox key | 3400 K',(-.45,-.60,2.1),(0,0,.78),70,(1,.78,.60),.18,.70)
    area('Cool window fill | 6500 K',(1.5,.95,1.9),(0,0,.78),32,(.55,.73,1),.70,.16)
    background_light=area('Warm background pool',(-.7,1.5,1.6),(-.3,1.6,.75),14,(1,.54,.26),.55,.4)
    receivers=bpy.data.collections.new('Background light receivers'); scene.collection.children.link(receivers)
    for ob in list(scene.objects):
        if ob.type=='MESH' and ('window' in ob.name.lower() or 'book' in ob.name.lower() or 'lamp' in ob.name.lower() or 'sideboard' in ob.name.lower() or 'plaster' in ob.name.lower()): receivers.objects.link(ob)
    background_light.light_linking.receiver_collection=receivers
    # A soft-edged narrow, camera-invisible white reflection strip.
    ob=cube('Narrow soft reflection strip',(.12,.75,.001),(-.20,.65,1.75))
    ob.rotation_euler=(.25,.15,.2); ob.visible_camera=False; ob.visible_shadow=False
    mat=bpy.data.materials.new('Feathered neutral highlight strip'); mat.use_nodes=True
    ns=mat.node_tree.nodes; ns.clear(); ls=mat.node_tree.links
    uvn=ns.new('ShaderNodeTexCoord'); sep=ns.new('ShaderNodeSeparateXYZ'); ramp=ns.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position=0; ramp.color_ramp.elements[0].color=(0,0,0,1)
    ramp.color_ramp.elements[1].position=1; ramp.color_ramp.elements[1].color=(0,0,0,1)
    ramp.color_ramp.elements.new(.20).color=(1,1,1,1); ramp.color_ramp.elements.new(.80).color=(1,1,1,1)
    em=ns.new('ShaderNodeEmission'); em.inputs['Strength'].default_value=5; output=ns.new('ShaderNodeOutputMaterial')
    ls.new(uvn.outputs['UV'],sep.inputs[0]); ls.new(sep.outputs['X'],ramp.inputs[0]); ls.new(ramp.outputs['Color'],em.inputs['Color']); ls.new(em.outputs[0],output.inputs['Surface']); ob.data.materials.append(mat)
    world=bpy.data.worlds.new('Blinds HDRI | restrained cool ambient'); scene.world=world; world.use_nodes=True
    ns=world.node_tree.nodes; ls=world.node_tree.links; env=ns.new('ShaderNodeTexEnvironment'); env.image=bpy.data.images.load(HDR); env.image.pack()
    print('ASSET_AUDIT HDR',env.image.name,tuple(env.image.size),'colorspace',env.image.colorspace_settings.name,flush=True)
    ls.new(env.outputs['Color'],ns.get('Background').inputs['Color']); ns.get('Background').inputs['Strength'].default_value=.16
    # Low-density multi-scale interior atmosphere. It affects the distant room more than the macro hero.
    fog=cube('True 3D interior atmospheric volume',(16,16,8),(0,0,3.9)); fog.display_type='WIRE'
    fogmat=bpy.data.materials.new('Sparse room atmosphere | depth stratified'); fogmat.use_nodes=True
    ns=fogmat.node_tree.nodes; ns.clear(); ls=fogmat.node_tree.links
    v=ns.new('ShaderNodeVolumePrincipled'); v.inputs['Color'].default_value=(.72,.78,.83,1); v.inputs['Anisotropy'].default_value=.30
    tc=ns.new('ShaderNodeTexCoord'); noise=ns.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value=.8; noise.inputs['Detail'].default_value=4; noise.inputs['Roughness'].default_value=.7
    rm=ns.new('ShaderNodeMapRange'); rm.inputs['To Min'].default_value=.004; rm.inputs['To Max'].default_value=.018
    out=ns.new('ShaderNodeOutputMaterial'); ls.new(tc.outputs['Object'],noise.inputs['Vector']); ls.new(noise.outputs['Fac'],rm.inputs['Value']); ls.new(rm.outputs['Result'],v.inputs['Density']); ls.new(v.outputs[0],out.inputs['Volume']); fog.data.materials.append(fogmat)
    # Film metadata contains exact physical dimensions and invariant shader choices.
    scene['domino_count']=357; scene['domino_dimensions_m']=[W,D,H]; scene['wood_field']='Shared distorted virtual growth and Jacobian-derived fiber tangent'; scene['physics_cache_location']=str(CACHE)
    scene['cinema']='Teal dielectric lacquer, warm key, cool window fill, open room vista, real interior volume'


def animate_camera(dom,pts,tang,report):
    scene=bpy.context.scene
    # Re-running camera look-development replaces only the camera rig.
    for name in ['Camera | dolly following physical wave','Physical wavefront focus']:
        old=bpy.data.objects.get(name)
        if old: bpy.data.objects.remove(old,do_unlink=True)
    data=bpy.data.cameras.new('Macro tracking lens'); cam=bpy.data.objects.new('Camera | dolly following physical wave',data); scene.collection.objects.link(cam); scene.camera=cam
    focus=bpy.data.objects.new('Physical wavefront focus',None); scene.collection.objects.link(focus)
    data.dof.use_dof=True; data.dof.focus_object=focus; data.dof.aperture_fstop=7.1; data.lens=50; data.sensor_width=36
    fall=report['first_fall']; times=np.array([fall.get(o.name,240) for o in dom[:305]])
    times=np.maximum.accumulate(times)
    endpoint=report['endpoint']
    contact=endpoint['contact_frame']
    end=Vector((float(pts[-1,0]),float(pts[-1,1]),TABLE_Z))
    direction=Vector((float(tang[-1,0]),float(tang[-1,1]),0))
    endpoint_target=end+direction*.075+Vector((0,0,.018))
    scene['endpoint_camera_settled_frame']=contact-10
    scene['endpoint_contact_frame']=contact
    scene['endpoint_entry_frame']=endpoint['mouth_crossing_frame']
    for frame in range(1,241):
        idx=float(np.interp(frame+.3,times,np.arange(305)))
        i=int(idx); frac=idx-i
        p=Vector((float(np.interp(idx,np.arange(305),pts[:,0])),float(np.interp(idx,np.arange(305),pts[:,1])),TABLE_Z+.020))
        fade=max(0,min(1,(frame-(contact-38))/28)); fade=fade*fade*(3-2*fade)
        opening=max(0,1-(frame-1)/24); opening=opening*opening
        original_location=p+Vector((.30+.12*opening,-.45-.20*opening,.095+.060*opening))
        original_target=p+Vector((-.018,.008,.014))
        # A three-quarter lateral view keeps the final domino, travel, and open mouth in one shot.
        # Hold the strike view through entry, then reveal the resting marble inside the cup.
        reveal=max(0,min(1,(frame-(endpoint['fully_inside_frame']+3))/21))
        reveal=reveal*reveal*(3-2*reveal)
        endpoint_offset=Vector((.26,-.11,.080)).lerp(Vector((.18,-.27,.110)),reveal)
        cam.location=original_location.lerp(endpoint_target+endpoint_offset,fade)
        point_at(cam,original_target.lerp(endpoint_target,fade))
        marble_position=Vector(endpoint['rows'][frame-1]['marble_center_m'])
        focus.location=p.lerp(marble_position,fade)
        cam.keyframe_insert('location',frame=frame); cam.keyframe_insert('rotation_euler',frame=frame); focus.keyframe_insert('location',frame=frame)
        data.lens=50+8*fade; data.keyframe_insert('lens',frame=frame)
        data.dof.aperture_fstop=7.1+10*fade; data.keyframe_insert('dof.aperture_fstop',frame=frame)
    for ob in [cam,focus]:
        for fcurve in ob.animation_data.action.fcurves:
            for key in fcurve.keyframe_points: key.interpolation='LINEAR'
    scene.frame_set(1)


def render_settings(samples=64):
    scene=bpy.context.scene; scene.render.engine='CYCLES'
    pref=bpy.context.preferences.addons['cycles'].preferences; pref.compute_device_type='OPTIX'; pref.get_devices()
    for device in pref.devices: device.use=device.type=='OPTIX'
    scene.cycles.device='GPU'; scene.cycles.samples=samples; scene.cycles.use_denoising=True; scene.cycles.denoiser='OPTIX'
    scene.cycles.use_adaptive_sampling=True; scene.cycles.adaptive_threshold=.018
    scene.cycles.max_bounces=12; scene.cycles.diffuse_bounces=4; scene.cycles.glossy_bounces=6; scene.cycles.transmission_bounces=10; scene.cycles.volume_bounces=2; scene.cycles.transparent_max_bounces=32
    scene.cycles.volume_step_rate=1; scene.cycles.volume_preview_step_rate=1
    scene.cycles.sample_clamp_indirect=6
    scene.render.resolution_x=1280; scene.render.resolution_y=720; scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'; scene.render.image_settings.color_mode='RGB'; scene.render.image_settings.color_depth='8'; scene.render.image_settings.compression=15
    scene.render.fps=24; scene.render.film_transparent=False; scene.render.use_file_extension=True
    scene.render.use_persistent_data=True; scene.render.use_motion_blur=True; scene.render.motion_blur_shutter=.08
    scene.view_settings.view_transform='AgX'; scene.view_settings.look='AgX - Medium High Contrast'; scene.view_settings.exposure=.25
    scene.render.threads_mode='FIXED'; scene.render.threads=6
    scene.render.filepath=str(OUT/'frames/')
    scene.frame_set(1)


def audit_scene():
    scene=bpy.context.scene
    data={'objects':[], 'materials':[], 'hdr':[]}
    for o in scene.objects:
        data['objects'].append({'name':o.name,'dimensions':list(o.dimensions),'origin':list(o.location),'rigid_body':o.rigid_body.type if o.rigid_body else None,'materials':[s.material.name if s.material else '' for s in o.material_slots]})
    for m in bpy.data.materials:
        bs=m.node_tree.nodes.get('Principled BSDF') if m.use_nodes else None
        if bs:
            data['materials'].append({'name':m.name,'base':list(bs.inputs['Base Color'].default_value),'roughness':bs.inputs['Roughness'].default_value,'coat':bs.inputs['Coat Weight'].default_value,'metallic':bs.inputs['Metallic'].default_value,'transmission':bs.inputs['Transmission Weight'].default_value,'animated':bool(m.animation_data),'sockets':[(s.name,s.identifier) for s in bs.inputs]})
    for im in bpy.data.images: data['hdr'].append({'name':im.name,'size':list(im.size),'packed':bool(im.packed_file),'colorspace':im.colorspace_settings.name})
    (OUT/'asset_audit.json').write_text(json.dumps(data,indent=2))
    print('AUDIT',len(scene.objects),'objects',len(bpy.data.materials),'materials',flush=True)



def verify_delivery_scene():
    """Check saved-cache portability, invariants, and projected endpoint travel."""
    from bpy_extras.object_utils import world_to_camera_view
    scene=bpy.context.scene
    report=json.loads((OUT/'physics_report.json').read_text())
    endpoint=measure_endpoint()
    camera=scene.camera
    projected=[]
    mouth=Vector(endpoint['mouth_center_m'])
    marble=bpy.data.objects['Glass marble | physical trigger']
    for row in endpoint['rows'][endpoint['contact_frame']-3:endpoint['fully_inside_frame']]:
        scene.frame_set(row['frame'])
        center=world_to_camera_view(scene,camera,Vector(row['marble_center_m']))
        lip=world_to_camera_view(scene,camera,mouth)
        projected.append({'frame':row['frame'],'marble_pixel_xy':[center.x*1280,(1-center.y)*720],'mouth_pixel_xy':[lip.x*1280,(1-lip.y)*720],'center_in_frame':0<center.x<1 and 0<center.y<1})
    travel=Vector(projected[-1]['marble_pixel_xy'])-Vector(projected[0]['marble_pixel_xy'])
    dom=[o for o in scene.objects if o.rigid_body and o.name.startswith('Domino_')]
    settings={'engine':scene.render.engine,'device':scene.cycles.device,'samples':scene.cycles.samples,'denoiser':scene.cycles.denoiser,'resolution':[scene.render.resolution_x,scene.render.resolution_y],'fps':scene.render.fps,'frames':[scene.frame_start,scene.frame_end],'view_transform':scene.view_settings.view_transform,'look':scene.view_settings.look,'motion_blur':scene.render.use_motion_blur,'transparent_max_bounces':scene.cycles.transparent_max_bounces,'glossy_bounces':scene.cycles.glossy_bounces,'transmission_bounces':scene.cycles.transmission_bounces,'volume_bounces':scene.cycles.volume_bounces,'substeps':scene.rigidbody_world.substeps_per_frame,'solver_iterations':scene.rigidbody_world.solver_iterations,'time_scale':scene.rigidbody_world.time_scale,'cache_baked':scene.rigidbody_world.point_cache.is_baked,'disk_cache':scene.rigidbody_world.point_cache.use_disk_cache,'cache_location':scene.get('physics_cache_location'),'marble_mass_kg':marble.rigid_body.mass,'marble_shape':marble.rigid_body.collision_shape,'cup_shape':bpy.data.objects['Tipped porcelain receiving cup'].rigid_body.collision_shape,'domino_active_box_count':sum(o.rigid_body.type=='ACTIVE' and o.rigid_body.collision_shape=='BOX' for o in dom),'domino_mass_kg':sorted(set(round(o.rigid_body.mass,6) for o in dom)),'domino_friction':sorted(set(round(o.rigid_body.friction,6) for o in dom))}
    verification={'settings':settings,'endpoint_cache_reopen_passes':endpoint['passes'],'projected_endpoint_sequence':projected,'marble_travel_pixels':travel.length,'all_endpoint_centers_in_frame':all(row['center_in_frame'] for row in projected),'physics_preservation':report.get('preservation',{}),'endpoint':{k:v for k,v in endpoint.items() if k!='rows'}}
    (OUT/'verification.json').write_text(json.dumps(verification,indent=2))
    if not endpoint['passes'] or settings['domino_active_box_count']!=357 or not settings['cache_baked']:
        raise RuntimeError('Saved scene failed the rigid-body delivery verification')
    print('VERIFIED_DELIVERY_SCENE',json.dumps(verification),flush=True)
    scene.frame_set(1)


def diagnostic_passes():
    scene=bpy.context.scene; render_settings(64); scene.render.use_motion_blur=False
    vl=scene.view_layers[0]; vl.use_pass_diffuse_color=True; vl.use_pass_glossy_direct=True; vl.use_pass_glossy_indirect=True
    scene.use_nodes=True; ns=scene.node_tree.nodes; ns.clear(); ls=scene.node_tree.links; layer=ns.new('CompositorNodeRLayers')
    for socket,name in [('Image','beauty'),('DiffCol','diffuse_color'),('GlossDir','glossy_direct'),('GlossInd','glossy_indirect')]:
        fo=ns.new('CompositorNodeOutputFile'); fo.base_path=str(OUT/'preview'/'diagnostic'); fo.format.file_format='PNG'; fo.format.color_mode='RGB'; fo.format.color_depth='16'; fo.file_slots[0].path=name+'_'; ls.new(layer.outputs[socket],fo.inputs[0])
    scene.frame_set(80); scene.render.filepath=str(OUT/'preview'/'diagnostic'/'reference.png'); bpy.ops.render.render(write_still=True)
    scene.use_nodes=False
    for name in ['Warm softbox key | 3400 K','Cool window fill | 6500 K','Narrow soft reflection strip','World']:
        obj=bpy.data.objects.get(name)
        if obj: obj.hide_render=True
        else:
            bg=scene.world.node_tree.nodes.get('Background'); strength=bg.inputs['Strength'].default_value; bg.inputs['Strength'].default_value=0
        scene.render.filepath=str(OUT/'preview'/'diagnostic'/('without_'+name.split(' |')[0].replace(' ','_')+'.png')); bpy.ops.render.render(write_still=True)
        if obj: obj.hide_render=False
        else: bg.inputs['Strength'].default_value=strength



def deliver(samples):
    """Reproduce all deliverables after the build and look-development checks."""
    begin=time.monotonic()
    if not (OUT/'scene.blend').exists():
        dom,pts,tang=physics_scene(); add_art(dom,pts,tang); report=bake_and_measure(dom); animate_camera(dom,pts,tang,report)
    else: bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'))
    manufacture_heroes()
    render_settings(samples); bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
    verify_delivery_scene()
    blender='@ARGUS_BLENDER@'
    workers=[]
    devices=os.environ.get('ARGUS_RENDER_GPUS','0,1,2,3').split(',')
    if len(devices)!=4: raise ValueError('ARGUS_RENDER_GPUS must name four worker devices')
    for worker,gpu in enumerate(devices):
        environment=os.environ.copy(); environment['CUDA_VISIBLE_DEVICES']=str(gpu); environment['TMPDIR']=str(CACHE)
        logfile=open(OUT/f'worker_{worker}.log','w')
        command=[blender,'-b','-t','6','-P',str(ROOT/'make_scene.py'),'--','render','--samples',str(samples),'--output','frames','--start',str(worker*60+1),'--end',str((worker+1)*60)]
        workers.append((subprocess.Popen(command,env=environment,stdout=logfile,stderr=subprocess.STDOUT,cwd=ROOT),logfile))
    for process,logfile in workers:
        result=process.wait(); logfile.close()
        if result: raise RuntimeError(f'GPU render worker failed with {result}')
    paths=[OUT/'frames'/f'{frame:04d}.png' for frame in range(1,241)]
    if any(not path.exists() for path in paths): raise RuntimeError('The full frame sequence is incomplete')
    subprocess.run(['ffmpeg','-y','-framerate','24','-start_number','1','-i',str(OUT/'frames'/'%04d.png'),'-c:v','libx264','-preset','slow','-crf','17','-pix_fmt','yuv420p','-movflags','+faststart',str(OUT/'video.mp4')],check=True,stdout=open(OUT/'encode.log','w'),stderr=subprocess.STDOUT)
    result=subprocess.run(['@ARGUS_PYTHON@',str(ROOT/'lookdev_inspect.py'),str(OUT/'frames'),'--out',str(OUT/'preview')],check=True,capture_output=True,text=True)
    (OUT/'preview'/'final_report.json').write_text(result.stdout)
    (OUT/'delivery_timing.json').write_text(json.dumps({'full_render_and_encode_seconds':time.monotonic()-begin,'gpu_workers':4,'worker_gpu_devices':devices,'samples':samples},indent=2))
    print('DELIVERY_COMPLETE',time.monotonic()-begin,flush=True)


def orientation_sweep():
    scene=bpy.context.scene; scene.frame_set(1)
    source=bpy.data.objects['Domino_002_main_001']
    for obj in list(scene.objects):
        if obj.type=='MESH' and obj.name!='Walnut tabletop | 2.35 x 2.10 m': obj.hide_render=True
    for j,angle in enumerate(range(0,91,15)):
        obj=bpy.data.objects.new(f'Isolated non-rigid lacquer tilt {angle} degrees',source.data.copy()); scene.collection.objects.link(obj)
        obj.rotation_euler.x=-math.radians(angle)
        obj.location=(-.21+j*.07,0,TABLE_Z+H/2*math.cos(math.radians(angle))+D/2*math.sin(math.radians(angle))+.0001)
    scene.camera.animation_data_clear(); scene.camera.data.animation_data_clear(); scene.camera.data.dof.focus_object=None
    scene.camera.location=(0,-.55,1.13); point_at(scene.camera,(0,0,.78)); scene.camera.data.lens=45
    scene.camera.data.dof.focus_distance=(scene.camera.location-Vector((0,0,.78))).length; scene.camera.data.dof.aperture_fstop=16
    render_settings(128); scene.render.use_motion_blur=False
    vl=scene.view_layers[0]; vl.use_pass_diffuse_color=True; vl.use_pass_glossy_direct=True; vl.use_pass_glossy_indirect=True
    scene.use_nodes=True; ns=scene.node_tree.nodes; ns.clear(); ls=scene.node_tree.links; layer=ns.new('CompositorNodeRLayers')
    for socket,name in [('Image','beauty'),('DiffCol','diffuse_color'),('GlossDir','glossy_direct'),('GlossInd','glossy_indirect')]:
        fo=ns.new('CompositorNodeOutputFile'); fo.base_path=str(OUT/'preview'/'orientation'); fo.format.file_format='PNG'; fo.format.color_mode='RGB'; fo.format.color_depth='16'; fo.file_slots[0].path=name+'_'; ls.new(layer.outputs[socket],fo.inputs[0])
    scene.render.filepath=str(OUT/'preview'/'orientation'/'orientation_sweep.png'); bpy.ops.render.render(write_still=True)


if __name__=='__main__': main()
