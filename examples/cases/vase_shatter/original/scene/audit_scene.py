import bpy,json,os
sc=bpy.context.scene
shards=[o for o in sc.objects if o.name.startswith('Porcelain shard')]
sc.frame_set(240)
minz=min((o.matrix_world@v.co).z for o in shards for v in o.data.vertices)
r={'blender':bpy.app.version_string,'render_engine':sc.render.engine,'device':sc.cycles.device,'samples':sc.cycles.samples,'transparent_bounces':sc.cycles.transparent_max_bounces,'shader_glossy_bounces':sc.cycles.glossy_bounces,'volume_bounces':sc.cycles.volume_bounces,'view_transform':sc.view_settings.view_transform,'look':sc.view_settings.look,'frames':[sc.frame_start,sc.frame_end],'fps':sc.render.fps,'resolution':[sc.render.resolution_x,sc.render.resolution_y],'shards':len(shards),'animated_shards':sum(o.animation_data is not None for o in shards),'packed_images':[i.name for i in bpy.data.images if i.packed_file],'final_lowest_ceramic_vertex_m':minz,'physics_source_exists':os.path.exists('out/physics_source.blend')}
json.dump(r,open('out/saved_scene_validation.json','w'),indent=2);print(json.dumps(r,indent=2))
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
validation=json.load(open('out/physics_validation.json'))
coherent={item['cluster'] for item in validation.get('coherent_surviving_sections',[])}
groups={}
for obj in shards:groups.setdefault(int(obj.get('fracture_cluster',-1)),[]).append(obj)
sections=[]
for cluster,objects in groups.items():
 if cluster not in coherent:continue
 points=[world_to_camera_view(sc,sc.camera,obj.matrix_world@Vector(corner)) for obj in objects for corner in obj.bound_box]
 width=(max(p.x for p in points)-min(p.x for p in points))*1280
 height=(max(p.y for p in points)-min(p.y for p in points))*720
 center=(sum(p.x for p in points)/len(points),sum(p.y for p in points)/len(points))
 sections.append({'cluster':cluster,'components':len(objects),'projected_bbox_px':[width,height],'in_frame':0<center[0]<1 and 0<center[1]<1})
r.update(coherent_section_projection=sections,sections_above_30px=sum(max(s['projected_bbox_px'])>=30 and s['in_frame'] for s in sections),max_final_ceramic_height_m=max((o.matrix_world@v.co).z for o in shards for v in o.data.vertices),geometric_cut_face_count=sum(sum(p.material_index==2 for p in o.data.polygons) for o in shards),geometric_relief_peak_m=max(o.get('geometric_cut_relief_m',0) for o in shards),cinema_revision=sc.get('cinema_repair_revision'),quaternion_sign_fixes=sc.get('quaternion_hemisphere_fixes'),physics_resolution_interval=validation.get('resolution_comparison_raw_interval'))
json.dump(r,open('out/saved_scene_validation.json','w'),indent=2);print(json.dumps(r,indent=2))
