#!/bin/bash
# gate_ds.sh v2 BASE_ROUND CARDFILE GATE_NAME GPU [MINUTES] [FEEDBACK_DIR]
# Argus v4 upgrades: writable out/, teacher_feedback visual sheets + diagnosis.md, surgical preservation guardrail.
# Paths come from the environment (exported by the runner, see argus/config.py / README "Configure").
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
W=${ARGUS_WORKSPACE:?set ARGUS_WORKSPACE}; PY=${ARGUS_PYTHON:-python3}
B=$W/rounds/$1; G=$W/rounds/$3; MIN=${5:-38}; FB=${6:-}
chmod a-w "$B/out/"*.blend "$B/out/"*.mp4 2>/dev/null || true
rm -rf "$G"; mkdir -p "$G"; cp -a "$B/." "$G/"
chmod -R u+w "$G/out" "$G/make_scene.py" 2>/dev/null || true
rm -rf "$G/out/preview" "$G/out/frames" "$G/out/"*.blend* "$G/_log" "$G/teacher_feedback"; rm -f "$G/out/video.mp4" "$G/student.log" "$G/last_message.md"
grep -rlI --exclude-dir=out --exclude-dir=tmp --exclude-dir=_log "rounds/$1\b" "$G" 2>/dev/null | xargs -r sed -i "s#rounds/$1\b#rounds/$3#g"
if [ -f "$G/TASK_original.md" ]; then rm -f "$G/TASK.md"; else mv "$G/TASK.md" "$G/TASK_original.md"; fi
if [ -n "$FB" ] && [ -d "$FB" ]; then
  mkdir -p "$G/teacher_feedback"
  for f in sheet.jpg detail.jpg diagnosis.md; do
    [ -f "$FB/$f" ] && cp -p "$FB/$f" "$G/teacher_feedback/$f"
  done
fi
FIX=$(grep -m1 '^fixes:' "$2" | sed 's/^fixes: *//')
PRESERVE=$(grep -m1 '^preserve:' "$2" | sed 's/^preserve: *//')
cat > "$G/TASK.md" <<EOT
# Surgical Repair & Upgrade Task (Argus v4 Gate)

This folder holds a verified base attempt at the task in TASK_original.md: its code, its outputs in out/, and its NOTES.md.
A Teacher evaluated the base attempt and found this failure:

    $FIX

## Surgical Preservation Rule (CRITICAL — DO NOT REGRESS)
${PRESERVE:-Preserve all working camera framing, lighting, materials, assets, and physics from the base attempt.}
If \`teacher_feedback/diagnosis.md\`, \`teacher_feedback/sheet.jpg\`, and \`teacher_feedback/detail.jpg\` exist in this folder,
inspect them FIRST via \`view_image\` before editing \`make_scene.py\`. Make targeted, surgical modifications to apply the skill card below
without breaking any already-working strength.

Re-run the pipeline on OPTIX GPU (3-5 parallel GPU workers, >=48 samples + denoising) so every output in \`out/\`
(\`out/scene.blend\`, full \`out/frames/\`, \`out/video.mp4\`) is cleanly regenerated. You have about $MIN minutes.
Visually inspect your new start/mid/end keyframes + 1:1 crop via \`view_image\` before finishing, and append a "Repair" section to NOTES.md.

$(cat "$2")
EOT
cd "$HERE/students" && "$PY" ds_student.py "$3" "$4" "$MIN"
