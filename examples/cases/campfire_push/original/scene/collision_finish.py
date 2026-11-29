from pathlib import Path
import cv2,numpy as np,json,hashlib,datetime
R=Path(__file__).resolve().parent;O=R/'out';P=O/'preview'
files=sorted((O/'frames').glob('*.png'));assert len(files)==240
keys=[1,80,160,240];tiles=[];crops=[]
for i in keys:
 im=cv2.imread(str(O/f'frames/{i:04d}.png'));tile=cv2.resize(im,(640,360));cv2.putText(tile,f'OUTPUT {i:03d} / SIM {i+60:03d}',(12,25),cv2.FONT_HERSHEY_SIMPLEX,.5,(245,245,245),1);tiles.append(tile)
 crops.append(im[290:650,220:690])
cv2.imwrite(str(O/'hero_4k.jpg'),np.vstack([np.hstack(tiles[:2]),np.hstack(tiles[2:])]),[cv2.IMWRITE_JPEG_QUALITY,95]);cv2.imwrite(str(O/'detail.jpg'),np.hstack(crops),[cv2.IMWRITE_JPEG_QUALITY,95])
tiles=[]
for i in np.linspace(1,240,16).round().astype(int):
 im=cv2.resize(cv2.imread(str(O/f'frames/{i:04d}.png')),(360,203));cv2.putText(im,f'f{i:03d}',(8,20),cv2.FONT_HERSHEY_SIMPLEX,.45,(245,245,245),1);tiles.append(im)
cv2.imwrite(str(O/'sheet.jpg'),np.vstack([np.hstack(tiles[k:k+4]) for k in range(0,16,4)]),[cv2.IMWRITE_JPEG_QUALITY,94])
previous=None;motion=[];fire=[];clip=[]
for i,p in enumerate(files,1):
 im=cv2.imread(str(p));assert im.shape==(720,1280,3);grey=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY).astype(np.float32)
 if previous is not None:motion.append(float(np.abs(grey-previous).mean()))
 previous=grey;clip.append(float(np.all(im>=250,axis=2).mean()));fire.append(float(((im[:,:,2]>im[:,:,0]*1.8)&(im[:,:,2]>160)).sum()))
assert min(motion)>0
report={'completed_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'pngs':240,'unique_png_sha256':len({hashlib.sha256(p.read_bytes()).hexdigest() for p in files}),'adjacent_motion_min':min(motion),'motion_quartiles':[float(a.mean()) for a in np.array_split(np.array(motion),4)],'max_white_clip_fraction':max(clip),'mean_white_clip_fraction':float(np.mean(clip)),'warm_pixels_min_max':[min(fire),max(fire)],'scene_bytes':(O/'scene.blend').stat().st_size,'video_bytes':(O/'video.mp4').stat().st_size,'encode':json.load(open(O/'collision_delivery_validation.json'))}
(O/'collision_final_delivery.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
for i in [1,120,200,201,202,203,204,240]:
 im=cv2.imread(str(O/f'frames/{i:04d}.png'));cv2.imwrite(str(P/f'collision_final_{i:04d}.png'),im)
strip=[]
for i in range(200,205):
 im=cv2.imread(str(O/f'frames/{i:04d}.png'))[290:650,220:690];cv2.putText(im,f'f{i:03d}',(10,25),cv2.FONT_HERSHEY_SIMPLEX,.6,(255,255,255),1);strip.append(im)
cv2.imwrite(str(P/'collision_200_204.jpg'),np.hstack(strip))
