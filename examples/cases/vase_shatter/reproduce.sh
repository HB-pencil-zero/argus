#!/bin/bash
# vase_shatter: see ../reproduce_case.sh for the options (default: dry run; --live; --live-zero; --scene <dir>)
CASE=vase_shatter TASK=vase_shatter.md BUILD_CMD='$ARGUS_BLENDER -b --factory-startup -P make_scene.py -- all   # pattern, geometry, rigid-body fracture, retime, look, render workers, encode'
. "$(dirname "$0")/../reproduce_case.sh"
