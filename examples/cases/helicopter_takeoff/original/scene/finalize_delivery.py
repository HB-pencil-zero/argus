"""Validate all rendered frames, encode the movie, and record measured delivery."""
import json, os, re, shutil, subprocess, time
from pathlib import Path
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent

def finalize(samples=64, workers=6, render_seconds=None):
    frames = ROOT/'out/frames'
    expected = [frames/f'{f:04d}.png' for f in range(1,241)]
    bad = []
    max_clip = 0.
    for p in expected:
        im = cv2.imread(str(p))
        if im is None or im.shape != (720,1280,3) or im.dtype != np.uint8:
            bad.append(p.name)
            continue
        gray = cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
        max_clip = max(max_clip, float((gray >= 250).mean()*100))
    if bad:
        raise RuntimeError(f'Missing or invalid frames: {bad}')
    assert (ROOT/'out/scene.blend').stat().st_size > 1000000
    with (ROOT/'out/encode.log').open('w') as log:
        subprocess.run(['ffmpeg','-y','-framerate','24','-start_number','1','-i',str(frames/'%04d.png'),
            '-frames:v','240','-c:v','libx264','-threads','8','-crf','18','-preset','slow','-pix_fmt','yuv420p',
            '-movflags','+faststart',str(ROOT/'out/video.mp4')],stdout=log,stderr=subprocess.STDOUT,check=True)
    probe = json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-select_streams','v:0',
        '-show_entries','stream=codec_name,pix_fmt,width,height,r_frame_rate,nb_read_frames,duration',
        '-of','json',str(ROOT/'out/video.mp4')],text=True))['streams'][0]
    assert probe['codec_name']=='h264' and probe['pix_fmt']=='yuv420p'
    assert int(probe['nb_read_frames'])==240 and probe['r_frame_rate']=='24/1'
    assert abs(float(probe['duration'])-10)<.001
    subprocess.run(['ffmpeg','-v','error','-i',str(ROOT/'out/video.mp4'),'-f','null','-'],check=True)
    preview = ROOT/'out/preview'
    archive = preview/'pre_delivery'
    archive.mkdir(exist_ok=True)
    for p in preview.glob('*.jpg'):
        p.replace(archive/p.name)
    for f in [48,80,120,160,200,225,240]:
        shutil.copy2(frames/f'{f:04d}.png',preview/f'{f:04d}.png')
    def inspect(source, report):
        result = subprocess.run(['@ARGUS_PYTHON@',str(ROOT/'lookdev_inspect.py'),str(source),
            '--out',str(preview)],capture_output=True,text=True,check=True)
        report.write_text(result.stdout)
        return json.loads(result.stdout)
    keyframes = inspect(preview,preview/'keyframe_inspection.json')
    for p in preview.glob('lookdev_*.jpg'):
        p.replace(preview/('keyframes_'+p.name))
    stats = inspect(frames,ROOT/'out/final_inspection.json')
    aircraft=[];dust=[]
    for f in [48,80,120,160,200,225,240]:
        im=cv2.imread(str(frames/f'{f:04d}.png'))
        aircraft.append(im[200:520,280:700])
        dust.append(im[430:690,500:1100])
    cv2.imwrite(str(preview/'aircraft_crops.jpg'),np.hstack(aircraft),[cv2.IMWRITE_JPEG_QUALITY,95])
    cv2.imwrite(str(preview/'dust_crops.jpg'),np.hstack(dust),[cv2.IMWRITE_JPEG_QUALITY,95])
    logs = []
    for p in list(frames.glob('*.log')) + list((preview/'aftermath').glob('*.log')):
        done = re.findall(r'FRAME_DONE (\d+) seconds ([\d.]+)',p.read_text())
        logs.extend((int(f),float(t)) for f,t in done)
    timings = dict(logs)
    assert len(timings)==240, f'Expected 240 render timing records, got {len(timings)}'
    batch_path = frames/'batch.json'
    batch = json.loads(batch_path.read_text()) if batch_path.exists() else {}
    recovery_path=ROOT/'out/recovery_workers.json'
    recovery=json.loads(recovery_path.read_text()) if recovery_path.exists() else None
    if batch and not all(r['exit']==0 for r in batch['results']):
        assert recovery and all(r['exit']==0 for r in recovery['results'])
        assert all(r['exit'] in (0,-15) for r in batch['results'])
        # All 240 frames and timing records have already been validated above.
        recovered={f for r in recovery['results'] for f in r['frames']}
        assert recovered and all(f in timings for f in recovered)
        batch['recovery']=recovery
        batch['seconds']=max(p.stat().st_mtime for p in expected)-(batch_path.stat().st_mtime-batch['seconds'])
    forbidden = [str(p.relative_to(ROOT)) for p in ROOT.rglob('*') if p.suffix in ('.vdb','.uni','.bphys','.npz','.npy')]
    assert not forbidden, forbidden
    report = dict(frames=240,resolution=[1280,720],fps=24,samples=samples,workers=workers,
        gpu_visibility=os.environ.get('CUDA_VISIBLE_DEVICES'),device='Cycles OPTIX GPU',denoising='OPTIX',
        render_seconds=render_seconds if render_seconds is not None else batch.get('seconds'),
        frame_seconds=timings,worker_results=batch.get('results'),recovery=batch.get('recovery'),gpu_assignments=[0,1,2,3,0,1],video=probe,
        all_frames_max_highlight_clip_pct=round(max_clip,4),workspace_physics_cache_files=forbidden,
        output_bytes=dict(frames=sum(p.stat().st_size for p in expected),scene=(ROOT/'out/scene.blend').stat().st_size,
                          video=(ROOT/'out/video.mp4').stat().st_size))
    (ROOT/'out/delivery_audit.json').write_text(json.dumps(report,indent=2))
    # F1 notes are written from current scene and delivery measurements after visual review.
    print(json.dumps({k:v for k,v in report.items() if k != 'frame_seconds'},indent=2))

if __name__=='__main__':
    finalize()
