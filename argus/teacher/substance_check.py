"""Substance continuity & identity check (Claude C1, 2026-11-27).

Catches the defect class of the v6.3 cola "best": the poured stream is colourless while the same cola is brown in the glass,
i.e. ONE substance changes colour / opacity / material between places where it is physically continuous, or over time
without a visible cause, or does not look like the substance the brief names.

Rule provenance (pages read by Argus search, quotes verified in v64/c1/qc_search/pages.json):
- Film continuity / script supervision: "A continuity error in film occurs when there's an inconsistency in the story or visual
  elements from one scene to the next." (filmlifestyle.com/continuity-error-in-film) and "the level of liquid in a glass must
  remain consistent" (blog.studiovity.com/script-supervisor-role-in-film-production). Applied here within one continuous shot.
- VFX tech check: "Check that the overall look, CG lineup, colour grading ... are all matching up with the hero/reference shot."
  (keheka.com/tech-check-checklist)
- Physical allowance (why a thin stream may be LIGHTER but not a different colour / colourless): "Color liquids and tinted glass
  through absorption or volume color, not through the surface color, so thicker areas look deeper."
  (3dmodelingservice.com/material-and-texture-tips-for-realistic-renders)
- Identity: build every material "from a reference of the real surface" (same page) -> the named substance must read as it does
  in real footage (cola = dark brown, Coca-Cola FAQ snippet: "Coca-Cola's color is dark brown due to the 'colorant caramel'").

Design: (1) pixels only -> brief-blind VLM description, place by place and time by time, with the moving subject cropped at high
resolution during the action (thin streams are invisible in thumbnails); (2) deterministic decision from the structured answer;
(3) a separate text-only call compares the description with the brief for identity. Model-agnostic: uses argus_auto.llm_json.
"""
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

from argus.teacher.common import ART, DATA, HERE, ROUNDS, digest, frame_files, read_json, write_json

from argus.runner import base_v62 as argus_auto

CACHE = ART / 'substance_check'
VERSION = 'c1-1127-v2'  # v2: container-emptying exclusion (after red-wine false alarm in run 1)

SOURCES = [
    {'url': 'https://filmlifestyle.com/continuity-error-in-film/',
     'quote': "A continuity error in film occurs when there's an inconsistency in the story or visual elements from one scene to the next."},
    {'url': 'https://blog.studiovity.com/script-supervisor-role-in-film-production/',
     'quote': 'Similarly, the level of liquid in a glass must remain consistent.'},
    {'url': 'https://www.keheka.com/tech-check-checklist/',
     'quote': 'Check that the overall look, CG lineup, colour grading, positioning and timing of elements, haze level, and any other '
              'specific characteristics are all matching up with the hero/reference shot.'},
    {'url': 'https://3dmodelingservice.com/material-and-texture-tips-for-realistic-renders/',
     'quote': 'Color liquids and tinted glass through absorption or volume color, not through the surface color, so thicker areas look deeper.'},
]

DESC = """Two images from ONE continuous 10 s CG shot. You are NOT told what it should show.
Image 1: 2x2 high-resolution CLOSE-UPS of the moving subject during the main action (reading order = time order).
Image 2: 3x2 full frames spread over the whole clip (reading order = time order).
Act as a VFX dailies / continuity reviewer. List every distinct SUBSTANCE or MATERIAL that matters (each liquid, foam, smoke,
cloth, porcelain, metal body...). The same substance can appear in several PLACES at once (e.g. a liquid in a container, in
the falling stream above it, in splashes; a cloth's lit and shaded folds; shards and the intact object) and over TIME.
For each substance describe colour and opacity separately for each place and each phase, from the pixels only.
Then decide whether it shows a CONTINUITY BREAK: the same physically continuous substance has a clearly different hue or
opacity class in two places (e.g. stream colourless/clear/white while the same liquid is brown/amber/red in the container,
or the reverse), or changes colour / transparency / material over time with no visible cause (liquid turning into white
rigid sheets, a glass of drink suddenly going clear, a cloth changing colour).
NOT a break: a thinner part looking lighter but the SAME hue family (light absorption grows with thickness), highlights
or reflections, refraction through glass, a lighting or camera change, foam/bubbles vs. liquid, a different substance
intentionally poured in, a container EMPTYING (a bottle or jug that has poured out its liquid and now shows clear glass
or a thin residue is not a colour change of the liquid).
Return JSON only:
{"substances": [{"name": "...", "appearances": [{"where": "place / phase", "panels": "e.g. image1 #1-#2", "colour": "...",
  "opacity": "opaque | translucent | transparent/colourless", "reads_as": "liquid | gel | plastic | metal | glass | cloth | paper | ceramic | smoke | other"}],
  "continuity_break": true or false, "break_kind": "space | time | none",
  "break_evidence": "one sentence naming the two places/times and their different colour or opacity, or empty"}]}"""

IDENT = """Shot brief and a brief-blind reviewer's description of the delivered frames follow. For each substance or material the
BRIEF names as a hero element (e.g. "cola", "red wine", "porcelain vase", "silk"), decide whether the DESCRIBED appearance
matches how that substance looks in real footage (colour family, opacity, material class). Thin streams may be lighter than
the bulk but keep the hue family. Return JSON only:
{"items": [{"named": "...", "described_as": "verbatim continuous quote from the description", "matches_real": true or false,
  "why": "short"}]}
Only mark matches_real=false with a verbatim quote that shows the mismatch (e.g. described colour "pale amber, transparent" for cola).
"""


def _gray_small(path):
    image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise ValueError(f'unreadable frame {path}')
    return cv2.resize(image, (320, 180), interpolation=cv2.INTER_AREA).astype(np.float32)


def select(sequence):
    """Moving-subject crop (mean consecutive-frame difference: slow camera moves contribute little per frame, a pour/cloth/shards
    a lot) and an action window measured INSIDE that region; 4 close-up frames are spread over the window."""
    n = len(sequence)
    step = max(1, n // 120)
    idx = list(range(0, n, step))
    smalls = [_gray_small(sequence[i][1]) for i in idx]
    diffs = [np.abs(smalls[k] - smalls[k - 1]) for k in range(1, len(smalls))]
    acc = np.mean(np.stack(diffs), axis=0)
    mask = acc >= np.percentile(acc, 90)
    ys, xs = np.nonzero(mask)
    if len(xs) > 50:
        x0, x1 = np.percentile(xs, [2, 98]); y0, y1 = np.percentile(ys, [2, 98])
    else:
        x0, x1, y0, y1 = 0, 319, 0, 179
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w = min(320, max((x1 - x0) * 1.3, 320 * 0.25)); h = min(180, max((y1 - y0) * 1.15, 180 * 0.25))
    x0 = min(max(0, cx - w / 2), 320 - w); y0 = min(max(0, cy - h / 2), 180 - h)
    box = [round(float(v), 4) for v in (x0 / 320, y0 / 180, (x0 + w) / 320, (y0 + h) / 180)]
    energy = np.array([0.0] + [float(d[mask].mean()) for d in diffs])
    smooth = np.convolve(energy, np.ones(5) / 5, mode='same')
    active = [idx[k] for k in range(len(idx)) if smooth[k] >= 0.4 * smooth.max()] if smooth.max() > 0 else []
    a0, a1 = (active[0], active[-1]) if active else (0, n - 1)
    if a1 - a0 < n // 6:
        a0 = max(0, (a0 + a1) // 2 - n // 12); a1 = min(n - 1, a0 + n // 6)
    detail = [int(a0 + f * (a1 - a0)) for f in (0.1, 0.37, 0.63, 0.9)]
    timeline = [int(f * (n - 1)) for f in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)]
    return {'action_window': [sequence[a0][0], sequence[a1][0]], 'crop_box': box,
            'detail_frames': [sequence[i][0] for i in detail], 'timeline_frames': [sequence[i][0] for i in timeline],
            '_detail_idx': detail, '_timeline_idx': timeline}


def _label(img, text):
    cv2.putText(img, text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(img, text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2, cv2.LINE_AA)
    return img


def build_images(sequence, sel, out_dir):
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    tiles = []
    for k, i in enumerate(sel['_detail_idx'], 1):
        im = cv2.imread(str(sequence[i][1])); H, W = im.shape[:2]
        x0, y0, x1, y1 = sel['crop_box']
        crop = im[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)]
        ch, cw = crop.shape[:2]
        portrait = ch * 16 > cw * 9 * 1.6          # tall subject (e.g. a stream): put the 4 close-ups in one row
        scale = (900 / ch) if portrait else (960 / cw)
        scale = min(scale, 3.0, (600 / cw) if portrait else 3.0)   # keep the 4-up row <= 2400 px wide
        tiles.append(_label(cv2.resize(crop, (max(1, int(cw * scale)), max(1, int(ch * scale))), interpolation=cv2.INTER_CUBIC), f'#{k}'))
    if portrait:
        detail = np.hstack(tiles)
    else:
        detail = np.vstack([np.hstack(tiles[:2]), np.hstack(tiles[2:])])
    tiles = []
    for k, i in enumerate(sel['_timeline_idx'], 1):
        im = cv2.imread(str(sequence[i][1]))
        tiles.append(_label(cv2.resize(im, (640, 360), interpolation=cv2.INTER_AREA), f'#{k}'))
    timeline = np.vstack([np.hstack(tiles[:3]), np.hstack(tiles[3:])])
    paths = [out_dir / 'substance_detail.jpg', out_dir / 'substance_timeline.jpg']
    for p, im in zip(paths, (detail, timeline)):
        cv2.imwrite(str(p), im, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return paths


def _cached(stage, key, create):
    path = CACHE / stage / (digest([VERSION, argus_auto.ACTIVE_BACKEND['model'], key]) + '.json')
    if path.is_file():
        return read_json(path)
    result = create(); write_json(path, result); return result


def _strings(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from _strings(x)
    elif isinstance(v, list):
        for x in v:
            yield from _strings(x)


def review(round_dir, brief, out_dir=None):
    """Return {'continuity': {...}, 'identity': {...}, 'evidence': [images]} for one delivered round."""
    folder = Path(round_dir) if Path(round_dir).is_absolute() else ROUNDS / round_dir
    sequence = frame_files(folder)
    out_dir = Path(out_dir or ART / folder.name)
    sel = select(sequence)
    paths = build_images(sequence, sel, out_dir)
    hashes = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]

    def ask_desc():
        d = argus_auto.llm_json(DESC, images=[str(p) for p in paths], max_tokens=4000)
        if not isinstance(d, dict) or not isinstance(d.get('substances'), list):
            raise ValueError('incomplete substance description')
        return d
    desc = _cached('desc', [DESC, hashes], ask_desc)
    breaks = []
    for s in desc['substances']:
        if not isinstance(s, dict) or s.get('continuity_break') is not True:
            continue
        ev = (s.get('break_evidence') or '').strip()
        kinds = {str(a.get('opacity', '')).split()[0].lower() for a in s.get('appearances', []) if isinstance(a, dict) and a.get('opacity')}
        # deterministic sanity: a break must come with evidence; a "space" break must show >=2 described appearances
        if len(ev) >= 20 and (s.get('break_kind') == 'time' or len(s.get('appearances', [])) >= 2):
            breaks.append({'substance': s.get('name', ''), 'kind': s.get('break_kind', ''), 'evidence': ev, 'opacity_classes': sorted(kinds)})
    ident = {'items': [], 'mismatches': []}
    if brief:
        prompt = IDENT + '\nShot brief:\n' + brief.split('Assets (read only)')[0][:2500] + '\nDescription:\n' + json.dumps(desc, ensure_ascii=False)

        def ask_ident():
            r = argus_auto.llm_json(prompt, max_tokens=2500)
            if not isinstance(r, dict) or not isinstance(r.get('items'), list):
                raise ValueError('incomplete identity comparison')
            return r
        ident['items'] = _cached('ident', prompt, ask_ident)['items']
        texts = list(_strings(desc))
        for it in ident['items']:
            q = (it.get('described_as') or '').strip().strip('"“”')
            if isinstance(it, dict) and it.get('matches_real') is False and q and any(q in t for t in texts):
                ident['mismatches'].append({'named': it.get('named', ''), 'described_as': q, 'why': it.get('why', '')})
    result = {'version': VERSION, 'selection': {k: v for k, v in sel.items() if not k.startswith('_')},
              'continuity': {'fires': bool(breaks), 'breaks': breaks},
              'identity': {'fires': bool(ident['mismatches']), 'mismatches': ident['mismatches']},
              'description': desc, 'evidence': [str(p) for p in paths], 'sources': SOURCES}
    write_json(out_dir / 'substance_check.json', result)
    return result


def as_failures(result):
    """Teacher-facing failures (ids prefixed `substance_` so search keeps them)."""
    out = []
    for b in result['continuity']['breaks']:
        out.append({'id': 'substance_continuity', 'severity': result.get('severity', 'advisory'),
                    'symptom': f"Continuity break in {b['substance']} ({b['kind']}): {b['evidence']}",
                    'evidence': result['evidence'],
                    'code_root_cause': 'Same substance rendered with different material/absorption in different meshes, regions or frames '
                                       '(e.g. flow/stream mesh without the volume absorption of the bulk, height/frame-driven shader, '
                                       'separate replacement mesh). Check every mesh that shows this substance uses ONE material.'})
        break
    for m in result['identity']['mismatches'][:1]:
        out.append({'id': 'substance_identity', 'severity': 'advisory',
                    'symptom': f"'{m['named']}' does not read as the real substance: described as \"{m['described_as']}\" ({m['why']})",
                    'evidence': result['evidence']})
    return out


if __name__ == '__main__':
    import argparse
    from concurrent.futures import ThreadPoolExecutor
    from argus.teacher.common import task_brief
    ap = argparse.ArgumentParser(); ap.add_argument('rounds', nargs='+'); ap.add_argument('--workers', type=int, default=3)
    args = ap.parse_args()

    def one(name):
        try:
            r = review(name, task_brief(ROUNDS / name))
            return name, r['continuity'], r['identity']
        except Exception as exc:  # report and continue
            return name, {'error': str(exc)}, {}
    with ThreadPoolExecutor(args.workers) as ex:
        for name, c, i in ex.map(one, args.rounds):
            print(json.dumps({'round': name, 'continuity': c, 'identity': i}, ensure_ascii=False), flush=True)


# ---- gate integration ------------------------------------------------------------------------------------------
VERIFICATION = DATA / 'substance_verification.json'


def _veto_eligible():
    """Continuity may veto only if its labelled validation passes the same gate as other vetoes (verify_rubrics.gate)."""
    try:
        from argus.library.verify_rubrics import gate
        c = read_json(VERIFICATION)['continuity']['counts']
        return gate(c['tp'], c['fp'], c['tp'] + c['fn'])
    except (OSError, KeyError, ValueError):
        return False


def rubric_entries(round_dir, brief):
    """Rubric-style results so gate_counts / veto_regressions / failure_images in rubric_integration just work."""
    try:
        r = review(round_dir, brief)
    except Exception as exc:   # relay/frames problem: report, never block on an unscored LLM call
        why = f'Unscored: {type(exc).__name__}: {str(exc)[:160]}'
        return {k: {'defect_kind': 'material', 'severity': 'advisory', 'fired': None, 'passed': False, 'reason': why, 'evidence': []}
                for k in ('substance_continuity', 'substance_identity')}
    cont, ident = r['continuity'], r['identity']
    return {
        'substance_continuity': {'defect_kind': 'material', 'severity': 'veto' if _veto_eligible() else 'advisory',
                                 'fired': cont['fires'], 'passed': not cont['fires'],
                                 'reason': ('; '.join(f"{b['substance']} ({b['kind']}): {b['evidence']}" for b in cont['breaks'])
                                            or 'same substance keeps colour/opacity across places and time'),
                                 'evidence': r['evidence'], 'source_url': SOURCES[0]['url']},
        'substance_identity': {'defect_kind': 'colour', 'severity': 'advisory', 'fired': ident['fires'], 'passed': not ident['fires'],
                               'reason': ('; '.join(f"{m['named']}: described as \"{m['described_as']}\"" for m in ident['mismatches'])
                                          or 'named substances read as themselves'),
                               'evidence': r['evidence']},
    }
