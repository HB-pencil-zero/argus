import bpy,json,sys,time
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import collision_pipeline as C
ob=C.rig();d=ob.modifiers[0].domain_settings;s=bpy.context.scene
d.cache_frame_pause_data=60;d.has_cache_baked_data=True;d.cache_frame_end=300;d.timesteps_max=4;s.frame_set(60)
bpy.ops.wm.save_as_mainfile(filepath=str(C.CACHE/'source_rig.blend'))
t=time.monotonic();print('RESUME_START',C.CONFIG_HASH,flush=True);bpy.ops.fluid.bake_data();bpy.ops.wm.save_as_mainfile(filepath=str(C.CACHE/'source_rig.blend'))
rep={'hash':C.CONFIG_HASH,'end':300,'seconds':time.monotonic()-t,'resumed_from':60,'warmup_timesteps_max':6,'delivery_timesteps_max':4,'cache':str(C.CACHE),'voxel_m':C.SPEC['voxel_m']};(R/'out/collision_bake_300.json').write_text(json.dumps(rep,indent=2));print('RESUME_COMPLETE',rep,flush=True)
