import bpy,json
from pathlib import Path
from mathutils import Vector
R=Path(__file__).resolve().parent;A=Path('@ARGUS_ASSETS@/sky');out={'libraries':[]}
for p in (A/'models').glob('*/*.blend'):
 with bpy.data.libraries.load(str(p),link=False) as (src,dst):
  out['libraries'].append({'path':str(p),'objects':src.objects,'collections':src.collections})
bpy.ops.wm.open_mainfile(filepath=str(R/'out/forest_set.blend'),load_ui=False)
s=bpy.context.scene;s.frame_set(61);out['units']=s.unit_settings.scale_length;out['objects']=[]
for o in s.objects:
 if any(w in o.name.lower() for w in ['stone','log','root','anchor']):
  out['objects'].append(dict(name=o.name,loc=list(o.location),rot=list(o.rotation_euler),scale=list(o.scale),dims=list(o.dimensions),hidden=o.hide_render,verts=len(o.data.vertices) if o.type=='MESH' else 0,materials=[m.name for m in o.data.materials] if hasattr(o.data,'materials') else [],modifiers=[(m.name,m.type) for m in o.modifiers]))
for asset in ['rock_moss_set_01','tree_stump_01','pine_tree_01']:
 p=next((A/'models'/asset).glob('*.blend'))
 with bpy.data.libraries.load(str(p),link=False) as (src,dst):dst.objects=[n for n in src.objects if ('rock' in n or 'stump' in n) and not 'LOD' in n]
 for o in dst.objects:
  if not o or o.type!='MESH':continue
  out.setdefault('scan_geometry',[]).append(dict(name=o.name,verts=len(o.data.vertices),dims=list(o.dimensions),bounds=[[min(v.co[k] for v in o.data.vertices),max(v.co[k] for v in o.data.vertices)] for k in range(3)],modifiers=[(m.name,m.type) for m in o.modifiers],materials=[m.name for m in o.data.materials]))
out['images']=[{'name':im.name,'path':im.filepath,'size':list(im.size),'colorspace':im.colorspace_settings.name} for im in bpy.data.images]
(R/'out/hearth_asset_audit.json').write_text(json.dumps(out,indent=2));print(json.dumps({k:v for k,v in out.items() if k not in ['libraries','images']},indent=2))
