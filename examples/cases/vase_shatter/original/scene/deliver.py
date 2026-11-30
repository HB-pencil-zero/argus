import os, subprocess, json, cv2, hashlib
ROOT=os.path.dirname(os.path.abspath(__file__))
files=[ROOT+'/out/frames/%04d.png'%frame for frame in range(1,241)]
render_start=json.load(open(ROOT+'/out/render_manifest.json'))['start_epoch']
sizes=[];hashes=[]
for path in files:
 image=cv2.imread(path)
 if image is None or image.shape!=(720,1280,3):raise RuntimeError('Missing or invalid frame '+path)
 if os.stat(path).st_mtime<render_start:raise RuntimeError('Frame predates the final render '+path)
 sizes.append(os.path.getsize(path));hashes.append(hashlib.sha256(open(path,'rb').read()).hexdigest())
with open(ROOT+'/out/encode.log','w') as log:
 subprocess.run(['ffmpeg','-y','-framerate','24','-start_number','1','-i',ROOT+'/out/frames/%04d.png','-frames:v','240','-c:v','libx264','-preset','fast','-crf','17','-pix_fmt','yuv420p','-movflags','+faststart',ROOT+'/out/video.mp4'],check=True,stdout=log,stderr=subprocess.STDOUT)
probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=codec_name,pix_fmt,width,height,r_frame_rate,nb_read_frames,duration','-of','json',ROOT+'/out/video.mp4']))
report={'frames':len(files),'unique_frame_hashes':len(set(hashes)),'resolution':[1280,720],'min_png_bytes':min(sizes),'max_png_bytes':max(sizes),'scene_bytes':os.path.getsize(ROOT+'/out/scene.blend'),'video_bytes':os.path.getsize(ROOT+'/out/video.mp4'),'video_probe':probe,'all_frames_generated_after_final_launch':True}
json.dump(report,open(ROOT+'/out/validation.json','w'),indent=2)
with open(ROOT+'/out/preview/final_inspection.json','w') as handle:
 subprocess.run(['@ARGUS_PYTHON@',ROOT+'/lookdev_inspect.py',ROOT+'/out/frames','--out',ROOT+'/out/preview'],stdout=handle,check=True)
print(json.dumps(report,indent=2),flush=True)
