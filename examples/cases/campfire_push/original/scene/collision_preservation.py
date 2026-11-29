import bpy,json,hashlib
from pathlib import Path
R=Path(__file__).resolve().parent;O=R/'out'
def snap(path):
 bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False);s=bpy.context.scene
 m=bpy.data.materials['F3 density and flame independent transfer'];nt=m.node_tree
 def val(v):
  try:return list(v)
  except:return v if isinstance(v,(str,int,float,bool)) else str(v)
 shader={'nodes':[(n.name,n.bl_idname,[(i.name,val(i.default_value)) for i in n.inputs if hasattr(i,'default_value')]) for n in nt.nodes],'links':[(l.from_node.name,l.from_socket.name,l.to_node.name,l.to_socket.name) for l in nt.links]}
 cameras=[]
 for f in [61,180,262,300]:s.frame_set(f);cameras.append({'frame':f,'matrix':[list(r) for r in s.camera.matrix_world],'lens':s.camera.data.lens,'fstop':s.camera.data.dof.aperture_fstop})
 return {'shader_hash':hashlib.sha256(json.dumps(shader,sort_keys=True).encode()).hexdigest(),'camera':cameras,'view':s.view_settings.view_transform,'look':s.view_settings.look,'exposure':s.view_settings.exposure,'resolution':[s.render.resolution_x,s.render.resolution_y],'fps':s.render.fps,'embers':len([o for o in s.objects if 'spark' in o.name.lower() or 'ember' in o.name.lower()]),'samples':s.cycles.samples,'bounces':s.cycles.transparent_max_bounces}
a=snap(O/'forest_set.blend');b=snap(O/'scene_candidate.blend');equal={k:a[k]==b[k] for k in ['shader_hash','camera','view','look','exposure','resolution','fps','embers']};assert all(equal.values()),equal
(O/'collision_preservation.json').write_text(json.dumps({'before':a,'after':b,'equal':equal},indent=2));print(equal)
