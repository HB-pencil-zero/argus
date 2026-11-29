import json,cv2,numpy as np
from pathlib import Path
R=Path(__file__).resolve().parent;O=R/'out';D=Path('@ARGUS_TMP@/argus_v62_campfire_push_r1_m1/measure');P=O/'preview/boundary_masks';P.mkdir(exist_ok=True);rows=[]
for i in [1,120,202,240]:
 masks=[]
 for stage in ['before','after']:
  m=np.zeros((720,1280),np.uint8)
  for tri in json.loads((D/f'{stage}_{i:04d}.json').read_text()):cv2.fillConvexPoly(m,np.array(tri,dtype=np.int32),255)
  cv2.imwrite(str(P/f'{stage}_{i:04d}.png'),m);masks.append(m>127)
 a,b=masks;u=a|b;inter=a&b;xor=a^b
 rows.append({'frame':i,'before_pixels':int(a.sum()),'after_pixels':int(b.sum()),'projected_silhouette_changed_union_percent':float(xor.sum()/u.sum()*100),'IoU':float(inter.sum()/u.sum()),'method':'Projected union of original mesh triangles; no DOF or scene occlusion. Includes below-ground geometry.'})
 im=np.zeros((720,1280,3),np.uint8);im[inter]=(120,120,120);im[a&~b]=(70,70,230);im[b&~a]=(70,220,70);cv2.imwrite(str(P/f'delta_{i:04d}.png'),im)
(O/'hearth_boundary_delta.json').write_text(json.dumps(rows,indent=2));print(json.dumps(rows,indent=2))
# Compare fixed native hearth crops against the inherited H.264 video.
lines=[]
for i in [1,120,202,240]:
 cap=cv2.VideoCapture(str(O/'video_before_hearth.mp4'));cap.set(cv2.CAP_PROP_POS_FRAMES,i-1);ok,old=cap.read();cap.release();assert ok;new=cv2.imread(str(O/f'preview/hearth_final/{i:04d}.png'));roi=(slice(330,620),slice(210,820));a=old[roi];b=new[roi]
 for im,label in [(a,'BEFORE'),(b,'AFTER')]:cv2.putText(im,f'{label} {i}',(8,22),cv2.FONT_HERSHEY_SIMPLEX,.55,(255,255,255),1,cv2.LINE_AA)
 lines.append(np.hstack((a,b)))
cv2.imwrite(str(O/'preview/hearth_before_after.jpg'),np.vstack(lines),[cv2.IMWRITE_JPEG_QUALITY,95])
