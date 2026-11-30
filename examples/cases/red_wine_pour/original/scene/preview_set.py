import bpy,os,sys
sys.path.insert(0,os.getcwd());import make_scene as m
bpy.ops.wm.open_mainfile(filepath=m.BLEND)
for ob in bpy.data.objects:
 if any(md.type=='FLUID' and md.fluid_type=='DOMAIN' for md in ob.modifiers):ob.hide_render=True
m.gpu();s=bpy.context.scene;s.cycles.samples=64
for f in [1,80,160,240]:
 s.frame_set(f);s.render.filepath=os.path.join(m.OUT,'preview','set_iteration2',f'{f:04d}.png');bpy.ops.render.render(write_still=True)
