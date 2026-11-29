"""Measured free-fall check (Claude C22 11-29).

Why: in the C22 vase run the LLM key-event judge said "hover reduced" (both orders) for a card whose vase actually held
at pedestal-top height LONGER (f53-101) before dropping; still images cannot show a deceleration reliably. The cause
was in the code: a piecewise retime slowed simulation time ~4x while the vase was still in the air. This module reads
the delivered scene.blend in Blender, samples the world-space height of the moving objects at EVERY frame and checks
that a falling object keeps accelerating until contact (constant slow motion keeps that shape; any speed loss in the
air does not). Deterministic, cheap (keyframed / cached motion), and generic for drops / topples / thrown objects.

fall_check(round_dir) -> {"falls": [...], "flag": bool, "summary": str}
  each fall: object, start/contact frame, drop_m, accel_ratio = mean descent speed in the last third / first third
  (free fall from rest ~5, constant glide 1, mid-air deceleration < 1), mid_air_slowdown = largest relative speed
  drop before contact. flag = accel_ratio < 2 or mid_air_slowdown > 0.35.
"""
import glob
import json
import os
import subprocess
import tempfile

import numpy as np

PROBE = r'''
import bpy, json, sys
from mathutils import Vector
out = sys.argv[sys.argv.index("--") + 1]
sc = bpy.context.scene
f0, f1 = sc.frame_start, sc.frame_end
cands = [o for o in sc.objects if o.type == "MESH"
         and (o.animation_data or o.rigid_body or (o.parent is not None and o.parent.animation_data))]
def center(o):
    m = o.matrix_world
    return sum(((m @ Vector(c)).z for c in o.bound_box)) / 8.0
res = {o.name: {"z": [], "vis": [], "vol": max(1e-9, o.dimensions.x * o.dimensions.y * o.dimensions.z)} for o in cands}
# ONE sequential pass: un-baked rigid-body caches only evaluate when frames are stepped in order
for f in range(f0, f1 + 1):
    sc.frame_set(f)
    for o in cands:
        r = res[o.name]
        r["z"].append(round(center(o), 5))
        r["vis"].append(0 if o.hide_render else 1)
res = {k: v for k, v in res.items() if max(v["z"]) - min(v["z"]) >= 0.2}
json.dump({"frame_start": f0, "frame_end": f1, "objects": res}, open(out, "w"))
'''


def _find_blend(round_dir):
    bl = [b for b in glob.glob(os.path.join(round_dir, "out", "*.blend")) if os.path.getsize(b) > 1024]
    if not bl:
        return None
    named = [b for b in bl if os.path.basename(b) == "scene.blend"]
    return named[0] if named else sorted(bl, key=os.path.getsize, reverse=True)[0]


def analyse_series(z, vis=None, min_drop=0.25, min_frames=6):
    """One descent per object: from the last frame at the top to first contact. Returns dict or None."""
    z = np.asarray(z, float)
    if vis is not None and len(vis) == len(z) and sum(vis) >= min_frames:
        idx = np.where(np.asarray(vis) > 0)[0]
        if idx[-1] - idx[0] + 1 == len(idx):          # contiguous visible span only
            z = z.copy()
            z[:idx[0]] = z[idx[0]]
            z[idx[-1] + 1:] = z[idx[-1]]
    if len(z) < min_frames + 2:
        return None
    i_min = int(np.argmin(z))
    if i_min < min_frames:
        return None
    i_top = int(np.argmax(z[:i_min + 1]))
    drop = float(z[i_top] - z[i_min])
    if drop < min_drop:
        return None
    # contact = first frame within 15% of the drop above the final level (impact), so debris that keeps
    # sliding / settling after the impact is not counted as "falling slowly"
    contact = i_top + int(np.argmax(z[i_top:i_min + 1] <= z[i_min] + 0.15 * drop))
    start = i_top
    for k in range(i_top, contact):
        if z[k] < z[i_top] - 0.03 * drop:
            break
        start = k
    if contact - start < min_frames:
        return None
    v = -np.diff(z[start:contact + 1])                    # descent speed per frame (m/frame)
    n = len(v)
    t = max(1, n // 3)
    v1, v3 = float(np.mean(v[:t])), float(np.mean(v[-t:]))
    ratio = v3 / max(v1, 1e-4) if v1 > 1e-4 else 99.0
    run_max, slow, slow_at = 0.0, 0.0, None
    zz = z[start:contact + 1]
    # 5-frame moving average: a single-frame blip (proxy -> shard visibility swap, edge clip) must not count
    v = np.convolve(np.pad(v, 2, mode="edge"), np.ones(5) / 5.0, mode="valid")
    for k in range(n - 2):
        run_max = max(run_max, v[k])
        if zz[k] > z[start] - 0.15 * drop:                # still tipping / leaving the support: not free flight yet
            continue
        if zz[k] < z[i_min] + 0.10 * drop:
            break
        s = (run_max - v[k]) / run_max if run_max > 1e-6 else 0.0
        if s <= slow:
            continue
        # Mid-air deceleration (time slowed while airborne) vs first contact: after a retime slowdown the body
        # KEEPS ACCELERATING (still in free fall, on a slower clock); after a touch-down the speed stays flat or
        # drops. C22 data: retime vase 38 -> 12 -> 15.4 mm/frame over 20 frames; original 38 -> 21 -> 21 -> 18 (impact).
        after = v[k + 4:k + 12]
        if len(after) >= 4 and float(np.mean(after)) > 1.08 * v[k]:
            slow, slow_at = s, k
    return {"start": start + 1, "contact": contact + 1, "frames": int(contact - start), "drop_m": round(drop, 3),
            "accel_ratio": round(ratio, 2), "mid_air_slowdown": round(float(slow), 2),
            "slowdown_frame": (start + 1 + slow_at) if slow_at is not None else None,
            "flag": bool(ratio < 2.0 or slow > 0.35)}


def fall_check(round_dir, blender=None, timeout=600):
    blend = _find_blend(round_dir)
    if not blend:
        return {"falls": [], "flag": False, "summary": "no scene.blend", "skipped": True}
    st = os.stat(blend)
    key = f"{os.path.basename(blend)}:{st.st_size}:{int(st.st_mtime)}"
    cache = os.path.join(round_dir, "out", "fall_check.json")
    data = None
    try:
        c = json.load(open(cache))
        if c.get("key") == key and "data" in c:
            data = c["data"]                         # raw per-frame heights cached; the analysis is always re-run
    except Exception:
        pass
    if data is None:
        blender = blender or os.environ.get("ARGUS_BLENDER", "blender")
        tmp = tempfile.mkdtemp(prefix="fallchk_")
        py, out = os.path.join(tmp, "probe.py"), os.path.join(tmp, "out.json")
        open(py, "w").write(PROBE)
        try:
            subprocess.run([blender, "-b", blend, "--factory-startup", "-P", py, "--", out], timeout=timeout,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            data = json.load(open(out))
        except Exception as e:
            return {"falls": [], "flag": False, "summary": f"probe failed: {type(e).__name__}", "skipped": True}
        finally:
            subprocess.run(["rm", "-rf", tmp])
        try:
            json.dump({"key": key, "data": data}, open(cache, "w"))
        except Exception:
            pass
    objs = data.get("objects", {})
    falls = []
    if objs:
        # volume-weighted centroid of the VISIBLE moving objects = the falling body before impact (intact proxy or
        # shards that ride on it), its debris after. Per-shard series are noisy (spin, ejected chips).
        names = list(objs)
        Z = np.array([objs[k]["z"] for k in names], float)
        V = np.array([objs[k]["vis"] for k in names], float) * np.array([objs[k]["vol"] for k in names], float)[:, None]
        wsum = V.sum(0)
        if (wsum > 0).all():
            gz = (Z * V).sum(0) / wsum
            a = analyse_series(gz)
            if a:
                a["object"] = f"centroid of {len(names)} moving objects"
                falls.append(a)
        big = max(names, key=lambda k: objs[k]["vol"])
        a = analyse_series(objs[big]["z"], objs[big]["vis"])
        if a and (not falls or a["drop_m"] > 1.5 * falls[0]["drop_m"]):
            a["object"] = big
            falls.append(a)
    flag = any(a["flag"] for a in falls)
    summ = "; ".join(
        f"{a['object']}: falls {a['drop_m']} m over f{a['start']}-f{a['contact']} ({a['frames']} fr), speed last/first third "
        f"x{a['accel_ratio']} (free fall ~x5), max mid-air speed loss {int(a['mid_air_slowdown'] * 100)}%"
        f"{' at f' + str(a['slowdown_frame']) if a['slowdown_frame'] else ''} -> {'WEIGHTLESS / DECELERATES IN AIR' if a['flag'] else 'ok'}"
        for a in falls) or "no falling object (>= 0.25 m drop) found"
    return {"falls": falls, "flag": flag, "summary": summ}


def worst(fc):
    """Single score for comparison: min over flagged falls of accel_ratio * (1 - slowdown). Higher = more like free fall."""
    fs = (fc or {}).get("falls") or []
    if not fs:
        return None
    return min(a["accel_ratio"] * (1.0 - a["mid_air_slowdown"]) for a in fs)


if __name__ == "__main__":
    import sys
    for rd in sys.argv[1:]:
        r = fall_check(rd)
        print(os.path.basename(rd.rstrip("/")), "| FLAG" if r["flag"] else "| ok", "|", r["summary"], "| score", worst(r))
