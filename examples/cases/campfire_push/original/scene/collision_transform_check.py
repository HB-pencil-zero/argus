import bpy,json
from pathlib import Path
R=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False)
for o in bpy.context.scene.objects:
 if any(m.type=='FLUID' for m in o.modifiers):print('TRANSFORM',o.name,'loc',list(o.location),'scale',list(o.scale),'basis',[list(r) for r in o.matrix_basis],'bounds',[(min(v.co[k] for v in o.data.vertices),max(v.co[k] for v in o.data.vertices)) for k in range(3)],flush=True)
