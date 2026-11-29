import bpy,runpy,sys,os
from pathlib import Path
root=Path(__file__).resolve().parent
api=runpy.run_path(str(root/'make_scene.py'))
api['gpu']()
s=bpy.context.scene
s.cycles.samples=48
s.render.use_persistent_data=True
bpy.data.objects['Rotor downwash simulated dust'].data.filepath=str(api['CACHE']/'dust/dust_0001.vdb')
trees=[o for o in bpy.data.objects if 'woodland' in o.name.lower() or 'tree' in o.name.lower() or o.name.startswith('Botanical')]
original={o.name:list(o.data.materials) for o in trees if hasattr(o.data,'materials')}
black=bpy.data.materials.new('Temporary opaque crown silhouette')
black.use_nodes=True
p=black.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(0.002,0.002,0.002,1);p.inputs['Roughness'].default_value=1
sun=bpy.data.objects['7 degree amber sun'];sun_original=sun.hide_render
folder=root/'out/preview'/os.environ.get('ARGUS_DIAGNOSTIC_TAG','baseline');folder.mkdir(parents=True,exist_ok=True)
for f in [1,240]:
    s.frame_set(f)
    for mode in ['beauty','silhouette','sun_disabled']:
        for o in trees:
            if o.name in original:
                for i,m in enumerate(original[o.name]):o.data.materials[i]=black if mode=='silhouette' else m
        sun.hide_render=mode=='sun_disabled'
        s.render.filepath=str(folder/f'{f:04d}_{mode}.png')
        bpy.ops.render.render(write_still=True)
for o in trees:
    if o.name in original:
        for i,m in enumerate(original[o.name]):o.data.materials[i]=m
sun.hide_render=sun_original
print('DIAGNOSTIC MATERIALS AND LIGHT RESTORED')
