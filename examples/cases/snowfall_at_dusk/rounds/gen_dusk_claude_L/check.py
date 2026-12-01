"""Checks on the rendered frames + simulation cache (run with __ARGUS_PYTHON__)."""
import cv2, numpy as np, glob, os, sys, pickle
ROOT = "__ROUND_DIR__"
TMP = os.environ.get("TMPDIR", "/tmp"); CACHE = TMP + "/cache"
fr = lambda f: cv2.imread(ROOT + "/out/frames/%04d.png" % f)
frames = sorted(glob.glob(ROOT + "/out/frames/[0-9][0-9][0-9][0-9].png"))
print("frames on disk", len(frames))
# 1) white fraction of the bottom 38 % per second
print("white fraction (bottom 38%, V>200 & S<40) per second:")
wf = []
for s in range(0, 11):
    f = max(1, min(240, s * 24))
    im = fr(f)
    if im is None: continue
    h = im.shape[0]; hsv = cv2.cvtColor(im[int(h * 0.62):], cv2.COLOR_BGR2HSV)
    w = ((hsv[..., 2] > 200) & (hsv[..., 1] < 40)).mean()
    wl = ((hsv[..., 2] > 140) & (hsv[..., 1] < 50)).mean()
    wf.append((s, round(float(w), 3), round(float(wl), 3)))
print("  (s, V>200, V>140 [dusk-adjusted])", wf)
# 2) flake blobs: frame minus a temporal median of neighbouring frames (static scene removed), upper 55 %
print("flake blobs (upper 55%, >25 grey levels above temporal median of f-6..f+6):")
for s in (2, 5, 8):
    f = s * 24
    st = [cv2.cvtColor(fr(g), cv2.COLOR_BGR2GRAY).astype(np.int16) for g in range(f - 6, f + 7, 2) if fr(g) is not None]
    if len(st) < 3: continue
    med = np.median(np.stack(st), 0)
    g0 = cv2.cvtColor(fr(f), cv2.COLOR_BGR2GRAY).astype(np.int16)
    h = g0.shape[0]
    m = ((g0 - med)[: int(h * 0.55)] > 25).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    areas = stats[1:, cv2.CC_STAT_AREA]
    print("  t=%ds blobs %d, >9px %d" % (s, len(areas), int((areas > 9).sum())))
# 3) per-second motion (mean abs diff, grey 240 px)
md = []
for s in range(10):
    a = []
    for f in range(s * 24 + 1, s * 24 + 24):
        A, B = fr(f), fr(f + 1)
        if A is None or B is None: continue
        A = cv2.resize(cv2.cvtColor(A, cv2.COLOR_BGR2GRAY), (427, 240)).astype(float); B = cv2.resize(cv2.cvtColor(B, cv2.COLOR_BGR2GRAY), (427, 240)).astype(float)
        a.append(np.abs(A - B).mean())
    md.append(round(float(np.mean(a)), 2) if a else None)
print("mean abs frame diff per second", md)
# 4) settled snow from the deposit: monotonic growth + where it went
d = np.load(CACHE + "/deposit.npz")
e1, e2, vs = d["e1"], d["e2"], float(d["vscale"])
tot = [float(e1[e1[:, 0] <= f, 2].sum() * vs) for f in range(24, 241, 24)]
print("ground deposited volume (m3) per second:", [round(x, 3) for x in tot], "monotonic:", all(np.diff(tot) >= 0))
with open(CACHE + "/grids.pkl", "rb") as fh: grids = pickle.load(fh)
for gi, g in enumerate(grids):
    m = e2[:, 1] == gi
    print("  object %-22s landings(weighted) %.1f  -> volume %.5f m3" % (g["name"], e2[m, 3].sum(), e2[m, 3].sum() * vs))
# 5) shelter: final ground depth in the open vs under fir canopies vs under the bench seat
sys.argv = ["x", "lib"]
g = {"__name__": "lib"}
exec(open(ROOT + "/make_scene.py").read(), g)
GX, GY = g["GX"], g["GY"]
with open(CACHE + "/world.pkl", "rb") as fh: _, tl, prof = pickle.load(fh)
ax = np.gradient(GX); ay = np.gradient(GY); area = (ay[:, None] * ax[None, :]).ravel()
XX, YY = np.meshgrid(GX, GY); XX = XX.ravel(); YY = YY.ravel()
for sec in (3, 6, 10):
    m = e1[:, 0] <= sec * 24
    dep = np.bincount(e1[m, 1].astype(np.int64), e1[m, 2].astype(np.float64), minlength=len(XX)) * vs / area
    near = (np.abs(XX) < 12) & (YY > -9) & (YY < 15)
    dtree = np.min([np.hypot(XX - t[0], YY - t[1]) for t in tl if abs(t[0]) < 14 and -10 < t[1] < 17], 0)
    under = near & (dtree < 0.8); openm = near & (dtree > 3.0) & ~((np.abs(XX) < 0.6) & (np.abs(YY) < 0.3))
    bench = (np.abs(XX) < 0.45) & (np.abs(YY) < 0.15)
    print("t=%2ds ground depth mm: open %.1f | under canopy (<0.8 m from trunk) %.1f | under bench seat %.1f" % (
        sec, dep[openm].mean() * 1000, dep[under].mean() * 1000, dep[bench].mean() * 1000))
