import os,json,subprocess,cv2,numpy as np
fs=[f'out/frames/{i:04d}.png' for i in range(1,241)];missing=[p for p in fs if not os.path.isfile(p)]
assert not missing,missing
shape=[];motion=[];prev=None
for p in fs:
 im=cv2.imread(p);assert im is not None and im.shape==(720,1280,3),(p,None if im is None else im.shape)
 if prev is not None:motion.append(float(np.abs(im.astype(np.float32)-prev).mean()))
 prev=im.astype(np.float32)
probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json','out/video.mp4']))
r={'frame_count':len(fs),'resolution':[1280,720],'blend_bytes':os.path.getsize('out/scene.blend'),'video_bytes':os.path.getsize('out/video.mp4'),'video_probe':probe,'adjacent_frame_difference_mean':float(np.mean(motion)),'adjacent_frame_difference_min':float(np.min(motion)),'last_quarter_difference':float(np.mean(motion[-60:]))}
assert probe['streams'][0]['codec_name']=='h264';assert probe['streams'][0]['pix_fmt']=='yuv420p';assert probe['streams'][0]['nb_frames']=='240';assert float(probe['format']['duration'])==10.0
json.dump(r,open('out/delivery_verification.json','w'),indent=2);print(json.dumps(r,indent=2))
