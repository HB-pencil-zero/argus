#!/bin/bash
# student.sh ROUND [GPU] : one Codex build in rounds/ROUND
# - Two-Stage Look-Dev & Visual Self-Critique Protocol (asset audit -> multi-iter look-dev keyframes -> full OPTIX parallel render).
# - Copies stateless lookdev_inspect.py into the round folder for rapid objective + visual self-inspection.
# - Inherits headless OPTIX GPU userpref.blend via XDG_CONFIG_HOME and uses /dev/shm TMPDIR when available.
# Paths come from the environment (exported by the runner, see argus/config.py / README "Configure").
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
W=${ARGUS_WORKSPACE:?set ARGUS_WORKSPACE}; PY=${ARGUS_PYTHON:-python3}
R=$W/rounds/$1
USERPREF=${ARGUS_BLENDER_USERPREF:-$HOME/.config/blender/4.5/config/userpref.blend}
LOOKDEV=${ARGUS_LOOKDEV_INSPECT:-$HERE/../teacher/lookdev_inspect.py}
CODEX=${ARGUS_CODEX_BIN:-$W/tools/codex/node_modules/.bin/codex}
RENDERER=${ARGUS_RENDERER:-blender}
RENDER_PROFILE=${ARGUS_RENDER_PROFILE:-balanced}
SHM_FREE=$(df -BG /dev/shm 2>/dev/null | awk 'NR==2{gsub("G","",$4); print $4}')
if [ -n "$SHM_FREE" ] && [ "$SHM_FREE" -ge 25 ] 2>/dev/null; then
  TMPD=/dev/shm/argus_tmp/$1
else
  TMPD=$W/tmp/$1
fi
DEFAULT_CH=codex_home
if [ ! -f "$W/codex_home/key.env" ] && [ -f "$W/codex_home_sub500/key.env" ]; then
  DEFAULT_CH=codex_home_sub500
fi
CH_NAME=${CH:-$DEFAULT_CH}
export CODEX_HOME=$W/$CH_NAME TMPDIR=$TMPD CUDA_VISIBLE_DEVICES=${2:-0} XDG_CONFIG_HOME=$R/.config OMP_NUM_THREADS=${OMP_NUM_THREADS:-16}
mkdir -p "$TMPDIR"
if [[ "$RENDERER" == blender* ]]; then
  mkdir -p "$R/.config/blender/4.5/config"
  if [ -f "$USERPREF" ] && [ ! -f "$R/.config/blender/4.5/config/userpref.blend" ]; then
    cp -p "$USERPREF" "$R/.config/blender/4.5/config/userpref.blend"
  fi
fi
if [ -f "$LOOKDEV" ]; then
  cp -p "$LOOKDEV" "$R/lookdev_inspect.py"
fi
chmod -R u+w "$R/out" "$R/make_scene.py" 2>/dev/null || true
. "$CODEX_HOME/key.env"; NODE_BIN=$(ls -d ~/.nvm/versions/node/*/bin 2>/dev/null | tail -1); [ -n "$NODE_BIN" ] && export PATH=$NODE_BIN:$PATH
DEFAULT_RENDER_BLOCK="3. FAST FULL-SEQUENCE DELIVERY (~40-50% of budget): After verifying diagnostic keyframes via lookdev_inspect.py, render ALL required frames using the built-in parallel persistent-data renderer: \`$PY -m argus.renderers.blender_render out/scene.blend --out out/frames --video out/video.mp4 --profile ${RENDER_PROFILE} --gpus \${CUDA_VISIBLE_DEVICES:-0}\` (do NOT write a slow custom single-process render loop), run \`$PY lookdev_inspect.py out/frames --out out/preview\`, visually inspect the final keyframes, verify final scene + full out/frames/ + out/video.mp4, and write honest measurements & remaining gaps into NOTES.md."
RENDER_DELIVERY_BLOCK=${ARGUS_RENDER_PROMPT:-$DEFAULT_RENDER_BLOCK}
ACTUAL_BUDGET_MIN=$(( ${TMO:-5400} / 60 ))
cd "$R"; date +"START %F %T (CH=$CH_NAME, GPU=${2:-0}, BUDGET=${ACTUAL_BUDGET_MIN}m)" > "$R/student.log"
PROMPT="Read TASK.md in the current folder and complete the task autonomously without asking questions.
STRICT WALL-CLOCK BUDGET OVERRIDE: Your ACTUAL hard wall-clock budget for this round is **${ACTUAL_BUDGET_MIN} minutes** (this overrides any larger time number mentioned in TASK.md!). Plan your asset audit, look-dev previews, physics bake resolution, and parallel OPTIX GPU render so ALL required frames + out/video.mp4 + out/scene.blend + NOTES.md finish cleanly with >=5 minutes to spare. Never spend >35% of this ${ACTUAL_BUDGET_MIN}-minute budget on previews or experimental bakes before launching the final bake + full-sequence render!
CACHE STORAGE RULE (CRITICAL): NEVER write Mantaflow fluid/smoke/gas caches (cache_directory), OpenVDB (.vdb), .uni, .bphys, .npz, or large temporary bake files into $R on shared storage! ALWAYS store physics/fluid/smoke/particle bake caches inside $TMPDIR (fast local /dev/shm RAM disk with hundreds of GB free) so shared storage NEVER runs out of space!
STRICT ISOLATION: work ONLY inside the current folder ($R) and any read-only assets explicitly named in TASK.md; never read or inspect any other folders under rounds/, library/, or teacher/.
If teacher_feedback/ exists in this folder, FIRST inspect teacher_feedback/diagnosis.md, teacher_feedback/hero_4k.jpg (if present), teacher_feedback/sheet.jpg, and teacher_feedback/detail.jpg and strictly preserve every working strength listed there while fixing the diagnosed gaps.

MANDATORY CINEMA LOOK-DEV & COMPOSITION WORKFLOW (Follow this discipline to reach feature-film photorealism within budget):
1. ASSET & REAL-WORLD SCALE AUDIT FIRST (first ~10% of budget): If read-only assets are provided, programmatically inspect actual filenames, Blender object/collection names, bounding-box dimensions, origins, textures, and HDRIs before coding. Always use the real high-detail Poly Haven / scanned assets at true real-world proportions rather than crude hand-built primitive shapes.
2. CINEMA 3-PLANE COMPOSITION & HDR LOOK-DEV LOOP BEFORE FULL RENDER (~25-40% of budget): Never bake/render all frames blind! First render 3-4 diagnostic keyframes (frame 1, ~33%, ~66%, final frame) at full resolution into out/preview/ on Cycles OPTIX GPU, run \`$PY lookdev_inspect.py out/preview --out out/preview\`, AND visually inspect the high-res PNGs/grid/1:1 crops. Perform at least 2 targeted refinement iterations checking ALL FOUR cinema pillars BEFORE launching the full sequence:
   - 3-Plane Depth & Anti-Diorama Framing: Establish an asymmetric foreground framing/parallax anchor, a real-scale off-center midground hero, and an unobstructed receding background vista (NO flat 50/50 horizon splits, NO symmetrical toy props, NO cramped closed-box diorama walls blocking depth).
   - HDR Photometric & Warm/Cool Separation: Use AgX + Medium High Contrast with full dynamic range (luminous key peaks + rich dark silhouettes, never flat/muddy grey midtones). Separate primary/practical light color temperature from cool/ambient sky/fill and use Light Path / Light Linking so specular glints never blow out.
   - True 3D Volumetric Atmosphere & Depth-Stratified Motion: Use physically grounded volumetric depth/fog/clouds/splashes (organic feathered multi-scale noise erosion, NO hard sausage/metaball volume blobs, proper step_rate & volume bounces, aerial perspective fading distant layers) and multi-depth legible physical motion with subtle DOF and motion blur where appropriate.
   - Surface, Contact-Boundary & Bounce Hygiene: Ensure realistic scale-appropriate PBR micro-roughness, sky-exposed natural accumulation/wetness/wear, organic blended contact transitions (wet bands, meniscus/foam, debris/rocks, subtle occlusion—NEVER razor-sharp unblended terrain-water, ground-horizon, or prop-contact CG seams), zero repeating tile seams, and transparent/glossy/transmission bounces configured cleanly so overlapping alpha foliage, mist, splashes, and glass never render dark black cutouts.
${RENDER_DELIVERY_BLOCK}"

MAX_RETRY=${CODEX_API_RETRIES:-8}
DEADLINE=$(( $(date +%s) + ${TMO:-5400} ))
RC=1
for ATTEMPT in $(seq 1 "$MAX_RETRY"); do
  NOW=$(date +%s)
  REM=$(( DEADLINE - NOW ))
  [ "$REM" -lt 180 ] && break
  if [ "$ATTEMPT" -eq 1 ]; then
    timeout "$REM" "$CODEX" exec --skip-git-repo-check --dangerously-bypass-approvals-and-sandbox \
      -C "$R" -o "$R/last_message.md" "$PROMPT" >> "$R/student.log" 2>&1
  else
    CONT_PROMPT="The previous run was interrupted by a transient API error (429/503/524, or 413 when the conversation grew too large for the relay). Inspect existing files in the current folder ($R) including make_scene.py, out/scene.blend, out/preview/, and out/frames/, and CONTINUE seamlessly from where it stopped to complete TASK.md (do not restart completed work). Follow the exact same strict isolation and cinema look-dev / OPTIX GPU delivery rules."
    timeout "$REM" "$CODEX" exec --skip-git-repo-check --dangerously-bypass-approvals-and-sandbox \
      -C "$R" -o "$R/last_message.md" "$CONT_PROMPT" >> "$R/student.log" 2>&1
  fi
  RC=$?
  if [ "$RC" -eq 0 ]; then
    break
  fi
  # 413: the codex session context outgrew the relay limit; a new `codex exec` starts with a small context and continues.
  if tail -n 30 "$R/student.log" | grep -qiE "429 Too Many Requests|503 Service Unavailable|524|413 Payload Too Large|payload is too large|exceeded retry limit|stream disconnected|connection reset"; then
    WAIT_S=$(( 45 * ATTEMPT ))
    [ "$WAIT_S" -gt 180 ] && WAIT_S=180
    echo "[student.sh retry $ATTEMPT/$MAX_RETRY] Transient API error (429/503/524/413) detected (rc=$RC); sleeping ${WAIT_S}s before continuing..." >> "$R/student.log"
    sleep "$WAIT_S"
  else
    break
  fi
done
date +"END %F %T rc=$RC" >> "$R/student.log"
exit $RC
