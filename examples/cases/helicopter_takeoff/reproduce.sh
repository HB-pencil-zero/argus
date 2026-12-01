#!/bin/bash
# helicopter_takeoff: see ../reproduce_case.sh for the options (default: dry run; --live; --live-zero; --scene <dir> [fresh|original])
CASE=helicopter_takeoff TASK=helicopter_takeoff.md BEST=fresh
FRESH_BUILD_CMD='ARGUS_RENDER_GPUS=0,1,2,3 $ARGUS_PYTHON make_scene.py --pipeline   # dust VDB bake (needs python openvdb + numpy; the student kept them in .deps/, not shipped) + build + 4 OPTIX ranges + encode'
BUILD_CMD='$ARGUS_PYTHON make_scene.py pipeline --samples 64 --workers 6   # NOTE: starts from the preserved base .blend of the original round (not in git)'
. "$(dirname "$0")/../reproduce_case.sh"
