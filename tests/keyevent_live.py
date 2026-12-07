"""Live check of the rerun 2 key-event changes on existing rounds (PAID: ~10 model calls + one agentic search per case).

  python tests/keyevent_live.py BASE_ROUND [CAND_ROUND] [--search]
1. teacher_diagnose(BASE_ROUND) with the full-video motion sheet + key-event strip -> prints the key_event block.
2. if CAND_ROUND: pair_judge_noref(BASE, CAND) with the key-event judge -> prints scores, key-event score, adopt decision.
3. --search: one agentic search from that diagnosis -> prints key-event pages read and which cards attack the key event.
Rounds must exist under $ARGUS_WORKSPACE/rounds (symlinks are fine). Output: $ARGUS_WORKSPACE/argus_auto_runs/keyevent_live/.
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import argus.runner.main as M

args = [a for a in sys.argv[1:] if not a.startswith("--")]
base, cand = args[0], (args[1] if len(args) > 1 else "")
task = open(sys.argv[sys.argv.index("--task") + 1]).read() if "--task" in sys.argv else M.task_brief(os.path.join(M.W, "rounds", base))
exp = os.path.join(M.W, "argus_auto_runs", "keyevent_live", base)
os.makedirs(exp, exist_ok=True)
log = lambda m: print(m, flush=True)
diag = M.teacher_diagnose(base, task, [], exp, 0, log)
print("KEY_EVENT", json.dumps(diag.get("key_event"), indent=1, ensure_ascii=False))
print("FAILURES", [(f.get("id"), f.get("symptom", "")[:120]) for f in diag.get("failures", [])])
if cand:
    v = M.pair_judge_noref(task, [], base, cand, os.path.join(exp, f"gate_{cand}"), key_event=diag.get("key_event"),
                           preserved_strengths=diag.get("preserved_strengths", []))
    ke = v.get("key_event") or {}
    print("PAIR scores", v.get("scores"), "| key-event score", ke.get("score"), "|", M.KE.key_event_gate(ke)[1],
          "| ADOPT" if M._should_adopt(v) else "| REJECT")
    print("KE ab:", json.dumps(ke.get("ab"), ensure_ascii=False)[:700])
    print("KE ba:", json.dumps(ke.get("ba"), ensure_ascii=False)[:700])
if "--search" in sys.argv:
    cards = M.search_mixed_sources_for_failures(task, diag, exp, 0, log)
    t = json.load(open(os.path.join(exp, "search_r0", "agentic_search_trace.json")))
    print("READ layers", t.get("read_layer_counts"), "key pages", t.get("key_pages"))
    for c in cards:
        print("CARD", c["name"], "| KEY" if c.get("key_event_card") else "| other", c.get("key_grounding"), "|", c.get("fixes", "")[:150])
