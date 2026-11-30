#!/usr/bin/env python3
"""
Argus v5 Universal Look-Dev Self-Inspection Tool (Stateless, Zero-Task-Hardcoding).
Students run this on `out/preview/` or `out/frames/` during Look-Dev and pre-delivery checks
to generate high-res 2x2 keyframe grids + 1:1 crop strips and objective photography telemetry.
"""
import argparse, glob, json, os, re, sys
import cv2
import numpy as np


def list_frames(folder):
    if not os.path.isdir(folder):
        return []
    files = sorted(os.listdir(folder))
    paths = [os.path.join(folder, f) for f in files if re.match(r".*\.(png|jpg|jpeg)$", f, re.I)]
    return [p for p in paths if cv2.imread(p) is not None]


def pill(im, text):
    out = im.copy()
    (wt, ht), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)
    cv2.rectangle(out, (8, 8), (18 + wt, 18 + ht), (15, 15, 15), -1)
    cv2.putText(out, text, (13, 13 + ht), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (245, 245, 245), 1, cv2.LINE_AA)
    return out


def analyze(frames_dir, out_dir, fps=24.0):
    fs = list_frames(frames_dir)
    if not fs:
        print(json.dumps({"error": f"No valid images found in {frames_dir}"}))
        return 1
    os.makedirs(out_dir, exist_ok=True)
    n = len(fs)
    pick = sorted(set([0, int(round(0.33 * (n - 1))), int(round(0.66 * (n - 1))), n - 1]))
    while len(pick) < 4:
        pick.append(pick[-1])
    pick = pick[:4]

    im0 = cv2.imread(fs[0])
    H, W = im0.shape[:2]
    tw = 640
    th = int(round(tw * H / float(W)))

    tiles = []
    for idx in pick:
        im = cv2.imread(fs[idx])
        rs = cv2.resize(im, (tw, th), interpolation=cv2.INTER_AREA)
        lbl = f"{os.path.basename(fs[idx])} (#{idx+1}/{n}, {idx/fps:.1f}s)"
        rs = pill(rs, lbl)
        cv2.rectangle(rs, (0, 0), (tw - 1, th - 1), (35, 35, 35), 1)
        tiles.append(rs)
    grid = np.vstack([np.hstack(tiles[:2]), np.hstack(tiles[2:4])])
    grid_path = os.path.join(out_dir, "lookdev_4k_grid.jpg")
    cv2.imwrite(grid_path, grid, [cv2.IMWRITE_JPEG_QUALITY, 90])

    # 1:1 crop centered on highest temporal activity (or frame center if single/few frames)
    if n >= 3:
        sample_idx = [int(round(k * (n - 1) / min(n - 1, 15))) for k in range(min(n, 16))]
        small = np.stack([cv2.resize(cv2.imread(fs[i], 0), (96, 96)).astype(np.float32) for i in sample_idx], 0)
        std_map = small.std(axis=0)
        py, px = np.mgrid[0:96, 0:96]
        act = cv2.blur(std_map * np.exp(-(((px - 48.0) / 34.0) ** 2 + ((py - 48.0) / 34.0) ** 2)), (19, 19))
        _, _, _, max_loc = cv2.minMaxLoc(act)
        cx, cy = int(max_loc[0] * W / 96.0), int(max_loc[1] * H / 96.0)
    else:
        cx, cy = W // 2, H // 2
    side = min(int(0.45 * min(H, W)), H, W)
    x0 = int(np.clip(cx - side // 2, 0, W - side))
    y0 = int(np.clip(cy - side // 2, 0, H - side))
    crops = []
    for idx in pick:
        im = cv2.imread(fs[idx])
        c = cv2.resize(im[y0:y0 + side, x0:x0 + side], (320, 320), interpolation=cv2.INTER_AREA)
        c = pill(c, os.path.basename(fs[idx]))
        crops.append(c)
    crop_path = os.path.join(out_dir, "lookdev_crop_1to1.jpg")
    cv2.imwrite(crop_path, np.hstack(crops), [cv2.IMWRITE_JPEG_QUALITY, 90])

    # Objective photography telemetry
    step = max(1, n // 32)
    luma_m, luma_s, lap_v, sat_m, hi_clip, lo_crush, diffs = [], [], [], [], [], [], []
    prev = None
    for i in range(0, n, step):
        im = cv2.imread(fs[i])
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32)
        hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV).astype(np.float32)
        roi = g[int(0.12 * H):int(0.88 * H), int(0.12 * W):int(0.88 * W)]
        luma_m.append(float(roi.mean()))
        luma_s.append(float(roi.std()))
        lap_v.append(float(cv2.Laplacian(roi, cv2.CV_32F).var()))
        sat_m.append(float(hsv[:, :, 1].mean()))
        hi_clip.append(float((g >= 250).mean() * 100.0))
        lo_crush.append(float((g <= 6).mean() * 100.0))
        if prev is not None:
            diffs.append(float(np.abs(roi - prev).mean()))
        prev = roi

    warnings = []
    if max(hi_clip) > 3.5:
        warnings.append(f"HIGHLIGHT_BLOWN({max(hi_clip):.2f}%>=250): separate specular/glint or lower exposure/sun strength")
    if max(lo_crush) > 45.0:
        warnings.append(f"SHADOW_CRUSH({max(lo_crush):.1f}%<=6): add subtle fill/environment/atmosphere bounce")
    if min(luma_s) < 18.0:
        warnings.append(f"FLAT_CONTRAST(std={min(luma_s):.1f}): use AgX Medium High Contrast and stronger key/fill separation")
    if float(np.mean(lap_v)) < 45.0:
        warnings.append(f"LOW_SHARPNESS(lap={np.mean(lap_v):.1f}): increase texture micro-detail, Cycles samples, or check focus distance")
    if n >= 20 and diffs:
        q = np.array_split(np.array(diffs), 4)
        qm = [round(float(x.mean()), 3) if len(x) else 0.0 for x in q]
        if qm[-1] < 0.25:
            warnings.append(f"STATIC_TAIL(q4_diff={qm[-1]}): check late-timeline physical motion continuity")
    else:
        qm = []

    report = {
        "frames_dir": frames_dir,
        "frame_count": n,
        "resolution": f"{W}x{H}",
        "grid_image": grid_path,
        "crop_image": crop_path,
        "mean_luma": round(float(np.mean(luma_m)), 1),
        "contrast_std": round(float(np.mean(luma_s)), 1),
        "hsv_saturation_mean": round(float(np.mean(sat_m)), 1),
        "laplacian_sharpness": round(float(np.mean(lap_v)), 1),
        "max_highlight_clip_pct": round(float(max(hi_clip)), 2),
        "max_shadow_crush_pct": round(float(max(lo_crush)), 2),
        "quartile_motion": qm,
        "warnings": warnings,
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("frames_dir", nargs="?", default="out/frames")
    ap.add_argument("--out", default="out/preview")
    ap.add_argument("--fps", type=float, default=24.0)
    args = ap.parse_args()
    sys.exit(analyze(args.frames_dir, args.out, args.fps))
