import bpy,sys,json,math,itertools
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
import openvdb
R=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'));s=bpy.context.scene
rows=[]
for i in [1,60,120,180,240]:
 s.frame_set(i+60);bpy.context.view_layer.update()
 g=openvdb.read(str(R/f'out/fire_refined/fire_{i:04d}.vdb'),'flame');bounds=g.evalActiveVoxelBoundingBox()
 xyz=[g.transform.indexToWorld(v) for v in itertools.product(*zip(*bounds))]
 pp=[world_to_camera_view(s,s.camera,Vector(p)) for p in xyz]
 rows.append(dict(frame=i,flame_world_bounds=[list(g.transform.indexToWorld(b)) for b in bounds],flame_screen_bounds=[min(p.x for p in pp),min(p.y for p in pp),max(p.x for p in pp),max(p.y for p in pp)],active_voxels=g.activeVoxelCount()))
report={'burning_region_projections':rows,'permitted_image_paths':[], 'volumes':[]}
for im in bpy.data.images:
 if im.source=='FILE':
  p=Path(bpy.path.abspath(im.filepath)).resolve();assert str(p).startswith((str(R),'@ARGUS_ASSETS@/sky/')),p
  assert p.exists(),p;report['permitted_image_paths'].append(str(p))
for v in bpy.data.volumes:
 p=Path(bpy.path.abspath(v.filepath)).resolve();assert str(p).startswith(str(R)),p;report['volumes'].append(str(p))
report['samples']=s.cycles.samples;report['adaptive_threshold']=s.cycles.adaptive_threshold;report['volume_bounces']=s.cycles.volume_bounces
(R/'out/composition_final_validation.json').write_text(json.dumps(report,indent=2));print(json.dumps(rows,indent=2))
