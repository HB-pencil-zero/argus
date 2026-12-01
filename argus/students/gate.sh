#!/bin/bash
# gate.sh v5 BASE_ROUND CARDFILE GATE_NAME GPU CODEX_HOME_DIR [MINUTES] [FEEDBACK_DIR]
# Argus v5 upgrades:
# - Copies hero_4k.jpg + sheet.jpg + detail.jpg + diagnosis.md into $G/teacher_feedback/ for high-res surgical look-dev repair.
# - Preserves strict isolation and enforces look-dev keyframe inspection before full-sequence parallel OPTIX render.
# Paths come from the environment (exported by the runner, see argus/config.py / README "Configure").
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
W=${ARGUS_WORKSPACE:?set ARGUS_WORKSPACE}; PY=${ARGUS_PYTHON:-python3}
B=$W/rounds/$1; G=$W/rounds/$3; MIN=${6:-38}; FB=${7:-}
chmod a-w "$B/out/"*.blend "$B/out/"*.mp4 2>/dev/null || true
rm -rf "$G"; mkdir -p "$G"; if command -v rsync >/dev/null 2>&1; then rsync -a --exclude="*cache*" --exclude="*mantaflow*" --exclude="*.vdb" --exclude="*.uni" --exclude="*.bobj.gz" --exclude="*.bphys" --exclude="out/frames" --exclude="out/video.mp4" --exclude="out/scene.blend" --exclude="tmp" "$B/" "$G/"; else cp -a "$B/." "$G/"; rm -rf "$G/out/frames" "$G/out/video.mp4" "$G/out/scene.blend" "$G/tmp" "$G/"*cache* "$G/out/"*cache* 2>/dev/null || true; fi
chmod -R u+w "$G/out" "$G/make_scene.py" 2>/dev/null || true
rm -rf "$G/out/preview" "$G/out/"*.blend1 "$G/_log" "$G/teacher_feedback"; rm -f "$G/student.log" "$G/last_message.md"
grep -rlI --exclude-dir=out --exclude-dir=tmp --exclude-dir=_log "rounds/$1\b" "$G" 2>/dev/null | xargs -r sed -i "s#rounds/$1\b#rounds/$3#g"
# Claude C24: hand the base's simulation bake (its private TMPDIR) to this round, so a card that does not change the
# simulation inputs never re-bakes, and one that does can compare against the base cache.
CACHE_LINE=$(bash "$HERE/share_cache.sh" "$1" "$3" 2>/dev/null | tail -1); echo "$CACHE_LINE" > "$G/.shared_cache"
case "$CACHE_LINE" in
  "SHARED_CACHE none"*) CACHE_TXT="No bake of the base is available here, so you must bake once." ;;
  *) CACHE_TXT="This is a copy of the base attempt's complete bake (Mantaflow / rigid-body / particle caches it wrote to its TMPDIR); your \$TMPDIR is that copy, and paths inside text files were rewritten to it." ;;
esac
if [ -f "$G/TASK_original.md" ]; then rm -f "$G/TASK.md"; else mv "$G/TASK.md" "$G/TASK_original.md"; fi
if [ -n "$FB" ] && [ -d "$FB" ]; then
  mkdir -p "$G/teacher_feedback"
  for f in hero_4k.jpg sheet.jpg detail.jpg diagnosis.md; do
    [ -f "$FB/$f" ] && cp -p "$FB/$f" "$G/teacher_feedback/$f"
  done
fi
FIX=$(grep -m1 '^fixes:' "$2" | sed 's/^fixes: *//')
PRESERVE=$(grep -m1 '^preserve:' "$2" | sed 's/^preserve: *//')
cat > "$G/TASK.md" <<EOT
# Surgical Cinema Upgrade Task (Argus v5 Gate)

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
3. Regenerate full \`out/scene.blend\`, ALL \`out/frames/\` (Cycles OPTIX GPU, >=48-64 samples + denoising, 4-6 parallel GPU workers), and \`out/video.mp4\`.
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
TMO=$(( (MIN + 15) * 60 )) CH=${5:-codex_home_sub500} bash "$HERE/student.sh" "$3" "$4"
