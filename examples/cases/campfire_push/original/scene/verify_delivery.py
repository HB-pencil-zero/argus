from pathlib import Path
import cv2,numpy as np,json,subprocess,shutil
R=Path(__file__).resolve().parent;O=R/'out';P=O/'preview'
fs=sorted((O/'frames').glob('[0-9][0-9][0-9][0-9].png'));assert len(fs)==240
ims=[];deltas=[];prev=None
for i,p in enumerate(fs,1):
 assert p.name==f'{i:04d}.png'
 im=cv2.imread(str(p));assert im is not None and im.shape==(720,1280,3),p
 gray=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY).astype(np.float32)
 if prev is not None:deltas.append(float(np.abs(gray-prev).mean()))
 prev=gray
 if i in [1,80,120,160,240]:ims.append((i,im))
cap=cv2.VideoCapture(str(O/'video.mp4'));n=0
while True:
 ok,im=cap.read()
 if not ok:break
 assert im.shape==(720,1280,3);n+=1
cap.release();assert n==240,n
picked={i:im for i,im in ims}
for i in picked:shutil.copy2(O/f'frames/{i:04d}.png',P/f'{i:04d}.png')
cv2.imwrite(str(O/'hero_4k.jpg'),cv2.resize(picked[120],(3840,2160),interpolation=cv2.INTER_LANCZOS4),[cv2.IMWRITE_JPEG_QUALITY,95])
sheet=np.vstack([np.hstack([picked[1],picked[80]]),np.hstack([picked[160],picked[240]])]);cv2.imwrite(str(O/'sheet.jpg'),sheet,[cv2.IMWRITE_JPEG_QUALITY,94])
crops=[picked[i][180:580,350:750] for i in [1,80,160,240]];cv2.imwrite(str(O/'detail.jpg'),np.hstack(crops),[cv2.IMWRITE_JPEG_QUALITY,95])
report=json.loads(subprocess.check_output(['@ARGUS_PYTHON@',str(R/'lookdev_inspect.py'),str(O/'frames'),'--out',str(P)],text=True));report['adjacent_frame_motion_quartiles']=[round(float(x.mean()),4) for x in np.array_split(deltas,4)];report['decoded_video_frames']=n;report['hero_4k_provenance']='Lanczos enlargement of actual native 1280x720 frame 0120; not a native 4K render'
(O/'final_visual_metrics.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
