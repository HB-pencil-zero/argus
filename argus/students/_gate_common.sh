#!/bin/bash
# Shared setup and launch helpers sourced by gate.sh, gate_ds.sh, gate_glm.sh, and gate_qw.sh.

argus_gate_prepare() {
  local base_round=$1 card_file=$2 gate_name=$3
  W=${ARGUS_WORKSPACE:?set ARGUS_WORKSPACE}
  PY=${ARGUS_PYTHON:-python3}
  B=$W/rounds/$base_round
  G=$W/rounds/$gate_name

  chmod a-w "$B/out/"*.blend "$B/out/"*.mp4 2>/dev/null || true
  rm -rf "$G"
  mkdir -p "$G"
  if command -v rsync >/dev/null 2>&1; then
    rsync -a --exclude="*cache*" --exclude="*mantaflow*" --exclude="*.vdb" --exclude="*.uni" \
      --exclude="*.bobj.gz" --exclude="*.bphys" --exclude="out/frames" --exclude="out/video.mp4" \
      --exclude="out/scene.blend" --exclude="tmp" "$B/" "$G/"
  else
    cp -a "$B/." "$G/"
    rm -rf "$G/out/frames" "$G/out/video.mp4" "$G/out/scene.blend" "$G/tmp" \
      "$G/"*cache* "$G/out/"*cache* 2>/dev/null || true
  fi
  chmod -R u+w "$G/out" "$G/make_scene.py" 2>/dev/null || true
  rm -rf "$G/out/preview" "$G/out/frames" "$G/out/"*.blend* "$G/_log" "$G/teacher_feedback"
  rm -f "$G/out/video.mp4" "$G/student.log" "$G/last_message.md"

  local matches
  matches=$(grep -rlI --exclude-dir=out --exclude-dir=tmp --exclude-dir=_log "rounds/$base_round\b" "$G" 2>/dev/null || true)
  if [ -n "$matches" ]; then
    printf '%s\n' "$matches" | xargs sed -i "s#rounds/$base_round\b#rounds/$gate_name#g" 2>/dev/null || true
  fi
  if [ -f "$G/TASK_original.md" ]; then
    rm -f "$G/TASK.md"
  else
    mv "$G/TASK.md" "$G/TASK_original.md"
  fi
  FIX=$(grep -m1 '^fixes:' "$card_file" | sed 's/^fixes: *//')
  PRESERVE=$(grep -m1 '^preserve:' "$card_file" | sed 's/^preserve: *//')
}

argus_gate_copy_feedback() {
  local fb_dir=$1
  shift
  if [ -n "$fb_dir" ] && [ -d "$fb_dir" ]; then
    mkdir -p "$G/teacher_feedback"
    local f
    for f in "$@"; do
      [ -f "$fb_dir/$f" ] && cp -p "$fb_dir/$f" "$G/teacher_feedback/$f"
    done
  fi
}

argus_gate_write_short_task() {
  local card_file=$1 minutes=$2
  cat > "$G/TASK.md" <<EOT
# Repair task (short)

This folder holds a previous attempt at the task in TASK_original.md: its code, its outputs in out/ and its NOTES.md.
A teacher measured the result and found this failure:

    $FIX

Below is a skill card from the team knowledge base for this kind of failure. Apply it to fix that failure in the
existing pipeline, without making anything else worse (all rules and outputs of TASK_original.md still hold).
Re-run the full pipeline so that every output in out/ is regenerated. You have about $minutes minutes.
At the end, append to NOTES.md a section "Repair" saying what you changed and how you checked it.

$(cat "$card_file")
EOT
}

argus_gate_run_python() {
  local script=$1 gate_name=$2 gpu=$3 minutes=$4
  cd "$HERE/python" && "$PY" "$script" "$gate_name" "$gpu" "$minutes"
}
