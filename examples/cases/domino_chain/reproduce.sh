#!/bin/bash
# domino_chain: see ../reproduce_case.sh for the options (default: dry run; --live; --live-zero; --scene <dir> [fresh|original])
CASE=domino_chain TASK=domino_chain.md BEST=fresh
FRESH_BUILD_CMD='$ARGUS_BLENDER -b -t 6 -P make_scene.py -- build --samples 192 && $ARGUS_BLENDER -b -t 6 -P make_scene.py -- deliver --samples 192   # fresh scene + full-chain Bullet bake, then 4 GPU render ranges + encode + lookdev'
BUILD_CMD='$ARGUS_BLENDER -b -t 8 -P make_scene.py -- --deliver   # build + walnut maps + Bullet bake + 4 OPTIX workers (GPUs 0-3) + encode'
. "$(dirname "$0")/../reproduce_case.sh"
