from pathlib import Path
import os,subprocess,time
R=Path(__file__).resolve().parent;C=Path('@ARGUS_TMP@/argus_v62_campfire_push_r1_m1/campfire_cache/abeec6a5f9cbcd32/playback');BL='@ARGUS_BLENDER@'
for f in [1,120,202,240]:
 while not (C/f'fire_{f:04d}.vdb').exists():time.sleep(2)
 with open(R/f'out/logs/hearth_key_{f}.log','w') as log:subprocess.run([BL,'-b','-t','3','--python-exit-code','1','-P',str(R/'hearth_render.py'),'--','preview/hearth_v1',str(f)],stdout=log,stderr=subprocess.STDOUT,check=True)
 print('KEY_COMPLETE',f,flush=True)
