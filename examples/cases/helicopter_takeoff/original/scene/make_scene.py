#!/usr/bin/env python3
"""Procedural rescue-helicopter film and cached Newtonian downwash simulation.

Outside Blender this file drives the entire pipeline. Inside Blender it builds
assets, solves particle/grass physics, loads cached motion and renders frames.
All simulation arrays and OpenVDB grids live on the specified RAM disk.
"""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
CACHE = Path('@ARGUS_TMP@/argus_v64_helicopter_r1_m2')
BLENDER = '@ARGUS_BLENDER@'
HDR = '@ARGUS_ASSETS@/sink/blinds_4k.hdr'
FPS = 24
FRAMES = 240

try:
    import bpy
except ImportError:
    bpy = None

if bpy:
    import numpy as np
    from mathutils import Vector
    from bpy.app.handlers import persistent


def args():
    values = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument('stage', choices=['build', 'render', 'pipeline', 'check', 'refine1', 'refine2', 'repair_cache', 'lighting1', 'lighting2', 'diagnostic', 'finalize', 'upgrade', 'environment', 'environment_refine', 'clay', 'aircraft', 'aircraft1', 'aircraft2'])
    p.add_argument('--frames', default='1,80,160,240')
    p.add_argument('--folder', default='out/preview')
    p.add_argument('--samples', type=int, default=64)
    p.add_argument('--workers', type=int, default=6)
    p.add_argument('--variant', default='combined')
    return p.parse_args(values)


def smooth5(u):
    u=np.clip(u,0.0,1.0)
    return u*u*u*(10+u*(-15+6*u))


def quintic(t,t0,t1,p0,p1,v0=0,v1=0,a0=0,a1=0):
    """Hermite segment with matched position, velocity and acceleration (SI units)."""
    d=t1-t0;u=(t-t0)/d
    c0=p0;c1=v0*d;c2=a0*d*d/2
    rhs=np.array([p1-c0-c1-c2,v1*d-c1-2*c2,a1*d*d-2*c2])
    c3,c4,c5=np.array([[10,-4,.5],[-15,7,-1],[6,-3,.5]])@rhs
    return float(c0+c1*u+c2*u*u+c3*u**3+c4*u**4+c5*u**5)


def trajectory(frame):
    t=(frame-1)/FPS
    if t<=1.8:z=-.055
    elif t<6.0:z=quintic(t,1.8,6.0,-.055,2.55,0,.65,0,0)
    else:z=quintic(t,6.0,10.0,2.55,4.5,.65,.50,0,0)
    # Lateral departure begins at .61 rotor radii after skid clearance.
    if t<=6.0:x=y=0.
    else:
        x=quintic(t,6.,10.,0.,-17.5,0.,-7.,0.,0.)
        y=quintic(t,6.,10.,0.,5.,0.,2.,0.,0.)
    return np.array([x,y,z],float)


def climb(frame):
    return float(trajectory(frame)[2])


def rotor_power(t):
    return .17+.83*min(1.,max(0.,t/3.1))**1.3


ROTOR_RADIUS=5.1
RING_CORE=.80
SHED_INTERVAL=.72

def airflow(points,t):
    """Reduced-order moving wall jet plus advected streamfunction vortex rings; not rotor CFD."""
    source=trajectory(t*FPS+1)
    x=points[:,0]-source[0];y=points[:,1]-source[1]
    r=np.sqrt(x*x+y*y+.0225);z=np.maximum(points[:,2],0)
    strength=15*rotor_power(t)/(1+(max(source[2],0)/4.8)**2)
    radial=strength*(1-np.exp(-r/1.3))*np.exp(-r/13)*np.exp(-z/1.25)
    jet=np.zeros_like(points)
    jet[:,0]=radial*x/r+1.05;jet[:,1]=radial*y/r+.42
    jet[:,2]=strength*.17*np.exp(-((r-6.3)/2.8)**2)*np.exp(-z/2.4)-strength*.18*np.exp(-(r/3.5)**2)*np.minimum(z,1)
    for birth in np.arange(.55,min(t,7.3)+.001,SHED_INTERVAL):
        age=t-birth
        if age>4.6:continue
        src=trajectory(birth*FPS+1)
        xx=points[:,0]-src[0]-1.05*age;yy=points[:,1]-src[1]-.42*age
        rr=np.sqrt(xx*xx+yy*yy+.04);theta=np.arctan2(yy,xx)
        radius=6.2+4.0*age
        core=RING_CORE+.16*age
        zc=.48+.20*age
        dr=rr-radius-.25*np.sin(3*theta-.7*age)
        dz=z-zc
        asym=1+.28*np.sin(3*theta-.7*age)+.12*np.cos(5*theta+.4*age)
        amplitude=-2.2*rotor_power(birth)/(1+(max(src[2],0)/4.8)**2)*math.exp(-age/2.5)
        e=np.exp(-(dr*dr+dz*dz)/(core*core))*amplitude*asym
        ur=2*dz/(core*core)*e
        uz=(1/rr-2*dr/(core*core))*e
        jet[:,0]+=ur*xx/rr;jet[:,1]+=ur*yy/rr;jet[:,2]+=uz
    # Correlated residual eddies are advected with the ambient crosswind.
    jet[:,0]+=.35*np.sin((points[:,1]-.42*t)*.91+z*1.7)
    jet[:,1]+=.32*np.sin((points[:,0]-1.05*t)*1.13-z*1.3)
    jet[:,2]+=.20*np.sin((points[:,0]-1.05*t)*1.31+(points[:,1]-.42*t)*.73)*np.exp(-z/3)
    return jet


def value_noise(x,y,scale,seed=0):
    """Seeded continuous value noise, measured coordinates in metres."""
    x=np.asarray(x,dtype=np.float64)/scale;y=np.asarray(y,dtype=np.float64)/scale
    ix=np.floor(x);iy=np.floor(y);u=smooth5(x-ix);v=smooth5(y-iy)
    def h(a,b):
        q=np.sin(a*127.1+b*311.7+seed*19.19)*43758.5453
        return (q-np.floor(q))*2-1
    return (h(ix,iy)*(1-u)+h(ix+1,iy)*u)*(1-v)+(h(ix,iy+1)*(1-u)+h(ix+1,iy+1)*u)*v


def terrain_z(x,y):
    """One authored terrain shared by mesh, roots, slope tests and particle collisions."""
    x=np.asarray(x,dtype=np.float64);y=np.asarray(y,dtype=np.float64);r=np.sqrt(x*x+y*y)
    def ridge(cx,cy,wx,wy,height,angle):
        dx=x-cx;dy=y-cy;c=math.cos(angle);s=math.sin(angle)
        return height*np.exp(-((dx*c+dy*s)/wx)**2-((-dx*s+dy*c)/wy)**2)
    z=ridge(-47,59,48,20,7.3,-.28)+ridge(70,103,62,27,11.5,.35)
    z+=ridge(-65,190,90,38,22,-.23)+ridge(150,295,125,53,34,.32)
    z+=ridge(-170,440,180,60,66,-.12)+ridge(260,655,220,100,92,.26)
    z+=ridge(-14,-5,5.0,9.0,.45,-.35)-ridge(22,36,20,5,.65,.6)
    # Distinct medium relief and fine hummocks; amplitude grows beyond the pad.
    far=np.clip((r-35)/170,0,1)
    z+=(.20+2.3*far)*value_noise(x,y,13,31)
    z+=(.075+.48*far)*value_noise(x,y,3.3,72)+.038*value_noise(x,y,.7,103)
    return z*smooth5((r-6.8)/6.2)


def terrain_gradient(x,y):
    e=.08
    return np.column_stack(((terrain_z(x+e,y)-terrain_z(x-e,y))/(2*e),(terrain_z(x,y+e)-terrain_z(x,y-e))/(2*e)))


def sample_meadow(rng):
    # Correlated ecological patches plus within-patch clumps, stable seeded root IDs.
    centers=np.concatenate((rng.uniform((-27,-22),(30,30),(6000,2)),rng.uniform((-40,30),(45,75),(3000,2))))
    count=45
    xy=np.repeat(centers,count,axis=0)+rng.normal(0,.27,(len(centers)*count,2))
    r=np.linalg.norm(xy,axis=1)
    patch=np.clip(.43+.65*value_noise(xy[:,0],xy[:,1],4.8,19)+.24*value_noise(xy[:,0],xy[:,1],1.8,43),.035,.97)
    slope=np.linalg.norm(terrain_gradient(xy[:,0],xy[:,1]),axis=1)
    edge=np.clip((r-6.33)/1.1,0,1)
    keep=(rng.random(len(xy))<patch*edge*np.exp(-slope*1.3))
    xy=xy[keep];patch=patch[keep]
    # Asymmetric bank: dense, still spring-driven, no shrub wall across the pad.
    bank=rng.normal((-5.7,-7.4),(.65,1.25),(14000,2))
    bank=bank[np.linalg.norm(bank,axis=1)>7.1]
    xy=np.concatenate((xy,bank));n=len(xy)
    base=np.column_stack((xy,terrain_z(xy[:,0],xy[:,1])+.006)).astype(np.float32)
    species=rng.choice(3,n,p=[.38,.57,.05])
    lengths=np.choose(species,[rng.uniform(.08,.18,n),rng.uniform(.25,.55,n),rng.uniform(.5,.9,n)]).astype(np.float32)
    widths=rng.uniform(.003,.009,n).astype(np.float32)
    angles=rng.uniform(0,2*math.pi,n).astype(np.float32)
    return base,lengths,widths,angles,species


def deposit_mass(p,m,origin,voxel,shape):
    """One trilinear compact kernel, partition of unity, kg/m3; no Gaussian blur."""
    xyz=(p-origin)/voxel;ijk=np.floor(xyz).astype(np.int32);frac=xyz-ijk
    out=np.zeros(math.prod(shape),np.float32)
    for dx in (0,1):
      for dy in (0,1):
       for dz in (0,1):
        ii=ijk+np.array([dx,dy,dz]);w=m*np.prod(np.where(np.array([dx,dy,dz]),frac,1-frac),axis=1)
        ok=np.all((ii>=0)&(ii<np.array(shape)),axis=1)
        lin=(ii[ok,0]*shape[1]+ii[ok,1])*shape[2]+ii[ok,2]
        out+=np.bincount(lin,weights=w[ok],minlength=len(out)).astype(np.float32)
    return out.reshape(shape)/voxel**3


def bake_physics():
    import openvdb,hashlib
    CACHE.mkdir(parents=True,exist_ok=True);(CACHE/'dust').mkdir(exist_ok=True)
    rng=np.random.default_rng(81524)
    base,lengths,widths,angles,species=sample_meadow(rng);n=len(base)
    np.savez(CACHE/'grass_static.npz',base=base,lengths=lengths,widths=widths,angles=angles,species=species,root_ids=np.arange(n))
    grass=np.lib.format.open_memmap(CACHE/'grass_bend.npy',mode='w+',dtype='float32',shape=(FRAMES,n,2))
    bend=np.zeros((n,2),np.float32);bend_vel=np.zeros_like(bend)
    debris_count=1100;debris=np.lib.format.open_memmap(CACHE/'debris.npy',mode='w+',dtype='float32',shape=(FRAMES,debris_count,6))
    leaf_pos=np.zeros((debris_count,3),np.float32);leaf_vel=np.zeros_like(leaf_pos)
    leaf_rot=rng.uniform(-math.pi,math.pi,(debris_count,3)).astype(np.float32);leaf_spin=rng.uniform(-7,7,(debris_count,3)).astype(np.float32)
    ang=rng.uniform(0,2*math.pi,debris_count);rad=rng.uniform(5.9,8.4,debris_count)
    leaf_pos[:,0]=rad*np.cos(ang);leaf_pos[:,1]=rad*np.sin(ang);leaf_pos[:,2]=terrain_z(leaf_pos[:,0],leaf_pos[:,1])+.04
    release=rng.uniform(.6,4.5,debris_count);drag=rng.uniform(.8,2.1,(debris_count,1)).astype(np.float32)
    capacity=100000;pos=np.zeros((capacity,3),np.float32);vel=np.zeros_like(pos);mass=np.zeros(capacity,np.float32)
    rng.uniform(3.5,7.5,capacity) # Preserve the original random stream before new reservoir sampling.
    # Calibration guess: a 1 m2 test patch holds .70 kg of mobilizable fine sediment.
    gx,gy=np.meshgrid(np.arange(-12,12.1,.6),np.arange(-12,12.1,.6),indexing='ij')
    cells=np.column_stack((gx.ravel(),gy.ravel(),terrain_z(gx.ravel(),gy.ravel())+.08)).astype(np.float32)
    rr=np.linalg.norm(cells[:,:2],axis=1);cells=cells[(rr>6.45)&(rr<11.5)];rr=np.linalg.norm(cells[:,:2],axis=1)
    hetero=(.22+.78*(.5+.5*np.sin(cells[:,0]*1.3+np.cos(cells[:,1]*.8)))**2)
    reservoir=.70*.36*hetero*np.exp(-(rr-6.45)/3.5);initial=float(reservoir.sum())
    origin=np.array([-25,-21,-.2],np.float32);voxel=.20;shape=(270,240,48)
    substeps=12;dt=1/(FPS*substeps);tau=.020;omega=7.;cursor=0
    emitted=settled=escaped=0.;peak_speed=0.;records=[];started=time.monotonic()
    for frame in range(1,FRAMES+1):
        t=(frame-1)/FPS
        ground_air=airflow(cells,t);speed=np.linalg.norm(ground_air[:,:2],axis=1)
        rate=.35*reservoir*np.maximum((speed/2.8)**2-1,0)
        dm=np.minimum(reservoir,rate/FPS);reservoir-=dm;total=float(dm.sum())
        amount=min(500,capacity-cursor) if total>1.e-7 else 0
        if amount:
            ids=np.arange(cursor,cursor+amount);cursor+=amount
            pick=rng.choice(len(cells),amount,p=dm/dm.sum())
            pos[ids]=cells[pick];pos[ids,:2]+=rng.uniform(-.28,.28,(amount,2));pos[ids,2]=terrain_z(pos[ids,0],pos[ids,1])+rng.uniform(.03,.11,amount)
            vel[ids]=airflow(pos[ids],t)*.45;mass[ids]=total/amount;emitted+=total
        elif total:reservoir+=dm
        for step in range(substeps):
            ts=t+step*dt;active=mass>0;p=pos[active];v=vel[active];m=mass[active]
            air=airflow(p,ts);peak_speed=max(peak_speed,float(np.max(np.linalg.norm(air,axis=1))) if len(air) else 0)
            v+=(air-v)*(dt/tau);v[:,2]-=.08*dt/tau;p+=v*dt
            floor=terrain_z(p[:,0],p[:,1])+.025;hit=p[:,2]<floor
            p[hit,2]=floor[hit];v[hit,2]=np.maximum(0,-v[hit,2]*.15)
            # Real ground deposition and open-domain loss replace lifetime/global-opacity fading.
            land=hit&(np.linalg.norm(air[:,:2],axis=1)<1.3)
            settled+=float(m[land].sum());m[land]=0
            outside=np.any((p<origin+.001)|(p>origin+(np.array(shape)-2)*voxel),axis=1)
            escaped+=float(m[outside].sum());m[outside]=0
            pos[active]=p;vel[active]=v;mass[active]=m
            if step%3==0:
                force=airflow(base,ts)[:,:2];target=np.tanh(force/5.5)*.91
            bend_vel+=(49*(target-bend)-8.3*bend_vel)*dt;bend+=bend_vel*dt
            leaf_air=airflow(leaf_pos,ts);relative=leaf_air-leaf_vel
            # Finite aerodynamic response, with turbulent vertical velocity and plate lift.
            la=relative/.12;la[:,2]+=.26*np.sum(relative[:,:2]**2,axis=1)*np.exp(-np.maximum(leaf_pos[:,2],0)/2.2)-9.81
            released=(release<=ts)&(np.linalg.norm(leaf_air,axis=1)>2.0)
            la[~released]=0;leaf_vel+=la*dt;leaf_pos+=leaf_vel*dt
            floor=terrain_z(leaf_pos[:,0],leaf_pos[:,1])+.025;hit=leaf_pos[:,2]<floor
            leaf_pos[hit,2]=floor[hit];leaf_vel[hit,2]=np.maximum(0,-leaf_vel[hit,2]*.24);leaf_vel[hit,:2]*=.90
            leaf_rot[released]+=leaf_spin[released]*dt
        grass[frame-1]=bend;debris[frame-1,:,:3]=leaf_pos;debris[frame-1,:,3:]=leaf_rot
        valid=mass>0;p=pos[valid];m=mass[valid];density=deposit_mass(p,m,origin,voxel,shape)
        grid=openvdb.FloatGrid();grid.name='density';grid.gridClass=openvdb.GridClass.FOG_VOLUME
        transform=openvdb.createLinearTransform(voxelSize=voxel);transform.postTranslate(tuple(float(v) for v in origin));grid.transform=transform;grid.copyFromArray(density)
        openvdb.write(str(CACHE/'dust'/f'dust_{frame:04d}.vdb'),grids=[grid])
        radial=np.linalg.norm(p[:,:2],axis=1)
        hist=np.histogram(radial,bins=np.arange(0,40.5,.5),weights=m)[0]
        order=np.argsort(p[:,2]);cdf=np.cumsum(m[order]);q=np.interp(np.array([.1,.5,.9])*cdf[-1],cdf,p[order,2]).tolist() if len(m) else [0,0,0]
        record=dict(frame=frame,emission_kg=total,airborne_kg=float(m.sum()),grid_kg=float(density.sum(dtype=np.float64)*voxel**3),reservoir_kg=float(reservoir.sum()),emitted_kg=emitted,settled_kg=settled,escaped_kg=escaped,z_quantiles_m=q,radial_mass_kg=hist.tolist(),debris_above_20cm=int(np.sum(leaf_pos[:,2]-terrain_z(leaf_pos[:,0],leaf_pos[:,1])>.20)),checksum=hashlib.sha256(density.tobytes()).hexdigest()[:16])
        records.append(record)
        if frame in (48,80,120,160,180,200,225,240):np.savez(CACHE/f'upgraded_{frame:04d}.npz',positions=p,mass=m,density=density,origin=origin,voxel=voxel)
        if frame%24==0:print('PHYSICS',frame,'mass',round(float(m.sum()),3),'seconds',round(time.monotonic()-started,1),flush=True)
    grass.flush();debris.flush()
    report=dict(solver='Reduced-order advected vortex rings; Newton/drag dust and leaves; damped spring grass. NOT full rotor CFD.',seed=81524,frames=FRAMES,timestep=dt,substeps=substeps,tau_min=tau,spring_omega=omega,voxel_m=voxel,ring_core_m=RING_CORE,ring_shed_seconds=SHED_INTERVAL,peak_speed=peak_speed,cfl_displacement_voxels=peak_speed*dt/voxel,dt_limits=dict(cfl=.5*voxel/peak_speed,drag=.25*tau,spring=.2/omega),initial_reservoir_kg=initial,loading_guess_kg_m2=.70,grass_blades=n,airborne_debris=debris_count,cache=str(CACHE),seconds=time.monotonic()-started,records=records)
    (ROOT/'out/physics_audit.json').write_text(json.dumps(report,indent=2))


def material(name,color,metallic=0,rough=.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value = (*color,1)
    p.inputs['Metallic'].default_value = metallic
    p.inputs['Roughness'].default_value = rough
    return m


def finish(m,scale=160,strength=.12,distance=.006):
    n = m.node_tree.nodes
    l = m.node_tree.links
    noise = n.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = scale
    noise.inputs['Detail'].default_value = 3
    bump = n.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = strength
    bump.inputs['Distance'].default_value = distance
    l.new(noise.outputs['Fac'],bump.inputs['Height'])
    l.new(bump.outputs['Normal'],n.get('Principled BSDF').inputs['Normal'])
    return m


def mesh(name,vertices,faces,mat=None,parent=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices,[],faces)
    data.update()
    ob = bpy.data.objects.new(name,data)
    bpy.context.collection.objects.link(ob)
    if mat:
        data.materials.append(mat)
    if parent:
        ob.parent = parent
    return ob


def smooth(ob):
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def cube(name,loc,scale,mat,bevel=.04,parent=None):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    ob=bpy.context.object
    ob.name=name
    ob.dimensions=scale
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    ob.data.materials.append(mat)
    if bevel:
        mod=ob.modifiers.new('Machined edge radii','BEVEL')
        mod.width=bevel
        mod.segments=3
        mod=ob.modifiers.new('Weighted surface normals','WEIGHTED_NORMAL')
    ob.parent=parent
    return ob


def sphere(name,loc,scale,mat,parent=None,segments=32,rings=16):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments,ring_count=rings,location=loc)
    ob=bpy.context.object
    ob.name=name
    ob.scale=scale
    ob.data.materials.append(mat)
    ob.parent=parent
    smooth(ob)
    return ob


def tube(name,points,radius,mat,parent=None):
    data=bpy.data.curves.new(name,'CURVE')
    data.dimensions='3D'
    data.resolution_u=2
    data.bevel_depth=radius
    data.bevel_resolution=3
    spline=data.splines.new('POLY')
    spline.points.add(len(points)-1)
    for p,co in zip(spline.points,points):
        p.co=(*co,1)
    ob=bpy.data.objects.new(name,data)
    bpy.context.collection.objects.link(ob)
    ob.data.materials.append(mat)
    ob.parent=parent
    return ob


def cylinder(name,a,b,r,mat,parent=None,vertices=24):
    delta=Vector(b)-Vector(a)
    mid=(Vector(a)+Vector(b))*.5
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices,radius=r,depth=delta.length,location=mid)
    ob=bpy.context.object
    ob.name=name
    ob.rotation_euler=delta.to_track_quat('Z','Y').to_euler()
    ob.data.materials.append(mat)
    ob.parent=parent
    bevel=ob.modifiers.new('Rounded metal edges','BEVEL')
    bevel.width=min(.008,r*.1)
    bevel.segments=2
    smooth(ob)
    return ob


def text(name,body,loc,size,mat,parent=None,rotation=(math.pi/2,0,0)):
    data=bpy.data.curves.new(name,'FONT')
    data.body=body
    data.size=size
    data.extrude=.0007
    data.bevel_depth=.0002
    ob=bpy.data.objects.new(name,data)
    bpy.context.collection.objects.link(ob)
    ob.location=loc
    ob.rotation_euler=rotation
    data.materials.append(mat)
    ob.parent=parent
    return ob


def ring(name,center,radius,thickness,mat,parent=None,axis='Z'):
    pts=[]
    for i in range(65):
        a=2*math.pi*i/64
        if axis=='Y':
            p=(center[0]+radius*math.cos(a),center[1],center[2]+radius*math.sin(a))
        else:
            p=(center[0]+radius*math.cos(a),center[1]+radius*math.sin(a),center[2])
        pts.append(p)
    return tube(name,pts,thickness,mat,parent)


def setup_render(samples=64):
    scene=bpy.context.scene
    scene.render.engine='CYCLES'
    preferences=bpy.context.preferences.addons['cycles'].preferences
    preferences.compute_device_type='OPTIX'
    preferences.get_devices()
    for d in preferences.devices:
        d.use=d.type=='OPTIX'
    scene.cycles.device='GPU'
    scene.cycles.samples=samples
    scene.cycles.use_denoising=True
    scene.cycles.denoiser='OPTIX'
    scene.cycles.adaptive_threshold=.04
    scene.cycles.max_bounces=10
    scene.cycles.diffuse_bounces=4
    scene.cycles.glossy_bounces=5
    scene.cycles.transmission_bounces=8
    scene.cycles.transparent_max_bounces=32
    scene.cycles.volume_bounces=2
    scene.cycles.volume_step_rate=1.5
    scene.cycles.volume_preview_step_rate=1
    scene.render.resolution_x=1280
    scene.render.resolution_y=720
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.color_mode='RGB'
    scene.render.image_settings.color_depth='8'
    scene.render.fps=FPS
    scene.frame_start=1
    scene.frame_end=FRAMES
    scene.render.use_motion_blur=True
    scene.render.motion_blur_shutter=.72
    scene.view_settings.view_transform='AgX'
    scene.view_settings.look='AgX - Medium High Contrast'
    scene.view_settings.exposure=-.1
    scene.render.film_transparent=False
    scene.render.threads_mode='FIXED'
    scene.render.threads=8
    scene.render.use_persistent_data=True


def build_helicopter():
    red=finish(material('Rescue enamel • vermilion',(.55,.017,.022),.34,.255),180,.14,.002)
    white=finish(material('Ivory aviation enamel',(.84,.86,.83),.26,.27),190,.12,.0015)
    black=finish(material('Graphite composite',(.018,.024,.027),.3,.32),120,.2,.003)
    silver=finish(material('Brushed stainless fittings',(.38,.43,.46),.86,.28),210,.14,.001)
    rubber=finish(material('Rubber seals',(.007,.009,.011),0,.63),80,.25,.0015)
    glass=material('Laminated blue-grey cockpit glass',(.085,.17,.19),.08,.095)
    p=glass.node_tree.nodes.get('Principled BSDF')
    p.inputs['Transmission Weight'].default_value=.86
    p.inputs['IOR'].default_value=1.46
    p.inputs['Coat Weight'].default_value=.35
    p.inputs['Coat Roughness'].default_value=.055
    seatmat=finish(material('Seat fabric',(.055,.068,.079),0,.86),240,.35,.001)
    rescue_blue=material('Medic equipment blue',(.035,.11,.18),.04,.55)
    bpy.ops.object.empty_add(type='PLAIN_AXES')
    rig=bpy.context.object
    rig.name='RESCUE 07 • aircraft motion rig • metres'
    profile=np.array([[-3.05,.10,1.80,.17],[-2.92,.46,1.84,.46],[-2.65,.79,1.94,.77],[-2.2,.97,2.02,.97],[-1.4,1.05,2.05,1.06],[-.3,1.08,2.06,1.07],[.85,1.04,2.07,1.04],[1.65,.81,2.15,.84],[2.2,.44,2.22,.47],[2.42,.16,2.25,.22]])
    xs=np.linspace(profile[0,0],profile[-1,0],80)
    angles=np.linspace(0,2*math.pi,97)
    def surf(x,a,offset=0):
        ry,zc,rz=[np.interp(x,profile[:,0],profile[:,i]) for i in range(1,4)]
        return (float(x),float((ry+offset)*math.cos(a)),float(zc+(rz+offset)*math.sin(a)))
    vv=[surf(x,a) for x in xs for a in angles]
    ff=[]
    ids=[]
    for i in range(len(xs)-1):
        x=(xs[i]+xs[i+1])/2
        for j in range(96):
            a=(angles[j]+angles[j+1])/2
            ff.append((i*97+j,(i+1)*97+j,(i+1)*97+j+1,i*97+j+1))
            z=surf(x,a)[2]
            glazing=(x<-1.27 and .14<a<3.00) or (-.95<x<1.16 and ((2.38<a<3.01) or (.14<a<.76)))
            ids.append(2 if glazing else (1 if 1.69<z<2.04 else 0))
    fus=mesh('Precision lofted cabin • glazed shell',vv,ff,red,rig)
    fus.data.materials.append(white)
    fus.data.materials.append(glass)
    for poly,index in zip(fus.data.polygons,ids):
        poly.material_index=index
        poly.use_smooth=True
    solid=fus.modifiers.new('Aviation skin thickness','SOLIDIFY')
    solid.thickness=.006
    # Windshield seals and curved center pillars follow the actual lofted skin.
    for a in [.14,math.pi/2,3.00]:
        tube('Continuous windshield mullion',[surf(x,a,.016) for x in np.linspace(-2.96,-1.26,35)],.027,rubber,rig)
        tube('Painted windshield cap',[surf(x,a,.025) for x in np.linspace(-2.94,-1.28,35)],.014,white,rig)
    for x in [-2.93,-1.27]:
        tube('Windshield perimeter',[surf(x,a,.018) for a in np.linspace(.14,3.00,48)],.025,rubber,rig)
    for a0,a1 in [(2.38,3.01),(.14,.76)]:
        for x in [-.95,.12,1.16]:
            tube('Door window vertical gasket',[surf(x,a,.018) for a in np.linspace(a0,a1,16)],.025,rubber,rig)
        for a in [a0,a1]:
            tube('Door window horizontal gasket',[surf(x,a,.018) for x in np.linspace(-.95,1.16,35)],.027,rubber,rig)
    # Door and service panel outlines, fine rivet lines and flush handles.
    for side in [-1,1]:
        a0,a1=(1.95,4.1) if side==-1 else (-.96,1.15)
        outline=[]
        outline += [surf(-1.05,a,.024) for a in np.linspace(a0,a1,24)]
        outline += [surf(x,a1,.024) for x in np.linspace(-1.05,1.32,24)]
        outline += [surf(1.32,a,.024) for a in np.linspace(a1,a0,24)]
        outline += [surf(x,a0,.024) for x in np.linspace(1.32,-1.05,24)]
        tube('Sliding rescue cabin door seam',outline,.007,rubber,rig)
        for x in [-.95,1.22]:
            for z in [1.48,2.42]:
                sphere('Door hinge bolt',(x,side*1.005,z),(.028,.012,.025),silver,rig,12,8)
        cube('Recessed door handle',(.68,side*1.09,1.83),(.26,.025,.043),silver,.012,rig)
        tube('Sliding door lower rail',[(-.85,side*1.02,1.33),(1.53,side*.81,1.37)],.016,silver,rig)
    # A linked mesh for hundreds of millimetre-scale flush rivet heads.
    source=sphere('Flush rivet master',(0,0,-20),(.008,.004,.008),silver,None,8,4)
    for side in [-1,1]:
        for x in np.arange(-1.12,1.35,.11):
            for a in ([3.39,4.0] if side==-1 else [-.26,-.86]):
                ob=bpy.data.objects.new('Cabin skin rivet',source.data)
                bpy.context.collection.objects.link(ob)
                ob.location=surf(float(x),a,.023)
                ob.scale=source.scale
                ob.parent=rig
        for x in [-1.12,1.35]:
            for a in np.linspace(2.01,4.1,26):
                ob=bpy.data.objects.new('Door edge rivet',source.data)
                bpy.context.collection.objects.link(ob)
                ob.location=surf(x,a,.022)
                ob.scale=source.scale
                ob.parent=rig
    bpy.data.objects.remove(source,do_unlink=True)
    # Front and rear cabin contents remain visible through real transmission glass.
    floor=cube('Cabin non-slip floor',(-.4,0,1.18),(3.6,1.62,.07),black,.03,rig)
    for y in [-.46,.46]:
        cube('Pilot seat cushion',(-1.45,y,1.57),(.68,.55,.16),seatmat,.11,rig)
        back=cube('Pilot sculpted seat back',(-1.06,y,1.98),(.18,.57,.78),seatmat,.11,rig)
        back.rotation_euler[1]=-.13
        cube('Pilot headrest',(-1.07,y,2.48),(.18,.32,.21),seatmat,.075,rig)
        for yy in [y-.14,y+.14]:
            tube('Safety shoulder harness',[(-1.19,yy,2.43),(-1.22,yy,2.05),(-1.49,yy,1.67)],.024,black,rig)
        cylinder('Cyclic control column',(-1.8,y,1.4),(-1.95,y,1.8),.026,black,rig)
    console=cube('Instrument console',(-2.15,0,1.88),(.58,1.27,.33),black,.065,rig)
    console.rotation_euler[1]=-.22
    monitor=material('Avionics dim green displays',(.02,.15,.13),.1,.27)
    mp=monitor.node_tree.nodes.get('Principled BSDF')
    mp.inputs['Emission Color'].default_value=(.018,.14,.1,1)
    mp.inputs['Emission Strength'].default_value=.55
    for y in [-.35,.05,.40]:
        display=cube('Glass flight display',(-2.15,y,2.06),(.28,.29,.015),monitor,.012,rig)
        for k in range(4):
            cube('LCD flight data line',(-2.18+k*.044,y,2.07),(.017,.20,.002),white,.001,rig)
    for y in [-.52,.52]:
        cube('Cabin rear seat',(.62,y,1.55),(.65,.45,.18),seatmat,.08,rig)
        cube('Cabin rear backrest',(.95,y,1.94),(.16,.45,.65),seatmat,.08,rig)
    cube('Medical equipment case',(.3,.12,1.42),(1.08,.55,.40),rescue_blue,.055,rig)
    cube('Medical case lid',(.3,.12,1.65),(1.09,.56,.035),silver,.01,rig)
    cylinder('Oxygen cylinder',(1.14,.24,1.24),(1.14,.24,2.06),.115,white,rig)
    # Side graphics, rescue cross, serial, caution legends.
    text('Rescue identity','RESCUE',(-.70,-1.047,1.77),.29,red,rig)
    text('Aircraft serial','D-HRSQ',(-.83,-.954,1.40),.14,white,rig)
    text('Emergency access legend','EMERGENCY  /  MEDICAL',(-.78,-1.049,2.12),.067,white,rig)
    cube('Rescue cross horizontal',(1.50,-.828,2.24),(.35,.012,.11),white,.006,rig)
    cube('Rescue cross vertical',(1.50,-.829,2.24),(.11,.012,.35),white,.006,rig)
    # Twin turbine cowlings, grille louvers, exhausts and service panel fastening.
    for side in [-1,1]:
        sphere('Twin turbine engine nacelle',(.57,side*.53,3.02),(1.25,.39,.38),red,rig)
        sphere('Dark engine inlet',(-.52,side*.54,3.12),(.26,.32,.24),black,rig)
        for i in range(6):
            cylinder('Engine intake grille',(-.69,side*.54-.23+i*.09,3.02),(-.66,side*.54-.23+i*.09,3.27),.011,silver,rig)
        for i in range(9):
            x=.45+i*.105
            cube('Engine cowling cooling louver',(x,side*.875,3.06),(.055,.018,.22),black,.008,rig)
        cylinder('Titanium exhaust sleeve',(1.36,side*.50,3.04),(1.94,side*.54,3.0),.17,silver,rig)
        cylinder('Soot-lined exhaust opening',(1.94,side*.54,3.0),(1.949,side*.54,3.0),.142,black,rig)
        for x in [-.2,.5,1.25]:
            sphere('Cowling quarter turn fastener',(x,side*.865,3.18),(.019,.009,.019),silver,rig,12,8)
    # Tapered tail boom, high stabilizer and a real spinning tail rotor.
    sections=[(1.65,2.33,.41),(2.7,2.54,.33),(4.3,2.77,.24),(5.9,3.06,.17),(7.4,3.36,.12),(7.7,3.42,.09)]
    verts=[]
    faces=[]
    for x,z,r in sections:
        for j in range(40):
            a=2*math.pi*j/40
            verts.append((x,r*math.cos(a),z+r*math.sin(a)))
    for i in range(len(sections)-1):
        for j in range(40):
            faces.append((i*40+j,(i+1)*40+j,(i+1)*40+(j+1)%40,i*40+(j+1)%40))
    boom=smooth(mesh('Tapered monocoque tail boom',verts,faces,white,rig))
    boom.data.materials.append(red)
    for p in boom.data.polygons:
        if p.center.x>6:
            p.material_index=1
    for x,z,r in sections[1:-1]:
        tube('Tail section joint',[(x,r*1.03*math.cos(a),z+r*1.03*math.sin(a)) for a in np.linspace(0,2*math.pi,49)],.006,rubber,rig)
    text('Tail rescue call sign','AIR RESCUE', (3.3,-.254,2.80),.16,red,rig)
    text('Tail number','07',(5.76,-.174,3.13),.17,red,rig)
    outline=[(6.7,3.1),(7.6,3.22),(8.15,4.93),(7.72,5.12),(7.24,4.53)]
    vv=[(x,y,z) for y in [-.085,.085] for x,z in outline]
    ff=[tuple(range(4,-1,-1)),tuple(range(5,10))]+[(i,(i+1)%5,(i+1)%5+5,i+5) for i in range(5)]
    fin=mesh('Swept vertical tail fin',vv,ff,white,rig)
    mod=fin.modifiers.new('Airfoil edge radius','BEVEL');mod.width=.045;mod.segments=3
    cube('Red fin tip',(7.76,0,4.94),(.53,.19,.23),red,.04,rig)
    for side in [-1,1]:
        vv=[(5.4,side*.1,3.01),(6.25,side*.1,3.08),(6.05,side*1.50,3.12),(5.66,side*1.55,3.10)]
        stab=mesh('Horizontal stabilizer',vv,[(0,1,2,3)],red,rig)
        sol=stab.modifiers.new('Stabilizer airfoil thickness','SOLIDIFY');sol.thickness=.05
    # Tubular skid landing gear, skid shoes, braces and tow hooks.
    for side in [-1,1]:
        points=[(-3.02,side*1.19,.60),(-2.87,side*1.19,.34),(-2.56,side*1.19,.24),(-1.4,side*1.19,.22),(0,side*1.19,.22),(1.58,side*1.19,.24),(2.1,side*1.19,.31)]
        tube('Curved tubular landing skid',points,.067,silver,rig)
        for x in [-1.45,1.02]:
            tube('Skid cross tube strut',[(x,side*.72,1.38),(x+.08,side*.89,.89),(x+.12,side*1.19,.31)],.060,silver,rig)
            cube('Skid ground wear shoe',(x,side*1.19,.161),(.46,.15,.025),black,.01,rig)
            cube('Strut fuselage fairing',(x,side*.74,1.32),(.20,.18,.17),white,.055,rig)
    sphere('Under-nose searchlight gimbal',(-2.24,0,.99),(.23,.23,.20),white,rig)
    cylinder('Searchlight lens',(-2.37,-.12,.99),(-2.44,-.16,.97),.13,glass,rig)
    tube('VHF blade antenna',[(1.13,0,3.42),(1.34,0,3.96)],.025,black,rig)
    tube('Nose pitot tube',[(-2.80,-.51,1.66),(-3.27,-.51,1.66)],.015,silver,rig)
    cylinder('Main rotor mast',(0,0,3.12),(0,0,3.89),.083,silver,rig)
    ring('Lower swashplate',(0,0,3.50),.29,.045,silver,rig)
    ring('Upper swashplate',(0,0,3.63),.25,.028,black,rig)
    for a in np.linspace(0,2*math.pi,5)[:-1]:
        cylinder('Pitch control pushrod',(.24*math.cos(a),.24*math.sin(a),3.5),(.34*math.cos(a),.34*math.sin(a),3.89),.015,silver,rig)
    rotor=bpy.data.objects.new('Main rotor • 4 articulated blades • integrated RPM',None)
    bpy.context.collection.objects.link(rotor)
    rotor.parent=rig
    rotor.location=(0,0,3.94)
    cylinder('Rotor head',(0,0,-.04),(0,0,.12),.23,silver,rotor)
    yellow=material('Rotor warning tips',(.82,.55,.06),.12,.37)
    for blade in range(4):
        a=blade*math.pi/2
        raw=[(.27,-.10,.02),(.55,-.15,.04),(4.55,-.12,-.08),(5.08,-.055,-.15),(5.10,.10,-.11),(.62,.19,.065)]
        vv=[(x*math.cos(a)-y*math.sin(a),x*math.sin(a)+y*math.cos(a),z) for x,y,z in raw]
        ob=mesh('Main rotor aerofoil blade',vv,[(0,1,2,3,4,5)],black,rotor)
        sol=ob.modifiers.new('Composite blade thickness','SOLIDIFY');sol.thickness=.018
        tube('Blade leading edge',[(.6*math.cos(a)-.15*math.sin(a),.6*math.sin(a)+.15*math.cos(a),.065),(4.6*math.cos(a)-.1*math.sin(a),4.6*math.sin(a)+.1*math.cos(a),-.10)],.012,silver,rotor)
        tip=[(x*math.cos(a)-y*math.sin(a),x*math.sin(a)+y*math.cos(a),z+.012) for x,y,z in [(4.86,-.07,-.125),(5.08,-.055,-.15),(5.1,.1,-.11),(4.86,.10,-.10)]]
        mesh('High visibility rotor blade tip',tip,[(0,1,2,3)],yellow,rotor)
    tail=bpy.data.objects.new('Tail rotor • mechanically geared spin',None)
    bpy.context.collection.objects.link(tail)
    tail.parent=rig
    tail.location=(7.42,-.24,3.45)
    cylinder('Tail rotor axle',(7.42,-.10,3.45),(7.42,-.34,3.45),.065,silver,rig)
    sphere('Tail rotor central hub',(0,-.02,0),(.12,.08,.12),silver,tail)
    for blade in range(4):
        a=blade*math.pi/2
        raw=[(.1,-.06),(.76,-.06),(.80,.07),(.15,.10)]
        v=[(x*math.cos(a)-z*math.sin(a),-.04,x*math.sin(a)+z*math.cos(a)) for x,z in raw]
        ob=mesh('Tail rotor blade',v,[(0,1,2,3)],black,tail)
        sol=ob.modifiers.new('Tail blade thickness','SOLIDIFY');sol.thickness=.018
    # Dense linear angular keys permit correct subframe rotation during motion blur.
    main_angle=0.0
    tail_angle=0.0
    for f in range(0,FRAMES+3):
        rpm=125+355*min(1,max(0,f/73))**1.2
        main_angle+=rpm*2*math.pi/60/FPS
        tail_angle+=rpm*5.1*2*math.pi/60/FPS
        rotor.rotation_euler.z=main_angle
        rotor.keyframe_insert(data_path='rotation_euler',index=2,frame=f)
        tail.rotation_euler.y=-tail_angle
        tail.keyframe_insert(data_path='rotation_euler',index=1,frame=f)
    for ob in [rotor,tail]:
        for curve in ob.animation_data.action.fcurves:
            for key in curve.keyframe_points:
                key.interpolation='LINEAR'
    for f in [1,48,72,96,125,155,185,210,240]:
        lift=climb(f)
        rig.location=(max(0,(f-80)/160)*2.5,max(0,(f-95)/145)*3.8,lift)
        rig.rotation_euler=(math.radians(1.1)*min(lift/3,1),-math.radians(3.5)*min(lift/4,1),math.radians(1.8)*min(lift/6,1))
        rig.keyframe_insert('location',frame=f)
        rig.keyframe_insert('rotation_euler',frame=f)
    # Navigation lights and a small physically lit cockpit practical.
    for x,y,z,color in [(-.6,-1.08,2.2,(1,.025,.015)),(-.6,1.08,2.2,(.03,1,.1)),(7.9,0,4.95,(1,.12,.035))]:
        m=material('Navigation lens',color,.1,.15)
        p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Emission Color'].default_value=(*color,1);p.inputs['Emission Strength'].default_value=3
        sphere('Navigation lamp',(x,y,z),(.036,.028,.032),m,rig,16,8)
    rig['Length_m']=11.2
    rig['Rotor_diameter_m']=10.2
    rig['Main_rotor_RPM_range']='125–480'
    rig['Tail_gear_ratio']=5.1
    return rig


def build_landscape():
    dirt=finish(material('Meadow loam and dry margin',(.15,.19,.061),0,.93),95,.45,.025)
    n=dirt.node_tree.nodes;l=dirt.node_tree.links;p=n.get('Principled BSDF')
    coord=n.new('ShaderNodeTexCoord')
    noise=n.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=.29;noise.inputs['Detail'].default_value=5
    l.new(coord.outputs['Object'],noise.inputs['Vector'])
    ramp=n.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position=.22;ramp.color_ramp.elements[0].color=(.045,.065,.017,1)
    ramp.color_ramp.elements[1].position=.82;ramp.color_ramp.elements[1].color=(.28,.32,.092,1)
    l.new(noise.outputs['Fac'],ramp.inputs['Fac'])
    length=n.new('ShaderNodeVectorMath');length.operation='LENGTH';l.new(coord.outputs['Object'],length.inputs[0])
    margin=n.new('ShaderNodeMapRange');margin.inputs['From Min'].default_value=6.1;margin.inputs['From Max'].default_value=8.6
    l.new(length.outputs['Value'],margin.inputs['Value'])
    mix=n.new('ShaderNodeMixRGB');mix.inputs[1].default_value=(.24,.17,.083,1)
    l.new(margin.outputs['Result'],mix.inputs[0]);l.new(ramp.outputs['Color'],mix.inputs[2]);l.new(mix.outputs[0],p.inputs['Base Color'])
    v=[];f=[];size=141
    for j in range(size):
        y=-95+j*2.3
        for i in range(size):
            x=-161+i*2.3
            z=terrain_z(x,y)
            if y>50:
                z+=((y-50)/165)**1.6*(7+4*math.sin(x*.039)+2*math.sin(x*.081))
            v.append((x,y,z-.015))
    for j in range(size-1):
        for i in range(size-1):
            a=j*size+i;f.append((a,a+1,a+size+1,a+size))
    smooth(mesh('Continuous rolling meadow • 320 metre vista',v,f,dirt))
    concrete=finish(material('Weathered cast helipad concrete',(.36,.37,.34),0,.81),130,.7,.008)
    n=concrete.node_tree.nodes;l=concrete.node_tree.links;p=n.get('Principled BSDF')
    tex=n.new('ShaderNodeTexNoise');tex.inputs['Scale'].default_value=3.5;tex.inputs['Detail'].default_value=5
    ramp=n.new('ShaderNodeValToRGB');ramp.color_ramp.elements[0].color=(.17,.18,.16,1);ramp.color_ramp.elements[1].color=(.43,.44,.40,1)
    l.new(tex.outputs['Fac'],ramp.inputs[0]);l.new(ramp.outputs[0],p.inputs['Base Color'])
    bpy.ops.mesh.primitive_cylinder_add(vertices=160,radius=6.3,depth=.11,location=(0,0,.045))
    pad=bpy.context.object;pad.name='12.6 m diameter reinforced concrete landing pad';pad.data.materials.append(concrete)
    bevel=pad.modifiers.new('Eroded rounded slab edge','BEVEL');bevel.width=.045;bevel.segments=3
    paint=finish(material('Worn ivory helipad paint',(.71,.72,.62),0,.83),160,.4,.002)
    # Worn paint is geometry at actual surface height with subtly irregular boundaries.
    ring('Landing perimeter paint',(0,0,.104),5.55,.064,paint)
    for x in [-1.1,1.1]:
        cube('Helipad H upright',(x,0,.103),(.24,3.1,.005),paint,.004)
    cube('Helipad H crossbar',(0,0,.104),(2.4,.24,.006),paint,.003)
    groove=material('Expansion joint aggregate',(.075,.078,.065),0,.96)
    for x in [-3.12,3.12]:
        span=math.sqrt(6.2**2-x*x)
        tube('Slab expansion joint',[(x,-span,.104),(x,span,.104)],.010,groove)
    for y in [-3.12,3.12]:
        span=math.sqrt(6.2**2-y*y)
        tube('Slab expansion joint',[(-span,y,.104),(span,y,.104)],.010,groove)
    metal=finish(material('Oxidized helipad iron',(.12,.14,.13),.55,.65),100,.4,.003)
    for a in np.linspace(0,2*math.pi,5)[:-1]:
        x,y=4.7*math.cos(a),4.7*math.sin(a)
        cube('Flush tie-down recess',(x,y,.106),(.22,.32,.012),groove,.025)
        ring('Helipad tie-down steel eye',(x,y,.117),.070,.013,metal)
    # Weathered chips and gravel soften the concrete/earth contact.
    rng=np.random.default_rng(145)
    rock=finish(material('Warm field gravel',(.26,.23,.15),0,.88),35,.45,.015)
    for i in range(140):
        a=rng.uniform(0,2*math.pi);r=rng.uniform(6.19,7.5);x,y=r*math.cos(a),r*math.sin(a)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1,radius=1,location=(x,y,terrain_z(x,y)+.025))
        ob=bpy.context.object;ob.name='Broken aggregate at soft pad margin';ob.scale=(rng.uniform(.025,.1),rng.uniform(.025,.09),rng.uniform(.012,.04));ob.data.materials.append(rock)
    # Grass ribbons are one shared deforming mesh. Wind follows the cached spring solver.
    data=np.load(CACHE/'grass_static.npz')
    base=data['base'];lengths=data['lengths'];widths=data['widths'];angles=data['angles']
    v=grass_vertices(base,lengths,widths,angles,np.zeros((len(base),2),np.float32))
    faces=[]
    for i in range(len(base)):
        k=i*7;faces.extend([(k,k+1,k+3,k+2),(k+2,k+3,k+5,k+4),(k+4,k+5,k+6)])
    grassmat=[]
    for name,c in [('Olive grass',(.13,.21,.039)),('Fresh grass',(.19,.31,.047)),('Dry grass',(.34,.28,.098)),('Shadow grass',(.054,.10,.019))]:
        m=material(name,c,0,.76)
        p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Subsurface Weight'].default_value=.12;p.inputs['Subsurface Radius'].default_value=(.12,.2,.06)
        n=m.node_tree.nodes;l=m.node_tree.links
        tc=n.new('ShaderNodeTexCoord');noise=n.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=7
        l.new(tc.outputs['Object'],noise.inputs['Vector'])
        ramp=n.new('ShaderNodeValToRGB');ramp.color_ramp.elements[0].color=(*(a*.48 for a in c),1);ramp.color_ramp.elements[1].color=(*(a*1.5 for a in c),1)
        l.new(noise.outputs['Fac'],ramp.inputs[0]);l.new(ramp.outputs[0],p.inputs['Base Color'])
        grassmat.append(m)
    ob=mesh('Wind-responsive meadow • simulated elastic grass',v.tolist(),faces,grassmat[0])
    for m in grassmat[1:]:ob.data.materials.append(m)
    for i,p in enumerate(ob.data.polygons):p.material_index=int((i//3*17)%11>=7)+int((i//3*23)%19==0)*2
    ob['physics_cache']=str(CACHE/'grass_bend.npy')
    # Fine foreground seed heads form an asymmetric shallow-focus parallax layer.
    seedmat=material('Golden seed heads',(.33,.24,.08),0,.85)
    for i in range(180):
        x=rng.uniform(-12,10);y=rng.uniform(-19,-9)
        if x*x+y*y<48:continue
        z=terrain_z(x,y);height=rng.uniform(.5,1.0)
        stem=tube('Foreground meadow seed stem',[(x,y,z),(x+.08,y+.04,z+height*.65),(x+.15,y+.1,z+height)],.004,grassmat[2])
        for j in range(4):
            sphere('Feathered meadow seed cluster',(x+.13,y+.09,z+height-j*.04),(.021,.018,.057),seedmat,None,8,4)
    # Distant wooded layers are open silhouettes, leaving the centre vista unobstructed.
    bark=finish(material('Distant tree bark',(.079,.069,.039),0,.92),8,.6,.04)
    leaf=finish(material('Distant oak foliage',(.063,.10,.030),0,.91),6,.4,.05)
    for i in range(40):
        x=rng.uniform(-110,110);y=rng.uniform(57,122)
        ground=terrain_z(x,y)+((y-50)/165)**1.6*(7+4*math.sin(x*.039)+2*math.sin(x*.081))
        height=rng.uniform(3,7)
        cylinder('Vista oak trunk',(x,y,ground),(x,y,ground+height*.7),height*.035,bark,None,8)
        for j in range(15):
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1,radius=1,location=(x+rng.normal(0,height*.21),y+rng.normal(0,height*.20),ground+height*.72+rng.normal(0,height*.13)))
            ob=bpy.context.object;ob.name='Irregular distant oak crown';ob.scale=(height*.24,height*.22,height*.21);ob.data.materials.append(leaf)
    # Tiny instanced loose grass and leaf pieces, driven by drag/gravity/collision.
    positions=np.load(CACHE/'debris.npy',mmap_mode='r')[0]
    vv=[];ff=[]
    for i in range(len(positions)):
        s=rng.uniform(.018,.06)
        vv.extend([(0,-s*.3,0),(s*.85,0,s*.10),(0,s*.3,0),(-s*.85,0,-s*.08)])
        ff.append((i*4,i*4+1,i*4+2,i*4+3))
    loose=mesh('Simulated airborne grass and leaves',vv,ff,grassmat[2])
    loose['physics_cache']=str(CACHE/'debris.npy')
    np.save(CACHE/'debris_local.npy',np.array(vv,np.float32))


def grass_vertices(base,lengths,widths,angles,bend):
    n=len(base)
    v=np.empty((n,7,3),np.float32)
    side=np.column_stack((np.cos(angles),np.sin(angles),np.zeros(n)))
    tangent=np.column_stack((-np.sin(angles),np.cos(angles),np.zeros(n)))
    displacement=np.column_stack((bend,np.zeros(n)))
    amp=np.linalg.norm(bend,axis=1)
    for index,(fraction,sign) in enumerate([(0,-1),(0,1),(.38,-1),(.38,1),(.76,-1),(.76,1),(1,0)]):
        v[:,index,:]=base
        v[:,index,:]+=side*(widths*(1-fraction)*sign)[:,None]
        v[:,index,:]+=displacement*(lengths*fraction**1.65)[:,None]
        v[:,index,:]+=tangent*(lengths*.17*fraction**2)[:,None]
        v[:,index,2]+=lengths*fraction*np.sqrt(np.maximum(.1,1-amp**2*.58))
    return v.reshape(-1,3)


_PHYSICS={}


def load_physics():
    if _PHYSICS:
        return
    data=np.load(CACHE/'grass_static.npz')
    for key in ['base','lengths','widths','angles']:_PHYSICS[key]=data[key]
    _PHYSICS['grass']=np.load(CACHE/'grass_bend.npy',mmap_mode='r')
    _PHYSICS['debris']=np.load(CACHE/'debris.npy',mmap_mode='r')
    _PHYSICS['debris_local']=np.load(CACHE/'debris_local.npy').reshape(-1,4,3)


@persistent if bpy else lambda x:x
def update_physics(scene):
    load_physics()
    frame=min(FRAMES,max(1,scene.frame_current))-1
    ob=bpy.data.objects.get('Wind-responsive meadow • simulated elastic grass')
    if ob:
        v=grass_vertices(_PHYSICS['base'],_PHYSICS['lengths'],_PHYSICS['widths'],_PHYSICS['angles'],_PHYSICS['grass'][frame])
        ob.data.vertices.foreach_set('co',v.ravel())
        ob.data.update()
    for plant in bpy.data.objects:
        if 'root_id' in plant:
            idx=plant['root_id'];bend=_PHYSICS['grass'][frame,idx];plant.rotation_euler=(float(-bend[1]*.65),float(bend[0]*.65),0)
    loose=bpy.data.objects.get('Simulated airborne grass and leaves')
    if loose:
        data=_PHYSICS['debris'][frame]
        angle=data[:,3:]
        # Rodrigues rotations apply the numerically integrated leaf angular motion.
        v=_PHYSICS['debris_local'].copy()
        for axis in [0,1,2]:
            a,b=(axis+1)%3,(axis+2)%3
            c=np.cos(angle[:,axis])[:,None];s=np.sin(angle[:,axis])[:,None]
            va,vb=v[:,:,a].copy(),v[:,:,b].copy()
            v[:,:,a]=va*c-vb*s;v[:,:,b]=va*s+vb*c
        v+=data[:,:3,None].transpose(0,2,1)
        loose.data.vertices.foreach_set('co',v.ravel())
        loose.data.update()


def build_atmosphere():
    world=bpy.data.worlds.new('Golden hour • cool open-sky ambient')
    bpy.context.scene.world=world
    world.use_nodes=True
    n=world.node_tree.nodes;l=world.node_tree.links
    bg=n.get('Background');bg.inputs['Strength'].default_value=.26
    sky=n.new('ShaderNodeTexSky');sky.sky_type='NISHITA';sky.sun_disc=False;sky.sun_elevation=math.radians(7);sky.sun_rotation=math.radians(142);sky.altitude=.12;sky.air_density=1.1;sky.dust_density=1.5
    l.new(sky.outputs['Color'],bg.inputs['Color'])
    # Supplied indoor HDRI was audited but the exterior shot uses a procedural sky.
    sun=bpy.data.lights.new('Low amber sun • 3800 K','SUN');sun.energy=3.3;sun.angle=math.radians(1.8);sun.color=(1,.71,.42)
    ob=bpy.data.objects.new(sun.name,sun);bpy.context.collection.objects.link(ob);ob.rotation_euler=(math.radians(79),math.radians(-18),math.radians(-138))
    fill=bpy.data.lights.new('Cool sky soft fill','AREA');fill.energy=1500;fill.color=(.50,.68,1);fill.shape='DISK';fill.size=16
    ob=bpy.data.objects.new(fill.name,fill);bpy.context.collection.objects.link(ob);ob.location=(-5,-7,12);ob.rotation_euler=(Vector((0,0,2))-ob.location).to_track_quat('-Z','Y').to_euler()
    vol=bpy.data.volumes.new('Advected dust density • quarter metre voxels')
    vol.filepath=str(CACHE/'dust'/'dust_0001.vdb')
    vol.is_sequence=True;vol.frame_start=1;vol.frame_duration=FRAMES;vol.sequence_mode='CLIP'
    ob=bpy.data.objects.new('Rotor downwash • physically advected VDB dust',vol);bpy.context.collection.objects.link(ob)
    m=bpy.data.materials.new('Sunlit mineral dust • soft multi-scale extinction');m.use_nodes=True
    n=m.node_tree.nodes;l=m.node_tree.links;n.clear()
    out=n.new('ShaderNodeOutputMaterial');pv=n.new('ShaderNodeVolumePrincipled')
    pv.inputs['Color'].default_value=(.49,.36,.22,1);pv.inputs['Anisotropy'].default_value=.52;pv.inputs['Density Attribute'].default_value=''
    attr=n.new('ShaderNodeAttribute');attr.attribute_name='density'
    noise=n.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=3.0;noise.inputs['Detail'].default_value=4;noise.inputs['Roughness'].default_value=.72
    tc=n.new('ShaderNodeTexCoord');l.new(tc.outputs['Object'],noise.inputs['Vector'])
    mapping=n.new('ShaderNodeMapRange');mapping.inputs['To Min'].default_value=.48;mapping.inputs['To Max'].default_value=1.0;l.new(noise.outputs['Fac'],mapping.inputs['Value'])
    mul=n.new('ShaderNodeMath');mul.operation='MULTIPLY';l.new(attr.outputs['Fac'],mul.inputs[0]);l.new(mapping.outputs['Result'],mul.inputs[1])
    density=n.new('ShaderNodeMath');density.operation='MULTIPLY';density.inputs[1].default_value=3.2;l.new(mul.outputs[0],density.inputs[0]);l.new(density.outputs[0],pv.inputs['Density'])
    l.new(pv.outputs['Volume'],out.inputs['Volume']);vol.materials.append(m)
    haze=bpy.data.materials.new('Distance haze • subtle cool aerial extinction');haze.use_nodes=True
    n=haze.node_tree.nodes;l=haze.node_tree.links;n.clear()
    out=n.new('ShaderNodeOutputMaterial');pv=n.new('ShaderNodeVolumePrincipled');pv.inputs['Density'].default_value=.00075;pv.inputs['Color'].default_value=(.62,.72,.82,1);pv.inputs['Anisotropy'].default_value=.25;l.new(pv.outputs['Volume'],out.inputs['Volume'])
    cube('Open atmospheric depth',(0,80,36),(420,460,90),haze,0)


def build_camera():
    scene=bpy.context.scene
    bpy.ops.object.empty_add(location=(0,0,2.05))
    focus=bpy.context.object;focus.name='Cabin optical focus'
    for f,z in [(1,2.05),(100,2.65),(170,4.5),(240,2.25)]:
        focus.location=(.4,0,z);focus.keyframe_insert('location',frame=f)
    bpy.ops.object.camera_add(location=(-12,-21,1.15))
    cam=bpy.context.object;cam.name='Cinema camera • low lateral dolly'
    cam.data.lens=39
    cam.data.sensor_width=36
    cam.data.dof.use_dof=True
    cam.data.dof.focus_object=focus
    cam.data.dof.aperture_fstop=4.2
    cam.data.dof.aperture_blades=7
    for f,loc,target in [(1,(-12,-21,1.15),(1.0,0,2.65)),(240,(-8.5,-19.1,1.48),(1.8,.3,2.90))]:
        cam.location=loc;cam.rotation_euler=(Vector(target)-cam.location).to_track_quat('-Z','Y').to_euler();cam.keyframe_insert('location',frame=f);cam.keyframe_insert('rotation_euler',frame=f)
    for fc in cam.animation_data.action.fcurves:
        for key in fc.keyframe_points:key.interpolation='LINEAR'
    scene.camera=cam


def build_scene(samples):
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    setup_render(samples)
    bake_physics()
    rig=build_helicopter()
    build_landscape()
    build_atmosphere()
    build_camera()
    scene=bpy.context.scene
    scene['Physics']='3D Newtonian dust/debris advection, rotor wall-jet forces, gravity/drag/ground collision, damped spring grass. Four substeps/frame.'
    scene['Cache_directory']=str(CACHE)
    scene['Shot']='10 seconds, 24 fps, low golden-hour dolly; spool, skid unloading, progressive climb, residual dust.'
    bpy.app.handlers.frame_change_pre.append(update_physics)
    # Reloadable scene handler for interactive opening of scene.blend.
    handler=bpy.data.texts.new('cached_physics_loader.py')
    handler.write("import runpy, bpy\nns=runpy.run_path("+repr(str(ROOT/'make_scene.py'))+")\nfn=ns['update_physics']\nbpy.app.handlers.frame_change_pre.append(fn)\nfn(bpy.context.scene)\n")
    handler.use_module=True
    scene.frame_set(1)
    audit={}
    for name in ['Precision lofted cabin • glazed shell','Tapered monocoque tail boom','12.6 m diameter reinforced concrete landing pad','Wind-responsive meadow • simulated elastic grass']:
        ob=bpy.data.objects.get(name)
        audit[name]=dict(dimensions_m=list(ob.dimensions),origin=list(ob.location),vertices=len(ob.data.vertices),materials=[m.name for m in ob.data.materials])
    audit['provided_asset']=dict(path=HDR,usage='Audited indoor HDRI, procedural outdoor sky selected',read_only=True)
    audit['objects']=len(bpy.data.objects)
    audit['cache']=str(CACHE)
    (ROOT/'out'/'asset_audit.json').write_text(json.dumps(audit,indent=2))
    scene.render.filepath=str(ROOT/'out'/'frames'/'')
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'out'/'scene.blend'))
    print('SCENE_READY',json.dumps(audit),flush=True)


def render_frames(options):
    bpy.ops.wm.open_mainfile(filepath=str(ROOT/'out'/'scene.blend'))
    setup_render(options.samples)
    if update_physics not in bpy.app.handlers.frame_change_pre:bpy.app.handlers.frame_change_pre.append(update_physics)
    scene=bpy.context.scene
    folder=ROOT/options.folder;folder.mkdir(parents=True,exist_ok=True)
    frames=[]
    for part in options.frames.split(','):
        if '-' in part:
            start,end=map(int,part.split('-'));frames.extend(range(start,end+1))
        else:frames.append(int(part))
    for f in frames:
        scene.frame_set(f)
        scene.render.filepath=str(folder/f'{f:04d}.png')
        start=time.monotonic()
        bpy.ops.render.render(write_still=True)
        print('FRAME_DONE',f,'seconds',round(time.monotonic()-start,2),flush=True)


def pipeline(options):
    """Resume the current approved scene and render only missing delivery frames."""
    import cv2
    CACHE.mkdir(parents=True, exist_ok=True)
    env=os.environ.copy();env['TMPDIR']=str(CACHE)
    command=[BLENDER,'-b','-t','8','--python-exit-code','1','-P',str(ROOT/'make_scene.py'),'--']
    rebuilt=not (ROOT/'out/scene.blend').exists()
    if rebuilt:
        import shutil
        shutil.copy2(ROOT/'out/aircraft_base.blend',ROOT/'out/scene.blend')
        subprocess.run(command+['repair_cache'],cwd=ROOT,env=env,check=True)
        for stage in ['aircraft','aircraft1','aircraft2']:
            subprocess.run(command+[stage],cwd=ROOT,env=env,check=True)
    elif not all((CACHE/'dust'/f'dust_{f:04d}.vdb').exists() for f in range(1,241)) or not all((CACHE/p).exists() for p in ('grass_bend.npy','debris.npy','debris_local.npy','grass_static.npz')):
        subprocess.run(command+['repair_cache'],cwd=ROOT,env=env,check=True)
    folder=ROOT/'out/frames';folder.mkdir(parents=True,exist_ok=True)
    missing=[]
    for f in range(1,241):
        p=folder/f'{f:04d}.png'
        im=cv2.imread(str(p)) if p.exists() else None
        if im is None or im.shape!=(720,1280,3):missing.append(f)
    if missing:
        chunks=[missing[i::options.workers] for i in range(options.workers)]
        env['RENDER_SAMPLES']=str(options.samples)
        subprocess.run(['@ARGUS_PYTHON@',str(ROOT/'render_batch.py'),'out/frames','render']+[','.join(map(str,c)) for c in chunks if c],cwd=ROOT,env=env,check=True)
    from finalize_delivery import finalize
    finalize(options.samples,options.workers)


def refine_scene(iteration):
    bpy.ops.wm.open_mainfile(filepath=str(ROOT/'out'/'scene.blend'))
    scene = bpy.context.scene
    if iteration == 1:
        bake_physics()
        data = np.load(CACHE/'grass_static.npz')
        vertices = grass_vertices(data['base'], data['lengths'], data['widths'], data['angles'], np.zeros((len(data['base']),2),np.float32))
        blade_count = len(data['base'])
        faces = []
        for i in range(blade_count):
            k = i*7
            faces.extend([(k,k+1,k+3,k+2),(k+2,k+3,k+5,k+4),(k+4,k+5,k+6)])
        grass = bpy.data.objects['Wind-responsive meadow • simulated elastic grass']
        materials = list(grass.data.materials)
        old = grass.data
        replacement = bpy.data.meshes.new('Dense fine spring-driven meadow')
        replacement.from_pydata(vertices.tolist(),[],faces)
        for m in materials:
            replacement.materials.append(m)
        indices = np.repeat(np.random.default_rng(118).choice(4,blade_count,p=[.45,.35,.14,.06]),3).astype(np.int32)
        replacement.polygons.foreach_set('material_index',indices)
        grass.data = replacement
        bpy.data.meshes.remove(old)
        for name in ['Precision lofted cabin • glazed shell','Tapered monocoque tail boom']:
            bpy.data.objects[name].data.flip_normals()
        glassmat = bpy.data.materials['Laminated blue-grey cockpit glass']
        p = glassmat.node_tree.nodes.get('Principled BSDF')
        p.inputs['Base Color'].default_value = (.022,.053,.066,1)
        p.inputs['Roughness'].default_value = .075
        for ob in bpy.data.objects:
            if ob.name.startswith('Foreground meadow seed stem'):
                ob.hide_render = True
            if ob.name.startswith('Feathered meadow seed cluster'):
                ob.hide_render = True
        # Shared high-detail ragged crown topology replaces coarse polygons.
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3,radius=1)
        template = bpy.context.object
        template.name = 'Fine oak crown topology master'
        for vertex in template.data.vertices:
            co = vertex.co
            noise = math.sin(co.x*21+co.z*8)*math.sin(co.y*19-co.x*11)
            vertex.co *= 1+.15*noise+.06*math.sin(co.z*47+co.y*13)
        for poly in template.data.polygons:
            poly.use_smooth = True
        template.data.materials.append(bpy.data.materials['Distant oak foliage'])
        for ob in list(bpy.data.objects):
            if ob.name.startswith('Irregular distant oak crown'):
                ob.data = template.data
                ob.location.y += 47
                ob.location.z += 2.0
            if ob.name.startswith('Vista oak trunk'):
                ob.location.y += 47
                ob.location.z += 2.0
        bpy.data.objects.remove(template,do_unlink=True)
        leafmat = bpy.data.materials['Distant oak foliage']
        finish(leafmat,70,.9,.12)
        dust = bpy.data.materials['Sunlit mineral dust • soft multi-scale extinction']
        volume = next(n for n in dust.node_tree.nodes if n.type=='PRINCIPLED_VOLUME')
        volume.inputs['Density Attribute'].default_value = ''
        density = [n for n in dust.node_tree.nodes if n.type=='MATH'][-1]
        density.inputs[1].default_value = 3.2
        # Side text sits beyond the curved skin, preventing decal z-fighting.
        ob = bpy.data.objects['Rescue identity']
        ob.location = (-.80,-1.106,1.78)
        ob.data.materials.clear()
        ob.data.materials.append(bpy.data.materials['Graphite composite'])
        ob.data.size = .25
        bpy.data.objects['Emergency access legend'].hide_render = True
        for ob in bpy.data.objects:
            if 'rotor' in ob.name.lower() or 'blade' in ob.name.lower():
                ob.cycles.motion_steps = 5
        cam = scene.camera
        cam.animation_data_clear()
        cam.data.lens = 43
        cam.data.dof.aperture_fstop = 3.6
        for f,loc,target in [(1,(-9,-17,1.04),(1.3,0,2.5)),(240,(-6.2,-15.8,1.28),(2.1,.5,2.7))]:
            cam.location = loc
            cam.rotation_euler = (Vector(target)-cam.location).to_track_quat('-Z','Y').to_euler()
            cam.keyframe_insert('location',frame=f)
            cam.keyframe_insert('rotation_euler',frame=f)
        for curve in cam.animation_data.action.fcurves:
            for key in curve.keyframe_points:
                key.interpolation = 'LINEAR'
        scene.world.node_tree.nodes.get('Background').inputs['Strength'].default_value = .19
        bpy.data.lights['Low amber sun • 3800 K'].energy = 4.5
        bpy.data.lights['Low amber sun • 3800 K'].color = (1,.64,.32)
        bpy.data.lights['Cool sky soft fill'].energy = 700
        scene.view_settings.exposure = -.35
        # Concrete aggregate uses metre-space variation rather than slab-wide bands.
        cm = bpy.data.materials['Weathered cast helipad concrete']
        nodes = cm.node_tree.nodes
        coord = nodes.new('ShaderNodeTexCoord')
        for node in nodes:
            if node.type == 'TEX_NOISE':
                cm.node_tree.links.new(coord.outputs['Object'],node.inputs['Vector'])
                if node.inputs['Scale'].default_value > 100:
                    node.inputs['Scale'].default_value = 85
        scene['Lookdev_refinement_1'] = 'Fine dense spring grass, corrected VDB density, fine distant oak topology, cockpit normals, closer low camera and warm/cool contrast.'
    else:
        bake_physics()
        data = np.load(CACHE/'grass_static.npz')
        static = {k:data[k].copy() for k in data.files}
        foreground = np.linalg.norm(static['base'][:,:2]-np.array([-8.8,-12.5]),axis=1)<1.1
        static['lengths'][foreground] *= 1.65
        static['widths'][foreground] *= .6
        np.savez(CACHE/'grass_static.npz',**static)
        rig = bpy.data.objects['RESCUE 07 • aircraft motion rig • metres']
        rig.animation_data_clear()
        for f in [1,48,72,96,125,155,185,210,240]:
            lift = climb(f)
            rig.location = (max(0,(f-80)/160)*2.5,max(0,(f-95)/145)*3.8,lift)
            rig.rotation_euler = (math.radians(1.1)*min(max(lift,0)/3,1),-math.radians(3.5)*min(max(lift,0)/4,1),math.radians(1.8)*min(max(lift,0)/6,1))
            rig.keyframe_insert('location',frame=f)
            rig.keyframe_insert('rotation_euler',frame=f)
        def hill(x,y):
            return terrain_z(x,y)+max(0,(y-50)/165)**1.6*(7+4*math.sin(x*.039)+2*math.sin(x*.081))
        for ob in bpy.data.objects:
            if ob.name.startswith('Irregular distant oak crown') or ob.name.startswith('Vista oak trunk'):
                x,y = ob.location.x,ob.location.y
                ob.location.z += hill(x,y)-hill(x,y-47)-2.0
        dust = bpy.data.materials['Sunlit mineral dust • soft multi-scale extinction']
        volume = next(n for n in dust.node_tree.nodes if n.type=='PRINCIPLED_VOLUME')
        volume.inputs['Color'].default_value = (.64,.51,.34,1)
        volume.inputs['Anisotropy'].default_value = .38
        [n for n in dust.node_tree.nodes if n.type=='MATH'][-1].inputs[1].default_value = 1.25
        hm = bpy.data.materials['Distance haze • subtle cool aerial extinction']
        next(n for n in hm.node_tree.nodes if n.type=='PRINCIPLED_VOLUME').inputs['Density'].default_value = .00032
        cam = scene.camera
        cam.animation_data_clear()
        cam.data.dof.aperture_fstop = 2.8
        for f,loc,target in [(1,(-9,-17,1.04),(1.3,0,2.85)),(240,(-6.2,-15.8,1.28),(2.1,.5,3.25))]:
            cam.location = loc
            cam.rotation_euler = (Vector(target)-cam.location).to_track_quat('-Z','Y').to_euler()
            cam.keyframe_insert('location',frame=f)
            cam.keyframe_insert('rotation_euler',frame=f)
        for curve in cam.animation_data.action.fcurves:
            for key in curve.keyframe_points:
                key.interpolation = 'LINEAR'
        light = bpy.data.objects['Low amber sun • 3800 K']
        light.rotation_euler.z = math.radians(-110)
        light.data.color = (1,.72,.44)
        light.data.energy = 4.2
        scene.view_settings.exposure = -.2
        for name in ['Rescue enamel • vermilion','Ivory aviation enamel']:
            mat = bpy.data.materials[name]
            p = mat.node_tree.nodes.get('Principled BSDF')
            p.inputs['Metallic'].default_value = .08
            p.inputs['Roughness'].default_value = .32
            p.inputs['Coat Weight'].default_value = .3
            p.inputs['Coat Roughness'].default_value = .16
            noise = mat.node_tree.nodes.new('ShaderNodeTexNoise')
            noise.inputs['Scale'].default_value = 95
            mapping = mat.node_tree.nodes.new('ShaderNodeMapRange')
            mapping.inputs['To Min'].default_value = .27
            mapping.inputs['To Max'].default_value = .41
            mat.node_tree.links.new(noise.outputs['Fac'],mapping.inputs['Value'])
            mat.node_tree.links.new(mapping.outputs['Result'],p.inputs['Roughness'])
        scene['Lookdev_refinement_2'] = 'Thinner feathered dust, aerodynamic leaf lift, later climb exit, grounded tree contacts, wind-driven foreground clump, dielectric paint wear and stronger warm directional key.'
        setup_render(48)
    if update_physics not in bpy.app.handlers.frame_change_pre:
        bpy.app.handlers.frame_change_pre.append(update_physics)
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'out'/'scene.blend'))
    print('REFINEMENT_SAVED',iteration,flush=True)


def repair_cache():
    """Restore the exact deterministic simulation and relink only this shot's RAM disk."""
    bpy.ops.wm.open_mainfile(filepath=str(ROOT/'out'/'scene.blend'))
    bake_physics()
    # Recover the existing leaf rest geometry by undoing its cached frame-one transform.
    loose=bpy.data.objects['Simulated airborne grass and leaves']
    coords=np.empty(len(loose.data.vertices)*3,np.float32)
    loose.data.vertices.foreach_get('co',coords)
    v=coords.reshape(-1,4,3)
    state=np.load(CACHE/'debris.npy',mmap_mode='r')[0]
    v-=state[:,:3,None].transpose(0,2,1)
    for axis in [2,1,0]:
        a,b=(axis+1)%3,(axis+2)%3
        c=np.cos(-state[:,3+axis])[:,None];s=np.sin(-state[:,3+axis])[:,None]
        va,vb=v[:,:,a].copy(),v[:,:,b].copy()
        v[:,:,a]=va*c-vb*s;v[:,:,b]=va*s+vb*c
    np.save(CACHE/'debris_local.npy',v.reshape(-1,3))
    for vol in bpy.data.volumes:vol.filepath=str(CACHE/'dust/dust_0001.vdb')
    for ob in bpy.data.objects:
        if 'physics_cache' in ob:ob['physics_cache']=str(CACHE/Path(ob['physics_cache']).name)
    scene=bpy.context.scene;scene['Cache_directory']=str(CACHE)
    handler=bpy.data.texts.get('cached_physics_loader.py');handler.clear()
    handler.write("import runpy, bpy\nns=runpy.run_path("+repr(str(ROOT/'make_scene.py'))+")\nfn=ns['update_physics']\nbpy.app.handlers.frame_change_pre.append(fn)\nfn(bpy.context.scene)\n")
    bpy.app.handlers.frame_change_pre.clear();bpy.app.handlers.frame_change_pre.append(update_physics)
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'out/scene.blend'))


def lighting_repair(iteration=1):
    bpy.ops.wm.open_mainfile(filepath=str(ROOT/'out/scene.blend'))
    scene=bpy.context.scene
    sun=bpy.data.objects['Low amber sun • 3800 K']
    elevation=math.radians(7 if iteration==1 else 11);azimuth=math.radians(105 if iteration==1 else 60)
    toward=Vector((math.cos(elevation)*math.cos(azimuth),math.cos(elevation)*math.sin(azimuth),math.sin(elevation)))
    sun.rotation_euler=(-toward).to_track_quat('-Z','Y').to_euler()
    sun.data.energy=5.0 if iteration==1 else 7.0;sun.data.angle=math.radians(.6);sun.data.color=(1,.72,.46) if iteration==1 else (1,.76,.50)
    sky=next(n for n in scene.world.node_tree.nodes if n.type=='TEX_SKY')
    sky.sky_type='NISHITA';sky.sun_disc=False;sky.sun_elevation=elevation;sky.sun_rotation=azimuth
    sky.air_density=1.0;sky.dust_density=.6;sky.ozone_density=1.0
    scene.world.node_tree.nodes.get('Background').inputs['Strength'].default_value=.12 if iteration==1 else .14
    bpy.data.lights['Cool sky soft fill'].energy=0 if iteration==1 else 400
    # Keep sky visible at its physical strength. No emission or grading compensation.
    haze=bpy.data.objects['Open atmospheric depth']
    haze.location=(0,135,36);haze.dimensions=(420,350,90)
    mat=haze.data.materials[0];n=mat.node_tree.nodes;l=mat.node_tree.links;n.clear()
    out=n.new('ShaderNodeOutputMaterial');scatter=n.new('ShaderNodeVolumeScatter')
    scatter.inputs['Color'].default_value=(.66,.78,1,1)
    scatter.inputs['Anisotropy'].default_value=.25
    geo=n.new('ShaderNodeNewGeometry');sep=n.new('ShaderNodeSeparateXYZ');l.new(geo.outputs['Position'],sep.inputs[0])
    ramp=n.new('ShaderNodeMapRange');ramp.clamp=True;ramp.interpolation_type='SMOOTHSTEP'
    ramp.inputs['From Min'].default_value=18;ramp.inputs['From Max'].default_value=110
    ramp.inputs['To Min'].default_value=0;ramp.inputs['To Max'].default_value=.00125
    l.new(sep.outputs['Y'],ramp.inputs['Value'])
    noise=n.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=.028;noise.inputs['Detail'].default_value=3;noise.inputs['Roughness'].default_value=.65
    l.new(geo.outputs['Position'],noise.inputs['Vector'])
    mod=n.new('ShaderNodeMapRange');mod.inputs['To Min'].default_value=.65;mod.inputs['To Max'].default_value=1.15;l.new(noise.outputs['Fac'],mod.inputs['Value'])
    mul=n.new('ShaderNodeMath');mul.operation='MULTIPLY';l.new(ramp.outputs['Result'],mul.inputs[0]);l.new(mod.outputs['Result'],mul.inputs[1]);l.new(mul.outputs[0],scatter.inputs['Density']);l.new(scatter.outputs[0],out.inputs['Volume'])
    dust=bpy.data.materials['Sunlit mineral dust • soft multi-scale extinction']
    pv=next(n for n in dust.node_tree.nodes if n.type=='PRINCIPLED_VOLUME');pv.inputs['Anisotropy'].default_value=.4
    scene['Lighting_repair']='Aligned SUN and Nishita sky; distance-ramped bounded scattering; preserved VDB density, exposure and all animation.'
    scene['haze_calibration']='sigma max 0.00125 /m; representative 120 m distant path tau approximately 0.15 before ramp/noise; zero haze for world y <= 18m.'
    setup_render(64)
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'out/scene.blend'))


def diagnostic(options):
    from bpy_extras.object_utils import world_to_camera_view
    bpy.ops.wm.open_mainfile(filepath=str(ROOT/'out/scene.blend'))
    setup_render(options.samples)
    scene=bpy.context.scene
    bpy.app.handlers.frame_change_pre.clear();bpy.app.handlers.frame_change_pre.append(update_physics)
    scene.frame_set(96)
    variant=options.variant
    if variant.startswith('test'):
        azimuth=math.radians(float(variant[4:]));elevation=math.radians(11)
        toward=Vector((math.cos(elevation)*math.cos(azimuth),math.cos(elevation)*math.sin(azimuth),math.sin(elevation)))
        sun=bpy.data.objects['Low amber sun • 3800 K'];sun.rotation_euler=(-toward).to_track_quat('-Z','Y').to_euler();sun.data.energy=7;sun.data.color=(1,.76,.50)
        sky=next(n for n in scene.world.node_tree.nodes if n.type=='TEX_SKY');sky.sun_elevation=elevation;sky.sun_rotation=azimuth
        scene.world.node_tree.nodes.get('Background').inputs['Strength'].default_value=.14
        bpy.data.lights['Cool sky soft fill'].energy=300
    elif variant.startswith('aniso'):
        dust=bpy.data.materials['Sunlit mineral dust • soft multi-scale extinction']
        next(n for n in dust.node_tree.nodes if n.type=='PRINCIPLED_VOLUME').inputs['Anisotropy'].default_value=float(variant[5:])
    else:
        # Identical horizontal Lambertian targets: one receives direct sun, one a controlled shadow.
        mat=bpy.data.materials.new('Diagnostic neutral 18 percent diffuse');mat.use_nodes=True
        n=mat.node_tree.nodes;l=mat.node_tree.links;n.clear();out=n.new('ShaderNodeOutputMaterial');bs=n.new('ShaderNodeBsdfDiffuse');bs.inputs['Color'].default_value=(.18,.18,.18,1);l.new(bs.outputs[0],out.inputs['Surface'])
        centers=[Vector((-3.8,-3.1,.125)),Vector((-2.8,-3.1,.125))]
        for i,p in enumerate(centers):cube('Diagnostic neutral '+str(i),p,(.65,.65,.008),mat,0)
        sun=bpy.data.objects['Low amber sun • 3800 K'];direction=sun.rotation_euler.to_quaternion()@Vector((0,0,1))
        blocker=cube('Diagnostic solar occluder',centers[1]+direction*3,(1.2,1.2,.02),mat,0)
        blocker.visible_camera=False;blocker.visible_diffuse=False;blocker.visible_glossy=False
        if variant in ('sun','sky','combined'):
            bpy.data.objects['Open atmospheric depth'].hide_render=True
            bpy.data.objects['Rotor downwash • physically advected VDB dust'].hide_render=True
        if variant=='hazeoff':bpy.data.objects['Open atmospheric depth'].hide_render=True
        if variant=='sun':
            scene.world.node_tree.nodes.get('Background').inputs['Strength'].default_value=0
            bpy.data.lights['Cool sky soft fill'].energy=0
        if variant=='sky':sun.data.energy=0
    folder=ROOT/options.folder;folder.mkdir(exist_ok=True,parents=True)
    scene.render.filepath=str(folder/(variant+'.png'))
    start=time.monotonic();bpy.ops.render.render(write_still=True)
    scene.render.image_settings.file_format='OPEN_EXR';scene.render.image_settings.color_mode='RGBA';scene.render.image_settings.color_depth='32'
    exr=CACHE/(variant+'_linear.exr');bpy.data.images['Render Result'].save_render(str(exr),scene=scene)
    im=bpy.data.images.load(str(exr),check_existing=False);pixels=np.array(im.pixels[:],np.float32).reshape(720,1280,4)
    report={'variant':variant,'seconds':time.monotonic()-start,'exposure':scene.view_settings.exposure}
    if not variant.startswith(('aniso','test')):
        values=[];uvs=[]
        for p in centers:
            uv=world_to_camera_view(scene,scene.camera,p);x=int(uv.x*1280);y=int(uv.y*720)
            rgb=pixels[y-2:y+3,x-4:x+5,:3].mean((0,1));values.append(float(rgb@np.array([.2126,.7152,.0722])));uvs.append([x,720-y])
        report.update(patch_luminance=values,patch_ratio=values[0]/max(values[1],1e-8),patch_pixel_centers=uvs)
    (folder/(variant+'.json')).write_text(json.dumps(report,indent=2));print('DIAGNOSTIC',report,flush=True)


def key_trajectory(rig):
    rig.animation_data_clear()
    for f in range(0,FRAMES+3):
        rig.location=trajectory(f)
        attitude=float(smooth5(((f-1)/FPS-5.5)/2.0))
        rig.rotation_euler=(math.radians(1.1)*attitude,math.radians(3.5)*attitude,math.radians(-2)*attitude)
        rig.keyframe_insert('location',frame=f);rig.keyframe_insert('rotation_euler',frame=f)
    # Cubic Hermite handles use the trajectory derivatives; subframe blur follows the C2 path.
    for curve in rig.animation_data.action.fcurves:
        keys=curve.keyframe_points
        for i,key in enumerate(keys):
            key.interpolation='BEZIER';key.handle_left_type='FREE';key.handle_right_type='FREE'
            slope=(keys[min(i+1,len(keys)-1)].co.y-keys[max(i-1,0)].co.y)/(2 if 0<i<len(keys)-1 else 1)
            key.handle_left=(key.co.x-1/3,key.co.y-slope/3);key.handle_right=(key.co.x+1/3,key.co.y+slope/3)


def audit_flight(scene,rig):
    from bpy_extras.object_utils import world_to_camera_view
    obs=[]
    for ob in bpy.data.objects:
        parent=ob.parent
        while parent and parent!=rig:parent=parent.parent
        if parent==rig and ob.type=='MESH':obs.append(ob)
    rows=[];errors=[]
    for f in range(1,241):
        scene.frame_set(f)
        if f>=145 or f in (1,48,80,120):
            projected=[world_to_camera_view(scene,scene.camera,ob.matrix_world@Vector(c)) for ob in obs for c in ob.bound_box]
            lo=[min(p[i] for p in projected) for i in (0,1)];hi=[max(p[i] for p in projected) for i in (0,1)]
            rows.append(dict(frame=f,min=lo,max=hi,visible=hi[0]>0 and lo[0]<1 and hi[1]>0 and lo[1]<1))
        for sub in (.18,.50,.82):
            scene.frame_set(f,subframe=sub);errors.append(float(np.max(np.abs(np.array(rig.location)-trajectory(f+sub)))))
    report=dict(trajectory='C2 quintic Hermite, sampled every frame with derivative handles',bounds=rows,first_fully_exited_frame=next((r['frame'] for r in rows if r['frame']>145 and not r['visible']),None),max_subframe_position_error_m=max(errors))
    (ROOT/'out/flight_audit.json').write_text(json.dumps(report,indent=2));scene.frame_set(1)
    print('FLIGHT',report['first_fully_exited_frame'],report['max_subframe_position_error_m'],flush=True)


def track_departure_camera(scene):
    cam=scene.camera
    cam.animation_data_clear()
    focus=bpy.data.objects['Cabin optical focus'];focus.animation_data_clear()
    for f in range(0,243):
        u=(f-1)/239
        loc=Vector((-9+2.8*u,-17+1.2*u,1.04+.24*u))
        target=Vector((1.3+.8*u,.5*u,2.85+.4*u+2.5*float(smooth5((f-85)/100))*(1-float(smooth5((f-185)/45)))))
        cam.location=loc;cam.rotation_euler=(target-loc).to_track_quat('-Z','Y').to_euler()
        cam.keyframe_insert('location',frame=f);cam.keyframe_insert('rotation_euler',frame=f)
        flight=trajectory(f);follow=1-float(smooth5((f-190)/40))
        focus.location=(flight[0]*follow,flight[1]*follow,2.05+flight[2]*follow)
        focus.keyframe_insert('location',frame=f)
    for ob in [cam,focus]:
        for curve in ob.animation_data.action.fcurves:
            for key in curve.keyframe_points:key.interpolation='LINEAR'


def upgrade_scene():
    bpy.ops.wm.open_mainfile(filepath=str(ROOT/'out/preserved_scene.blend'))
    bpy.app.handlers.frame_change_pre.clear()
    scene=bpy.context.scene
    # Recover the seeded original fragment rest shapes before replacing the old bake.
    loose=bpy.data.objects['Simulated airborne grass and leaves']
    coords=np.empty(len(loose.data.vertices)*3,np.float32);loose.data.vertices.foreach_get('co',coords)
    v=coords.reshape(-1,4,3).copy();state=np.load(CACHE/'debris.npy',mmap_mode='r')[0].copy()
    v-=state[:,:3,None].transpose(0,2,1)
    for axis in [2,1,0]:
        a,b=(axis+1)%3,(axis+2)%3;c=np.cos(-state[:,3+axis])[:,None];ss=np.sin(-state[:,3+axis])[:,None]
        va,vb=v[:,:,a].copy(),v[:,:,b].copy();v[:,:,a]=va*c-vb*ss;v[:,:,b]=va*ss+vb*c
    np.save(CACHE/'debris_local.npy',v.reshape(-1,3))
    rig=bpy.data.objects['RESCUE 07 • aircraft motion rig • metres'];key_trajectory(rig);track_departure_camera(scene);audit_flight(scene,rig)
    bake_physics()
    for vol in bpy.data.volumes:
        vol.filepath=str(CACHE/'dust/dust_0001.vdb');vol.is_sequence=True;vol.frame_start=1;vol.frame_duration=240;vol.sequence_mode='CLIP'
        vol.velocity_unit='SECOND';vol.velocity_scale=1.0
    for ob in bpy.data.objects:
        if 'physics_cache' in ob:ob['physics_cache']=str(CACHE/Path(ob['physics_cache']).name)
    scene['Cache_directory']=str(CACHE);scene['Physics']='Seed 81524; finite heterogeneous sediment reservoirs; advected streamfunction vortices; Newton/drag with 12 SI substeps; spring grass. Reduced-order model, not full rotor CFD.'
    scene['Optical_conversion']='density kg/m3; approved optical multiplier 1.25 retained; artistic scattering conversion, not measured mineral optics'
    handler=bpy.data.texts.get('cached_physics_loader.py');handler.clear()
    handler.write("import runpy,bpy\nns=runpy.run_path("+repr(str(ROOT/'make_scene.py'))+")\nfn=ns['update_physics']\nbpy.app.handlers.frame_change_pre.append(fn)\nfn(bpy.context.scene)\n")
    handler.use_module=True
    setup_render(64);bpy.app.handlers.frame_change_pre.append(update_physics);scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'out/scene.blend'))


def authored_terrain_mesh():
    xs=np.unique(np.concatenate((np.arange(-1100,-160,12),np.arange(-160,-45,2),np.arange(-45,46,.42),np.arange(46,180,2),np.arange(180,1101,12))))
    ys=np.unique(np.concatenate((np.arange(-180,-30,3),np.arange(-30,66,.42),np.arange(66,240,2),np.arange(240,1401,10))))
    xx,yy=np.meshgrid(xs,ys);zz=terrain_z(xx,yy)
    verts=np.column_stack((xx.ravel(),yy.ravel(),zz.ravel()))
    w=len(xs);h=len(ys);a=(np.arange(h-1)[:,None]*w+np.arange(w-1)).ravel()
    faces=np.column_stack((a,a+1,a+w+1,a+w))
    ob=bpy.data.objects['Continuous rolling meadow • 320 metre vista']
    old=ob.data;me=bpy.data.meshes.new('Authored ridges swale hummocks • single evaluated surface');me.from_pydata(verts.tolist(),[],faces.tolist());me.update()
    for m in old.materials:me.materials.append(m)
    ob.data=me;bpy.data.meshes.remove(old);smooth(ob)
    ob['terrain_function']='terrain_z; identical to grass roots and collision heights'
    ob['layers']='Elongated authored landforms; 13 m and 3.3 m relief; .7 m hummocks'
    return ob


def terrain_palette():
    anchor=bpy.data.objects.get('Terrain metre coordinates')
    if not anchor:
        anchor=bpy.data.objects.new('Terrain metre coordinates',None);bpy.context.collection.objects.link(anchor)
    mat=bpy.data.materials['Meadow loam and dry margin'];n=mat.node_tree.nodes;l=mat.node_tree.links;n.clear()
    out=n.new('ShaderNodeOutputMaterial');p=n.new('ShaderNodeBsdfPrincipled');p.inputs['Roughness'].default_value=.93;l.new(p.outputs[0],out.inputs['Surface'])
    tc=n.new('ShaderNodeTexCoord');tc.object=anchor
    noise=n.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=1/4.8;noise.inputs['Detail'].default_value=4;l.new(tc.outputs['Object'],noise.inputs['Vector'])
    ramp=n.new('ShaderNodeValToRGB');ramp.color_ramp.elements[0].position=.22;ramp.color_ramp.elements[0].color=(.032,.052,.019,1)
    ramp.color_ramp.elements[1].position=.78;ramp.color_ramp.elements[1].color=(.19,.16,.062,1)
    e=ramp.color_ramp.elements.new(.5);e.color=(.085,.115,.034,1)
    l.new(noise.outputs['Fac'],ramp.inputs['Fac']);l.new(ramp.outputs['Color'],p.inputs['Base Color'])
    fine=n.new('ShaderNodeTexNoise');fine.inputs['Scale'].default_value=55;fine.inputs['Detail'].default_value=3;l.new(tc.outputs['Object'],fine.inputs['Vector'])
    bump=n.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.32;bump.inputs['Distance'].default_value=.012;l.new(fine.outputs['Fac'],bump.inputs['Height']);l.new(bump.outputs[0],p.inputs['Normal'])
    for name in ['Olive grass','Fresh grass','Dry grass','Shadow grass']:
        m=bpy.data.materials[name]
        for node in m.node_tree.nodes:
            if node.type=='TEX_COORD':node.object=anchor
            if node.type=='TEX_NOISE':node.inputs['Scale'].default_value=1/4.8


def branch_prototype(name,seed,leafsize=.095,leaves=22):
    """Tapered parent branch + secondary twigs + individually folded leaf blades."""
    rng=np.random.default_rng(seed);vv=[];ff=[];mi=[]
    def stem(a,b,r0,r1):
        a=np.array(a);b=np.array(b);axis=b-a;axis=axis/np.linalg.norm(axis)
        side=np.cross(axis,[0,0,1.]);side=side/(np.linalg.norm(side)+1.e-9);up=np.cross(axis,side);k=len(vv)
        for pt,r in [(a,r0),(b,r1)]:
            for j in range(6):vv.append(pt+r*(side*math.cos(j*math.tau/6)+up*math.sin(j*math.tau/6)))
        for j in range(6):ff.append((k+j,k+(j+1)%6,k+(j+1)%6+6,k+j+6));mi.append(0)
    stem((0,0,0),(1.75,.12,1.05),.095,.012)
    for k in range(15):
        t=.18+.8*k/15;root=np.array([1.75*t,.12*t,1.05*t]);sgn=(-1)**k
        tip=root+np.array([rng.uniform(.14,.45),sgn*rng.uniform(.3,.8),rng.uniform(.25,.65)])
        stem(root,tip,.024*(1-t*.5),.002)
        for j in range(leaves):
            u=rng.uniform(.25,1.1);pos=root+(tip-root)*u+rng.normal(0,.12,3)
            if leafsize<.1:stem(root+(tip-root)*u,pos,.0015,.0004)
            a=rng.uniform(0,math.tau);length=leafsize*rng.uniform(.7,1.4)
            direction=np.array([math.cos(a),math.sin(a),rng.uniform(-.4,.6)])*length
            side=np.array([-math.sin(a),math.cos(a),.1])*length*.37
            ix=len(vv);vv.extend([pos-direction*.5,pos+side,pos+direction*.55+np.array([0,0,.012]),pos-side,pos+np.array([0,0,.012])])
            ff.extend([(ix,ix+1,ix+4),(ix+1,ix+2,ix+4),(ix+2,ix+3,ix+4),(ix+3,ix,ix+4)]);mi.extend([1+j%3]*4)
    me=bpy.data.meshes.new(name);me.from_pydata(vv,[],ff);me.update()
    for m in ['Distant tree bark','Bank leaf olive','Bank leaf sunlit','Bank leaf dry']:me.materials.append(bpy.data.materials[m])
    for p,i in zip(me.polygons,mi):p.material_index=i;p.use_smooth=True
    return me


def structured_vegetation():
    rng=np.random.default_rng(9861)
    for name,col in [('Bank leaf olive',(.055,.105,.024)),('Bank leaf sunlit',(.14,.22,.042)),('Bank leaf dry',(.27,.22,.078))]:
        mat=material(name,col,0,.77);p=mat.node_tree.nodes.get('Principled BSDF');p.inputs['Subsurface Weight'].default_value=.09
    proto=[branch_prototype('Shared rotated branch assembly '+str(i),i+71,leafsize=.14,leaves=85 if i<2 else 55) for i in range(3)]
    near_proto=[branch_prototype('Shared foreground leaf assembly '+str(i),i+71,leafsize=.095,leaves=26) for i in range(2)]
    bark=bpy.data.materials['Distant tree bark']
    trees=[(-24,19,5.4),(-31,31,7.2),(-16,37,5.1),(37,33,5.0),(46,51,7),(5,71,5.6),(17,94,6.5)]
    for i in range(62):
        cx,cy=[(-53,65),(76,105),(-77,170),(145,260)][i%4]
        trees.append((cx+rng.normal(0,25),cy+rng.normal(0,15),rng.uniform(4,9)))
    for i,(x,y,h) in enumerate(trees):
        z=float(terrain_z(x,y));cylinder('Authored tree trunk', (x,y,z),(x+.18,y,z+h*.73),h*.022,bark,vertices=8)
        for k in range(5):
            ob=bpy.data.objects.new('Fivefold open branch canopy',proto[i%3]);bpy.context.collection.objects.link(ob)
            ob.location=(x,y,z+h*(.35+.1*(k%3)));ob.rotation_euler=(rng.uniform(-.2,.15),rng.uniform(-.35,.1),k*math.tau/5+rng.uniform(-.25,.25))
            sc=h*.31;ob.scale=(sc*rng.uniform(.8,1.1),sc,sc)
    for i in range(30):
        x,y=rng.normal((-7.1,-6.9),(.55,1.0));z=float(terrain_z(x,y))
        for k in range(4):
            ob=bpy.data.objects.new('Foreground bank • shared leafy branch',near_proto[i%2]);bpy.context.collection.objects.link(ob)
            ob.location=(x,y,z);ob.rotation_euler=(rng.uniform(-.2,.2),rng.uniform(-.3,.15),k*math.tau/4+rng.uniform(-.2,.2));sc=rng.uniform(.55,.95);ob.scale=(sc*.8,sc*.8,sc)
    verts=[];faces=[]
    for k in range(7):
        z=.40+k*.045;w=.035*(1-k/10);j=len(verts)
        verts.extend([(-w,0,z),(0,.012,z+.065),(w,0,z),(0,-.012,z+.065)]);faces.append((j,j+1,j+2,j+3))
    me=bpy.data.meshes.new('Shared meadow seed prototype');me.from_pydata(verts,[],faces);me.materials.append(bpy.data.materials['Golden seed heads'])
    data=np.load(CACHE/'grass_static.npz');base=data['base'];inds=np.where((base[:,0]<-6)&(base[:,1]<1))[0]
    for idx in rng.choice(inds,min(550,len(inds)),replace=False):
        ob=bpy.data.objects.new('Spring-following seed head',me);bpy.context.collection.objects.link(ob);ob.location=base[idx];ob['root_id']=int(idx);sc=float(data['lengths'][idx]/.65);ob.scale=(1,1,sc)


def rebuild_meadow_mesh():
    data=np.load(CACHE/'grass_static.npz');base=data['base'];n=len(base)
    v=grass_vertices(base,data['lengths'],data['widths'],data['angles'],np.zeros((n,2),np.float32))
    ids=np.arange(n)*7;faces=np.concatenate([np.column_stack((ids,ids+1,ids+3,ids+2)),np.column_stack((ids+2,ids+3,ids+5,ids+4)),np.column_stack((ids+4,ids+5,ids+6,ids+6))])
    ob=bpy.data.objects['Wind-responsive meadow • simulated elastic grass'];old=ob.data;me=bpy.data.meshes.new('Clustered ecological spring meadow');me.from_pydata(v.tolist(),[],faces.tolist())
    for m in old.materials:me.materials.append(m)
    me.polygons.foreach_set('material_index',np.tile(np.where(data['species']==0,3,np.where(data['species']==2,2,0)),3).astype(np.int32))
    ob.data=me;bpy.data.meshes.remove(old);ob['physics_cache']=str(CACHE/'grass_bend.npy')


def environment_upgrade():
    bpy.ops.wm.open_mainfile(filepath=str(ROOT/'out/lighting_base.blend'));bpy.app.handlers.frame_change_pre.clear();_PHYSICS.clear()
    scene=bpy.context.scene;scene.frame_set(1)
    from bpy_extras.object_utils import world_to_camera_view
    projection={}
    for f in [1,80,120,160,220,240]:
        scene.frame_set(f)
        corners=[world_to_camera_view(scene,scene.camera,Vector((x,y,float(terrain_z(x,y))+z))) for x in [-7,-4.5] for y in [-9,-6] for z in [0,1.8]]
        projection[str(f)]=dict(min=[min(p.x for p in corners),min(p.y for p in corners)],max=[max(p.x for p in corners),max(p.y for p in corners)])
    (ROOT/'out/f1_bank_projection.json').write_text(json.dumps(projection,indent=2))
    scene.frame_set(1)
    for ob in list(bpy.data.objects):
        if ob.name.startswith(('Vista oak','Irregular distant oak','Foreground meadow seed','Feathered meadow seed')):bpy.data.objects.remove(ob,do_unlink=True)
    authored_terrain_mesh();terrain_palette()
    bake_physics();rebuild_meadow_mesh();structured_vegetation()
    for ob in bpy.data.objects:
        if ob.name.startswith('Broken aggregate'):ob.location.z=float(terrain_z(ob.location.x,ob.location.y))+.018
    rng=np.random.default_rng(145);vv=[]
    for i in range(1100):
        ss=rng.uniform(.018,.06);vv.extend([(0,-ss*.3,0),(ss*.85,0,ss*.1),(0,ss*.3,0),(-ss*.85,0,-ss*.08)])
    np.save(CACHE/'debris_local.npy',np.array(vv,np.float32))
    for vol in bpy.data.volumes:
        vol.filepath=str(CACHE/'dust/dust_0001.vdb');vol.is_sequence=True;vol.frame_start=1;vol.frame_duration=240;vol.sequence_mode='CLIP'
    for ob in bpy.data.objects:
        if 'physics_cache' in ob:ob['physics_cache']=str(CACHE/Path(ob['physics_cache']).name)
    scene['Cache_directory']=str(CACHE);scene['Environment_F1']='Authored ridges, seeded multiscale relief, patch/clump meadow, shared fivefold branch assemblies; terrain-consistent physics'
    handler=bpy.data.texts.get('cached_physics_loader.py');handler.clear();handler.write("import runpy,bpy\nns=runpy.run_path("+repr(str(ROOT/'make_scene.py'))+")\nfn=ns['update_physics']\nbpy.app.handlers.frame_change_pre.append(fn)\nfn(bpy.context.scene)\n");handler.use_module=True
    setup_render(64);bpy.app.handlers.frame_change_pre.append(update_physics);scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'out/scene.blend'))
    print('F1_ENVIRONMENT_READY',len(bpy.data.objects),flush=True)
    environment_refine()


def environment_refine():
    bpy.ops.wm.open_mainfile(filepath=str(ROOT/'out/scene.blend'))
    scene=bpy.context.scene
    if scene.get('F1_refinement_2'):return
    rng=np.random.default_rng(7713)
    for ob in bpy.data.objects:
        if ob.name.startswith('Foreground bank'):ob.scale.z*=.78
        if ob.name.startswith('Fivefold open branch'):
            ob.rotation_euler.y=rng.uniform(-.6,.45)
            ob.scale.x*=rng.uniform(.8,1.15);ob.scale.z*=rng.uniform(.85,1.2)
    # Fine leaf petioles remove disconnected leaf silhouettes in the close bank.
    prototypes=[]
    for i in range(2):
        old=bpy.data.meshes.get('Shared foreground leaf assembly '+str(i))
        new=branch_prototype('Connected foreground branch '+str(i),i+71,leafsize=.095,leaves=26)
        for ob in bpy.data.objects:
            if ob.type=='MESH' and ob.data==old:ob.data=new
        prototypes.append(new)
    # Low bank extension remains in view as the dolly passes the taller left anchor.
    for i in range(16):
        x,y=rng.normal((-5.0,-8.1),(.4,.6));z=float(terrain_z(x,y))
        ob=bpy.data.objects.new('Foreground bank • low parallax extension',prototypes[i%2]);bpy.context.collection.objects.link(ob)
        ob.location=(x,y,z);ob.rotation_euler.z=rng.uniform(0,math.tau);sc=rng.uniform(.32,.48);ob.scale=(sc,sc,sc)
    # Organic loam contact transition, retaining interleaved grass and aggregate.
    mat=bpy.data.materials['Meadow loam and dry margin'];n=mat.node_tree.nodes;l=mat.node_tree.links
    tc=next(q for q in n if q.type=='TEX_COORD');p=n.get('Principled BSDF');ramp=next(q for q in n if q.type=='VALTORGB');noise=next(q for q in n if q.type=='TEX_NOISE')
    length=n.new('ShaderNodeVectorMath');length.operation='LENGTH';l.new(tc.outputs['Object'],length.inputs[0])
    radius=n.new('ShaderNodeMapRange');radius.inputs['From Min'].default_value=6.2;radius.inputs['From Max'].default_value=8.3;l.new(length.outputs['Value'],radius.inputs['Value'])
    mix=n.new('ShaderNodeMixRGB');mix.inputs[1].default_value=(.13,.105,.045,1);l.new(radius.outputs[0],mix.inputs[0]);l.new(ramp.outputs['Color'],mix.inputs[2]);l.new(mix.outputs[0],p.inputs['Base Color'])
    scene['F1_refinement_2']='Lowered bank to protect nose/skids; low parallax extension; varied branch inclinations; attached petioles; soil contact blend'
    setup_render(64);bpy.app.handlers.frame_change_pre.clear();bpy.app.handlers.frame_change_pre.append(update_physics);scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'out/scene.blend'))


def render_environment_clay(options):
    bpy.ops.wm.open_mainfile(filepath=str(ROOT/'out/scene.blend'));setup_render(options.samples)
    clay=material('Diagnostic neutral environment diffuse',(.25,.25,.25),0,.8)
    for ob in bpy.data.objects:
        if ob.type=='MESH' and (ob.name.startswith(('Authored','Fivefold','Foreground bank','Spring-following','Continuous rolling','Wind-responsive'))):
            for i in range(len(ob.data.materials)):ob.data.materials[i]=clay
    bpy.app.handlers.frame_change_pre.append(update_physics);scene=bpy.context.scene
    folder=ROOT/options.folder;folder.mkdir(parents=True,exist_ok=True)
    for f in map(int,options.frames.split(',')):
        scene.frame_set(f);scene.render.filepath=str(folder/f'{f:04d}.png');bpy.ops.render.render(write_still=True)


def aircraft_surf(x,a,offset=0):
    # Metre-sized ring stations: restrained roof crown, straighter cabin sides,
    # flatter keel and sloped windscreen, within the original nose/tail stations.
    profile=np.array([[-3.05,.08,1.84,.13,.12],[-2.94,.34,1.86,.28,.25],[-2.72,.64,1.99,.51,.48],[-2.38,.87,2.06,.76,.69],[-1.95,.98,2.08,.88,.79],[-1.28,1.025,2.08,.91,.85],[-.3,1.035,2.08,.92,.86],[.85,1.00,2.09,.88,.83],[1.40,.90,2.13,.76,.75],[1.9,.64,2.20,.57,.56],[2.2,.39,2.23,.38,.36],[2.42,.16,2.25,.22,.20]])
    ry,zc,top,bottom=[float(np.interp(x,profile[:,0],profile[:,i])) for i in range(1,5)]
    c=math.cos(a);s=math.sin(a)
    y=(ry+offset)*math.copysign(abs(c)**.64,c)
    z=zc+((top if s>=0 else bottom)+offset)*math.copysign(abs(s)**.88,s)
    return (float(x),y,z)


def aircraft_panel_material(name,anchor,rough=.29,stripe=True,color=(.55,.017,.022)):
    # One reusable coating shader, panel-specific inputs and shared aircraft coordinates.
    group=bpy.data.node_groups.get('Aviation finish • shared metre-space coating')
    if not group:
        group=bpy.data.node_groups.new('Aviation finish • shared metre-space coating','ShaderNodeTree')
        for name_,typ,direction,default in [('Color','NodeSocketColor','INPUT',(1,1,1,1)),('Roughness','NodeSocketFloat','INPUT',.29),('Coat','NodeSocketFloat','INPUT',.3),('Shader','NodeSocketShader','OUTPUT',None)]:
            sock=group.interface.new_socket(name=name_,in_out=direction,socket_type=typ)
            if default is not None:sock.default_value=default
        n=group.nodes;l=group.links;inn=n.new('NodeGroupInput');out=n.new('NodeGroupOutput');p=n.new('ShaderNodeBsdfPrincipled')
        l.new(inn.outputs['Color'],p.inputs['Base Color']);l.new(inn.outputs['Coat'],p.inputs['Coat Weight']);p.inputs['Coat Roughness'].default_value=.17;p.inputs['Metallic'].default_value=.12
        tc=n.new('ShaderNodeTexCoord');tc.object=anchor
        noise=n.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=5.;noise.inputs['Detail'].default_value=2;l.new(tc.outputs['Object'],noise.inputs['Vector'])
        mul=n.new('ShaderNodeMath');mul.operation='MULTIPLY';mul.inputs[1].default_value=.07;l.new(noise.outputs['Fac'],mul.inputs[0])
        add=n.new('ShaderNodeMath');add.operation='ADD';l.new(mul.outputs[0],add.inputs[0]);l.new(inn.outputs['Roughness'],add.inputs[1]);l.new(add.outputs[0],p.inputs['Roughness'])
        l.new(p.outputs[0],out.inputs['Shader'])
    m=bpy.data.materials.new(name);m.use_nodes=True;n=m.node_tree.nodes;l=m.node_tree.links;n.clear()
    out=n.new('ShaderNodeOutputMaterial');g=n.new('ShaderNodeGroup');g.node_tree=group;g.inputs['Roughness'].default_value=rough;g.inputs['Color'].default_value=(*color,1);l.new(g.outputs[0],out.inputs['Surface'])
    if stripe:
        tc=n.new('ShaderNodeTexCoord');tc.object=anchor;sep=n.new('ShaderNodeSeparateXYZ');l.new(tc.outputs['Object'],sep.inputs[0])
        slope=n.new('ShaderNodeMath');slope.operation='MULTIPLY';slope.inputs[1].default_value=.025;l.new(sep.outputs['X'],slope.inputs[0])
        d=n.new('ShaderNodeMath');d.operation='SUBTRACT';l.new(sep.outputs['Z'],d.inputs[0]);l.new(slope.outputs[0],d.inputs[1])
        masks=[]
        for low,high,invert in [(1.665,1.680,False),(2.035,2.050,True)]:
            r=n.new('ShaderNodeMapRange');r.clamp=True;r.inputs['From Min'].default_value=low;r.inputs['From Max'].default_value=high;r.inputs['To Min'].default_value=1 if invert else 0;r.inputs['To Max'].default_value=0 if invert else 1;l.new(d.outputs[0],r.inputs['Value']);masks.append(r)
        product=n.new('ShaderNodeMath');product.operation='MULTIPLY';l.new(masks[0].outputs[0],product.inputs[0]);l.new(masks[1].outputs[0],product.inputs[1])
        mix=n.new('ShaderNodeMixRGB');mix.inputs[1].default_value=(*color,1);mix.inputs[2].default_value=(.84,.86,.83,1);l.new(product.outputs[0],mix.inputs[0]);l.new(mix.outputs[0],g.inputs['Color'])
    return m


def aircraft_upgrade():
    bpy.ops.wm.open_mainfile(filepath=str(ROOT/'out/scene.blend'))
    bpy.app.handlers.frame_change_pre.clear();bpy.app.handlers.frame_change_pre.append(update_physics)
    scene=bpy.context.scene;scene.frame_set(1)
    if scene.get('F2_aircraft'):return
    rig=bpy.data.objects['RESCUE 07 • aircraft motion rig • metres']
    remove=('Precision lofted cabin','Continuous windshield mullion','Painted windshield cap','Windshield perimeter','Door window vertical gasket','Door window horizontal gasket','Sliding rescue cabin door seam','Cabin skin rivet','Door edge rivet','Door hinge bolt','Sliding door lower rail','Recessed door handle')
    for ob in list(bpy.data.objects):
        if ob.name.startswith(remove):bpy.data.objects.remove(ob,do_unlink=True)
    anchor=bpy.data.objects.new('Aircraft metre paint coordinates',None);bpy.context.collection.objects.link(anchor);anchor.parent=rig
    paint=aircraft_panel_material('F2 continuous red ivory livery',anchor,.25)
    doorpaint=aircraft_panel_material('F2 recessed door enamel',anchor,.28)
    cowlingpaint=aircraft_panel_material('F2 service cowling enamel',anchor,.28,False)
    silver=bpy.data.materials['Brushed stainless fittings'];black=bpy.data.materials['Graphite composite'];rubber=bpy.data.materials['Rubber seals'];white=bpy.data.materials['Ivory aviation enamel']
    glass=material('F2 optical laminated glazing • 6 mm',(.94,.975,.985),0,.042)
    p=glass.node_tree.nodes.get('Principled BSDF');p.inputs['Transmission Weight'].default_value=1;p.inputs['IOR'].default_value=1.5
    xs=np.unique(np.concatenate((np.linspace(-3.05,2.42,90),[-2.78,-1.28,-1.10,-.99,.12,1.18,1.35],np.array([-2.78,-1.28,-1.10,-.99,.12,1.18,1.35])-.006,np.array([-2.78,-1.28,-1.10,-.99,.12,1.18,1.35])+.006)))
    angs=np.unique(np.concatenate((np.linspace(0,math.tau,129),[.13,1.,1.38,math.pi-1.38,math.pi-1.,math.pi-.13,2.05,4.12,math.tau-4.12,math.tau-2.05])))
    vv=[aircraft_surf(x,a) for x in xs for a in angs];groups={};w=len(angs)
    for i in range(len(xs)-1):
      x=(xs[i]+xs[i+1])/2
      for j in range(w-1):
        a=(angs[j]+angs[j+1])/2
        front=(-2.78<x<-1.28 and (.13<a<1.38 or math.pi-1.38<a<math.pi-.13))
        rear=(-.99<x<1.18 and (.13<a<1. or math.pi-1.<a<math.pi-.13))
        isdoor=(-1.10<x<1.35 and (2.05<a<4.12 or a<math.tau-4.12 or a>math.tau-2.05))
        if front:name='F2 windshield '+('port' if a>math.pi/2 else 'starboard')
        elif rear:name='F2 cabin pane '+('port' if a>math.pi/2 else 'starboard')+(' aft' if x>.12 else ' fore')
        elif isdoor:name='F2 recessed cabin door '+('port' if a<4.12 and a>2.05 else 'starboard')
        else:name='F2 continuous nose cabin tail-transition skin'
        # Outward-facing winding around the x axis.
        groups.setdefault(name,[]).append((i*w+j,i*w+j+1,(i+1)*w+j+1,(i+1)*w+j))
    for name,faces in groups.items():
        used=sorted(set(v for face in faces for v in face));mapping={v:i for i,v in enumerate(used)}
        vertices=[vv[k] for k in used];glazed='windshield' in name or 'pane' in name;door='door' in name
        ob=mesh(name,vertices,[[mapping[v] for v in face] for face in faces],glass if glazed else doorpaint if door else paint,rig);smooth(ob)
        sub=ob.modifiers.new('BodySurface','SUBSURF');sub.levels=2;sub.render_levels=2
        sol=ob.modifiers.new('Laminated 6 mm glass' if glazed else 'Aluminium skin 2 mm','SOLIDIFY');sol.thickness=.006 if glazed else .002;sol.offset=-1
        ob['assembly']='F2';ob['glazing']=glazed
    # Slender rubber gaskets and painted structural pillars follow each aperture.
    def perimeter(x0,x1,a0,a1,label,r=.012,mat=rubber,offset=.008):
        pts=[aircraft_surf(x,a0,offset) for x in np.linspace(x0,x1,40)]+[aircraft_surf(x1,a,offset) for a in np.linspace(a0,a1,32)]+[aircraft_surf(x,a1,offset) for x in np.linspace(x1,x0,40)]+[aircraft_surf(x0,a,offset) for a in np.linspace(a1,a0,32)]
        pts.append(pts[0]);return tube(label,pts,r,mat,rig)
    for a0,a1 in [(.13,1.38),(math.pi-1.38,math.pi-.13)]:perimeter(-2.78,-1.28,a0,a1,'F2 flush windshield seal')
    for a0,a1 in [(.13,1.),(math.pi-1.,math.pi-.13)]:
        for x0,x1 in [(-.99,.12),(.12,1.18)]:perimeter(x0,x1,a0,a1,'F2 cabin window gasket',.012)
    for a0,a1 in [(2.05,4.12),(-.98,1.09)]:
        perimeter(-1.10,1.35,a0,a1,'F2 recessed sliding door reveal',.0065)
    # Nose avionics access panel and subtle longitudinal service joints.
    perimeter(-2.73,-1.25,3.40,4.70,'F2 nose access panel joint',.0045)
    for side in [-1,1]:
        a=3.48 if side<0 else -.34
        tube('F2 lower cabin rail',[aircraft_surf(x,a,.014) for x in np.linspace(-1.02,1.52,50)],.014,silver,rig)
        pos=aircraft_surf(.75,3.24 if side<0 else -.10,.012)
        cube('F2 handle recessed well',pos,(.28,.018,.075),rubber,.02,rig)
        cube('F2 flush lever',(.75,pos[1]+side*.013,pos[2]),(.19,.025,.025),silver,.008,rig)
        for x in [-1.04,1.29]:
            for a in np.linspace(3.35 if side<0 else -.21,4.02 if side<0 else -.88,9):
                pt=aircraft_surf(x,a,.008);sphere('F2 flush panel screw',pt,(.006,.004,.006),silver,rig,8,4)
    # Existing rescue graphics are retained and seated onto the new side wall.
    bpy.data.objects['Rescue identity'].location.y=-1.049
    bpy.data.objects['Aircraft serial'].location=(-.83,-1.005,1.42)
    # Cabin contents: keep actual original equipment, improve readable silhouette and depth.
    upholstery=material('F2 warm grey woven upholstery',(.23,.24,.22),0,.78)
    lining=material('F2 cabin lining',(.39,.42,.40),0,.63)
    for ob in bpy.data.objects:
        if ob.name.startswith(('Pilot sculpted seat back','Pilot headrest','Pilot seat cushion','Cabin rear backrest','Cabin rear seat')):
            ob.data.materials.clear();ob.data.materials.append(upholstery)
    cube('F2 rear cabin bulkhead',(1.33,0,2.05),(.055,1.65,1.45),lining,.055,rig)
    cube('F2 cockpit headliner',(-.75,0,2.92),(2.0,1.35,.035),lining,.08,rig)
    # Coaming does not plug the windshield aperture; the seat/headrest/floor establish real depth.
    cube('F2 cockpit coaming lip',(-2.12,0,2.10),(.49,1.22,.065),black,.025,rig)
    # Recessed engine inlets replace dark painted caps with actual duct depth.
    for ob in list(bpy.data.objects):
        if ob.name.startswith(('Twin turbine engine nacelle','Dark engine inlet','Engine intake grille')):bpy.data.objects.remove(ob,do_unlink=True)
    for side in [-1,1]:
        rings=[(-.72,.22,.20),(-.67,.30,.27),(-.40,.34,.29),(.6,.35,.30),(1.35,.28,.24),(1.68,.20,.17)]
        v=[];f=[];N=48
        for x,ry,rz in rings:
            for j in range(N):
                a=j*math.tau/N;v.append((x,side*.53+ry*math.cos(a),3.04+rz*math.sin(a)))
        for i in range(len(rings)-1):
            for j in range(N):f.append((i*N+j,i*N+(j+1)%N,(i+1)*N+(j+1)%N,(i+1)*N+j))
        nac=smooth(mesh('F2 formed turbine cowling',v,f,cowlingpaint,rig));sub=nac.modifiers.new('Cowling curvature','SUBSURF');sub.levels=2;sub.render_levels=2
        # Hollow duct cylindrical wall, setback fan and lip. Axis along x.
        v=[];f=[]
        for x in [-.73,-.25]:
            for j in range(N):
                a=j*math.tau/N;v.append((x,side*.53+.205*math.cos(a),3.04+.185*math.sin(a)))
        for j in range(N):f.append((j,(j+1)%N,(j+1)%N+N,j+N))
        smooth(mesh('F2 recessed intake duct',v,f,black,rig))
        cylinder('F2 recessed compressor hub',(-.25,side*.53,3.04),(-.29,side*.53,3.04),.07,silver,rig)
        for j in range(11):
            a=j*math.tau/11
            cylinder('F2 compressor vane',(-.25,side*.53+.07*math.cos(a),3.04+.065*math.sin(a)),(-.27,side*.53+.19*math.cos(a+.25),3.04+.17*math.sin(a+.25)),.012,silver,rig,8)
    # Mechanical attachments are safely below the untouched spinning rotor plane.
    for a in [0,math.pi/2,math.pi,3*math.pi/2]:
        cylinder('F2 mast support link',(.35*math.cos(a),.35*math.sin(a),3.15),(.20*math.cos(a),.20*math.sin(a),3.48),.025,silver,rig)
    for x in [-1.45,1.02]:
        for side in [-1,1]:
            cube('F2 skid load spreader',(x,side*.74,1.34),(.30,.22,.07),cowlingpaint,.018,rig)
            cylinder('F2 skid bracket pin',(x,side*.62,1.32),(x,side*.87,1.32),.035,silver,rig)
    # Small scuff plates confined to the working step/handle area.
    for side in [-1,1]:
        cube('F2 brushed boarding step',(.25,side*1.03,1.15),(.90,.17,.035),silver,.012,rig)
        for x in np.linspace(-.1,.6,9):cube('F2 step traction groove',(float(x),side*1.03,1.17),(.018,.15,.006),rubber,.002,rig)
    scene['F2_aircraft']='Coherent subdivided cabin/doors, separate optical glazing, shared metre-space paint, recessed intakes and cabin depth'
    scene.frame_set(1);setup_render(64)
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'out/scene.blend'))
    print('F2_AIRCRAFT_READY',flush=True)


def aircraft_refine(iteration=1):
    bpy.ops.wm.open_mainfile(filepath=str(ROOT/'out/scene.blend'))
    scene=bpy.context.scene
    # Refinement values are set after identical-camera preview inspection.
    if iteration==1 and not scene.get('F2_refinement_1'):
        for ob in bpy.data.objects:
            if ob.name.startswith('F2 flush windshield seal'):ob.data.bevel_depth=.009
            if ob.name.startswith('F2 cabin window gasket'):ob.data.bevel_depth=.010
        rig=bpy.data.objects['RESCUE 07 • aircraft motion rig • metres']
        black=bpy.data.materials['Graphite composite'];silver=bpy.data.materials['Brushed stainless fittings']
        floor=bpy.data.objects['Cabin non-slip floor'];floor.location=(-.25,0,1.46);floor.dimensions=(3.2,1.38,.055)
        ob=bpy.data.objects.get('F2 cockpit headliner')
        if ob:bpy.data.objects.remove(ob,do_unlink=True)
        v=[aircraft_surf(x,a,-.035) for x in np.linspace(-2.68,1.3,50) for a in np.linspace(1.40,1.74,9)]
        f=[(i*9+j,(i+1)*9+j,(i+1)*9+j+1,i*9+j+1) for i in range(49) for j in range(8)]
        smooth(mesh('F2 fitted roof interior lining',v,f,bpy.data.materials['F2 cabin lining'],rig))
        for ob in bpy.data.objects:
            if ob.name.startswith('F2 recessed cabin door'):
                for vert in ob.data.vertices:vert.co.y-=math.copysign(.006,vert.co.y)
        suit=material('F2 rescue pilot flight suit',(.16,.20,.16),0,.78)
        helmet=material('F2 ivory pilot helmet',(.62,.65,.61),.04,.37)
        visor=material('F2 smoke visor',(.025,.038,.043),.1,.2)
        # Occupant remains inside the cabin envelope; all assemblies follow the root.
        for y in [-.43,.43]:
            sphere('F2 seated pilot torso',(-1.52,y,2.14),(.21,.235,.34),suit,rig,32,20)
            sphere('F2 pilot flight helmet',(-1.56,y,2.62),(.17,.15,.205),helmet,rig,40,24)
            sphere('F2 helmet visor',(-1.695,y,2.64),(.055,.137,.10),visor,rig,32,16)
            for yy in [y-.17,y+.17]:
                cylinder('F2 pilot upper sleeve',(-1.55,yy,2.34),(-1.68,yy,2.11),.075,suit,rig)
                cylinder('F2 pilot forearm',(-1.68,yy,2.11),(-1.97,yy,2.06),.060,suit,rig)
                sphere('F2 pilot glove',(-1.97,yy,2.06),(.075,.058,.052),black,rig,20,12)
                tube('F2 pilot shoulder webbing',[(-1.72,yy*.95,2.36),(-1.75,yy*.95,2.14),(-1.70,yy*.95,1.91)],.017,black,rig)
            cylinder('F2 helmet earcup',(-1.56,y-.16,2.63),(-1.56,y-.19,2.63),.075,black,rig)
            tube('F2 microphone boom',[(-1.56,y-.19,2.61),(-1.74,y-.18,2.51),(-1.76,y-.07,2.51)],.009,black,rig)
        # Restrained windshield wipers, resting below the pilot sightline.
        for side in [-1,1]:
            a=.19 if side>0 else math.pi-.19
            pts=[aircraft_surf(x,a,.017) for x in [-2.68,-2.45,-2.15]]
            tube('F2 parked windshield wiper',pts,.008,black,rig)
        # Locally smoother/scuffed coating beside the handle, not full-body scratches.
        group=bpy.data.node_groups['Aviation finish • shared metre-space coating'];n=group.nodes;l=group.links
        tc=next(q for q in n if q.type=='TEX_COORD');p=next(q for q in n if q.type=='BSDF_PRINCIPLED')
        old=p.inputs['Roughness'].links[0].from_socket
        dist=n.new('ShaderNodeVectorMath');dist.operation='DISTANCE';dist.inputs[1].default_value=(.75,-1.03,1.98);l.new(tc.outputs['Object'],dist.inputs[0])
        mask=n.new('ShaderNodeMapRange');mask.clamp=True;mask.inputs['From Min'].default_value=.04;mask.inputs['From Max'].default_value=.24;mask.inputs['To Min'].default_value=.12;mask.inputs['To Max'].default_value=0;l.new(dist.outputs['Value'],mask.inputs[0])
        add=n.new('ShaderNodeMath');add.operation='ADD';l.new(old,add.inputs[0]);l.new(mask.outputs[0],add.inputs[1]);l.new(add.outputs[0],p.inputs['Roughness'])
        scene['F2_refinement_1']='Slimmer flush glazing seals; preserve all lighting/camera settings'
    if iteration==2 and not scene.get('F2_refinement_2'):
        for m in bpy.data.materials:
            if m.name.startswith('F2 '):
                for n in m.node_tree.nodes if m.use_nodes else []:
                    if n.type=='GROUP' and n.node_tree.name.startswith('Aviation finish'):n.inputs['Coat'].default_value=.24
        rig=bpy.data.objects['RESCUE 07 • aircraft motion rig • metres'];black=bpy.data.materials['Graphite composite'];silver=bpy.data.materials['Brushed stainless fittings']
        p=bpy.data.materials['F2 ivory pilot helmet'].node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(.26,.29,.27,1)
        p=bpy.data.materials['F2 smoke visor'].node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(.055,.075,.078,1)
        for ob in bpy.data.objects:
            if ob.name.startswith('F2 pilot flight helmet'):ob.scale=(.14,.13,.16);ob.location.z=2.58
            if ob.name.startswith('F2 helmet visor'):ob.scale=(.035,.118,.07);ob.location.x=-1.685;ob.location.z=2.60
            if ob.name.startswith('F2 helmet earcup'):
                ob.scale*=.80;ob.location.z=2.59;ob.data.materials.clear();ob.data.materials.append(bpy.data.materials['F2 ivory pilot helmet'])
            if ob.name.startswith('F2 microphone boom'):
                for spline in ob.data.splines:
                    for pt in spline.points:pt.co.z-=.04
        cylinder('F2 searchlight articulated mount',(-2.24,0,1.12),(-2.24,0,1.43),.055,black,rig)
        cylinder('F2 searchlight pivot crosspin',(-2.24,-.095,1.15),(-2.24,.095,1.15),.04,silver,rig)
        for side in [-1,1]:
            for x in [-.12,.62]:
                tube('F2 boarding step support',[(x,side*.86,1.36),(x,side*.97,1.17),(x,side*1.03,1.17)],.018,silver,rig)
        # Close the nose and tail loft ends, preserving the exact longitudinal limits.
        paint=bpy.data.materials['F2 continuous red ivory livery']
        for x,label,reverse in [(-3.05,'nose',True),(2.42,'tail transition',False)]:
            vv=[aircraft_surf(x,a) for a in np.linspace(0,math.tau,128,endpoint=False)]
            ids=list(range(len(vv)));ids=ids[::-1] if reverse else ids
            mesh('F2 closed '+label+' end',vv,[ids],paint,rig)
        # Shared metre-space coating also removes coarse face assignment on the boom.
        anchor=bpy.data.objects['Aircraft metre paint coordinates']
        tail=aircraft_panel_material('F2 continuous tail livery',anchor,.27,False,color=(.84,.86,.83))
        n=tail.node_tree.nodes;l=tail.node_tree.links;g=next(q for q in n if q.type=='GROUP')
        tc=n.new('ShaderNodeTexCoord');tc.object=anchor;sep=n.new('ShaderNodeSeparateXYZ');l.new(tc.outputs['Object'],sep.inputs[0])
        mask=n.new('ShaderNodeMapRange');mask.inputs['From Min'].default_value=6.18;mask.inputs['From Max'].default_value=6.195;l.new(sep.outputs['X'],mask.inputs[0])
        mix=n.new('ShaderNodeMixRGB');mix.inputs[1].default_value=(.84,.86,.83,1);mix.inputs[2].default_value=(.55,.017,.022,1);l.new(mask.outputs[0],mix.inputs[0]);l.new(mix.outputs[0],g.inputs['Color'])
        boom=bpy.data.objects['Tapered monocoque tail boom'];boom.data.materials.clear();boom.data.materials.append(tail)
        for p in boom.data.polygons:p.material_index=0
        scene['F2_refinement_2']='Restrained clearcoat for operational aircraft panels'
    scene.render.filepath=str(ROOT/'out/frames/')+'/'
    scene.frame_set(1);setup_render(64);bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'out/scene.blend'))


def main():
    options=args()
    if options.stage=='finalize':
        from finalize_delivery import finalize
        finalize(options.samples, options.workers)
    elif options.stage=='pipeline':pipeline(options)
    elif not bpy:raise RuntimeError('Use Blender for build/render/check stages')
    elif options.stage=='aircraft':aircraft_upgrade()
    elif options.stage=='aircraft1':aircraft_refine(1)
    elif options.stage=='aircraft2':aircraft_refine(2)
    elif options.stage=='environment':environment_upgrade()
    elif options.stage=='environment_refine':environment_refine()
    elif options.stage=='clay':render_environment_clay(options)
    elif options.stage=='upgrade':upgrade_scene()
    elif options.stage=='repair_cache':repair_cache()
    elif options.stage=='lighting1':lighting_repair(1)
    elif options.stage=='lighting2':lighting_repair(2)
    elif options.stage=='diagnostic':diagnostic(options)
    elif options.stage=='build':build_scene(options.samples)
    elif options.stage=='refine1':refine_scene(1)
    elif options.stage=='refine2':refine_scene(2)
    elif options.stage=='render':render_frames(options)
    elif options.stage=='check':
        bpy.ops.wm.open_mainfile(filepath=str(ROOT/'out'/'scene.blend'))
        scene = bpy.context.scene
        audit = dict(engine=scene.render.engine, device=scene.cycles.device, samples=scene.cycles.samples, denoiser=scene.cycles.denoiser,
                     resolution=[scene.render.resolution_x,scene.render.resolution_y], fps=scene.render.fps, frames=[scene.frame_start,scene.frame_end],
                     camera_lens_mm=scene.camera.data.lens, aperture=scene.camera.data.dof.aperture_fstop,
                     transparent_bounces=scene.cycles.transparent_max_bounces, transmission_bounces=scene.cycles.transmission_bounces,
                     glossy_bounces=scene.cycles.glossy_bounces, volume_bounces=scene.cycles.volume_bounces,
                     volume_step_rate=scene.cycles.volume_step_rate, shutter=scene.render.motion_blur_shutter,
                     display_transform=scene.view_settings.view_transform, look=scene.view_settings.look,
                     grass_vertices=len(bpy.data.objects['Wind-responsive meadow • simulated elastic grass'].data.vertices),
                     objects=len(bpy.data.objects), cache=str(CACHE), aircraft_keyframes={})
        for f in [1,80,160,240]:
            scene.frame_set(f)
            rig = bpy.data.objects['RESCUE 07 • aircraft motion rig • metres']
            audit['aircraft_keyframes'][str(f)] = list(rig.location)
        (ROOT/'out'/'scene_audit.json').write_text(json.dumps(audit,indent=2))
        print('CHECK',json.dumps(audit),flush=True)

if __name__=='__main__':main()
