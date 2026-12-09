#!/bin/bash
# gate.sh BASE_ROUND CARDFILE GATE_NAME GPU CODEX_HOME_DIR [MINUTES] [FEEDBACK_DIR]
# Copies hero_4k.jpg + sheet.jpg + detail.jpg + diagnosis.md into $G/teacher_feedback/ for look-dev repair,
# preserves strict isolation, and enforces look-dev keyframe inspection before full OPTIX render.
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
. "$HERE/_gate_common.sh"

MIN=${6:-38}
FB=${7:-}
argus_gate_prepare "$1" "$2" "$3"

# Hand the base's simulation bake (its private TMPDIR) to this round so cards that do not alter simulation
# inputs reuse the existing bake.
CACHE_LINE=$(bash "$HERE/share_cache.sh" "$1" "$3" 2>/dev/null | tail -1)
echo "$CACHE_LINE" > "$G/.shared_cache"
case "$CACHE_LINE" in
  "SHARED_CACHE none"*) CACHE_TXT="No bake of the base is available here, so you must bake once." ;;
  *) CACHE_TXT="This is a copy of the base attempt's complete bake (Mantaflow / rigid-body / particle caches it wrote to its TMPDIR); your \$TMPDIR is that copy, and paths inside text files were rewritten to it." ;;
esac

argus_gate_copy_feedback "$FB" hero_4k.jpg sheet.jpg detail.jpg diagnosis.md

DEFAULT_GATE_RENDER="Render ALL required frames using \`$PY -m argus.renderers.blender_render out/scene.blend --out out/frames --video out/video.mp4 --profile ${ARGUS_RENDER_PROFILE:-balanced} --gpus \${CUDA_VISIBLE_DEVICES:-0}\`, and produce \`out/video.mp4\`."
GATE_RENDER_BLOCK=${ARGUS_RENDER_PROMPT:-$DEFAULT_GATE_RENDER}

cat > "$G/TASK.md" <<EOT
# Surgical Cinema Upgrade Task (Argus Gate)

This folder holds a verified base attempt at the task in TASK_original.md: its code, its outputs in out/, and its NOTES.md.
A Film/VFX Supervisor evaluated both the high-resolution renders AND the base code, and diagnosed this specific gap:

    $FIX

## Surgical Preservation Rule (CRITICAL — DO NOT REGRESS)
${PRESERVE:-Preserve all working camera framing, lighting, materials, assets, and physics from the base attempt.}
FIRST inspect \`teacher_feedback/diagnosis.md\`, \`teacher_feedback/hero_4k.jpg\`, \`teacher_feedback/sheet.jpg\`, and \`teacher_feedback/detail.jpg\` before editing \`make_scene.py\`.
Make targeted, high-leverage surgical upgrades to apply the skill card below so the visual/physical leap is unmistakably visible in high-res keyframes WITHOUT breaking any working strength.

## Execution Discipline (Time budget: ~$MIN minutes)
1. Apply the skill card surgically to \`make_scene.py\` (do not rewrite working parts from scratch).
2. Render 3-4 diagnostic keyframes into \`out/preview/\`, run \`$PY lookdev_inspect.py out/preview --out out/preview\`, visually inspect them against \`teacher_feedback/hero_4k.jpg\`, and refine once if needed so the upgrade clearly beats the base render!
3. Regenerate final scene, ALL \`out/frames/\`, and \`out/video.mp4\`.
   ${GATE_RENDER_BLOCK}
4. Append a concise "Repair & Measured Delta" section to \`NOTES.md\`.
5. SIMULATION CACHE (read before any bake): ${CACHE_LINE}.
   ${CACHE_TXT}
   If the card does NOT change simulation inputs
   (sources, colliders, domain, resolution, forces, seeds, fracture), do NOT re-bake: reuse this cache and spend the budget
   on the change itself. If the card DOES change them, bake AT MOST ONCE for delivery, at the base's resolution and frame
   range (never raise resolution / substeps / particle counts in a gate), after one short timed test bake.
6. HARD BUDGET: the full video must be finished inside ~$MIN minutes. A cut video is not judged and the card is lost.
   Before raising any simulation cost (Mantaflow/fluid/smoke resolution, substeps, particle counts, fracture shard count)
   time the bake/render of a short test range, extrapolate to the full range, and keep the base's settings when it would
   not fit with a 25% margin. Get the visible improvement from the cheapest change that achieves it.

$(cat "$2")
EOT

DEFAULT_CH=codex_home
if [ ! -f "$W/codex_home/key.env" ] && [ -f "$W/codex_home_sub500/key.env" ]; then
  DEFAULT_CH=codex_home_sub500
fi
TMO=$(( (MIN + 15) * 60 )) CH=${5:-$DEFAULT_CH} bash "$HERE/student.sh" "$3" "$4"
