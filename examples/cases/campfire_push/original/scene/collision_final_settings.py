import bpy,sys
from pathlib import Path
R=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);s=bpy.context.scene;s.cycles.denoiser='OPENIMAGEDENOISE';s.cycles.denoising_use_gpu=False;s.cycles.texture_limit='512';s.render.use_simplify=True;s.cycles.adaptive_threshold=.35;s.cycles.adaptive_min_samples=8;s.cycles.volume_bounces=1
s.cycles.use_auto_tile=True;s.cycles.tile_size=256;s.cycles.adaptive_threshold=.5;s.cycles.adaptive_min_samples=4;s.cycles.volume_step_rate=4;s.cycles.volume_max_steps=256
s.cycles.time_limit=4.0
s['render_budget_tradeoff']='GPU is shared and six workers exhausted VRAM. Four OPTIX workers, CPU OIDN, 512 texture cap,48 max samples,adaptive .35,min8,1 volume bounce. Four-second GPU sampling time limit per hearth region; effective samples can be below48. Camera/light animation and flame transfer unchanged. Forest exterior retained from original encoded render, with12pixel feather.'
bpy.ops.wm.save_as_mainfile(filepath=str(R/'out/scene.blend'))
