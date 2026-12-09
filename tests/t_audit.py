"""Offline unit test of the search evidence audit (no network): verbatim-quote matching, per-step support,
numeric-claim pruning, enum/identifier safety, task-given numbers, URL layer classification.
Run: python tests/t_audit.py   (from the repo root, or with the repo on PYTHONPATH)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from argus.search import agentic_search as A
page = A._norm_txt("The Volume Absorption node allows light to be absorbed as it passes through the volume. Density: 10 by default.\n Beer’s  law — T = exp(-sigma d).")
assert A.quote_in_page("The Volume Absorption node allows light to be absorbed", page)
assert A.quote_in_page("Beer's law - T = exp", page)
assert A.quote_in_page("Volume Absorption node allows ... Density: 10 by default", page)
assert not A.quote_in_page("Density: 20 by default", page)
# monkeypatch support check
A._support_check = lambda steps, quotes, *a: {1: {"supported_by": ["q1"], "why": "names node", "numeric_claims": [{"value": "0.55", "kind": "fact", "labelled_guess": False}, {"value": "10", "kind": "setting", "labelled_guess": False}]},
                                             2: {"supported_by": [], "numeric_claims": []}}
cards = [{"name": "Cola Stream", "check": "x", "do": ["Add a Volume Absorption node with Density 10. Real cola transmits 0.55 of light per cm. Connect it to Volume.", "Tilt bottle 30 degrees."],
          "evidence": [{"step": 1, "url": "https://docs.blender.org/x/", "quote": "The Volume Absorption node allows light to be absorbed"},
                       {"step": 2, "url": "https://fake.com", "quote": "made up quote here"}]}]
out = A.audit_cards_per_step(cards, {"https://docs.blender.org/x": "The Volume Absorption node allows light to be absorbed as it passes through the volume. Density: 10 by default."}, "", "", "", print)
import json; print(json.dumps(out[0]["do"], indent=1)); print(out[0]["dropped_numeric_claims"], out[0]["grounding"])
# regression: never tag digits inside enum strings / identifiers
A._support_check = lambda steps, quotes, *a: {1: {"supported_by": ["q1"], "why": "x", "numeric_claims": [{"value": "2", "kind": "setting", "labelled_guess": False}, {"value": "1", "kind": "setting", "labelled_guess": False}, {"value": "4", "kind": "setting", "labelled_guess": False}]}}
cards = [{"name": "vor", "check": "x", "do": ["Create ShaderNodeTexVoronoi with voronoi_dimensions='2D', feature='F1', Scale 4 on The Volume Absorption node allows light."],
          "evidence": [{"step": 1, "url": "https://docs.blender.org/x/", "quote": "The Volume Absorption node allows light to be absorbed"}]}]
out = A.audit_cards_per_step(cards, {"https://docs.blender.org/x": "The Volume Absorption node allows light to be absorbed as it passes."}, "", "", "", print)
print(out[0]["do"][0]); assert "'2D'" in out[0]["do"][0] and "'F1'" in out[0]["do"][0] and "4 [starting guess]" in out[0]["do"][0]
print("t_audit OK")
# search test 2: numbers from the task/brief are not world facts (never deleted), even if the checker calls them facts
A._support_check = lambda steps, quotes, *a: {1: {"supported_by": ["q1"], "why": "x", "numeric_claims": [{"value": "24", "kind": "fact", "labelled_guess": False}, {"value": "9.81", "kind": "fact", "labelled_guess": False}]}}
cards = [{"name": "fps", "check": "x", "do": ["Render at 24 fps derived from 240 frames over 10 seconds. The Volume Absorption node allows light. Gravity is 9.81 here."],
          "evidence": [{"step": 1, "url": "https://docs.blender.org/x/", "quote": "The Volume Absorption node allows light to be absorbed"}]}]
out = A.audit_cards_per_step(cards, {"https://docs.blender.org/x": "The Volume Absorption node allows light to be absorbed as it passes."}, "", "", "", print, given_text="Shot: 240 frames at 24 fps, 10 seconds.")
print(out[0]["do"][0]); assert "24 fps" in out[0]["do"][0] and "9.81" not in out[0]["do"][0]
assert A.url_layer("https://docs.blender.org/api/current/bpy.types.Volume.html") == "api" and A.url_layer("https://80.lv/articles/x") == "craft" and A.url_layer("https://arxiv.org/abs/1") == "reality"
print("t_audit search test 2 OK")
