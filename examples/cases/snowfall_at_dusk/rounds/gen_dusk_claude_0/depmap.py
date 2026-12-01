# top-down map of where the deposition-run flakes came to rest in the set area (ground hits), from out/cache
import numpy as np, cv2
d = np.load('out/cache/deposit_fine.npz'); x0, x1, y0, y1, h = -7, 7, -6, 11, 0.05
g = d['kind'] == 0; p = d['pt'][g]
nx, ny = int((x1 - x0) / h), int((y1 - y0) / h)
i = np.clip(((p[:, 0] - x0) / h).astype(int), 0, nx - 1); j = np.clip(((p[:, 1] - y0) / h).astype(int), 0, ny - 1)
c = np.zeros((ny, nx)); np.add.at(c, (j, i), 1); c = cv2.GaussianBlur(c, (0, 0), 1.0)
im = np.clip(c / np.percentile(c, 99) * 255, 0, 255).astype(np.uint8)[::-1]
im = cv2.applyColorMap(im, cv2.COLORMAP_BONE)
cv2.putText(im, 'ground deposit (top view, +y up)', (5, 15), 0, 0.4, (0, 0, 255), 1)
cv2.imwrite('depmap.jpg', im, [cv2.IMWRITE_JPEG_QUALITY, 75])
k = d['kind']; print('fine run: ground', (k == 0).mean(), 'objects/trees', (k == 1).mean(), 'lost', (k == 2).mean())
