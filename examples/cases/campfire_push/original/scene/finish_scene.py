import bpy,sys
sys.path.insert(0,'.')
from make_scene import OUT,ROOT,gpu,aim
bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'),load_ui=False);s=bpy.context.scene
# Keep far terrain boundary outside the optical view throughout the push.
cam=s.camera
for fr,loc,target in [(61,(3.35,-7.4,2.25),(.50,.35,.46)),(300,(2.75,-6.25,2.0),(.48,.35,.55))]:
 cam.location=loc;aim(cam,target);cam.keyframe_insert('location',frame=fr);cam.keyframe_insert('rotation_euler',frame=fr)
for fc in cam.animation_data.action.fcurves:
 for k in fc.keyframe_points:k.interpolation='LINEAR'
# Small subgrid detail modulates existing Mantaflow combustion only, never its silhouette.
m=bpy.data.objects['Mantaflow VDB playback'].data.materials[0];n=m.node_tree.nodes;l=m.node_tree.links;p=next(x for x in n if x.type=='PRINCIPLED_VOLUME')
old=p.inputs['Emission Strength'].links[0].from_socket
geo=n.new('ShaderNodeNewGeometry');adv=n.new('ShaderNodeVectorMath');adv.operation='ADD';l.new(geo.outputs['Position'],adv.inputs[0])
for f,z in [(61,0),(300,-7)]:adv.inputs[1].default_value=(0,0,z);adv.inputs[1].keyframe_insert('default_value',frame=f)
noise=n.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=12;noise.inputs['Detail'].default_value=3;noise.inputs['Roughness'].default_value=.7;l.new(adv.outputs[0],noise.inputs['Vector'])
r=n.new('ShaderNodeMapRange');r.inputs['From Min'].default_value=.3;r.inputs['From Max'].default_value=.7;r.inputs['To Min'].default_value=.08;r.inputs['To Max'].default_value=1.1;l.new(noise.outputs['Fac'],r.inputs[0])
mult=n.new('ShaderNodeMath');mult.operation='MULTIPLY';l.new(old,mult.inputs[0]);l.new(r.outputs[0],mult.inputs[1]);l.new(mult.outputs[0],p.inputs['Emission Strength'])
s.cycles.volume_bounces=2;s.cycles.samples=64;s['lookdev_iteration']=3
s['fire_detail']='Actual animated Mantaflow flame/density VDB with small procedural subgrid emission modulation'
s.frame_set(61);gpu();bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
s.render.filepath=str(OUT/'preview/refinement_3.png');bpy.ops.render.render(write_still=True)
