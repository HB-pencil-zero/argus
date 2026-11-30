"""Final measurement, gallery, frame continuity and cache integrity checks."""
from pathlib import Path
import cv2,numpy as np,json,hashlib,datetime
R=Path(__file__).resolve().parent;O=R/'out';P=O/'preview';keys=[1,80,160,240]
files=sorted((O/'frames').glob('*.png'));assert len(files)==240
# Review galleries use delivered native PNGs. No enlargement is labelled as a native 4K render.
tiles=[];crops=[]
for i in keys:
 im=cv2.imread(str(O/f'frames/{i:04d}.png'));t=cv2.resize(im,(640,360),interpolation=cv2.INTER_AREA)
 cv2.putText(t,f'OUTPUT {i:03d} / {(i-1)/24:.2f}s',(12,24),cv2.FONT_HERSHEY_SIMPLEX,.5,(245,245,245),1,cv2.LINE_AA);tiles.append(t)
 crops.append(im[300:620,260:580])
grid=np.vstack([np.hstack(tiles[:2]),np.hstack(tiles[2:])]);cv2.imwrite(str(O/'hero_4k.jpg'),grid,[cv2.IMWRITE_JPEG_QUALITY,95]);cv2.imwrite(str(O/'detail.jpg'),np.hstack(crops),[cv2.IMWRITE_JPEG_QUALITY,95])
tiles=[]
for i in np.linspace(1,240,16).round().astype(int):
 im=cv2.imread(str(O/f'frames/{i:04d}.png'));im=cv2.resize(im,(360,203));cv2.putText(im,f'f{i:03d} {(i-1)/24:.1f}s',(8,19),cv2.FONT_HERSHEY_SIMPLEX,.45,(245,245,245),1,cv2.LINE_AA);tiles.append(im)
cv2.imwrite(str(O/'sheet.jpg'),np.vstack([np.hstack(tiles[k:k+4]) for k in range(0,16,4)]),[cv2.IMWRITE_JPEG_QUALITY,94])
# All adjacent images must have nonzero motion, including each worker boundary.
deltas=[];last=None
for p in files:
 im=cv2.imread(str(p),0).astype(np.float32)
 if last is not None:deltas.append(float(np.abs(im-last).mean()))
 last=im
assert min(deltas)>0
checks=[]
for item in json.load(open(O/'corridor_cache_preserved.json')):
 path=Path('@ARGUS_TMP@/argus_v62_campfire_push_r0_m2/fire_f3')/item['file'];checks.append(hashlib.sha256(path.read_bytes()).hexdigest()==item['sha256'])
assert len(checks)==240 and all(checks)
now=datetime.datetime.now(datetime.timezone.utc);start=datetime.datetime(2026,11,26,6,29,46,tzinfo=datetime.timezone.utc)
report={'system_completed_timestamp':now.isoformat(),'all_pngs_decoded':240,'cache_hashes_unchanged':240,'adjacent_motion_min':min(deltas),'adjacent_motion_quartiles':[float(x.mean()) for x in np.array_split(np.array(deltas),4)],'scene_bytes':(O/'scene.blend').stat().st_size,'video_bytes':(O/'video.mp4').stat().st_size,'settings':json.load(open(O/'corridor_preservation.json')),'final_metrics':json.load(open(O/'corridor_final_metrics.json')),'encode':json.load(open(O/'corridor_delivery_validation.json'))}
(O/'corridor_final_delivery.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
# Consecutive native hearth crops make temporal continuity inspectable.
picks=[]
for i in range(161,166):
 im=cv2.imread(str(O/f'frames/{i:04d}.png'));crop=im[280:630,240:650];cv2.putText(crop,f'f{i:03d}',(8,20),cv2.FONT_HERSHEY_SIMPLEX,.5,(255,255,255),1);picks.append(crop)
cv2.imwrite(str(P/'consecutive_161_165.jpg'),np.hstack(picks))
