import bpy
from pathlib import Path
R=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'))
s=bpy.context.scene
for m in bpy.data.materials:
 if 'volume' in m.name.lower() or 'shader' in m.name.lower():
  print('MATERIAL',m.name,[(p.identifier,str(getattr(m.cycles,p.identifier))) for p in m.cycles.bl_rna.properties if 'volume' in p.identifier])
print('STEPS',s.cycles.volume_max_steps,s.cycles.volume_step_rate)
