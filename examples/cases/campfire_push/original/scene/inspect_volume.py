import bpy
bpy.ops.wm.open_mainfile(filepath='out/scene.blend')
v=bpy.data.volumes[0];v.frame_offset=20;bpy.context.scene.frame_set(1);v.grids.load()
o=next(o for o in bpy.data.objects if o.type=='VOLUME');bpy.context.view_layer.update();print('BOUNDS',[tuple(p) for p in o.bound_box]);print('center',tuple(sum((__import__('mathutils').Vector(p) for p in o.bound_box),__import__('mathutils').Vector())/8))
bpy.ops.wm.open_mainfile(filepath='out/simulation.blend');s=bpy.context.scene;s.frame_set(21);o=bpy.data.objects['Mantaflow Fire Smoke Domain'];d=o.modifiers[0].domain_settings
print('DOMAIN',o.location[:],o.dimensions[:],o.scale[:]);print('DOMAIN BOUNDS',[tuple(p) for p in o.bound_box]);print('offset description',d.bl_rna.properties['cache_frame_offset'].description);print('resolution',d.domain_resolution[:]);print('fluid mtx',o.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world)
