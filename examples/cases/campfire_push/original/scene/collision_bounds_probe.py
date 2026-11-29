import bpy,sys,json
from pathlib import Path
from mathutils import Vector
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import collision_pipeline as C
bpy.ops.wm.open_mainfile(filepath=str(C.CACHE/'source_rig.blend'),load_ui=False);s=bpy.context.scene;o=bpy.data.objects['Verified Mantaflow collision domain'];d=o.modifiers[0].domain_settings
for frame in [1,10,20]:
 s.frame_set(frame);dg=bpy.context.evaluated_depsgraph_get();ev=o.evaluated_get(dg)
 print('BOUND',frame,[list(ev.matrix_world@Vector(v)) for v in ev.bound_box],flush=True)
 print('SETTINGS',d.domain_resolution[:],d.has_cache_baked_data,d.cache_frame_pause_data,flush=True)
