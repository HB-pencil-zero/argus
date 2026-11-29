"""Replay the key-event gate on finished gate pairs from their videos (PAID: 2 judge calls per pair).

  python tests/keyevent_replay.py EXP_DIR DIAG_SUBDIR TASK_MD BASE_VIDEO CAND_VIDEO [LABEL]
Uses the key_event block stored in EXP_DIR/DIAG_SUBDIR/evidence.json (what the run's teacher wrote), extracts all frames of both
videos, runs teacher/key_event.judge_key_event and prints the per-defect gate decision. Written by Claude C22 11-29 to check the
per-defect rule against what the C22 runs actually adopted.
"""
import json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import argus.runner.main as M

exp, dsub, task_md, va, vb = sys.argv[1:6]
label = sys.argv[6] if len(sys.argv) > 6 else os.path.basename(os.path.dirname(os.path.dirname(vb)))
ke = json.load(open(os.path.join(exp, dsub, "evidence.json"))).get("key_event") or {}
tmp = tempfile.mkdtemp(prefix="kereplay_")
fa, fb = os.path.join(tmp, "a"), os.path.join(tmp, "b")
for v, d in ((va, fa), (vb, fb)):
    os.makedirs(d)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-i", v, os.path.join(d, "%04d.png")], check=True)
out = os.path.join(M.W, "argus_auto_runs", "keyevent_replay", label)
res = M.KE.judge_key_event(M.llm_json, open(task_md).read(), ke, fa, fb, out, n_frames=len(os.listdir(fa)))
ok, why = M.KE.key_event_gate(res)
print(f"REPLAY {label}: score {res['score']:+d} improved {res.get('defects_improved')} worse {res.get('defects_regressed')} "
      f"complete {res.get('defect_check')} -> {'ADOPT-OK' if ok else 'BLOCK'} | {why}", flush=True)
for o in ("ab", "ba"):
    print(f"  {o}: winner={res[o].get('winner')} known_a={res[o].get('known_a')} known_b={res[o].get('known_b')}")
subprocess.run(["rm", "-rf", tmp])
