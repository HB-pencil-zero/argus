import bpy,sys,math
sys.path.insert(0,'.')
from make_scene import OUT,gpu
bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'),load_ui=False);s=bpy.context.scene
# Distant terrain rolls naturally instead of ending in a perfectly level cutoff.
g=bpy.data.objects['Undulating scanned forest floor']
for v in g.data.vertices:
 x,y,z=v.co
 if y>80:v.co.z+=min(1,(y-80)/100)*(7+4*math.sin(x*.035)+2*math.sin(x*.08))
g.data.update()
for n in s.world.node_tree.nodes:
 if n.type=='BACKGROUND' and not n.inputs['Color'].is_linked:n.inputs['Strength'].default_value=.32
# Coarse marching is sufficient for slowly varying broad atmospheric haze.
bpy.data.materials['Smooth blue atmospheric volume'].cycles.volume_step_rate=8
bpy.data.materials['Baked combustion render shader'].cycles.volume_step_rate=.75
s.cycles.volume_step_rate=1.5;s.cycles.volume_max_steps=512
s['lookdev_iteration']=2;s.frame_set(61);gpu();bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
s.render.filepath=str(OUT/'preview/refinement_2.png');bpy.ops.render.render(write_still=True)
