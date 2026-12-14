# One round of Argus

![One round of Argus](figures/argus_one_round.png)

*One round of Argus (Fig. 2 of the paper). The agent, in orange, attempts the task with skills from the skill library.
The teacher, in blue, judges the result. Knowledge search turns advice on the failure into skill cards. A card joins
the library only after the teacher has verified it on a rerun of the failed task.*

How the numbered steps map to the code in this repo:

| step | what happens | where |
|---|---|---|
| before 1 | knowledge search first finds the checks for this shot (rubric rules), the teacher validates them | `run_check_first_search`, `argus/library/` |
| 1 Attempt | round 0: a Codex student writes and runs `make_scene.py` and renders the video (`--library` seeds it with cards) | `run_fresh_round`, `argus/students/student.sh` |
| 2 Judge | the teacher measures the frames and code against the checks | `teacher_diagnose`, `argus/teacher/` |
| 3 Fail | the diagnosed symptom goes to knowledge search, which proposes candidate skill cards; every step must quote a page it read, and Blender API names are checked offline against the real 4.5 API | `search_mixed_sources_for_failures`, `argus/search/` |
| 4 Verify | one gate per card, in parallel: copy the base round, apply only that card, re-render; the teacher compares gate and base | `run_gate_candidates`, `argus/students/gate.sh` |
| 5 Pass | Save accepted cards with their evidence. For parallel tests, try merging each remaining winner onto the strongest result and compare again. | [Runner](../argus/runner/main.py) · [Skill library](../argus/runner/cards.py) |

### How the teacher's gates work

A gate is a controlled experiment. `argus/students/gate.sh` clones the base round, writes a surgical `TASK.md` that contains
the diagnosed gap, a "do not regress" list and exactly one skill card, then runs the student on it. The teacher then
compares base (A) and gate (B) (`pair_judge_noref` in `argus/runner/review.py`):

* **Measurements** (`argus/teacher/telemetry.py`, `probe_runner.py` + `camera_probe.py` inside Blender): frame count,
  pops/flashes between frames, frozen stretches, when the action ends, and whether the subject stays in frame.
* **Rubric library** (`argus/library/`): rules found by search and frozen in `data/rubric_library.json`. A rule may
  **veto** only if it passed validation on real labelled rounds (`verify_rubrics.gate`: on the dev split it must catch at
  least 2/3 of true defects with at most one false alarm). All other rules are advisory. Shot-specific rules found by
  search at run time are added only after the same real-data validation.
* **Substance check** (`argus/teacher/substance_check.py`): a reviewer that is not shown the brief describes what each
  substance looks like over time (e.g. "the poured stream is colourless, it turns brown in the glass"). The continuity
  part carries veto power only because its labelled validation (`data/substance_verification.json`) passes the same
  gate.
* **Blind review** (`argus/teacher/blind_review.py`): an independent model describes both clips without the brief. A
  second call lists mismatches with the brief. Both are cached by content hash.
* **Pairwise judge**: high-res hero frame + contact sheet + 1:1 detail crop of A and B, shown in both orders
  (position-swapped). It scores look / motion / task / overall in −2..+2.

### Adoption criteria

[The decision rule](../argus/runner/review.py) rejects a repair if it introduces a vetoed failure, passes fewer checks or fails the [key event comparison](../argus/teacher/key_event.py). For a weak event, the intended motion must visibly improve. For example, better lighting alone cannot repair an implausible fracture.

A positive overall vote then suffices. A tie can pass with more successful checks, a gain of at least two points across the three axes without regression, or a decisive improvement to a weak key event with no axis regression. Eligible near misses can receive one refinement attempt before another comparison.

The runner saves the evidence for accepted repairs in `$ARGUS_WORKSPACE/argus_auto_runs/<exp>/library/skills.json`.
