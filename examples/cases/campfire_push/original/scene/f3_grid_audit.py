import openvdb as v,numpy as np,json
from pathlib import Path
R=Path(__file__).resolve().parent
report=[]
for i in [1,20,40]:
 path=R/f'out/fire_f3/fire_{i:04d}.vdb'
 if not path.exists():continue
 rec={'output':i}
 for key in ['flame','density']:
  g=v.read(str(path),key);res=g.metadata['file_base_resolution'];a=np.zeros(res,np.float32);g.copyToArray(a)
  inds=np.argwhere(a>(.04 if key=='flame' else .01))
  rec[key]={'max':float(a.max()),'sum':float(a.sum()),'bbox_world':[g.transform.indexToWorld(q.tolist()) for q in [inds.min(0),inds.max(0)]] if len(inds) else None}
 report.append(rec)
print(json.dumps(report,indent=2));(R/'out/f3_audit/grid_metrics.json').write_text(json.dumps(report,indent=2))
