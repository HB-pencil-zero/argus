import bpy,sys,json
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import collision_pipeline as C,make_scene as M
bpy.ops.wm.open_mainfile(filepath=str(R/'out/hearth_set.blend'),load_ui=False);s=bpy.context.scene
with bpy.data.libraries.load(str(C.CACHE/'source_rig.blend'),link=False) as (src,dst):dst.collections=src.collections
for c in dst.collections:
 if c and c.name not in s.collection.children:s.collection.children.link(c)
rig=bpy.data.collections.get('Collision constrained source rig');rig.hide_render=True;rig.hide_viewport=True
coll=bpy.data.collections.get('Watertight hearth collision proxies');coll.hide_render=True;coll.hide_viewport=True
v=bpy.data.volumes.new('New hearth collision bake');v.filepath=str(C.CACHE/'playback/fire_0001.vdb');v.is_sequence=True;v.frame_start=61;v.frame_duration=240;v.frame_offset=0;v.sequence_mode='CLIP'
o=bpy.data.objects.new('Mantaflow VDB playback',v);s.collection.objects.link(o);v.materials.append(bpy.data.materials['F3 density and flame independent transfer']);v.render.step_size=.025;v.render.clipping=.0001;v.materials[0].cycles.volume_step_rate=1
s.frame_start=61;s.frame_end=300;s['configuration_hash']=C.CONFIG_HASH;s['cache_root']=str(C.CACHE);s['output_mapping']='output1..240 => scene61..300';M.gpu();s.frame_set(61)
bpy.ops.wm.save_as_mainfile(filepath=str(R/'out/scene.blend'))
