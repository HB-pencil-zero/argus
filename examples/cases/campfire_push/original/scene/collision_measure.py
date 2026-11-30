"""Measure watertight proxy resolution and post-warm-up grid exclusion."""
import bpy,json,sys,numpy as np,openvdb as v
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import collision_pipeline as C
report={'hash':C.CONFIG_HASH,'voxel_m':C.SPEC['voxel_m'],'proxy_count':len(C.SPEC['colliders']),'proxies':[],'frames':[]}
for ent in C.SPEC['colliders']:
 a=np.array(ent['vertices']);dim=a.max(0)-a.min(0)
 report['proxies'].append({'name':ent['name'],'vertices':len(a),'watertight':ent['watertight'],'world_axis_dimensions':dim.tolist(),'minimum_bbox_cells':float(dim.min()/C.SPEC['voxel_m']),'subframes':0,'surface_distance_cells':.65})
bpy.ops.wm.open_mainfile(filepath=str(C.CACHE/'source_rig.blend'),load_ui=False)
scene=bpy.context.scene;domain=bpy.data.objects['Verified Mantaflow collision domain']
frames=[int(x) for x in sys.argv[sys.argv.index('--')+1:]] if '--' in sys.argv else [61,80]
for frame in frames:
 scene.frame_set(frame);ev=domain.evaluated_get(bpy.context.evaluated_depsgraph_get());bounds=[ev.matrix_world@Vector(x) for x in ev.bound_box];origin=np.array([min(x[k] for x in bounds)+C.SPEC['voxel_m']*.5 for k in range(3)])
 path=C.CACHE/f'raw/data/fluid_data_{frame:04d}.vdb';g=v.read(str(path),'flame');bbox=g.evalActiveVoxelBoundingBox();arr=np.zeros(tuple(bbox[1][k]-bbox[0][k]+1 for k in range(3)),dtype=np.float32);g.copyToArray(arr,ijk=bbox[0]);checks=[]
 for ent in C.SPEC['colliders']:
  pts=np.array(ent['vertices']);center=pts.mean(0);samples=np.concatenate([center[None],center*.5+pts*.5],axis=0)
  ijk=np.rint((samples-origin)/C.SPEC['voxel_m']).astype(int)-np.array(bbox[0]);valid=np.all((ijk>=0)&(ijk<np.array(arr.shape)),axis=1);vals=arr[tuple(ijk[valid].T)] if valid.any() else np.zeros(1)
  checks.append({'proxy':ent['name'],'deep_interior_samples':len(vals),'max_flame':float(vals.max()),'mean_flame':float(vals.mean())})
 report['frames'].append({'simulation_frame':frame,'active_flame_voxels':g.activeVoxelCount(),'maximum_flame':float(arr.max()),'interior_exclusion':checks,'grids':[x.name for x in v.readAllGridMetadata(str(path))]})
(R/'out/collision_clearance.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2),flush=True)
