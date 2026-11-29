import bpy,sys
sys.path.insert(0,'.')
from make_scene import OUT,gpu
bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'));s=bpy.context.scene
ob=bpy.data.objects['Mantaflow VDB playback'];ob.data.filepath=str(OUT/'fire_final/fire_0001.vdb');ob.data.velocity_grid=''
m=ob.data.materials[0];n=m.node_tree.nodes;l=m.node_tree.links;p=next(x for x in n if x.type=='PRINCIPLED_VOLUME')
p.inputs['Emission Strength'].links[0].from_node.inputs[1].default_value=30
p.inputs['Emission Strength'].links[0].from_node.inputs[0].links[0].from_node.inputs[1].default_value=1.7
for node in n:
 if node.type=='MAP_RANGE':node.inputs['To Min'].default_value=1200;node.inputs['To Max'].default_value=2800
p.inputs['Density'].links[0].from_node.inputs[1].default_value=.45
s.cycles.volume_step_rate=1;s['lookdev_iteration']=4
# retain inspectable simulation setup in delivered scene, replace the discarded first bake domain
old=bpy.data.objects.get('Real Mantaflow combustion domain')
if old:bpy.data.objects.remove(old,do_unlink=True)
with bpy.data.libraries.load(str(OUT/'simulation_final.blend'),link=False) as (src,dst):dst.objects=['Mantaflow Fire Smoke Domain']
d=dst.objects[0];s.collection.objects.link(d);d.hide_render=True;d.hide_viewport=True;d.modifiers[0].domain_settings.cache_directory=str(OUT/'cache_final')
s['simulation']='True Mantaflow gas/fire+smoke, 144 base resolution, fixed real-scale domain, 300 frames, 60-frame preroll. No synthetic flame geometry.'
s.frame_set(1);gpu();bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'));s.render.filepath=str(OUT/'preview/corrected_fire.png');bpy.ops.render.render(write_still=True)
