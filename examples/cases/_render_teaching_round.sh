#!/bin/bash
# Rebuild one delivered round of a teaching-run case from its own scripts.
#   _render_teaching_round.sh CASE_DIR ROUND OUT_DIR "COMMAND"
# Copies rounds/ROUND/*.py|*.sh to OUT_DIR, fills in the path tokens the case was published with
# (__ARGUS_ASSETS__, __ARGUS_BLENDER__, __ARGUS_PYTHON__, __ROUND_DIR__, __ARGUS_TMP__), then runs COMMAND in OUT_DIR
# with TMPDIR=OUT_DIR/tmp (same disk as out/: several pipelines move frames from TMPDIR into out/frames with a rename;
# set ARGUS_TMP_SHM=1 to use /dev/shm instead). If COMMAND leaves frames but no video, encodes out/video.mp4.
set -euo pipefail
CASE=$1; R=$2; D=$3; CMD=$4
SRC=$CASE/rounds/$R
[ -d "$SRC" ] || { echo "no round $R in $CASE/rounds" >&2; exit 2; }
: "${ARGUS_ASSETS:?set ARGUS_ASSETS (python scripts/fetch_assets.py --all)}"
[ -d "$ARGUS_ASSETS/sky/models" ] || { echo "missing $ARGUS_ASSETS/sky: run python scripts/fetch_assets.py --all" >&2; exit 2; }
BL=$(command -v "${ARGUS_BLENDER:-blender}" || true); [ -n "$BL" ] || { echo "set ARGUS_BLENDER to a Blender 4.5 binary" >&2; exit 2; }
PY=$(command -v "${ARGUS_PYTHON:-python3}")
NAME=$(basename "$CASE")_$R
if [ "${ARGUS_TMP_SHM:-0}" = 1 ]; then export TMPDIR=/dev/shm/argus_tmp/$NAME; else export TMPDIR=$D/tmp; fi
mkdir -p "$D/out" "$TMPDIR"
for f in "$SRC"/*.py "$SRC"/*.sh; do
  [ -e "$f" ] || continue
  sed -e "s#__ARGUS_ASSETS__#$ARGUS_ASSETS#g" -e "s#__ARGUS_BLENDER__#$BL#g" -e "s#__ARGUS_PYTHON__#$PY#g" \
      -e "s#__ROUND_DIR__#$D#g" -e "s#__ARGUS_TMP__#$TMPDIR#g" "$f" > "$D/$(basename "$f")"
done
export CUDA_VISIBLE_DEVICES=${ARGUS_GPU:-0} BLENDER=$BL PY=$PY
echo "rendering $R in $D (TMPDIR=$TMPDIR): $CMD"
cd "$D" && bash -c "$CMD"
if [ ! -f out/video.mp4 ] && [ -f out/frames/0001.png ]; then
  ffmpeg -v error -y -framerate 24 -i out/frames/%04d.png -c:v libx264 -pix_fmt yuv420p -crf 18 out/video.mp4
fi
ls -la out/video.mp4
