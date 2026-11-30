import bpy,openvdb as v
from pathlib import Path
R=Path(__file__).resolve().parent
p=R/'tmp/cache_f3/data/fluid_data_0061.vdb';g=v.read(str(p),'flame');print('META',g.metadata,'TRANSFORM',g.transform)
bpy.ops.wm.open_mainfile(filepath=str(R/'out/simulation_f3.blend'),load_ui=False)
o=bpy.data.objects['Mantaflow Fire Smoke Domain'];d=o.modifiers[0].domain_settings
print('DOMAIN',list(o.dimensions),list(o.scale),list(o.location),'MESH',[(min(v.co[i] for v in o.data.vertices),max(v.co[i] for v in o.data.vertices)) for i in range(3)])
print('CACHE',[ (p.identifier,getattr(d,p.identifier)) for p in d.bl_rna.properties if 'cache' in p.identifier and ('pause' in p.identifier or 'baked' in p.identifier or 'resume' in p.identifier)])
