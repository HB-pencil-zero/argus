"""Frame selection, contact sheets and scene measurements for both runners."""

import glob
import json
import os
import re
import subprocess

import cv2
import numpy as np

from argus import config


def infer_target_frames(task_text):
    m_rng = re.search(r"\b(\d{1,2})\s*(?:to|-|–|~)\s*(\d{1,2})\s*(?:s|sec|seconds)\b", task_text, re.I)
    if m_rng:
        return max(120, int(m_rng.group(1)) * 24)
    m_fr = re.findall(r"\b(0?\d{3})\.png\b", task_text)
    if m_fr:
        mx = max(int(x) for x in m_fr)
        if 120 <= mx <= 480:
            return mx
    m_sec = re.search(r"\b(\d{1,2})\s*(?:s|sec|seconds)\b", task_text, re.I)
    if m_sec:
        return max(120, int(m_sec.group(1)) * 24)
    return 240


def find_round_video(round_dir):
    out_dir = os.path.join(round_dir, "out")
    for cand in ("video.mp4", "dog.mp4", "cat.mp4", "snow.mp4"):
        p = os.path.join(out_dir, cand)
        if os.path.exists(p) and os.path.getsize(p) > 4096:
            return p
    mp4s = glob.glob(os.path.join(out_dir, "*.mp4"))
    mp4s = [p for p in mp4s if os.path.getsize(p) > 4096]
    return sorted(mp4s, key=os.path.getsize, reverse=True)[0] if mp4s else ""


def load_clean_frames(folder):
    if not os.path.isdir(folder):
        return []
    cand = sorted(os.listdir(folder))
    fs = [os.path.join(folder, f) for f in cand if re.match(r"^\d+\.(png|jpg)$", f)]
    return [p for p in fs if cv2.imread(p) is not None]


def build_sheets(frames_dir, out_sheet, out_detail, out_hero=None, fps=24.0):
    fs = load_clean_frames(frames_dir)
    if not fs:
        return False
    n = len(fs)
    anchors = [int(round(k * (n - 1) / 8.0)) for k in range(9)] if n > 16 else list(range(n))
    small = np.stack([cv2.resize(cv2.imread(p, 0), (96, 96)).astype(np.float32) for p in fs], 0)
    chosen = set(anchors)
    if n > 16:
        min_gap = max(2, n // 36)
        cands = []
        for wi in range(8):
            i0, i1 = anchors[wi], anchors[wi + 1]
            best_i, best_d = None, -1.0
            for i in range(i0 + 1, i1):
                if any(abs(i - c) < min_gap for c in chosen):
                    continue
                alpha = (i - i0) / float(max(1, i1 - i0))
                diff = np.abs(small[i] - ((1 - alpha) * small[i0] + alpha * small[i1]))
                diff[16:80, 16:80] *= 2.0
                dv = float(diff.mean())
                if dv > best_d:
                    best_d, best_i = dv, i
            if best_i is not None:
                cands.append((best_d, best_i))
        cands.sort(reverse=True)
        for _, idx in cands[:7]:
            chosen.add(idx)
        for k in range(16):
            if len(chosen) >= 16:
                break
            chosen.add(int(round((k + 0.5) * (n - 1) / 16.0)))
    idxs = sorted(list(chosen))[:16]
    im0 = cv2.imread(fs[0])
    H, W_im = im0.shape[:2]
    tw = 360
    th = int(round(tw * H / float(W_im)))

    def pill(im, text):
        out = im.copy()
        (w_t, h_t), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.48, 1)
        cv2.rectangle(out, (6, 6), (14 + w_t, 14 + h_t), (20, 20, 20), -1)
        cv2.putText(
            out, text, (10, 10 + h_t), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (240, 240, 240), 1, cv2.LINE_AA
        )
        return out

    # 1. 16-frame storyboard timeline
    tiles = []
    for idx in idxs:
        im = cv2.resize(cv2.imread(fs[idx]), (tw, th), interpolation=cv2.INTER_AREA)
        im = pill(im, f"f{idx + 1:03d} {idx / fps:.1f}s")
        cv2.rectangle(im, (0, 0), (tw - 1, th - 1), (30, 30, 30), 1)
        tiles.append(im)
    while len(tiles) < 16:
        tiles.append(np.zeros_like(tiles[0]))
    cv2.imwrite(
        out_sheet,
        np.vstack([np.hstack(tiles[r * 4 : (r + 1) * 4]) for r in range(4)]),
        [cv2.IMWRITE_JPEG_QUALITY, 86],
    )

    # 2. High-res 2x2 hero keyframes (640px wide per panel = 1280px grid for crisp look-dev inspection!)
    if out_hero:
        h_idxs = [0, int(round(0.33 * (n - 1))), int(round(0.66 * (n - 1))), n - 1]
        hw = 640
        hh = int(round(hw * H / float(W_im)))
        htiles = []
        for idx in h_idxs:
            im = cv2.resize(cv2.imread(fs[idx]), (hw, hh), interpolation=cv2.INTER_AREA)
            im = pill(im, f"HERO f{idx + 1:03d} ({idx / fps:.1f}s)")
            cv2.rectangle(im, (0, 0), (hw - 1, hh - 1), (35, 35, 35), 1)
            htiles.append(im)
        cv2.imwrite(
            out_hero,
            np.vstack([np.hstack(htiles[:2]), np.hstack(htiles[2:4])]),
            [cv2.IMWRITE_JPEG_QUALITY, 90],
        )

    # 3. 6-panel 1:1 close-up strip centered on highest temporal activity
    std_map = small.std(axis=0)
    py, px = np.mgrid[0:96, 0:96]
    act = cv2.blur(std_map * np.exp(-(((px - 48.0) / 34.0) ** 2 + ((py - 48.0) / 34.0) ** 2)), (21, 21))
    _, _, _, max_loc = cv2.minMaxLoc(act)
    cx = int(max_loc[0] * W_im / 96.0)
    cy = int(max_loc[1] * H / 96.0)
    side = min(int(0.50 * min(H, W_im)), H, W_im)
    x0 = int(np.clip(cx - side // 2, 0, W_im - side))
    y0 = int(np.clip(cy - side // 2, 0, H - side))
    panels = []
    for m in [0.02, 0.22, 0.44, 0.66, 0.84, 0.98]:
        fi = int(round(m * (n - 1)))
        im = cv2.imread(fs[fi])
        c = cv2.resize(im[y0 : y0 + side, x0 : x0 + side], (320, 320), interpolation=cv2.INTER_AREA)
        c = pill(c, f"f{fi + 1:03d} {fi / fps:.1f}s")
        panels.append(c)
    cv2.imwrite(out_detail, np.hstack(panels), [cv2.IMWRITE_JPEG_QUALITY, 88])
    return True


def inspect_round_telemetry(round_dir):
    """Universal Cinema Craft & Physics Telemetry v5."""
    fdir = os.path.join(round_dir, "out", "frames")
    fs = load_clean_frames(fdir)
    n = len(fs)
    frame_diffs, brightness, center_std, lap_vars, rgb_means, sat_means, white_clip, black_crush = (
        [],
        [],
        [],
        [],
        [],
        [],
        [],
        [],
    )
    prev = None
    first_jump = 0.0
    if n >= 2:
        g0 = cv2.cvtColor(cv2.imread(fs[0]), cv2.COLOR_BGR2GRAY).astype(np.float32)
        g1 = cv2.cvtColor(cv2.imread(fs[1]), cv2.COLOR_BGR2GRAY).astype(np.float32)
        first_jump = round(float(np.abs(g1 - g0).mean()), 3)
    sample_step = max(1, n // 48) if n > 0 else 1
    for i in range(0, n, sample_step):
        im = cv2.imread(fs[i])
        rgb = im[:, :, ::-1].astype(np.float32)
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32)
        hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV).astype(np.float32)
        h, w = g.shape
        roi = g[int(0.15 * h) : int(0.88 * h), int(0.15 * w) : int(0.85 * w)]
        brightness.append(round(float(roi.mean()), 2))
        center_std.append(round(float(roi.std()), 2))
        lap_vars.append(round(float(cv2.Laplacian(roi, cv2.CV_32F).var()), 1))
        rgb_means.append([round(float(rgb[:, :, c].mean()), 1) for c in range(3)])
        sat_means.append(round(float(hsv[:, :, 1].mean()), 1))
        white_clip.append(round(float((g >= 250).mean() * 100.0), 2))
        black_crush.append(round(float((g <= 6).mean() * 100.0), 2))
        if prev is not None:
            frame_diffs.append(round(float(np.abs(roi - prev).mean()), 3))
        prev = roi

    q_motion = []
    if frame_diffs:
        qs = np.array_split(np.array(frame_diffs), 4)
        q_motion = [round(float(q.mean()), 3) if len(q) else 0.0 for q in qs]
    mean_rgb = (
        [round(float(np.mean([r[c] for r in rgb_means])), 1) for c in range(3)]
        if rgb_means
        else [0.0, 0.0, 0.0]
    )

    round_dir = os.path.abspath(round_dir)
    blend_info = {
        "has_blend": False,
        "render_engine": None,
        "cycles_device": None,
        "cycles_samples": None,
        "use_denoising": None,
        "active_camera_lens_mm": None,
        "view_transform": None,
        "look": None,
        "exposure": None,
        "use_dof": None,
        "fstop": None,
        "use_motion_blur": None,
        "cycles_bounces": {},
        "world_nodes": [],
        "has_volume_shaders": False,
        "mesh_object_count": 0,
        "total_mesh_verts": 0,
        "light_count": 0,
        "fluid_modifiers": [],
        "particle_systems": [],
        "armatures": [],
        "shape_keys": [],
        "dynamic_vert_counts": [],
        "dynamic_z_max": [],
    }
    blends = glob.glob(os.path.join(round_dir, "out", "*.blend"))
    if blends and os.path.getsize(sorted(blends, key=os.path.getsize, reverse=True)[0]) > 1024:
        bpath = sorted(blends, key=os.path.getsize, reverse=True)[0]
        probe_py = f"""
import bpy, json
bpy.ops.wm.open_mainfile(filepath={bpath!r})
sc = bpy.context.scene
cam = sc.camera
vs = sc.view_settings
cyc = getattr(sc, "cycles", None)
w_nodes = []
has_vol = False
if sc.world and sc.world.use_nodes and sc.world.node_tree:
    for nd in sc.world.node_tree.nodes:
        w_nodes.append(nd.type)
        if "VOLUME" in nd.type:
            has_vol = True
for mat in bpy.data.materials:
    if mat.use_nodes and mat.node_tree:
        for nd in mat.node_tree.nodes:
            if "VOLUME" in nd.type:
                has_vol = True
info = {{
    "has_blend": True,
    "frame_start": sc.frame_start,
    "frame_end": sc.frame_end,
    "render_engine": sc.render.engine,
    "cycles_device": getattr(cyc, "device", None) if cyc else None,
    "cycles_samples": getattr(cyc, "samples", None) if cyc else None,
    "use_denoising": getattr(cyc, "use_denoising", None) if cyc else None,
    "view_transform": getattr(vs, "view_transform", None),
    "look": getattr(vs, "look", None),
    "exposure": round(float(getattr(vs, "exposure", 0.0)), 2),
    "active_camera_lens_mm": round(float(cam.data.lens), 1) if (cam and cam.data and hasattr(cam.data, "lens")) else None,
    "use_dof": bool(cam.data.dof.use_dof) if (cam and cam.data and hasattr(cam.data, "dof")) else None,
    "fstop": round(float(cam.data.dof.aperture_fstop), 2) if (cam and cam.data and hasattr(cam.data, "dof") and cam.data.dof.use_dof) else None,
    "use_motion_blur": bool(sc.render.use_motion_blur),
    "cycles_bounces": {{
        "max": getattr(cyc, "max_bounces", None),
        "diffuse": getattr(cyc, "diffuse_bounces", None),
        "glossy": getattr(cyc, "glossy_bounces", None),
        "transmission": getattr(cyc, "transmission_bounces", None),
        "volume": getattr(cyc, "volume_bounces", None),
    }} if cyc else {{}},
    "world_nodes": sorted(set(w_nodes)),
    "has_volume_shaders": has_vol,
    "mesh_object_count": 0,
    "total_mesh_verts": 0,
    "light_count": 0,
    "fluid_modifiers": [], "particle_systems": [], "armatures": [], "shape_keys": [],
    "dynamic_vert_counts": [], "dynamic_z_max": []
}}
sim_objs = []
for o in bpy.data.objects:
    if o.type == "MESH" and o.data:
        info["mesh_object_count"] += 1
        info["total_mesh_verts"] += len(o.data.vertices)
    elif o.type == "LIGHT":
        info["light_count"] += 1
    elif o.type == "ARMATURE":
        info["armatures"].append(o.name)
    if o.data and hasattr(o.data, "shape_keys") and o.data.shape_keys and len(o.data.shape_keys.key_blocks) > 1:
        info["shape_keys"].append(o.name)
    for m in o.modifiers:
        if m.type == "FLUID":
            ft = m.fluid_type
            ds = getattr(m, "domain_settings", None)
            info["fluid_modifiers"].append({{"obj": o.name, "fluid_type": ft, "domain_type": getattr(ds, "domain_type", None), "res": getattr(ds, "resolution_max", None)}})
            if ft == "DOMAIN":
                sim_objs.append(o.name)
        elif m.type in ("OCEAN", "CLOTH", "DYNAMIC_PAINT", "NODES"):
            info["fluid_modifiers"].append({{"obj": o.name, "mod": m.type}})
    for ps in o.particle_systems:
        info["particle_systems"].append({{"obj": o.name, "count": ps.settings.count}})
marks = sorted(set([sc.frame_start, int(0.25*sc.frame_end), int(0.5*sc.frame_end), int(0.75*sc.frame_end), sc.frame_end]))
for f in marks:
    sc.frame_set(f)
    deps = bpy.context.evaluated_depsgraph_get()
    vc, zmax = 0, -999.0
    for nm in sim_objs:
        eo = bpy.data.objects[nm].evaluated_get(deps)
        me = eo.to_mesh()
        vc += len(me.vertices)
        if len(me.vertices) > 0:
            step = max(1, len(me.vertices)//500)
            zs = [(eo.matrix_world @ me.vertices[k].co).z for k in range(0, len(me.vertices), step)]
            if zs: zmax = max(zmax, max(zs))
        eo.to_mesh_clear()
    info["dynamic_vert_counts"].append([f, vc])
    info["dynamic_z_max"].append([f, round(zmax, 4)])
print("ARGUS_PROBE_JSON:" + json.dumps(info))
"""
        try:
            r = subprocess.run(
                [config.BLENDER, "-b", "--factory-startup", "--python-expr", probe_py],
                capture_output=True,
                text=True,
                timeout=120,
            )
            for ln in r.stdout.splitlines():
                if ln.startswith("ARGUS_PROBE_JSON:"):
                    blend_info = json.loads(ln[len("ARGUS_PROBE_JSON:") :])
        except Exception as e:
            blend_info["probe_error"] = str(e)

    return {
        "frame_count": n,
        "duration_s": round(n / 24.0, 2),
        "mean_frame_diff": round(float(np.mean(frame_diffs)) if frame_diffs else 0.0, 3),
        "first_frame_jump": first_jump,
        "quartile_frame_diffs": q_motion,
        "mean_rgb": mean_rgb,
        "hsv_saturation_mean": round(float(np.mean(sat_means)) if sat_means else 0.0, 1),
        "sampled_center_std": center_std,
        "mean_laplacian_sharpness": round(float(np.mean(lap_vars)) if lap_vars else 0.0, 1),
        "max_white_clip_pct": round(float(max(white_clip)) if white_clip else 0.0, 2),
        "max_black_crush_pct": round(float(max(black_crush)) if black_crush else 0.0, 2),
        "blend": blend_info,
    }
