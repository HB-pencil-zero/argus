import cv2, numpy as np, glob
fs = sorted(glob.glob('out/frames/*.png')); print('frames', len(fs))
prev = None; diffs = []; means = []
for f in fs:
    im = cv2.imread(f, cv2.IMREAD_GRAYSCALE).astype(np.float32); means.append(im.mean())
    if prev is not None: diffs.append(np.abs(im - prev).mean())
    prev = im
d = np.array(diffs); print('mean lum min/max %.1f %.1f' % (min(means), max(means)))
print('frame diff mean %.2f max %.2f at %d' % (d.mean(), d.max(), d.argmax() + 2))
t = np.load('out/cache/flakes.npy', mmap_mode='r'); print('flakes kept', t.shape)
v = np.linalg.norm(np.diff(t[:, ::50], axis=0), axis=2) * 24
moving = v[:, v[-1] > 0.05] if (v[-1] > 0.05).any() else v
print('speed of sample flakes (m/s): median %.2f p95 %.2f; stopped at end %.2f' % (np.median(v), np.percentile(v, 95), (v[-1] < 1e-4).mean()))
