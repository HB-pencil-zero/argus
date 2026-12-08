#!/usr/bin/env python3
"""Argus self-improving visual agent CLI and experiment loop."""
import argparse
import concurrent.futures
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time

from argus import config, renderers
from argus.library.rubric_integration import runtime_rules, single_report
from argus.runner import client, evidence, judge, library_io
from argus.search import agentic_search as AS
from argus.search import api_check
from argus.teacher import blind_review, substance_check
from argus.teacher import fall_check as FC
from argus.teacher import fire_check as FI
from argus.teacher import key_event as KE
from argus.teacher.common import DATA, read_json, task_brief

# Public exports preserved for tests and scripts importing argus.runner.main.
W = str(config.WORKSPACE)
SCRIPTS_DIR = str(config.SCRIPTS)
STUDENTS_DIR = str(config.STUDENTS)
config.export_env()

BACKENDS = client.BACKENDS
ACTIVE_BACKEND = client.ACTIVE_BACKEND
ACTIVE_RENDERER = renderers.active_renderer()
GATE_GPUS = []

api_key = client.api_key
llm_call = client.llm_call
llm_json = client.llm_json

infer_target_frames = evidence.infer_target_frames
find_round_video = evidence.find_round_video
extract_code_summary = evidence.extract_code_summary
load_clean_frames = evidence.load_clean_frames
build_sheets = evidence.build_sheets
inspect_round_telemetry = evidence.inspect_round_telemetry
measure_fall = evidence.measure_fall
measure_fire = evidence.measure_fire

review_all = judge.review_all
run_check_first_search = judge.run_check_first_search
teacher_diagnose = judge.teacher_diagnose
pair_judge_noref = judge.pair_judge_noref
_norm_pair_verdict = judge._norm_pair_verdict
_pair_verdict_json = judge._pair_verdict_json
_should_adopt = judge.should_adopt
_is_pareto_candidate = judge.is_pareto_candidate

search_mixed_sources_for_failures = library_io.search_mixed_sources_for_failures
format_card_md = library_io.format_card_md
_evidence_md = library_io._evidence_md
materialize_task = library_io.materialize_task

# Wall-clock accounting: every launch checks that student budget + grace + judging fits (--wall-min; 0 = unlimited).
DEADLINE = [0.0]
STUDENT_GRACE = 15
JUDGE_MIN = 10
SEARCH_MIN = 25


def time_left_min():
    return float("inf") if not DEADLINE[0] else (DEADLINE[0] - time.time()) / 60.0


def fits(minutes, what, log_fn):
    left = time_left_min()
    if left >= minutes:
        return True
    log_fn(f"  [Wall Clock] skip {what}: needs ~{minutes:.0f} min, {left:.0f} min left")
    return False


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
    """Reclaim disk space on rejected/superseded rounds while keeping mp4, scripts, and notes."""
    rdir = os.path.join(W, "rounds", round_name)
    for sub in ("out/frames", "out/preview", "tmp"):
        p = os.path.join(rdir, sub)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)
    for tmp in (os.path.join("/dev/shm/argus_tmp", round_name), os.path.join(W, "tmp", round_name)):
        shutil.rmtree(tmp, ignore_errors=True)
    if log_fn:
        log_fn(f"  [Disk Prune] Cleaned raw frames/tmp for superseded/rejected round {round_name} (kept video.mp4 & scripts).")


def wait_blender_settled(round_name, target_frames=240, max_wait=180):
    """Wait briefly for student render workers to exit, force-stop stragglers, and encode video.mp4 if needed."""
    rdir = os.path.join(W, "rounds", round_name)
    fdir = os.path.join(rdir, "out", "frames")
    t0 = time.time()
    while time.time() - t0 < max_wait:
        if not _round_pids(round_name):
            break
        time.sleep(15)
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for pid in _round_pids(round_name):
            try:
                os.kill(pid, sig)
            except Exception:
                pass
        time.sleep(3 if sig == signal.SIGTERM else 1)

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
    return len(fs)


def _student_cmd(round_name, gpu, minutes):
    if ACTIVE_BACKEND["runner"] == "codex":
        return ["bash", os.path.join(SCRIPTS_DIR, ACTIVE_BACKEND["student_sh"]), round_name, str(gpu)]
    return [config.PYTHON, os.path.join(STUDENTS_DIR, ACTIVE_BACKEND["student_py"]), round_name, str(gpu), str(minutes)]


def _gate_cmd(base_round, card_file, gate_name, gpu, minutes, fb_dir="", force_fb_for_non_ds=False):
    gate_sh = ACTIVE_BACKEND["gate_sh"]
    if ACTIVE_BACKEND["runner"] == "codex":
        return ["bash", os.path.join(SCRIPTS_DIR, gate_sh), base_round, card_file, gate_name, str(gpu), ACTIVE_BACKEND["codex_home"], str(minutes), fb_dir]
    if gate_sh == "gate_ds.sh" or force_fb_for_non_ds:
        return ["bash", os.path.join(SCRIPTS_DIR, gate_sh), base_round, card_file, gate_name, str(gpu), str(minutes), fb_dir]
    return ["bash", os.path.join(SCRIPTS_DIR, gate_sh), base_round, card_file, gate_name, str(gpu), str(minutes)]


def _invoke_student(round_name, gpu, minutes, target_frames=240):
    env = dict(os.environ)
    env.setdefault("OMP_NUM_THREADS", "16")
    env.update(ACTIVE_RENDERER.env_vars())
    env["ARGUS_RENDER_PROMPT"] = ACTIVE_RENDERER.student_prompt_block(int(minutes), int(target_frames))
    if ACTIVE_BACKEND["runner"] == "codex":
        env.update(CH=ACTIVE_BACKEND["codex_home"], TMO=str(int((minutes + 10) * 60)))
        subprocess.run(_student_cmd(round_name, gpu, minutes), cwd=W, env=env)
    else:
        subprocess.run(_student_cmd(round_name, gpu, minutes), cwd=STUDENTS_DIR, env=env)


def _copy_feedback(diag_dir, dst_round_dir):
    if diag_dir and os.path.isdir(diag_dir):
        fb = os.path.join(dst_round_dir, "teacher_feedback")
        shutil.rmtree(fb, ignore_errors=True)
        os.makedirs(fb, exist_ok=True)
        for fn in ("hero_4k.jpg", "sheet.jpg", "detail.jpg", "diagnosis.md"):
            src = os.path.join(diag_dir, fn)
            if os.path.exists(src):
                shutil.copy2(src, os.path.join(fb, fn))


def _share_cache(base_round, round_name, log_fn=None):
    """Copy the base round's simulation bake (its TMPDIR) to the new round."""
    try:
        r = subprocess.run(
            ["bash", os.path.join(SCRIPTS_DIR, "share_cache.sh"), base_round, round_name],
            capture_output=True, text=True, timeout=1800,
        )
        line = (r.stdout.strip().splitlines() or ["SHARED_CACHE none"])[-1]
    except Exception as e:
        line = f"SHARED_CACHE none ({type(e).__name__})"
    if log_fn:
        log_fn(f"  [Cache] {base_round} -> {round_name}: {line}")
    return line


def cache_rule(line, minutes):
    """Return shared simulation-cache budget instructions for cloned rounds."""
    return (
        f"SIMULATION CACHE (read before any bake): {line}. This is a copy of the base attempt's complete bake; your $TMPDIR "
        f"is that copy and text paths were rewritten to it. If you do not change simulation inputs (sources, colliders, "
        f"domain, resolution, forces, seeds, fracture), do NOT re-bake. If you must, bake AT MOST ONCE for delivery at the "
        f"base's resolution and frame range (never raise resolution / substeps / particle counts here), after one short "
        f"timed test bake. HARD BUDGET: all frames inside ~{minutes} minutes; a cut video is not judged."
    )


def _clone_round_dir(src_round, dst_round, task_file=None, clean_transient=True, log_fn=None):
    """Clone src_round -> dst_round, rewrite round references, and share its simulation cache."""
    bdir = os.path.join(W, "rounds", src_round)
    ddir = os.path.join(W, "rounds", dst_round)
    shutil.rmtree(ddir, ignore_errors=True)
    shutil.copytree(bdir, ddir, symlinks=True)
    subprocess.run(["chmod", "-R", "u+w", os.path.join(ddir, "out")], stderr=subprocess.DEVNULL)
    if clean_transient:
        for trash in ("_log", "teacher_feedback", "out/preview"):
            shutil.rmtree(os.path.join(ddir, trash), ignore_errors=True)
        for fn in ("student.log", "last_message.md"):
            p = os.path.join(ddir, fn)
            if os.path.exists(p):
                os.remove(p)
    subprocess.run(
        ["bash", "-c", f"grep -rlI --exclude-dir=out --exclude-dir=tmp --exclude-dir=_log 'rounds/{src_round}\\b' '{ddir}' 2>/dev/null | xargs -r sed -i 's#rounds/{src_round}\\b#rounds/{dst_round}#g'"]
    )
    cache_line = _share_cache(src_round, dst_round, log_fn)
    if task_file:
        shutil.copy2(task_file, os.path.join(ddir, "TASK_original.md"))
    return ddir, cache_line


def run_fresh_round(round_name, task_file, library_cards, gpu, minutes, target_frames, log_fn):
    rdir = os.path.join(W, "rounds", round_name)
    os.makedirs(rdir, exist_ok=True)
    shutil.copy2(task_file, os.path.join(rdir, "TASK_original.md"))
    with open(task_file) as f:
        t_txt = library_io.build_round_task_text(f.read(), library_cards)
    with open(os.path.join(rdir, "TASK.md"), "w") as f:
        f.write(t_txt)
    log_fn(f"Launching Fresh Student Round {round_name} ({ACTIVE_BACKEND['model']}) on GPU {gpu} with {len(library_cards)} verified cards ({minutes} min)...")
    _invoke_student(round_name, gpu, minutes, target_frames=target_frames)
    nf = wait_blender_settled(round_name, target_frames=target_frames)
    log_fn(f"Round {round_name} settled with {nf} frames.")
    return nf


def run_warm_round(base_round, round_name, task_file, library_cards, diag, gpu, minutes, target_frames, log_fn, sibling_win_notes=()):
    """Warm-start consolidation merging the best gate scene + sibling winning notes + remaining gaps."""
    rdir, cache_line = _clone_round_dir(base_round, round_name, task_file=task_file, log_fn=log_fn)
    _copy_feedback(diag.get("diag_dir"), rdir)
    cards_md = "\n".join(format_card_md(c) for c in library_cards)
    pres_md = "\n".join(f"- {s}" for s in diag.get("preserved_strengths", [])) or "- Keep all already-working hero framing, lighting, and physics."
    fail_md = "\n".join(
        f"- **{f['id']}**: {f['symptom']}" + (f" *(Root cause: {f['code_root_cause']})*" if f.get("code_root_cause") else "")
        for f in diag.get("failures", [])
    )
    sibling_md = (
        "\n## Sibling Winning Gate Breakthroughs To Merge Into This Base\n" + "\n\n".join(sibling_win_notes) + "\n"
        if sibling_win_notes else ""
    )
    warm_task = f"""# Warm-Start Cinema Consolidation & Multi-Win Merge (Argus)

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
3. {ACTIVE_RENDERER.student_prompt_block(minutes, target_frames)}
4. Encode `out/video.mp4`, inspect final keyframes, verify final scene + `out/video.mp4`, and append a Consolidation section to `NOTES.md`.
5. {cache_rule(cache_line, minutes)}

# Verified Argus Skill Library ({len(library_cards)} verified cards)

{cards_md}
"""
    with open(os.path.join(rdir, "TASK.md"), "w") as f:
        f.write(warm_task)
    log_fn(f"Launching Warm-Start Consolidation {round_name} (from {base_round}, {ACTIVE_BACKEND['model']}) on GPU {gpu} with {len(library_cards)} verified cards ({minutes} min)...")
    _invoke_student(round_name, gpu, minutes, target_frames=target_frames)
    nf = wait_blender_settled(round_name, target_frames=target_frames)
    log_fn(f"Warm Round {round_name} settled with {nf} frames.")
    return nf


def run_pareto_polish(base_gate, polish_name, task_file, card, verdict, preserved_strengths, gpu, minutes, target_frames, log_fn):
    """Pareto auto-polish pass: rescue single-axis breakthroughs using the blind judge critique."""
    pdir, cache_line = _clone_round_dir(base_gate, polish_name, task_file=task_file, log_fn=log_fn)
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
        for k in judge.PAIR_KEYS:
            if isinstance(d.get(k), list) and len(d[k]) >= 2:
                critiques.append(f"- [{side}/{k}] {d[k][1]}")
    pres_md = "\n".join(f"- {s}" for s in preserved_strengths) or "- Preserve every working element of this scene."
    crit_md = "\n".join(critiques[:8])
    with open(os.path.join(fb, "diagnosis.md"), "w") as f:
        f.write(
            f"# Pareto Auto-Polish Brief ({base_gate})\n"
            f"Scores vs previous base: {json.dumps(sc)}\n\n"
            f"## What Already Won (MUST KEEP!)\n{pres_md}\n\n"
            f"## Exact Blind Judge Critique To Polish\n{crit_md}\n"
        )
    polish_task = f"""# Pareto Surgical Polish Pass (Argus)

This folder is cloned from `{base_gate}`, which ALREADY achieved a major breakthrough (scores: `{json.dumps(sc)}`) while applying skill card `{card['name']}`.
Do NOT discard the breakthrough or rebuild from scratch!
FIRST inspect `teacher_feedback/diagnosis.md`, `teacher_feedback/hero_4k.jpg`, `teacher_feedback/sheet.jpg`, and `teacher_feedback/detail.jpg`.

## Exact Critique To Fix Surgically
{crit_md}

## Rules (Time budget: ~{minutes} minutes)
1. Keep the breakthrough that already won.
2. Fix ONLY the specific localized flaw cited by the judge above; verify on 3-4 preview keyframes via `lookdev_inspect.py` before full render.
3. {ACTIVE_RENDERER.student_prompt_block(minutes, target_frames)}
4. Encode `out/video.mp4`, inspect final frames, and append a "Pareto Polish" note to `NOTES.md`.
5. {cache_rule(cache_line, minutes)}
"""
    with open(os.path.join(pdir, "TASK.md"), "w") as f:
        f.write(polish_task)
    log_fn(f"  [Pareto Auto-Polish] Launching surgical polish {polish_name} on top of breakthrough {base_gate} (scores={sc}, {minutes} min)...")
    _invoke_student(polish_name, gpu, minutes, target_frames=target_frames)
    nf = wait_blender_settled(polish_name, target_frames=target_frames)
    log_fn(f"  [Pareto Auto-Polish] {polish_name} settled with {nf} frames.")
    return nf


def run_gate_candidates(base_round, cand_cards, task_file, task_text, checks, diag, exp_dir, round_idx, gate_minutes, base_gpu, gate_parallel, chain_gates, pareto_polish, target_frames, log_fn):
    """Run controlled one-card gate experiments and judge each finished gate against its base."""
    kept, rejected_info = [], []
    cur_base, cur_diag = base_round, diag
    step = 1 if chain_gates else max(1, gate_parallel)
    shared_gpu = step > 1 and len(set(GATE_GPUS or [base_gpu])) < step
    gate_env = dict(os.environ, OMP_NUM_THREADS="8" if shared_gpu else "16")
    gate_env.update(ACTIVE_RENDERER.env_vars())
    gate_env["ARGUS_RENDER_PROMPT"] = ACTIVE_RENDERER.student_prompt_block(gate_minutes, target_frames)

    def _finish_one(item, base_diag):
        j, card, tested_base, gname, gpu, p = item
        p.wait()
        nf = wait_blender_settled(gname, target_frames=target_frames)
        cname = card["name"]
        vdir = os.path.join(exp_dir, f"gate_r{round_idx}_g{j}_{cname[:20]}")
        if nf < int(0.95 * target_frames):
            log_fn(f"  [Gate Incomplete] '{cname}' ({tested_base}->{gname}): {nf}/{target_frames} frames in budget -> REJECT as INCOMPLETE (card not judged; cost too high for the gate budget)")
            card["incomplete_frames"] = nf
            return j, False, card, tested_base, gname, -2, {}, 0, 0
        verdict = pair_judge_noref(
            task_text, checks, tested_base, gname, vdir,
            target_fix=card.get("fixes", ""),
            preserved_strengths=base_diag.get("preserved_strengths", []),
            key_event=base_diag.get("key_event"),
        )
        ov, sc = verdict["overall"], verdict.get("scores", {})
        ca, cb = verdict.get("checks_a", 0), verdict.get("checks_b", 0)
        adopt, winner_round = judge.should_adopt(verdict), gname
        card["key_event_score"] = int((verdict.get("key_event") or {}).get("score", 0))

        if pareto_polish and (not adopt) and judge.is_pareto_candidate(verdict) and fits(max(22, gate_minutes // 2) + STUDENT_GRACE + JUDGE_MIN, f"Pareto polish of '{cname}'", log_fn):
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
            ov_p, sc_p = pverdict["overall"], pverdict.get("scores", {})
            ca_p, cb_p = pverdict.get("checks_a", 0), pverdict.get("checks_b", 0)
            adopt_p = judge.should_adopt(pverdict)
            log_fn(f"  [Pareto Verdict] '{cname}' ({tested_base}->{pname}, {nf_p} fr): checks {ca_p}->{cb_p}, scores={sc_p}, overall={ov_p:+d}, key_event: {KE.key_event_gate(pverdict.get('key_event'))[1]} -> {'ADOPT' if adopt_p else 'REJECT'}")
            if adopt_p:
                adopt, ov, sc, ca, cb, nf, winner_round = True, ov_p, sc_p, ca_p, cb_p, nf_p, pname
                card["key_event_score"] = int((pverdict.get("key_event") or {}).get("score", 0))
        else:
            status_str = "ADOPT" if adopt else "REJECT"
            log_fn(f"  [Gate Verdict] '{cname}' ({tested_base}->{gname}, {nf} fr): checks {ca}->{cb}, scores={sc}, overall={ov:+d}, key_event: {KE.key_event_gate(verdict.get('key_event'))[1]} -> {status_str}")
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
            os.makedirs(os.path.dirname(card_file), exist_ok=True)
            with open(card_file, "w") as f:
                f.write(format_card_md(card))
            gpu = str(GATE_GPUS[idx % len(GATE_GPUS)]) if GATE_GPUS else str(base_gpu)
            fb_dir = cur_diag.get("diag_dir", "")
            log_fn(f"  [Gate Launch] Testing card '{card['name']}' on base '{cur_base}' -> {gname} on GPU {gpu} ({gate_minutes} min)...")
            cmd = _gate_cmd(cur_base, card_file, gname, gpu, gate_minutes, fb_dir=fb_dir)
            procs.append((j, card, cur_base, gname, gpu, subprocess.Popen(cmd, cwd=W, env=gate_env)))

        if step > 1 and len(procs) > 1:
            with concurrent.futures.ThreadPoolExecutor(max_workers=len(procs)) as ex:
                results = sorted(ex.map(lambda it: _finish_one(it, cur_diag), procs), key=lambda x: x[0])
        else:
            results = [_finish_one(it, cur_diag) for it in procs]

        for j, adopt, card, tested_base, winner_round, ov, sc, ca, cb in results:
            if adopt:
                card["verified_on"] = winner_round
                card["gate_verdict"] = {
                    "base": tested_base, "checks_before": ca, "checks_after": cb,
                    "scores": sc, "pairwise_overall": ov,
                    "key_event_score": card.get("key_event_score", 0),
                }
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
                    src_diag = os.path.join(cur_diag.get("diag_dir", ""), "diagnosis.md")
                    if os.path.exists(src_diag):
                        shutil.copy2(src_diag, os.path.join(new_fb, "diagnosis.md"))
                    cur_diag = dict(cur_diag, diag_dir=new_fb)
                    log_fn(f"  [Progressive Chain] Advancing active gate base -> {cur_base}!")
            else:
                info = {"name": card["name"], "fixes": card.get("fixes", ""), "scores": sc, "overall": ov}
                if card.get("incomplete_frames") is not None:
                    info = {
                        "name": card["name"], "fixes": card.get("fixes", ""),
                        "result": f"NOT JUDGED: render incomplete ({card['incomplete_frames']}/{target_frames} frames in the gate budget). "
                                  f"The direction may be right; a retry must stay within the base's simulation/render cost.",
                    }
                rejected_info.append(info)
                _prune_round_frames(winner_round, log_fn=log_fn)
    return kept, cur_base, rejected_info


def dry_run(args, ready, why):
    """End-to-end walk through one Argus experiment without model calls, renders or students."""
    exp_dir = os.path.join(W, "argus_auto_runs", args.exp)
    out = os.path.join(exp_dir, "dry_run")
    os.makedirs(out, exist_ok=True)
    say = lambda m: print(f"[dry-run] {m}", flush=True)
    say("configuration:\n" + config.describe())
    say(f"backend={args.backend} model={ACTIVE_BACKEND['model']} runner={ACTIVE_BACKEND['runner']} live_ready={ready} ({why})")
    say(f"renderer={ACTIVE_RENDERER.name} profile={ACTIVE_RENDERER.profile} sample_render_cmd={' '.join(ACTIVE_RENDERER.render_command('out/scene' + ACTIVE_RENDERER.scene_ext, 'out/frames', video_path='out/video.mp4', gpus=args.gpu))}")
    with open(args.task) as f:
        task_text = f.read()
    target_frames = infer_target_frames(task_text)
    say(f"task={args.task} ({len(task_text)} chars) -> target_frames={target_frames}")

    shared = read_json(DATA / "rubric_library.json")
    rules = runtime_rules(shared["rules"])
    say(f"rubric library v{shared.get('version')}: {len(rules)} rules -> " + ", ".join(f"{r['id']}[{r['severity']}]" for r in rules))
    say("live run: run_check_first_search() would now search for shot-specific review criteria (skipped)")

    lib_path = args.library or os.path.join(exp_dir, "library", "skills.json")
    library = json.load(open(lib_path)) if os.path.exists(lib_path) else []
    say(f"skill library {lib_path}: {len(library)} verified cards")
    if ACTIVE_RENDERER.supports_blender_api_check():
        issues = 0
        for c in library:
            c2 = api_check.check_cards([dict(c, do=list(c.get("do") or []))], log_fn=lambda m: say(m.strip()))[0]
            issues += len(c2.get("api_issues", []))
        say(f"offline Blender 4.5 API check over library cards: {issues} unknown names")
    else:
        say(f"offline Blender 4.5 API check skipped (renderer={ACTIVE_RENDERER.name})")

    with open(os.path.join(out, "TASK_r0.md"), "w") as f:
        f.write(library_io.build_round_task_text(task_text, library))
    r0 = args.seed_round or f"{args.exp}_r0"
    student = _student_cmd(r0, args.gpu, args.r0_min)
    say(f"round 0 ({'seeded from ' + args.seed_round if args.seed_round else 'fresh'}): TASK.md -> {out}/TASK_r0.md; student command: {' '.join(student)}")

    gate_sh = ACTIVE_BACKEND["gate_sh"]
    for j, card in enumerate(library[:max(1, args.gate_parallel)]):
        card_file = os.path.join(out, f"card_{j}.md")
        with open(card_file, "w") as f:
            f.write(format_card_md(card))
        cmd = _gate_cmd(r0, card_file, f"{r0}_g{j}", args.gpu, args.gate_min, fb_dir="<diag_dir>")
        say(f"gate {j} card '{card['name']}': {' '.join(cmd)}")
    say("live run: each gate round is judged (telemetry + rubric vetoes + blind review + substance check + pairwise judge); adopted cards are appended to library/skills.json, then a warm-start round merges the winners.")
    for name in ("student.sh", gate_sh):
        p = os.path.join(SCRIPTS_DIR, name)
        say(f"script {p}: {'ok' if os.path.isfile(p) else 'MISSING'}")
    say(f"DRY RUN COMPLETE -> {out}")


def _build_parser():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp")
    ap.add_argument("--task")
    ap.add_argument("--rubric-only", metavar="ROUND", help="score delivered frames using the frozen rubric library; never render")
    ap.add_argument("--offline", action="store_true", help="rubric-only: require cached VLM decisions")
    ap.add_argument("--backend", choices=list(BACKENDS.keys()), default="gpt")
    ap.add_argument("--gpu", type=int, default=0)
    ap.add_argument("--gate-parallel", type=int, default=3)
    ap.add_argument("--gate-gpus", default="", help="comma list of GPUs for the parallel gates of a batch (e.g. 1,2: one gate per GPU); default = --gpu")
    ap.add_argument("--chain-gates", action=argparse.BooleanOptionalAction, default=False, help="Progressive greedy gating (sequential) vs parallel multi-win gating")
    ap.add_argument("--warm-start", action=argparse.BooleanOptionalAction, default=True, help="Warm-start Round r+1 from best verified round instead of rebuilding from scratch")
    ap.add_argument("--pareto-polish", action=argparse.BooleanOptionalAction, default=True, help="Auto-polish gates with a single-axis breakthrough")
    ap.add_argument("--seed-round", default="", help="Optional existing round name to clone as initial r0 (leave empty for strict zero-start)")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--r0-min", type=int, default=45)
    ap.add_argument("--gate-min", type=int, default=36)
    ap.add_argument("--improve-min", type=int, default=48)
    ap.add_argument("--wall-min", type=int, default=0, help="wall-clock budget of the whole run in minutes (0 = none). Gates, Pareto polishes, merges and extra rounds are only launched when their student budget + judging still fits.")
    ap.add_argument("--dry-run", action="store_true", help="no model calls, no students/renders: resolve config, load task + rubric/skill libraries, write the TASK.md / gate cards that would be handed to students, print the commands. Enabled automatically when the chosen backend has no endpoint/credential.")
    ap.add_argument("--no-codex-export", action="store_true", help="do not export newly verified cards to Codex in this run, even if ARGUS_CODEX_SKILLS_DIR is set")
    ap.add_argument("--library", default="", help="seed skill library (skills.json), e.g. examples/cases/<case>/skill_library/skills.json. Live run: its verified cards are copied into the experiment library (if that is still empty) and handed to the zero-start round-0 student. Dry-run: the library to show.")
    ap.add_argument("--seed-mode", choices=("round0", "gate"), default="round0", help="how --library cards are used in a live run. round0: all cards go into the zero-start round-0 student's brief. gate: round 0 is a plain zero-start round and the library cards are the round-0 gate candidates (each tested alone on round 0, then merged 1-by-1) instead of searched cards - the way the cards were verified originally. Use gate for heavy liquid shots, where several cards at once overload a 48-min round 0.")
    ap.add_argument("--renderer", default=config.RENDERER, help="renderer backend: blender (default), blender-fast, blender-balanced, blender-eevee, blender-cinema, custom, or module:Class")
    ap.add_argument("--render-profile", default=config.RENDER_PROFILE, choices=("fast", "balanced", "eevee", "cinema"), help="Blender render preset (default: balanced)")
    ap.add_argument("--render-cmd", default=config.RENDER_CMD, help="shell command template when --renderer custom is used (supports {round_dir}, {scene}, {frames_dir}, {video}, {gpu}, {gpus}, {fps}, {frames})")
    ap.add_argument("--render-workers", default=config.RENDER_WORKERS, help="parallel render worker count or 'auto'")
    return ap


def main(argv=None):
    global ACTIVE_BACKEND, ACTIVE_RENDERER, GATE_GPUS
    ap = _build_parser()
    args = ap.parse_args(argv)
    GATE_GPUS = [int(x) for x in args.gate_gpus.split(",") if x.strip() != ""]
    ACTIVE_BACKEND = client.set_backend(args.backend)
    ACTIVE_RENDERER = renderers.set_active_renderer(
        spec=args.renderer,
        profile=args.render_profile,
        render_cmd=args.render_cmd,
        workers=args.render_workers,
    )
    os.environ.update(ACTIVE_RENDERER.env_vars())
    ready, why = config.backend_ready(ACTIVE_BACKEND, BACKENDS)
    if not ready and not args.dry_run and not (args.rubric_only and args.offline):
        print(
            f"[argus] backend '{args.backend}' is not usable: {why}. Falling back to --dry-run "
            "(configure it as described in README.md to run for real).",
            file=sys.stderr, flush=True,
        )
        args.dry_run = True
    if args.task:
        args.task = materialize_task(args.task, os.path.join(W, "argus_auto_runs", args.exp or "_tasks"))
    if args.dry_run and not args.rubric_only:
        if not args.exp or not args.task:
            ap.error("--exp and --task are required unless --rubric-only is used")
        return dry_run(args, ready, why)
    if args.rubric_only:
        print(json.dumps(single_report(args.rubric_only, args.offline), indent=2, ensure_ascii=False))
        return
    if not args.exp or not args.task:
        ap.error("--exp and --task are required unless --rubric-only is used")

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
    with open(args.task) as f:
        task_text = f.read()
    target_frames = infer_target_frames(task_text)
    if args.wall_min > 0:
        DEADLINE[0] = time.time() + 60.0 * args.wall_min
    lib_path = os.path.join(exp_dir, "library", "skills.json")
    library = json.load(open(lib_path)) if os.path.exists(lib_path) else []
    seeded_cards = []
    if args.library and not library:
        library = json.load(open(args.library))
        seeded_cards = list(library)
        library = [] if args.seed_mode == "gate" else library
        if library:
            library_io.save_library(exp_dir, library, args.exp, log_fn)
    rejected_history = []

    log_fn(f"=== ARGUS START: exp={args.exp}, wall_min={args.wall_min or 'none'}, backend={args.backend} ({ACTIVE_BACKEND['model']}), gpu={args.gpu}, gate_parallel={args.gate_parallel}, zero_start={not bool(args.seed_round)}, chain_gates={args.chain_gates}, warm_start={args.warm_start}, pareto_polish={args.pareto_polish}, rounds={args.rounds}, target_frames={target_frames} ===")
    if seeded_cards:
        log_fn(f"Seed skill library {args.library}: {len(seeded_cards)} verified cards -> " + ("round-0 gate candidates" if args.seed_mode == "gate" else "round 0 student"))
    checks = run_check_first_search(task_text, exp_dir, log_fn)

    best_round = f"{args.exp}_r0"
    r0_dir = os.path.join(W, "rounds", best_round)
    if args.seed_round and not find_round_video(r0_dir):
        _clone_round_dir(args.seed_round, best_round, clean_transient=False, log_fn=log_fn)
        log_fn(f"Seeded {best_round} from existing round {args.seed_round}.")
    elif not find_round_video(r0_dir):
        run_fresh_round(best_round, args.task, seeded_cards if args.seed_mode == "round0" else [], gpu=args.gpu, minutes=args.r0_min, target_frames=target_frames, log_fn=log_fn)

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
        library_io.save_library(exp_dir, library, args.exp, log_fn)

        ranked_wins = sorted(kept_tuples, key=lambda x: (x[3], x[0].get("key_event_score", 0), x[2], x[4]), reverse=True)
        best_after_gates = chained_best if args.chain_gates else ranked_wins[0][1]
        log_fn(f"Library updated: now holds {len(library)} verified skills! Best after gating = {best_after_gates} (from {len(kept_tuples)} adopted gates)")
        best_round = best_after_gates

        if not args.chain_gates and len(ranked_wins) > 1:
            log_fn(f"=== Incremental 1-by-1 Surgical Merge of {len(ranked_wins) - 1} runner-up winning card(s) onto {best_round} ===")
            for mi, (m_card, m_wround, _, _, _) in enumerate(ranked_wins[1:], start=1):
                merge_name = f"{args.exp}_r{r}_m{mi}"
                if not fits(args.gate_min + STUDENT_GRACE + JUDGE_MIN + 6, f"merge {mi} ('{m_card['name']}')", log_fn):
                    break
                m_diag = teacher_diagnose(best_round, task_text, checks, exp_dir, f"{r}_premerge_{mi}", log_fn)
                if m_diag.get("solved") and m_diag.get("all_checks_passed") and m_diag.get("visual_quality_1_to_5", 0) >= 5:
                    log_fn(f"Champion {best_round} already reached 5/5! Skipping remaining merges.")
                    break
                m_card_file = os.path.join(exp_dir, f"search_r{r}", f"merge_card_{mi}.md")
                tail = ""
                np_path = os.path.join(W, "rounds", m_wround, "NOTES.md")
                if os.path.exists(np_path):
                    tail = "\n\n### Reference Notes From Winning Sibling Gate\n" + open(np_path, errors="ignore").read().strip()[-1000:] + "\n"
                with open(m_card_file, "w") as f:
                    f.write(format_card_md(m_card) + tail)
                fb_dir = m_diag.get("diag_dir", "")
                log_fn(f"  [Incremental Merge {mi}] Applying '{m_card['name']}' onto '{best_round}' -> {merge_name} on GPU {args.gpu} ({args.gate_min} min)...")
                cmd = _gate_cmd(best_round, m_card_file, merge_name, args.gpu, args.gate_min, fb_dir=fb_dir, force_fb_for_non_ds=True)
                merge_env = dict(os.environ, OMP_NUM_THREADS="16")
                merge_env.update(ACTIVE_RENDERER.env_vars())
                merge_env["ARGUS_RENDER_PROMPT"] = ACTIVE_RENDERER.student_prompt_block(args.gate_min, target_frames)
                subprocess.run(cmd, cwd=W, env=merge_env)
                nf_m = wait_blender_settled(merge_name, target_frames=target_frames)
                cmp_dir = os.path.join(exp_dir, f"merge_cmp_{best_round}_vs_{merge_name}")
                verdict = pair_judge_noref(task_text, checks, best_round, merge_name, cmp_dir, target_fix=m_card.get("fixes", ""), preserved_strengths=m_diag.get("preserved_strengths", []), key_event=m_diag.get("key_event"))
                ov_m, sc_m = verdict["overall"], verdict.get("scores", {})
                ca_m, cb_m = verdict.get("checks_a", 0), verdict.get("checks_b", 0)
                if judge.should_adopt(verdict):
                    log_fn(f"  [Incremental Merge {mi}] ACCEPTED {merge_name} over {best_round} (checks {ca_m}->{cb_m}, scores={sc_m}, overall={ov_m:+d}, {nf_m} fr)!")
                    best_round = merge_name
                else:
                    log_fn(f"  [Incremental Merge {mi}] REJECTED {merge_name} (checks {ca_m}->{cb_m}, scores={sc_m}, overall={ov_m:+d}); keeping {best_round}.")
                    _prune_round_frames(merge_name, log_fn=log_fn)
                _prune_round_frames(m_wround, log_fn=log_fn)

    log_fn(f"=== ARGUS COMPLETE: BEST ROUND = {best_round}, VERIFIED SKILLS = {len(library)}, VERIFIED CHECKS = {len(checks)} ===")


if __name__ == "__main__":
    main()
