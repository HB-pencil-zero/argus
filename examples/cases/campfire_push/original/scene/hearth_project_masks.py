import bpy,json,numpy as np
from pathlib import Path
R=Path(__file__).resolve().parent;D=Path('@ARGUS_TMP@/argus_v62_campfire_push_r1_m1/measure');D.mkdir(exist_ok=True)
for stage,file in [('before','forest_set.blend'),('after','scene.blend')]:
 bpy.ops.wm.open_mainfile(filepath=str(R/'out'/file),load_ui=False);s=bpy.context.scene
 obs=[o for o in s.objects if o.name.startswith(('Fire ring moss stone','Fractured charred pine log'))] if stage=='before' else [o for o in s.objects if o.name.startswith(('Hearth weathered scan stone','Hearth broken char timber'))]
 for f in [1,120,202,240]:
  s.frame_set(f+60);dg=bpy.context.evaluated_depsgraph_get();projection=s.camera.calc_matrix_camera(dg,x=1280,y=720)@s.camera.matrix_world.inverted();polys=[]
  for o in obs:
   me=o.data;me.calc_loop_triangles();a=np.empty(len(me.vertices)*3,dtype=np.float64);me.vertices.foreach_get('co',a);a=a.reshape(-1,3);h=np.column_stack((a,np.ones(len(a))));clip=h@np.array(projection@o.matrix_world).T;ndc=clip[:,:2]/clip[:,3:4];px=np.column_stack(((ndc[:,0]+1)*640,(1-ndc[:,1])*360)).round().astype(int)
   for tri in me.loop_triangles:polys.append(px[list(tri.vertices)].tolist())
  (D/f'{stage}_{f:04d}.json').write_text(json.dumps(polys,separators=(',',':')))
print('PROJECTED_MASK_TRIANGLES_COMPLETE')
