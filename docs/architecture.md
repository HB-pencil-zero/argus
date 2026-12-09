# Architecture & Experiment Loop

Argus turns noisy external advice into verified, reusable skills without updating model weights.

![One round of Argus](figures/argus_one_round.png)

---

## 1. One Round of Argus

| Step | What Happens | Code Entry |
|---|---|---|
| **Before 1 (Checks)** | Knowledge search finds shot-specific review criteria; the teacher validates each check on labelled positive/negative examples before allowing it to veto anything. | `argus/library/rubric_integration.py`, `argus/search/rubric_search.py` |
| **1. Attempt** | The student agent builds the scene script and renders `out/frames/` + `out/video.mp4` using currently verified skills (if any). | `argus/runner/main.py` (`run_fresh_round`), `argus/students/` |
| **2. Diagnose** | The teacher collects objective telemetry, runs validated rubric vetoes, blind & substance reviews, and key-event checks, producing `diagnosis.md`. | `argus/runner/judge.py`, `argus/teacher/` |
| **3. Search** | Targeted knowledge search queries docs, forums, Q&A threads, papers, and repos for the top diagnosed symptoms; every step must quote a read source and pass offline API/numeric audits. | `argus/search/agentic_search.py`, `argus/search/card_audit.py` |
| **4. Gate** | Each candidate card is tested in isolation on a cloned base round (`gate.sh`), sharing unaffected simulation caches, then compared pairwise (position-swapped) against the base. | `argus/runner/main.py` (`run_gate_candidates`), `argus/students/gate.sh` |
| **5. Adopt & Merge** | Passing cards join `library/skills.json` (and optionally export as Codex skills). If multiple cards pass, a warm-start / incremental merge consolidates them before the next round. | `argus/runner/library_io.py`, `argus/integrations/codex/skills.py` |

---

## 2. Repository Map

```text
argus/
  cli.py               Unified CLI & console script entrypoints
  config.py            Environment-driven paths, endpoints, and renderer settings
  renderers/           Pluggable renderers (base.py, blender.py, blender_render.py, custom.py)
  search/              Multi-turn search agent, HTTP fetcher, verbatim/numeric audit, 4.5 API checker
  library/             Rubric library, validation, and runtime telemetry checks
  teacher/             Frame/scene telemetry, Blender probes, blind/substance/fall/fire/key-event judges
  runner/              Main experiment loop, API client, visual evidence builders, judge, library I/O
  students/            Codex CLI runner/gate scripts and Python tool-calling students (DeepSeek/Qwen/GLM)
  integrations/        Standalone skill exporter for Codex / Claude Code
scripts/               setup_workspace.sh, install_codex.sh, fetch_assets.py, smoke_relay.py, dump_blender_api.py
tasks/                 Task briefs (*.md)
examples/              Reproducible packaged cases (cases/) and complete run libraries (skill_library/)
configs/               argus.env.example and codex_config.toml.example
docs/                  Modular guides (installation, skills, renderers, architecture)
tests/                 Offline unit/integration suite + paid live search check
```

---

## 3. Verification Discipline

Every skill card and rubric check is treated as a falsifiable hypothesis:
- **Checks** must catch known defects without false alarms on labelled rounds before gaining veto power.
- **Skill cards** must cite verbatim passages (`step_evidence`), drop unsourced numeric physics claims (`card_audit.py`), and demonstrate a verified win in a controlled gate rerun before entering `library/skills.json`.
