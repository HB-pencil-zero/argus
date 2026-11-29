import bpy,runpy,json,hashlib
import numpy as np
import openvdb
from pathlib import Path
ns=runpy.run_path('make_scene.py');root=ns['ROOT'];cache=ns['CACHE']
bpy.ops.wm.open_mainfile(filepath=str(root/'out/scene.blend'))
s=bpy.context.scene
bpy.app.handlers.frame_change_pre.clear();bpy.app.handlers.frame_change_pre.append(ns['update_physics'])
report={'cache':str(cache),'volumes':[],'samples':s.cycles.samples,'device':s.cycles.device,'denoiser':s.cycles.denoiser,'diagnostic_markers':len([o for o in bpy.data.objects if o.name.startswith('TEMP transport')]),'frames':[]}
for v in bpy.data.volumes:
 report['volumes'].append(dict(path=v.filepath,is_sequence=v.is_sequence,start=v.frame_start,duration=v.frame_duration,mode=v.sequence_mode,velocity_grid=v.velocity_grid,velocity_unit=v.velocity_unit))
for f in [48,80,120,160,180,200,225,240]:
 s.frame_set(f)
 grid=openvdb.read(str(cache/'dust'/f'dust_{f:04d}.vdb'),'density')
 snap=np.load(cache/f'upgraded_{f:04d}.npz');density=np.zeros(tuple(snap['density'].shape),np.float32);grid.copyToArray(density)
 g=bpy.data.objects['Wind-responsive meadow • simulated elastic grass'];verts=np.empty(len(g.data.vertices)*3,np.float32);g.data.vertices.foreach_get('co',verts)
 report['frames'].append(dict(frame=f,vdb_bbox=[list(x) for x in grid.evalActiveVoxelBoundingBox()],vdb_grid_mass_kg=float(density.sum(dtype=np.float64)*.2**3),vdb_sha256=hashlib.sha256(density.tobytes()).hexdigest()[:16],matches_snapshot=bool(np.array_equal(density,snap['density'])),grass_mesh_sha256=hashlib.sha256(verts.tobytes()).hexdigest()[:16]))
assert report['diagnostic_markers']==0
assert all(r['matches_snapshot'] for r in report['frames'])
assert len(set(r['grass_mesh_sha256'] for r in report['frames']))==8
assert all(v['is_sequence'] and v['duration']==240 and v['mode']=='CLIP' for v in report['volumes'])
(root/'out/upgrade_verification.json').write_text(json.dumps(report,indent=2))
print('VERIFIED',len(report['frames']),'VDB frames, changing mesh, no diagnostic markers; no velocity grid exported.')
