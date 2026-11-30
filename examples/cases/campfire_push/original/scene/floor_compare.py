from pathlib import Path
import cv2,numpy as np,json,hashlib
R=Path(__file__).resolve().parent;O=R/'out';D=O/'preview/comparison';D.mkdir(exist_ok=True)
rows=[]
for i in [1,80,160,240]:
 a=cv2.imread(str(O/f'frames_floor_before/{i:04d}.png'));b=cv2.imread(str(O/f'preview/floor_v3/{i:04d}.png'))
 # Ground ROI excludes hearth and its direct glow; native 1:1 bottom foreground.
 roi=(slice(570,710),slice(80,1200));aa=cv2.cvtColor(a[roi],cv2.COLOR_BGR2GRAY);bb=cv2.cvtColor(b[roi],cv2.COLOR_BGR2GRAY)
 def metrics(im):return {'mean':float(im.mean()),'contrast_std':float(im.std()),'lowpass_std_sigma8':float(cv2.GaussianBlur(im.astype(float),(0,0),8).std()),'laplacian':float(cv2.Laplacian(im,cv2.CV_64F).var())}
 rows.append({'frame':i,'before':metrics(aa),'after':metrics(bb)})
 cv2.imwrite(str(D/f'ground_{i:04d}.jpg'),np.vstack([a[roi],b[roi]]),[cv2.IMWRITE_JPEG_QUALITY,96])
 cv2.imwrite(str(D/f'hearth_{i:04d}.jpg'),np.vstack([a[300:610,180:860],b[300:610,180:860]]),[cv2.IMWRITE_JPEG_QUALITY,96])
(O/'floor_roi_metrics.json').write_text(json.dumps(rows,indent=2))
old=json.loads((O/'floor_cache_hashes_before.json').read_text());now={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((O/'fire_f3').glob('*.vdb'))};assert old==now
(O/'floor_cache_preserved.json').write_text(json.dumps({'files':len(now),'unchanged_sha256':old==now,'distinct':len(set(now.values()))},indent=2))
