"""Replay the key-event gate on finished gate pairs from their videos (PAID: 2 judge calls per pair).

  python tests/keyevent_replay.py EXP_DIR DIAG_SUBDIR TASK_MD BASE_VIDEO CAND_VIDEO [LABEL]
Uses the key_event block stored in EXP_DIR/DIAG_SUBDIR/evidence.json (what the run's teacher wrote), extracts all frames of both
videos, runs teacher/key_event.judge_key_event and prints the per-defect gate decision. Written to check the
per-defect rule against what the C22 runs actually adopted.
"""
import argparse, json, os, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import argus.runner.main as M

parser = argparse.ArgumentParser(description="Replay a key event with two videos and the original diagnosis.")
parser.add_argument("experiment", type=Path)
parser.add_argument("diagnosis")
parser.add_argument("task", type=Path)
parser.add_argument("base_video", type=Path)
parser.add_argument("candidate_video", type=Path)
parser.add_argument("label", nargs="?")
args = parser.parse_args()
label = args.label or args.candidate_video.parent.parent.name
ke = json.loads((args.experiment / args.diagnosis / "evidence.json").read_text()).get("key_event")
if not ke:
    parser.error("The selected diagnosis has no key event")
task = args.task.read_text()
out = os.path.join(M.W, "argus_auto_runs", "keyevent_replay", label)
with tempfile.TemporaryDirectory(prefix="kereplay_") as tmp:
    fa, fb = Path(tmp) / "a", Path(tmp) / "b"
    for v, d in ((args.base_video, fa), (args.candidate_video, fb)):
        d.mkdir()
        subprocess.run(["ffmpeg", "-loglevel", "error", "-i", v, d / "%04d.png"], check=True)
    res = M.KE.judge_key_event(M.llm_json, task, ke, str(fa), str(fb), out, n_frames=len(list(fa.iterdir())))
if res.get("skipped") or any(res[key].get("invalid") for key in ("ab", "ba")):
    raise SystemExit(f"Incomplete comparison. Check frames and model responses in {out}")
ok, why = M.KE.key_event_gate(res)
print(f"REPLAY {label}: score {res['score']:+d} improved {res.get('defects_improved')} worse {res.get('defects_regressed')} "
      f"complete {res.get('defect_check')} -> {'ADOPT-OK' if ok else 'BLOCK'} | {why}", flush=True)
for o in ("ab", "ba"):
    print(f"  {o}: winner={res[o].get('winner')} known_a={res[o].get('known_a')} known_b={res[o].get('known_b')}")
