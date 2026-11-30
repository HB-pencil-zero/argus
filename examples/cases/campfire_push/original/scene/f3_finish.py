import os,subprocess,time,json,cv2,numpy as np
from pathlib import Path
R=Path(__file__).resolve().parent;O=R/'out';started=time.time();env=os.environ.copy();env['TMPDIR']=str(R/'tmp')
while True:
 ps=list((O/'frames').glob('[0-9][0-9][0-9][0-9].png'))
 if len(ps)==240 and (O/'delivery_validation.json').stat().st_mtime>started:break
 time.sleep(5)
time.sleep(5)
subprocess.run(['@ARGUS_BLENDER@','-b','-t','3','-P',str(R/'f3_native_final.py')],env=env,check=True)
subprocess.run(['ffmpeg','-y','-framerate','24','-i',str(O/'frames/%04d.png'),'-frames:v','240','-c:v','libx264','-preset','medium','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(O/'video.mp4')],check=True)
subprocess.run(['@ARGUS_PYTHON@',str(R/'verify_delivery.py')],check=True)
for label,frames in [('opening',range(1,13)),('middle',range(120,132))]:
 d=O/'preview'/label;d.mkdir(exist_ok=True)
 for i in frames:
  im=cv2.imread(str(O/f'frames/{i:04d}.png'));cv2.imwrite(str(d/f'{i:04d}.png'),im)
 report=subprocess.check_output(['@ARGUS_PYTHON@',str(R/'lookdev_inspect.py'),str(d),'--out',str(d)],text=True)
 (O/'preview'/f'{label}_metrics.json').write_text(report)
 crop=[cv2.imread(str(O/f'frames/{i:04d}.png'))[220:490,350:700] for i in frames]
 cv2.imwrite(str(O/'preview'/f'{label}_12frame_crops.jpg'),np.vstack([np.hstack(crop[:6]),np.hstack(crop[6:])]))
base=json.loads((O/'f3_audit/baseline_metrics.json').read_text());final=json.loads((O/'final_visual_metrics.json').read_text());delivery=json.loads((O/'delivery_validation.json').read_text())
keys=['mean_luma','contrast_std','laplacian_sharpness','max_highlight_clip_pct','max_shadow_crush_pct','quartile_motion']
report={'baseline':{k:base[k] for k in keys},'final':{k:final[k] for k in keys},'warnings':final['warnings'],'delivery':delivery}
(O/'f3_measured_delta.json').write_text(json.dumps(report,indent=2))
notes='\n### F3 final delivery measurements\n\n'
notes+='All 240 numbered PNGs decode at 1280×720. The libx264/yuv420p video independently decodes to 240 frames at 24 fps and 10 seconds. `out/hero_1080.png` is a native 1920×1080 render; `out/hero_4k.jpg` is explicitly a Lanczos enlargement. Final scene and all playback/cache paths pass the local-path audit.\n\n'
notes+=f"The successful resumed four-worker render/encode stage took {delivery['render_wall_seconds']:.1f} s; this excludes failed launches and earlier rendered frames. It must not be read as total round wall time.\n\n"
notes+='Same-inspector full-sequence comparison:\n\n'
for k in keys:notes+=f'- {k}: {base[k]} → {final[k]}\n'
notes+=f"\nFinal warnings: {final['warnings']}. Consecutive output windows 1–12 and 120–131 were inspected with the provided tool; native crops are saved in `out/preview/`.\n"
with (R/'NOTES.md').open('a') as f:f.write(notes)
print('F3_FINISH_COMPLETE',json.dumps(report),flush=True)
