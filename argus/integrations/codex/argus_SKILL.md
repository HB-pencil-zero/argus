---
name: argus
description: "Run Argus (search -> skill cards -> teacher verification) on a 3D/physics video task, or look up and apply the verified Argus skill cards. Use when the user asks to learn, improve or verify a Blender or custom-rendered shot with Argus, to run an Argus case, or to inspect verified Argus skills."
---

# Argus

Argus lets an agent improve from external knowledge and keeps only what a teacher verified. The repository is at
`__ARGUS_REPO__` (filled in by `argus skills install --with-argus` or `scripts/install_codex.sh`). Read its `README.md`
before a live run.

## Verified skills are already loaded

Every verified card is installed as its own skill named `argus-<card>` (for example
`argus-leak-proof-flip-setup-for-a-basin`). When a task matches one, use that skill directly; you do not need to run
Argus for it. List installed skills or browse bundled packs with:

```bash
cd __ARGUS_REPO__
argus skills list
argus skills catalog
```

## Run Argus on a task

Live Blender runs need Linux with an NVIDIA GPU, Blender 4.5, ffmpeg, Node.js, and an OpenAI-compatible endpoint.
Always run environment checks and a dry run first:

```bash
cd __ARGUS_REPO__
set -a; . workspace/argus.env; set +a          # created by `argus init` / scripts/setup_workspace.sh
argus doctor
argus renderers
argus run --exp <name> --task <task.md> --backend gpt --dry-run
argus run --exp <name> --task <task.md> --backend gpt --gpu 0 \
    --renderer blender-balanced --gate-parallel 2 --no-chain-gates --warm-start --pareto-polish \
    --rounds 2 --r0-min 48 --gate-min 45 --improve-min 45
```

A task is a markdown brief in the style of `tasks/vase_shatter.md`. To seed with an existing verified library, add
`--library examples/cases/<case>/skill_library/skills.json`. Use `--renderer blender-eevee` or `--renderer blender-fast`
for quicker previews, or `--renderer custom --render-cmd "..."` for non-Blender renderers.

Long runs: start them with `nohup ... &` or inside `tmux`, then report `workspace/argus_auto_runs/<name>/argus.log`.
Each round writes `workspace/rounds/<round>/out/video.mp4` and verified skills land in
`workspace/argus_auto_runs/<name>/library/skills.json`.

## Reproduce a case

```bash
bash examples/cases/kitchen_sink/reproduce.sh               # dry run with the 5 sink cards, no GPU
bash examples/cases/kitchen_sink/reproduce.sh --render r2   # rebuild the delivered film
```

## Rules

- Watch result videos in full before calling a round better; the automatic judge can be wrong.
- Never print or commit API keys (`workspace/codex_home*/key.env`).
- Shots must look like real footage at real speed unless the brief asks otherwise.
