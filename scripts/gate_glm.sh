#!/bin/bash
# gate_glm.sh BASE_ROUND CARDFILE GATE_NAME GPU [MINUTES] : repair run using GLM student (glm_student.py)
# Paths come from the environment (exported by the runner, see argus/config.py / README "Configure").
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
W=${ARGUS_WORKSPACE:?set ARGUS_WORKSPACE}; PY=${ARGUS_PYTHON:-python3}
B=$W/rounds/$1; G=$W/rounds/$3; MIN=${5:-35}
chmod a-w $B/out/*.blend $B/out/*.mp4 2>/dev/null || true
rm -rf $G; mkdir -p $G; cp -a $B/. $G/; rm -rf $G/out/preview $G/out/frames $G/out/*.blend* $G/_log; rm -f $G/out/video.mp4 $G/student.log $G/last_message.md
chmod u+w $G/out/*.blend $G/out/*.mp4 2>/dev/null || true
grep -rlI --exclude-dir=out --exclude-dir=tmp --exclude-dir=_log "rounds/$1\b" $G 2>/dev/null | xargs -r sed -i "s#rounds/$1\b#rounds/$3#g"
if [ -f $G/TASK_original.md ]; then rm $G/TASK.md; else mv $G/TASK.md $G/TASK_original.md; fi
FIX=$(grep -m1 "^fixes:" $2 | sed "s/^fixes: *//")
cat > $G/TASK.md <<EOT
# Repair task (short)

This folder holds a previous attempt at the task in TASK_original.md: its code, its outputs in out/ and its NOTES.md.
A teacher measured the result and found this failure:

    $FIX

Below is a skill card from the team knowledge base for this kind of failure. Apply it to fix that failure in the
existing pipeline, without making anything else worse (all rules and outputs of TASK_original.md still hold).
Re-run the full pipeline so that every output in out/ is regenerated. You have about $MIN minutes.
At the end, append to NOTES.md a section "Repair" saying what you changed and how you checked it.

$(cat $2)
EOT
cd "$HERE/students" && "$PY" glm_student.py $3 $4 $MIN
