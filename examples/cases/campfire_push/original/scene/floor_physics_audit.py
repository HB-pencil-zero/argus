import bpy,json
from pathlib import Path
R=Path(__file__).resolve().parent;O=R/'out';bpy.ops.wm.open_mainfile(filepath=str(O/'scene.blend'),load_ui=False);s=bpy.context.scene;report={'domain':[],'flows':[],'volume':[],'materials':{},'raw_cache_data_count':len(list((R/'tmp/cache_f3/data').glob('*.vdb')))}
for ob in s.objects:
 for mod in ob.modifiers:
  if mod.type=='FLUID':
   if mod.fluid_type=='DOMAIN':
    d=mod.domain_settings;report['domain'].append({'name':ob.name,'type':d.domain_type,'resolution':d.resolution_max,'dimensions_m':list(ob.dimensions),'cache_directory':d.cache_directory,'cache_exists':Path(d.cache_directory).exists()})
   elif mod.fluid_type=='FLOW':report['flows'].append({'name':ob.name,'flow_type':mod.flow_settings.flow_type,'behavior':mod.flow_settings.flow_behavior})
 if ob.type=='VOLUME':
  ob.data.grids.load();report['volume'].append({'path':ob.data.filepath,'grids':[g.name for g in ob.data.grids],'frame_start':ob.data.frame_start,'frame_offset':ob.data.frame_offset,'duration':ob.data.frame_duration})
for name in ['HERO fractured char plates, localized banked fissures','Damp broken pine bark fragments']:
 m=bpy.data.materials.get(name)
 if m:report['materials'][name]={'emission_inputs':[(n.name,str(n.inputs['Emission Color'].default_value),bool(n.inputs['Emission Strength'].is_linked)) for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED']}
(O/'floor_physics_audit.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
