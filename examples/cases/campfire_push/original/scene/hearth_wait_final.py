import time,subprocess
from pathlib import Path
R=Path(__file__).resolve().parent;C=Path('@ARGUS_TMP@/argus_v62_campfire_push_r1_m1/campfire_cache/abeec6a5f9cbcd32/playback/fire_0240.vdb');BL='@ARGUS_BLENDER@'
while not C.exists():time.sleep(1)
subprocess.run([BL,'-b','-t','3','--python-exit-code','1','-P',str(R/'hearth_final_save.py')],check=True)
subprocess.run([BL,'-b','-t','3','--python-exit-code','1','-P',str(R/'hearth_render.py'),'--','preview/hearth_final','240'],check=True)
