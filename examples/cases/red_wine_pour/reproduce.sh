#!/bin/bash
# red_wine_pour: see ../reproduce_case.sh for the options (default: dry run; --live; --live-zero; --scene <dir>)
CASE=red_wine_pour TASK=red_wine_pour.md SEED_MODE=gate BUILD_CMD='$ARGUS_BLENDER -b -P make_scene.py -- pipeline   # build, Mantaflow bakes (RAM disk), reservoir, finalize, render, encode'
. "$(dirname "$0")/../reproduce_case.sh"
