import bpy,os
from mathutils import Vector
sc=bpy.context.scene;sc.frame_set(240)
shards=[o for o in sc.objects if o.name.startswith('Porcelain shard')]
obj=max(shards,key=lambda o:max(p.area for p in o.data.polygons if p.material_index==2))
for item in sc.objects:item.hide_render=item not in [obj,sc.camera]
obj.animation_data_clear();obj.location=(0,0,0);obj.rotation_quaternion=(1,0,0,0)
face=max([p for p in obj.data.polygons if p.material_index==2],key=lambda p:p.area)
target=face.center.copy();normal=face.normal.normalized()
cam=sc.camera;cam.animation_data_clear();cam.location=target+normal*.13+Vector((0,0,.025))
cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler();cam.data.lens=60;cam.data.dof.use_dof=False
world=bpy.data.worlds.new('Temporary neutral silhouette backdrop');world.use_nodes=True;world.node_tree.nodes['Background'].inputs[0].default_value=(.06,.06,.06,1);world.node_tree.nodes['Background'].inputs[1].default_value=.06;sc.world=world
direction=(obj.data.vertices[face.vertices[1]].co-obj.data.vertices[face.vertices[0]].co).normalized()
for loc,power,size in [(target+direction*.075+normal*.008,.10,.025),(cam.location+Vector((.03,.04,0)),.015,.08)]:
 light=bpy.data.lights.new('Fracture relief inspection light','AREA');light.energy=power;light.size=size
 item=bpy.data.objects.new(light.name,light);sc.collection.objects.link(item);item.location=loc;item.rotation_euler=(target-item.location).to_track_quat('-Z','Y').to_euler()
sc.render.use_motion_blur=False;sc.view_settings.exposure=-.35;sc.cycles.samples=64
pref=bpy.context.preferences.addons['cycles'].preferences;pref.compute_device_type='OPTIX';pref.get_devices()
for d in pref.devices:d.use=d.type=='OPTIX'
os.makedirs('out/preview/edge',exist_ok=True);sc.render.filepath='out/preview/edge/0240.png';bpy.ops.render.render(write_still=True)
print('Inspected',obj.name,'geometric cut relief',obj['geometric_cut_relief_m'])
