"""Teacher diagnosis, blind pairwise judging, rubric aggregation, and gate adoption rules."""
import concurrent.futures
import json
import os

from argus import config, renderers
from argus.library.rubric_integration import failure_images, gate_counts, public_checks, review_round, task_library, veto_regressions
from argus.runner import client, evidence
from argus.teacher import blind_review, substance_check
from argus.teacher import fall_check as FC
from argus.teacher import fire_check as FI
from argus.teacher import key_event as KE
from argus.teacher.common import task_brief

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
    """Parse pairwise judge JSON with schema retries and safe 'same' fallback for missing keys."""
    v, missing = {}, list(PAIR_KEYS)
    for _ in range(attempts):
        v, missing = _norm_pair_verdict(client.llm_json(prompt, images=images))
        if not missing:
            return v
        prompt += (
            "\n\nIMPORTANT: your previous reply was missing or malformed for " + ", ".join(missing) +
            '. Return exactly {"look": [..], "motion": [..], "task": [..], "overall": [..]} with "A", "B" or "same" first.'
        )
    v["_missing_keys"] = missing
    return v


def review_all(checks, rdir, task_text):
    """Run the rubric library checks plus substance continuity/identity review."""
    res = review_round(checks, rdir, task_text)
    res.update(substance_check.rubric_entries(rdir, task_brief(rdir) or task_text))
    return res


def run_check_first_search(task_text, exp_dir, log_fn):
    """Resolve and validate shot-specific review checks alongside the shared rubric library."""
    return task_library(task_text, exp_dir, log_fn)


def teacher_diagnose(round_name, task_text, checks, exp_dir, round_idx, log_fn, workspace=None):
    """Inspect rendered frames, telemetry, code summary, and checks to diagnose remaining gaps."""
    ws = workspace or str(config.WORKSPACE)
    rdir = os.path.join(ws, "rounds", round_name)
    ddir = os.path.join(exp_dir, f"diag_r{round_idx}_{round_name}")
    os.makedirs(ddir, exist_ok=True)
    telem = evidence.inspect_round_telemetry(rdir)
    chk_res = review_all(checks, rdir, task_text)
    passed, total = gate_counts(chk_res)
    blind = blind_review.review_rounds([rdir], task_text)[0]
    has_sheets = evidence.build_sheets(
        os.path.join(rdir, "out", "frames"),
        os.path.join(ddir, "sheet.jpg"),
        os.path.join(ddir, "detail.jpg"),
        out_hero=os.path.join(ddir, "hero_4k.jpg"),
    )
    code_summary = evidence.extract_code_summary(rdir, max_chars=7500)
    fall = evidence.measure_fall(task_text, rdir)
    telem["measured_fall"] = fall.get("summary")
    fire = evidence.measure_fire(task_text, rdir)
    if not fire.get("skipped"):
        telem["measured_fire"] = fire.get("summary")
    fdir = os.path.join(rdir, "out", "frames")
    has_motion = KE.build_motion_sheet(fdir, os.path.join(ddir, "motion.jpg"))
    has_key = has_motion and KE.build_key_strip(fdir, os.path.join(ddir, "key_event.jpg"), KE.auto_key_window(fdir))

    imgs = [os.path.join(ddir, "hero_4k.jpg"), os.path.join(ddir, "sheet.jpg"), os.path.join(ddir, "detail.jpg")] if has_sheets else []
    imgs += [os.path.join(ddir, n) for n, ok in (("motion.jpg", has_motion), ("key_event.jpg", has_key)) if ok]
    imgs += failure_images(chk_res)
    active_r = renderers.active_renderer()
    if active_r.is_blender:
        if active_r.profile == "eevee":
            std_line = "Your standard is a feature-film photorealistic Blender EEVEE Next short film (comparable to top human / frontier-agent studio builds)."
        else:
            std_line = "Your standard is an award-winning Blender Cycles photorealistic short film (comparable to top human / frontier-agent studio builds)."
    else:
        std_line = "Your standard is an award-winning photorealistic 3D VFX short film (comparable to top human / frontier-agent studio builds)."
    craft_rule = active_r.judge_craft_rule()
    prompt = f"""You are a ruthless, Reference-Free Feature-Film VFX Supervisor & Technical Director in Argus.
{std_line}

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
{craft_rule}

CRITICAL ANTI-LOCK-IN, MACRO-IMPACT RANKING & DIAGNOSIS RULES:
- **NEVER lock in mediocre layout, flat 50/50 framing, cramped diorama depth, toy-proportioned hero props, flat smooth ground planes, exposed straight horizon seams, intrusive foreground bars, or muddy desaturated lighting into `preserved_strengths`!** Only put genuinely strong, studio-grade elements (or reliable working physics/render pipelines) in `preserved_strengths`. If camera framing, 3-plane depth, horizon occlusion, terrain relief, asset proportions, volumetric haze, or HDR mood are holding the shot back from 4.5-5/5 film quality, explicitly list them as top `failures` so the next gate is empowered to re-compose and elevate them!
- **KEY-EVENT FIRST (overrides pixel-area ranking)**: identify the task's named key event (the break/shatter, pour, impact, topple, take-off, payoff). If that event reads weakly in `sheet.jpg` - e.g. pieces crumple like paper or foil instead of breaking into rigid shards, the event is tiny in frame at its key moment, the stream/debris is invisible, or the shot ends on an empty or near-empty frame after it - list it as `F1` even if it covers few pixels. Polishing floor, walls, lighting or glaze while the key event stays weak does not move the shot toward 5/5 (rerun 1: vase_shatter adopted 3 look cards while the shatter stayed crumpled flakes).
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
    diag = client.llm_json(prompt, images=imgs)
    ke = diag.get("key_event") if isinstance(diag.get("key_event"), dict) else {}
    ke.setdefault("weak", False)
    ke["weak"] = bool(ke.get("weak"))
    nfr = len(evidence.load_clean_frames(fdir))
    ke["frames"] = KE.clamp_window(ke.get("frames") or [], nfr, pad=0.0) or KE.auto_key_window(fdir)
    if fall.get("flag"):
        ke["weak"] = True
        ke["defects"] = [
            "MEASURED in scene.blend (every frame): " + fall["summary"] +
            ". A real falling object keeps accelerating until contact, with ONE constant apparent gravity in slow "
            "motion; check any sim-time retime / time_scale keys."
        ] + list(ke.get("defects") or [])
    if fire.get("flag"):
        ke["weak"] = True
        ke["defects"] = [f"MEASURED fire[{kind}] in every 2nd frame: {txt}" for kind, txt in fire["defects"]] + list(ke.get("defects") or [])
    diag["fall_check"] = fall
    diag["fire_check"] = fire
    diag["key_event"] = ke
    for rule_id, result in chk_res.items():
        if not result["passed"]:
            diag.setdefault("failures", []).append({
                "id": "rubric_" + rule_id,
                "symptom": result["reason"],
                "rule_id": rule_id,
                "severity": result["severity"],
                "evidence": result["evidence"],
                "code_root_cause": "Inspect the rendered evidence and scene; a rubric does not identify a code root cause.",
            })
    diag["blind_review"] = blind
    for mismatch in blind["mismatches"]:
        diag.setdefault("failures", []).append({
            "id": "blind_" + mismatch["kind"],
            "symptom": mismatch["evidence"],
            "severity": "advisory",
        })
    diag["all_checks_passed"] = passed == total
    if not diag["all_checks_passed"]:
        diag["solved"] = False
    diag["telemetry"] = telem
    diag["check_results"] = chk_res
    diag["diag_dir"] = ddir
    diag["code_summary"] = code_summary
    with open(os.path.join(ddir, "evidence.json"), "w") as f:
        json.dump(diag, f, indent=2, ensure_ascii=False)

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
    md_lines += [
        "",
        "## Key Event",
        f"- {ke.get('name', '?')} (frames {ke.get('frames')}): {'WEAK' if ke.get('weak') else 'ok'}",
        f"- Real reference: {ke.get('real_reference', '')}",
    ] + [f"- defect: {d}" for d in (ke.get("defects") or [])]
    md_lines += ["", "## Diagnosed Visual Gaps & Code Root Causes To Fix"]
    for fail in diag.get("failures", []):
        rc = fail.get("code_root_cause", "")
        advisory = " (advisory)" if fail.get("severity") == "advisory" else ""
        md_lines.append(f"- **{fail.get('id')}**{advisory}: {fail.get('symptom')}" + (f"\n  - *Code Root Cause*: {rc}" if rc else ""))
    with open(os.path.join(ddir, "diagnosis.md"), "w") as f:
        f.write("\n".join(md_lines) + "\n")

    log_fn(f"Teacher diagnosis on {round_name}: key_event='{str(ke.get('name', ''))[:60]}' frames={ke.get('frames')} weak={ke.get('weak')} ids={ke.get('failure_ids')}")
    log_fn(f"Teacher diagnosis on {round_name}: checks={passed}/{total}, quality={diag.get('visual_quality_1_to_5')}/5, preserved={len(diag.get('preserved_strengths', []))}, failures={[f['id'] + ':' + f['symptom'][:55] for f in diag.get('failures', [])]}")
    return diag


def pair_judge_noref(task_text, checks, round_a, round_b, out_dir, target_fix="", preserved_strengths=(), key_event=None, workspace=None):
    """Position-swapped High-Res Tri-View Blind Pairwise Judge (hero_4k + sheet + detail)."""
    ws = workspace or str(config.WORKSPACE)
    os.makedirs(out_dir, exist_ok=True)
    ta = evidence.inspect_round_telemetry(os.path.join(ws, "rounds", round_a))
    tb = evidence.inspect_round_telemetry(os.path.join(ws, "rounds", round_b))
    ca = review_all(checks, os.path.join(ws, "rounds", round_a), task_text)
    cb = review_all(checks, os.path.join(ws, "rounds", round_b), task_text)
    vetoes = veto_regressions(ca, cb)

    def finish(verdict):
        verdict.update(
            new_veto_failures=vetoes, rubric_a=ca, rubric_b=cb,
            checks_a=gate_counts(ca)[0], checks_b=gate_counts(cb)[0],
        )
        with open(os.path.join(out_dir, "verdict.json"), "w") as handle:
            json.dump(verdict, handle, indent=2, ensure_ascii=False)
        return verdict

    ok_a = evidence.build_sheets(
        os.path.join(ws, "rounds", round_a, "out", "frames"),
        os.path.join(out_dir, "A.jpg"), os.path.join(out_dir, "A_detail.jpg"), out_hero=os.path.join(out_dir, "A_hero.jpg"),
    )
    ok_b = evidence.build_sheets(
        os.path.join(ws, "rounds", round_b, "out", "frames"),
        os.path.join(out_dir, "B.jpg"), os.path.join(out_dir, "B_detail.jpg"), out_hero=os.path.join(out_dir, "B_hero.jpg"),
    )
    min_ok = max(120, int(evidence.infer_target_frames(task_text) * 0.5))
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

    fa, fb = (os.path.join(ws, "rounds", r, "out", "frames") for r in (round_a, round_b))
    KE.build_motion_sheet(fa, os.path.join(out_dir, "A_motion.jpg"))
    KE.build_motion_sheet(fb, os.path.join(out_dir, "B_motion.jpg"))
    imgs_a = [os.path.join(out_dir, "A_hero.jpg"), os.path.join(out_dir, "A.jpg"), os.path.join(out_dir, "A_detail.jpg"), os.path.join(out_dir, "A_motion.jpg")]
    imgs_b = [os.path.join(out_dir, "B_hero.jpg"), os.path.join(out_dir, "B.jpg"), os.path.join(out_dir, "B_detail.jpg"), os.path.join(out_dir, "B_motion.jpg")]
    imgs_a += failure_images(ca)
    imgs_b += failure_images(cb)
    with concurrent.futures.ThreadPoolExecutor(max_workers=7) as ex:
        fut_fa = ex.submit(evidence.measure_fall, task_text, os.path.join(ws, "rounds", round_a))
        fut_fb = ex.submit(evidence.measure_fall, task_text, os.path.join(ws, "rounds", round_b))
        fut_xa = ex.submit(evidence.measure_fire, task_text, os.path.join(ws, "rounds", round_a))
        fut_xb = ex.submit(evidence.measure_fire, task_text, os.path.join(ws, "rounds", round_b))
        fut_ab = ex.submit(ask_one, ta, ca, imgs_a, blind_a, tb, cb, imgs_b, blind_b)
        fut_ba = ex.submit(ask_one, tb, cb, imgs_b, blind_b, ta, ca, imgs_a, blind_a)
        fut_ke = ex.submit(
            KE.judge_key_event, client.llm_json, task_text, key_event, fa, fb,
            os.path.join(out_dir, "key_event"), min(ta["frame_count"], tb["frame_count"]),
        )
        ab = fut_ab.result()
        ba = fut_ba.result()
        ke_v = fut_ke.result()
        ke_v = KE.apply_fall_measure(ke_v, key_event, fut_fa.result(), fut_fb.result(), FC.worst)
        ke_v = KE.apply_fire_measure(ke_v, key_event, fut_xa.result(), fut_xb.result(), FI.compare)
    scores = {}
    for k in PAIR_KEYS:
        scores[k] = {"B": 1, "A": -1}.get(ab[k][0], 0) + {"A": 1, "B": -1}.get(ba[k][0], 0)
    res = {
        "scores": scores, "overall": scores["overall"], "ab": ab, "ba": ba,
        "blind_a": blind_a, "blind_b": blind_b, "key_event": ke_v,
    }
    return finish(res)


def should_adopt(verdict):
    """Decide whether candidate B should be adopted over base A."""
    if verdict.get("new_veto_failures"):
        return False
    if not KE.key_event_gate(verdict.get("key_event"))[0]:
        return False
    ov = verdict.get("overall", -2)
    sc = verdict.get("scores") or {}
    ca, cb = verdict.get("checks_a", 0), verdict.get("checks_b", 0)
    if cb < ca:
        return False
    if ov >= 1:
        return True
    ke = verdict.get("key_event") or {}
    if ov == 0 and ke.get("weak_base") and int(ke.get("score", 0)) >= 2 and (ke.get("defects_improved") or not ke.get("defect_check")) and min(sc.get(k, 0) for k in ("look", "motion", "task")) >= 0:
        return True
    if ov == 0 and cb > ca:
        return True
    axis_vals = [sc.get(k, 0) for k in ("look", "motion", "task")]
    if ov == 0 and sum(axis_vals) >= 2 and min(axis_vals) >= 0:
        return True
    return False


def is_pareto_candidate(verdict):
    """True when a rejected gate has a single-axis breakthrough worth a polish pass."""
    if verdict.get("new_veto_failures"):
        return False
    if int((verdict.get("key_event") or {}).get("score", 0)) < 0:
        return False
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


_should_adopt = should_adopt
_is_pareto_candidate = is_pareto_candidate
