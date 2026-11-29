from pathlib import Path
import json,numpy as np,cv2
ROOT=Path(__file__).resolve().parent;cache=Path('@ARGUS_TMP@/argus_v64_helicopter_r0_g0_g2');folder=ROOT/'out/preview/measurements';folder.mkdir(exist_ok=True)
rows=json.loads((ROOT/'out/physics_audit.json').read_text())['records'];panels=[]
for f in [80,120,180,240]:
 snap=np.load(cache/f'upgraded_{f:04d}.npz');column=snap['density'].sum(axis=2)*.2
 mapped=cv2.applyColorMap(np.clip(column.T[::-1]/.22*255,0,255).astype(np.uint8),cv2.COLORMAP_MAGMA)
 im=cv2.resize(mapped,(540,480));panel=np.full((530,540,3),245,np.uint8);panel[50:]=im
 cv2.putText(panel,f'Frame {f}: column mass 0 - 0.22 kg/m2',(8,30),cv2.FONT_HERSHEY_SIMPLEX,.58,(20,20,20),1)
 panels.append(panel)
cv2.imwrite(str(folder/'column_mass.jpg'),np.vstack([np.hstack(panels[:2]),np.hstack(panels[2:])]))
canvas=np.full((620,1200,3),245,np.uint8);colors=[(30,80,220),(220,100,30),(60,150,40),(180,40,180),(50,160,180),(30,30,30)]
def drawplot(bounds,title,xlabel,ylabel,series,xmax,ymax):
 x0,y0,w,h=bounds;cv2.rectangle(canvas,(x0,y0),(x0+w,y0+h),(70,70,70),1)
 cv2.putText(canvas,title,(x0,y0-25),cv2.FONT_HERSHEY_SIMPLEX,.65,(20,20,20),1)
 cv2.putText(canvas,xlabel,(x0+40,y0+h+35),cv2.FONT_HERSHEY_SIMPLEX,.5,(20,20,20),1)
 cv2.putText(canvas,ylabel,(x0,y0-5),cv2.FONT_HERSHEY_SIMPLEX,.45,(20,20,20),1)
 for i,(label,x,y) in enumerate(series):
  points=np.column_stack((x0+np.asarray(x)/xmax*w,y0+h-np.asarray(y)/ymax*h)).astype(np.int32)
  cv2.polylines(canvas,[points],False,colors[i],2)
  cv2.putText(canvas,label,(x0+10,y0+20+i*20),cv2.FONT_HERSHEY_SIMPLEX,.45,colors[i],1)
 for value in np.linspace(0,xmax,5):cv2.putText(canvas,f'{value:g}',(int(x0+w*value/xmax)-5,y0+h+16),cv2.FONT_HERSHEY_SIMPLEX,.35,(30,30,30),1)
 for value in np.linspace(0,ymax,5):cv2.putText(canvas,f'{value:g}',(x0-30,int(y0+h-h*value/ymax)+5),cv2.FONT_HERSHEY_SIMPLEX,.35,(30,30,30),1)
series=[(f'f{f}',np.arange(.25,40,.5),rows[f-1]['radial_mass_kg']) for f in [48,80,120,160,200,240]]
drawplot((60,70,500,440),'Outward radial mass distribution','radius / metres','kg per half-metre shell',series,40,5)
series=[(label,np.arange(240)/24,[r[k] for r in rows]) for k,label in [('airborne_kg','Airborne'),('reservoir_kg','Reservoir'),('settled_kg','Settled'),('escaped_kg','Escaped')]]
drawplot((670,70,480,440),'Finite sediment balance','time / seconds','kg',series,10,50)
cv2.imwrite(str(folder/'mass_profiles.jpg'),canvas)
