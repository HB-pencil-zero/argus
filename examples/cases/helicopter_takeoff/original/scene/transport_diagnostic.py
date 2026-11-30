import bpy, numpy as np, openvdb, sys, json
from pathlib import Path
from mathutils import Vector
root=Path(__file__).resolve().parent
cache=Path('@ARGUS_TMP@/argus_v64_helicopter_r0_g0_g2')
f=int(sys.argv[-1]);bpy.ops.wm.open_mainfile(filepath=str(root/'out/preserved_scene.blend'))
bpy.app.handlers.frame_change_pre.clear()
import runpy
ns=runpy.run_path(str(root/'make_scene.py'));ns['setup_render'](48)
s=bpy.context.scene;s.frame_set(f)
v=bpy.data.objects['Rotor downwash • physically advected VDB dust'];v.data.is_sequence=False
snap=np.load(cache/f'baseline_{f:04d}.npz');p=snap['positions'];raw=snap['raw'];smooth=np.load(cache/f'baseline_smooth_{f:04d}.npy')
folder=root/'out/preview/transport';folder.mkdir(parents=True,exist_ok=True)
for mode,den in [('raw',raw),('smoothed',smooth)]:
 g=openvdb.FloatGrid();g.name='density';g.gridClass=openvdb.GridClass.FOG_VOLUME;g.transform=openvdb.createLinearTransform(voxelSize=.25);g.transform.postTranslate(tuple(float(x) for x in snap['origin']));g.copyFromArray(den)
 path=cache/f'diagnostic_{f}_{mode}.vdb';openvdb.write(str(path),grids=[g]);v.data.filepath=str(path)
 s.render.filepath=str(folder/f'{f:04d}_{mode}.png');bpy.ops.render.render(write_still=True)
v.hide_render=True
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1,radius=.035);template=bpy.context.object;geo=template.data;bpy.data.objects.remove(template,do_unlink=True)
mat=bpy.data.materials.new('Diagnostic amber particles');mat.diffuse_color=(.8,.18,.025,1);geo.materials.append(mat)
for i,xyz in enumerate(p[::max(1,len(p)//2500)]):
 o=bpy.data.objects.new('TEMP transport marker',geo);s.collection.objects.link(o);o.location=xyz
s.render.filepath=str(folder/f'{f:04d}_markers.png');bpy.ops.render.render(write_still=True)
