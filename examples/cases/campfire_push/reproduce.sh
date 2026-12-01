#!/bin/bash
# campfire_push: see ../reproduce_case.sh for the options (default: dry run; --live; --live-zero; --scene <dir> [fresh|original])
CASE=campfire_push TASK=campfire_push.md BEST=original R0_MIN=90 GATE_MIN=75   # Mantaflow fire: 48/45 min was too short in the C11 rerun
BUILD_CMD='$ARGUS_BLENDER -b -P make_scene.py   # NOTE: the original round grew from seeded earlier deliveries; its base .blend and Mantaflow caches are not in git'
. "$(dirname "$0")/../reproduce_case.sh"
