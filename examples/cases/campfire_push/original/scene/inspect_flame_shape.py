import bpy,numpy as np
bpy.ops.wm.open_mainfile(filepath='out/simulation.blend');bpy.context.scene.frame_set(70);dep=bpy.context.evaluated_depsgraph_get();o=bpy.data.objects['Mantaflow Fire Smoke Domain'].evaluated_get(dep);d=o.modifiers[0].domain_settings
r=np.array(d.domain_resolution);a=np.array(d.flame_grid);print('RES',r,'count',len(a),flush=True);a=a.reshape(tuple((r*2)[::-1]));m=a.max(axis=1);np.save('out/flame_mip.npy',m);print('BBOX',[tuple(x) for x in o.bound_box],flush=True)
