#!/bin/bash
# 4 Blender workers on the same GPU (scene update per frame is CPU-bound, so they overlap well)
export CUDA_VISIBLE_DEVICES=1 TMPDIR=__ARGUS_TMP__
cd __ROUND_DIR__
B=__ARGUS_BLENDER__
mkdir -p out/frames logs
for r in "1 60" "61 120" "121 180" "181 240"; do
  set -- $r
  nohup $B -b -P make_scene.py -- render $1 $2 > logs/render_$1.log 2>&1 &
done
wait
