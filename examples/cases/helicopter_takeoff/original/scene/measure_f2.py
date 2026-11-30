import bpy,runpy,numpy as np,json
from pathlib import Path
from mathutils import Vector
root=Path(__file__).resolve().parent
ns=runpy.run_path(str(root/'make_scene.py'))
bpy.ops.wm.open_mainfile(filepath=str(root/'out/scene.blend'));bpy.app.handlers.frame_change_pre.clear();s=bpy.context.scene;s.frame_set(160)
obs=[o for o in bpy.data.objects if o.get('assembly')=='F2']
cam=s.camera;deps=bpy.context.evaluated_depsgraph_get();proj=np.array(cam.calc_matrix_camera(deps,x=1280,y=720))@np.array(cam.matrix_world.inverted())
def project(level):
 pts=[];bounds=[]
 for o in obs:
  sub=next(m for m in o.modifiers if m.type=='SUBSURF');sub.levels=level;sub.render_levels=level
 bpy.context.view_layer.update()
 for o in obs:
  ev=o.evaluated_get(bpy.context.evaluated_depsgraph_get());me=ev.to_mesh();a=np.empty(len(me.vertices)*3,np.float64);me.vertices.foreach_get('co',a);a=a.reshape(-1,3);bounds.append(a)
  a=np.column_stack((a,np.ones(len(a))));q=a@(proj@np.array(o.matrix_world)).T;q=q[:,:2]/q[:,3,None];q=(q+1)*np.array([640,360]);pts.append(q);ev.to_mesh_clear()
 return np.concatenate(pts),np.concatenate(bounds)
curves=[]
for lev in [1,2,3]:
 p,b=project(lev);ix=np.floor(p[:,0]).astype(int);bins={}
 for i in range(max(0,ix.min()),min(1280,ix.max()+1)):
  y=p[ix==i,1]
  if len(y):bins[i]=(float(y.min()),float(y.max()))
 curves.append(bins)
 if lev==2:bounds=[b.min(0).tolist(),b.max(0).tolist()]
keys=set(curves[1])&set(curves[2]);d=np.array([np.subtract(curves[1][k],curves[2][k]) for k in keys]);delta=np.abs(d)
# No scene changes are saved. This is a projected sampled-envelope convergence diagnostic.
r=dict(shell_bounds_local_m=bounds,shell_dimensions_m=(np.array(bounds[1])-bounds[0]).tolist(),subdivision_2_to_3_sampled_envelope_px=dict(mean=float(delta.mean()),p95=float(np.quantile(delta,.95)),max=float(delta.max())),method='Project evaluated shell/pane vertices; min/max y per one-pixel x bin, frame160; sampled envelope, not an exact raster silhouette Hausdorff distance.')
(root/'out/f2_geometry_measurements.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2))
