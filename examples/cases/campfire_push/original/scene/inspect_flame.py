import bpy,numpy as np
bpy.ops.wm.open_mainfile(filepath='out/simulation.blend');bpy.context.scene.frame_set(40);bpy.context.view_layer.update();o=bpy.data.objects['Mantaflow Fire Smoke Domain'];e=o.evaluated_get(bpy.context.evaluated_depsgraph_get());d=e.modifiers[0].domain_settings
for key in ['flame_grid','density_grid','heat_grid']:
 a=np.array(getattr(d,key));print(key,a.shape,float(a.max()) if len(a) else '',np.quantile(a[a>0],[0,.1,.5,.9,1]) if len(a[a>0]) else '',flush=True)
print('RES',d.domain_resolution[:])
