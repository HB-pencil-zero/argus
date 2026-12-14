"""End-to-end search test against the live relay (PAID: ~15 model calls). Not part of the offline test suite.

Reproduces the "poured cola is transparent" case: runs one agentic search for two observed failures and prints which
pages were read and the evidence quotes on each card.
Usage: python tests/search_e2e.py [OUT_DIR]   (needs ARGUS_RELAY_BASE + ARGUS_SEARCH_KEY_ENV, see README)
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from argus import config
from argus.search import agentic_search as A

key = A._relay_key()
task = open(os.path.join(config.REPO, "tasks", "cola_fizz_pour.md")).read()
fails = [{"id": "F1", "symptom": "The cola pouring from the bottle is colourless/transparent like water for the first ~2 s; it only turns cola-brown once it is inside the glass.", "frames": "f000-f056"},
         {"id": "F2", "symptom": "The pour ends at ~2.5 s; the remaining 7 s are a static full glass.", "frames": "f060-f239"}]
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(str(config.WORKSPACE), "search_test_cola")
cards = A.run_agentic_search(task_text=task, failures=fails, search_mode="method", api_base=config.require_base(config.RELAY_BASE),
                             api_key=key, model=config.backends()["gpt"]["model"], max_tokens=16000, out_dir=out, log_fn=print, max_turns=12, visual_quality=3)
t = json.load(open(out + "/agentic_search_trace.json"))
print("READ:", t["read_urls"]); print("JUNK:", t["junk_visited"])
if not t["read_urls"] or not cards:
    raise SystemExit(f"Search returned no pages or no audited cards. Inspect {out}/agentic_search_trace.json")
for c in cards:
    print("\nCARD", c["name"], "| sources", c["sources"])
    for step in c.get("step_evidence", []):
        for ev in step.get("quotes", []):
            print("   EV", step["step"], ev["url"][:80], "|", ev["quote"][:140])
