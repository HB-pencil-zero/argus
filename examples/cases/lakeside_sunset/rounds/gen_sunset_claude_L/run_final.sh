#!/bin/bash
export CUDA_VISIBLE_DEVICES=0 TMPDIR=__ARGUS_TMP__
cd __ROUND_DIR__
B=__ARGUS_BLENDER__
for w in 1 2 3; do
  nohup $B -b out/scene.blend -P make_scene.py -- render $w 240 3 32 100 > logs/worker$w.log 2>&1 &
  echo $! >> logs/pids.txt
done
