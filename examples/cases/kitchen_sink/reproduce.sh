#!/bin/bash
# kitchen_sink: water fills a kitchen sink, then drains (Argus teaching run, 2026-11-21). See README.md.
#   reproduce.sh                       dry run: Argus on this task, round 0 seeded with the 5 verified sink cards
#                                      (no model calls, no GPU)
#   reproduce.sh --live                the same run for real (student round 0 gets the 5 cards, then one teacher round)
#   reproduce.sh --live-zero           real run from an EMPTY library: Argus must search for and verify its own cards
#   reproduce.sh --render [r0|r1|r2] [DIR]
#                                      re-run a delivered round's own pipeline (make_scene.py) to rebuild its film
#                                      (default r2, DIR default $ARGUS_WORKSPACE/rounds/kitchen_sink_<round>_render);
#                                      Mantaflow bake + Cycles render, about 1.5-2.5 h on one GPU
# Env: ARGUS_WORKSPACE, ARGUS_BLENDER (Blender 4.5), ARGUS_ASSETS (needs sink/blinds_4k.hdr: scripts/fetch_assets.py),
#      ARGUS_GPU (default 0), ARGUS_BACKEND (default gpt), ARGUS_EXP, ARGUS_ROUNDS (default 1), ARGUS_WALL_MIN.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../.." && pwd)
export PYTHONPATH=$REPO${PYTHONPATH:+:$PYTHONPATH}
export ARGUS_WORKSPACE=${ARGUS_WORKSPACE:-$REPO/workspace}
export ARGUS_ASSETS=${ARGUS_ASSETS:-$ARGUS_WORKSPACE/assets_scenes}
PY=${ARGUS_PYTHON:-python3}
ARGS=(--task "$REPO/tasks/kitchen_sink.md" --backend "${ARGUS_BACKEND:-gpt}" --gpu "${ARGUS_GPU:-0}"
      --gate-parallel 2 --no-chain-gates --warm-start --pareto-polish --rounds "${ARGUS_ROUNDS:-1}"
      --r0-min 90 --gate-min 75 --improve-min 60 --wall-min "${ARGUS_WALL_MIN:-0}")
cd "$REPO"
case "${1:-}" in
  ""|--dry-run) exec "$PY" -m argus --exp "${ARGUS_EXP:-case_kitchen_sink}" "${ARGS[@]}" \
                  --library "$HERE/skill_library/skills.json" --dry-run ;;
  --live)       exec "$PY" -u -m argus.runner.main --live --exp "${ARGUS_EXP:-case_kitchen_sink}" "${ARGS[@]}" \
                  --library "$HERE/skill_library/skills.json" ;;
  --live-zero)  exec "$PY" -u -m argus.runner.main --live --exp "${ARGUS_EXP:-case_kitchen_sink_zero}" "${ARGS[@]}" ;;
  --render)
    R=${2:-r2}; D=${3:-$ARGUS_WORKSPACE/rounds/kitchen_sink_${R}_render}
    [ -f "$HERE/rounds/$R/make_scene.py" ] || { echo "no round $R (use r0, r1 or r2)" >&2; exit 2; }
    [ -f "$ARGUS_ASSETS/sink/blinds_4k.hdr" ] || { echo "missing $ARGUS_ASSETS/sink/blinds_4k.hdr: run python scripts/fetch_assets.py" >&2; exit 2; }
    command -v "${ARGUS_BLENDER:-blender}" >/dev/null || { echo "set ARGUS_BLENDER to a Blender 4.5 binary" >&2; exit 2; }
    mkdir -p "$D"; cp "$HERE/rounds/$R/make_scene.py" "$D/"
    SHM=$(df -BG /dev/shm 2>/dev/null | awk 'NR==2{gsub("G","",$4); print $4}')
    if [ -n "$SHM" ] && [ "$SHM" -ge 25 ] 2>/dev/null; then export TMPDIR=/dev/shm/argus_tmp/kitchen_sink_$R; else export TMPDIR=$D/tmp; fi
    mkdir -p "$TMPDIR"; export CUDA_VISIBLE_DEVICES=${ARGUS_GPU:-0} ARGUS_BLENDER=${ARGUS_BLENDER:-blender}
    case $R in r0) STAGE=() ;; r1) STAGE=(--pipeline) ;; r2) STAGE=(all) ;; esac
    echo "rendering $R in $D (TMPDIR=$TMPDIR) -> $D/out/video.mp4"
    cd "$D" && exec "$PY" make_scene.py "${STAGE[@]}" ;;
  *) echo "unknown option $1" >&2; exit 2 ;;
esac
