#!/bin/bash
# gate_ds.sh BASE_ROUND CARDFILE GATE_NAME GPU [MINUTES] [FEEDBACK_DIR]
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
. "$HERE/_gate_common.sh"

MIN=${5:-38}
FB=${6:-}
argus_gate_prepare "$1" "$2" "$3"
argus_gate_copy_feedback "$FB" sheet.jpg detail.jpg diagnosis.md

DEFAULT_GATE_RENDER="Re-run the pipeline using \`$PY -m argus.renderers.blender_render out/scene.blend --out out/frames --video out/video.mp4 --profile ${ARGUS_RENDER_PROFILE:-balanced} --gpus \${CUDA_VISIBLE_DEVICES:-0}\` so all \`out/frames/\` and \`out/video.mp4\` are cleanly regenerated. You have about $MIN minutes."
GATE_RENDER_BLOCK=${ARGUS_RENDER_PROMPT:-$DEFAULT_GATE_RENDER}

cat > "$G/TASK.md" <<EOT
# Surgical Repair & Upgrade Task (Argus Gate)

This folder holds a verified base attempt at the task in TASK_original.md: its code, its outputs in out/, and its NOTES.md.
A Teacher evaluated the base attempt and found this failure:

    $FIX

## Surgical Preservation Rule (CRITICAL — DO NOT REGRESS)
${PRESERVE:-Preserve all working camera framing, lighting, materials, assets, and physics from the base attempt.}
If \`teacher_feedback/diagnosis.md\`, \`teacher_feedback/sheet.jpg\`, and \`teacher_feedback/detail.jpg\` exist in this folder,
inspect them FIRST via \`view_image\` before editing \`make_scene.py\`. Make targeted, surgical modifications to apply the skill card below
without breaking any already-working strength.

${GATE_RENDER_BLOCK}
Visually inspect your new start/mid/end keyframes + 1:1 crop via \`view_image\` before finishing, and append a "Repair" section to NOTES.md.

$(cat "$2")
EOT

argus_gate_run_python ds_student.py "$3" "$4" "$MIN"
