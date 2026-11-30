import bpy,os,sys
from mathutils import Vector
sys.path.insert(0,os.getcwd());import make_scene as m

def refine(iteration=1):
 s=bpy.context.scene
 s.view_settings.exposure=-.65
 p=bpy.data.materials['Crystal • 1.52 • blown 0.85 mm wall'].node_tree.nodes.get('Principled BSDF');p.inputs['Roughness'].default_value=.022
 powers={'KEY • warm tall silk':2.8,'EDGE • cool vertical strip':3.3,'RIM • warm overhead ribbon':4,'WINE • transmitted amber ruby kicker':3.0,'FILL • soft slate blue':.65,'DECANTER • narrow reflection':2.8}
 for n,p in powers.items():bpy.data.lights[n].energy=p
 bpy.data.lights['KEY • warm tall silk'].size=.024;bpy.data.lights['EDGE • cool vertical strip'].size=.012
 w=s.world;n=w.node_tree.nodes;l=w.node_tree.links;o=n.get('World Output');bg=n.get('Background');bg.inputs['Strength'].default_value=.06
 if not n.get('Camera dark cellar'):
  c=n.new('ShaderNodeBackground');c.name='Camera dark cellar';c.inputs[0].default_value=(.026,.036,.055,1);c.inputs[1].default_value=.7
  lp=n.new('ShaderNodeLightPath');mix=n.new('ShaderNodeMixShader');l.new(lp.outputs['Is Camera Ray'],mix.inputs[0]);l.new(bg.outputs[0],mix.inputs[1]);l.new(c.outputs[0],mix.inputs[2]);l.new(mix.outputs[0],o.inputs[0])
 cam=s.camera;cam.animation_data_clear();cam.data.lens=52;cam.data.dof.aperture_fstop=3.2
 for fr,pos,target in [(1,(.365,-.92,.43),(-.025,0,.19)),(240,(.328,-.86,.403),(-.023,0,.186))]:
  cam.location=pos;m.aim(cam,target);cam.keyframe_insert('location',frame=fr);cam.keyframe_insert('rotation_euler',frame=fr)
 # Dark oak, richer unpolished grain.
 mat=bpy.data.materials['Oak • quarter-sawn grain and open pores'];r=next(n for n in mat.node_tree.nodes if n.type=='VALTORGB');r.color_ramp.elements[1].color=(.064,.026,.011,1)
 bpy.data.objects['Amber card • invisible to camera'].hide_render=True
 if iteration>=2:
  bpy.data.lights['WINE • transmitted amber ruby kicker'].size=.018
  bpy.data.lights['WINE • transmitted amber ruby kicker'].specular_factor=.1
  bpy.data.lights['WINE • transmitted amber ruby kicker'].cycles.is_caustics_light=True
  bpy.data.lights['RIM • warm overhead ribbon'].cycles.is_caustics_light=True
  bpy.data.lights['RIM • warm overhead ribbon'].specular_factor=.05
  bpy.data.lights['FILL • soft slate blue'].specular_factor=0
  bpy.data.lights['FILL • soft slate blue'].transmission_factor=.2
  bpy.data.lights['WINE • transmitted amber ruby kicker'].size_y=.09
  bpy.data.objects['FILL • soft slate blue'].visible_glossy=False
  bpy.data.objects['RIM • warm overhead ribbon'].visible_glossy=False
  p=bpy.data.materials['Slate • split stone / waxed satin'].node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(.008,.012,.017,1);p.inputs['Roughness'].default_value=.36;p.inputs['Coat Weight'].default_value=.08
  s.view_settings.exposure=-.4
  bpy.data.lights['WINE • transmitted amber ruby kicker'].energy=4.5
  # Narrow warm transmission and cool edge make the liquid silhouette legible.
  bpy.data.lights['WINE • transmitted amber ruby kicker'].color=(1,.48,.29)
  bpy.data.lights['KEY • warm tall silk'].energy=2.4
  bpy.data.lights['EDGE • cool vertical strip'].energy=2.5
  bpy.data.lights['EDGE • cool vertical strip'].transmission_factor=.12
  bpy.data.lights['KEY • warm tall silk'].transmission_factor=.2
  bpy.data.lights['DECANTER • narrow reflection'].transmission_factor=.15
  bpy.data.materials['Wine • ruby transmission / Beer–Lambert absorption'].node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value=(.8,.105,.17,1)
 # Granular cork albedo, independent of bump, at realistic pore scale.
 cm=bpy.data.materials['Natural cork • granular bark'];n=cm.node_tree.nodes;l=cm.node_tree.links;p=n.get('Principled BSDF')
 if not n.get('Cork pores'):
  tex=n.new('ShaderNodeTexNoise');tex.name='Cork pores';tex.inputs['Scale'].default_value=58;tex.inputs['Detail'].default_value=2.8;tex.inputs['Roughness'].default_value=.8
  r=n.new('ShaderNodeValToRGB');r.color_ramp.elements[0].position=.32;r.color_ramp.elements[0].color=(.033,.009,.002,1);r.color_ramp.elements[1].position=.65;r.color_ramp.elements[1].color=(.39,.19,.07,1);l.new(tex.outputs['Fac'],r.inputs[0]);l.new(r.outputs[0],p.inputs['Base Color'])
 # The far cellar remains visibly cool instead of clipping to featureless black.
 w.node_tree.nodes['Camera dark cellar'].inputs[0].default_value=(.026,.036,.055,1);w.node_tree.nodes['Camera dark cellar'].inputs[1].default_value=.7
 bpy.data.objects['Foreground • wine-stained natural cork'].location=(-.14,-.095,.013)
 bpy.data.objects['Wine on cork end'].location=(-.139,-.095,.013)
 s.frame_set(1)

if __name__=='__main__':
 a=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else ['1'];it=int(a[0]);bpy.ops.wm.open_mainfile(filepath=m.BLEND);refine(it)
 if 'save' in a:bpy.ops.wm.save_as_mainfile(filepath=m.BLEND)
 if 'proxy' in a:
  bpy.data.objects['WINE • MANTAFLOW LIQUID DOMAIN'].hide_render=True
  for name in ['FLUID INITIAL • 35 ml inside bowl','FLUID INITIAL • primed pour']:
   ob=bpy.data.objects[name];ob.hide_render=False;ob.modifiers.clear();ob.data.materials.append(bpy.data.materials['Wine • ruby transmission / Beer–Lambert absorption'])
 if 'render' in a:
  m.gpu();s=bpy.context.scene;s.cycles.samples=64;s.render.filepath=os.path.join(m.OUT,'preview',f'optics_iteration{it}.png');bpy.ops.render.render(write_still=True)
