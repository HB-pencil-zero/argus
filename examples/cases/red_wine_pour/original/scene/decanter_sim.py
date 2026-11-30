import bpy,os,sys
from mathutils import Vector
sys.path.insert(0,os.getcwd());import make_scene as m
bpy.ops.wm.open_mainfile(filepath=m.BLEND);s=bpy.context.scene;s.frame_set(1)
# Independent genuine FLIP reservoir inside the visible decanter.
for ob in list(bpy.data.objects):
 if ob.name.startswith(('WINE •','FLUID INITIAL','INFLOW','COLLISION')):bpy.data.objects.remove(ob,do_unlink=True)
dec=bpy.data.objects['Decanter • curved crystal / rolled pouring lip'];col=dec.copy();col.data=dec.data.copy();bpy.context.collection.objects.link(col);col.name='COLLISION • decanter crystal';col.hide_render=True
for mod in list(col.modifiers):col.modifiers.remove(mod)
# Solidify the closed glass surface outward to ensure grid collision coverage.
sol=col.modifiers.new('Voxel safe extra wall','SOLIDIFY');sol.thickness=.003;sol.offset=1
m.effector(col);col.modifiers[-1].effector_settings.surface_distance=.5
prof=[(0,.007),(.025,.007),(.040,.010),(.046,.020),(.049,.034),(.048,.054),(.043,.074),(.032,.094),(.021,.111),(.012,.132),(.008,.155),(.006,.179),(.006,.195),(0,.195)]
initial=m.lathe('RESERVOIR INITIAL • decanter wine',prof,None,64,sub=0);initial.matrix_world=dec.matrix_world.copy()
# Clip the volume to a physically horizontal initial free surface.
cut=m.cube('Initial horizontal fill volume',(-.12,0,.315),(.5,.3,.11));bpy.context.view_layer.objects.active=initial;bo=initial.modifiers.new('Horizontal free surface','BOOLEAN');bo.operation='INTERSECT';bo.object=cut;bpy.ops.object.modifier_apply(modifier=bo.name);bpy.data.objects.remove(cut,do_unlink=True);m.flow(initial,vel=(.03,0,-.01))
# A slow feed in the cropped rear reservoir maintains the off-screen pouring supply.
pt=dec.matrix_world@Vector((0,0,.035));bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=12,radius=.009,location=pt+Vector((0,0,-.019)));src=bpy.context.object;src.name='RESERVOIR INFLOW • upstream wine';f=m.flow(src,'INFLOW',(.045,0,-.02));f.use_inflow=True;f.keyframe_insert('use_inflow',frame=1);f.keyframe_insert('use_inflow',frame=170);f.use_inflow=False;f.keyframe_insert('use_inflow',frame=171)
dom=m.cube('DECANTER WINE • MANTAFLOW RESERVOIR',(-.117,0,.388),(.276,.15,.188),bpy.data.materials['Wine • ruby transmission / Beer–Lambert absorption']);mod=dom.modifiers.new('Reservoir FLIP • baked simulation','FLUID');mod.fluid_type='DOMAIN';d=mod.domain_settings;d.domain_type='LIQUID';d.resolution_max=72;d.cache_type='MODULAR';d.cache_directory=os.path.join(m.CACHE,'decanter_final_72');d.cache_frame_start=1;d.cache_frame_end=240;d.cache_data_format='UNI';d.cache_mesh_format='BOBJECT';d.use_mesh=True;d.mesh_scale=2;d.mesh_particle_radius=1.6;d.mesh_smoothen_pos=2;d.mesh_smoothen_neg=2;d.particle_number=2;d.flip_ratio=.9;d.time_scale=.72;d.timesteps_min=1;d.timesteps_max=4;d.use_collision_border_bottom=False;d.use_collision_border_top=False;d.use_collision_border_left=False;d.use_collision_border_right=False;d.use_collision_border_front=False;d.use_collision_border_back=False
sm=dom.modifiers.new('Reservoir optical smoothing','SMOOTH');sm.factor=.65;sm.iterations=3;dom.cycles.is_caustics_caster=True
bpy.context.view_layer.objects.active=dom;dom.select_set(True);s.frame_set(1)
path=os.path.join(m.OUT,'decanter_sim.blend');bpy.ops.wm.save_as_mainfile(filepath=path)
print('RESERVOIR_BAKE_DATA_START',flush=True);bpy.ops.fluid.bake_data();print('RESERVOIR_DATA_DONE',flush=True);bpy.ops.wm.save_as_mainfile(filepath=path);bpy.ops.fluid.bake_mesh();print('RESERVOIR_MESH_DONE',flush=True);bpy.ops.wm.save_as_mainfile(filepath=path)
