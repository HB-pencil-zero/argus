import bpy, os, math
ROOT=os.path.dirname(os.path.abspath(__file__))
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_plane_add(size=4,location=(0,0,0));obj=bpy.context.object
m=bpy.data.materials.new('Calibration only');m.use_nodes=True;nt=m.node_tree;nt.nodes.clear()
coord=nt.nodes.new('ShaderNodeTexCoord');scale=nt.nodes.new('ShaderNodeVectorMath');scale.operation='MULTIPLY';scale.inputs[1].default_value=(.5,.5,.5);nt.links.new(coord.outputs['Object'],scale.inputs[0])
wave=nt.nodes.new('ShaderNodeTexWave');wave.wave_type='BANDS';wave.bands_direction='X';wave.wave_profile='SIN';wave.inputs['Scale'].default_value=1;wave.inputs['Distortion'].default_value=0;nt.links.new(scale.outputs[0],wave.inputs['Vector'])
emission=nt.nodes.new('ShaderNodeEmission');nt.links.new(wave.outputs['Fac'],emission.inputs['Color']);output=nt.nodes.new('ShaderNodeOutputMaterial');nt.links.new(emission.outputs[0],output.inputs['Surface']);obj.data.materials.append(m)
bpy.ops.object.camera_add(location=(0,0,4));cam=bpy.context.object;cam.rotation_euler=(0,0,0);cam.data.type='ORTHO';cam.data.ortho_scale=4
sc=bpy.context.scene;sc.camera=cam;sc.render.engine='CYCLES';sc.cycles.device='GPU';sc.cycles.samples=8;sc.cycles.use_denoising=False
pref=bpy.context.preferences.addons['cycles'].preferences;pref.compute_device_type='OPTIX';pref.get_devices()
for d in pref.devices:d.use=d.type=='OPTIX'
sc.render.resolution_x=1280;sc.render.resolution_y=128;sc.render.resolution_percentage=100;sc.view_settings.view_transform='Standard';sc.view_settings.look='None';sc.render.filepath=ROOT+'/out/preview/wave_4m_strip.png';bpy.ops.render.render(write_still=True)
