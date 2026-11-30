from pathlib import Path
import cv2,numpy as np,json
R=Path(__file__).resolve().parent;O=R/'out';D=O/'preview/comparison';D.mkdir(exist_ok=True,parents=True)
rois={'foreground_anchor':(.60,.59,.99,.99),'midground_fire':(.22,.44,.59,.81),'near_trees':(.74,.09,.94,.36),'middle_trees':(.29,.05,.47,.25),'distant_corridor':(.49,.04,.64,.20)}
report={'baseline_source':'Retained H.264 delivery decoded to PNG; compression differs from new PNGs','roi_definitions':rois,'frames':[]}
for i in [1,120,240]:
 a=cv2.imread(str(O/f'preview/baseline/{i:04d}.png'));b=cv2.imread(str(O/f'preview/approved/{i:04d}.png'));h,w=b.shape[:2];row={'output':i,'rois':{}}
 annotated=b.copy()
 for j,(name,(x0,y0,x1,y1)) in enumerate(rois.items()):
  x0,x1=int(x0*w),int(x1*w);y0,y1=int(y0*h),int(y1*h);stats={}
  for k,im in [('before',a),('after',b)]:
   g=cv2.cvtColor(im[y0:y1,x0:x1],cv2.COLOR_BGR2GRAY).astype(np.float32);stats[k]={'mean_luma':float(g.mean()),'contrast_std':float(g.std()),'coefficient_variation':float(g.std()/max(g.mean(),1)), 'laplacian_variance':float(cv2.Laplacian(g,cv2.CV_32F).var())}
  row['rois'][name]=stats
  color=[(90,220,120),(60,160,255),(255,180,90),(220,190,150),(255,220,200)][j];cv2.rectangle(annotated,(x0,y0),(x1,y1),color,1);cv2.putText(annotated,name,(x0+2,y0+15),cv2.FONT_HERSHEY_SIMPLEX,.38,color,1,cv2.LINE_AA)
  cv2.imwrite(str(D/f'{i:04d}_{name}_before_after.jpg'),np.hstack([a[y0:y1,x0:x1],b[y0:y1,x0:x1]]))
 mask=cv2.imread(str(O/f'preview/masks/{i:04d}.png'),0)
 if mask is not None:
  row['anchor_visible_percent']=float(100*(mask>127).mean());tinted=b.copy();tinted[mask>127]=(.4*tinted[mask>127]+.6*np.array([65,220,110])).astype(np.uint8);cv2.imwrite(str(D/f'{i:04d}_anchor_coverage.jpg'),tinted)
 cv2.imwrite(str(D/f'{i:04d}_annotated.jpg'),annotated);cv2.imwrite(str(D/f'{i:04d}_before_after.jpg'),np.hstack([a,b]));report['frames'].append(row)
(O/'corridor_measured_delta.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
