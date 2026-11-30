import bpy,sys
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import collision_pipeline as C
bpy.ops.wm.open_mainfile(filepath=str(C.CACHE/'source_rig.blend'),load_ui=False);d=bpy.data.objects['Verified Mantaflow collision domain'].modifiers[0].domain_settings
for k in ['cache_frame_pause_data','cache_frame_end','timesteps_max','has_cache_baked_data','cache_type']:
 p=d.bl_rna.properties[k];print(k,'readonly',p.is_readonly,'value',getattr(d,k),flush=True)
