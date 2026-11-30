import bpy,json,numpy as np,hashlib
from pathlib import Path
r=Path(__file__).resolve().parent
s=bpy.context.scene;ob=bpy.data.objects['Wind-responsive meadow • simulated elastic grass'];h={}
for f in [1,80,160,220,240]:
 s.frame_set(f);a=np.empty(len(ob.data.vertices)*3,np.float32);ob.data.vertices.foreach_get('co',a);h[str(f)]=hashlib.sha256(a.tobytes()).hexdigest()[:16]
report={'registered_handlers':len(bpy.app.handlers.frame_change_pre),'geometry_checksums':h,'unique':len(set(h.values())),'volume_paths':[v.filepath for v in bpy.data.volumes],'physics_properties':[o['physics_cache'] for o in bpy.data.objects if 'physics_cache' in o]}
(r/'out/f2_loader_check.json').write_text(json.dumps(report,indent=2));assert report['unique']==5
