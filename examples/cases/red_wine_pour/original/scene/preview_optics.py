import bpy,sys,os
sys.path.insert(0,os.getcwd())
import make_scene as m
bpy.ops.wm.open_mainfile(filepath=m.BLEND);m.gpu();s=bpy.context.scene
bpy.data.objects['WINE • MANTAFLOW LIQUID DOMAIN'].hide_render=True
for name in ['FLUID INITIAL • 35 ml inside bowl','FLUID INITIAL • primed pour']:
 ob=bpy.data.objects[name];ob.hide_render=False;ob.modifiers.clear();ob.data.materials.append(bpy.data.materials['Wine • ruby transmission / Beer–Lambert absorption'])
s.cycles.samples=48;s.render.use_motion_blur=False
s.render.filepath=os.path.join(m.OUT,'preview','optics_initial.png');bpy.ops.render.render(write_still=True)
