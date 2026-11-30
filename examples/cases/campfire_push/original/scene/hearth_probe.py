import bpy,json
from pathlib import Path
from mathutils import Vector
R=Path(__file__).resolve().parent;bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);s=bpy.context.scene;s.frame_set(61);dg=bpy.context.evaluated_depsgraph_get();cam=s.camera;frame=cam.data.view_frame(scene=s);print('VIEW',frame)
for x,y in [(500,411),(535,404),(555,428),(600,405),(465,452),(600,453),(515,512)]:
 nx=x/1280;ny=1-y/720;v=Vector((min(p.x for p in frame)+(max(p.x for p in frame)-min(p.x for p in frame))*nx,min(p.y for p in frame)+(max(p.y for p in frame)-min(p.y for p in frame))*ny,frame[0].z));origin=cam.matrix_world.translation;direction=(cam.matrix_world@v-origin).normalized();result=s.ray_cast(dg,origin,direction);print('PIXEL',x,y,'HIT',result[4].name if result[0] else None)
for o in s.objects:
 if o.name.startswith(('Hearth broken','Fractured','F4 fractured')):print(o.name,o.hide_render,o.visible_get(),[c.name for c in o.users_collection],list(o.location),[m.name for m in o.data.materials],len(o.data.vertices))
