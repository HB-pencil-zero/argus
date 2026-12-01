"""Measure the rendered clip: per-second motion, region motion, sky/water colour stats."""
import cv2, numpy as np, os, sys, glob

ROOT = os.path.dirname(os.path.abspath(__file__))
D1 = os.path.join(ROOT, 'out', 'frames')
D2 = os.path.join(ROOT, 'out', 'frames_fast')

def frame_path(i):
    p1 = os.path.join(D1, '%04d.png' % i)
    if os.path.exists(p1): return p1
    p2 = os.path.join(D2, '%04d.png' % i)
    if os.path.exists(p2): return p2
    return None

paths = [frame_path(i) for i in range(1, 241)]
missing = [i+1 for i,p in enumerate(paths) if p is None]
print('frames found', 240-len(missing), 'missing', missing[:10], '...' if len(missing)>10 else '')

small = []
for p in paths:
    if p is None:
        small.append(None); continue
    im = cv2.imread(p, cv2.IMREAD_GRAYSCALE)
    small.append(cv2.resize(im, (240, 135), interpolation=cv2.INTER_AREA).astype(np.float32))

# per-second mean absolute frame-to-frame difference (whole frame, 240x135)
print('per-second MAD:')
vals=[]
for s in range(10):
    ds=[]
    for i in range(s*24, s*24+24):
        if i+1 < 240 and small[i] is not None and small[i+1] is not None:
            ds.append(np.abs(small[i+1]-small[i]).mean())
    v=np.mean(ds) if ds else float('nan'); vals.append(v)
    print('  sec %d: %.3f' % (s+1, v))
print('mean', np.mean(vals))

# region motion
regions = {'sky': (0, 0.45), 'water': (0.50, 0.40), 'grass': (0.80, 0.20)}
for name,(y0,h) in regions.items():
    ds=[]
    for i in range(0,239):
        if small[i] is None or small[i+1] is None: continue
        a=small[i][int(135*y0):int(135*(y0+h)), :]
        b=small[i+1][int(135*y0):int(135*(y0+h)), :]
        ds.append(np.abs(b-a).mean())
    print('region %s motion mean %.3f min %.3f max %.3f' % (name, np.mean(ds), np.min(ds), np.max(ds)))

# colours on frame 120 (or nearest)
idx = 119
while idx < 240 and paths[idx] is None: idx += 1
im = cv2.imread(paths[idx]); rgb = cv2.cvtColor(im, cv2.COLOR_BGR2RGB).astype(np.float32)
H,W,_ = rgb.shape
sky = rgb[0:int(H*0.40)]
print('sky mean RGB', sky.reshape(-1,3).mean(0).round(1))
wat = rgb[int(H*0.56):int(H*0.78)]
print('water mean RGB', wat.reshape(-1,3).mean(0).round(1))
v = wat.max(2)
print('water V>220 frac %.3f' % (v>220).mean())
print('blown minRGB>245 frac %.5f' % ((rgb.min(2)>245).mean()))
print('foreground mean V', cv2.cvtColor(im[int(H*0.82):], cv2.COLOR_BGR2GRAY).mean().round(1))

# cloud drift: phase correlation of the sky between frames
a = cv2.imread(paths[0], cv2.IMREAD_GRAYSCALE).astype(np.float32)
b = cv2.imread(paths[239], cv2.IMREAD_GRAYSCALE).astype(np.float32)
band=(slice(int(H*0.02),int(H*0.42)), slice(0,W))
(a1,b1)=a[band], b[band]
(shift, resp) = cv2.phaseCorrelate(a1, b1)
print('sky phase shift frame1->240 (x,y)=', tuple(round(s,1) for s in shift), 'response %.3f'%resp)
# water motion between consecutive frames: temporal std of a mid water row band
