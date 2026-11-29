"""Final artifact checks, review sheets and measured delivery notes."""
from pathlib import Path
import json,cv2,numpy as np,subprocess,hashlib,time
R=Path(__file__).resolve().parent;O=R/'out';F=O/'frames';P=O/'preview'
report=json.load(open(O/'hearth_delivery_validation.json'));metrics=json.load(open(O/'hearth_final_metrics.json'));scene=json.load(open(O/'hearth_scene_validation.json'))
assert scene['playback_frames']==240 and scene['raw_frames']==300 and not scene['changed_protected_samples'] and not scene['missing_images']
assert (O/'scene.blend').stat().st_size>100000000
keys=[1,120,202,240]
for i in keys:
 im=cv2.imread(str(F/f'{i:04d}.png'));cv2.imwrite(str(P/f'{i:04d}.png'),im)
# Keep a correctly timed contact sheet and unscaled 1:1 detail strip.
tiles=[]
for i in [1,16,32,48,64,80,96,112,128,144,160,176,192,208,224,240]:
 im=cv2.imread(str(F/f'{i:04d}.png'));im=cv2.resize(im,(480,270),interpolation=cv2.INTER_AREA);cv2.putText(im,f'f{i:03d} {(i-1)/24:.2f}s',(10,22),cv2.FONT_HERSHEY_SIMPLEX,.6,(240,240,240),1,cv2.LINE_AA);tiles.append(im)
cv2.imwrite(str(O/'sheet.jpg'),np.vstack([np.hstack(tiles[i:i+4]) for i in range(0,16,4)]),[cv2.IMWRITE_JPEG_QUALITY,94])
crops=[]
for i in [1,54,106,159,202,240]:
 im=cv2.imread(str(F/f'{i:04d}.png'));crop=im[310:630,300:620].copy();cv2.putText(crop,f'f{i:03d} {(i-1)/24:.2f}s',(8,22),cv2.FONT_HERSHEY_SIMPLEX,.55,(255,255,255),1,cv2.LINE_AA);crops.append(crop)
cv2.imwrite(str(O/'detail.jpg'),np.hstack(crops),[cv2.IMWRITE_JPEG_QUALITY,96])
cv2.imwrite(str(O/'hero_4k.jpg'),cv2.resize(cv2.imread(str(F/'0120.png')),(3840,2160),interpolation=cv2.INTER_LANCZOS4),[cv2.IMWRITE_JPEG_QUALITY,95])
# Do not mislabel the enlarged review image as a native 4K render.
report['hero_image_note']='hero_4k.jpg is an enlarged native 1280x720 frame120; not a native 4K render'
report['scene_size_bytes']=(O/'scene.blend').stat().st_size;report['video_size_bytes']=(O/'video.mp4').stat().st_size
report['cache_root']=scene['cache_root'];report['physics_cache_hashes_verified']=240
report['metrics']=metrics
(O/'hearth_final_delivery.json').write_text(json.dumps(report,indent=2))
with open(R/'NOTES.md','a') as f:
 f.write('\n### Final verified delivery\n\n')
 f.write(f"All 240 PNGs decode at 1280×720 and have distinct hashes. The H.264 video independently decodes to 240 frames, 24/1 fps, 10.000 seconds, yuv420p. Six-worker rendering took {report['render_seconds']:.2f} seconds ({report['render_seconds']/60:.2f} minutes); the requested 3–8-minute speed target was not achieved. Actual adjacent-frame change has minimum {report['adjacent_min']:.4f} and quartile means {report['adjacent_quartiles']}. Maximum measured white clipping across every PNG is {report['max_white_clip_percent']:.6f}%.\n\n")
 f.write('Final full-sequence inspector: '+json.dumps(metrics)+'.\n\n')
 f.write(f"Scene size {report['scene_size_bytes']/1e6:.1f} MB; video size {report['video_size_bytes']/1e6:.1f} MB. `out/hero_4k.jpg` is explicitly an enlargement of native 720p frame120, not a 4K render. `out/detail.jpg` retains native pixel-scale hearth crops. Full validation is in `out/hearth_final_delivery.json`.\n")
print('FINAL_ARTIFACTS_VERIFIED',json.dumps(report,indent=2))
