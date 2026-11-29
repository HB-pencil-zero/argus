import bpy,sys,os,math
sys.path.insert(0,os.getcwd());import make_scene as m

def polish_set():
 table=bpy.data.objects['Aged oak tabletop'];table.dimensions=(3.2,3.4,.035);table.location.y=.72
 # A pair of far-cellar bottles provide an asymmetric, defocused depth cue.
 if 'Cellar reserve bottle 0' not in bpy.data.objects:
  bottle=m.mat_principled('Cellar reserve • smoked olive glass',(.012,.022,.013),.18)
  p=bottle.node_tree.nodes.get('Principled BSDF');p.inputs['Transmission Weight'].default_value=.22;p.inputs['IOR'].default_value=1.52
  cap=m.mat_principled('Reserve capsule • antique gold',(.12,.055,.014),.29,.68)
  label=m.mat_principled('Reserve label • aged parchment',(.18,.13,.08),.8)
  for i,(x,y) in enumerate([(-.48,.96),(-.39,1.16),(.51,1.53)]):
   prof=[(0,0),(.027,0),(.034,.006),(.035,.018),(.035,.185),(.034,.203),(.026,.224),(.014,.24),(.013,.285),(.015,.286),(.015,.296),(.013,.3),(0,.3)]
   m.lathe('Cellar reserve bottle '+str(i),prof,bottle,96,(x,y,0),1)
   m.lathe('Gold reserve capsule '+str(i),[(.013,.264),(.014,.265),(.014,.298),(.012,.301),(0,.301)],cap,64,(x,y,0),1)
   m.lathe('Soft background bottle label '+str(i),[(.0351,.074),(.0351,.137)],label,64,(x,y,0),0)
 if 'CAUSTIC • focused amber through wine' not in bpy.data.objects:
  ca=m.area('CAUSTIC • focused amber through wine',(.105,.045,.32),(.035,0,.16),5.0,(1,.72,.46),.004,.004);ca.data.cycles.is_caustics_light=True;ca.data.specular_factor=.05
 # Organic fine roughness variation avoids a uniform plastic slate appearance.
 mat=bpy.data.materials['Slate • split stone / waxed satin'];n=mat.node_tree.nodes;l=mat.node_tree.links;p=n.get('Principled BSDF')
 if not n.get('Slate roughness variation'):
  t=n.new('ShaderNodeTexNoise');t.name='Slate roughness variation';t.inputs['Scale'].default_value=29;t.inputs['Detail'].default_value=5;t.inputs['Roughness'].default_value=.7;r=n.new('ShaderNodeMapRange');r.inputs['From Min'].default_value=0;r.inputs['From Max'].default_value=1;r.inputs['To Min'].default_value=.23;r.inputs['To Max'].default_value=.42;l.new(t.outputs['Fac'],r.inputs[0]);l.new(r.outputs[0],p.inputs['Roughness'])

if __name__=='__main__':
 from refine_scene import refine
 bpy.ops.wm.open_mainfile(filepath=os.path.join(m.OUT,'combined_preview.blend'));refine(2);polish_set();m.gpu();s=bpy.context.scene;s.frame_set(48);s.cycles.samples=96;s.render.filepath=os.path.join(m.OUT,'preview','polished_0048.png');bpy.ops.render.render(write_still=True)
