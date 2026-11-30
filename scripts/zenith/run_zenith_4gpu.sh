#!/bin/bash
set -euo pipefail

# Job entry point for a 4-GPU node (one Argus experiment per GPU). Everything lives on shared storage because the
# job's local disk is ephemeral. Required env (set them in the job spec / a sourced file):
#   ARGUS_REPO        this repository on shared storage
#   ARGUS_WORKSPACE   workspace on shared storage (rounds/, argus_auto_runs/, tasks_gen/, codex_home*/key.env, tools/)
#   BLENDER_SRC       unpacked blender-4.5.x-linux-x64 directory on shared storage
#   ARGUS_RELAY_BASE  OpenAI-compatible relay base URL (…/v1)
#   (tasks are read from $ARGUS_TASKS, default $ARGUS_REPO/tasks; seed rounds must exist under $ARGUS_WORKSPACE/rounds)
# Optional: ZENITH_RUNTIME (dir with node/ and userpref.blend; default $ARGUS_WORKSPACE/tools/zenith_runtime)
W=${ARGUS_WORKSPACE:?set ARGUS_WORKSPACE}
ARGUS_REPO=${ARGUS_REPO:?set ARGUS_REPO}
RT=${ZENITH_RUNTIME:-$W/tools/zenith_runtime}
BLENDER_SRC=${BLENDER_SRC:?set BLENDER_SRC}
: "${ARGUS_RELAY_BASE:?set ARGUS_RELAY_BASE}"
export ARGUS_WORKSPACE ARGUS_RELAY_BASE
export ARGUS_PYTHON=${ARGUS_PYTHON:-/opt/conda/bin/python}
export ARGUS_BLENDER=/root/opt/blender-4.5.10-linux-x64/blender
export ARGUS_BLENDER_USERPREF=/root/.config/blender/4.5/config/userpref.blend
export PYTHONPATH=$ARGUS_REPO${PYTHONPATH:+:$PYTHONPATH}

echo "=== [$(date +"%F %T")] BOOTSTRAP ZENITH 4-GPU ARGUS v6.4 ==="
nvidia-smi --query-gpu=index,name,memory.total --format=csv,noheader
df -h /dev/shm "$W"

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
  ffmpeg rsync libxrender1 libxi6 libxfixes3 libxkbcommon0 libxxf86vm1 libsm6 \
  libgl1 libglu1-mesa libegl1 libx11-6 libxext6 libglx0 libgomp1 >/dev/null
"$(dirname "$ARGUS_PYTHON")/pip" install -q --no-cache-dir opencv-python-headless pillow

mkdir -p /root/opt /root/.nvm/versions/node /root/.config/blender/4.5/config
ln -sfn "$BLENDER_SRC" /root/opt/blender-4.5.10-linux-x64
ln -sfn "$RT/node" /root/.nvm/versions/node/v26.13.1
if [ -f "$RT/userpref.blend" ]; then
  cp -p "$RT/userpref.blend" /root/.config/blender/4.5/config/userpref.blend
fi
export PATH="/root/.nvm/versions/node/v26.13.1/bin:$PATH"

echo "=== [$(date +"%F %T")] PRE-FLIGHT CHECKS ==="
"${BLENDER_SRC:-/opt/blender-4.5.10-linux-x64}"/blender --version | head -n 2
ffmpeg -version | head -n 1
node --version
"$ARGUS_PYTHON" -c "import cv2, PIL, numpy; print(\"PY_DEPS_OK\")"

cat <<'PYEOF' > /tmp/check_optix.py
import bpy
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "OPTIX"
prefs.get_devices()
devs = [d.name for d in prefs.devices if d.type == "OPTIX"]
print("OPTIX_DEVICES:", devs)
assert len(devs) >= 1, "No OPTIX GPU detected!"
PYEOF
CUDA_VISIBLE_DEVICES=0 "${BLENDER_SRC:-/opt/blender-4.5.10-linux-x64}"/blender -b --python-exit-code 1 -P /tmp/check_optix.py

(
  . "$W/codex_home/key.env"
  CODE=$(curl -s -o /dev/null -w "%{http_code}" --max-time 12 -H "Authorization: Bearer $SUB2API_OPENAI_API_KEY" "$ARGUS_RELAY_BASE/models")
  echo "PREFLIGHT codex_home HTTP=$CODE"
  [ "$CODE" = "200" ]
)
(
  . "$W/codex_home_sub500/key.env"
  CODE=$(curl -s -o /dev/null -w "%{http_code}" --max-time 12 -H "Authorization: Bearer $SUB2API_OPENAI_API_KEY" "$ARGUS_RELAY_BASE/models")
  echo "PREFLIGHT codex_home_sub500 HTTP=$CODE"
  [ "$CODE" = "200" ]
)
echo "=== [$(date +"%F %T")] PRE-FLIGHT PASSED — LAUNCHING ARGUS RUNS ==="
LOGDIR=$W/argus_auto_runs/_launch; mkdir -p "$LOGDIR"
cd "$ARGUS_REPO"
export OMP_NUM_THREADS=18
PIDS=""
# One run per line of $ARGUS_RUNS_FILE: "<gpu> <exp> <task.md> <backend> <seed-round|-> <seed-library.json|-> [round0|gate|-] [r0-min gate-min] [gate-gpus e.g. 1,2]"
# ARGUS_WALL_MIN (minutes) = --wall-min of every run: launches that no longer fit are skipped instead of being killed by the timeout.
# (paths relative to the repo; a literal $ARGUS_WORKSPACE in the library column is expanded). Runs get stdin=/dev/null: a student (codex) that reads stdin would otherwise eat the
# remaining lines of the runs file. Without a runs file, the four seeded v6.4 runs below are launched.
# ARGUS_RUN_TIMEOUT (s, default 23400) and ARGUS_ROUNDS (default 2) bound each run.
launch() { # gpu exp task backend seed library [seed-mode] [r0-min] [gate-min] [gate-gpus]
  local extra=()
  [ -n "${10:-}" ] && [ "${10}" != "-" ] && extra+=(--gate-gpus "${10}")
  [ -n "${7:-}" ] && [ "$7" != "-" ] && extra+=(--seed-mode "$7")
  [ -n "${ARGUS_WALL_MIN:-}" ] && extra+=(--wall-min "$ARGUS_WALL_MIN")
  [ "${5:--}" != "-" ] && extra+=(--seed-round "$5")
  [ "${6:--}" != "-" ] && extra+=(--library "${6//\$ARGUS_WORKSPACE/$W}")  # a literal $ARGUS_WORKSPACE in the runs file expands here
  timeout "${ARGUS_RUN_TIMEOUT:-23400}" "$ARGUS_PYTHON" -u -m argus.runner.main --exp "$2" --task "${ARGUS_TASKS:-$ARGUS_REPO/tasks}/$3" \
    --backend "$4" --gpu "$1" "${extra[@]}" --gate-parallel 2 --no-chain-gates --warm-start --pareto-polish \
    --rounds "${ARGUS_ROUNDS:-2}" --r0-min "${8:-${ARGUS_R0_MIN:-48}}" --gate-min "${9:-${ARGUS_GATE_MIN:-45}}" \
    --improve-min "${ARGUS_IMPROVE_MIN:-45}" < /dev/null > "$LOGDIR/$2.out" 2>&1 &
  echo "Launched GPU $1: $2 (PID=$!)"; PIDS="$PIDS $!"; sleep 20
}
if [ -n "${ARGUS_RUNS_FILE:-}" ]; then
  while read -r g e t b s l m r0 gm gg; do
    case "$g" in ''|'#'*) continue;; esac
    launch "$g" "$e" "$t" "$b" "$s" "$l" "$m" "$r0" "$gm" "${gg:-}"
  done < "$ARGUS_RUNS_FILE"
else
  launch 0 argus_v64_helicopter    helicopter_takeoff.md   astra_sub2   argus_v62_helicopter_r0
  launch 1 argus_v64_vase_shatter  vase_shatter.md         astra_sub500 argus_v62_vase_shatter_r0
  launch 2 argus_v64_silk_drape    silk_drape_reveal.md    astra_sub2   argus_v62_silk_drape_r0
  launch 3 argus_v64_domino        domino_chain.md         astra_sub500 argus_v62_domino_r0
fi
for p in $PIDS; do wait $p || true; done
echo "=== [$(date +"%F %T")] ALL RUNS DONE ==="
