---
name: argus
description: "Run Argus (search -> skill cards -> teacher verification) on a Blender 3D/physics video task, or look up and apply the verified Argus skill cards. Use when the user asks to learn, improve or verify a Blender shot with Argus, to run an Argus case, or to see which Argus skills exist."
---

# Argus

Argus lets an agent improve from external knowledge and keeps only what a teacher verified. The repository is at
`__ARGUS_REPO__` (filled in by `scripts/install_codex.sh`). Read its `README.md` before a live run.

## Verified skills are already loaded

Every verified card is installed as its own Codex skill named `argus-<card>` (for example
`argus-leak-proof-flip-setup-for-a-basin`). When a Blender task matches one, use that skill directly; you do not need
to run Argus for it. List them with:

```bash
cd __ARGUS_REPO__ && python -m argus.integrations.codex.skills --list
```

## Run Argus on a task

Live runs need Linux with an NVIDIA GPU, Blender 4.5, ffmpeg, Node.js and an OpenAI-compatible endpoint. They take
2.5-4 hours per task. Always do the dry run first and show the user what it printed.

```bash
cd __ARGUS_REPO__
set -a; . workspace/argus.env; set +a          # written by scripts/setup_workspace.sh; stop and ask if it is missing
python -m argus.config                         # check paths
python -m argus --exp <name> --task <task.md> --backend gpt --dry-run
python -m argus --exp <name> --task <task.md> --backend gpt --gpu 0 \
    --gate-parallel 2 --no-chain-gates --warm-start --pareto-polish --rounds 2 --r0-min 48 --gate-min 45 --improve-min 45
```

A task is a markdown brief in the style of `tasks/vase_shatter.md`: what the shot must show, real-world scale and
timing, required simulation, materials, camera, the assets it may read, and the output files. To start from an
existing verified library, add `--library examples/cases/<case>/skill_library/skills.json`.

Long runs: start them with `nohup ... &` or inside `tmux`, then report the log path
`workspace/argus_auto_runs/<name>/argus.log`. Results: one video per round in
`workspace/rounds/<round>/out/video.mp4` and the verified cards in `workspace/argus_auto_runs/<name>/library/skills.json`.
When `ARGUS_CODEX_SKILLS_DIR` is set (the setup script sets it), each newly verified card is also installed as an
`argus-*` Codex skill; tell the user to start a new Codex session to load them.

## Reproduce a case

```bash
bash examples/cases/kitchen_sink/reproduce.sh               # dry run with the 5 sink cards, no GPU
bash examples/cases/kitchen_sink/reproduce.sh --render r2   # rebuild the delivered film (about 1.5 h on one GPU)
```

## Rules

- Watch result videos in full before calling a round better; the automatic judge can be wrong.
- Never print or commit API keys (`workspace/codex_home_*/key.env`).
- Shots must look like real footage at real speed unless the brief asks otherwise.
