# Use skill cards in Argus and Codex

Run commands from the repository root. See [live setup](setup.md) for the Blender environment.

Each choice below is independent of the others.

**1. Install Argus itself (the runner).** Only needed to *run* Argus: new tasks, new cards, or rebuilding the cases. It
needs the GPU machine described in the setup guide; set it up with `scripts/setup_workspace.sh`. Using cards in Codex (2b)
does not need it: only `python3`, no GPU, no API key.

**2. Connect your own Codex** (CLI or desktop app) with `scripts/install_codex.sh`. Codex loads every folder in its
skills directory (`~/.codex/skills`, or `$CODEX_HOME/skills`) and uses a skill on its own when a task matches its
description. Three independent switches:

| switch | what it does | default |
|---|---|---|
| a. `--argus` / `--no-argus` | the `argus` skill: tells Codex how to run this repo (dry run, live run, reproduce a case, where results go), so you can say "use Argus to learn tasks/vase_shatter.md" | on |
| b. `--cards all` / `--cards none` / `--cards kitchen_sink,vase_shatter` | verified skill cards, one Codex skill per card (`argus-<card>`), from the cases in `examples/cases/` | all |
| c. `--auto-export` / `--no-auto-export` | each card the teacher verifies in a later Argus run is exported to Codex at once (sets `ARGUS_CODEX_SKILLS_DIR` in `workspace/argus.env`) | on, if the workspace exists |

```bash
bash scripts/install_codex.sh                                 # a + b + c
bash scripts/install_codex.sh --no-argus --no-auto-export     # only the cards (no Argus install needed)
bash scripts/install_codex.sh --cards none                    # only the argus skill
bash scripts/install_codex.sh --cards kitchen_sink            # argus skill + the 5 sink cards
python3 -m argus.integrations.codex.skills --list         # what is installed
bash scripts/install_codex.sh --remove                        # undo all of it
```

Open a new Codex session afterwards (skills are read at start-up). Only folders that Argus wrote (marked with
`.argus_skill.json`) are ever overwritten or removed; your own skills are left alone. Tested 2026-12-01 with Codex CLI
0.153: a new session listed the skills and chose `argus-leak-proof-flip-setup-for-a-basin` for a leaking sink.

**3. When you run Argus: start with or without cards.**

| choice | how |
|---|---|
| start from an empty library: Argus searches and verifies its own cards (what the paper measures) | default; no `--library` |
| start with verified cards in round 0 | `--library examples/cases/<case>/skill_library/skills.json` |
| start with cards, but each must re-earn its place in a gate | add `--seed-mode gate` |
| do not export this run's new cards to Codex | `--no-codex-export` (overrides 2c for one run) |

Every case's `reproduce.sh` offers both: `--live` (with the case's cards) and `--live-zero` (empty library).

The Codex students *inside* an Argus run always use their own `CODEX_HOME` under `workspace/`, so whatever you install
in your own Codex never leaks into an experiment.
