import openvdb as v,json,time,sys,hashlib
from pathlib import Path
R=Path(__file__).resolve().parent;dest=R/'out/fire_f3';dest.mkdir(exist_ok=True)
limit=int(sys.argv[sys.argv.index('--')+1]) if '--' in sys.argv else 240
report=[];start=time.monotonic()
for i in range(1,limit+1):
 src=Path('@ARGUS_TMP@/argus_v62_campfire_push_r0_m2')/f'cache_f3/data/fluid_data_{i+60:04d}.vdb';target=dest/f'fire_{i:04d}.vdb'
 while True:
  if src.exists() and time.time()-src.stat().st_mtime>1:
   try:
    grids=[v.read(str(src),key) for key in ['flame','density']];break
   except Exception:pass
  if time.monotonic()-start>1800:raise RuntimeError('Bake timeout')
  time.sleep(.5)
 res=grids[0].metadata['file_base_resolution']
 for g in grids:
  g.transform=v.createLinearTransform(matrix=[[.0225,0,0,0],[0,.0225,0,0],[0,0,.0225,0],[-1.4,-1.4,-.1,1]])
 v.write(str(target),grids)
 report.append({'output':i,'simulation':i+60,'base_resolution':list(res),'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'flame_bbox':grids[0].evalActiveVoxelBoundingBox()})
 (R/'out/f3_cache_validation.json').write_text(json.dumps(report,indent=2))
 if i==1 or i%20==0:print('F3_CONVERTED',i,flush=True)
print('F3_CONVERSION_COMPLETE',time.monotonic()-start,flush=True)
