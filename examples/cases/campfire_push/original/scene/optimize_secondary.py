import bpy,sys,time,json
sys.path.insert(0,'.')
from make_scene import OUT,gpu
bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'),load_ui=False);s=bpy.context.scene
count=0
for o in s.objects:
 if o.name.startswith(('Deep woodland tree','Distant blue woodland')):
  for key in ['visible_shadow','visible_diffuse','visible_glossy','visible_transmission','visible_volume_scatter']:setattr(o,key,False)
  count+=1
s.cycles.adaptive_threshold=.12;s.cycles.adaptive_min_samples=8
s.cycles.volume_bounces=1;s.cycles.transparent_max_bounces=8
s['secondary_cost_optimization']=f'{count} distant trees remain camera visible, omitted from indirect lighting rays; volume single scattering'
s.frame_set(180);gpu();bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
t=time.monotonic();s.render.filepath=str(OUT/'preview/optimized_secondary.png');bpy.ops.render.render(write_still=True)
(OUT/'logs/secondary_benchmark.json').write_text(json.dumps({'seconds':time.monotonic()-t,'scene':180,'distant_trees':count}))
