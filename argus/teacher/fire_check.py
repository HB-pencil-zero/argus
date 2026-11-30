"""Measured fire check from the delivered frames (Claude C24 11-29).

Why: the campfire key event is the fire itself, and the LLM teacher judges it from a few stills. C22's campfire r0 had a
small, translucent flame low in the frame, logs that glowed white, and a dense uniform "glitter" of embers; C11's had one
heart-shaped overexposed blob for the whole shot. Those are measurable in the frames, so they are measured here and put in
front of the teacher (diagnosis) and the gate (pair judge), like teacher/fall_check.py does for gravity.

Per frame (every 2nd frame of the video, 1280x720 reference):
  flame mask   = bright warm pixels (R >= 170, R >= G >= B, R - B >= 60) or white-hot (min channel >= 235) that touch a
                 warm region; the flame = connected components with area >= 0.02% of the frame
  height       = vertical extent of the flame components / frame height (the flame as the hero of the shot)
  area         = flame pixels / frame pixels
  clipped      = share of flame pixels with red >= 250 (reported only; did not separate blob from good fire on the cases)
  tongues      = number of separate flame peaks along the top contour (local maxima >= 4% of frame height apart)
  change       = 1 - IoU of the flame mask between frames 2 apart (real flames change shape every frame)
  embers       = small (1-40 px at 720p) bright warm components above the flame's top
Reference values come from the case videos (see C24_REPORT.md): original campfire best vs C11 / C22 fresh runs.
"""
import json
import os
import subprocess
import tempfile

import numpy as np

try:
    import cv2
except Exception:  # pragma: no cover
    cv2 = None


def _frames(video, step=2, max_frames=240):
    cap = cv2.VideoCapture(video)
    i = 0
    while i < max_frames:
        ok, im = cap.read()
        if not ok:
            break
        if i % step == 0:
            if im.shape[1] != 1280:
                im = cv2.resize(im, (1280, int(im.shape[0] * 1280 / im.shape[1])), interpolation=cv2.INTER_AREA)
            yield i + 1, im
        i += 1


def measure_frame(im):
    b, g, r = [im[:, :, k].astype(np.int16) for k in range(3)]
    H, W = r.shape
    warm = (r >= 170) & (r >= g) & (g >= b) & ((r - b) >= 60)
    hot = (np.minimum(np.minimum(r, g), b) >= 235)
    mask = (warm | hot).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    min_area = 0.0002 * H * W
    big = [k for k in range(1, n) if st[k, cv2.CC_STAT_AREA] >= min_area]
    flame = np.isin(lab, big) if big else np.zeros_like(mask, bool)
    fa = int(flame.sum())
    out = {"area": fa / float(H * W), "height": 0.0, "clipped": 0.0, "tongues": 0, "embers": 0, "top": None}
    if fa == 0:
        return out, flame
    ys = np.where(flame.any(1))[0]
    out["height"] = float(ys[-1] - ys[0] + 1) / H
    out["top"] = int(ys[0])
    out["clipped"] = float((r[flame] >= 250).sum()) / fa        # reported only: AgX keeps flame cores orange, never white
    # tongues: peaks of the flame's top contour across its columns
    cols = np.where(flame.any(0))[0]
    top = np.array([np.argmax(flame[:, c]) for c in cols], float)
    if len(top) >= 5:
        sm = np.convolve(np.pad(top, 3, mode="edge"), np.ones(7) / 7.0, mode="valid")
        prom = 0.04 * H
        peaks = 0
        for k in range(1, len(sm) - 1):
            if sm[k] <= sm[k - 1] and sm[k] < sm[k + 1]:
                lo = sm[max(0, k - 40):k + 41].max()          # deepest neighbouring valley within +-40 px
                if lo - sm[k] >= prom:
                    peaks += 1
        out["tongues"] = int(max(1, peaks))
    # embers: small bright warm specks above the flame top
    y_top = ys[0]
    small = [k for k in range(1, n) if 1 <= st[k, cv2.CC_STAT_AREA] <= 40 and st[k, cv2.CC_STAT_TOP] < y_top]
    out["embers"] = len(small)
    return out, flame


def fire_check(video, step=2):
    if cv2 is None or not video or not os.path.exists(video):
        return {"skipped": True, "summary": "no video"}
    per, prev, change = [], {}, []
    for f, im in _frames(video, step=step):
        m, flame = measure_frame(im)
        m["frame"] = f
        per.append(m)
        pf = prev.get("mask")
        if pf is not None:
            u = (pf | flame).sum()
            change.append(1.0 - (pf & flame).sum() / float(u) if u else 0.0)
        prev["mask"] = flame
    if not per:
        return {"skipped": True, "summary": "no frames"}
    lit = [p for p in per if p["area"] > 0]
    if len(lit) < 0.5 * len(per):
        return {"skipped": True, "summary": f"no fire found in {len(per) - len(lit)}/{len(per)} sampled frames", "frames": len(per)}
    med = lambda k: float(np.median([p[k] for p in lit]))
    res = {"frames": len(per), "height": round(med("height"), 3), "area": round(med("area"), 4),
           "clipped": round(med("clipped"), 2), "tongues": round(med("tongues"), 1),
           "change": round(float(np.median(change)) if change else 0.0, 3),
           "embers": round(med("embers"), 1), "embers_p90": int(np.percentile([p["embers"] for p in lit], 90))}
    res["defects"] = defects(res)
    res["flag"] = bool(res["defects"])
    res["summary"] = (f"flame height {res['height']:.0%} of frame, area {res['area']:.2%}, {res['tongues']} tongues, "
                      f"shape change/2fr {res['change']:.0%}, clipped core {res['clipped']:.0%}, embers {res['embers']:.0f}/frame "
                      f"(p90 {res['embers_p90']})" + (" -> " + "; ".join(d[1] for d in res["defects"]) if res["defects"] else " -> ok"))
    return res


# Thresholds: calibrated on the case videos (C24_REPORT.md, fire_check table); each one is a visible defect there.
# Calibration (n=3, each checked by eye on the full video): original best height 0.32 / embers 21 / change 0.30 / 11 tongues
# (good); C11 fresh change 0.08 (the heart-shaped blob that hardly moves); C22 r0 height 0.18 (small fire low in frame),
# embers 64 (glitter). Small sample: these flag only what was visibly wrong there; the LLM still judges everything else.
LIMITS = {"height_min": 0.20, "embers_max": 45, "change_min": 0.12, "tongues_min": 2}


def defects(m):
    d = []
    if m["height"] < LIMITS["height_min"]:
        d.append(("small", f"fire too small to carry the shot: flames span only {m['height']:.0%} of the frame height "
                           f"(a campfire that is the subject of the shot: >= 20%)"))
    if m["embers"] > LIMITS["embers_max"]:
        d.append(("glitter", f"ember glitter: {m['embers']:.0f} sparks visible above the fire in a typical frame; a real "
                             f"campfire sheds a few sparks at a time in bursts, most die within ~1 m"))
    if m["change"] < LIMITS["change_min"]:
        d.append(("static", f"flame shape nearly static: only {m['change']:.0%} of the flame area changes between frames "
                            f"2 apart (real flames change shape every frame)"))
    if m["tongues"] < LIMITS["tongues_min"]:
        d.append(("lump", f"one rounded flame lump ({m['tongues']} tongue on median): no separated licking tongues"))
    return d


def compare(a, b):
    """Per measured fire defect of the base: 'reduced' / 'worse' / 'kept' for the candidate."""
    out = {}
    if not a or a.get("skipped") or not b or b.get("skipped"):
        return out
    for kind, _ in a.get("defects", []):
        key, better_up = {"small": ("height", True), "glitter": ("embers", False), "static": ("change", True), "lump": ("tongues", True)}[kind]
        va, vb = a[key], b[key]
        if better_up:
            st = "reduced" if vb >= va * 1.25 and vb > va else ("worse" if vb < va * 0.85 else "kept")
        else:
            st = "reduced" if vb <= va * 0.75 else ("worse" if vb > va * 1.15 else "kept")
        if kind not in [k for k, _ in b.get("defects", [])]:
            st = "gone"
        out[kind] = st
    return out


if __name__ == "__main__":
    import sys
    for v in sys.argv[1:]:
        r = fire_check(v)
        print(os.path.basename(os.path.dirname(os.path.dirname(v))) or v, "|", r.get("summary"))
