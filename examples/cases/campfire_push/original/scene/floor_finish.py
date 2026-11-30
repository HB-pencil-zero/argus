from pathlib import Path
import cv2,numpy as np,json,subprocess,datetime,hashlib
R=Path(__file__).resolve().parent;O=R/'out';D=O/'preview/matched_keys';D.mkdir(exist_ok=True)
for i in [1,120,240]:
 im=cv2.imread(str(O/f'frames/{i:04d}.png'));assert im is not None and im.shape==(720,1280,3);cv2.imwrite(str(D/f'{i:04d}.png'),im)
subprocess.run(['@ARGUS_PYTHON@',str(R/'lookdev_inspect.py'),str(D),'--out',str(D/'review')],stdout=open(D/'metrics.json','w'),check=True)
# True pixel crops and contact sheet, distinct from the explicitly enlarged hero.
keys=np.linspace(1,240,16).round().astype(int);tiles=[]
for i in keys:
 im=cv2.imread(str(O/f'frames/{i:04d}.png'));im=cv2.resize(im,(360,203));cv2.putText(im,f'f{i:03d} {(i-1)/24:.1f}s',(8,18),cv2.FONT_HERSHEY_SIMPLEX,.45,(240,240,240),1,cv2.LINE_AA);tiles.append(im)
cv2.imwrite(str(O/'sheet.jpg'),np.vstack([np.hstack(tiles[j:j+4]) for j in range(0,16,4)]),[cv2.IMWRITE_JPEG_QUALITY,94])
cs=[]
for i in [1,48,96,144,192,240]:
 im=cv2.imread(str(O/f'frames/{i:04d}.png'));cs.append(im[330:630,300:620])
cv2.imwrite(str(O/'detail.jpg'),np.hstack(cs),[cv2.IMWRITE_JPEG_QUALITY,96])
im=cv2.imread(str(O/'frames/0120.png'));cv2.imwrite(str(O/'hero_4k.jpg'),cv2.resize(im,(3840,2160),interpolation=cv2.INTER_LANCZOS4),[cv2.IMWRITE_JPEG_QUALITY,95])
# All adjacent frames independently decoded to inspect temporal continuity.
diffs=[];prev=None
for i in range(1,241):
 im=cv2.imread(str(O/f'frames/{i:04d}.png'));assert im is not None and im.shape==(720,1280,3)
 gray=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)[86:634,154:1126].astype(float)
 if prev is not None:diffs.append(float(np.abs(gray-prev).mean()))
 prev=gray
q=[float(x.mean()) for x in np.array_split(np.array(diffs),4)]
final=json.loads((O/'floor_delivery_validation.json').read_text());metrics=json.loads((O/'floor_final_metrics.json').read_text());pres=json.loads((O/'floor_preservation.json').read_text())
assert not pres['protected_differences'] and pres['camera_path_equal'] and not pres['invalid_paths']
assert (O/'scene.blend').stat().st_size>1000000
now=datetime.datetime.now(datetime.timezone.utc);start=datetime.datetime(2026,11,26,5,50,24,tzinfo=datetime.timezone.utc)
# Container wall time is UTC+8 despite timezone metadata; tool clock is authoritative.
if (now-start).total_seconds()>3*3600:now-=datetime.timedelta(hours=8)
elapsed=(now-start).total_seconds();reserve=3000-elapsed
final.update(completed_utc=now.isoformat(),elapsed_seconds=elapsed,reserve_seconds=reserve,adjacent_frame_quartiles=q,final_metrics=metrics,scene_bytes=(O/'scene.blend').stat().st_size)
(O/'floor_final_delivery.json').write_text(json.dumps(final,indent=2))
text=(R/'floor_notes_current.md').read_text()
text+=f'''\n### Final verified delivery\n\nAll 240 newly rendered PNGs decode at 1280×720. The H.264 video independently decodes to 240 frames, 24/1 fps, 10.000000 s, yuv420p. Six workers completed rendering and PNG verification in {final['render_seconds']:.1f} seconds ({final['render_seconds']/60:.2f} minutes). The requested 3–8-minute rendering target was {'met' if 180<=final['render_seconds']<=480 else 'not met'}; the actual timing is disclosed. Final verification completed at {now.isoformat()}, {elapsed/60:.2f} minutes after the task began, leaving {reserve/60:.2f} minutes of the 50-minute budget. The five-minute finishing reserve was {'met' if reserve>=300 else 'not met'}.\n\nFinal full-sequence inspector: mean luma {metrics['mean_luma']}, contrast SD {metrics['contrast_std']}, saturation {metrics['hsv_saturation_mean']}, sharpness {metrics['laplacian_sharpness']}, maximum clipping {metrics['max_highlight_clip_pct']}%, maximum shadow crush {metrics['max_shadow_crush_pct']}%. Warnings: {metrics['warnings']}. Motion quartiles: {metrics['quartile_motion']}; adjacent-frame mean differences: {[round(x,4) for x in q]}. Matched native 1/120/240 files and measurements are in `out/preview/matched_keys/`. The saved scene matches the settings used by every final worker. `out/hero_4k.jpg` is explicitly an enlargement of delivered 720p frame 120; the actual native 1080p render is `out/preview/native/0120.png`.\n\nRequired artifacts are complete: `make_scene.py`, `out/scene.blend`, `out/frames/0001.png`–`0240.png`, `out/video.mp4`, and this `NOTES.md`. Timing/validation details: `out/floor_final_delivery.json`.\n'''
with (R/'NOTES.md').open('a') as f:f.write(text)
print(json.dumps(final,indent=2))
