#!/bin/bash
# usage: render_test.sh FRAME PCT SPP  -> builds + renders test, makes small jpg
export CUDA_VISIBLE_DEVICES=1 TMPDIR=__ARGUS_TMP__
cd __ROUND_DIR__
B=__ARGUS_BLENDER__
if [ "$4" != "nobuild" ]; then $B -b -P make_scene.py -- build 2>&1 | grep -E "Error|error|saved" ; fi
( time $B -b -P make_scene.py -- test $1 $2 $3 $5 ) 2>&1 | grep -E "Error|error|real" 
__ARGUS_PYTHON__ -c "
import cv2; im=cv2.imread('out/test_%04d.png'%$1); im=cv2.resize(im,(960,540)) if im.shape[1]>960 else im; cv2.imwrite('out/t.jpg',im,[cv2.IMWRITE_JPEG_QUALITY,82]); print(im.shape, im.mean(axis=(0,1)))"
