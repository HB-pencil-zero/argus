import cv2, numpy as np, random, math
random.seed(18)
W,H=4096,2048
im=np.full((H,W,3),(224,232,232),np.uint8)
# Hand painted cobalt botanical ornament, deliberately varied brush opacity.
def line(points,width=3,col=(110,57,21)):
 cv2.polylines(im,[np.array(points,np.int32)],False,col,width,cv2.LINE_AA)
def circle(p,r,col,w=2):cv2.circle(im,tuple(map(int,p)),int(r),col,w,cv2.LINE_AA)
for v in [.035,.055,.115,.133,.745,.77,.916,.932,.972,.984]:
 y=int((1-v)*H);cv2.line(im,(0,y),(W,y),(110,50,17),5 if v not in [.745,.916] else 10,cv2.LINE_AA)
for band in [.086,.758,.952]:
 y=(1-band)*H
 xs=np.arange(W);ys=y+12*np.sin(xs*2*np.pi/95)
 line(list(zip(xs,ys)),4)
 for x in range(0,W,96):circle((x,y),5,(125,68,24),-1)
for unit in range(9):
 cx=(unit+.5)*W/9;cy=H*.52+random.uniform(-45,45)
 # curved branches and leaves
 for side in [-1,1]:
  pts=[]
  for t in np.linspace(0,1,100):pts.append((cx+side*(30+125*t+24*math.sin(t*5)),H*.85-t*H*.54))
  line(pts,6,(121,63,22))
  for j in range(8):
   t=.12+j*.105;x=cx+side*(30+125*t+24*math.sin(t*5));y=H*.85-t*H*.54
   for s in [-1,1]:
    ang=side*.4+s*.8;dx=math.cos(ang)*side*57;dy=-math.sin(abs(ang))*45
    leaf=np.array([(x,y),(x+dx*.45-s*12,y+dy*.45+8),(x+dx,y+dy),(x+dx*.42+s*12,y+dy*.45-9)],np.int32)
    cv2.fillPoly(im,[leaf],(145+random.randint(-12,12),78,28),cv2.LINE_AA);line([(x,y),(x+dx,y+dy)],2,(103,43,15))
 for bx,by,r in [(cx,cy,89),(cx-110,cy-220,54),(cx+112,cy+215,62)]:
  for ring,sz,count in [(1,1,17),(2,.65,13),(3,.36,9)]:
   for k in range(count):
    a=2*math.pi*k/count+ring*.21
    pts=[]
    for t in np.linspace(0,2*math.pi,45):
     rr=r*sz*(.58+.38*math.cos(t));tang=r*sz*.20*math.sin(t)
     pts.append((bx+rr*math.cos(a)-tang*math.sin(a),by+rr*math.sin(a)+tang*math.cos(a)))
    line(pts,4 if ring==1 else 3,(119+random.randint(-15,15),54,18))
  circle((bx,by),9,(112,50,17),-1)
 # shoulder petal pendants
 for dx in [-165,-82,0,82,165]:
  x=cx+dx;y=H*.21;pts=[]
  for t in np.linspace(0,2*math.pi,65):pts.append((x+26*math.sin(t)*(1+.35*math.cos(t)),y+55*(1-math.cos(t))))
  line(pts,4)
noise=np.random.default_rng(3).normal(0,.9,(H,W,1))
im=np.clip(im.astype(float)+noise,0,255).astype(np.uint8)
cv2.imwrite('porcelain_pattern.png',im)
