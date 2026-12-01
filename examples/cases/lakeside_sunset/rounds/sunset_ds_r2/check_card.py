"""Card check: water glint motion + std, and grass/tree silhouette shift."""
import cv2, numpy as np, os, sys
d = sys.argv[1] if len(sys.argv) > 1 else 'out/frames'
g = lambda i: cv2.imread(os.path.join(d, '%04d.png' % i), cv2.IMREAD_GRAYSCALE)
H, W = 720, 1280
band = (slice(410, 545), slice(int(W * 0.25), int(W * 0.75)))
a, b = g(40), g(48)
madv = np.abs(a[band].astype(np.float32) - b[band].astype(np.float32)).mean()
print('water-band MAD f40->f48     : %.2f   (need >= 8.0)' % madv)
gg = g(120)[band].astype(np.float32)
print('water-band gray std         : %.2f   (need >= 28) mean %.1f' % (gg.std(), gg.mean()))
print('water-band temporal std 1 s : %.2f' % np.stack([g(f).astype(np.float32)[band] for f in range(40, 65)]).std(0).mean())

def shifts(name, sl, thr):
    m0 = (g(1)[sl] < thr).astype(np.float32)
    out = []
    for f in (25, 49, 73):
        m1 = (g(f)[sl] < thr).astype(np.float32)
        # centroid shift + IoU of silhouettes
        ys0, xs0 = np.nonzero(m0); ys1, xs1 = np.nonzero(m1)
        if len(xs0) == 0 or len(xs1) == 0:
            out.append((f, float('nan'), float('nan'))); continue
        dx = abs(xs1.mean() - xs0.mean()); dy = abs(ys1.mean() - ys0.mean())
        inter = (m0 * m1).sum(); union = np.clip(m0 + m1, 0, 1).sum()
        out.append((f, np.hypot(dx, dy), inter / max(union, 1)))
    print('%-6s silhouette shift/IoU vs f1: ' % name +
          ' | '.join('f%d d=%.2fpx IoU=%.3f' % o for o in out))

shifts('grass', (slice(545, 720), slice(0, W)), 60)
shifts('tree', (slice(140, 540), slice(40, 520)), 60)
# per-region consecutive frame motion, 240x135 downsample
sm = [cv2.resize(g(i), (240, 135), interpolation=cv2.INTER_AREA).astype(np.float32) for i in range(1, 241)]
for nm, (y0, hh) in {'sky': (0.0, 0.45), 'water': (0.50, 0.40), 'grass': (0.80, 0.20)}.items():
    v = [np.abs(sm[i + 1][int(135 * y0):int(135 * (y0 + hh))] - sm[i][int(135 * y0):int(135 * (y0 + hh))]).mean() for i in range(239)]
    print('region %-5s motion mean %.2f min %.2f max %.2f' % (nm, np.mean(v), np.min(v), np.max(v)))
im = cv2.imread(os.path.join(d, '0120.png')).astype(np.float32)
print('water mean RGB', im[430:545, 320:960].mean((0, 1))[::-1].round(1), 'V>220 frac %.3f' % (im[430:545, 320:960].max(2) > 220).mean())
