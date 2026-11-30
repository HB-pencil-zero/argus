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
- Slow motion / retime: if the code summary shows simulation time remapped to frames (retime knots, time_scale keys, np.interp
  of sim frames), check the rate: it must not DROP while the object is still in the air before contact (that makes the object
  decelerate mid-fall = hover). Real slow motion is one constant rate, or a ramp that starts at/after contact. If the motion sheet
  shows hover/drift and the code has such a remap, name the remap as the `code_root_cause` of the key-event failure.
  A remap that starts SLOW and speeds up mid-air (monotone cubic / ease-in) also breaks it: the object drifts out at almost constant
  height, then drops (MEASURED gravity ramp > 1.6) - one constant rate across the whole flight is the fix.
- Camera on the key event (Claude C24): a camera that descends / tilts WITH the falling object keeps it at the same screen height,
  so the fall reads as floating even when the physics is right. Real slow-motion destruction is shot locked-off (or with a slow
  move that does not follow the fall) so the object visibly crosses the frame toward the floor.
- Break ending: a real dropped vase/bowl usually leaves its thick base / lower bowl as one big standing or rocking remnant among
  smaller shards; pieces settle within a few bounces - debris that jumps up again long after the impact (a 2nd burst) is a defect.
- Fire (Claude C24): the fire is the subject: opaque, bright yellow-orange core with separate licking tongues that change every
  frame, tall enough to read (MEASURED flame height), sparks sparse and in short bursts (MEASURED embers/frame), logs dark/charred
  with glowing cracks, not lit white. MEASURED defects come first and are decided by the numbers.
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
For EACH known defect above (same order) say how visible it still is in A and in B: "kept" (still clearly there), "reduced"
(visibly smaller / shorter, but still there), "gone" (no longer seen), "worse" (more visible than in the current best). Judge each from
the frames, not from the candidate's overall quality: a new nice detail does not reduce an unrelated defect.
Return JSON: {{"winner": "A"|"B"|"same", "why": "concrete frame-referenced reason", "a_defects": ["..."], "b_defects": ["..."],
"known_a": ["kept"|"reduced"|"gone"|"worse", ...one per known defect], "known_b": [...one per known defect]}}"""

_RANK = {"worse": -1, "kept": 0, "reduced": 1, "gone": 2}


def _known(v, key, n):
    raw = (v or {}).get(key) or []
    out = [_RANK.get(str(x).strip().lower(), 0) for x in raw][:n]
    return out + [0] * (n - len(out)), len(raw) >= n


def defect_progress(ab, ba, n_defects):
    """Per known defect: did the CANDIDATE (B in ab, A in ba) reduce it vs the base, in both orders? -> (improved_ids, regressed_ids, ok)."""
    if n_defects <= 0:
        return [], [], False
    b1, ok1 = _known(ab, "known_b", n_defects)
    a1, _ = _known(ab, "known_a", n_defects)
    b2, ok2 = _known(ba, "known_a", n_defects)     # ba: the candidate is shown first (A)
    a2, _ = _known(ba, "known_b", n_defects)
    improved = [i + 1 for i in range(n_defects) if b1[i] > a1[i] and b2[i] > a2[i]]
    regressed = [i + 1 for i in range(n_defects) if b1[i] < a1[i] or b2[i] < a2[i]]
    return improved, regressed, (ok1 and ok2)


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
    n_def = len(ke.get("defects") or [])
    improved, regressed, complete = defect_progress(ab, ba, n_def)
    res = {"score": score, "weak_base": bool(ke.get("weak")), "window": win, "key_event": ke.get("name", ""),
           "n_defects": n_def, "defects_improved": improved, "defects_regressed": regressed, "defect_check": complete,
           "ab": ab, "ba": ba}
    json.dump(res, open(os.path.join(out_dir, "key_event_verdict.json"), "w"), indent=2, ensure_ascii=False)
    return res


def key_event_gate(ke_verdict):
    """(ok, reason). Weak key event: B must win at least one order and lose none (score >= +1). Otherwise: no regression."""
    if not ke_verdict or ke_verdict.get("skipped"):
        return True, "no key-event evidence"
    s = int(ke_verdict.get("score", 0))
    imp, reg = ke_verdict.get("defects_improved") or [], ke_verdict.get("defects_regressed") or []
    per_defect = bool(ke_verdict.get("defect_check")) and int(ke_verdict.get("n_defects", 0)) > 0
    if ke_verdict.get("weak_base"):
        if not per_defect:
            return (s >= 1), f"key event weak in base -> needs a visible key-event improvement (score {s:+d}, need >= +1)"
        # Claude C22 11-29 (after watching the C22 vase run): the key-event judge preferred a candidate (+2) for a new
        # rotation while writing that the main defect (weightless hover f53-101) was still there -> nothing named was fixed.
        # Now a weak key event needs score >= +1 AND >= 1 known defect reduced in BOTH orders AND none made worse.
        ok = s >= 1 and bool(imp) and not reg
        return ok, (f"key event weak in base -> needs score >= +1 and a known defect reduced in both orders, none worse "
                    f"(score {s:+d}, reduced {imp or 'none'}, worse {reg or 'none'} of {ke_verdict.get('n_defects')})")
    if per_defect and reg:
        return False, f"key event ok in base -> known defect(s) {reg} made worse"
    return (s >= 0), f"key event ok in base -> must not regress (score {s:+d}, need >= 0)"


_HOVER_WORDS = ("hover", "suspend", "drift", "float", "weightless", "glid", "weight", "decelerat", "slow fall", "mid-air", "mid air")


def apply_fall_measure(ke_v, key_event, fc_a, fc_b, worst):
    """Claude C22 11-29: overrule the LLM on gravity with the measured fall (teacher/fall_check.py).
    For every known defect about hover / drift / weight (and the MEASURED defect itself) the candidate counts as
    'reduced' only if its measured fall is clearly closer to free fall (score x1.5 or no longer flagged), and as
    'worse' if the measured fall got worse (score x0.8). C22 vase g1: judge 'hover reduced' in both orders while the
    vase held at pedestal height longer -> now decided by the numbers."""
    if not ke_v or not fc_a or not fc_a.get("flag"):
        return ke_v
    defects = (key_event or {}).get("defects") or []
    idx = [i + 1 for i, d in enumerate(defects) if str(d).startswith("MEASURED in scene.blend") or (not str(d).startswith("MEASURED fire") and any(w in str(d).lower() for w in _HOVER_WORDS))]
    sa, sb = worst(fc_a), worst(fc_b) if fc_b else None
    better = fc_b is not None and not fc_b.get("skipped") and (not fc_b.get("flag") or (sa is not None and sb is not None and sb >= 1.5 * sa))
    worse = sa is not None and sb is not None and sb < 0.8 * sa
    imp = [i for i in (ke_v.get("defects_improved") or []) if i not in idx]
    reg = [i for i in (ke_v.get("defects_regressed") or []) if i not in idx]
    if better:
        imp += idx
    if worse:
        reg += idx
    ke_v["defects_improved"], ke_v["defects_regressed"] = sorted(set(imp)), sorted(set(reg))
    ke_v["fall_measure"] = {"base": fc_a.get("summary"), "cand": (fc_b or {}).get("summary"), "base_score": sa, "cand_score": sb,
                            "gravity_defects": idx, "measured_better": better, "measured_worse": worse}
    return ke_v


def apply_fire_measure(ke_v, key_event, fx_a, fx_b, compare):
    """Claude C24 11-29: decide every MEASURED fire[kind] defect from the numbers (teacher/fire_check.py), like
    apply_fall_measure does for gravity: reduced/gone -> improved, worse -> regressed, whatever the LLM wrote."""
    if not ke_v or not fx_a or fx_a.get("skipped") or not fx_a.get("defects"):
        return ke_v
    defects = (key_event or {}).get("defects") or []
    st = compare(fx_a, fx_b) if fx_b else {}
    imp, reg = list(ke_v.get("defects_improved") or []), list(ke_v.get("defects_regressed") or [])
    for i, d in enumerate(defects, 1):
        m = re.match(r"MEASURED fire\[(\w+)\]", str(d))
        if not m:
            continue
        imp, reg = [x for x in imp if x != i], [x for x in reg if x != i]
        s = st.get(m.group(1), "kept")
        if s in ("reduced", "gone"):
            imp.append(i)
        elif s == "worse":
            reg.append(i)
    ke_v["defects_improved"], ke_v["defects_regressed"] = sorted(set(imp)), sorted(set(reg))
    ke_v["fire_measure"] = {"base": fx_a.get("summary"), "cand": (fx_b or {}).get("summary"), "status": st}
    return ke_v
