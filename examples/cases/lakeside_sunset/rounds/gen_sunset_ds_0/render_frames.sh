#!/bin/bash
# render the 10 s sequence with several parallel blender processes on the shared GPU
cd "$(dirname "$0")"
BLENDER=__ARGUS_BLENDER__
export CUDA_VISIBLE_DEVICES=1
mkdir -p logs out/frames
start=$(date +%s)
$BLENDER -b out/scene.blend -s 1   -e 80  -a > logs/r1.log 2>&1 &
$BLENDER -b out/scene.blend -s 81  -e 160 -a > logs/r2.log 2>&1 &
$BLENDER -b out/scene.blend -s 161 -e 240 -a > logs/r3.log 2>&1 &
wait
echo "ALL DONE in $(( $(date +%s) - start ))s"
