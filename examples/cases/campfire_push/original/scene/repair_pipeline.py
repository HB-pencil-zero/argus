from pathlib import Path
p=Path('make_scene.py')
s=p.read_text().replace('import bpy, math, random, os, sys, json, argparse','import bpy, math, random, os, sys, json, argparse, time')
a=s.index('def gpu():');b=s.index('\ndef simulation():',a)
s=s[:a]+'''def gpu():
 prefs=bpy.context.preferences.addons['cycles'].preferences
 prefs.compute_device_type='OPTIX';prefs.get_devices()
 opts=[d for d in prefs.devices if d.type=='OPTIX']
 assert opts, 'No visible OPTIX device available'
 # CUDA_VISIBLE_DEVICES already filters/remaps the enumerated device list.
 chosen=opts[0]
 for d in prefs.devices:d.use=(d==chosen)
 bpy.context.scene.cycles.device='GPU'
 print('GPU DEVICES',[(d.name,d.id,d.type,d.use) for d in prefs.devices],flush=True)
''' +s[b:]
a=s.index('def render(start,end,preview=False):')
s=s[:a]+'''def repair():
 """Surgical delivery repair of the supplied art-directed scene and baked simulation."""
 bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'),load_ui=False)
 s=bpy.context.scene
 # All caches are local. Never follow stale paths into the parent attempt.
 for o in s.objects:
  if o.type=='VOLUME':
   o.data.filepath=str(OUT/'fire_stable/fire_0001.vdb')
   o.data.frame_start=61;o.data.frame_offset=0;o.data.frame_duration=240
  for m in o.modifiers:
   if m.type=='FLUID' and m.fluid_type=='DOMAIN':
    m.domain_settings.cache_directory=str(OUT/'cache_stable')
    m.domain_settings.cache_frame_offset=0
    o.hide_render=True;o.hide_viewport=True
 # Shift each action exactly once: dolly, practical flicker, embers, grass and fog.
 if not s.get('delivery_time_mapping'):
  for action in bpy.data.actions:
   for fc in action.fcurves:
    for kp in fc.keyframe_points:
     kp.co.x+=60;kp.handle_left.x+=60;kp.handle_right.x+=60
    fc.update()
 # Embed the actual source-bearing simulation rig for inspection and rebaking.
 for o in list(s.objects):
  if any(m.type=='FLUID' for m in o.modifiers):bpy.data.objects.remove(o,do_unlink=True)
 with bpy.data.libraries.load(str(OUT/'simulation_stable.blend'),link=False) as (src,dst):dst.objects=src.objects
 coll=bpy.data.collections.new('INSPECTABLE Mantaflow source rig - rendered through VDB');s.collection.children.link(coll)
 for o in dst.objects:
  if not o:continue
  coll.objects.link(o);o.hide_render=True;o.hide_viewport=True
  for m in o.modifiers:
   if m.type=='FLUID' and m.fluid_type=='DOMAIN':
    m.domain_settings.cache_directory=str(OUT/'cache_stable');m.domain_settings.cache_frame_offset=0
 coll.hide_render=True;coll.hide_viewport=True
 s.frame_start=61;s.frame_end=300;s.render.fps=24;s.render.fps_base=1
 s.render.resolution_x=1280;s.render.resolution_y=720;s.render.resolution_percentage=100
 s.cycles.samples=64;s.cycles.use_denoising=True;s.cycles.denoiser='OPTIX'
 s.view_settings.view_transform='AgX';s.view_settings.look='AgX - Medium High Contrast'
 s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB'
 s['delivery_time_mapping']='output i=1..240 -> scene i+60; VDB start=61, offset=0'
 s['simulation']='Mantaflow stable gas/fire+smoke 128 resolution; 300 baked frames; source rig embedded; 60-frame preroll; cache_stable and fire_stable local'
 s['temporary_directory']=str(ROOT/'tmp')
 s.frame_set(61);gpu();bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))


def png_valid(path):
 if not path.exists():return False
 try:
  im=bpy.data.images.load(str(path),check_existing=False)
  ok=tuple(im.size)==(1280,720) and len(im.pixels)==1280*720*4
  bpy.data.images.remove(im);return ok
 except Exception:return False


def render(start,end,preview=False):
 bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'),load_ui=False);gpu();s=bpy.context.scene
 frames=[1,80,120,160,240] if preview else range(start,end+1)
 begun=time.monotonic();progress=[]
 for i in frames:
  path=OUT/('preview' if preview else 'frames')/f'{i:04d}.png'
  if not preview and png_valid(path):continue
  s.frame_set(i+60);s.render.filepath=str(path)
  t=time.monotonic();bpy.ops.render.render(write_still=True)
  assert png_valid(path),f'Invalid rendered PNG: {path}'
  row=dict(output=i,scene=i+60,seconds=round(time.monotonic()-t,3),elapsed=round(time.monotonic()-begun,3))
  progress.append(row);print('FRAME_COMPLETE',json.dumps(row),flush=True)
  (OUT/'logs'/f'progress_{start}_{end}_{"preview" if preview else "full"}.json').write_text(json.dumps(progress,indent=2))


if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--stage',default='repair');ap.add_argument('--start',type=int,default=1);ap.add_argument('--end',type=int,default=240);ap.add_argument('--iteration',type=int,default=0)
 args=ap.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
 if args.stage=='sim':simulation()
 elif args.stage=='build':build(args.iteration)
 elif args.stage=='repair':repair()
 elif args.stage=='preview':render(1,240,True)
 elif args.stage=='render':render(args.start,args.end)
'''
p.write_text(s)
