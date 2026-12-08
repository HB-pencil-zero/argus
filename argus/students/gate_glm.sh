#!/bin/bash
# gate_glm.sh BASE_ROUND CARDFILE GATE_NAME GPU [MINUTES] : repair run using GLM student (glm_student.py)
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
. "$HERE/_gate_common.sh"

MIN=${5:-35}
argus_gate_prepare "$1" "$2" "$3"
argus_gate_write_short_task "$2" "$MIN"
argus_gate_run_python glm_student.py "$3" "$4" "$MIN"
