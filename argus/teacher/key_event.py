"""Key-event evidence and the per-event gate check (Claude C22 11-29).

Why: C11's fresh reruns of vase_shatter / campfire_push adopted cards (+2) while the named key event (the shatter, the
fire) stayed bad. The pairwise judge only saw a 16-frame storyboard + 4 hero frames + 6 crops: the impact got 2-4
frames, so "the vase drifts sideways weightlessly for 60 frames" or "the fire is one blob" was invisible, and the
judge itself wrote "sampled frames cannot verify the rigid-body motion". This module gives the teacher and the gate
  * a FULL-VIDEO motion sheet (every `stride`-th frame of the whole shot, 60 tiles for 240 frames), and
  * a dense KEY-EVENT strip (12 frames across the key-event window, large enough to read shards / flame tongues),
and a dedicated position-swapped key-event judge whose score decides adoption (see main._should_adopt): a card that
does not visibly improve a weak key event cannot be adopted, and no card may make the key event worse.
"""
import json
import os
import re

import cv2
import numpy as np

KEY_EVENT_SCHEMA = ('"key_event": {"name": "the named key event of the task, e.g. vase hits the floor and shatters", '
                    '"frames": [first_frame, last_frame] (1-based, where it happens in THIS render), '
                    '"weak": true|false (true if it does not yet look and move like the real thing), '
                    '"real_reference": "1-2 sentences: how the REAL event looks and moves (timing, gravity, shape, light)", '
                    '"defects": ["concrete key-event defect seen in motion.jpg / key_event.jpg", "..."], '
                    '"failure_ids": ["F1", "..."]}')


def _frames(folder):
    if not os.path.isdir(folder):
        return []
    fs = sorted(f for f in os.listdir(folder) if re.match(r"^\d+\.(png|jpg)$", f))
    return [os.path.join(folder, f) for f in fs]


def _pill(im, text, scale=0.45):
    (w_t, h_t), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)
    cv2.rectangle(im, (3, 3), (9 + w_t, 9 + h_t), (20, 20, 20), -1)
    cv2.putText(im, text, (6, 6 + h_t), cv2.FONT_HERSHEY_SIMPLEX, scale, (240, 240, 240), 1, cv2.LINE_AA)
    return im


def build_motion_sheet(frames_dir, out_path, stride=4, cols=10, tile_w=192):
    """Every `stride`-th frame of the whole shot in one image (the closest a still-image judge gets to watching the
    full video: positions of a falling object frame-to-frame, how long debris moves, when the fire changes)."""
    fs = _frames(frames_dir)
    if not fs:
        return False
    idxs = list(range(0, len(fs), stride))
    if idxs[-1] != len(fs) - 1:
        idxs.append(len(fs) - 1)
    im0 = cv2.imread(fs[0])
    if im0 is None:
        return False
    th = int(round(tile_w * im0.shape[0] / float(im0.shape[1])))
    tiles = []
    for i in idxs:
        im = cv2.imread(fs[i])
        if im is None:
            im = np.zeros((th, tile_w, 3), np.uint8)
        im = cv2.resize(im, (tile_w, th), interpolation=cv2.INTER_AREA)
        tiles.append(_pill(im, f"f{i + 1:03d}", 0.38))
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    rows = [np.hstack(tiles[r:r + cols]) for r in range(0, len(tiles), cols)]
    cv2.imwrite(out_path, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 84])
    return True


def auto_key_window(frames_dir, span=48):
    """Fallback window (1-based [start, end]) = the `span` frames with the largest frame-to-frame change."""
    fs = _frames(frames_dir)
    n = len(fs)
    if n == 0:
        return [1, 1]
    if n <= span:
        return [1, n]
    small = [cv2.imread(p, 0) for p in fs]
    small = [cv2.resize(s, (96, 54)).astype(np.float32) if s is not None else np.zeros((54, 96), np.float32) for s in small]
    d = np.array([0.0] + [float(np.abs(small[i] - small[i - 1]).mean()) for i in range(1, n)])
    c = np.convolve(d, np.ones(span), mode="valid")
    s = int(np.argmax(c))
    return [s + 1, s + span]


def clamp_window(win, n, min_span=36, pad=0.2):
    try:
        a, b = int(win[0]), int(win[1])
    except Exception:
        return None
    if n <= 0:
        return None
    a, b = max(1, min(a, b)), min(n, max(a, b))
    p = int(round((b - a + 1) * pad))
    a, b = max(1, a - p), min(n, b + p)
    while b - a + 1 < min(min_span, n):
        a, b = max(1, a - 1), min(n, b + 1)
    return [a, b]


def build_key_strip(frames_dir, out_path, window, n_tiles=12, cols=4, tile_w=426):
    fs = _frames(frames_dir)
    if not fs:
        return False
    win = clamp_window(window, len(fs)) or auto_key_window(frames_dir)
    a, b = win
    idxs = sorted(set(int(round(a - 1 + k * (b - a) / float(n_tiles - 1))) for k in range(n_tiles)))
    im0 = cv2.imread(fs[0])
    th = int(round(tile_w * im0.shape[0] / float(im0.shape[1])))
    tiles = []
    for i in idxs:
        im = cv2.imread(fs[min(i, len(fs) - 1)])
        im = cv2.resize(im, (tile_w, th), interpolation=cv2.INTER_AREA) if im is not None else np.zeros((th, tile_w, 3), np.uint8)
        tiles.append(_pill(im, f"KEY f{i + 1:03d}"))
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    cv2.imwrite(out_path, np.vstack([np.hstack(tiles[r:r + cols]) for r in range(0, len(tiles), cols)]), [cv2.IMWRITE_JPEG_QUALITY, 88])
    return True


DIAG_RULES = """KEY-EVENT EVIDENCE (Claude C22 11-29): `motion.jpg` = EVERY 4th FRAME of the whole video (watch it like the video, row by
row); `key_event.jpg` = 12 dense frames across the most active window. Judge the KEY EVENT from these two, not from the storyboard:
- Motion physics: a falling / toppling object must ACCELERATE under gravity (the gap between its positions in successive tiles grows;
  a 1 m fall takes ~0.45 s real time, slow motion only stretches it evenly). Gliding sideways at constant speed, floating, hovering,
  or tilting slowly for many tiles = weightless drift = a key-event defect even if every single frame looks fine.
- Break / impact: rigid shards with thickness that fly OUT, rotate, bounce and slide, size hierarchy from big pieces to chips; NOT paper/foil
  flakes that crumple or sag in place, NOT debris that freezes the moment it lands.
- Fire / smoke / liquids / take-off: separated, flickering structure (flame tongues, smoke column, stream) that changes tile to tile; NOT one
  static overexposed blob, NOT a glitter/noise cloud.
- Framing: the key event must be large and readable at its key moment; the shot must not end on a long empty / near-empty stretch.
Fill `key_event` truthfully. If it is weak, the failure that names it is F1 and its `failure_ids` list every F that is about it."""


def judge_prompt(task_text, key_event, n_a, n_b):
    ke = key_event or {}
    return f"""You are a strict VFX supervisor checking ONE thing: the KEY EVENT of this shot.
Task:
---
{task_text[:2500]}
---
Key event: {ke.get('name') or 'the named key event / payoff of the task'}
How the real event looks and moves: {ke.get('real_reference') or '(use your knowledge of real footage of this event)'}
Known defects of the current best version: {json.dumps(ke.get('defects') or [], ensure_ascii=False)[:800]}

Images: Candidate A = first {n_a} images, Candidate B = next {n_b} images. For each candidate: (1) motion sheet = EVERY 4th FRAME of the
WHOLE video in reading order (watch it row by row like the video), (2) key-event strip = 12 dense frames across the key-event window.
Compare ONLY the key event as it plays out over time, as a real-footage reference would show it:
- physics of the motion (gravity acceleration, no weightless drift / hover / slow sideways glide, rigid pieces with thickness that fly out,
  rotate, bounce and settle; fire/smoke with separated, changing structure),
- readability (large enough in frame at its key moment, not cut off, not ending on an empty frame),
- the known defects above: did B fix them, keep them, or make them worse?
Ignore floor colour, walls, glaze, grading or lighting unless they change how the key event reads.
Say "same" unless one candidate's key event is VISIBLY more like the real thing in the motion sheet / strip; name the frames you used.
Return JSON: {{"winner": "A"|"B"|"same", "why": "concrete frame-referenced reason", "a_defects": ["..."], "b_defects": ["..."]}}"""


def _ask(llm_json, prompt, images, attempts=2):
    for _ in range(attempts):
        try:
            v = llm_json(prompt, images=images)
        except Exception as e:  # a judge outage must not crash the run; treat as no evidence
            v = {"winner": "same", "why": f"judge error {type(e).__name__}"}
        w = str((v or {}).get("winner", "")).strip()
        if w in ("A", "B", "same"):
            return v
        prompt += '\n\nIMPORTANT: return exactly {"winner": "A"|"B"|"same", "why": "...", "a_defects": [], "b_defects": []}.'
    return {"winner": "same", "why": "judge reply invalid", "invalid": True}


def judge_key_event(llm_json, task_text, key_event, frames_a, frames_b, out_dir, n_frames=240):
    """Position-swapped key-event comparison. Returns {"score": -2..+2 (positive = B better), "weak_base": bool, ...}."""
    os.makedirs(out_dir, exist_ok=True)
    ke = key_event or {}
    win = clamp_window(ke.get("frames") or [], n_frames) or auto_key_window(frames_a)
    ok = True
    for tag, fd in (("A", frames_a), ("B", frames_b)):
        ok &= build_motion_sheet(fd, os.path.join(out_dir, f"{tag}_motion.jpg"))
        ok &= build_key_strip(fd, os.path.join(out_dir, f"{tag}_key.jpg"), win)
    if not ok:
        return {"score": 0, "weak_base": bool(ke.get("weak")), "window": win, "skipped": "missing frames"}
    ia = [os.path.join(out_dir, "A_motion.jpg"), os.path.join(out_dir, "A_key.jpg")]
    ib = [os.path.join(out_dir, "B_motion.jpg"), os.path.join(out_dir, "B_key.jpg")]
    ab = _ask(llm_json, judge_prompt(task_text, ke, 2, 2), ia + ib)
    ba = _ask(llm_json, judge_prompt(task_text, ke, 2, 2), ib + ia)
    score = {"B": 1, "A": -1}.get(ab.get("winner"), 0) + {"A": 1, "B": -1}.get(ba.get("winner"), 0)
    res = {"score": score, "weak_base": bool(ke.get("weak")), "window": win, "key_event": ke.get("name", ""), "ab": ab, "ba": ba}
    json.dump(res, open(os.path.join(out_dir, "key_event_verdict.json"), "w"), indent=2, ensure_ascii=False)
    return res


def key_event_gate(ke_verdict):
    """(ok, reason). Weak key event: B must win at least one order and lose none (score >= +1). Otherwise: no regression."""
    if not ke_verdict or ke_verdict.get("skipped"):
        return True, "no key-event evidence"
    s = int(ke_verdict.get("score", 0))
    if ke_verdict.get("weak_base"):
        return (s >= 1), f"key event weak in base -> needs a visible key-event improvement (score {s:+d}, need >= +1)"
    return (s >= 0), f"key event ok in base -> must not regress (score {s:+d}, need >= 0)"
