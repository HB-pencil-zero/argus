# frame checks: per-second motion in sky / water / grass regions, and a 12-frame contact sheet
import cv2, numpy as np, glob, sys
fs=sorted(glob.glob("out/frames/*.png")); print("frames",len(fs))
ims=[cv2.resize(cv2.imread(f,0),(320,180)).astype(np.float32) for f in fs]
# rows: sky 0-55, water 75-110, grass 125-180 (in the 320x180 frame; horizon ~ row 60-65)
reg={"sky":slice(0,55),"water":slice(72,105),"grass":slice(125,180)}
for s in range(len(ims)//24):
    out=[]
    for k,r in reg.items():
        d=np.mean([np.abs(ims[i+1][r]-ims[i][r]).mean() for i in range(s*24,min(s*24+24,len(ims)-1))])
        out.append("%s %.2f"%(k,d))
    print("second",s+1," ".join(out))
# cloud drift: brute-force horizontal shift of the high-passed sky band (rows 0-50 of 320x180) over 1 s and over 9 s
hp=lambda x: x[0:50]-cv2.GaussianBlur(x[0:50],(0,0),3)
def shift(a,b,R=30):
    A,B=hp(a),hp(b); e=[(np.mean((A[:,R:-R]-B[:,R+s:320-R+s])**2),s) for s in range(-R,R+1)]; return min(e)[1]
for a in (0,96,192):
    if a+24<len(ims): print("sky shift over 1 s from frame %d: %+d px (of 320) -> %+d px at 1280"%(a+1,shift(ims[a],ims[a+24]),4*shift(ims[a],ims[a+24])))
if len(ims)>=217: print("sky shift frame 1 -> 217 (9 s): %+d px (of 320)"%shift(ims[0],ims[216]))
sel=np.linspace(0,len(fs)-1,12).astype(int)
th=[cv2.resize(cv2.imread(fs[i]),(320,180)) for i in sel]
for t,i in zip(th,sel): cv2.putText(t,"%d"%(i+1),(5,15),0,0.45,(255,255,255),1)
sheet=np.vstack([np.hstack(th[r*4:r*4+4]) for r in range(3)])
cv2.imwrite(sys.argv[1] if len(sys.argv)>1 else "sheet.jpg",sheet,[cv2.IMWRITE_JPEG_QUALITY,70])
