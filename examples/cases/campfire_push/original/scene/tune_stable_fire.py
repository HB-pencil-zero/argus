import bpy,sys
sys.path.insert(0,'.')
from make_scene import OUT,gpu
bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'));s=bpy.context.scene
m=bpy.data.objects['Mantaflow VDB playback'].data.materials[0];n=m.node_tree.nodes;p=next(n for n in n if n.type=='PRINCIPLED_VOLUME')
p.inputs['Emission Strength'].links[0].from_node.inputs[1].default_value=6
p.inputs['Density'].links[0].from_node.inputs[1].default_value=1.2
# Let the bright hot core grade into orange tongues instead of saturating the whole fire.
for node in n:
 if node.type=='MAP_RANGE':node.inputs['To Min'].default_value=1050;node.inputs['To Max'].default_value=2350
for node in s.world.node_tree.nodes:
 if node.type=='BACKGROUND' and not node.inputs['Color'].is_linked:node.inputs['Strength'].default_value=.75
s.frame_set(1);bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'));gpu();s.render.filepath=str(OUT/'preview/stable_fire_tuned.png');bpy.ops.render.render(write_still=True)
