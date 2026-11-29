import cv2,numpy as np,json
from pathlib import Path
O=Path(__file__).resolve().parent/'out';rows=[]
for i in [1,80,120,160,200,201,202,203,204,240]:
 p=O/f'frames/{i:04d}.png'
 if not p.exists():continue
 a=cv2.imread(str(O/f'retained_background/{i:04d}.png'))[260:640,240:760];b=cv2.imread(str(p))[260:640,240:760]
 def flame(x):return (x[:,:,2]>180)&(x[:,:,1]>90)&(x[:,:,2]>x[:,:,0]*1.6)&(x[:,:,1]>x[:,:,0]*1.25)
 u=flame(a);v=flame(b);union=(u|v).sum();rows.append({'frame':i,'hearth_mean_absolute_rgb_delta':float(np.abs(a.astype(float)-b.astype(float)).mean()),'bright_warm_silhouette_iou':float((u&v).sum()/max(1,union)),'silhouette_changed_union_fraction':float((u^v).sum()/max(1,union)),'before_bright_warm_pixels':int(u.sum()),'after_bright_warm_pixels':int(v.sum())})
(O/'collision_measured_delta.json').write_text(json.dumps(rows,indent=2));print(json.dumps(rows,indent=2))
