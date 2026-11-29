import bpy,sys,time,json,os
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import collision_pipeline as C
bpy.ops.wm.open_mainfile(filepath=str(C.CACHE/'source_rig.blend'),load_ui=False);s=bpy.context.scene;o=bpy.data.objects['Verified Mantaflow collision domain'];d=o.modifiers[0].domain_settings
import openvdb as v
files=sorted((C.CACHE/'raw/data').glob('fluid_data_*.vdb'));last=files[-1]
try:v.readAllGridMetadata(str(last));n=int(last.stem[-4:])
except:n=int(files[-2].stem[-4:])
d.cache_frame_pause_data=n;d.has_cache_baked_data=True;s.frame_set(n)
bpy.context.view_layer.objects.active=o;o.select_set(True)
print('EXACT_RESUME',n,'pause',d.cache_frame_pause_data,'baked',d.has_cache_baked_data,flush=True)
t=time.monotonic();bpy.ops.fluid.bake_data();bpy.ops.wm.save_as_mainfile(filepath=str(C.CACHE/'source_rig.blend'))
rep={'end':300,'seconds_after_resume':time.monotonic()-t,'resume_frame':n,'threads':8,'cache':str(C.CACHE),'hash':C.CONFIG_HASH,'voxel_m':C.SPEC['voxel_m']};(R/'out/collision_bake_300.json').write_text(json.dumps(rep,indent=2));print('COMPLETE',rep,flush=True)
