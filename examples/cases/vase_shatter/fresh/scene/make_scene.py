#!/usr/bin/env python3
"""Reproducible porcelain destruction pipeline. Python orchestrates Blender/ffmpeg.

Raw Bullet transforms and all physics scratch live exclusively in TMPDIR.
The presentation objects use sampled Bullet transforms, with a slow-motion retime.
"""
import argparse
import json
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'out'
TMP = Path('@ARGUS_TMP@/case2_vase_shatter_r0_m2')
BLENDER = '@ARGUS_BLENDER@'
HDR = '@ARGUS_ASSETS@/sink/blinds_4k.hdr'
HEIGHT = 0.56
THICKNESS = 0.0036
WIDTH = 0.91
SEED = 381
PHYSICS_STEPS = 120
PROFILE = [(0,.069),(.012,.074),(.034,.078),(.08,.109),(.16,.142),(.245,.151),(.315,.139),(.373,.107),(.423,.061),(.47,.052),(.516,.061),(.546,.074),(.56,.075)]


def vase_radius(z):
    z=max(0,min(HEIGHT,z))
    idx=next((i for i in range(len(PROFILE)-1) if PROFILE[i+1][0]>=z),len(PROFILE)-2)
    z1,r1=PROFILE[idx];z2,r2=PROFILE[idx+1]
    p0=PROFILE[max(0,idx-1)];p3=PROFILE[min(len(PROFILE)-1,idx+2)]
    m1=(r2-p0[1])/(z2-p0[0]);m2=(p3[1]-r1)/(p3[0]-z1);t=(z-z1)/(z2-z1)
    return (2*t**3-3*t*t+1)*r1+(t**3-2*t*t+t)*(z2-z1)*m1+(-2*t**3+3*t*t)*r2+(t**3-t*t)*(z2-z1)*m2


def make_painting(iteration=0):
    import cv2
    import numpy as np
    rng = random.Random(SEED)
    w, h = 4096, 2048
    img = np.full((h, w, 3), (239, 242, 245), dtype=np.uint8)
    ink = np.zeros((h, w), dtype=np.uint8)
    wash = np.zeros((h, w), dtype=np.uint8)
    motif_interiors = np.zeros((h, w), dtype=np.uint8)
    def shaded_mass(center, axes, angle, shade):
        # An inset, asymmetric crescent retains a broad white reserve in every petal.
        points = cv2.ellipse2Poly(center, axes, int(angle), 55, 235, 8)
        cv2.fillPoly(wash, [points], shade, cv2.LINE_AA)

    def line(points, thickness=6, shade=230):
        cv2.polylines(ink, [np.array(points, np.int32)], False, shade, thickness, cv2.LINE_AA)
    # Brushed double rings, lotus-petal foot border, and a scrolling neck border.
    for v in [0.032, 0.055, 0.104, 0.123, 0.707, 0.724, 0.876, 0.894, 0.966, 0.980]:
        y = int((1-v)*h)
        line([(x, y + int(1.1*math.sin(x*.019))) for x in range(0,w,8)], 5 if v in [.055,.724,.894] else 3)
    for k in range(48):
        x = (k+.5)*w/48
        y = int(h*.91)
        cv2.ellipse(ink,(int(x),y),(30,54),0,185,355,215,4,cv2.LINE_AA)
        line([(int(x),y-48),(int(x),y+15)],3,190)
    for k in range(32):
        x=int((k+.5)*w/32)
        y=int(h*.20)
        cv2.ellipse(ink,(x,y),(48,48),0,35,325,230,5,cv2.LINE_AA)
        cv2.ellipse(ink,(x+20,y),(23,23),0,40,330,210,4,cv2.LINE_AA)
    # Six large cobalt peony sprays. These remain legible in the product shot.
    for k in range(6):
        cx=int((k+.5)*w/6); cy=int(h*(.48+(.035 if k%2 else -.02)))
        for ring, count, radius in [(0,9,62),(1,13,114),(2,16,157)]:
            for j in range(count):
                a=j*2*math.pi/count+ring*.18
                px=int(cx+radius*math.cos(a)); py=int(cy+radius*.78*math.sin(a))
                cv2.ellipse(ink,(px,py),(49+ring*6,29+ring*3),math.degrees(a),0,360,55+ring*13,-1,cv2.LINE_AA)
                cv2.ellipse(motif_interiors,(px,py),(43+ring*6,23+ring*3),math.degrees(a),0,360,255,-1,cv2.LINE_AA)
                if iteration and (j + ring + k) % 3 != 0:
                    shaded_mass((px,py),(42+ring*5,22+ring*3),math.degrees(a),185 if (j+k)%3 else 225)

                cv2.ellipse(ink,(px,py),(49+ring*6,29+ring*3),math.degrees(a),0,360,180+ring*15,6,cv2.LINE_AA)
                cv2.ellipse(ink,(px,py),(36+ring*4,20),math.degrees(a),25,155,135,3,cv2.LINE_AA)
        cv2.circle(ink,(cx,cy),34,235,5,cv2.LINE_AA)
        for j in range(22):
            a=rng.random()*2*math.pi; r=rng.random()*28
            cv2.circle(ink,(int(cx+r*math.cos(a)),int(cy+r*math.sin(a))),3,220,-1,cv2.LINE_AA)
        for side in [-1,1]:
            points=[]
            for j in range(90):
                t=j/89
                points.append((int(cx+side*(80+180*t+45*math.sin(t*5))),int(cy+95+325*t)))
            line(points,7,225)
            for j in range(1,8):
                px,py=points[j*10]
                a=side*(32 if j%2 else -37)
                cv2.ellipse(ink,(px+side*28,py-12),(50,18),a,0,360,115,-1,cv2.LINE_AA)
                cv2.ellipse(motif_interiors,(px+side*28,py-12),(44,13),a,0,360,255,-1,cv2.LINE_AA)
                if iteration:
                    shaded_mass((px+side*28,py-12),(43,12),a,220 if j%3 else 170)

                cv2.ellipse(ink,(px+side*28,py-12),(50,18),a,0,360,200,4,cv2.LINE_AA)
                cv2.line(ink,(px,py),(px+side*65,py-20),175,3,cv2.LINE_AA)
        # Small shoulder flowers and pierced leaf shapes between main sprays.
        sx=cx+260; sy=cy-260
        for j in range(7):
            a=j*2*math.pi/7
            cv2.ellipse(ink,(int(sx+40*math.cos(a)),int(sy+40*math.sin(a))),(34,16),math.degrees(a),0,360,210,4,cv2.LINE_AA)
        cv2.circle(ink,(sx,sy),13,225,-1,cv2.LINE_AA)
    # Slight pigment pooling and kiln variation, restrained enough to retain white glaze.
    n=np.random.default_rng(SEED).normal(0,1,(256,512)).astype(np.float32)
    n=cv2.resize(n,(w,h),interpolation=cv2.INTER_CUBIC)
    alpha=np.clip(ink.astype(np.float32)/255*(.87+.05*n),0,.97)[...,None]
    cobalt=np.empty_like(img,dtype=np.float32); cobalt[:]=(103,48,12)
    cobalt+=n[...,None]*3
    ground = img.astype(np.float32)
    if iteration:
        # Smooth pooling has 22% relative variation and approximately 0.2 mm edge bleed.
        pooling = np.random.default_rng(SEED+17).normal(0,1,(48,96)).astype(np.float32)
        pooling = cv2.resize(pooling,(w,h),interpolation=cv2.INTER_CUBIC)
        wash = cv2.GaussianBlur(wash,(0,0),.85)
        opacity = np.clip(wash.astype(np.float32)/255*(1+.22*pooling),0,.96)[...,None]
        ground = ground*(1-opacity)+cobalt*opacity
        report = {'iteration':iteration,'resolution':[w,h],
                  'selected_wash_fraction_of_motif_interiors':float(((wash>110)&(motif_interiors>0)).sum()/max(1,(motif_interiors>0).sum())),
                  'relative_pooling_amplitude':.22,'bleed_sigma_pixels':.85}
        (OUT/f'painting_iteration{iteration}.json').write_text(json.dumps(report,indent=2))
    painted=ground*(1-alpha)+cobalt*alpha

    cv2.imwrite(str(OUT/'porcelain_paint.png'),np.clip(painted,0,255).astype(np.uint8))


def make_glaze_maps():
    import cv2
    import numpy as np
    width, height = 4096, 2048
    angle = np.arange(width,dtype=np.float32)[None,:]/width*math.tau
    z = (1-np.arange(height,dtype=np.float32)/height)*HEIGHT
    radii = np.array([vase_radius(float(value)) for value in z],dtype=np.float32)[:,None]
    x = radii*np.cos(angle)
    y = radii*np.sin(angle)
    field = np.zeros((height,width),np.float32)
    rng = np.random.default_rng(SEED+91)
    for wavelength in [.015,.021,.028,.033,.018,.024]:
        direction = rng.normal(size=3)
        direction /= np.linalg.norm(direction)
        phase = (x*direction[0]+y*direction[1]+z[:,None]*direction[2])*(math.tau/wavelength)
        field += np.sin(phase+rng.uniform(0,math.tau)).astype(np.float32)/6
    field = np.clip(.5+.48*field,0,1)
    cv2.imwrite(str(OUT/'glaze_height.png'),(field*65535).astype(np.uint16))
    broad = np.zeros((height,width),np.float32)
    for wavelength in [.06,.085,.13]:
        direction = rng.normal(size=3)
        direction /= np.linalg.norm(direction)
        phase = (x*direction[0]+y*direction[1]+z[:,None]*direction[2])*(math.tau/wavelength)
        broad += np.sin(phase+rng.uniform(0,math.tau)).astype(np.float32)/3
    broad = np.clip(.5+.35*broad,0,1)

    cv2.imwrite(str(OUT/'glaze_finish.png'),(broad*65535).astype(np.uint16))


def save_product_masks():
    import cv2
    import numpy as np
    folder = OUT/'preview'/'masks';folder.mkdir(exist_ok=True)
    projected = json.loads((TMP/'product_projection.json').read_text())
    for frame,triangles in projected.items():
        mask = np.zeros((720,1280),np.uint8)
        for triangle in triangles:cv2.fillConvexPoly(mask,np.array(triangle,np.int32),255)
        cv2.imwrite(str(folder/f'{int(frame):04d}.png'),mask)


def orchestrate(args):
    OUT.mkdir(exist_ok=True); TMP.mkdir(parents=True,exist_ok=True)
    (OUT/'frames').mkdir(exist_ok=True); (OUT/'preview').mkdir(exist_ok=True)
    env=os.environ.copy(); env['TMPDIR']=str(TMP)
    env['XDG_CACHE_HOME']=str(TMP/'cache');env['CUDA_CACHE_PATH']=str(TMP/'cuda');env['OPTIX_CACHE_PATH']=str(TMP/'optix')
    if args.stage in ('build','all'):
        make_painting()
        subprocess.run([BLENDER,'--python-exit-code','1','-b','-t','12','--factory-startup','-P',str(__file__),'--','--inside','--stage','build'],check=True,env=env)
    if args.stage in ('preview','all'):
        frames=args.frames or '1,113,145,240'
        subprocess.run([BLENDER,'--python-exit-code','1','-b',str(OUT/'scene.blend'),'-t','8','-P',str(__file__),'--','--inside','--stage','render','--frames',frames,'--preview'],check=True,env=env)
        if args.stage=='all':
            inspect_previews()
            for iteration in [1,2]:
                if iteration==2:make_painting()
                subprocess.run([BLENDER,'--python-exit-code','1','-b',str(OUT/'scene.blend'),'-t','8','-P',str(__file__),'--','--inside','--stage','refine','--iteration',str(iteration)],check=True,env=env)
                subprocess.run([BLENDER,'--python-exit-code','1','-b',str(OUT/'scene.blend'),'-t','8','-P',str(__file__),'--','--inside','--stage','render','--frames',frames,'--preview'],check=True,env=env)
                inspect_previews()
            # The surgical repair follows the original build and both preserved refinements.
            matched = '1,113,145,240'
            subprocess.run([BLENDER, '--python-exit-code', '1', '-b', str(OUT/'scene.blend'), '-t', '8', '-P', str(__file__),
                            '--', '--inside', '--stage', 'render', '--frames', matched, '--preview'], check=True, env=env)
            baseline = OUT/'preview'/'base'
            baseline.mkdir(exist_ok=True)
            for frame in [1, 113, 145, 240]:
                shutil.copy2(OUT/'preview'/f'{frame:04d}.png', baseline/f'{frame:04d}.png')
            subprocess.run([BLENDER, '--python-exit-code', '1', '-b', str(OUT/'scene.blend'), '-t', '8', '-P', str(__file__),
                            '--', '--inside', '--stage', 'diagnose'], check=True, env=env)
            confirmation = floor_color_measurements('neutral', [1, 113, 240])
            assert min(row['gradient_reduction_pct'] for row in confirmation) > 30, 'Neutral diagnostic did not isolate Base Color'
            for iteration in [1, 2]:
                subprocess.run([BLENDER, '--python-exit-code', '1', '-b', str(OUT/'scene.blend'), '-t', '8', '-P', str(__file__),
                                '--', '--inside', '--stage', 'floorcolor', '--iteration', str(iteration)], check=True, env=env)
                subprocess.run([BLENDER, '--python-exit-code', '1', '-b', str(OUT/'scene.blend'), '-t', '8', '-P', str(__file__),
                                '--', '--inside', '--stage', 'render', '--frames', matched, '--preview'], check=True, env=env)
                inspect_previews()
    if args.stage == 'all':
        subprocess.run([BLENDER,'--python-exit-code','1','-b',str(OUT/'scene.blend'),'-t','8','-P',str(__file__),'--','--inside','--stage','pigmentdiagnose'],check=True,env=env)
        for iteration in [1,2]:
            make_painting(iteration)
            make_glaze_maps()
            subprocess.run([BLENDER,'--python-exit-code','1','-b',str(OUT/'scene.blend'),'-t','8','-P',str(__file__),'--','--inside','--stage','surgical','--iteration',str(iteration)],check=True,env=env)
            subprocess.run([BLENDER,'--python-exit-code','1','-b',str(OUT/'scene.blend'),'-t','8','-P',str(__file__),'--','--inside','--stage','render','--frames','1,90,113,145,240','--preview'],check=True,env=env)
            inspect_previews()
        # The verified material repairs are followed by source-shaped gallery lighting.
        subprocess.run([BLENDER,'--python-exit-code','1','-b',str(OUT/'scene.blend'),'-t','8','-P',str(__file__),
                        '--','--inside','--stage','lightingaudit'],check=True,env=env)
        save_product_masks()
        for iteration in [1,2,3]:
            subprocess.run([BLENDER,'--python-exit-code','1','-b',str(OUT/'scene.blend'),'-t','8','-P',str(__file__),
                            '--','--inside','--stage','lighting','--iteration',str(iteration)],check=True,env=env)
            subprocess.run([BLENDER,'--python-exit-code','1','-b',str(OUT/'scene.blend'),'-t','8','-P',str(__file__),
                            '--','--inside','--stage','render','--frames','1,90,113,145,240','--preview'],check=True,env=env)
            inspect_previews()
            lighting_measurements(iteration)
        subprocess.run([BLENDER,'--python-exit-code','1','-b',str(OUT/'scene.blend'),'-t','8','-P',str(__file__),
                        '--','--inside','--stage','sourcecheck'],check=True,env=env)
    if args.stage == 'refine':
        if args.iteration==2:make_painting()
        subprocess.run([BLENDER,'--python-exit-code','1','-b',str(OUT/'scene.blend'),'-t','8','-P',str(__file__),'--','--inside','--stage','refine','--iteration',str(args.iteration)],check=True,env=env)
    if args.stage == 'physicscheck':
        subprocess.run([BLENDER,'--python-exit-code','1','-b',str(TMP/'physics_source.blend'),'-t','8','-P',str(__file__),'--','--inside','--stage','physicscheck','--iteration',str(args.iteration)],check=True,env=env)
    if args.stage in ('render','all'):
        processes=[]
        # All workers respect the allocated CUDA_VISIBLE_DEVICES GPU.
        for worker in range(args.workers):
            frames=','.join(str(f) for f in range(1+worker,241,args.workers))
            log=open(OUT/f'render_worker_{worker}.log','w')
            command=[BLENDER,'--python-exit-code','1','-b',str(OUT/'scene.blend'),'-t','4','-P',str(__file__),'--','--inside','--stage','render','--frames',frames]
            processes.append((subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT,env=env),log))
        for p,log in processes:
            if p.wait(): raise RuntimeError('A render worker failed; consult worker logs')
            log.close()
        encode()
        if args.stage=='all':
            subprocess.run([BLENDER,'--python-exit-code','1','-b',str(OUT/'scene.blend'),'-t','8','-P',str(__file__),'--','--inside','--stage','lightingcheck'],check=True,env=env)
            verify()
    if args.stage == 'encode': encode()
    if args.stage == 'surgical':
        make_painting(args.iteration)
        make_glaze_maps()
    if args.stage in ('diagnose', 'snapshot', 'floorcolor', 'surgical', 'audit', 'pigmentdiagnose', 'lightingaudit', 'lighting', 'lightingcheck', 'sourcecheck'):

        subprocess.run([BLENDER,'--python-exit-code','1','-b',str(OUT/'scene.blend'),'-t','8','-P',str(__file__),'--','--inside','--stage',args.stage,'--iteration',str(args.iteration)],check=True,env=env)
    if args.stage in ('surgical','all','lightingaudit'):save_product_masks()
    if args.stage == 'verify':verify()


def encode():
    subprocess.run(['ffmpeg','-y','-framerate','24','-i',str(OUT/'frames'/'%04d.png'),'-c:v','libx264','-preset','slow','-crf','17','-pix_fmt','yuv420p','-movflags','+faststart',str(OUT/'video.mp4')],check=True)


def inspect_previews():
    previous=OUT/'preview'/'inspection_previous';previous.mkdir(exist_ok=True)
    for path in (OUT/'preview').iterdir():
        if path.is_file() and path.suffix.lower() in ('.jpg', '.jpeg'):
            path.replace(previous/path.name)
    subprocess.run(['@ARGUS_PYTHON@',str(ROOT/'lookdev_inspect.py'),str(OUT/'preview'),'--out',str(OUT/'preview')],check=True)


def lighting_measurements(iteration):
    import cv2
    import numpy as np
    rows = []
    folder = OUT/'preview'/f'lighting_iteration{iteration}'
    folder.mkdir(exist_ok=True)
    for frame in [1,90,113,145,240]:
        base = cv2.imread(str(OUT/'preview'/'lighting_base'/f'{frame:04d}.png'))
        current = cv2.imread(str(OUT/'preview'/f'{frame:04d}.png'))
        mask = cv2.imread(str(OUT/'preview'/'masks'/f'{frame:04d}.png'), 0)
        mask = cv2.erode(mask, np.ones((3,3),np.uint8)) > 0
        base_gray = cv2.cvtColor(base,cv2.COLOR_BGR2GRAY)
        current_gray = cv2.cvtColor(current,cv2.COLOR_BGR2GRAY)
        old_median = float(np.median(base_gray[mask]))
        new_median = float(np.median(current_gray[mask]))
        rows.append({'frame':frame,'baseline_product_median':old_median,
                     'new_product_median':new_median,'delta_pct':100*(new_median/old_median-1),
                     'product_highlight_clip_pct':float((current_gray[mask]>=250).mean()*100)})
    for path in (OUT/'preview').iterdir():
        if path.is_file() and path.suffix.lower() in ['.png','.jpg']:
            shutil.copy2(path,folder/path.name)
    (OUT/f'lighting_iteration{iteration}_measurements.json').write_text(json.dumps(rows,indent=2))
    print('LIGHTING_MEASUREMENTS',json.dumps(rows),flush=True)
    return rows


def floor_color_measurements(variant, frames):
    import cv2
    import numpy as np
    rows = []
    # This conservative floor-only ROI excludes the product, debris and their principal reflections.
    # Keep its pixel boundaries identical between the preserved camera's matched frames.
    for frame in frames:
        energies = {}
        for name in ['base', variant]:
            image = cv2.imread(str(OUT/'preview'/name/f'{frame:04d}.png'))
            assert image is not None, f'Missing matched diagnostic {name} frame {frame}'
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)
            gray = cv2.GaussianBlur(gray, (0, 0), 1)
            dx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3) / 8
            dy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3) / 8
            magnitude = np.hypot(dx, dy)[600:705, 800:1180]
            energies[name] = {'gradient_mean': float(magnitude.mean()),
                              'high_contrast_excess': float(np.maximum(magnitude - 2, 0).mean())}
        rows.append({'frame': frame, 'energies': energies,
                     'gradient_reduction_pct': 100 * (1 - energies[variant]['gradient_mean'] / energies['base']['gradient_mean']),
                     'high_contrast_reduction_pct': 100 * (1 - energies[variant]['high_contrast_excess'] / energies['base']['high_contrast_excess'])})
    report = {'roi_xyxy': [800, 600, 1180, 705], 'blur_sigma_px': 1,
              'metric': 'Mean normalized Sobel magnitude and mean excess above 2 gray levels per pixel',
              'variant': variant, 'frames': rows}
    (OUT/f'floor_{variant}_measurements.json').write_text(json.dumps(report, indent=2))
    return rows


def verify():
    import cv2
    import numpy as np
    paths=[OUT/'frames'/f'{f:04d}.png' for f in range(1,241)]
    sizes=[];differences=[];previous=None
    for path in paths:
        image=cv2.imread(str(path));assert image is not None,f'Missing or invalid frame {path}'
        assert image.shape==(720,1280,3),str(path)
        sizes.append(path.stat().st_size);small=cv2.resize(image,(320,180)).astype(np.float32)
        if previous is not None:differences.append(float(np.abs(small-previous).mean()))
        previous=small
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=width,height,codec_name,pix_fmt,r_frame_rate,nb_read_frames,duration','-of','json',str(OUT/'video.mp4')]))['streams'][0]
    assert probe['nb_read_frames']=='240' and probe['pix_fmt']=='yuv420p' and probe['r_frame_rate']=='24/1'
    assert probe['width']==1280 and probe['height']==720 and probe['codec_name']=='h264'
    assert abs(float(probe['duration'])-10)<.001
    forbidden=[]
    for pattern in ['*.vdb','*.uni','*.bphys','*.npz']:
        forbidden.extend(str(p.relative_to(ROOT)) for p in ROOT.rglob(pattern))
    assert not forbidden,forbidden
    report={'frame_count':240,'resolution':[1280,720],'video':probe,'blend_bytes':(OUT/'scene.blend').stat().st_size,'png_total_bytes':sum(sizes),'mean_adjacent_frame_difference':float(np.mean(differences)),'quartile_adjacent_frame_difference':[float(np.mean(q)) for q in np.array_split(differences,4)],'forbidden_cache_files_in_workspace':forbidden}
    (OUT/'delivery_audit.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
    subprocess.run(['@ARGUS_PYTHON@',str(ROOT/'lookdev_inspect.py'),str(OUT/'frames'),'--out',str(OUT/'preview')],check=True)


def inside_blender(args):
    import bpy
    import numpy as np
    from mathutils import Vector, Matrix, Quaternion
    from mathutils.geometry import tessellate_polygon
    random.seed(SEED)
    bpy.context.preferences.filepaths.save_version=0
    def material(name, color, roughness=.4, metallic=0):
        m=bpy.data.materials.new(name); m.use_nodes=True
        p=m.node_tree.nodes.get('Principled BSDF')
        p.inputs['Base Color'].default_value=(*color,1)
        p.inputs['Roughness'].default_value=roughness
        p.inputs['Metallic'].default_value=metallic
        return m,p
    def cube(name, loc, scale, mat, bevel=.01, collider=False):
        bpy.ops.mesh.primitive_cube_add(size=1,location=loc); o=bpy.context.object; o.name=name
        o.dimensions=scale; bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
        if mat:o.data.materials.append(mat)
        if bevel:
            b=o.modifiers.new('Hand finished edge','BEVEL'); b.width=bevel; b.segments=3
            n=o.modifiers.new('Corner normals','WEIGHTED_NORMAL')
        if collider:
            bpy.ops.rigidbody.object_add(); o.rigid_body.type='PASSIVE';o.rigid_body.collision_shape='BOX'
            o.rigid_body.friction=.48;o.rigid_body.restitution=.1;o.rigid_body.use_margin=True;o.rigid_body.collision_margin=.0001
        return o
    def area(name,loc,target,energy,color,size,size_y=None):
        d=bpy.data.lights.new(name,'AREA');d.energy=energy;d.color=color;d.shape='RECTANGLE';d.size=size;d.size_y=size_y or size
        o=bpy.data.objects.new(name,d);bpy.context.collection.objects.link(o);o.location=loc
        o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler();return o
    def setup_gpu(scene):
        p=bpy.context.preferences.addons['cycles'].preferences;p.compute_device_type='OPTIX';p.get_devices()
        for d in p.devices:d.use=d.type=='OPTIX'
        scene.render.engine='CYCLES';scene.cycles.device='GPU';scene.cycles.samples=64
        scene.cycles.use_denoising=True;scene.cycles.denoiser='OPTIX';scene.cycles.use_adaptive_sampling=True;scene.cycles.adaptive_threshold=.025
        scene.cycles.max_bounces=12;scene.cycles.diffuse_bounces=4;scene.cycles.glossy_bounces=6;scene.cycles.transmission_bounces=8
        scene.cycles.transparent_max_bounces=32;scene.cycles.volume_bounces=2
        scene.cycles.sample_clamp_indirect=5;scene.cycles.volume_step_rate=.75
        scene.render.resolution_x=1280;scene.render.resolution_y=720;scene.render.resolution_percentage=100
        scene.render.image_settings.file_format='PNG';scene.render.image_settings.color_mode='RGB';scene.render.image_settings.color_depth='8'
        scene.render.fps=24;scene.render.film_transparent=False
        scene.view_settings.view_transform='AgX';scene.view_settings.look='AgX - Medium High Contrast';scene.view_settings.exposure=-.35
        scene.render.use_motion_blur=True;scene.render.motion_blur_shutter=.22
    def repair_source(scene):
        source=bpy.data.collections['Physics source | enable world to resimulate at 60 fps']
        bodies=bpy.data.collections.get('Raw physics bodies') or bpy.data.collections.new('Raw physics bodies')
        bonds=bpy.data.collections.get('Raw physics constraints') or bpy.data.collections.new('Raw physics constraints')
        for collection in [bodies,bonds]:
            if collection.name not in source.children:source.children.link(collection)
        for obj in list(source.objects):
            target=bodies if obj.rigid_body else bonds
            if obj.name not in target.objects:target.objects.link(obj)
        scene.rigidbody_world.collection=bodies;scene.rigidbody_world.constraints=bonds;scene.rigidbody_world.enabled=False
        source.hide_viewport=False;bpy.context.view_layer.update()
        for obj in bodies.objects:
            if obj.rigid_body_constraint:
                bpy.context.view_layer.objects.active=obj
                obj.select_set(True);bpy.ops.rigidbody.constraint_remove();obj.select_set(False)
        source.hide_viewport=True
    def preservation_snapshot(scene):
        import hashlib
        def digest(value):
            return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
        floor = bpy.data.objects['Polished stone floor | passive collider']
        principled = floor.active_material.node_tree.nodes.get('Principled BSDF')
        def socket_value(socket):
            value = getattr(socket, 'default_value', None)
            return list(value) if hasattr(value, '__len__') and not isinstance(value, str) else value
        def input_branch(socket):
            branches = []
            for link in socket.links:
                node = link.from_node
                branches.append({'type': node.bl_idname, 'name': node.name,
                                 'operation': getattr(node, 'operation', None),
                                 'inputs': [input_branch(v) for v in node.inputs]})
            return {'value': socket_value(socket), 'branches': branches}
        noncolor = {v.identifier: input_branch(v) for v in principled.inputs if v.name != 'Base Color'}
        output = floor.active_material.node_tree.nodes.get('Material Output')
        noncolor['Displacement'] = input_branch(output.inputs['Displacement'])
        bodies = sorted([o for o in scene.objects if o.name.startswith('Baked Bullet porcelain')], key=lambda o: o.name)
        transform_hashes = []
        camera_hashes = []
        for frame in range(1, 241):
            scene.frame_set(frame)
            graph = bpy.context.evaluated_depsgraph_get()
            matrices = [[list(row) for row in o.evaluated_get(graph).matrix_world] for o in bodies]
            transform_hashes.append(digest(matrices))
            camera_hashes.append(digest([list(row) for row in scene.camera.matrix_world]))
        geometry = {'vertices': [list(v.co) for v in floor.data.vertices],
                    'faces': [list(p.vertices) for p in floor.data.polygons],
                    'matrix': [list(row) for row in floor.matrix_world],
                    'modifiers': [(m.name, m.type, getattr(m, 'width', None), getattr(m, 'segments', None)) for m in floor.modifiers],
                    'collision': {key: getattr(floor.rigid_body, key) for key in
                                  ['type', 'collision_shape', 'friction', 'restitution', 'use_margin', 'collision_margin']}}
        lights = [(o.name, list(o.location), list(o.rotation_euler), o.data.energy,
                   list(o.data.color), getattr(o.data, 'size', None)) for o in scene.objects if o.type == 'LIGHT']
        settings = {'fps': scene.render.fps, 'end': scene.frame_end, 'samples': scene.cycles.samples,
                    'device': scene.cycles.device, 'denoiser': scene.cycles.denoiser,
                    'resolution': [scene.render.resolution_x, scene.render.resolution_y],
                    'view': scene.view_settings.view_transform, 'look': scene.view_settings.look,
                    'exposure': scene.view_settings.exposure, 'lens': scene.camera.data.lens,
                    'fstop': scene.camera.data.dof.aperture_fstop,
                    'motion_blur': scene.render.use_motion_blur,
                    'shutter': scene.render.motion_blur_shutter,
                    'bounces': [scene.cycles.max_bounces, scene.cycles.diffuse_bounces,
                                scene.cycles.glossy_bounces, scene.cycles.transmission_bounces,
                                scene.cycles.transparent_max_bounces, scene.cycles.volume_bounces]}
        scene.frame_set(1)
        return {'presentation_transform_sha256': transform_hashes, 'camera_transform_sha256': camera_hashes,
                'floor_collision_sha256': digest(geometry), 'noncolor_shader_sha256': digest(noncolor),
                'lights_sha256': digest(lights), 'delivery_settings': settings}
    def geological_floor_color(scene, iteration):
        floor = bpy.data.objects['Polished stone floor | passive collider']
        original = floor.active_material
        stone = original.copy()
        stone.name = 'Grigio limestone | shared geological coloration'
        # Only the Base Color connection changes. Existing polish and relief survive the copy.
        nodes = stone.node_tree.nodes
        links = stone.node_tree.links
        principled = nodes.get('Principled BSDF')
        for link in list(principled.inputs['Base Color'].links):
            links.remove(link)
        field = bpy.data.objects.get('Geological coordinates | stationary metres')
        if field is None:
            field = bpy.data.objects.new('Geological coordinates | stationary metres', None)
            scene.collection.objects.link(field)
        field.matrix_world = Matrix.Identity(4)
        def node(kind, name):
            result = nodes.new(kind)
            result.name = 'Geology | ' + name
            result.label = name
            return result
        def noise(name, scale, detail):
            result = node('ShaderNodeTexNoise', name)
            result.inputs['Scale'].default_value = scale
            result.inputs['Detail'].default_value = detail
            result.inputs['Roughness'].default_value = .56
            return result
        def ramp(name, entries):
            result = node('ShaderNodeValToRGB', name)
            result.color_ramp.interpolation = 'EASE'
            result.color_ramp.elements.remove(result.color_ramp.elements[1])
            for index, (position, color) in enumerate(entries):
                element = result.color_ramp.elements[0] if index == 0 else result.color_ramp.elements.new(position)
                element.position = position
                element.color = color
            return result
        coord = node('ShaderNodeTexCoord', 'World field in metres')
        coord.object = field
        mapping = node('ShaderNodeMapping', 'Metric coordinates')
        links.new(coord.outputs['Object'], mapping.inputs['Vector'])
        warp = noise('Broad geological warp | 0.55 m', 1 / .55, 4)
        links.new(mapping.outputs['Vector'], warp.inputs['Vector'])
        center = node('ShaderNodeVectorMath', 'Centered warp')
        center.operation = 'SUBTRACT'
        center.inputs[1].default_value = (.5, .5, .5)
        links.new(warp.outputs['Color'], center.inputs[0])
        amplitude = node('ShaderNodeVectorMath', 'Warp amplitude in metres')
        amplitude.operation = 'SCALE'
        amplitude.inputs['Scale'].default_value = .06
        links.new(center.outputs['Vector'], amplitude.inputs[0])
        warped = node('ShaderNodeVectorMath', 'Shared warped geological field')
        warped.operation = 'ADD'
        links.new(mapping.outputs['Vector'], warped.inputs[0])
        links.new(amplitude.outputs['Vector'], warped.inputs[1])
        broad = noise('Matrix veiling | 1.1 m', 1 / 1.1, 3)
        fine = noise('Matrix grain | 0.13 m', 1 / .13, 3)
        for texture in [broad, fine]:
            links.new(warped.outputs['Vector'], texture.inputs['Vector'])
        weighted = []
        for texture, weight in [(broad, .80), (fine, .20)]:
            multiply = node('ShaderNodeMath', texture.label + ' weight')
            multiply.operation = 'MULTIPLY'
            multiply.inputs[1].default_value = weight
            links.new(texture.outputs['Fac'], multiply.inputs[0])
            weighted.append(multiply)
        combined = node('ShaderNodeMath', 'Multiscale matrix')
        combined.operation = 'ADD'
        links.new(weighted[0].outputs[0], combined.inputs[0])
        links.new(weighted[1].outputs[0], combined.inputs[1])
        matrix = ramp('Muted grey mineral matrix', [
            (.20, (.055, .067, .072, 1)), (.40, (.078, .090, .094, 1)),
            (.60, (.116, .126, .123, 1)), (.80, (.150, .151, .137, 1))])
        links.new(combined.outputs[0], matrix.inputs['Fac'])
        direction = node('ShaderNodeMapping', 'Oblique mineral bedding')
        direction.inputs['Rotation'].default_value = (0, 0, .72)
        links.new(warped.outputs['Vector'], direction.inputs['Vector'])
        wave = node('ShaderNodeTexWave', 'Warped sparse mineral bands')
        wave.wave_type = 'BANDS'
        wave.bands_direction = 'X'
        wave.inputs['Scale'].default_value = .42
        wave.inputs['Distortion'].default_value = 3.4
        wave.inputs['Detail'].default_value = 4
        wave.inputs['Detail Scale'].default_value = .85
        wave.inputs['Detail Roughness'].default_value = .56
        links.new(direction.outputs['Vector'], wave.inputs['Vector'])
        bands = ramp('Sparse feathered mineral width', [
            (0, (0, 0, 0, 1)), (.455, (0, 0, 0, 1)),
            (.485, (1, 1, 1, 1)), (.515, (1, 1, 1, 1)),
            (.545, (0, 0, 0, 1)), (1, (0, 0, 0, 1))])
        links.new(wave.outputs['Fac'], bands.inputs['Fac'])
        interrupted = node('ShaderNodeMath', 'Low frequency mineral interruption')
        interrupted.operation = 'MULTIPLY'
        links.new(bands.outputs['Color'], interrupted.inputs[0])
        links.new(broad.outputs['Fac'], interrupted.inputs[1])
        mineral = node('ShaderNodeMixRGB', 'Mineral over the shared matrix')
        mineral.inputs[2].default_value = (.180, .184, .165, 1)
        links.new(interrupted.outputs[0], mineral.inputs[0])
        links.new(matrix.outputs['Color'], mineral.inputs[1])
        # Reuse the verified slab-joint mask and joint color without adding a polish treatment.
        original_mix = nodes.get('Mix (Legacy)')
        joints = node('ShaderNodeMixRGB', 'Preserved slab boundaries')
        joints.inputs[2].default_value = original_mix.inputs[2].default_value
        links.new(original_mix.inputs[0].links[0].from_socket, joints.inputs[0])
        links.new(mineral.outputs['Color'], joints.inputs[1])
        links.new(joints.outputs['Color'], principled.inputs['Base Color'])
        for obj in scene.objects:
            if obj.type == 'MESH':
                for slot in obj.material_slots:
                    if slot.material == original:
                        slot.material = stone
        scene['floor_color_iteration'] = iteration
        return stone
    def porcelain_snapshot(scene):
        import hashlib
        report = preservation_snapshot(scene)
        geometry = hashlib.sha256()
        uvs = hashlib.sha256()
        assignments = hashlib.sha256()
        dynamics = hashlib.sha256()
        meshes = sorted({o.data for o in scene.objects if o.type == 'MESH' and
                         (o.name.startswith('Baked Bullet porcelain') or o.rigid_body)}, key=lambda m:m.name)
        for mesh in meshes:
            vertices = np.empty(len(mesh.vertices)*3,np.float32)
            mesh.vertices.foreach_get('co',vertices)
            loops = np.empty(len(mesh.loops),np.int32)
            mesh.loops.foreach_get('vertex_index',loops)
            indices = np.empty(len(mesh.polygons),np.int32)
            mesh.polygons.foreach_get('material_index',indices)
            geometry.update(mesh.name.encode());geometry.update(vertices.tobytes());geometry.update(loops.tobytes())
            assignments.update(mesh.name.encode());assignments.update(indices.tobytes())
            for layer in mesh.uv_layers:
                values = np.empty(len(layer.data)*2,np.float32)
                layer.data.foreach_get('uv',values)
                uvs.update(mesh.name.encode());uvs.update(layer.name.encode());uvs.update(values.tobytes())
        for obj in sorted(scene.objects,key=lambda o:o.name):
            if obj.rigid_body:
                rb = obj.rigid_body
                dynamics.update(json.dumps([obj.name,rb.type,rb.mass,rb.collision_shape,rb.friction,
                                           rb.restitution,rb.collision_margin,rb.linear_damping,rb.angular_damping]).encode())
            if obj.rigid_body_constraint:
                constraint = obj.rigid_body_constraint
                dynamics.update(json.dumps([obj.name,constraint.type,constraint.object1.name,
                                           constraint.object2.name,constraint.use_breaking,
                                           constraint.breaking_threshold,constraint.disable_collisions]).encode())
            if obj.animation_data and obj.animation_data.action:
                for curve in obj.animation_data.action.fcurves:
                    values = [(list(point.co),point.interpolation) for point in curve.keyframe_points]
                    dynamics.update(json.dumps([obj.name,curve.data_path,curve.array_index,values]).encode())
        report.update({'ceramic_and_collider_geometry_sha256':geometry.hexdigest(),
                       'original_uv_sha256':uvs.hexdigest(),'polygon_material_indices_sha256':assignments.hexdigest(),
                       'rigid_body_constraints_and_animation_sha256':dynamics.hexdigest()})
        return report

    def product_masks(scene):
        from bpy_extras.object_utils import world_to_camera_view
        projected_frames = {}
        for frame in [1,90,113,145,240]:
            scene.frame_set(frame)
            triangles = []
            graph = bpy.context.evaluated_depsgraph_get()
            for obj in scene.objects:
                if not obj.name.startswith('Baked Bullet porcelain'):continue
                mesh = obj.data;mesh.calc_loop_triangles()
                matrix = obj.evaluated_get(graph).matrix_world
                projected = [world_to_camera_view(scene,scene.camera,matrix@v.co) for v in mesh.vertices]
                pixels = np.array([(v.x*1280,(1-v.y)*720) for v in projected],np.int32)
                for triangle in mesh.loop_triangles:
                    triangles.append(pixels[list(triangle.vertices)].tolist())
            projected_frames[str(frame)] = triangles
        (TMP/'product_projection.json').write_text(json.dumps(projected_frames))
        scene.frame_set(1)

    def porcelain_finish(scene, iteration):
        glaze = bpy.data.materials['Cobalt peony | fired porcelain glaze']
        nodes = glaze.node_tree.nodes;links = glaze.node_tree.links
        principled = nodes.get('Principled BSDF')
        # The existing exterior image stays on its original UV coordinates.
        painting = bpy.data.images.load(str(OUT/'porcelain_paint.png'),check_existing=False)
        painting.pack()
        image_node = principled.inputs['Base Color'].links[0].from_node
        image_node.image = painting
        image_node.label = 'Shaded cobalt below clear glaze | original exterior UVs'
        for node in list(nodes):
            if node.name.startswith('Glaze | '):nodes.remove(node)
        for socket_name in ['Normal','Coat Normal','Coat Weight','Coat Roughness','Roughness']:
            for link in list(principled.inputs[socket_name].links):links.remove(link)
        principled.inputs['IOR'].default_value = 1.51
        principled.inputs['Metallic'].default_value = 0
        principled.inputs['Specular Tint'].default_value = (1,1,1,1)
        uv = nodes.new('ShaderNodeUVMap');uv.name = 'Glaze | original-vase UV coordinates'
        uv.uv_map = 'Original vase decoration'
        def control_image(filename,name):
            node = nodes.new('ShaderNodeTexImage');node.name = 'Glaze | '+name
            node.image = bpy.data.images.load(str(OUT/filename),check_existing=False)
            node.image.colorspace_settings.name = 'Non-Color';node.image.pack()
            node.interpolation = 'Linear';links.new(uv.outputs['UV'],node.inputs['Vector'])
            return node
        height = control_image('glaze_height.png','rest-space broad firing undulation')
        finish = control_image('glaze_finish.png','independent kiln finish variation')
        for name,low,high in [('Coat Weight',.76,.94),('Coat Roughness',.10,.17),('Roughness',.14,.21)]:
            node = nodes.new('ShaderNodeMapRange');node.name = 'Glaze | '+name
            node.inputs['To Min'].default_value = low;node.inputs['To Max'].default_value = high
            links.new(finish.outputs['Color'],node.inputs['Value']);links.new(node.outputs['Result'],principled.inputs[name])
        bump = nodes.new('ShaderNodeBump');bump.name = 'Glaze | independent coat waviness'
        bump.inputs['Distance'].default_value = .000060 if iteration == 1 else .000045
        bump.inputs['Strength'].default_value = .23 if iteration == 1 else .20
        links.new(height.outputs['Color'],bump.inputs['Height']);links.new(bump.outputs['Normal'],principled.inputs['Coat Normal'])
        # Exposed inner faces dominate the physical settled poses. Their satin response
        # and the cut faces receive separate, restrained matte ceramic finishes.
        for name,color_low,color_high,roughness in [
            ('Fresh ceramic fracture | matte ivory',(.61,.59,.55,1),(.69,.67,.63,1),(.58,.79)),
            ('Interior porcelain | warm white satin',(.61,.60,.57,1),(.69,.68,.64,1),(.60,.77))]:
            material = bpy.data.materials[name];material.use_nodes=True
            material.node_tree.nodes.clear();nodes = material.node_tree.nodes;links = material.node_tree.links
            output = nodes.new('ShaderNodeOutputMaterial');principled = nodes.new('ShaderNodeBsdfPrincipled')
            principled.inputs['Coat Weight'].default_value = 0
            principled.inputs['IOR'].default_value = 1.51
            links.new(principled.outputs['BSDF'],output.inputs['Surface'])
            coords = nodes.new('ShaderNodeTexCoord');coords.label = 'Object-bound local coordinates in metres'
            broad = nodes.new('ShaderNodeTexNoise');broad.inputs['Scale'].default_value = 55
            broad.inputs['Detail'].default_value = 2;links.new(coords.outputs['Object'],broad.inputs['Vector'])
            color = nodes.new('ShaderNodeValToRGB')
            color.color_ramp.elements[0].color = color_low;color.color_ramp.elements[1].color = color_high
            links.new(broad.outputs['Fac'],color.inputs['Fac']);links.new(color.outputs['Color'],principled.inputs['Base Color'])
            rough = nodes.new('ShaderNodeMapRange');rough.inputs['To Min'].default_value = roughness[0]
            rough.inputs['To Max'].default_value = roughness[1]
            links.new(broad.outputs['Fac'],rough.inputs['Value']);links.new(rough.outputs['Result'],principled.inputs['Roughness'])
            grain = nodes.new('ShaderNodeTexNoise');grain.inputs['Scale'].default_value = 2200
            grain.inputs['Detail'].default_value = 2;links.new(coords.outputs['Object'],grain.inputs['Vector'])
            bump = nodes.new('ShaderNodeBump');bump.inputs['Distance'].default_value = .000025
            bump.inputs['Strength'].default_value = .18 if iteration == 1 else .10
            links.new(grain.outputs['Fac'],bump.inputs['Height']);links.new(bump.outputs['Normal'],principled.inputs['Normal'])
        scene['porcelain_material_iteration'] = iteration
        scene['physics_cache_directory'] = str(TMP)
        for obj in scene.objects:
            for system in obj.particle_systems:system.point_cache.use_disk_cache=False

    def lighting_snapshot(scene):
        import hashlib
        report = porcelain_snapshot(scene)
        report.pop('lights_sha256')
        surfaces = hashlib.sha256()
        architecture = hashlib.sha256()
        for obj in sorted(scene.objects, key=lambda obj: obj.name):
            if obj.type != 'MESH' or obj.name.startswith('Source haze'):
                continue
            architecture.update(json.dumps([obj.name, list(obj.location), list(obj.rotation_euler),
                                            list(obj.scale), obj.hide_render,
                                            [collection.name for collection in obj.users_collection
                                             if not collection.name.startswith('Source receivers')]]).encode())
            for mat in obj.data.materials:
                if mat and mat.use_nodes and any(link.to_socket.name == 'Surface' for link in mat.node_tree.links):
                    surfaces.update(mat.name.encode())
                    for node in mat.node_tree.nodes:
                        values = []
                        for socket in node.inputs:
                            value = getattr(socket, 'default_value', None)
                            values.append(list(value) if hasattr(value, '__len__') and not isinstance(value, str) else value)
                        surfaces.update(json.dumps([node.name, node.bl_idname, values,
                                                   getattr(node, 'operation', None)]).encode())
                    surfaces.update(json.dumps([(link.from_node.name, link.from_socket.identifier,
                                                 link.to_node.name, link.to_socket.identifier)
                                                for link in mat.node_tree.links]).encode())
        report['existing_architecture_sha256'] = architecture.hexdigest()
        report['existing_surface_materials_sha256'] = surfaces.hexdigest()
        return report

    def source_isolation(scene, key_name, background_names, folder):
        folder.mkdir(parents=True, exist_ok=True)
        lights = [obj for obj in scene.objects if obj.type == 'LIGHT']
        saved = {obj.name: obj.data.energy for obj in lights}
        world = scene.world.node_tree.nodes.get('Background')
        ambient = world.inputs['Strength'].default_value
        volume_objects = [obj for obj in scene.objects if obj.type == 'MESH' and any(
            mat and mat.use_nodes and any(link.to_socket.name == 'Volume' for link in mat.node_tree.links)
            for mat in obj.data.materials)]
        visibility = {obj.name: obj.hide_render for obj in volume_objects}
        density_controls = {}
        for obj in volume_objects:
            for mat in obj.data.materials:
                if mat and mat.use_nodes:
                    density_controls[mat.name] = [(node.name, float(node.inputs[1].default_value))
                        for node in mat.node_tree.nodes if node.bl_idname == 'ShaderNodeMath'
                        and node.operation == 'MULTIPLY']
        try:
            world.inputs['Strength'].default_value = 0
            for obj in volume_objects:
                obj.hide_render = True
            scene.frame_set(1)
            for variant, active in [('key_only', [key_name]), ('background_only', background_names)]:
                for obj in lights:
                    obj.data.energy = saved[obj.name] if obj.name in active else 0
                scene.render.filepath = str(folder / (variant + '.png'))
                bpy.ops.render.render(write_still=True)
            world.inputs['Strength'].default_value = ambient
            for obj in lights:
                obj.data.energy = saved[obj.name]
            scene.render.filepath = str(folder / 'combined_no_volume.png')
            bpy.ops.render.render(write_still=True)
        finally:
            world.inputs['Strength'].default_value = ambient
            for obj in lights:
                obj.data.energy = saved[obj.name]
            for obj in volume_objects:
                obj.hide_render = visibility[obj.name]
            for name, controls in density_controls.items():
                nodes = bpy.data.materials[name].node_tree.nodes
                for node_name, value in controls:
                    nodes[node_name].inputs[1].default_value = value
        restored = all(obj.data.energy == saved[obj.name] for obj in lights)
        restored = restored and world.inputs['Strength'].default_value == ambient
        restored = restored and all(obj.hide_render == visibility[obj.name] for obj in volume_objects)
        restored = restored and all(bpy.data.materials[name].node_tree.nodes[node_name].inputs[1].default_value == value
                                    for name, controls in density_controls.items() for node_name, value in controls)
        assert restored, 'Source-isolation restoration failed'
        (folder / 'restoration.json').write_text(json.dumps({'restored': restored, 'energy': saved,
                                                          'ambient': ambient, 'volume_visibility': visibility,
                                                          'density_controls': density_controls}, indent=2))

    if args.stage == 'lightingaudit':
        scene = bpy.context.scene
        baseline = lighting_snapshot(scene)
        (OUT / 'lighting_preservation_baseline.json').write_text(json.dumps(baseline, indent=2))
        objects = [{'name': obj.name, 'type': obj.type, 'location': list(obj.location),
                    'dimensions': list(obj.dimensions), 'matrix': [list(row) for row in obj.matrix_world],
                    'collections': [collection.name for collection in obj.users_collection],
                    'materials': [mat.name if mat else None for mat in obj.data.materials] if obj.type == 'MESH' else [],
                    'hidden': obj.hide_render} for obj in scene.objects]
        lights = [{'name': obj.name, 'location': list(obj.location), 'rotation': list(obj.rotation_euler),
                   'energy': obj.data.energy, 'color': list(obj.data.color), 'size': obj.data.size,
                   'size_y': obj.data.size_y, 'spread': obj.data.spread,
                   'receiver': obj.light_linking.receiver_collection.name if obj.light_linking.receiver_collection else None}
                  for obj in scene.objects if obj.type == 'LIGHT']
        images = []
        for image in bpy.data.images:
            images.append({'name': image.name, 'filename': image.filepath, 'size': list(image.size),
                           'packed': bool(image.packed_file), 'colorspace': image.colorspace_settings.name})
        hdr = next(image for image in bpy.data.images if 'blinds_4k' in image.name)
        pixels = np.empty(len(hdr.pixels), np.float32)
        hdr.pixels.foreach_get(pixels)
        (OUT / 'lighting_asset_audit.json').write_text(json.dumps({'objects': objects, 'lights': lights,
            'images': images, 'hdr_max': float(pixels.reshape(-1,4)[:,:3].max()),
            'hdr_mean': float(pixels.reshape(-1,4)[:,:3].mean()), 'scale': scene.unit_settings.scale_length}, indent=2))
        print('LIGHTING_ASSET_AUDIT', json.dumps({'lights': lights, 'images': images}), flush=True)
        product_masks(scene)
        setup_gpu(scene)
        folder = OUT / 'preview' / 'lighting_base'
        folder.mkdir(parents=True, exist_ok=True)
        for frame in [1,90,113,145,240]:
            for intermediate in range(scene.frame_current + 1, frame + 1):
                scene.frame_set(intermediate)
            scene.frame_set(frame)
            scene.render.filepath = str(folder / f'{frame:04d}.png')
            bpy.ops.render.render(write_still=True)
        source_isolation(scene, 'Porcelain softbox', ['Gallery warm reveal', 'Gallery cool recess',
                                                     'Distant cool skylight'], folder / 'isolation')
        return

    def gallery_source_lighting(scene, iteration):
        ceramic = bpy.data.collections.get('Source receivers | ceramic')
        if ceramic is None:
            ceramic = bpy.data.collections.new('Source receivers | ceramic')
            scene.collection.children.link(ceramic)
        floor_receivers = bpy.data.collections.get('Source receivers | floor')
        if floor_receivers is None:
            floor_receivers = bpy.data.collections.new('Source receivers | floor')
            scene.collection.children.link(floor_receivers)
        for obj in scene.objects:
            if obj.name.startswith('Baked Bullet porcelain') and obj.name not in ceramic.objects:
                ceramic.objects.link(obj)
        for name in ['Polished stone floor | passive collider', 'Distant stone floor']:
            obj = bpy.data.objects[name]
            if obj.name not in floor_receivers.objects:
                floor_receivers.objects.link(obj)

        def source(name, location, target, power, temperature, width, height, spread):
            obj = bpy.data.objects.get(name)
            if obj is None:
                data = bpy.data.lights.new(name, type='AREA')
                obj = bpy.data.objects.new(name, data)
                scene.collection.objects.link(obj)
            obj.location = location
            obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()
            data = obj.data
            data.shape = 'RECTANGLE'
            data.size = width
            data.size_y = height
            data.spread = math.radians(spread)
            data.color = (1, 1, 1)
            data.use_temperature = True
            data.temperature = temperature
            data.energy = power
            return obj

        key_power = {1: 110, 2: 25}.get(iteration, 18)
        key = source('PorcelainKey', (-1.0, -1.0, 1.05), (-.10, 0, .48),
                     key_power, 5000, .50, 1.10, 65)
        key.light_linking.receiver_collection = ceramic
        bpy.data.objects['Porcelain softbox'].data.energy = 45
        rim = bpy.data.objects['Cool rim']
        rim.data.energy = 100 if iteration < 3 else 80
        rim.light_linking.receiver_collection = ceramic
        bpy.data.objects['Long reflection strip'].data.energy = 45
        floor_power = 90 if iteration == 1 else 70
        floor_source = source('Cool floor reflection', (.55, -.30, 1.45), (.25, .8, 0),
                              floor_power, 7600, 1.45, 1.00, 85)
        floor_source.light_linking.receiver_collection = floor_receivers
        rotation = Matrix.Rotation(.46, 4, 'Z')
        def gallery_point(point):
            return rotation @ Vector(point)
        doorway_power = 650 if iteration == 1 else 450
        doorway = source('Warm doorway source', gallery_point((2.50, 12.8, 2.7)),
                         gallery_point((.72, 16.1, 1.4)), doorway_power, 3200, .80, 1.25, 90)
        doorway.light_linking.receiver_collection = None
        distant_power = 230 if iteration == 1 else 140
        distant = source('Distant cool skylight', gallery_point((1.85, 22, 3.7)),
                         gallery_point((1.85, 24, 1.6)), distant_power, 6300, 1.60, 1.60, 100)
        # Retain the middle-gallery sources and their original receiver membership.
        bpy.data.objects['Gallery warm reveal'].data.energy = 210
        bpy.data.objects['Gallery cool recess'].data.energy = 85
        scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .065
        # Replace broad ambient haze with depth-local scattering. Impact dust is preserved.
        for node in bpy.data.materials['Gallery aerial perspective'].node_tree.nodes:
            if node.bl_idname == 'ShaderNodeMath' and node.operation == 'MULTIPLY':
                node.inputs[1].default_value = 0

        haze_obj = bpy.data.objects.get('Source haze | tapered deep gallery')
        if haze_obj is None:
            haze = bpy.data.materials.new('Source haze | boundary-tapered scattering')
            haze.use_nodes = True
            nodes = haze.node_tree.nodes
            links = haze.node_tree.links
            nodes.clear()
            output = nodes.new('ShaderNodeOutputMaterial')
            scatter = nodes.new('ShaderNodeVolumeScatter')
            scatter.inputs['Color'].default_value = (1, 1, 1, 1)
            scatter.inputs['Anisotropy'].default_value = .35
            links.new(scatter.outputs['Volume'], output.inputs['Volume'])
            coords = nodes.new('ShaderNodeTexCoord')
            separate = nodes.new('ShaderNodeSeparateXYZ')
            links.new(coords.outputs['Generated'], separate.inputs['Vector'])
            envelope = []
            for axis in ['X', 'Y', 'Z']:
                opposite = nodes.new('ShaderNodeMath')
                opposite.operation = 'SUBTRACT'
                opposite.inputs[0].default_value = 1
                links.new(separate.outputs[axis], opposite.inputs[1])
                boundary = nodes.new('ShaderNodeMath')
                boundary.operation = 'MINIMUM'
                links.new(separate.outputs[axis], boundary.inputs[0])
                links.new(opposite.outputs[0], boundary.inputs[1])
                taper = nodes.new('ShaderNodeMath')
                taper.operation = 'MULTIPLY'
                taper.use_clamp = True
                taper.inputs[1].default_value = 1 / .15
                links.new(boundary.outputs[0], taper.inputs[0])
                envelope.append(taper)
            current = envelope[0]
            for taper in envelope[1:]:
                product = nodes.new('ShaderNodeMath')
                product.operation = 'MULTIPLY'
                links.new(current.outputs[0], product.inputs[0])
                links.new(taper.outputs[0], product.inputs[1])
                current = product
            noise = nodes.new('ShaderNodeTexNoise')
            noise.inputs['Scale'].default_value = 2.8
            noise.inputs['Detail'].default_value = 3
            noise.inputs['Roughness'].default_value = .65
            links.new(coords.outputs['Generated'], noise.inputs['Vector'])
            eroded = nodes.new('ShaderNodeMath')
            eroded.operation = 'MULTIPLY'
            links.new(current.outputs[0], eroded.inputs[0])
            links.new(noise.outputs['Fac'], eroded.inputs[1])
            density = nodes.new('ShaderNodeMath')
            density.name = 'Optical depth | density scalar'
            density.operation = 'MULTIPLY'
            links.new(eroded.outputs[0], density.inputs[0])
            links.new(density.outputs[0], scatter.inputs['Density'])
            haze_obj = cube('Source haze | tapered deep gallery', gallery_point((1.85, 17.5, 1.85)),
                            (2.30, 12, 3.60), haze, 0)
            haze_obj.rotation_euler.z = .46
        # The ray to the terminus traverses the measured box interval. Noise and
        # taper further reduce the homogeneous optical-depth upper bound.
        ray_origin = rotation.inverted() @ scene.camera.location
        target = Vector((1.85, 24, 1.6))
        direction = (target - ray_origin).normalized()
        lower = Vector((.70, 11.5, .05))
        upper = Vector((3.0, 23.5, 3.65))
        entry = max((lower[index] - ray_origin[index]) / direction[index] for index in range(3))
        leave = min((upper[index] - ray_origin[index]) / direction[index] for index in range(3))
        path_length = max(.01, leave - max(0, entry))
        density = haze_obj.active_material.node_tree.nodes['Optical depth | density scalar']
        density.inputs[1].default_value = .06 / path_length
        scene['source_haze_path_length_m'] = path_length
        scene['source_haze_tau_upper_bound'] = .06
        scene['source_lighting_iteration'] = iteration
        scene['physics_cache_directory'] = str(TMP)
        for image in bpy.data.images:
            if image.packed_file and image.name != 'blinds_4k.hdr':
                image.filepath = str(OUT / image.name.split('.png')[0]) + '.png'
        for obj in scene.objects:
            for system in obj.particle_systems:
                system.point_cache.use_disk_cache = False

    if args.stage == 'lighting':
        scene = bpy.context.scene
        before = lighting_snapshot(scene)
        gallery_source_lighting(scene, args.iteration)
        after = lighting_snapshot(scene)
        assert before == after, 'Lighting repair changed a preserved property'
        report = {'iteration': args.iteration, 'preservation_matches': before == after,
                  'path_length_m': scene['source_haze_path_length_m'],
                  'tau_upper_bound': scene['source_haze_tau_upper_bound'], 'snapshot': after}
        (OUT / f'lighting_iteration{args.iteration}_audit.json').write_text(json.dumps(report, indent=2))
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / 'scene.blend'))
        print('SOURCE_LIGHTING_REPAIR_COMPLETE', args.iteration, flush=True)
        return

    if args.stage == 'sourcecheck':
        scene = bpy.context.scene
        setup_gpu(scene)
        source_isolation(scene, 'PorcelainKey', ['Warm doorway source', 'Distant cool skylight'],
                         OUT / 'preview' / 'lighting_sources')
        return

    if args.stage == 'lightingcheck':
        scene = bpy.context.scene
        current = lighting_snapshot(scene)
        baseline = json.loads((OUT / 'lighting_preservation_baseline.json').read_text())
        assert current == baseline, 'Final lighting preservation audit failed'
        assert scene['physics_cache_directory'] == str(TMP)
        assert not scene.rigidbody_world.enabled
        lights = [{'name': obj.name, 'energy': obj.data.energy, 'location': list(obj.location),
                   'size': obj.data.size, 'size_y': obj.data.size_y,
                   'temperature': obj.data.temperature if obj.data.use_temperature else None,
                   'receiver': obj.light_linking.receiver_collection.name if obj.light_linking.receiver_collection else None}
                  for obj in scene.objects if obj.type == 'LIGHT']
        (OUT / 'lighting_final_audit.json').write_text(json.dumps({'preservation_matches': True,
            'snapshot': current, 'lights': lights, 'cache_directory': str(TMP),
            'volume_path_m': scene['source_haze_path_length_m'],
            'images': [(image.name, bool(image.packed_file)) for image in bpy.data.images]}, indent=2))
        print('FINAL_LIGHTING_PRESERVATION_PASS', flush=True)
        return

    if args.stage == 'pigmentdiagnose':
        scene = bpy.context.scene;setup_gpu(scene);scene.frame_set(1)
        folder = OUT/'preview'/'baseline';folder.mkdir(exist_ok=True)
        material = bpy.data.materials['Cobalt peony | fired porcelain glaze']
        principled = material.node_tree.nodes.get('Principled BSDF');links = material.node_tree.links
        coat = principled.inputs['Coat Weight'];base = principled.inputs['Base Color']
        saved_coat = coat.default_value;saved_color = list(base.default_value)
        saved_coat_links = [(link.from_socket,link.to_socket) for link in coat.links]
        saved_links = [(link.from_socket,link.to_socket) for link in base.links]
        try:
            for link in list(coat.links):links.remove(link)
            coat.default_value=0;scene.render.filepath=str(folder/'no_coat.png');bpy.ops.render.render(write_still=True)
            coat.default_value=saved_coat
            for source,target in saved_coat_links:links.new(source,target)
            for link in list(base.links):links.remove(link)
            base.default_value=(.85,.88,.90,1)
            scene.render.filepath=str(folder/'neutral_coat.png');bpy.ops.render.render(write_still=True)
        finally:
            coat.default_value=saved_coat;base.default_value=saved_color
            for link in list(coat.links):links.remove(link)
            for source,target in saved_coat_links:links.new(source,target)
            for link in list(base.links):links.remove(link)
            for source,target in saved_links:links.new(source,target)
        for frame in [1,90,113,145,240]:
            for intermediate in range(scene.frame_current+1,frame+1):scene.frame_set(intermediate)
            scene.frame_set(frame);scene.render.filepath=str(folder/f'{frame:04d}.png');bpy.ops.render.render(write_still=True)
        return

    if args.stage == 'surgical':
        scene = bpy.context.scene
        before = porcelain_snapshot(scene)
        baseline_path = OUT/'porcelain_preservation_baseline.json'
        if not baseline_path.exists() or not scene.get('porcelain_material_iteration',0):
            baseline_path.write_text(json.dumps(before,indent=2))
        porcelain_finish(scene,args.iteration)
        after = porcelain_snapshot(scene)
        assert before == after,'A preserved geometric, UV, material-index, motion or staging property changed'
        product_masks(scene)
        (OUT/f'porcelain_preservation_iteration{args.iteration}.json').write_text(json.dumps(
            {'iteration':args.iteration,'preservation_matches':before==after,'snapshot':after},indent=2))
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
        print('PORCELAIN_REPAIR_COMPLETE',args.iteration,flush=True)
        return

    if args.stage == 'audit':
        scene = bpy.context.scene
        current = porcelain_snapshot(scene)
        baseline = json.loads((OUT/'porcelain_preservation_baseline.json').read_text())
        assert current == baseline,'Final preservation audit failed'
        images = [(image.name,list(image.size),bool(image.packed_file)) for image in bpy.data.images]
        report = {'all_preservation_checks_match':current==baseline,'snapshot':current,'packed_images':images,
                  'material_iteration':scene.get('porcelain_material_iteration'),
                  'physics_cache_directory':scene.get('physics_cache_directory'),
                  'rigid_body_world_enabled':scene.rigidbody_world.enabled}
        assert report['physics_cache_directory']==str(TMP)
        (OUT/'porcelain_final_audit.json').write_text(json.dumps(report,indent=2))
        print('FINAL_PORCELAIN_AUDIT_COMPLETE',flush=True)
        return

    if args.stage == 'snapshot':
        report = preservation_snapshot(bpy.context.scene)
        (OUT / f'preservation_{args.iteration}.json').write_text(json.dumps(report, indent=2))
        print('PRESERVATION_SNAPSHOT', args.iteration, flush=True)
        return
    if args.stage == 'floorcolor':
        scene = bpy.context.scene
        before = preservation_snapshot(scene)
        if args.iteration == 1 and scene.get('floor_color_iteration', 0) == 0:
            geological_floor_color(scene, args.iteration)
        elif args.iteration > 1:
            # Second pass edits the same shared color field, based on matched previews.
            nodes = bpy.data.objects['Polished stone floor | passive collider'].active_material.node_tree.nodes
            links = bpy.data.objects['Polished stone floor | passive collider'].active_material.node_tree.links
            nodes['Geology | Warp amplitude in metres'].inputs['Scale'].default_value = .22
            wave = nodes['Geology | Warped sparse mineral bands']
            wave.inputs['Scale'].default_value = .25
            wave.inputs['Distortion'].default_value = 5.8
            wave.inputs['Detail Scale'].default_value = 2.4
            matrix = nodes['Geology | Muted grey mineral matrix'].color_ramp
            matrix.elements[1].color = (.073, .087, .091, 1)
            matrix.elements[2].color = (.128, .136, .127, 1)
            nodes['Geology | Mineral over the shared matrix'].inputs[2].default_value = (.163, .170, .150, 1)
            continuity = nodes.get('Geology | Patchy mineral continuity') or nodes.new('ShaderNodeMapRange')
            continuity.name = 'Geology | Patchy mineral continuity'
            continuity.label = 'Low frequency mineral endings'
            continuity.inputs['From Min'].default_value = .40
            continuity.inputs['From Max'].default_value = .58
            links.new(nodes['Geology | Matrix veiling | 1.1 m'].outputs['Fac'], continuity.inputs['Value'])
            links.new(continuity.outputs['Result'], nodes['Geology | Low frequency mineral interruption'].inputs[1])
            scene['floor_color_iteration'] = args.iteration
        after = preservation_snapshot(scene)
        assert before == after, 'A preserved scene property changed during the color repair'
        report = {'iteration': args.iteration, 'preservation_matches': before == after, 'snapshot': after}
        (OUT / f'floorcolor_iteration{args.iteration}.json').write_text(json.dumps(report, indent=2))
        scene['physics_cache_directory'] = str(TMP)
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / 'scene.blend'))
        print('FLOOR_COLOR_REPAIR_COMPLETE', args.iteration, flush=True)
        return
    if args.stage=='repair_source':
        repair_source(bpy.context.scene);bpy.context.scene.frame_set(1);bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'));return
    if args.stage == 'render':
        s=bpy.context.scene;setup_gpu(s)
        s.cycles.samples=64 if args.preview else 48
        if s.camera is None:
            bpy.ops.object.camera_add(location=(1.20,-2.60,.43));s.camera=bpy.context.object;s.camera.name='Camera'
            s.camera.data.lens=48;s.camera.rotation_euler=(Vector((-.19,0,.57))-s.camera.location).to_track_quat('-Z','Y').to_euler()
        folder=OUT/('preview' if args.preview else 'frames')
        current=0
        for f in [int(x) for x in args.frames.split(',')]:
            for intermediate in range(current+1,f+1):s.frame_set(intermediate)
            current=f;s.render.filepath=str(folder/f'{f:04d}.png')
            start=time.time();bpy.ops.render.render(write_still=True)
            print('RENDER_DONE',f,round(time.time()-start,2),flush=True)
        return
    if args.stage == 'diagnose':
        # Isolate Base Color while retaining every other material input.
        s = bpy.context.scene
        setup_gpu(s)
        folder = OUT / 'preview' / 'neutral'
        folder.mkdir(exist_ok=True)
        floor = bpy.data.objects['Polished stone floor | passive collider']
        original = floor.active_material
        diagnostic = original.copy()
        diagnostic.name = 'Diagnostic | neutral Base Color only'
        principled = diagnostic.node_tree.nodes.get('Principled BSDF')
        for link in list(principled.inputs['Base Color'].links):
            diagnostic.node_tree.links.remove(link)
        principled.inputs['Base Color'].default_value = (.12, .13, .14, 1)
        floor.active_material = diagnostic
        try:
            current = 0
            for frame in [1, 113, 240]:
                for intermediate in range(current + 1, frame + 1):
                    s.frame_set(intermediate)
                current = frame
                s.render.filepath = str(folder / f'{frame:04d}.png')
                bpy.ops.render.render(write_still=True)
        finally:
            floor.active_material = original
            bpy.data.materials.remove(diagnostic)
        return
    if args.stage == 'physicscheck':
        s=bpy.context.scene;shards=sorted([o for o in s.objects if o.rigid_body and o.rigid_body.type=='ACTIVE'],key=lambda o:o.name)
        # Reorder raw array by source object names for an unambiguous comparison.
        order=sorted(range(len(shards)),key=lambda i:(0,int(shards[i].name.rsplit(' ',1)[-1])) if shards[i].name.startswith('Ceramic') else (1,int(shards[i].name.rsplit(' ',1)[-1])))
        ordered=[shards[i] for i in order];shards=ordered
        if args.iteration==1:
            for o in list(s.objects):
                if o.rigid_body and o.rigid_body.type=='PASSIVE':bpy.data.objects.remove(o,do_unlink=True)
            name='contact_free'
        else:
            s.rigidbody_world.substeps_per_frame*=2;name='double_resolution'
            for o in s.objects:
                if o.rigid_body_constraint and o.rigid_body_constraint.use_breaking:
                    o.rigid_body_constraint.breaking_threshold*=.5
                    if o.animation_data and o.animation_data.action:
                        for curve in o.animation_data.action.fcurves:
                            if curve.data_path=='rigid_body_constraint.breaking_threshold':
                                for point in curve.keyframe_points:point.co.y*=.5;point.handle_left.y*=.5;point.handle_right.y*=.5
        values=np.zeros((145,len(shards),7),np.float32)
        for f in range(1,146):
            s.frame_set(f);dg=bpy.context.evaluated_depsgraph_get()
            for i,o in enumerate(shards):
                l,q,_=o.evaluated_get(dg).matrix_world.decompose();values[f-1,i,:3]=l;values[f-1,i,3:]=q
            if f%30==0:print(name,f,flush=True)
        np.savez_compressed(TMP/f'{name}.npz',transforms=values)
        mass=np.array([o.rigid_body.mass for o in shards]);com=np.average(values[:,:,:3],axis=1,weights=mass)
        velocities=np.diff(values[:,:,:3],axis=0)*60
        kinetic=.5*np.sum(mass[None,:]*np.sum(velocities**2,axis=2),axis=1)
        report={'test':name,'substeps':s.rigidbody_world.substeps_per_frame,'samples':145,'centroid_frame46':com[45].tolist(),'centroid_frame100':com[99].tolist(),'kinetic_frame47_J':float(kinetic[45]),'kinetic_frame100_J':float(kinetic[98])}
        if args.iteration==1:
            distances=np.linalg.norm(values[:,:,None,:3]-values[:,None,:,:3],axis=3)
            report['max_pair_distance_change_before_raw100_m']=float(np.max(np.abs(distances[46:100]-distances[44])))
            v0=(com[46]-com[45])*60;t=(100-47)/60
            expected=com[46]+v0*t+np.array([0,0,-.5*9.81*t*t])
            report['ballistic_centroid_error_raw100_m']=float(np.linalg.norm(com[99]-expected))
            report['expected_kinetic_raw100_J']=float(kinetic[45]+.5*mass.sum()*(9.81*t)**2-mass.sum()*9.81*t*v0[2])
        else:
            source_mtime=(TMP/'physics_source.blend').stat().st_mtime
            while not (TMP/'bullet_raw.npz').exists() or (TMP/'bullet_raw.npz').stat().st_mtime<source_mtime:time.sleep(1)
            baseline=np.load(TMP/'bullet_raw.npz')['transforms']
            delta=np.linalg.norm(values[:,:,:3]-baseline[:145,:,:3],axis=2)
            report['position_RMS_before_raw70_m']=float(np.sqrt(np.mean(delta[45:70]**2)))
            report['position_RMS_raw100_m']=float(np.sqrt(np.mean(delta[99]**2)))
            report['position_RMS_raw145_m']=float(np.sqrt(np.mean(delta[144]**2)))
        (OUT/f'{name}_audit.json').write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)
        return
    if args.stage == 'refine':
        s=bpy.context.scene
        if args.iteration == 1 and s.get('lookdev_iteration',0)<1:
            raw=np.load(TMP/'bullet_raw.npz')['transforms']
            for o in s.objects:
                if not o.name.startswith('Ceramic cell '):continue
                i=int(o.name.rsplit(' ',1)[-1]);origin=Vector(raw[0,i,:3])-Vector((-.35,0,.469));mesh=o.data;mesh.update();normals=[]
                for face in mesh.polygons:
                    for li in face.loop_indices:
                        if face.material_index==1:normals.append(face.normal[:]);continue
                        p=mesh.vertices[mesh.loops[li].vertex_index].co+origin;angle=math.atan2(p.y,p.x)
                        lo=max(0,p.z-.00005);hi=min(HEIGHT,p.z+.00005);dr=(vase_radius(hi)-vase_radius(lo))/max(.00001,hi-lo)
                        normal=Vector((math.cos(angle),math.sin(angle),-dr)).normalized()
                        if face.material_index==2:normal=-normal
                        normals.append(normal[:])
                mesh.normals_split_custom_set(normals)
            for o in s.objects:
                if o.name.startswith('Baked Bullet porcelain'):
                    for modifier in list(o.modifiers):
                        if modifier.type=='BEVEL':o.modifiers.remove(modifier)
            rotation=Matrix.Rotation(.46,4,'Z')
            prefixes=['Left gallery','Right distant','Rear recessed','Terminal','Stepped','Ceiling','Wall panel','Panel walnut','Foreground limestone','Art frame','Art linen','Abstract gilt','Gallery warm','Gallery cool','Air volume']
            for o in s.objects:
                if any(o.name.startswith(prefix) for prefix in prefixes):o.matrix_world=rotation@o.matrix_world
            bpy.data.objects['Foreground limestone return'].location=(-.25,-1.2,1.6)
            sp=bpy.data.materials['Bookmatched Grigio marble | polished slabs'].node_tree.nodes.get('Principled BSDF');sp.inputs['Roughness'].default_value=.115
            bpy.data.objects['Polished stone floor | passive collider'].data.uv_layers['StonePlanar'].active_render=True
            for node in bpy.data.materials['Bookmatched Grigio marble | polished slabs'].node_tree.nodes:
                if node.bl_idname=='ShaderNodeTexWave':node.inputs['Scale'].default_value=1.45;node.inputs['Distortion'].default_value=4.3
            bpy.data.objects['Camera'].data.dof.aperture_fstop=5.0
        if args.iteration == 2 and s.get('lookdev_iteration',0)<2:
            bpy.data.objects['Camera'].data.dof.aperture_fstop=5.6
            s.cycles.samples=48
            s.unit_settings.system='METRIC'
            camera=bpy.data.objects['Camera'];impact=bpy.data.objects['Impact dust | physical particles'].location
            contact=json.loads((OUT/'physics_audit.json').read_text())['presentation_contact_frame']
            for frame in [contact-7,240]:
                camera.rotation_euler=(Vector((impact.x,impact.y,.17))-camera.location).to_track_quat('-Z','Y').to_euler();camera.keyframe_insert('rotation_euler',frame=frame)
            source=bpy.data.collections['Physics source | enable world to resimulate at 60 fps']
            for name in ['Polished stone floor | passive collider','Walnut pedestal | real support']:
                o=bpy.data.objects[name]
                if o.name not in source.objects:source.objects.link(o)
            repair_source(s)
            image=bpy.data.images.load(str(OUT/'porcelain_paint.png'),check_existing=False);image.pack()
            for node in bpy.data.materials['Cobalt peony | fired porcelain glaze'].node_tree.nodes:
                if node.bl_idname=='ShaderNodeTexImage':node.image=image
            bpy.data.objects['Foreground limestone return'].location=(-.42,-1.2,1.6)
            stone=bpy.data.materials['Bookmatched Grigio marble | polished slabs'];nodes=stone.node_tree.nodes;links=stone.node_tree.links
            uv=next(n for n in nodes if n.bl_idname in ['ShaderNodeTexCoord','ShaderNodeUVMap'])
            warp=nodes.new('ShaderNodeTexNoise');warp.inputs['Scale'].default_value=.8;warp.inputs['Detail'].default_value=3;links.new(uv.outputs['UV'],warp.inputs['Vector'])
            subtract=nodes.new('ShaderNodeVectorMath');subtract.operation='SUBTRACT';subtract.inputs[1].default_value=(.5,.5,.5);links.new(warp.outputs['Color'],subtract.inputs[0])
            amplitude=nodes.new('ShaderNodeVectorMath');amplitude.operation='MULTIPLY';amplitude.inputs[1].default_value=(.9,.9,0);links.new(subtract.outputs[0],amplitude.inputs[0])
            distorted=nodes.new('ShaderNodeVectorMath');distorted.operation='ADD';links.new(uv.outputs['UV'],distorted.inputs[0]);links.new(amplitude.outputs[0],distorted.inputs[1])
            wave=next(n for n in nodes if n.bl_idname=='ShaderNodeTexWave');wave.inputs['Scale'].default_value=.65;wave.inputs['Distortion'].default_value=11;wave.inputs['Detail Scale'].default_value=.8;links.new(distorted.outputs[0],wave.inputs['Vector'])
            ramp=next(n for n in nodes if n.bl_idname=='ShaderNodeValToRGB')
            colors=[(.075,.08,.084,1),(.09,.10,.105,1),(.13,.145,.15,1),(.26,.27,.265,1),(.13,.14,.145,1),(.09,.10,.105,1),(.065,.075,.08,1)]
            for element,color in zip(ramp.color_ramp.elements,colors):element.color=color
            micro=nodes.new('ShaderNodeTexNoise');micro.inputs['Scale'].default_value=380;micro.inputs['Detail'].default_value=2;links.new(uv.outputs['UV'],micro.inputs['Vector'])
            polish=nodes.new('ShaderNodeMapRange');polish.inputs['To Min'].default_value=.105;polish.inputs['To Max'].default_value=.135;links.new(micro.outputs['Fac'],polish.inputs[0]);links.new(polish.outputs[0],nodes.get('Principled BSDF').inputs['Roughness'])
            # Replace the painted terminal opening with an actual deep side portal.
            bpy.data.objects['Rear recessed wall'].hide_render=True
            bpy.data.objects['Terminal side opening'].hide_render=True
            rotation=Matrix.Rotation(.46,4,'Z');wall=bpy.data.materials['Gallery lime plaster'];limestone=bpy.data.materials['Honed limestone reveals'];wood=bpy.data.materials['Quarter sawn walnut | oil finish']
            pieces=[('Portal left wall',(-1.24,11,2.2),(4.52,.25,4.4),wall),('Portal right wall',(3.13,11,2.2),(.74,.25,4.4),wall),('Portal wall lintel',(1.85,11,3.95),(2,.25,.9),wall),('Portal left reveal',(.97,11.15,1.75),(.13,.58,3.5),limestone),('Portal right reveal',(2.79,11.15,1.75),(.13,.58,3.5),limestone),('Deep gallery left',(.6,18,2),(.2,13,4),wall),('Deep gallery right',(3.15,18,2),(.2,13,4),wall),('Deep gallery ceiling',(1.85,18,4.1),(2.7,13,.2),wall),('Gallery right return',(3.62,12,2.15),(.28,24,4.3),wall),('Deep gallery terminus',(1.85,24,2),(2.7,.2,4),limestone),('Distant stone floor',(1.85,19,-.06),(3.0,10,.12),stone)]
            receivers=bpy.data.collections['Gallery light receivers']
            for name,loc,dimensions,mat in pieces:
                o=cube(name,loc,dimensions,mat,.012);o.matrix_world=rotation@o.matrix_world;receivers.objects.link(o)
                if mat==stone:
                    layer=o.data.uv_layers.new(name='StonePlanar');layer.active_render=True
                    for face in o.data.polygons:
                        for li in face.loop_indices:
                            pt=o.matrix_world@o.data.vertices[o.data.loops[li].vertex_index].co;layer.data[li].uv=(pt.x/1.15,pt.y/.78)
            for y in [14,18.2,22.4]:
                o=cube('Deep gallery frame',(1.85,y,3.35),(2.5,.18,.13),wood,.01);o.matrix_world=rotation@o.matrix_world;receivers.objects.link(o)
            o=area('Distant cool skylight',(1.85,22,3.7),(1.85,24,1.8),85,(.58,.72,1),1.6);o.matrix_world=rotation@o.matrix_world;o.light_linking.receiver_collection=receivers
        s['lookdev_iteration']=max(args.iteration,s.get('lookdev_iteration',0))
        from bpy_extras.object_utils import world_to_camera_view
        import hashlib
        measurements=[]
        frames=[1,48,80,int(json.loads((OUT/'physics_audit.json').read_text())['presentation_contact_frame']),160,240]
        for frame in frames:
            s.frame_set(frame);dg=bpy.context.evaluated_depsgraph_get();points=[];transforms=[]
            for o in s.objects:
                if not o.name.startswith('Baked Bullet porcelain'):continue
                evaluated=o.evaluated_get(dg);transforms.extend([x for row in evaluated.matrix_world for x in row])
                for v in o.data.vertices:
                    p=world_to_camera_view(s,s.camera,evaluated.matrix_world@v.co);points.append((p.x,p.y))
            arr=np.array(points)
            measurements.append({'frame':frame,'projected_min':arr.min(0).tolist(),'projected_max':arr.max(0).tolist(),'height_fraction':float(np.ptp(arr[:,1])),'transform_sha256':hashlib.sha256(np.array(transforms,np.float64).tobytes()).hexdigest()})
        (OUT/f'projection_iteration{args.iteration}.json').write_text(json.dumps(measurements,indent=2))
        s.frame_set(1)
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
        return
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    s=bpy.context.scene;s.name='Porcelain | slow motion';s.frame_end=300;s.render.fps=60
    # Glaze is smooth at product scale, with tiny kiln texture in the coat.
    glaze,p=material('Cobalt peony | fired porcelain glaze',(.85,.88,.9),.16)
    p.inputs['IOR'].default_value=1.51;p.inputs['Coat Weight'].default_value=.32;p.inputs['Coat Roughness'].default_value=.12
    nodes=glaze.node_tree.nodes;links=glaze.node_tree.links
    tex=nodes.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(str(OUT/'porcelain_paint.png'));tex.image.pack();tex.interpolation='Linear';links.new(tex.outputs['Color'],p.inputs['Base Color'])
    n=nodes.new('ShaderNodeTexNoise');n.inputs['Scale'].default_value=530;n.inputs['Detail'].default_value=2
    bump=nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.1;bump.inputs['Distance'].default_value=.000025
    links.new(n.outputs['Fac'],bump.inputs['Height']);links.new(bump.outputs['Normal'],p.inputs['Normal'])
    fracture,fp=material('Fresh ceramic fracture | matte ivory',(.79,.78,.72),.79)
    fn=fracture.node_tree.nodes.new('ShaderNodeTexNoise');fn.inputs['Scale'].default_value=940;fn.inputs['Detail'].default_value=3
    fb=fracture.node_tree.nodes.new('ShaderNodeBump');fb.inputs['Strength'].default_value=.3;fb.inputs['Distance'].default_value=.00018
    fracture.node_tree.links.new(fn.outputs['Fac'],fb.inputs['Height']);fracture.node_tree.links.new(fb.outputs['Normal'],fp.inputs['Normal'])
    inside,ip=material('Interior porcelain | warm white satin',(.85,.84,.79),.29);ip.inputs['Coat Weight'].default_value=.14
    wood,wp=material('Quarter sawn walnut | oil finish',(.085,.032,.012),.26)
    wn=wood.node_tree.nodes;wl=wood.node_tree.links
    tc=wn.new('ShaderNodeTexCoord');mapping=wn.new('ShaderNodeVectorMath');mapping.operation='MULTIPLY';mapping.inputs[1].default_value=(7,7,.4)
    wl.new(tc.outputs['Generated'],mapping.inputs[0]);noise=wn.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=8;noise.inputs['Detail'].default_value=4;noise.inputs['Roughness'].default_value=.7
    wl.new(mapping.outputs[0],noise.inputs['Vector']);ramp=wn.new('ShaderNodeValToRGB');ramp.color_ramp.elements[0].color=(.025,.007,.002,1);ramp.color_ramp.elements[1].color=(.15,.060,.019,1)
    wl.new(noise.outputs['Fac'],ramp.inputs[0]);wl.new(ramp.outputs[0],wp.inputs['Base Color'])
    wb=wn.new('ShaderNodeBump');wb.inputs['Strength'].default_value=.16;wb.inputs['Distance'].default_value=.0003;wl.new(noise.outputs['Fac'],wb.inputs['Height']);wl.new(wb.outputs['Normal'],wp.inputs['Normal'])
    brass,bp=material('Aged champagne brass',(.34,.21,.085),.28,.8)
    wall,_=material('Gallery lime plaster',(.39,.35,.29),.73)
    dark,_=material('Recess | smoked oak',(.045,.028,.019),.38)
    travertine,_=material('Honed limestone reveals',(.31,.29,.25),.38)
    stone,sp=material('Bookmatched Grigio marble | polished slabs',(.14,.16,.17),.12)
    sn=stone.node_tree.nodes;sl=stone.node_tree.links
    coord=sn.new('ShaderNodeUVMap');coord.uv_map='StonePlanar';xyz=sn.new('ShaderNodeSeparateXYZ');sl.new(coord.outputs['UV'],xyz.inputs[0])
    joint_masks=[]
    for axis,width in [('X',.0015/1.15),('Y',.0015/.78)]:
        fract=sn.new('ShaderNodeMath');fract.operation='FRACT';sl.new(xyz.outputs[axis],fract.inputs[0])
        a=sn.new('ShaderNodeMath');a.operation='LESS_THAN';a.inputs[1].default_value=width;sl.new(fract.outputs[0],a.inputs[0])
        joint_masks.append(a)
    joint=sn.new('ShaderNodeMath');joint.operation='MAXIMUM';sl.new(joint_masks[0].outputs[0],joint.inputs[0]);sl.new(joint_masks[1].outputs[0],joint.inputs[1])
    wave=sn.new('ShaderNodeTexWave');wave.wave_type='BANDS';wave.bands_direction='DIAGONAL';wave.inputs['Scale'].default_value=2.2;wave.inputs['Distortion'].default_value=7;wave.inputs['Detail'].default_value=4;wave.inputs['Detail Scale'].default_value=1.2
    sl.new(coord.outputs['UV'],wave.inputs['Vector']);sr=sn.new('ShaderNodeValToRGB')
    sr.color_ramp.elements.remove(sr.color_ramp.elements[1])
    for i,(pos,col) in enumerate([(0,(.10,.12,.13,1)),(.40,(.18,.20,.21,1)),(.47,(.34,.35,.32,1)),(.50,(.035,.045,.052,1)),(.53,(.20,.22,.22,1)),(.65,(.13,.15,.16,1)),(1,(.10,.12,.13,1))]):
        e=sr.color_ramp.elements[0] if i==0 else sr.color_ramp.elements.new(pos);e.position=pos;e.color=col
    sl.new(wave.outputs['Color'],sr.inputs[0]);mix=sn.new('ShaderNodeMixRGB');mix.blend_type='MIX';mix.inputs[2].default_value=(.025,.027,.025,1)
    sl.new(joint.outputs[0],mix.inputs[0]);sl.new(sr.outputs[0],mix.inputs[1]);sl.new(mix.outputs[0],sp.inputs['Base Color']);sp.inputs['IOR'].default_value=1.5
    floor=cube('Polished stone floor | passive collider',(0,3,-.06),(18,24,.12),stone,.003,True)
    uv=floor.data.uv_layers.new(name='StonePlanar')
    for face in floor.data.polygons:
        for li in face.loop_indices:
            pt=floor.matrix_world @ floor.data.vertices[floor.data.loops[li].vertex_index].co
            uv.data[li].uv=(pt.x/1.15,pt.y/.78)
    pedestal=cube('Walnut pedestal | real support',(-.48,0,.23),(.50,.48,.46),wood,.008,True)
    cube('Walnut plinth foot',(-.48,0,.028),(.54,.52,.056),wood,.006)
    cube('Pedestal brass shadow line',(-.48,0,.407),(.506,.486,.006),brass,.001)
    cube('Pedestal top endgrain',(-.48,0,.459),(.505,.485,.014),wood,.004)
    # Open gallery with a side opening, deep reveals, layered ceiling and visible joinery.
    cube('Left gallery return',(-3.3,4,2),(0.28,12,4.2),wall,.03)
    cube('Right distant pier',(3.5,7,2),(.5,5,4.2),travertine,.025)
    cube('Rear recessed wall',(0,11,2.2),(7,.25,4.4),wall,.02)
    cube('Terminal recess shade',(-.7,10.8,1.75),(2.8,.22,3.5),dark,.015)
    cube('Terminal side opening',(1.75,11.3,1.8),(1.8,.2,3.6),dark,.015)
    for x in [-2.16,.76]:cube('Terminal stone jamb',(x,10.52,1.8),(.13,.48,3.6),travertine,.012)
    cube('Terminal stone lintel',(-.7,10.5,3.6),(3.05,.48,.14),travertine,.012)
    cube('Stepped ceiling return',(0,6,4.3),(7,13,.23),wall,.025)
    cube('Ceiling inset',(-.25,7,4.15),(4,8,.1),dark,.01)
    for y in [2.4,5.6,8.8]:
        cube('Wall panel inset',(-3.13,y,1.85),(.045,2.25,2.5),dark,.012)
        for yy in [y-1.16,y+1.16]:cube('Panel walnut stile',(-3.06,yy,1.85),(.11,.06,2.65),wood,.006)
        for zz in [.54,3.16]:cube('Panel walnut rail',(-3.06,y,zz),(.11,2.38,.06),wood,.006)
    # Asymmetric foreground architectural edge, outside the debris stage.
    cube('Foreground limestone return',(-2.25,-1.1,1.6),(.28,.75,3.2),travertine,.02)
    # A framed artwork and subtle practicals supply scale and reflected structure.
    cube('Art frame',(-1,10.49,2.25),(1.55,.075,1.5),brass,.008)
    artwork,_=material('Indigo linen artwork',(.018,.046,.078),.9)
    cube('Art linen',(-1,10.43,2.25),(1.44,.028,1.39),artwork,.002)
    for i in range(7):
        cube('Abstract gilt brush mark',(-1.5+i*.17,10.40,2.25+.38*math.sin(i)),(.045,.018,.5+.16*math.cos(i)),brass,.009)
    area('Porcelain softbox',(-1.5,-2,2.65),(-.1,0,.6),300,(1,.82,.65),2.3,1.7)
    area('Cool rim',(1.6,1.3,2.1),(-.2,0,.6),220,(.62,.79,1),1.5,2.2)
    area('Long reflection strip',(.9,-.6,2.8),(.3,.2,.1),140,(1,.91,.78),.35,2.0)
    middle=area('Gallery warm reveal',(-2.8,4.8,3.5),(-2.5,5.5,1.4),160,(1,.72,.45),1.4)
    deep=area('Gallery cool recess',(2,9.5,3.2),(-.7,10.4,1.8),100,(.56,.72,1),1.5)
    receivers=bpy.data.collections.new('Gallery light receivers');s.collection.children.link(receivers)
    for o in list(s.objects):
        if o.type=='MESH' and any(t in o.name.lower() for t in ['gallery','terminal','ceiling','panel','art ','abstract']):receivers.objects.link(o)
    middle.light_linking.receiver_collection=receivers;deep.light_linking.receiver_collection=receivers
    world=bpy.data.worlds.new('Blinds HDR | restrained cool ambient');world.use_nodes=True;s.world=world
    env=world.node_tree.nodes.new('ShaderNodeTexEnvironment');env.image=bpy.data.images.load(HDR);env.image.pack()
    world.node_tree.links.new(env.outputs[0],world.node_tree.nodes['Background'].inputs[0]);world.node_tree.nodes['Background'].inputs[1].default_value=.11
    # Feathered, multi-scale true 3D aerial haze. It does not replace architecture.
    haze=bpy.data.materials.new('Gallery aerial perspective');haze.use_nodes=True;hn=haze.node_tree.nodes;hl=haze.node_tree.links
    hn.remove(hn.get('Principled BSDF'));vol=hn.new('ShaderNodeVolumePrincipled');vol.inputs['Color'].default_value=(.68,.74,.8,1);vol.inputs['Anisotropy'].default_value=.24
    nz=hn.new('ShaderNodeTexNoise');nz.inputs['Scale'].default_value=.33;nz.inputs['Detail'].default_value=4
    den=hn.new('ShaderNodeMath');den.operation='MULTIPLY';den.inputs[1].default_value=.006;hl.new(nz.outputs['Fac'],den.inputs[0]);hl.new(den.outputs[0],vol.inputs['Density']);hl.new(vol.outputs[0],hn.get('Material Output').inputs['Volume'])
    cube('Air volume | gallery depth',(0,6,2),(8,14,4),haze,0)
    # Closed shell cells in a periodic surface-space Voronoi tessellation.
    def radius(z):
        return vase_radius(z)
    seeds=[]
    for row,z in enumerate(np.linspace(.022,.542,14)):
        count=13 if z<.40 else 9
        for j in range(count):
            seeds.append(((j+.5+(row%2)*.35+random.uniform(-.27,.27))*WIDTH/count%WIDTH,float(z+random.uniform(-.012,.012))))
    # Fine irregular impact-zone chips, interspersed with broad primary cells.
    for i in range(18):seeds.append((random.uniform(.05,.24),random.uniform(.03,.20)))
    def clip(poly,a,b,c):
        result=[]
        for p1,p2 in zip(poly,poly[1:]+poly[:1]):
            d1=a*p1[0]+b*p1[1]-c;d2=a*p2[0]+b*p2[1]-c
            if d1<=1e-9:result.append(p1)
            if (d1<0)!=(d2<0):
                t=d1/(d1-d2);result.append((p1[0]+t*(p2[0]-p1[0]),p1[1]+t*(p2[1]-p1[1])))
        return result
    polys=[]
    for i,(u,z) in enumerate(seeds):
        poly=[(u-WIDTH/2,0),(u+WIDTH/2,0),(u+WIDTH/2,HEIGHT),(u-WIDTH/2,HEIGHT)]
        for j,(v,w) in enumerate(seeds):
            for shift in [-WIDTH,0,WIDTH]:
                if i==j and shift==0:continue
                vv=v+shift;a=vv-u;b=w-z;c=(vv*vv+w*w-u*u-z*z)/2
                poly=clip(poly,a,b,c)
                if not poly:break
            if not poly:break
        polys.append(poly)
    shards=[];original=[];volumes=[]
    base=Vector((-.35,0,.469));pivot=Vector((-.23,0,.469))
    def xyz(u,z,inner=False):
        a=u/WIDTH*math.tau
        r=radius(z)-(THICKNESS if inner else 0)
        return Vector((r*math.cos(a),r*math.sin(a),z))
    def mesh_cell(i,poly):
        # Shared boundaries receive original-space subdivision, leaving no open seams.
        boundary=[]
        for a,b in zip(poly,poly[1:]+poly[:1]):
            length=math.hypot(a[0]-b[0],a[1]-b[1]);steps=max(1,math.ceil(length/.006))
            for k in range(steps):
                t=k/steps;boundary.append((a[0]*(1-t)+b[0]*t,a[1]*(1-t)+b[1]*t))
        center=(sum(x for x,y in poly)/len(poly),sum(y for x,y in poly)/len(poly))
        params=boundary+[center];N=len(params)
        verts=[xyz(u,z,inner) for inner in [False,True] for u,z in params]
        faces=[];mats=[]
        for k in range(N-1):
            j=(k+1)%(N-1)
            faces.append((N-1,k,j));mats.append(0)
            faces.append((2*N-1,N+j,N+k));mats.append(2)
            faces.append((k,N+k,N+j,j));mats.append(1)
        origin=sum(verts,Vector())/len(verts)
        mesh=bpy.data.meshes.new(f'Closed porcelain cell {i:03d}');mesh.from_pydata([v-origin for v in verts],[],faces);mesh.materials.clear()
        for m in [glaze,fracture,inside]:mesh.materials.append(m)
        uv=mesh.uv_layers.new(name='Original vase decoration')
        for p in mesh.polygons:
            p.material_index=mats[p.index];p.use_smooth=p.material_index!=1
            for li in p.loop_indices:
                vi=mesh.loops[li].vertex_index;u,z=params[vi%N];uv.data[li].uv=(u/WIDTH,z/HEIGHT)
        o=bpy.data.objects.new(f'Ceramic cell {i:03d}',mesh);bpy.context.collection.objects.link(o);o.location=base+origin
        o['surface_seed']=list(seeds[i]);o['wall_thickness_m']=THICKNESS
        mesh.update();normals=[]
        for face in mesh.polygons:
            for li in face.loop_indices:
                if face.material_index==1:normals.append(face.normal[:]);continue
                p=mesh.vertices[mesh.loops[li].vertex_index].co+origin;angle=math.atan2(p.y,p.x)
                lo=max(0,p.z-.00005);hi=min(HEIGHT,p.z+.00005);dr=(vase_radius(hi)-vase_radius(lo))/max(.00001,hi-lo)
                normal=Vector((math.cos(angle),math.sin(angle),-dr)).normalized()
                if face.material_index==2:normal=-normal
                normals.append(normal[:])
        mesh.normals_split_custom_set(normals)
        o['render_mesh']=mesh.name
        collider_mesh=mesh.copy();collider_mesh.name=f'Inset convex collision cell {i:03d}'
        for vertex in collider_mesh.vertices:vertex.co*=.975
        o.data=collider_mesh
        signed=sum(verts[f[0]].dot(verts[f[k]].cross(verts[f[k+1]]))/6 for f in faces for k in range(1,len(f)-1))
        volume=abs(signed);volumes.append(volume)
        bpy.context.view_layer.objects.active=o;o.select_set(True);bpy.ops.rigidbody.object_add();o.select_set(False)
        rb=o.rigid_body;rb.mass=max(.0008,volume*2350);rb.collision_shape='CONVEX_HULL';rb.friction=.48;rb.restitution=.15;rb.use_margin=True;rb.collision_margin=.00004
        rb.linear_damping=.12;rb.angular_damping=.18;rb.use_deactivation=True;rb.deactivate_linear_velocity=.04;rb.deactivate_angular_velocity=.08
        return o
    bpy.ops.object.select_all(action='DESELECT')
    for i,poly in enumerate(polys):
        if len(poly)<3:continue
        o=mesh_cell(i,poly);shards.append(o);original.append(o.matrix_world.copy())
    # A shallow foot closes the vessel; fractured radial wedges share body decoration.
    for j in range(18):
        a=j*math.tau/18;b=(j+1)*math.tau/18
        r=.064;vs=[(0,0,.002),(r*math.cos(a),r*math.sin(a),.002),(r*math.cos(b),r*math.sin(b),.002),(0,0,.007),(r*math.cos(a),r*math.sin(a),.007),(r*math.cos(b),r*math.sin(b),.007)]
        me=bpy.data.meshes.new('Foot wedge');me.from_pydata(vs,[],[(0,2,1),(3,4,5),(0,1,4,3),(1,2,5,4),(2,0,3,5)]);me.materials.append(fracture);me.materials.append(inside)
        me.polygons[1].material_index=1;o=bpy.data.objects.new(f'Foot fragment {j:02d}',me);bpy.context.collection.objects.link(o);o.location=base
        bpy.context.view_layer.objects.active=o;bpy.ops.rigidbody.object_add();o.rigid_body.mass=.006;o.rigid_body.collision_shape='CONVEX_HULL';o.rigid_body.friction=.5;o.rigid_body.restitution=.12;o.rigid_body.use_margin=True;o.rigid_body.collision_margin=.00004
        o['render_mesh']=me.name
        shards.append(o);original.append(o.matrix_world.copy())
    bpy.context.view_layer.update();original=[o.matrix_world.copy() for o in shards]
    # Surface-space adjacency, including the cylindrical wrap.
    adjacency=[]
    for i,poly in enumerate(polys):
        for j in range(i+1,len(polys)):
            shared=[]
            for a in poly:
                for b in polys[j]:
                    du=abs(a[0]-b[0]);du=min(du,abs(du-WIDTH))
                    if du<1e-6 and abs(a[1]-b[1])<1e-6:shared.append(a)
            if len(shared)>=2:adjacency.append((i,j,shared))
    def cluster(u,z):
        # Strong islands retain recognizable shoulder, neck, and lower-body sections.
        if .34<u<.48 and .17<z<.34:return 1
        if .56<u<.73 and .38<z<.56:return 2
        if .74<u<.88 and .065<z<.21:return 3
        if .25<u<.37 and .34<z<.46:return 4
        return -1
    constraints=[]
    def bond(i,j,point,strong=False):
        strong=strong or i>=len(seeds) or j>=len(seeds)
        o=bpy.data.objects.new(f'Bond {i:03d}-{j:03d}',None);bpy.context.collection.objects.link(o);o.location=point
        bpy.context.view_layer.objects.active=o;bpy.ops.rigidbody.constraint_add();c=o.rigid_body_constraint;c.type='FIXED';c.object1=shards[i];c.object2=shards[j];c.disable_collisions=True;c.use_breaking=not strong;c.breaking_threshold=.0028+random.random()*.0018
        if i>=len(seeds) or j>=len(seeds):c.breaking_threshold=.035
        c.breaking_threshold*=120/PHYSICS_STEPS
        if not strong and i<len(seeds) and j<len(seeds):
            weak=c.breaking_threshold
            c.breaking_threshold=.25;c.keyframe_insert('breaking_threshold',frame=1);c.keyframe_insert('breaking_threshold',frame=77)
            c.breaking_threshold=weak;c.keyframe_insert('breaking_threshold',frame=78)
            for curve in o.animation_data.action.fcurves:
                for point in curve.keyframe_points:point.interpolation='CONSTANT'
        o['surviving_cluster']=strong;constraints.append(o)
    for i,j,shared in adjacency:
        u=sum(p[0] for p in shared)/len(shared);z=sum(p[1] for p in shared)/len(shared)
        ci=cluster(*seeds[i]);cj=cluster(*seeds[j]);bond(i,j,base+xyz(u,z),ci>0 and ci==cj)
    for j in range(18):
        u=(j+.5)*WIDTH/18
        nearest=min(range(len(seeds)),key=lambda i:min(abs(seeds[i][0]-u),WIDTH-abs(seeds[i][0]-u))**2+(seeds[i][1]-.008)**2)
        bond(nearest,len(seeds)+j,base+Vector((.06*math.cos(j*math.tau/18),.06*math.sin(j*math.tau/18),.006)))
        bond(len(seeds)+j,len(seeds)+(j+1)%18,base+Vector((0,0,.005)))
        for i,(su,sz) in enumerate(seeds):
            du=min(abs(su-u),WIDTH-abs(su-u))
            if sz<.075 and du<.09 and i!=nearest:
                o=bpy.data.objects.new(f'Foot neighboring collision filter {i:03d}-{j:02d}',None);bpy.context.collection.objects.link(o)
                bpy.context.view_layer.objects.active=o;bpy.ops.rigidbody.constraint_add();c=o.rigid_body_constraint;c.type='GENERIC';c.object1=shards[i];c.object2=shards[len(seeds)+j];c.disable_collisions=True
                o['surviving_cluster']=False;constraints.append(o)
    # A gentle tipping impulse moves the coherent bonded vase across the support edge.
    # After raw frame 45 all movement, fracture, bouncing and sliding comes from Bullet.
    for o,m in zip(shards,original):
        rb=o.rigid_body;rb.kinematic=True;rb.keyframe_insert('kinematic',frame=1);rb.keyframe_insert('kinematic',frame=45);rb.kinematic=False;rb.keyframe_insert('kinematic',frame=46)
        o.rotation_mode='QUATERNION'
        for f in range(1,46):
            angle=math.radians(24)*((f-1)/44)**1.35
            transform=Matrix.Translation(pivot)@Matrix.Rotation(angle,4,'Y')@Matrix.Translation(-pivot)@m
            loc,quat,scale=transform.decompose();o.location=loc;o.rotation_quaternion=quat
            o.keyframe_insert('location',frame=f);o.keyframe_insert('rotation_quaternion',frame=f)
        for fc in o.animation_data.action.fcurves:
            for kp in fc.keyframe_points:kp.interpolation='LINEAR' if fc.data_path!='rigid_body.kinematic' else 'CONSTANT'
    rw=s.rigidbody_world;rw.substeps_per_frame=PHYSICS_STEPS;rw.solver_iterations=60;rw.time_scale=1;rw.point_cache.frame_start=1;rw.point_cache.frame_end=300
    rw.point_cache.use_disk_cache=False
    s['physics_cache_directory']=str(TMP);s['physics_method']='Bullet convex shell cells, adjacency FIXED bonds with local impulse breaking; persistent curved clusters'
    s.frame_set(1);bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=str(TMP/'physics_source.blend'))
    def sample(n):
        result=np.zeros((n,len(shards),7),np.float32)
        for f in range(1,n+1):
            s.frame_set(f);dg=bpy.context.evaluated_depsgraph_get()
            for i,o in enumerate(shards):
                loc,q,_=o.evaluated_get(dg).matrix_world.decompose();result[f-1,i,:3]=loc;result[f-1,i,3:]=q
            if f%30==0:print('BULLET_SAMPLE',f,flush=True)
        return result
    start=time.time();raw=sample(300);np.savez_compressed(TMP/'bullet_raw.npz',transforms=raw)
    print('BULLET_FINISHED',time.time()-start,flush=True)
    # Collision geometry and true shell mass audit, plus contact/settle measurements.
    local_min=[]
    for o in shards:local_min.append(np.array([v.co[:] for v in bpy.data.meshes[o['render_mesh']].vertices],np.float32))
    def min_z(frame):
        best=100
        for i,vs in enumerate(local_min):
            q=Quaternion(raw[frame-1,i,3:].tolist());rot=np.array(q.to_matrix())
            best=min(best,float((vs@rot.T+raw[frame-1,i,:3])[:,2].min()))
        return best
    contact=next((f for f in range(47,301) if min_z(f)<.007),100)
    # Retiming focuses the slowest passage on the first ceramic-floor collision.
    timeline=[1,48,86,151,202,240]
    raw_times=[1,45,max(46,contact-11),contact+15,min(260,contact+86),300]
    mapping=np.interp(np.arange(1,241),timeline,raw_times)
    # Keep the complete real rigid-body source and constraints in the saved deliverable.
    source=bpy.data.collections.new('Physics source | enable world to resimulate at 60 fps');s.collection.children.link(source)
    for o in shards+constraints:
        for c in list(o.users_collection):c.objects.unlink(o)
        source.objects.link(o);o.hide_render=True
    source.hide_viewport=True;source.hide_render=True;rw.enabled=False
    displays=[]
    for i,o in enumerate(shards):
        display=bpy.data.objects.new(f'Baked Bullet porcelain {i:03d}',bpy.data.meshes[o['render_mesh']]);bpy.context.collection.objects.link(display);display.rotation_mode='QUATERNION';display['raw_physics_object']=o.name
        for f,t in enumerate(mapping,1):
            a=int(math.floor(t))-1;b=min(a+1,299);mix=t-(a+1)
            display.location=Vector(raw[a,i,:3]).lerp(Vector(raw[b,i,:3]),mix)
            qa=Quaternion(raw[a,i,3:].tolist());qb=Quaternion(raw[b,i,3:].tolist());display.rotation_quaternion=qa.slerp(qb,mix)
            display.keyframe_insert('location',frame=f);display.keyframe_insert('rotation_quaternion',frame=f)
        for fc in display.animation_data.action.fcurves:
            for kp in fc.keyframe_points:kp.interpolation='LINEAR'
        # Very small edge bevel catches broken-white ceramic without changing colliders.
        bev=display.modifiers.new('Ceramic edge relief','BEVEL');bev.width=.00013;bev.segments=2
        displays.append(display)
    s.frame_end=240;setup_gpu(s)
    # Dust uses a real particle emitter at the collision patch, with gravity and drag.
    impact_frame=int(np.interp(contact,raw_times,timeline))
    impact_ids=np.argsort(raw[contact-1,:,2])[:12];impact_center=raw[contact-1,impact_ids,:3].mean(axis=0);impact_center[2]=.012
    dust,dustp=material('Porcelain dust grains',(.64,.64,.61),.9)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1,radius=1,location=(0,0,-20));grain=bpy.context.object;grain.name='Dust particle render grain';grain.data.materials.append(dust)
    bpy.ops.mesh.primitive_circle_add(vertices=32,radius=.08,fill_type='NGON',location=impact_center);em=bpy.context.object;em.name='Impact dust | physical particles';em.show_instancer_for_render=False
    bpy.ops.object.particle_system_add();ps=em.particle_systems[-1].settings;ps.type='EMITTER';ps.count=500;ps.frame_start=impact_frame;ps.frame_end=impact_frame+5;ps.lifetime=36;ps.normal_factor=.34;ps.factor_random=.5;ps.particle_size=.0011;ps.size_random=.75;ps.render_type='OBJECT';ps.instance_object=grain;ps.effector_weights.gravity=.17;ps.brownian_factor=.05;ps.damping=.28
    em.particle_systems[-1].point_cache.frame_start=1;em.particle_systems[-1].point_cache.frame_end=240;em.particle_systems[-1].point_cache.use_disk_cache=False
    # Organic volumetric puff. Noise-eroded density is animated, never a hard volume silhouette.
    puff=bpy.data.materials.new('Ceramic impact dust | eroded volume');puff.use_nodes=True;pn=puff.node_tree.nodes;pl=puff.node_tree.links;pn.remove(pn.get('Principled BSDF'))
    pv=pn.new('ShaderNodeVolumePrincipled');pv.inputs['Color'].default_value=(.72,.71,.68,1);pv.inputs['Anisotropy'].default_value=.18
    pc=pn.new('ShaderNodeTexCoord');dist=pn.new('ShaderNodeVectorMath');dist.operation='DISTANCE';dist.inputs[1].default_value=(.5,.5,.5);pl.new(pc.outputs['Generated'],dist.inputs[0])
    falloff=pn.new('ShaderNodeMapRange');falloff.inputs['From Min'].default_value=.10;falloff.inputs['From Max'].default_value=.50;falloff.inputs['To Min'].default_value=1;falloff.inputs['To Max'].default_value=0;falloff.clamp=True;pl.new(dist.outputs['Value'],falloff.inputs[0])
    puffnoise=pn.new('ShaderNodeTexNoise');puffnoise.inputs['Scale'].default_value=5;puffnoise.inputs['Detail'].default_value=5;puffnoise.inputs['Roughness'].default_value=.7;pl.new(pc.outputs['Generated'],puffnoise.inputs['Vector'])
    density=pn.new('ShaderNodeMath');density.operation='MULTIPLY';pl.new(falloff.outputs[0],density.inputs[0]);pl.new(puffnoise.outputs['Fac'],density.inputs[1])
    strength=pn.new('ShaderNodeMath');strength.operation='MULTIPLY';pl.new(density.outputs[0],strength.inputs[0]);pl.new(strength.outputs[0],pv.inputs['Density']);pl.new(pv.outputs[0],pn.get('Material Output').inputs['Volume'])
    for f,v in [(1,0),(impact_frame-1,0),(impact_frame+3,.85),(impact_frame+20,.38),(impact_frame+52,0),(240,0)]:strength.inputs[1].default_value=v;strength.inputs[1].keyframe_insert('default_value',frame=f)
    puf=cube('Impact puff | noise feathered volume',(impact_center[0],impact_center[1],.09),(.4,.30,.18),puff,0)
    for f,scale,loc in [(1,(.1,.1,.1),(.0,.0,.0)),(impact_frame,(.14,.14,.14),(.0,.0,.0)),(impact_frame+12,(1,1,1),(.04,.0,.04)),(impact_frame+52,(1.9,1.6,1.6),(.12,.02,.09)),(240,(1.9,1.6,1.6),(.12,.02,.09))]:
        puf.scale=scale;puf.location=Vector((impact_center[0],impact_center[1],.09))+Vector(loc);puf.keyframe_insert('scale',frame=f);puf.keyframe_insert('location',frame=f)
    # Camera remains low; a small planned tilt follows the falling product before impact.
    bpy.ops.object.camera_add(location=(1.20,-2.60,.43));camera=bpy.context.object;camera.name='Camera';s.camera=camera;camera.data.lens=48;camera.data.sensor_width=36;camera.data.sensor_fit='HORIZONTAL';camera.data.clip_end=100
    focus=bpy.data.objects.new('ShotFocus | measured physics',None);bpy.context.collection.objects.link(focus);camera.data.dof.use_dof=True;camera.data.dof.focus_object=focus;camera.data.dof.aperture_fstop=4.5;camera.data.dof.aperture_blades=9
    for f,target in [(1,(-.19,0,.57)),(48,(-.10,0,.55)),(impact_frame-7,(float(impact_center[0]),0,.25)),(240,(float(impact_center[0]),0,.25))]:
        camera.rotation_euler=(Vector(target)-camera.location).to_track_quat('-Z','Y').to_euler();camera.keyframe_insert('rotation_euler',frame=f)
    for f in range(1,241):
        s.frame_set(f)
        if f<impact_frame-6:
            t=float(mapping[f-1]);idx=int(t)-1
            mass=np.array([o.rigid_body.mass for o in shards]);com=np.average(raw[idx,:,:3],axis=0,weights=mass)
            focus.location=com+Vector((0,-.04,0))
        else:focus.location=(float(impact_center[0]),float(impact_center[1]),.055)
        focus.keyframe_insert('location',frame=f)
    for obj in [camera,focus,puf]:
        for fc in obj.animation_data.action.fcurves:
            for kp in fc.keyframe_points:kp.interpolation='BEZIER' if obj==camera else 'LINEAR'
    # Bake particles in RAM by forward evaluation. The editable emitter is retained.
    for f in range(1,241):s.frame_set(f)
    s.frame_set(1)
    report={'seed':SEED,'vase_height_m':HEIGHT,'vase_max_diameter_m':.302,'wall_thickness_m':THICKNESS,'porcelain_cells':len(shards),'fixed_bonds':sum(o.rigid_body_constraint.type=='FIXED' for o in constraints),'collision_filters':sum(o.rigid_body_constraint.type=='GENERIC' for o in constraints),'strong_bonds':sum(bool(o['surviving_cluster']) for o in constraints),'mass_kg':sum(o.rigid_body.mass for o in shards),'raw_fps':60,'raw_frames':300,'substeps':PHYSICS_STEPS,'solver_iterations':60,'margin_m':.00004,'collider_inset_fraction':.025,'weak_bond_impulse_range':[.0028*120/PHYSICS_STEPS,.0046*120/PHYSICS_STEPS],'foot_bond_impulse':.035*120/PHYSICS_STEPS,'friction':.48,'restitution':.15,'raw_contact_frame':contact,'presentation_contact_frame':impact_frame,'timeline':timeline,'raw_times':raw_times,'final_floor_clearance_m':min_z(300),'settled_center_span_m':np.ptp(raw[-1,:,:3],axis=0).tolist(),'raw_cache':str(TMP/'bullet_raw.npz'),'bake_seconds':round(time.time()-start,2),'hdr_resolution':[4096,2048]}
    (OUT/'physics_audit.json').write_text(json.dumps(report,indent=2))
    provenance=bpy.data.texts.new('PHYSICS_PROVENANCE.json');provenance.write(json.dumps(report,indent=2))
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
    print('BUILD_COMPLETE',json.dumps(report),flush=True)


def main():
    argv=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else sys.argv[1:]
    p=argparse.ArgumentParser();p.add_argument('--inside',action='store_true');p.add_argument('--stage',default='all');p.add_argument('--frames',default='');p.add_argument('--preview',action='store_true');p.add_argument('--workers',type=int,default=4);p.add_argument('--iteration',type=int,default=1)
    args=p.parse_args(argv)
    if args.inside:inside_blender(args)
    else:orchestrate(args)


if __name__=='__main__':main()
