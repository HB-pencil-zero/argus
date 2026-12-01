#!/bin/bash
cd "$(dirname "$0")"
B=__ARGUS_BLENDER__
export CUDA_VISIBLE_DEVICES=1
for r in "61 70" "71 80" "143 152" "153 160" "222 231" "232 240"; do
  set -- $r
  $B -b out/scene.blend -s $1 -e $2 -a > logs/x_$1.log 2>&1 &
done
wait
echo DONE
