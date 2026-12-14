#!/bin/bash
# snowfall_at_dusk: snow falls at dusk by a street lamp (Argus teaching run, transfer test, 2026-11-22). See README.md.
#   reproduce.sh                  dry run: Argus on this task, round 0 seeded with the round-1 library (no model calls, no GPU)
#   reproduce.sh --live           the same run for real
#   reproduce.sh --live-zero      real run from an EMPTY library: Argus must search for and verify its own cards
#   reproduce.sh --render [ROUND] [DIR]
#                                 rebuild a delivered round from its own scripts (default dusk_gpt_r1);
#                                 needs the outdoor assets: python scripts/fetch_assets.py --all
#   reproduce.sh --scene ROUND DIR
#                                 only unpack a round's scripts with paths filled in (any round; run it as its NOTES.md says)
# Env: ARGUS_WORKSPACE, ARGUS_BLENDER (Blender 4.5), ARGUS_PYTHON, ARGUS_ASSETS, ARGUS_GPU (default 0),
#      ARGUS_BACKEND (default gpt), ARGUS_EXP, ARGUS_ROUNDS (default 1), ARGUS_WALL_MIN.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../.." && pwd)
export PYTHONPATH=$REPO${PYTHONPATH:+:$PYTHONPATH}
export ARGUS_WORKSPACE=${ARGUS_WORKSPACE:-$REPO/workspace}
export ARGUS_ASSETS=${ARGUS_ASSETS:-$ARGUS_WORKSPACE/assets_scenes}
PYB=${ARGUS_PYTHON:-python3}
ARGS=(--task "$REPO/tasks/snowfall_at_dusk.md" --backend "${ARGUS_BACKEND:-gpt}" --gpu "${ARGUS_GPU:-0}"
      --gate-parallel 2 --no-chain-gates --warm-start --pareto-polish --rounds "${ARGUS_ROUNDS:-1}"
      --r0-min 120 --gate-min 75 --improve-min 60 --wall-min "${ARGUS_WALL_MIN:-0}")
cd "$REPO"
case "${1:-}" in
  ""|--dry-run) exec "$PYB" -m argus --exp "${ARGUS_EXP:-case_snowfall_at_dusk}" "${ARGS[@]}" --library "$HERE/skill_library/skills.json" --dry-run ;;
  --live)       exec "$PYB" -u -m argus.runner.main --live --exp "${ARGUS_EXP:-case_snowfall_at_dusk}" "${ARGS[@]}" --library "$HERE/skill_library/skills.json" ;;
  --live-zero)  exec "$PYB" -u -m argus.runner.main --live --exp "${ARGUS_EXP:-case_snowfall_at_dusk_zero}" "${ARGS[@]}" ;;
  --render|--scene)
    R=${2:-dusk_gpt_r1}; D=${3:-$ARGUS_WORKSPACE/rounds/snowfall_at_dusk_${R}_render}
    if [ "$1" = --scene ]; then CMD="true"; else
      case $R in
    dusk_gpt_r1) CMD='$PY make_scene.py all' ;;                                   # GPT-6 Astra, round 1
    dusk_ds_r2)  CMD='$BLENDER -b -P make_scene.py -- full' ;;                     # DeepSeek, 3 task cards
        *) echo "--render knows the shown rounds only; use --scene $R DIR and follow rounds/$R/NOTES.md" >&2; exit 2 ;;
      esac
    fi
    exec bash "$HERE/../_render_teaching_round.sh" "$HERE" "$R" "$D" "$CMD" ;;
  *) echo "unknown option $1" >&2; exit 2 ;;
esac
