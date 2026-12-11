#!/usr/bin/env python3
"""
Argus v5 Self-Improving Visual Agent Framework (Zero-Reference, Zero-Handwritten-Card Autonomous Cinema Loop).
Major architectural upgrades in v5 targeting photorealistic 3D scenes with GPT-6 Astra:
  1. High-Res Tri-View Visual Evidence (`hero_4k.jpg` 2x2 640px + `sheet.jpg` 16-frame timeline + `detail.jpg` 6-panel 1:1 crops)
     for BOTH Teacher Diagnosis AND Blind Pairwise Judge (eliminates low-res thumbnail blindness!).
  2. Code-Aware & Stage-Aware Teacher Diagnosis: Teacher inspects student `make_*.py` structure/parameters + `NOTES.md`
     alongside high-res visuals + Cinema Craft Telemetry v5 (AgX/Filmic, DOF, motion blur, bounces, volumes, mesh complexity, saturation).
     At visual_quality >= 3, automatically enters Feature-VFX Art-Director mode to break the 3/5 ceiling.
  3. Two-Stage Look-Dev Student Protocol (`student.sh` / `gate.sh` + `lookdev_inspect.py`) so GPT-6 Astra always
     iterates look-dev keyframes visually BEFORE launching full-sequence multi-worker OPTIX GPU rendering.
  4. Smarter Gate Adoption + Multi-Win Consolidation + Anti-Stall Rejection Memory:
     - Adopts zero-regression multi-axis gains cleanly; rescues single-axis breakthroughs with targeted Pareto Auto-Polish.
     - Merges insights from ALL winning parallel gate rounds into Warm-Start Consolidation instead of discarding runner-up wins.
     - Tracks rejected card history across rounds so searches pivot cleanly instead of stalling.
"""
import argparse, base64, concurrent.futures, glob, importlib, json, os, re, shutil, signal, subprocess, sys, threading, time, urllib.request, uuid
import cv2
import numpy as np

from argus import config
from argus.search import agentic_search as AS
from argus.teacher import blind_review
from argus.teacher.common import task_brief
from argus.teacher import substance_check  # substance continuity/identity (veto if validated)
from argus.teacher import key_event as KE  # full-video motion sheet + key-event strip + key-event gate
from argus.teacher import fall_check as FC  # measured free-fall check from scene.blend
from argus.teacher import fire_check as FI  # measured fire size / ember glitter / flicker from the frames
from argus.integrations.codex import skills as codex_skills  # verified cards -> Codex skills when ARGUS_CODEX_SKILLS_DIR is set


_FIRE_RE = re.compile(r"\b(fire|flame|campfire|bonfire|blaze|burning|embers?)\b", re.I)


_FALL_RE = re.compile(r"\b(fall\w*|fell|drop\w*|topple\w*|tip\w*|tumbl\w*|shatter\w*|collaps\w*|plung\w*|crash\w*|land\w*)\b", re.I)


def measure_fall(task_text, round_dir):
    """fall_check only when the task has something that falls (a campfire's ember meshes are no falling body)."""
    if not _FALL_RE.search(task_text or ""):
        return {"falls": [], "flag": False, "summary": "not a fall task", "skipped": True}
    real_time = re.search(r"real[ -]time only|no slow[ -]motion|normal speed", task_text or "", re.I)
    return FC.fall_check(round_dir, blender=config.BLENDER, max_slowmo=1.5 if real_time else 5.0)


def measure_fire(task_text, round_dir):
    """fire_check only for fire tasks (else {'skipped': True})."""
    if not _FIRE_RE.search(task_text or ""):
        return {"skipped": True, "summary": "not a fire task"}
    try:
        return FI.fire_check(find_round_video(round_dir))
    except Exception as e:
        return {"skipped": True, "summary": f"fire_check failed: {type(e).__name__}"}
from argus.library.rubric_integration import review_round, failure_images, veto_regressions, public_checks, gate_counts

W = str(config.WORKSPACE)          # env ARGUS_WORKSPACE: rounds/, argus_auto_runs/, codex_home*/
SCRIPTS_DIR = str(config.SCRIPTS)  # student.sh / gate*.sh
STUDENTS_DIR = str(config.STUDENTS)  # python students (ds/qw/glm)
config.export_env()

BACKENDS = config.backends()  # endpoints/keys from env, see argus/config.py
ACTIVE_BACKEND = BACKENDS["astra_sub500"]
GATE_GPUS = []   # --gate-gpus


def api_key():
    return config.backend_key(ACTIVE_BACKEND, BACKENDS)


def llm_call(prompt, images=(), json_mode=False, max_tokens=None):
    if max_tokens is None:
        max_tokens = ACTIVE_BACKEND["max_tokens"]
    max_tokens = min(max_tokens, ACTIVE_BACKEND["max_tokens"])
    content = []
    for img_path in images:
        if os.path.exists(img_path):
            b64 = base64.b64encode(open(img_path, "rb").read()).decode("ascii")
            mime = "image/png" if img_path.endswith(".png") else "image/jpeg"
            content.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})
    content.append({"type": "text", "text": prompt})
    body = {
        "model": ACTIVE_BACKEND["model"],
        "messages": [{"role": "user", "content": content if images else prompt}],
        "max_tokens": max_tokens,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    headers = {
        "Authorization": "Bearer " + api_key(),
        "Content-Type": "application/json",
        "User-Agent": "curl/8.7.1",
        "session_id": config.RELAY_SESSION_ID if config.is_relay(ACTIVE_BACKEND["base"]) else str(uuid.uuid4()),
    }
    config.require_base(ACTIVE_BACKEND["base"], "backend endpoint")
    use_stream = config.use_stream(ACTIVE_BACKEND["base"])
    wait = 8
    for attempt in range(25):
        try:
            b = dict(body)
            if use_stream:
                b["stream"] = True
                req = urllib.request.Request(ACTIVE_BACKEND["base"] + "/chat/completions", data=json.dumps(b).encode(), headers=headers)
                parts = []
                with urllib.request.urlopen(req, timeout=200) as r:
                    for raw in r:
                        ln = raw.decode("utf-8", errors="ignore").strip()
                        if not ln.startswith("data:"):
                            continue
                        pl = ln[5:].strip()
                        if pl == "[DONE]":
                            break
                        try:
                            ch = json.loads(pl)
                            c0 = (ch.get("choices") or [{}])[0]
                            d = (c0.get("delta") or {}).get("content")
                            if d:
                                parts.append(d)
                        except Exception:
                            pass
                out_s = "".join(parts)
                if out_s.strip():
                    return out_s
                raise RuntimeError("Empty streamed response")
            req = urllib.request.Request(ACTIVE_BACKEND["base"] + "/chat/completions", data=json.dumps(b).encode(), headers=headers)
            with urllib.request.urlopen(req, timeout=300) as r:
                resp = json.load(r)
                return resp["choices"][0]["message"].get("content") or ""
        except Exception as e:
            print(f"[llm_call retry {attempt + 1}/25] {type(e).__name__}: {str(e)[:220]}", flush=True)
            if attempt == 24:
                raise
            time.sleep(wait)
            wait = min(wait * 2, 60)


def llm_json(prompt, images=(), max_tokens=16000, retries=4):
    last_err = None
    for _ in range(retries):
        txt = llm_call(prompt, images=images, json_mode=True, max_tokens=max_tokens)
        try:
            txt_s = txt.strip()
            i, j = txt_s.find("{"), txt_s.rfind("}")
            if i >= 0 and j > i:
                return json.loads(txt_s[i:j + 1])
        except Exception as e:
            last_err = e
        prompt = prompt + "\n\nIMPORTANT: Output compact, strictly valid JSON only (escape double quotes inside strings)."
    raise RuntimeError(f"llm_json failed after {retries} retries: {last_err}")


PAIR_KEYS = ("look", "motion", "task", "overall")


def _norm_pair_verdict(v):
    """Coerce a pairwise-judge reply to {key: [label, why]}; returns (verdict, missing_keys)."""
    out, missing = {}, []
    v = v if isinstance(v, dict) else {}
    for k in PAIR_KEYS:
        x = v.get(k, v.get(k.capitalize()))
        if isinstance(x, dict):
            x = [x.get("winner") or x.get("choice") or x.get("label") or "same", x.get("why", "")]
        elif isinstance(x, str):
            x = [x, ""]
        if not isinstance(x, (list, tuple)) or not x or str(x[0]).strip() not in ("A", "B", "same"):
            missing.append(k)
            x = ["same", "judge reply missing/invalid for this key"]
        out[k] = [str(x[0]).strip()] + list(x[1:2])
    return out, missing


def _pair_verdict_json(prompt, images, attempts=3):
    """llm_json + schema check. A reply without all four keys used to crash the whole run (KeyError 'look',
    C11 11-29 vase_shatter); retry with a schema reminder, then fall back to 'same' for the missing keys."""
    v, missing = {}, list(PAIR_KEYS)
    for i in range(attempts):
        v, missing = _norm_pair_verdict(llm_json(prompt, images=images))
        if not missing:
            return v
        prompt += ("\n\nIMPORTANT: your previous reply was missing or malformed for " + ", ".join(missing) +
                   '. Return exactly {"look": [..], "motion": [..], "task": [..], "overall": [..]} with "A", "B" or "same" first.')
    v["_missing_keys"] = missing
    return v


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


_TIMING_PAT = re.compile(
    r"(time_scale|retim|rawtime|raw_time|frame_map|time_remap|timewarp|time_warp|speed_ramp|slow[ _-]?mo|"
    r"presentation_(frame|impact)|frame_offset|playback|np\.interp\(|fps_base|frame_step)",
    re.I,
)


def _timing_excerpt(lines, max_hits=6, ctx=8, max_chars=2400):
    """how simulation time is mapped to the delivered frames. The C22 vase hover came from a
    piecewise-linear retime (presentation f42-90 = 2.4 raw frames/frame, f90-145 = 0.55 raw/frame): sim time slowed
    ~4x while the vase was still falling, so it decelerated in mid-air. In a 1600-line script that block never reached
    the teacher (5500-char generic excerpt), so the diagnosis said 'suspended' without a code root cause and the
    cards were told to PRESERVE the retime. Listed first so the cap cannot cut it."""
    def is_code(ln):
        t = ln.strip()
        return t and len(t) < 160 and not t.startswith(("#", "\"", "'")) and any(c in t for c in "=([")
    hits = [i for i, ln in enumerate(lines) if _TIMING_PAT.search(ln) and is_code(ln)]
    strong = re.compile(r"np\.interp\(|time_scale\s*=|retim\w*\s*=|raw_?times?\s*=|frame_map\s*=|time_remap|speed_ramp", re.I)
    hits = sorted(hits, key=lambda i: (0 if strong.search(lines[i]) else 1, i))
    if not hits:
        return ""
    seen, out, used = set(), [], 0
    for i in hits:                                       # strongest blocks first, so the cap cannot cut them
        if used >= max_hits or i in seen:
            continue
        back = 12 if strong.search(lines[i]) else 3      # np.interp(...) usually follows its knot list
        block = [k for k in range(max(0, i - back), min(len(lines), i + ctx)) if k not in seen]
        seen.update(block)
        out.append("  ...\n")
        out += [f"{k+1:4d}: {lines[k].rstrip()[:160]}\n" for k in block]
        used += 1
    return ("### Simulation-time -> frame mapping (retime / time_scale / slow motion) in the main script\n"
            "A falling or thrown object must keep accelerating until contact: any remap whose rate DROPS before contact "
            "makes it decelerate in mid-air (reads as hover / weightless drift).\n" + "".join(out))[:max_chars]


def extract_code_summary(round_dir, max_chars=10500):
    """Extract compact, high-signal summary of student build scripts + NOTES.md for Code-Aware Teacher Diagnosis."""
    chunks = []
    notes_p = os.path.join(round_dir, "NOTES.md")
    if os.path.exists(notes_p):
        try:
            nt = open(notes_p, errors="ignore").read().strip()
            if nt:
                chunks.append("### Student NOTES.md (tail)\n" + nt[-2200:])
        except Exception:
            pass

    py_cands = []
    for pat in ("make_scene.py", "make_*.py", "build_*.py"):
        for p in sorted(glob.glob(os.path.join(round_dir, pat))):
            if os.path.basename(p) != "lookdev_inspect.py" and p not in py_cands:
                py_cands.append(p)
    if py_cands:
        main_py = py_cands[0]
        try:
            lines = open(main_py, errors="ignore").readlines()
            total = len(lines)
            if total <= 220:
                code_s = "".join(f"{i+1:4d}: {ln}" for i, ln in enumerate(lines))
            else:
                # Keep top config/imports + function/section headers + key look-dev/physics/render lines
                key_pat = re.compile(
                    r"(^\s*(def |class |# ===|# ---)|"
                    r"view_transform|look\s*=|exposure|lens|use_dof|fstop|use_motion_blur|"
                    r"samples|max_bounces|volume_bounces|transmission_bounces|glossy_bounces|"
                    r"Nishita|Principled Volume|ShaderNode|Ocean|FLUID|resolution_max|particle_radius|"
                    r"smoothen|flip_ratio|use_spray|use_foam|use_bubbles|Light|light_linking|"
                    r"visible_glossy|visible_camera|GeometryNode|anisotropy|density|strength|roughness)",
                    re.I,
                )
                picked = set(range(0, min(65, total)))
                picked.update(range(max(0, total - 45), total))
                for i, ln in enumerate(lines):
                    if key_pat.search(ln):
                        for k in range(max(0, i - 1), min(total, i + 2)):
                            picked.add(k)
                out_lns = []
                prev_i = -1
                for i in sorted(picked):
                    if prev_i >= 0 and i > prev_i + 1:
                        out_lns.append("  ... [omitted lines] ...\n")
                    out_lns.append(f"{i+1:4d}: {lines[i]}")
                    prev_i = i
                code_s = "".join(out_lns)
            timing = _timing_excerpt(lines)
            if timing:
                chunks.append(timing)
            chunks.append(f"### Main Script: {os.path.basename(main_py)} ({total} lines)\n{code_s[:5500]}")
        except Exception:
            pass
    return "\n\n".join(chunks)[:max_chars]


# -------------------------------------------------------------------------
# High-Res Tri-View Visual Sheets & Universal Cinema Craft Telemetry v5
# -------------------------------------------------------------------------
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
        cv2.putText(out, text, (10, 10 + h_t), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (240, 240, 240), 1, cv2.LINE_AA)
        return out

    # 1. 16-frame storyboard timeline
    tiles = []
    for idx in idxs:
        im = cv2.resize(cv2.imread(fs[idx]), (tw, th), interpolation=cv2.INTER_AREA)
        im = pill(im, f"f{idx+1:03d} {idx/fps:.1f}s")
        cv2.rectangle(im, (0, 0), (tw - 1, th - 1), (30, 30, 30), 1)
        tiles.append(im)
    while len(tiles) < 16:
        tiles.append(np.zeros_like(tiles[0]))
    cv2.imwrite(out_sheet, np.vstack([np.hstack(tiles[r * 4:(r + 1) * 4]) for r in range(4)]), [cv2.IMWRITE_JPEG_QUALITY, 86])

    # 2. High-res 2x2 hero keyframes (640px wide per panel = 1280px grid for crisp look-dev inspection!)
    if out_hero:
        h_idxs = [0, int(round(0.33 * (n - 1))), int(round(0.66 * (n - 1))), n - 1]
        hw = 640
        hh = int(round(hw * H / float(W_im)))
        htiles = []
        for idx in h_idxs:
            im = cv2.resize(cv2.imread(fs[idx]), (hw, hh), interpolation=cv2.INTER_AREA)
            im = pill(im, f"HERO f{idx+1:03d} ({idx/fps:.1f}s)")
            cv2.rectangle(im, (0, 0), (hw - 1, hh - 1), (35, 35, 35), 1)
            htiles.append(im)
        cv2.imwrite(out_hero, np.vstack([np.hstack(htiles[:2]), np.hstack(htiles[2:4])]), [cv2.IMWRITE_JPEG_QUALITY, 90])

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
        c = cv2.resize(im[y0:y0 + side, x0:x0 + side], (320, 320), interpolation=cv2.INTER_AREA)
        c = pill(c, f"f{fi+1:03d} {fi/fps:.1f}s")
        panels.append(c)
    cv2.imwrite(out_detail, np.hstack(panels), [cv2.IMWRITE_JPEG_QUALITY, 88])
    return True


def inspect_round_telemetry(round_dir):
    """Universal Cinema Craft & Physics Telemetry v5."""
    fdir = os.path.join(round_dir, "out", "frames")
    fs = load_clean_frames(fdir)
    n = len(fs)
    frame_diffs, brightness, center_std, lap_vars, rgb_means, sat_means, white_clip, black_crush = [], [], [], [], [], [], [], []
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
        roi = g[int(0.15 * h):int(0.88 * h), int(0.15 * w):int(0.85 * w)]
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
    mean_rgb = [round(float(np.mean([r[c] for r in rgb_means])), 1) for c in range(3)] if rgb_means else [0.0, 0.0, 0.0]

    round_dir = os.path.abspath(round_dir)
    blend_info = {
        "has_blend": False, "render_engine": None, "cycles_device": None, "cycles_samples": None,
        "use_denoising": None, "active_camera_lens_mm": None,
        "view_transform": None, "look": None, "exposure": None,
        "use_dof": None, "fstop": None, "use_motion_blur": None,
        "cycles_bounces": {}, "world_nodes": [], "has_volume_shaders": False,
        "mesh_object_count": 0, "total_mesh_verts": 0, "light_count": 0,
        "fluid_modifiers": [], "particle_systems": [], "armatures": [], "shape_keys": [],
        "dynamic_vert_counts": [], "dynamic_z_max": [],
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
                capture_output=True, text=True, timeout=120
            )
            for ln in r.stdout.splitlines():
                if ln.startswith("ARGUS_PROBE_JSON:"):
                    blend_info = json.loads(ln[len("ARGUS_PROBE_JSON:"):])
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


# -------------------------------------------------------------------------
# Component 1A: reviewer rubrics verified on labelled renders
# -------------------------------------------------------------------------
def review_all(checks, rdir, task_text):
    """Rubric library + substance continuity/identity check. The continuity entry carries severity=veto
    only when its labelled validation (substance_verification.json) passes verify_rubrics.gate, so the gate can no longer
    adopt e.g. a cola whose pour stream is colourless and only turns brown in the glass."""
    res = review_round(checks, rdir, task_text)
    res.update(substance_check.rubric_entries(rdir, task_brief(rdir) or task_text))
    return res


def run_check_first_search(task_text, exp_dir, log_fn):
    from argus.library.rubric_integration import task_library
    return task_library(task_text, exp_dir, log_fn)


# -------------------------------------------------------------------------
# Component 2: Code-Aware & Stage-Aware Cinema Diagnosis + High-Res Blind Judge
# -------------------------------------------------------------------------
def teacher_diagnose(round_name, task_text, checks, exp_dir, round_idx, log_fn):
    rdir = os.path.join(W, "rounds", round_name)
    ddir = os.path.join(exp_dir, f"diag_r{round_idx}_{round_name}")
    os.makedirs(ddir, exist_ok=True)
    telem = inspect_round_telemetry(rdir)
    chk_res = review_all(checks, rdir, task_text)
    passed, total = gate_counts(chk_res)
    blind = blind_review.review_rounds([rdir], task_text)[0]
    has_sheets = build_sheets(
        os.path.join(rdir, "out", "frames"),
        os.path.join(ddir, "sheet.jpg"),
        os.path.join(ddir, "detail.jpg"),
        out_hero=os.path.join(ddir, "hero_4k.jpg"),
    )
    code_summary = extract_code_summary(rdir, max_chars=7500)
    fall = measure_fall(task_text, rdir)
    telem["measured_fall"] = fall.get("summary")
    fire = measure_fire(task_text, rdir)
    if not fire.get("skipped"):
        telem["measured_fire"] = fire.get("summary")
    fdir = os.path.join(rdir, "out", "frames")
    has_motion = KE.build_motion_sheet(fdir, os.path.join(ddir, "motion.jpg"))
    has_key = has_motion and KE.build_key_strip(fdir, os.path.join(ddir, "key_event.jpg"), KE.auto_key_window(fdir))

    imgs = [os.path.join(ddir, "hero_4k.jpg"), os.path.join(ddir, "sheet.jpg"), os.path.join(ddir, "detail.jpg")] if has_sheets else []
    imgs += [os.path.join(ddir, n) for n, ok in (("motion.jpg", has_motion), ("key_event.jpg", has_key)) if ok]
    imgs += failure_images(chk_res)
    prompt = f"""You are a ruthless, Reference-Free Feature-Film VFX Supervisor & Technical Director in Argus v5.
Your standard is an award-winning Blender Cycles photorealistic short film (comparable to top human / frontier-agent studio builds).

Task specification:
---
{task_text}
---
Objective Cinema Craft & Physics Telemetry:
{json.dumps(telem, indent=2)}

Reviewer results (additional images are evidence). Only severity=veto counts toward verified checks.
Advisories are leads to inspect, not failed checks; do not mark the task unsolved solely because of them:
{json.dumps(chk_res, indent=2)}

Student Script & Notes Summary (use this to map visual flaws directly to exact code/parameter root causes!):
---
{code_summary}
---

Inspect ALL THREE visual artifacts together:
1. `hero_4k.jpg` (high-resolution 2x2 keyframes at f001, 33%, 66%, final — inspect micro-textures, lighting, atmosphere, sky/cloud/water/snow/material realism!)
2. `sheet.jpg` (16-frame timeline — inspect temporal arc, motion continuity, physics progression, opening frame stability)
3. `detail.jpg` (6-panel 1:1 close-up strip — inspect surface shading, contact realism, artifacts, faceting, clipping)
4. `motion.jpg` (EVERY 4th frame of the full video) and 5. `key_event.jpg` (12 dense frames of the most active window).

{KE.DIAG_RULES}

Evaluate ruthlessly across ALL 5 cinema axes:
1. 3-Plane Composition, Real-World Scale & Depth Layering: Does the shot feature a true asymmetric foreground framing anchor, an accurately proportioned off-center midground hero, and an unobstructed receding background vista? Immediately flag flat 50/50 horizon splits, cramped "closed diorama" backdrops, symmetrical toy-like props, oversized/chunky procedural hero assets, or awkward opening frames (f001)!
2. HDR Photometry, Warm/Cool Color Separation & Volumetric Atmosphere: Does the image achieve true filmic HDR dynamic range (luminous key peaks + rich dark silhouettes, crisp warm-vs-cool color temperature separation) and multi-plane volumetric depth/aerial perspective (self-shadowed volumetric clouds/fog/halation, NO flat muddy grey/brown midtones, NO visible volume box edges, NO blown-out specular patches)?
3. Asset, Material & Micro-Detail Photorealism: Real high-detail Poly Haven / sculpted assets properly grounded and weathered (natural sky-exposed accumulation/wetness, realistic PBR micro-roughness — zero toy primitives or repeating tile seams)?
4. Authentic, Depth-Stratified 3D Physics & Temporal Choreography: Is the requested 3D physical motion (multi-depth drifting volumetric clouds, choppy wind waves + traveling grass gusts + swaying trees, multi-depth falling/DOF-blurred snowflakes + real accumulated snow, or high-res fluid swirl + legible mechanism + wet sheen, or real volumetric fire/smoke/embers) genuinely simulated and unmistakably legible across foreground, midground, and background with natural motion blur?
5. Render Craft & Delivery Hygiene: Cycles GPU (`>=48-64` samples + denoising), sufficient ray bounces (glossy/transmission/volume), full frame count, all verified checks passing.

CRITICAL ANTI-LOCK-IN, MACRO-IMPACT RANKING & DIAGNOSIS RULES:
- **NEVER lock in mediocre layout, flat 50/50 framing, cramped diorama depth, toy-proportioned hero props, flat smooth ground planes, exposed straight horizon seams, intrusive foreground bars, or muddy desaturated lighting into `preserved_strengths`!** Only put genuinely strong, studio-grade elements (or reliable working physics/render pipelines) in `preserved_strengths`. If camera framing, 3-plane depth, horizon occlusion, terrain relief, asset proportions, volumetric haze, or HDR mood are holding the shot back from 4.5-5/5 film quality, explicitly list them as top `failures` so the next gate is empowered to re-compose and elevate them!
- **KEY-EVENT FIRST (overrides pixel-area ranking)**: identify the task's named key event (the break/shatter, pour, impact, topple, take-off, payoff). If that event reads weakly in `sheet.jpg` - e.g. pieces crumple like paper or foil instead of breaking into rigid shards, the event is tiny in frame at its key moment, the stream/debris is invisible, or the shot ends on an empty or near-empty frame after it - list it as `F1` even if it covers few pixels. Polishing floor, walls, lighting or glaze while the key event stays weak does not move the shot toward 5/5 (C11 11-29: vase_shatter adopted 3 look cards while the shatter stayed crumpled flakes).
- **MACRO-IMPACT PIXEL-AREA RANKING (ANTI-MICRO-TWEAK)**: Rank `failures` (`F1, F2, F3...`) strictly by **Hero-Frame Visual Dominance (screen area x photorealism impact)** at 1280x720 delivery camera distance! NEVER waste top failure slots (`F1-F3`) on microscopic tweaks affecting `<5%` of hero pixels (e.g., subtle prop edge bevels, faint contact weathering, or tiny localized fill) while macro CG tells remain visible across `>15%` of the frame (such as an exposed flat/straight horizon seam, smooth featureless pancake ground/snow/water transitions, intrusive dark foreground bars, chunky/isolated volumetric clouds, sparse weather/particle/fluid density, or weak volumetric depth/halation).
- List 2-4 true `preserved_strengths`, then list the top 3-5 highest-leverage `failures` holding this shot back from a true 5/5 studio film render.
- For EVERY failure, include BOTH:
  - `symptom`: literal visual/physical defect visible in `hero_4k.jpg` / `sheet.jpg` / `detail.jpg`
  - `code_root_cause`: specific parameter/node/mechanism from the student's script or telemetry that caused it and what technical direction would make a huge visual leap!
- Reserve `visual_quality_1_to_5 == 5` ONLY for genuinely studio-grade photorealistic film VFX indistinguishable from a top artist's build. Do NOT inflate a 3/5 CG look to 4 or 5!
- Set `search_mode`: `"method"` when look-dev/simulation/composition architecture needs an advanced technique (especially at quality 3-4), else `"symptom"`.

Return JSON:
{{
  "all_checks_passed": bool,
  "visual_quality_1_to_5": int,
  "solved": bool,
  "search_mode": "symptom" | "method",
  "preserved_strengths": ["specific working strength 1", "..."],
  {KE.KEY_EVENT_SCHEMA},
  "failures": [
    {{"id": "F1", "symptom": "concise visual/physical defect", "code_root_cause": "exact parameter/node/setup cause in make_scene.py"}}
  ]
}}"""
    diag = llm_json(prompt, images=imgs)
    ke = diag.get("key_event") if isinstance(diag.get("key_event"), dict) else {}
    ke.setdefault("weak", False)
    ke["weak"] = bool(ke.get("weak"))
    nfr = len(load_clean_frames(fdir))
    ke["frames"] = KE.clamp_window(ke.get("frames") or [], nfr, pad=0.0) or KE.auto_key_window(fdir)
    if fall.get("flag"):
        # a measured mid-air deceleration / glide is a key-event defect whatever the LLM wrote.
        ke["weak"] = True
        ke["defects"] = ["MEASURED in scene.blend (every frame): " + fall["summary"] +
                         ". A real falling object keeps accelerating until contact, with ONE constant apparent gravity in slow "
                         "motion; check any sim-time retime / time_scale keys."] + list(ke.get("defects") or [])
    if fire.get("flag"):
        # measured fire defects (fire_check.py) are key-event defects whatever the LLM wrote.
        ke["weak"] = True
        ke["defects"] = [f"MEASURED fire[{kind}] in every 2nd frame: {txt}" for kind, txt in fire["defects"]] + list(ke.get("defects") or [])
    diag["fall_check"] = fall
    diag["fire_check"] = fire
    diag["key_event"] = ke
    for rule_id, result in chk_res.items():
        if not result['passed']:
            diag.setdefault('failures', []).append({'id': 'rubric_' + rule_id, 'symptom': result['reason'], 'rule_id':rule_id, 'severity':result['severity'],
                'evidence':result['evidence'], 'code_root_cause':'Inspect the rendered evidence and scene; a rubric does not identify a code root cause.'})
    diag['blind_review'] = blind
    for mismatch in blind['mismatches']:
        diag.setdefault('failures', []).append({'id': 'blind_' + mismatch['kind'], 'symptom': mismatch['evidence'], 'severity': 'advisory'})
    diag['all_checks_passed'] = passed == total
    if not diag['all_checks_passed']:
        diag['solved'] = False
    diag["telemetry"] = telem
    diag["check_results"] = chk_res
    diag["diag_dir"] = ddir
    diag["code_summary"] = code_summary
    json.dump(diag, open(os.path.join(ddir, "evidence.json"), "w"), indent=2, ensure_ascii=False)

    md_lines = [
        f"# Teacher Cinema Visual & Code Diagnosis ({round_name})",
        f"- Gating checks passed: {passed}/{total} (advisories do not count)",
        f"- Visual quality (1-5): {diag.get('visual_quality_1_to_5')}",
        f"- Craft audit: device={telem['blend'].get('cycles_device')}, samples={telem['blend'].get('cycles_samples')}, view={telem['blend'].get('view_transform')}/{telem['blend'].get('look')}, dof={telem['blend'].get('use_dof')}, mblur={telem['blend'].get('use_motion_blur')}, vol={telem['blend'].get('has_volume_shaders')}, sharpness={telem.get('mean_laplacian_sharpness')}, sat={telem.get('hsv_saturation_mean')}, clip={telem.get('max_white_clip_pct')}%, quartile_motion={telem.get('quartile_frame_diffs')}",
        "",
        "## Preserved Strengths (DO NOT BREAK OR REGRESS THESE)",
    ]
    for s in diag.get("preserved_strengths", []):
        md_lines.append(f"- {s}")
    md_lines += ["", "## Key Event", f"- {ke.get('name', '?')} (frames {ke.get('frames')}): {'WEAK' if ke.get('weak') else 'ok'}",
                 f"- Real reference: {ke.get('real_reference', '')}"] + [f"- defect: {d}" for d in (ke.get('defects') or [])]
    md_lines.append("")
    md_lines.append("## Diagnosed Visual Gaps & Code Root Causes To Fix")
    for f in diag.get("failures", []):
        rc = f.get("code_root_cause", "")
        advisory = ' (advisory)' if f.get('severity') == 'advisory' else ''
        md_lines.append(f"- **{f.get('id')}**{advisory}: {f.get('symptom')}" + (f"\n  - *Code Root Cause*: {rc}" if rc else ""))
    open(os.path.join(ddir, "diagnosis.md"), "w").write("\n".join(md_lines) + "\n")

    log_fn(f"Teacher diagnosis on {round_name}: key_event='{str(ke.get('name', ''))[:60]}' frames={ke.get('frames')} weak={ke.get('weak')} ids={ke.get('failure_ids')}")
    log_fn(f"Teacher diagnosis on {round_name}: checks={passed}/{total}, quality={diag.get('visual_quality_1_to_5')}/5, preserved={len(diag.get('preserved_strengths',[]))}, failures={[f['id']+':'+f['symptom'][:55] for f in diag.get('failures',[])]}")
    return diag


def pair_judge_noref(task_text, checks, round_a, round_b, out_dir, target_fix="", preserved_strengths=(), key_event=None):
    """Position-swapped High-Res Tri-View Blind Pairwise Judge (hero_4k + sheet + detail)."""
    os.makedirs(out_dir, exist_ok=True)
    ta = inspect_round_telemetry(os.path.join(W, "rounds", round_a))
    tb = inspect_round_telemetry(os.path.join(W, "rounds", round_b))
    ca = review_all(checks, os.path.join(W, 'rounds', round_a), task_text)
    cb = review_all(checks, os.path.join(W, 'rounds', round_b), task_text)
    vetoes = veto_regressions(ca, cb)
    def finish(verdict):
        verdict.update(new_veto_failures=vetoes, rubric_a=ca, rubric_b=cb,
                       checks_a=gate_counts(ca)[0], checks_b=gate_counts(cb)[0])
        with open(os.path.join(out_dir, 'verdict.json'), 'w') as handle:
            json.dump(verdict, handle, indent=2, ensure_ascii=False)
        return verdict
    ok_a = build_sheets(
        os.path.join(W, "rounds", round_a, "out", "frames"),
        os.path.join(out_dir, "A.jpg"), os.path.join(out_dir, "A_detail.jpg"), out_hero=os.path.join(out_dir, "A_hero.jpg"),
    )
    ok_b = build_sheets(
        os.path.join(W, "rounds", round_b, "out", "frames"),
        os.path.join(out_dir, "B.jpg"), os.path.join(out_dir, "B_detail.jpg"), out_hero=os.path.join(out_dir, "B_hero.jpg"),
    )
    min_ok = max(120, int(infer_target_frames(task_text) * 0.5))
    if not ok_b or tb["frame_count"] < min_ok:
        return finish({"overall": -2, "scores": {"look": -2, "motion": -2, "task": -2, "overall": -2}})
    if not ok_a or ta["frame_count"] < min_ok:
        return finish({"overall": +2, "scores": {"look": 2, "motion": 2, "task": 2, "overall": 2}})

    blind_a, blind_b = blind_review.review_rounds([round_a, round_b], task_text)

    focus_note = f"\nTargeted improvement focus (if applicable): {target_fix}" if target_fix else ""
    pres_note = f"\nKey strengths that MUST NOT regress: {list(preserved_strengths)}" if preserved_strengths else ""

    def compact_t(t, c):
        return {
            "frame_count": t["frame_count"],
            "quartile_motion": t.get("quartile_frame_diffs"),
            "mean_rgb": t.get("mean_rgb"),
            "sat": t.get("hsv_saturation_mean"),
            "sharpness": t.get("mean_laplacian_sharpness"),
            "white_clip_pct": t.get("max_white_clip_pct"),
            "cycles_device": t["blend"].get("cycles_device"),
            "cycles_samples": t["blend"].get("cycles_samples"),
            "view_transform": t["blend"].get("view_transform"),
            "has_volumes": t["blend"].get("has_volume_shaders"),
            "use_dof": t["blend"].get("use_dof"),
            "use_motion_blur": t["blend"].get("use_motion_blur"),
            "mesh_verts": t["blend"].get("total_mesh_verts"),
            "checks": public_checks(c),
        }

    def ask_one(first_t, first_c, first_imgs, first_blind, sec_t, sec_c, sec_imgs, sec_blind):
        p = f"""You are an impartial blind Feature-Film VFX & Physics Judge for the task:
---
{task_text}
---{focus_note}{pres_note}

Compare Candidate A (first {len(first_imgs)} images) vs Candidate B (next {len(sec_imgs)} images).
Each group begins with hero keyframes, timeline, close-ups and a full-video motion sheet (every 4th frame; judge `motion` from it),
followed by rubric evidence in this order:
A: {[os.path.basename(path) for path in first_imgs[4:]]}; B: {[os.path.basename(path) for path in sec_imgs[4:]]}.
Candidate A telemetry & checks: {json.dumps(compact_t(first_t, first_c))}
Candidate B telemetry & checks: {json.dumps(compact_t(sec_t, sec_c))}
Candidate A independent blind description and brief mismatches: {json.dumps(first_blind, ensure_ascii=False)}
Candidate B independent blind description and brief mismatches: {json.dumps(sec_blind, ensure_ascii=False)}
Only severity=veto counts toward checks. Advisory rubric findings and blind mismatches are evidence, not vetoes or votes. Compare concrete observations, not flag counts. A candidate that introduces a NEW concrete mismatch in its blind description should not win `look` or `task` unless it fixes a bigger one. Unavailable evidence is not a clean review.

Judge carefully on four aspects ("A", "B", or "same") — PHOTOREALISM, ATMOSPHERE, PHYSICAL AUTHENTICITY, AND ZERO REGRESSION FIRST:
- look: photographic lighting, atmosphere/volumetrics, color depth, crisp materials & real asset detail (prefer authentic film photography over flat/CG/overexposed/plastic renders).
- motion: authentic, physically plausible, clearly legible 3D motion & simulation across the full timeline (prefer rich multi-scale physical motion over subtle/static/glitched motion).
- task: complete fulfillment of every prompt requirement + passing verified checks without regressing working strengths.
- overall: which candidate genuinely looks closer to a studio-grade photorealistic 3D VFX film shot.
CONTACT-BOUNDARY & CG-TELL ANTI-REGRESSION VETO: Carefully inspect material, terrain-water, ground-horizon, foliage-alpha, and object-ground contact boundaries in both the hero frames and 1:1 close-ups. If one candidate introduces a harsh/unblended CG seam, exposed bare terrain/shore lip, razor-straight horizon cutoff, dark black cutout artifacts, or blocky silhouette—even while attempting extra checklist variety—it MUST NOT win `look` or `overall` over the cleaner, more photographic candidate!
Do NOT default to "same" when one candidate has a clear high-res improvement in lighting, materials, atmosphere, or physics!
Return JSON: {{"look": ["A"|"B"|"same", "why"], "motion": ["A"|"B"|"same", "why"], "task": ["A"|"B"|"same", "why"], "overall": ["A"|"B"|"same", "why"]}}"""
        return _pair_verdict_json(p, first_imgs + sec_imgs)

    fa, fb = (os.path.join(W, "rounds", r, "out", "frames") for r in (round_a, round_b))
    KE.build_motion_sheet(fa, os.path.join(out_dir, "A_motion.jpg"))
    KE.build_motion_sheet(fb, os.path.join(out_dir, "B_motion.jpg"))
    imgs_a = [os.path.join(out_dir, "A_hero.jpg"), os.path.join(out_dir, "A.jpg"), os.path.join(out_dir, "A_detail.jpg"), os.path.join(out_dir, "A_motion.jpg")]
    imgs_b = [os.path.join(out_dir, "B_hero.jpg"), os.path.join(out_dir, "B.jpg"), os.path.join(out_dir, "B_detail.jpg"), os.path.join(out_dir, "B_motion.jpg")]
    imgs_a += failure_images(ca)
    imgs_b += failure_images(cb)
    with concurrent.futures.ThreadPoolExecutor(max_workers=7) as ex:
        # measured fall of both candidates (scene.blend, every frame) decides hover / weight defects
        fut_fa = ex.submit(measure_fall, task_text, os.path.join(W, "rounds", round_a))
        fut_fb = ex.submit(measure_fall, task_text, os.path.join(W, "rounds", round_b))
        fut_xa = ex.submit(measure_fire, task_text, os.path.join(W, "rounds", round_a))
        fut_xb = ex.submit(measure_fire, task_text, os.path.join(W, "rounds", round_b))
        fut_ab = ex.submit(ask_one, ta, ca, imgs_a, blind_a, tb, cb, imgs_b, blind_b)
        fut_ba = ex.submit(ask_one, tb, cb, imgs_b, blind_b, ta, ca, imgs_a, blind_a)
        # separate key-event judge (full-video motion sheet + dense key-event strip, both orders)
        fut_ke = ex.submit(KE.judge_key_event, llm_json, task_text, key_event, fa, fb, os.path.join(out_dir, "key_event"),
                           min(ta["frame_count"], tb["frame_count"]))
        ab = fut_ab.result()
        ba = fut_ba.result()
        ke_v = fut_ke.result()
        ke_v = KE.apply_fall_measure(ke_v, key_event, fut_fa.result(), fut_fb.result(), FC.worst)
        ke_v = KE.apply_fire_measure(ke_v, key_event, fut_xa.result(), fut_xb.result(), FI.compare)
    scores = {}
    for k in ("look", "motion", "task", "overall"):
        scores[k] = {"B": 1, "A": -1}.get(ab[k][0], 0) + {"A": 1, "B": -1}.get(ba[k][0], 0)
    res = {
        "scores": scores, "overall": scores["overall"], "ab": ab, "ba": ba,
        "blind_a": blind_a, "blind_b": blind_b, "key_event": ke_v,
    }
    return finish(res)


# -------------------------------------------------------------------------
# Component 1B: Code- & Stage-Aware Mixed-Source Search -> Skill Cards
# -------------------------------------------------------------------------
def search_mixed_sources_for_failures(task_text, diag, exp_dir, round_idx, log_fn, existing_skill_names=(), rejected_cards=(), force_mode=None):
    sdir = os.path.join(exp_dir, f"search_r{round_idx}")
    os.makedirs(sdir, exist_ok=True)
    diagnosed = diag.get('failures', [])
    # rubric/substance findings used to sit after the teacher's F1-F5 and were cut off by [:5];
    # veto-level findings now go first, and substance_/blind_ findings are always passed on.
    vetoed = [f for f in diagnosed if f.get('severity') == 'veto']
    rest = [f for f in diagnosed if f.get('severity') != 'veto']
    failures = vetoed + rest[:5] + [f for f in rest[5:] if f.get('id', '').startswith(('blind_', 'rubric_substance_'))]
    if not failures:
        return []
    importlib.reload(AS)
    return AS.run_agentic_search(
        task_text=task_text,
        failures=failures,
        search_mode=force_mode or diag.get("search_mode", "method"),
        api_base=ACTIVE_BACKEND["base"],
        api_key=api_key(),
        model=ACTIVE_BACKEND["model"],
        max_tokens=ACTIVE_BACKEND["max_tokens"],
        out_dir=sdir,
        log_fn=log_fn,
        max_turns=12,
        existing_skill_names=existing_skill_names,
        preserved_strengths=diag.get("preserved_strengths", []),
        code_context=diag.get("code_summary", ""),
        visual_quality=int(diag.get("visual_quality_1_to_5", 1) or 1),
        rejected_cards=rejected_cards,
        key_event=diag.get("key_event"),
    )


def format_card_md(c):
    do_lines = "\n".join(f"- {s}" for s in c["do"]) if isinstance(c["do"], list) else str(c["do"])
    srcs = ", ".join(c.get("sources", []))
    return (
        f"## card: {c['name']}\n"
        f"kind: {c.get('kind', 'experience')}\n"
        f"fixes: {c.get('fixes', '')}\n"
        f"when: {c.get('when', '')}\n"
        f"preserve: {c.get('preserve', 'Preserve working framing, lighting, physics, and assets.')}\n"
        f"do:\n{do_lines}\n"
        f"check: {c.get('check', '')}\n"
        f"sources: {srcs}\n"
        + _evidence_md(c)
    )


def _evidence_md(c):
    """show the student which step is backed by which verbatim quote; '[starting guess]' steps have none."""
    rows = [e for e in c.get("step_evidence", []) if e.get("quotes")]
    if not rows:
        return ""
    lines = [f"- step {e['step']}: \"{e['quotes'][0]['quote'][:220]}\" ({e['quotes'][0]['url']})" for e in rows]
    return "evidence (verbatim, per step):\n" + "\n".join(lines) + "\n"


# -------------------------------------------------------------------------
# Component 3: Student & Gate Execution (Multi-Win Consolidation + Pareto Polish)
# -------------------------------------------------------------------------
def _round_pids(round_name):
    pids = set()
    pat = f"rounds/{round_name}"
    rdir = os.path.abspath(os.path.join(W, "rounds", round_name))
    try:
        out = subprocess.check_output(["ps", "-eo", "pid,args"], text=True)
        for ln in out.splitlines():
            if "argus_auto.py" in ln or "argus.runner" in ln or "codex" in ln:
                continue
            parts = ln.strip().split(None, 1)
            if not parts:
                continue
            try:
                pid = int(parts[0])
            except Exception:
                continue
            args_s = parts[1] if len(parts) > 1 else ""
            if pat in args_s and ("blender" in args_s or "ffmpeg" in args_s or "make_" in args_s or "python" in args_s):
                pids.add(pid)
                continue
            if "blender" in args_s or "python" in args_s or "ffmpeg" in args_s:
                try:
                    cwd = os.readlink(f"/proc/{pid}/cwd")
                    if cwd == rdir or cwd.startswith(rdir + os.sep):
                        pids.add(pid)
                except Exception:
                    pass
    except Exception:
        pass
    return sorted(pids)


def _prune_round_frames(round_name, log_fn=None):
    """Reclaim disk space on rejected/superseded rounds by removing raw PNG frames/preview/tmp while keeping mp4/code/notes."""
    rdir = os.path.join(W, "rounds", round_name)
    for sub in ("out/frames", "out/preview", "tmp"):
        p = os.path.join(rdir, sub)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)
    for tmp in (os.path.join("/dev/shm/argus_tmp", round_name), os.path.join(W, "tmp", round_name)):
        shutil.rmtree(tmp, ignore_errors=True)        # its simulation bake (kept until now for gates / merges)
    if log_fn:
        log_fn(f"  [Disk Prune] Cleaned raw frames/tmp for superseded/rejected round {round_name} (kept video.mp4 & scripts).")


def wait_blender_settled(round_name, target_frames=240, max_wait=180):
    # max_wait 900 -> 180 s. The student's timeout is already its budget + 15 min; C24 vase g1's detached
    # Blender workers kept re-rendering 16 min past that deadline. The gate.sh budget rule must hold: what is not
    # finished ~3 min after the deadline is killed (a cut video is not judged).
    rdir = os.path.join(W, "rounds", round_name)
    fdir = os.path.join(rdir, "out", "frames")
    t0 = time.time()
    while time.time() - t0 < max_wait:
        pids = _round_pids(round_name)
        if not pids:
            break
        time.sleep(15)
    for pid in _round_pids(round_name):
        try:
            os.kill(pid, signal.SIGTERM)
        except Exception:
            pass
    time.sleep(3)
    for pid in _round_pids(round_name):
        try:
            os.kill(pid, signal.SIGKILL)
        except Exception:
            pass
    time.sleep(1)
    fs = load_clean_frames(fdir)
    mp4 = find_round_video(rdir) or os.path.join(rdir, "out", "video.mp4")
    if len(fs) >= 10:
        f_mtime = max(os.path.getmtime(p) for p in fs)
        if (not os.path.exists(mp4)) or os.path.getsize(mp4) < 10000 or os.path.getmtime(mp4) < f_mtime:
            first_name = os.path.basename(fs[0])
            num_start = int(os.path.splitext(first_name)[0])
            ext = os.path.splitext(first_name)[1]
            digits = len(os.path.splitext(first_name)[0])
            subprocess.run(
                [
                    "ffmpeg", "-y", "-framerate", "24", "-start_number", str(num_start),
                    "-i", os.path.join(fdir, f"%0{digits}d{ext}"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", mp4,
                ],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
    # do NOT delete the round's TMPDIR here. This line removed every round's simulation bake the moment the
    # round settled, so no gate / merge could ever reuse its base's bake (argus/students/share_cache.sh found it empty in C24).
    # Caches of rejected / superseded rounds are removed in _prune_round_frames instead.
    return len(fs)


def _invoke_student(round_name, gpu, minutes):
    env = dict(os.environ)
    env.setdefault("OMP_NUM_THREADS", "16")
    if ACTIVE_BACKEND["runner"] == "codex":
        env.update(CH=ACTIVE_BACKEND["codex_home"], TMO=str(int((minutes + 10) * 60)))
        subprocess.run(["bash", os.path.join(SCRIPTS_DIR, ACTIVE_BACKEND["student_sh"]), round_name, str(gpu)], cwd=W, env=env)
    else:
        subprocess.run([config.PYTHON, os.path.join(STUDENTS_DIR, ACTIVE_BACKEND["student_py"]), round_name, str(gpu), str(minutes)], cwd=STUDENTS_DIR, env=env)


def _copy_feedback(diag_dir, dst_round_dir):
    if diag_dir and os.path.isdir(diag_dir):
        fb = os.path.join(dst_round_dir, "teacher_feedback")
        shutil.rmtree(fb, ignore_errors=True)
        os.makedirs(fb, exist_ok=True)
        for fn in ("hero_4k.jpg", "sheet.jpg", "detail.jpg", "diagnosis.md"):
            src = os.path.join(diag_dir, fn)
            if os.path.exists(src):
                shutil.copy2(src, os.path.join(fb, fn))



def retrieve_cards(task_text, k, exclude, log_fn):
    """Cross-task retrieval: choose transferable cards from every verified library on disk (one LLM call, no web)."""
    t0 = time.time(); pool, seen = [], set()
    for p in sorted(glob.glob(os.path.join(W, "argus_auto_runs", "*", "library", "skills.json"))):
        exp = p.split(os.sep)[-3]
        if any(x and x in exp for x in exclude):
            continue
        try:
            cards = json.load(open(p))
        except Exception:
            continue
        for c in cards:
            if not isinstance(c, dict) or c.get("name") in seen or "do" not in c:
                continue
            seen.add(c["name"]); c = dict(c); c["_src"] = exp; pool.append(c)
    menu = "\n".join(f"[{i}] {c['name']} (learned on {c['_src']}): fixes: {str(c.get('fixes', ''))[:220]} | when: {str(c.get('when', ''))[:160]}"
                     for i, c in enumerate(pool))
    prompt = f"""You select reusable, already verified skill cards for a NEW Blender video task.
TASK:
---
{task_text[:5000]}
---
CANDIDATE CARDS (each was verified on a different shot):
{menu}

Return JSON {{"picks": [{{"idx": <int>, "why": "<one line>"}}]}} with at most {k} cards whose technique clearly transfers to THIS task
(same physics / material / lighting / camera problem). Prefer general method cards; skip cards tied to another shot's props or set.
Return an empty list if nothing transfers."""
    try:
        js = llm_json(prompt, max_tokens=4000)
    except Exception as e:
        log_fn(f"[Retrieve] LLM selection failed: {e!r}"); return []
    picks = []
    for p in (js.get("picks") or [])[:k]:
        try:
            c = dict(pool[int(p["idx"])]); c["retrieved_why"] = p.get("why", ""); picks.append(c)
        except Exception:
            pass
    log_fn(f"[Retrieve] {len(picks)}/{len(pool)} cards picked in {time.time() - t0:.0f} s: " + "; ".join(f"{c['name']} <- {c['_src']}" for c in picks))
    return picks


def run_fresh_round(round_name, task_file, library_cards, gpu, minutes, target_frames, log_fn):
    rdir = os.path.join(W, "rounds", round_name)
    os.makedirs(rdir, exist_ok=True)
    shutil.copy2(task_file, os.path.join(rdir, "TASK_original.md"))
    t_txt = open(task_file).read()
    if library_cards:
        cards_md = "\n".join(format_card_md(c) for c in library_cards)
        t_txt += (
            "\n\n# Verified Argus v5 Skill Library (learned from mixed external sources & gated by Teacher)\n\n"
            "Check each card's `when:` precondition against your scene's t=0 initial state before applying it. "
            "Respect every `preserve:` rule and run every `check:` on your own scene/frames, reporting measurements in NOTES.md.\n\n" + cards_md
        )
    open(os.path.join(rdir, "TASK.md"), "w").write(t_txt)
    log_fn(f"Launching Fresh Student Round {round_name} ({ACTIVE_BACKEND['model']}) on GPU {gpu} with {len(library_cards)} verified cards ({minutes} min)...")
    _invoke_student(round_name, gpu, minutes)
    nf = wait_blender_settled(round_name, target_frames=target_frames)
    log_fn(f"Round {round_name} settled with {nf} frames.")
    return nf


def _share_cache(base_round, round_name, log_fn=None):
    """copy the base's simulation bake (its TMPDIR) to the new round (argus/students/share_cache.sh)."""
    try:
        r = subprocess.run(["bash", os.path.join(SCRIPTS_DIR, "share_cache.sh"), base_round, round_name],
                           capture_output=True, text=True, timeout=1800)
        line = (r.stdout.strip().splitlines() or ["SHARED_CACHE none"])[-1]
    except Exception as e:
        line = f"SHARED_CACHE none ({type(e).__name__})"
    if log_fn:
        log_fn(f"  [Cache] {base_round} -> {round_name}: {line}")
    return line


def cache_rule(line, minutes):
    """Same rule text as gate.sh step 5/6."""
    return (f"SIMULATION CACHE (read before any bake): {line}. This is a copy of the base attempt's complete bake; your $TMPDIR "
            f"is that copy and text paths were rewritten to it. If you do not change simulation inputs (sources, colliders, "
            f"domain, resolution, forces, seeds, fracture), do NOT re-bake. If you must, bake AT MOST ONCE for delivery at the "
            f"base's resolution and frame range (never raise resolution / substeps / particle counts here), after one short "
            f"timed test bake. HARD BUDGET: all frames inside ~{minutes} minutes; a cut video is not judged.")


def run_warm_round(base_round, round_name, task_file, library_cards, diag, gpu, minutes, target_frames, log_fn, sibling_win_notes=()):
    """Warm-start Consolidation merging the best gate scene + ALL sibling winning gate notes + remaining Teacher gaps."""
    bdir = os.path.join(W, "rounds", base_round)
    rdir = os.path.join(W, "rounds", round_name)
    shutil.rmtree(rdir, ignore_errors=True)
    shutil.copytree(bdir, rdir, symlinks=True)
    subprocess.run(["chmod", "-R", "u+w", os.path.join(rdir, "out")], stderr=subprocess.DEVNULL)
    for trash in ("_log", "teacher_feedback", "out/preview"):
        shutil.rmtree(os.path.join(rdir, trash), ignore_errors=True)
    for fn in ("student.log", "last_message.md"):
        p = os.path.join(rdir, fn)
        if os.path.exists(p):
            os.remove(p)
    subprocess.run(
        ["bash", "-c", f"grep -rlI --exclude-dir=out --exclude-dir=tmp --exclude-dir=_log 'rounds/{base_round}\\b' '{rdir}' 2>/dev/null | xargs -r sed -i 's#rounds/{base_round}\\b#rounds/{round_name}#g'"]
    )
    cache_line = _share_cache(base_round, round_name, log_fn)
    shutil.copy2(task_file, os.path.join(rdir, "TASK_original.md"))
    _copy_feedback(diag.get("diag_dir"), rdir)

    cards_md = "\n".join(format_card_md(c) for c in library_cards)
    pres_md = "\n".join(f"- {s}" for s in diag.get("preserved_strengths", [])) or "- Keep all already-working hero framing, lighting, and physics."
    fail_md = "\n".join(
        f"- **{f['id']}**: {f['symptom']}" + (f" *(Root cause: {f['code_root_cause']})*" if f.get("code_root_cause") else "")
        for f in diag.get("failures", [])
    )
    sibling_md = ""
    if sibling_win_notes:
        sibling_md = "\n## Sibling Winning Gate Breakthroughs To Merge Into This Base\n" + "\n\n".join(sibling_win_notes) + "\n"

    warm_task = f"""# Warm-Start Cinema Consolidation & Multi-Win Merge (Argus v5)

This folder is cloned from the current verified best attempt (`{base_round}`) for the task in `TASK_original.md`.
Do NOT rewrite working geometry/pipeline from scratch. FIRST inspect `teacher_feedback/diagnosis.md`, `teacher_feedback/hero_4k.jpg`, `teacher_feedback/sheet.jpg`, and `teacher_feedback/detail.jpg`!

## Preserved Strengths (DO NOT REGRESS)
{pres_md}

## Remaining Visual / Physics Gaps To Elevate Toward 5/5 Film Quality
{fail_md}
{sibling_md}
## Execution Rules (Time budget: ~{minutes} minutes)
1. Synergistically integrate ALL relevant verified skills below (plus any sibling gate breakthroughs above) on top of the existing working `make_scene.py`, elevating realism, lighting separation, atmosphere, material micro-detail, and physical legibility to feature-film 5/5 quality.
2. Render 3-4 diagnostic keyframes into `out/preview/`, run `{config.PYTHON} lookdev_inspect.py out/preview --out out/preview`, visually compare against `teacher_feedback/hero_4k.jpg`, and iterate at least once until the look-dev leap is unmistakable!
3. Render ALL {target_frames} frames on Cycles OPTIX GPU (`CUDA_VISIBLE_DEVICES`, >=48-64 samples with denoising, 4-6 parallel GPU workers), encode `out/video.mp4`, inspect final keyframes, verify `out/scene.blend` + `out/video.mp4`, and append a Consolidation section to `NOTES.md`.
4. {cache_rule(cache_line, minutes)}

# Verified Argus v5 Skill Library ({len(library_cards)} verified cards)

{cards_md}
"""
    open(os.path.join(rdir, "TASK.md"), "w").write(warm_task)
    log_fn(f"Launching Warm-Start Consolidation {round_name} (from {base_round}, {ACTIVE_BACKEND['model']}) on GPU {gpu} with {len(library_cards)} verified cards ({minutes} min)...")
    _invoke_student(round_name, gpu, minutes)
    nf = wait_blender_settled(round_name, target_frames=target_frames)
    log_fn(f"Warm Round {round_name} settled with {nf} frames.")
    return nf


def run_pareto_polish(base_gate, polish_name, task_file, card, verdict, preserved_strengths, gpu, minutes, target_frames, log_fn):
    """Pareto-Compositional Auto-Polish (Argus v5): rescues single-axis breakthroughs by feeding exact blind judge critique."""
    bdir = os.path.join(W, "rounds", base_gate)
    pdir = os.path.join(W, "rounds", polish_name)
    shutil.rmtree(pdir, ignore_errors=True)
    shutil.copytree(bdir, pdir, symlinks=True)
    subprocess.run(["chmod", "-R", "u+w", os.path.join(pdir, "out")], stderr=subprocess.DEVNULL)
    for trash in ("_log", "teacher_feedback", "out/preview"):
        shutil.rmtree(os.path.join(pdir, trash), ignore_errors=True)
    for fn in ("student.log", "last_message.md"):
        p = os.path.join(pdir, fn)
        if os.path.exists(p):
            os.remove(p)
    subprocess.run(
        ["bash", "-c", f"grep -rlI --exclude-dir=out --exclude-dir=tmp --exclude-dir=_log 'rounds/{base_gate}\\b' '{pdir}' 2>/dev/null | xargs -r sed -i 's#rounds/{base_gate}\\b#rounds/{polish_name}#g'"]
    )
    cache_line = _share_cache(base_gate, polish_name, log_fn)
    shutil.copy2(task_file, os.path.join(pdir, "TASK_original.md"))
    fb = os.path.join(pdir, "teacher_feedback")
    os.makedirs(fb, exist_ok=True)
    build_sheets(
        os.path.join(pdir, "out", "frames"),
        os.path.join(fb, "sheet.jpg"), os.path.join(fb, "detail.jpg"), out_hero=os.path.join(fb, "hero_4k.jpg"),
    )

    sc = verdict.get("scores", {})
    critiques = []
    for side in ("ab", "ba"):
        d = verdict.get(side) or {}
        for k in ("look", "motion", "task", "overall"):
            if isinstance(d.get(k), list) and len(d[k]) >= 2:
                critiques.append(f"- [{side}/{k}] {d[k][1]}")
    pres_md = "\n".join(f"- {s}" for s in preserved_strengths) or "- Preserve every working element of this scene."
    crit_md = "\n".join(critiques[:8])
    open(os.path.join(fb, "diagnosis.md"), "w").write(
        f"# Pareto Auto-Polish Brief ({base_gate})\n"
        f"Scores vs previous base: {json.dumps(sc)}\n\n"
        f"## What Already Won (MUST KEEP!)\n{pres_md}\n\n"
        f"## Exact Blind Judge Critique To Polish\n{crit_md}\n"
    )
    polish_task = f"""# Pareto Surgical Polish Pass (Argus v5)

This folder is cloned from `{base_gate}`, which ALREADY achieved a major breakthrough (scores: `{json.dumps(sc)}`) while applying skill card `{card['name']}`.
Do NOT discard the breakthrough or rebuild from scratch!
FIRST inspect `teacher_feedback/diagnosis.md`, `teacher_feedback/hero_4k.jpg`, `teacher_feedback/sheet.jpg`, and `teacher_feedback/detail.jpg`.

## Exact Critique To Fix Surgically
{crit_md}

## Rules (Time budget: ~{minutes} minutes)
1. Keep the breakthrough that already won.
2. Fix ONLY the specific localized flaw cited by the judge above; verify on 3-4 preview keyframes via `lookdev_inspect.py` before full render.
3. Render all {target_frames} frames on Cycles OPTIX GPU (`CUDA_VISIBLE_DEVICES`, >=48-64 samples with denoising, 4-6 parallel GPU workers), encode `out/video.mp4`, inspect final frames, and append a "Pareto Polish" note to `NOTES.md`.
4. {cache_rule(cache_line, minutes)}
"""
    open(os.path.join(pdir, "TASK.md"), "w").write(polish_task)
    log_fn(f"  [Pareto Auto-Polish] Launching surgical polish {polish_name} on top of breakthrough {base_gate} (scores={sc}, {minutes} min)...")
    _invoke_student(polish_name, gpu, minutes)
    nf = wait_blender_settled(polish_name, target_frames=target_frames)
    log_fn(f"  [Pareto Auto-Polish] {polish_name} settled with {nf} frames.")
    return nf


# wall clock. C11's runs were killed by the 3.5 h runner timeout mid-merge / mid-gate; every launch now
# checks that the student budget + judging still fits before it starts (--wall-min; 0 = no limit).
DEADLINE = [0.0]
STUDENT_GRACE = 15  # student.sh/gate.sh timeout is (budget + 15) min; C22 campfire gates used all of it (75 -> 90 min)
JUDGE_MIN = 10      # sheets + blind review + 2 pair judges + 2 key-event judges, typical 5-9 min
SEARCH_MIN = 25     # diagnosis + agentic search + audit, typical 12-22 min


def time_left_min():
    return float("inf") if not DEADLINE[0] else (DEADLINE[0] - time.time()) / 60.0


def fits(minutes, what, log_fn):
    left = time_left_min()
    if left >= minutes:
        return True
    log_fn(f"  [Wall Clock] skip {what}: needs ~{minutes:.0f} min, {left:.0f} min left")
    return False


def _should_adopt(verdict):
    if verdict.get('new_veto_failures'):
        return False
    # per-event check. A weak key event must visibly improve (key-event judge, both orders); a fine one
    # must not regress. C11: vase cards were adopted +2 for 'incremental material-detail gain' while the shatter stayed bad.
    if not KE.key_event_gate(verdict.get("key_event"))[0]:
        return False
    ov = verdict.get("overall", -2)
    sc = verdict.get("scores") or {}
    ca, cb = verdict.get("checks_a", 0), verdict.get("checks_b", 0)
    if cb < ca:
        return False
    if ov >= 1:
        return True
    # key event first. A weak key event that the key-event judge finds clearly better in BOTH orders (+2)
    # is adopted when the overall judge sees no regression (ov 0). C22 domino m1_g0: key event +2, overall 0 -> was REJECTED.
    ke = verdict.get("key_event") or {}
    if ov == 0 and ke.get("weak_base") and int(ke.get("score", 0)) >= 2 and (ke.get("defects_improved") or not ke.get("defect_check")) and min(sc.get(k, 0) for k in ("look", "motion", "task")) >= 0:
        return True
    if ov == 0 and cb > ca:
        return True
    axis_vals = [sc.get(k, 0) for k in ("look", "motion", "task")]
    if ov == 0 and sum(axis_vals) >= 2 and min(axis_vals) >= 0:
        return True
    return False


def _is_pareto_candidate(verdict):
    if verdict.get('new_veto_failures'):
        return False
    if int((verdict.get("key_event") or {}).get("score", 0)) < 0:
        return False        # made the key event worse: polishing the same card will not fix that
    sc = verdict.get("scores") or {}
    ca, cb = verdict.get("checks_a", 0), verdict.get("checks_b", 0)
    if cb < ca:
        return False
    axis_vals = [sc.get(k, 0) for k in ("look", "motion", "task")]
    if max(axis_vals) >= 2:
        return True
    if verdict.get("overall", -2) == 0 and max(axis_vals) >= 1 and min(axis_vals) < 0:
        return True
    return False


def run_gate_candidates(base_round, cand_cards, task_file, task_text, checks, diag, exp_dir, round_idx, gate_minutes, base_gpu, gate_parallel, chain_gates, pareto_polish, target_frames, log_fn):
    kept = []
    rejected_info = []
    gate_sh = ACTIVE_BACKEND["gate_sh"]
    cur_base = base_round
    cur_diag = diag
    step = 1 if chain_gates else max(1, gate_parallel)
    shared_gpu = step > 1 and len(set(GATE_GPUS or [base_gpu])) < step
    gate_env = dict(os.environ, OMP_NUM_THREADS="8" if shared_gpu else "16")

    def _finish_one(item, base_diag):
        j, card, tested_base, gname, gpu, p = item
        p.wait()
        nf = wait_blender_settled(gname, target_frames=target_frames)
        cname = card["name"]
        vdir = os.path.join(exp_dir, f"gate_r{round_idx}_g{j}_{cname[:20]}")
        if nf < int(0.95 * target_frames):
            # the student ran out of time (campfire: Mantaflow res raised to 192, 101/123 of 240 frames).
            # A cut video says nothing about the card -> no judge call, not adopted, flagged so the next search does not
            # treat the direction as a failed one.
            log_fn(f"  [Gate Incomplete] '{cname}' ({tested_base}->{gname}): {nf}/{target_frames} frames in budget -> REJECT as "
                   f"INCOMPLETE (card not judged; cost too high for the gate budget)")
            card["incomplete_frames"] = nf
            return j, False, card, tested_base, gname, -2, {}, 0, 0
        verdict = pair_judge_noref(
            task_text, checks, tested_base, gname, vdir,
            target_fix=card.get("fixes", ""),
            preserved_strengths=base_diag.get("preserved_strengths", []),
            key_event=base_diag.get("key_event"),
        )
        ov = verdict["overall"]
        sc = verdict.get("scores", {})
        ca, cb = verdict.get("checks_a", 0), verdict.get("checks_b", 0)
        adopt = _should_adopt(verdict)
        winner_round = gname
        card["key_event_score"] = int((verdict.get("key_event") or {}).get("score", 0))

        if pareto_polish and (not adopt) and _is_pareto_candidate(verdict) and fits(max(22, gate_minutes // 2) + STUDENT_GRACE + JUDGE_MIN, f"Pareto polish of '{cname}'", log_fn):
            log_fn(f"  [Gate Pareto Hit] '{cname}' ({gname}, {nf} fr): scores={sc} -> triggering 1-shot Pareto Auto-Polish!")
            pname = f"{gname}_p"
            nf_p = run_pareto_polish(
                gname, pname, task_file, card, verdict, base_diag.get("preserved_strengths", []),
                gpu=int(gpu), minutes=max(22, gate_minutes // 2), target_frames=target_frames, log_fn=log_fn,
            )
            pvdir = os.path.join(exp_dir, f"gate_r{round_idx}_g{j}p_{cname[:18]}")
            pverdict = pair_judge_noref(
                task_text, checks, tested_base, pname, pvdir,
                target_fix=card.get("fixes", ""),
                preserved_strengths=base_diag.get("preserved_strengths", []),
                key_event=base_diag.get("key_event"),
            )
            ov_p = pverdict["overall"]
            sc_p = pverdict.get("scores", {})
            ca_p, cb_p = pverdict.get("checks_a", 0), pverdict.get("checks_b", 0)
            adopt_p = _should_adopt(pverdict)
            log_fn(f"  [Pareto Verdict] '{cname}' ({tested_base}->{pname}, {nf_p} fr): checks {ca_p}->{cb_p}, scores={sc_p}, overall={ov_p:+d}, "
                   f"key_event: {KE.key_event_gate(pverdict.get('key_event'))[1]} -> {'ADOPT' if adopt_p else 'REJECT'}")
            if adopt_p:
                adopt, ov, sc, ca, cb, nf, winner_round = True, ov_p, sc_p, ca_p, cb_p, nf_p, pname
                card["key_event_score"] = int((pverdict.get("key_event") or {}).get("score", 0))
        else:
            status_str = "ADOPT" if adopt else "REJECT"
            log_fn(f"  [Gate Verdict] '{cname}' ({tested_base}->{gname}, {nf} fr): checks {ca}->{cb}, scores={sc}, overall={ov:+d}, "
                   f"key_event: {KE.key_event_gate(verdict.get('key_event'))[1]} -> {status_str}")
        return j, adopt, card, tested_base, winner_round, ov, sc, ca, cb

    for batch_start in range(0, len(cand_cards), step):
        batch = cand_cards[batch_start:batch_start + step]
        if not fits(gate_minutes + STUDENT_GRACE + JUDGE_MIN, f"gate batch {[c['name'] for c in batch]}", log_fn):
            break
        procs = []
        for idx, card in enumerate(batch):
            j = batch_start + idx
            gname = f"{base_round}_g{j}"
            card_file = os.path.join(exp_dir, f"search_r{round_idx}", f"card_{j}.md")
            os.makedirs(os.path.dirname(card_file), exist_ok=True)  # --seed-mode gate skips the search that creates it
            open(card_file, "w").write(format_card_md(card))
            # --gate-gpus spreads a batch over several GPUs (campfire: one Mantaflow gate per GPU); default = base GPU
            gpu = str(GATE_GPUS[idx % len(GATE_GPUS)]) if GATE_GPUS else str(base_gpu)
            cname = card["name"]
            fb_dir = cur_diag.get("diag_dir", "")
            log_fn(f"  [Gate Launch] Testing card '{cname}' on base '{cur_base}' -> {gname} on GPU {gpu} ({gate_minutes} min)...")
            if ACTIVE_BACKEND["runner"] == "codex":
                cmd = ["bash", os.path.join(SCRIPTS_DIR, gate_sh), cur_base, card_file, gname, gpu, ACTIVE_BACKEND["codex_home"], str(gate_minutes), fb_dir]
            elif gate_sh == "gate_ds.sh":
                cmd = ["bash", os.path.join(SCRIPTS_DIR, gate_sh), cur_base, card_file, gname, gpu, str(gate_minutes), fb_dir]
            else:
                cmd = ["bash", os.path.join(SCRIPTS_DIR, gate_sh), cur_base, card_file, gname, gpu, str(gate_minutes)]
            p = subprocess.Popen(cmd, cwd=W, env=gate_env)
            procs.append((j, card, cur_base, gname, gpu, p))

        if step > 1 and len(procs) > 1:
            with concurrent.futures.ThreadPoolExecutor(max_workers=len(procs)) as ex:
                results = sorted(ex.map(lambda it: _finish_one(it, cur_diag), procs), key=lambda x: x[0])
        else:
            results = [_finish_one(it, cur_diag) for it in procs]

        for j, adopt, card, tested_base, winner_round, ov, sc, ca, cb in results:
            if adopt:
                card["verified_on"] = winner_round
                card["gate_verdict"] = {"base": tested_base, "checks_before": ca, "checks_after": cb, "scores": sc, "pairwise_overall": ov,
                                        "key_event_score": card.get("key_event_score", 0)}
                axis_sum = sum((sc or {}).get(k, 0) for k in ("look", "motion", "task"))
                kept.append((card, winner_round, ov, cb, axis_sum))
                if chain_gates:
                    cur_base = winner_round
                    new_fb = os.path.join(exp_dir, f"diag_r{round_idx}_chain_{winner_round}")
                    os.makedirs(new_fb, exist_ok=True)
                    build_sheets(
                        os.path.join(W, "rounds", cur_base, "out", "frames"),
                        os.path.join(new_fb, "sheet.jpg"), os.path.join(new_fb, "detail.jpg"), out_hero=os.path.join(new_fb, "hero_4k.jpg"),
                    )
                    if os.path.exists(os.path.join(cur_diag.get("diag_dir", ""), "diagnosis.md")):
                        shutil.copy2(os.path.join(cur_diag["diag_dir"], "diagnosis.md"), os.path.join(new_fb, "diagnosis.md"))
                    cur_diag = dict(cur_diag, diag_dir=new_fb)
                    log_fn(f"  [Progressive Chain] Advancing active gate base -> {cur_base}!")
            else:
                info = {"name": card["name"], "fixes": card.get("fixes", ""), "scores": sc, "overall": ov}
                if card.get("incomplete_frames") is not None:
                    info = {"name": card["name"], "fixes": card.get("fixes", ""),
                            "result": f"NOT JUDGED: render incomplete ({card['incomplete_frames']}/{target_frames} frames in the gate budget). "
                                      f"The direction may be right; a retry must stay within the base's simulation/render cost."}
                rejected_info.append(info)
                _prune_round_frames(winner_round, log_fn=log_fn)
    return kept, cur_base, rejected_info


def materialize_task(task_path, exp_dir):
    """Task files in tasks/ may reference ${ARGUS_*} variables (asset dir, Blender path). Expand them into a concrete
    copy under the experiment dir; files without placeholders are used as-is (identical to the original behaviour)."""
    text = open(task_path).read()
    if "${ARGUS_" not in text:
        return task_path
    env = dict(os.environ)
    env.setdefault("ARGUS_ASSETS", os.path.join(W, "assets_scenes"))
    expanded = re.sub(r"\$\{(ARGUS_[A-Z0-9_]+)\}", lambda m: env.get(m.group(1), m.group(0)), text)
    os.makedirs(exp_dir, exist_ok=True)
    out = os.path.join(exp_dir, "task_" + os.path.basename(task_path))
    open(out, "w").write(expanded)
    return out


def dry_run(args, ready, why):
    """End-to-end walk through one Argus experiment without model calls, renders or students."""
    from argus.library.rubric_integration import runtime_rules
    from argus.teacher.common import DATA, read_json
    from argus.search import api_check
    exp_dir = os.path.join(W, "argus_auto_runs", args.exp)
    out = os.path.join(exp_dir, "dry_run")
    os.makedirs(out, exist_ok=True)
    say = lambda m: print(f"[dry-run] {m}", flush=True)
    say("configuration:\n" + config.describe())
    say(f"backend={args.backend} model={ACTIVE_BACKEND['model']} runner={ACTIVE_BACKEND['runner']} live_ready={ready} ({why})")
    task_text = open(args.task).read()
    target_frames = infer_target_frames(task_text)
    say(f"task={args.task} ({len(task_text)} chars) -> target_frames={target_frames}")

    # 1) checks: shared frozen rubric library (live run would add shot-specific rubrics found by search)
    shared = read_json(DATA / "rubric_library.json")
    rules = runtime_rules(shared["rules"])
    say(f"rubric library v{shared.get('version')}: {len(rules)} rules -> " +
        ", ".join(f"{r['id']}[{r['severity']}]" for r in rules))
    say("live run: run_check_first_search() would now search for shot-specific review criteria (skipped)")

    # 2) skill library
    lib_path = args.library or os.path.join(exp_dir, "library", "skills.json")
    library = json.load(open(lib_path)) if os.path.exists(lib_path) else []
    say(f"skill library {lib_path}: {len(library)} verified cards")
    issues = 0
    for c in library:
        c2 = api_check.check_cards([dict(c, do=list(c.get("do") or []))], log_fn=lambda m: say(m.strip()))[0]
        issues += len(c2.get("api_issues", []))
    say(f"offline Blender 4.5 API check over library cards: {issues} unknown names")

    # 3) round 0: the TASK.md a fresh student would receive
    t_txt = task_text
    if library:
        t_txt += ("\n\n# Verified Argus v5 Skill Library (learned from mixed external sources & gated by Teacher)\n\n"
                  "Check each card's `when:` precondition against your scene's t=0 initial state before applying it. "
                  "Respect every `preserve:` rule and run every `check:` on your own scene/frames, reporting measurements in NOTES.md.\n\n"
                  + "\n".join(format_card_md(c) for c in library))
    open(os.path.join(out, "TASK_r0.md"), "w").write(t_txt)
    r0 = args.seed_round or f"{args.exp}_r0"
    if ACTIVE_BACKEND["runner"] == "codex":
        student = ["bash", os.path.join(SCRIPTS_DIR, ACTIVE_BACKEND["student_sh"]), r0, str(args.gpu)]
    else:
        student = [config.PYTHON, os.path.join(STUDENTS_DIR, ACTIVE_BACKEND["student_py"]), r0, str(args.gpu), str(args.r0_min)]
    say(f"round 0 ({'seeded from ' + args.seed_round if args.seed_round else 'fresh'}): TASK.md -> {out}/TASK_r0.md; "
        f"student command: {' '.join(student)}")

    # 4) gates: one gate per candidate card (cards come from search in a live run)
    gate_sh = ACTIVE_BACKEND["gate_sh"]
    for j, card in enumerate(library[:max(1, args.gate_parallel)]):
        card_file = os.path.join(out, f"card_{j}.md")
        open(card_file, "w").write(format_card_md(card))
        gname = f"{r0}_g{j}"
        if ACTIVE_BACKEND["runner"] == "codex":
            cmd = ["bash", os.path.join(SCRIPTS_DIR, gate_sh), r0, card_file, gname, str(args.gpu), ACTIVE_BACKEND["codex_home"], str(args.gate_min), "<diag_dir>"]
        elif gate_sh == "gate_ds.sh":
            cmd = ["bash", os.path.join(SCRIPTS_DIR, gate_sh), r0, card_file, gname, str(args.gpu), str(args.gate_min), "<diag_dir>"]
        else:
            cmd = ["bash", os.path.join(SCRIPTS_DIR, gate_sh), r0, card_file, gname, str(args.gpu), str(args.gate_min)]
        say(f"gate {j} card '{card['name']}': {' '.join(cmd)}")
    say("live run: each gate round is judged (telemetry + rubric vetoes + blind review + substance check + pairwise judge); "
        "adopted cards are appended to library/skills.json, then a warm-start round merges the winners.")
    for name in ("student.sh", gate_sh):
        p = os.path.join(SCRIPTS_DIR, name)
        say(f"script {p}: {'ok' if os.path.isfile(p) else 'MISSING'}")
    say(f"DRY RUN COMPLETE -> {out}")


SEARCH_WARNING = (
    "NOTE: --mode search runs three web searches while the student works (15-min round 0 + three 8-min fix rounds; one task "
    "usually takes 50-60 min, a slow search can push it past an hour). For the fastest run reuse verified cards with --mode cards --library <skills.json> (about 40 min).")


def apply_mode(args, argv):
    """Two ways to run (12-11):
    cards  - use verified cards directly, no web search: round 0 with the --library / --cards cards (or --retrieve-k
             cards picked from earlier libraries), one short fix round kept only if the pair judge prefers it.
    search - (default) the same rounds, plus web searches that run WHILE the student works: one from the task text during
             round 0, its cards go into the fix round. Slower and less predictable; see SEARCH_WARNING."""
    given = lambda flag: any(a == flag or a.startswith(flag + "=") for a in argv)
    args.search = False  # both fast modes use the no-search round structure
    args.parallel_search = args.mode == "search"
    search = args.mode == "search"  # search: 15-min round 0 + three 8-min fix rounds, each overlapped with the next search
    if not given("--r0-min"):
        args.r0_min = 15 if search else 20
    if not given("--polish-min"):
        args.polish_min = 8 if search else 10
    if not given("--polish-rounds"):
        args.polish_rounds = 3 if search else 1
    if not args.library and not args.cards and not given("--retrieve-k"):
        args.retrieve_k = 4
    if args.mode == "search":
        print(SEARCH_WARNING, flush=True)


def main():
    global ACTIVE_BACKEND
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp")
    ap.add_argument("--task")
    ap.add_argument("--mode", choices=("cards", "search"), default="search",
                    help="cards: use verified cards directly, no web search (fastest, ~40 min). "
                         "search (default): same rounds plus web searches that run while the student works; may take "
                         "long (usually 50-60 min, can exceed an hour).")
    ap.add_argument("--cards", nargs="*", default=[],
                    help="extra card files (JSON lists) added to round 0 next to --library, e.g. a recipe card of an "
                         "accepted scene made by scripts/recipe_card.py")
    ap.add_argument('--rubric-only', metavar='ROUND', help='score delivered frames using the frozen rubric library; never render')
    ap.add_argument('--offline', action='store_true', help='rubric-only: require cached VLM decisions')
    ap.add_argument("--backend", choices=list(BACKENDS.keys()), default="astra_sub500")
    ap.add_argument("--gpu", type=int, default=0)
    ap.add_argument("--gate-parallel", type=int, default=3)
    ap.add_argument("--gate-gpus", default="",
                    help="comma list of GPUs for the parallel gates of a batch (e.g. 1,2: one gate per GPU); default = --gpu")
    ap.add_argument("--chain-gates", action=argparse.BooleanOptionalAction, default=False,
                    help="Progressive greedy gating (sequential) vs parallel multi-win gating")
    ap.add_argument("--warm-start", action=argparse.BooleanOptionalAction, default=True,
                    help="Warm-start Round r+1 from best verified round instead of rebuilding from scratch")
    ap.add_argument("--pareto-polish", action=argparse.BooleanOptionalAction, default=True,
                    help="Auto-polish gates with a single-axis breakthrough")
    ap.add_argument("--seed-round", default="",
                    help="Optional existing round name to clone as initial r0 (leave empty for strict zero-start)")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--r0-min", type=int, default=45)
    ap.add_argument("--gate-min", type=int, default=36)
    ap.add_argument("--improve-min", type=int, default=48)
    ap.add_argument("--wall-min", type=int, default=0,
                    help="wall-clock budget of the whole run in minutes (0 = none). Gates, Pareto polishes, merges and extra "
                         "rounds are only launched when their student budget + judging still fits (C22 11-29).")
    ap.add_argument("--dry-run", action="store_true",
                    help="no model calls, no students/renders: resolve config, load task + rubric/skill libraries, "
                         "write the TASK.md / gate cards that would be handed to students, print the commands. "
                         "Enabled automatically when the chosen backend has no endpoint/credential.")
    ap.add_argument("--no-codex-export", action="store_true",
                    help="do not export newly verified cards to Codex in this run, even if ARGUS_CODEX_SKILLS_DIR is set")
    ap.add_argument("--library", default="",
                    help="seed skill library (skills.json), e.g. examples/cases/<case>/skill_library/skills.json. "
                         "Live run: its verified cards are copied into the experiment library (if that is still empty) "
                         "and handed to the zero-start round-0 student. Dry-run: the library to show.")
    ap.add_argument("--search", action=argparse.BooleanOptionalAction, default=True,
                    help="--no-search: no web search at all. Uses the --library cards (and the review checks saved next to them in checks/verified_checks.json, if any): one round-0 student build with those cards, then stop. No gates, merges or extra rounds. Fastest way to reuse a library that was already searched and verified.")
    ap.add_argument("--polish-min", type=int, default=0,
                    help="--no-search: after round 0, one teacher diagnosis + a short fix round of this many minutes; "
                         "kept only if the blind pair judge prefers it")
    ap.add_argument("--polish-rounds", type=int, default=1,
                    help="number of fix rounds after round 0 (--mode search: 3; with --parallel-search, search k+1 runs during fix round k)")
    ap.add_argument("--retrieve-k", type=int, default=0,
                    help="pick up to K verified cards from every earlier run's library on disk (one LLM selection call, no web); "
                         "they go to round 0 like --library cards")
    ap.add_argument("--retrieve-exclude", default="",
                    help="comma-separated substrings: libraries of runs whose name contains one are skipped (leave-one-task-out)")
    ap.add_argument("--parallel-search", action="store_true",
                    help="--no-search: run the web card search from the task text WHILE round 0 builds; "
                         "the cards it finds go into the --polish-min round and join the library if that round is adopted")
    ap.add_argument("--seed-mode", choices=("round0", "gate"), default="round0",
                    help="how --library cards are used in a live run. round0: all cards go into the zero-start round-0 "
                         "student's brief. gate: round 0 is a plain zero-start round and the library cards are the "
                         "round-0 gate candidates (each tested alone on round 0, then merged 1-by-1) instead of searched "
                         "cards - the way the cards were verified originally. Use gate for heavy liquid shots, where "
                         "several cards at once overload a 48-min round 0 (C11 11-29: red_wine_pour timed out, static pour).")
    args = ap.parse_args()
    apply_mode(args, sys.argv[1:])
    global GATE_GPUS
    GATE_GPUS = [int(x) for x in args.gate_gpus.split(",") if x.strip() != ""]
    ACTIVE_BACKEND = BACKENDS[args.backend]
    blind_review.argus_auto.ACTIVE_BACKEND = blind_review.argus_auto.BACKENDS[args.backend]
    ready, why = config.backend_ready(ACTIVE_BACKEND, BACKENDS)
    if not ready and not args.dry_run and not (args.rubric_only and args.offline):
        print(f"[argus] backend '{args.backend}' is not usable: {why}. Falling back to --dry-run "
              "(configure it as described in README.md to run for real).", file=sys.stderr, flush=True)
        args.dry_run = True
    if args.task:
        args.task = materialize_task(args.task, os.path.join(W, "argus_auto_runs", args.exp or "_tasks"))
    if args.dry_run and not args.rubric_only:
        if not args.exp or not args.task:
            ap.error('--exp and --task are required unless --rubric-only is used')
        return dry_run(args, ready, why)
    if args.rubric_only:
        from argus.library.rubric_integration import single_report
        print(json.dumps(single_report(args.rubric_only, args.offline), indent=2, ensure_ascii=False))
        return
    if not args.exp or not args.task:
        ap.error('--exp and --task are required unless --rubric-only is used')
    exp_dir = os.path.join(W, "argus_auto_runs", args.exp)
    os.makedirs(os.path.join(exp_dir, "library"), exist_ok=True)
    log_path = os.path.join(exp_dir, "argus.log")

    log_lock = threading.Lock()

    def log_fn(msg):
        line = f"[{time.strftime('%F %T')}] {msg}"
        with log_lock:
            print(line, flush=True)
            with open(log_path, "a") as f:
                f.write(line + "\n")

    if args.no_codex_export:
        os.environ.pop("ARGUS_CODEX_SKILLS_DIR", None)
    task_text = open(args.task).read()
    target_frames = infer_target_frames(task_text)
    if args.wall_min > 0:
        DEADLINE[0] = time.time() + 60.0 * args.wall_min
    lib_path = os.path.join(exp_dir, "library", "skills.json")
    library = json.load(open(lib_path)) if os.path.exists(lib_path) else []
    seeded_cards = []
    if args.library and not library:
        # Re-use a verified library from an earlier run of this (or a similar) shot: the cards go into round 0.
        library = json.load(open(args.library))
        seeded_cards = list(library)
        library = [] if args.seed_mode == "gate" else library  # gate mode: cards must re-earn their place
        if library:
            json.dump(library, open(lib_path, "w"), indent=2, ensure_ascii=False)
            open(os.path.join(exp_dir, "library", "verified_library.md"), "w").write("\n".join(format_card_md(c) for c in library))
            codex_skills.maybe_export(library, args.exp, log_fn)
    for cf in args.cards:  # extra card files, e.g. a recipe card measured from an accepted scene
        extra = json.load(open(cf))
        extra = [extra] if isinstance(extra, dict) else extra
        names = {c["name"] for c in seeded_cards}
        seeded_cards += [c for c in extra if c.get("name") not in names]
    rejected_history = []

    if args.mode == "search":
        log_fn(SEARCH_WARNING)
    log_fn(f"=== ARGUS v5 START: mode={args.mode}, exp={args.exp}, wall_min={args.wall_min or 'none'}, backend={args.backend} ({ACTIVE_BACKEND['model']}), gpu={args.gpu}, gate_parallel={args.gate_parallel}, zero_start={not bool(args.seed_round)}, chain_gates={args.chain_gates}, warm_start={args.warm_start}, pareto_polish={args.pareto_polish}, rounds={args.rounds}, target_frames={target_frames} ===")
    if seeded_cards:
        log_fn(f"Seed skill library {args.library}: {len(seeded_cards)} verified cards -> "
               + ("round-0 gate candidates" if args.seed_mode == "gate" else "round 0 student"))
    if args.retrieve_k > 0:
        names = {c["name"] for c in seeded_cards}
        picked = [c for c in retrieve_cards(task_text, args.retrieve_k, [x for x in args.retrieve_exclude.split(",") if x], log_fn) if c["name"] not in names]
        seeded_cards += picked
        if args.seed_mode == "round0":
            library += [c for c in picked if c["name"] not in {x["name"] for x in library}]
            json.dump(library, open(lib_path, "w"), indent=2, ensure_ascii=False)
    if args.search:
        checks = run_check_first_search(task_text, exp_dir, log_fn)
    else:
        if not seeded_cards:
            log_fn("--no-search without --library: round 0 runs with no cards")
        ck_dst = os.path.join(exp_dir, "library", "checks", "verified_checks.json")
        ck_src = os.path.join(os.path.dirname(args.library), "checks", "verified_checks.json") if args.library else ""
        if ck_src and os.path.exists(ck_src) and not os.path.exists(ck_dst):
            os.makedirs(os.path.dirname(ck_dst), exist_ok=True); shutil.copy2(ck_src, ck_dst)
        checks = json.load(open(ck_dst)) if os.path.exists(ck_dst) else []
        log_fn(f"No-search mode: {len(seeded_cards)} library cards, {len(checks)} saved checks; no web search, gates or merges.")

    bg_search, bg_thread = {}, None
    if not args.search and args.parallel_search:
        pseudo = {"failures": [{"id": "F0", "symptom": "Hardest visual/physics goals of the task (round 0 not built yet): " + task_text[:900]}],
                  "search_mode": "method", "preserved_strengths": [], "visual_quality_1_to_5": 1}

        def _bg_search():
            t0 = time.time()
            try:
                bg_search["cards"] = search_mixed_sources_for_failures(task_text, pseudo, exp_dir, 0, log_fn,
                                                                       existing_skill_names=[c["name"] for c in seeded_cards])
            except Exception as e:
                log_fn(f"[Parallel search] failed: {e!r}"); bg_search["cards"] = []
            log_fn(f"[Parallel search] {len(bg_search['cards'])} cards in {(time.time() - t0) / 60:.1f} min (ran during round 0)")
        bg_thread = threading.Thread(target=_bg_search, daemon=True); bg_thread.start()

    best_round = f"{args.exp}_r0"
    r0_dir = os.path.join(W, "rounds", best_round)
    if args.seed_round and not find_round_video(r0_dir):
        sdir = os.path.join(W, "rounds", args.seed_round)
        shutil.rmtree(r0_dir, ignore_errors=True)
        shutil.copytree(sdir, r0_dir, symlinks=True)
        subprocess.run(["chmod", "-R", "u+w", os.path.join(r0_dir, "out")], stderr=subprocess.DEVNULL)
        subprocess.run(
            ["bash", "-c", f"grep -rlI --exclude-dir=out --exclude-dir=tmp --exclude-dir=_log 'rounds/{args.seed_round}\\b' '{r0_dir}' 2>/dev/null | xargs -r sed -i 's#rounds/{args.seed_round}\\b#rounds/{best_round}#g'"]
        )
        _share_cache(args.seed_round, best_round, log_fn)   # also rewrites the seed's hard-coded TMPDIR paths
        log_fn(f"Seeded {best_round} from existing round {args.seed_round}.")
    elif not find_round_video(r0_dir):
        run_fresh_round(best_round, args.task, seeded_cards if (args.seed_mode == "round0" or not args.search) else [], gpu=args.gpu, minutes=args.r0_min, target_frames=target_frames, log_fn=log_fn)
    if not args.search and args.polish_min > 0:
        # Fix rounds: round k gets the cards of search k (search 1 = the parallel search during round 0); with
        # --parallel-search, search k+1 runs WHILE fix round k works, targeted at the diagnosis before round k.
        # Cards join the library only when the round that used them is adopted by the blind pair judge.
        cards_next = []
        if bg_thread is not None:
            bg_thread.join(timeout=max(60.0, (time_left_min() - args.polish_min - STUDENT_GRACE) * 60.0))
            cards_next = bg_search.get("cards") or []
        for k in range(1, max(1, args.polish_rounds) + 1):
            if not fits(args.polish_min + STUDENT_GRACE + JUDGE_MIN, f"fix round {k}", log_fn):
                break
            diag = teacher_diagnose(best_round, task_text, checks, exp_dir, k - 1, log_fn)
            if diag.get("solved") and diag.get("all_checks_passed") and diag.get("visual_quality_1_to_5", 0) >= 5:
                log_fn(f"[Fix {k}] {best_round} already 5/5; stop.")
                break
            nxt, th = {}, None
            if args.parallel_search and k < args.polish_rounds:
                def _next_search(d=diag, k=k, used=tuple(c["name"] for c in seeded_cards + library + cards_next)):
                    t0 = time.time()
                    try:
                        nxt["cards"] = search_mixed_sources_for_failures(task_text, d, exp_dir, k, log_fn, existing_skill_names=list(used))
                    except Exception as e:
                        log_fn(f"[Search {k + 1}] failed: {e!r}"); nxt["cards"] = []
                    log_fn(f"[Search {k + 1}] {len(nxt['cards'])} cards in {(time.time() - t0) / 60:.1f} min (ran during fix round {k})")
                th = threading.Thread(target=_next_search, daemon=True); th.start()
            pol = f"{args.exp}_r0_p{k}"
            run_warm_round(best_round, pol, args.task, seeded_cards + cards_next, diag, args.gpu, args.polish_min, target_frames, log_fn)
            fix = "; ".join(f.get("symptom", "")[:160] for f in diag.get("failures", [])[:3])
            verdict = pair_judge_noref(task_text, checks, best_round, pol, os.path.join(exp_dir, f"polish{k}_cmp"),
                                       target_fix=fix, preserved_strengths=diag.get("preserved_strengths", []))
            if _should_adopt(verdict):
                log_fn(f"[Fix {k}] ACCEPTED {pol} over {best_round} (overall={verdict.get('overall')}, scores={verdict.get('scores')}); "
                       f"{len(cards_next)} searched cards verified")
                best_round = pol
                if cards_next:
                    library += cards_next; json.dump(library, open(lib_path, "w"), indent=2, ensure_ascii=False)
            else:
                log_fn(f"[Fix {k}] REJECTED {pol} (overall={verdict.get('overall')}, scores={verdict.get('scores')}); keeping {best_round}")
            if th is not None:
                th.join(timeout=max(30.0, (time_left_min() - args.polish_min - STUDENT_GRACE) * 60.0))
            cards_next = nxt.get("cards") or []
    if not args.search:
        log_fn(f"=== ARGUS v5.5 COMPLETE (no-search): BEST ROUND = {best_round}, VERIFIED SKILLS = {len(seeded_cards)}, VERIFIED CHECKS = {len(checks)} ===")
        return

    force_next_mode = None
    for r in range(args.rounds):
        if r > 0 and not fits(SEARCH_MIN + args.gate_min + STUDENT_GRACE + JUDGE_MIN, f"round {r}", log_fn):
            break
        diag = teacher_diagnose(best_round, task_text, checks, exp_dir, r, log_fn)
        if diag.get("solved") and diag.get("all_checks_passed") and diag.get("visual_quality_1_to_5", 0) >= 5:
            log_fn(f"Task fully solved at {best_round} (5/5 Cinema Quality)! Stopping early.")
            break

        if r == 0 and seeded_cards and args.seed_mode == "gate":
            cand_cards = [dict(c) for c in seeded_cards]
            log_fn(f"Round 0 gate candidates = {len(cand_cards)} seed-library cards (no search): {[c['name'] for c in cand_cards]}")
        else:
            cand_cards = search_mixed_sources_for_failures(
                task_text, diag, exp_dir, r, log_fn,
                existing_skill_names=[c["name"] for c in library],
                rejected_cards=rejected_history,
                force_mode=force_next_mode,
            )
        force_next_mode = None
        if not cand_cards:
            log_fn(f"No valid candidate cards produced at round {r}; stopping.")
            break

        kept_tuples, chained_best, rej = run_gate_candidates(
            best_round, cand_cards, args.task, task_text, checks, diag, exp_dir, r,
            args.gate_min, args.gpu, args.gate_parallel, args.chain_gates, args.pareto_polish, target_frames, log_fn,
        )
        rejected_history.extend(rej)
        if not kept_tuples:
            log_fn(f"0/{len(cand_cards)} candidate cards passed Teacher Gate at round {r}; pivoting to deeper 'method' search next round.")
            force_next_mode = "method"
            continue

        for card, _, _, _, _ in kept_tuples:
            library.append(card)
        json.dump(library, open(lib_path, "w"), indent=2, ensure_ascii=False)
        open(os.path.join(exp_dir, "library", "verified_library.md"), "w").write("\n".join(format_card_md(c) for c in library))
        codex_skills.maybe_export(library, args.exp, log_fn)

        # Rank winning gates by (checks_after, overall, axis_sum)
        # the key-event improvement ranks before the overall vote
        ranked_wins = sorted(kept_tuples, key=lambda x: (x[3], x[0].get("key_event_score", 0), x[2], x[4]), reverse=True)
        best_after_gates = chained_best if args.chain_gates else ranked_wins[0][1]
        log_fn(f"Library updated: now holds {len(library)} verified skills! Best after gating = {best_after_gates} (from {len(kept_tuples)} adopted gates)")

        best_round = best_after_gates

        # Argus v5.5 Incremental 1-by-1 Surgical Merge (replaces risky big-bang multi-card consolidation!)
        if not args.chain_gates and len(ranked_wins) > 1:
            log_fn(f"=== Incremental 1-by-1 Surgical Merge of {len(ranked_wins) - 1} runner-up winning card(s) onto {best_round} ===")
            for mi, (m_card, m_wround, m_ov, m_cb, m_asum) in enumerate(ranked_wins[1:], start=1):
                merge_name = f"{args.exp}_r{r}_m{mi}"
                if not fits(args.gate_min + STUDENT_GRACE + JUDGE_MIN + 6, f"merge {mi} ('{m_card['name']}')", log_fn):
                    break
                m_diag = teacher_diagnose(best_round, task_text, checks, exp_dir, f"{r}_premerge_{mi}", log_fn)
                if m_diag.get("solved") and m_diag.get("all_checks_passed") and m_diag.get("visual_quality_1_to_5", 0) >= 5:
                    log_fn(f"Champion {best_round} already reached 5/5! Skipping remaining merges.")
                    break
                m_card_file = os.path.join(exp_dir, f"search_r{r}", f"merge_card_{mi}.md")
                # Append concise tail of runner-up winning NOTES so student sees what exact change worked
                tail = ""
                np_path = os.path.join(W, "rounds", m_wround, "NOTES.md")
                if os.path.exists(np_path):
                    tail = "\n\n### Reference Notes From Winning Sibling Gate\n" + open(np_path, errors="ignore").read().strip()[-1000:] + "\n"
                open(m_card_file, "w").write(format_card_md(m_card) + tail)
                gate_sh = ACTIVE_BACKEND["gate_sh"]
                fb_dir = m_diag.get("diag_dir", "")
                log_fn(f"  [Incremental Merge {mi}] Applying '{m_card['name']}' onto '{best_round}' -> {merge_name} on GPU {args.gpu} ({args.gate_min} min)...")
                if ACTIVE_BACKEND["runner"] == "codex":
                    cmd = ["bash", os.path.join(SCRIPTS_DIR, gate_sh), best_round, m_card_file, merge_name, str(args.gpu), ACTIVE_BACKEND["codex_home"], str(args.gate_min), fb_dir]
                else:
                    cmd = ["bash", os.path.join(SCRIPTS_DIR, gate_sh), best_round, m_card_file, merge_name, str(args.gpu), str(args.gate_min), fb_dir]
                subprocess.run(cmd, cwd=W, env=dict(os.environ, OMP_NUM_THREADS="16"))
                nf_m = wait_blender_settled(merge_name, target_frames=target_frames)
                cmp_dir = os.path.join(exp_dir, f"merge_cmp_{best_round}_vs_{merge_name}")
                verdict = pair_judge_noref(task_text, checks, best_round, merge_name, cmp_dir, target_fix=m_card.get("fixes", ""), preserved_strengths=m_diag.get("preserved_strengths", []), key_event=m_diag.get("key_event"))
                ov_m, sc_m = verdict["overall"], verdict.get("scores", {})
                ca_m, cb_m = verdict.get("checks_a", 0), verdict.get("checks_b", 0)
                if _should_adopt(verdict):
                    log_fn(f"  [Incremental Merge {mi}] ACCEPTED {merge_name} over {best_round} (checks {ca_m}->{cb_m}, scores={sc_m}, overall={ov_m:+d}, {nf_m} fr)!")
                    best_round = merge_name
                else:
                    log_fn(f"  [Incremental Merge {mi}] REJECTED {merge_name} (checks {ca_m}->{cb_m}, scores={sc_m}, overall={ov_m:+d}); keeping {best_round}.")
                    _prune_round_frames(merge_name, log_fn=log_fn)
                _prune_round_frames(m_wround, log_fn=log_fn)

    log_fn(f"=== ARGUS v5.5 COMPLETE: BEST ROUND = {best_round}, VERIFIED SKILLS = {len(library)}, VERIFIED CHECKS = {len(checks)} ===")


if __name__ == "__main__":
    main()
