import bpy,sys,os,math
from mathutils import Vector
ROOT=os.path.dirname(os.path.abspath(__file__))
def aim(o,p):o.rotation_euler=(Vector(p)-o.location).to_track_quat('-Z','Y').to_euler()
def refine(stage):
 sc=bpy.context.scene
 if stage==1:
  # Retime only physics-derived samples. Source 59 hits floor at output 88.
  source=[1,25,55,60,78,120,240];dest=[1,40,78,90,150,200,240]
  def warp(f):
   for i in range(len(source)-1):
    if f<=source[i+1]:return dest[i]+(f-source[i])/(source[i+1]-source[i])*(dest[i+1]-dest[i])
   return 240
  for o in bpy.data.objects:
   if o.name.startswith(('Porcelain shard','Porcelain dust puff')) and o.animation_data:
    for fc in o.animation_data.action.fcurves:
     for k in fc.keyframe_points:
      k.co.x=warp(k.co.x);k.handle_left.x=k.co.x;k.handle_right.x=k.co.x;k.interpolation='LINEAR'
  dust=bpy.data.materials['Airborne porcelain powder | eroded 3D density']
  for fc in dust.node_tree.animation_data.action.fcurves:
   for k in fc.keyframe_points:k.co.x=warp(k.co.x);k.handle_left.x=k.co.x;k.handle_right.x=k.co.x;k.interpolation='LINEAR'
  sc['presentation_impact_frame']=88;sc['time_remap']='Physical samples 1,25,55,60,78,120,240 -> screen frames 1,40,78,90,150,200,240. No resimulation or invented fragment movement.'
  sc.world.node_tree.nodes.get('Background').inputs[1].default_value=.014
  sc.view_settings.exposure=-.25
  for name,energy in [('Large warm museum softbox',650),('Cool long window rim',950),('Front porcelain silk',95),('Gallery depth pool',450)]:bpy.data.lights[name].energy=energy
  p=bpy.data.materials['Warm limestone architecture'].node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(.20,.17,.125,1)
  p=bpy.data.materials['Shadowed walnut wall panels'].node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(.025,.019,.015,1)
  bpy.data.materials['Gallery air | subtle aerial depth'].node_tree.nodes.get('Principled Volume').inputs['Density'].default_value=.0025
  sc.cycles.samples=48;sc.cycles.adaptive_threshold=.035;sc.cycles.volume_step_rate=1.5
  cam=sc.camera;cam.animation_data_clear();focus=bpy.data.objects['Focus | moving porcelain plane'];focus.animation_data_clear()
  for f,loc,target in [(1,(2.15,-4.85,.88),(-.08,.10,.65)),(65,(1.95,-4.5,.75),(.0,.1,.48)),(110,(1.68,-3.85,.62),(.12,.08,.24)),(175,(1.35,-3.2,.58),(.22,.08,.10)),(240,(1.12,-2.85,.55),(.25,.08,.08))]:
   cam.location=loc;aim(cam,target);cam.keyframe_insert('location',frame=f);cam.keyframe_insert('rotation_euler',frame=f);focus.location=target;focus.keyframe_insert('location',frame=f)
  # Hide invisible volume bounds after their density disappears, reducing unnecessary ray marching.
  for o in bpy.data.objects:
   if o.name.startswith('Porcelain dust puff'):
    o.hide_render=True;o.keyframe_insert('hide_render',frame=1);o.keyframe_insert('hide_render',frame=86);o.hide_render=False;o.keyframe_insert('hide_render',frame=87);o.keyframe_insert('hide_render',frame=225);o.hide_render=True;o.keyframe_insert('hide_render',frame=226)
  # Preserve an opening at the end of the gallery.
  wall=bpy.data.objects['Far wall'];wall.location.x=-3;wall.dimensions.x=2
  sc['lookdev_revision']=1
 if stage==2:
  # Keep HDR illumination but replace visible industrial HDR with a cool gallery vista.
  nt=sc.world.node_tree;out=next(n for n in nt.nodes if n.type=='OUTPUT_WORLD');original=nt.nodes.get('Background')
  camera_bg=nt.nodes.new('ShaderNodeBackground');camera_bg.name='Cool distant air';camera_bg.inputs[0].default_value=(.035,.055,.09,1);camera_bg.inputs[1].default_value=.45
  lp=nt.nodes.new('ShaderNodeLightPath');mix=nt.nodes.new('ShaderNodeMixShader');nt.links.new(lp.outputs['Is Camera Ray'],mix.inputs[0]);nt.links.new(original.outputs[0],mix.inputs[1]);nt.links.new(camera_bg.outputs[0],mix.inputs[2]);nt.links.new(mix.outputs[0],out.inputs[0])
  # Control softbox reflections and use a physically small micro-finish.
  for name,val in [('Cool long window rim',.32),('Large warm museum softbox',.6),('Front porcelain silk',.3)]:bpy.data.lights[name].specular_factor=val
  nt=bpy.data.materials['Honed graphite limestone | calcite veins and polish'].node_tree;p=nt.nodes.get('Principled BSDF')
  for n in nt.nodes:
   if n.type=='BUMP':n.inputs['Strength'].default_value=.035;n.inputs['Distance'].default_value=.000035
   if n.type=='MAP_RANGE':n.inputs['To Min'].default_value=.17;n.inputs['To Max'].default_value=.23
  # Non-periodic calcite threads in the polished stone, no image tiling.
  no=nt.nodes.new('ShaderNodeTexNoise');no.inputs['Scale'].default_value=1.35;no.inputs['Detail'].default_value=5;no.inputs['Roughness'].default_value=.7;no.inputs['Distortion'].default_value=2.3
  coord=next(n for n in nt.nodes if n.type=='TEX_COORD');nt.links.new(coord.outputs['Object'],no.inputs['Vector'])
  ramp=nt.nodes.new('ShaderNodeValToRGB');cr=ramp.color_ramp;cr.elements[0].position=.48;cr.elements[0].color=(0,0,0,1);cr.elements[1].position=.492;cr.elements[1].color=(.22,.22,.22,1);e=cr.elements.new(.502);e.color=(0,0,0,1);nt.links.new(no.outputs['Fac'],ramp.inputs[0])
  old=p.inputs['Base Color'].links[0].from_socket;mixc=nt.nodes.new('ShaderNodeMixRGB');mixc.blend_type='MIX';nt.links.new(ramp.outputs[0],mixc.inputs[0]);nt.links.new(old,mixc.inputs[1]);mixc.inputs[2].default_value=(.22,.25,.25,1);nt.links.new(mixc.outputs[0],p.inputs['Base Color'])
  bpy.data.objects['Foreground architectural reveal'].location.x=-1.68;bpy.data.objects['Foreground bronze edge'].location.x=-1.57
  # Warm grazed stone texture, imperceptible at distance but breaks pristine CG flats.
  nt=bpy.data.materials['Warm limestone architecture'].node_tree;p=nt.nodes.get('Principled BSDF');n=nt.nodes.new('ShaderNodeTexNoise');n.inputs['Scale'].default_value=38;n.inputs['Detail'].default_value=3;b=nt.nodes.new('ShaderNodeBump');b.inputs['Strength'].default_value=.13;b.inputs['Distance'].default_value=.001;nt.links.new(n.outputs['Fac'],b.inputs['Height']);nt.links.new(b.outputs[0],p.inputs['Normal'])
  sc.cycles.samples=64;sc.cycles.adaptive_threshold=.025
  sc['lookdev_revision']=2
 sc.frame_set(1);bpy.ops.wm.save_as_mainfile(filepath=ROOT+'/out/scene.blend')
if __name__=='__main__':refine(int(sys.argv[-1]))
