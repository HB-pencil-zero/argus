#!/bin/bash
# Shared driver for examples/cases/<case>/reproduce.sh (sourced settings: CASE, TASK, BUILD_CMD).
#   reproduce.sh            dry run of a fresh Argus run on this case, seeded with the case's verified skill library
#                           (no model calls, no GPU; writes $ARGUS_WORKSPACE/argus_auto_runs/<exp>/dry_run/)
#   reproduce.sh --live     the same run for real: zero-start student round 0 that receives the verified cards, then one
#                           teacher round (diagnosis -> search -> gates -> merges). Needs Blender 4.5 + GPU + relay
#                           (see README.md "Configure"); about 3-4 h on one RTX PRO 6000.
#   reproduce.sh --live-zero
#                           real run from an EMPTY library: Argus must search for and verify its own cards
#                           (--dry-run-zero: the same, dry)
#   reproduce.sh --scene D [fresh|original]
#                           copy the packaged scene scripts of the shipped best round (default: $BEST, i.e. the round
#                           shown in media/) into D with the machine paths filled in from ARGUS_* and print the
#                           build/render command the student documented (also in that round's NOTES.md).
# Env: ARGUS_WORKSPACE (default <repo>/workspace), ARGUS_GPU (default 0), ARGUS_BACKEND (default gpt),
#      ARGUS_EXP (default case_<case>), ARGUS_ROUNDS (default 1), ARGUS_R0_MIN / ARGUS_GATE_MIN / ARGUS_IMPROVE_MIN
#      (student budgets in minutes; a case may set R0_MIN/GATE_MIN, e.g. longer ones for Mantaflow fire), 
#      ARGUS_SEED_MODE (round0 | gate; a case may set SEED_MODE), ARGUS_WALL_MIN (whole-run wall clock in minutes; gates /
#      merges / rounds that no longer fit are skipped instead of being cut by an outer timeout; 0 = no limit).
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[1]:-$0}")" && pwd)
REPO=$(cd "$HERE/../../.." && pwd)
export PYTHONPATH=$REPO${PYTHONPATH:+:$PYTHONPATH}
export ARGUS_WORKSPACE=${ARGUS_WORKSPACE:-$REPO/workspace}
PY=${ARGUS_PYTHON:-python3}
EXP=${ARGUS_EXP:-case_$CASE}
ARGS=(--task "$REPO/tasks/$TASK" --backend "${ARGUS_BACKEND:-gpt}" --gpu "${ARGUS_GPU:-0}"
      --renderer "${ARGUS_RENDERER:-blender}" --render-profile "${ARGUS_RENDER_PROFILE:-balanced}"
      --gate-parallel 2 --no-chain-gates --warm-start --pareto-polish
      --rounds "${ARGUS_ROUNDS:-1}" --seed-mode "${ARGUS_SEED_MODE:-${SEED_MODE:-round0}}"
      --r0-min "${ARGUS_R0_MIN:-${R0_MIN:-48}}" --gate-min "${ARGUS_GATE_MIN:-${GATE_MIN:-45}}"
      --improve-min "${ARGUS_IMPROVE_MIN:-${IMPROVE_MIN:-40}}" --wall-min "${ARGUS_WALL_MIN:-0}")
cd "$REPO"
case "${1:-}" in
  ""|--dry-run) exec "$PY" -m argus --exp "$EXP" "${ARGS[@]}" --library "$HERE/skill_library/skills.json" --dry-run ;;
  --live)       exec "$PY" -u -m argus.runner.main --exp "$EXP" "${ARGS[@]}" --library "$HERE/skill_library/skills.json" ;;
  --dry-run-zero) exec "$PY" -m argus --exp "${EXP}_zero" "${ARGS[@]}" --dry-run ;;
  --live-zero)  exec "$PY" -u -m argus.runner.main --exp "${EXP}_zero" "${ARGS[@]}" ;;
  --scene)
    D=${2:?usage: reproduce.sh --scene <empty dir> [fresh|original]}; SRC=${3:-${BEST:-original}}; mkdir -p "$D"
    cp -R "$HERE/$SRC/scene/." "$D/"
    [ "$SRC" = fresh ] && BUILD_CMD=${FRESH_BUILD_CMD:-$BUILD_CMD}
    : "${ARGUS_ASSETS:=$ARGUS_WORKSPACE/assets_scenes}"
    find "$D" -type f \( -name '*.py' -o -name '*.txt' -o -name '*.inc' -o -name '*.sh' -o -name '*.json' \) -print0 |
      xargs -0 sed -i.bak -e "s#@ARGUS_ASSETS@#$ARGUS_ASSETS#g" -e "s#@ARGUS_BLENDER@#${ARGUS_BLENDER:-blender}#g" \
        -e "s#@ARGUS_PYTHON@#${ARGUS_PYTHON:-python3}#g" -e "s#@ARGUS_TMP@#${ARGUS_TMP:-/dev/shm/argus_tmp}#g" \
        -e "s#@ARGUS_WORKSPACE@#$ARGUS_WORKSPACE#g" -e "s#@ARGUS_REPO@#$REPO#g"
    find "$D" -name '*.bak' -delete
    echo "scene scripts -> $D"; echo "documented build/render command (run inside $D):"; echo "  $BUILD_CMD" ;;
  *) echo "unknown option $1" >&2; exit 2 ;;
esac
