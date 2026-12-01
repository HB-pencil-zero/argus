import cv2, numpy as np, sys
# usage: sheet.py out.jpg width img1 img2 ...
out, w = sys.argv[1], int(sys.argv[2]); ims = [cv2.imread(p) for p in sys.argv[3:]]
ims = [cv2.resize(i, (w // 2 if len(ims) > 1 else w, int(i.shape[0] * (w // 2 if len(ims) > 1 else w) / i.shape[1]))) for i in ims]
if len(ims) > 1:
    if len(ims) % 2: ims.append(np.zeros_like(ims[0]))
    rows = [np.hstack(ims[i:i + 2]) for i in range(0, len(ims), 2)]; im = np.vstack(rows)
else: im = ims[0]
q = 80
while True:
    cv2.imwrite(out, im, [cv2.IMWRITE_JPEG_QUALITY, q])
    import os
    if os.path.getsize(out) < 150000 or q < 30: break
    q -= 10
