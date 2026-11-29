"""Convert completed simulation files while the final bake continues."""
import bpy,openvdb as v,time,json,sys,hashlib
from pathlib import Path
from mathutils import Vector
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import collision_pipeline as C
bpy.ops.wm.open_mainfile(filepath=str(C.CACHE/'source_rig.blend'),load_ui=False);s=bpy.context.scene;domain=bpy.data.objects['Verified Mantaflow collision domain'];dest=C.CACHE/'playback';dest.mkdir(exist_ok=True);report=[];start=time.monotonic();h=C.SPEC['voxel_m']
for i in range(1,241):
 src=C.CACHE/f'raw/data/fluid_data_{i+60:04d}.vdb';target=dest/f'fire_{i:04d}.vdb'
 while True:
  if src.exists() and time.time()-src.stat().st_mtime>1:
   try:grids=[v.read(str(src),k) for k in ['flame','density']];break
   except Exception:pass
  if time.monotonic()-start>2400:raise TimeoutError(str(src))
  time.sleep(.5)
 s.frame_set(i+60);ev=domain.evaluated_get(bpy.context.evaluated_depsgraph_get());bounds=[ev.matrix_world@Vector(c) for c in ev.bound_box];origin=[min(c[k] for c in bounds)+h*.5 for k in range(3)];res=grids[0].metadata['file_base_resolution']
 for k in range(3):assert abs((max(c[k] for c in bounds)-min(c[k] for c in bounds))/h-res[k])<.05,(i,k,bounds,res)
 for g in grids:g.transform=v.createLinearTransform(matrix=[[h,0,0,0],[0,h,0,0],[0,0,h,0],[*origin,1]])
 temp=dest/f'.fire_{i:04d}.vdb';v.write(str(temp),grids);temp.replace(target)
 report.append({'output':i,'simulation':i+60,'path':str(target),'grids':[g.name for g in grids],'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'active_flame_voxels':grids[0].activeVoxelCount(),'adaptive_world_origin_cell_center':origin,'base_resolution':list(res)})
 (R/'out/collision_dependencies.json').write_text(json.dumps(report,indent=2));print('CONVERTED',i,'origin',origin,'resolution',res,flush=True)
print('STREAM_DONE',time.monotonic()-start,flush=True)
