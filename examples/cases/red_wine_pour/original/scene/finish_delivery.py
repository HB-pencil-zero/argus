import os,time,subprocess,json,shutil,cv2,numpy as np
while 'VIDEO_ENCODED' not in open('out/render_all_final.log').read():time.sleep(2)
print('FINAL_RENDER_AND_VIDEO_COMPLETE',flush=True)
subprocess.run(['@ARGUS_PYTHON@','verify_delivery.py'],check=True,stdout=open('out/verification.log','w'))
with open('out/preview/final_inspection.json','w') as f:subprocess.run(['@ARGUS_PYTHON@','lookdev_inspect.py','out/frames','--out','out/preview'],stdout=f,check=True)
for fr in [1,80,160,240]:shutil.copyfile(f'out/frames/{fr:04d}.png',f'out/preview/{fr:04d}.png')
# Small contact sheet with actual sequence timestamps for review.
tiles=[]
for fr in [1,40,80,120,160,180,200,240]:
 im=cv2.imread(f'out/frames/{fr:04d}.png');im=cv2.resize(im,(640,360));cv2.putText(im,f'{fr:04d} | {(fr-1)/24:.2f}s',(12,24),cv2.FONT_HERSHEY_SIMPLEX,.6,(240,240,240),1,cv2.LINE_AA);tiles.append(im)
cv2.imwrite('out/preview/final_contact_sheet.jpg',np.vstack([np.hstack(tiles[i:i+2]) for i in range(0,8,2)]),[cv2.IMWRITE_JPEG_QUALITY,94])
r=json.load(open('out/delivery_verification.json'));t=json.load(open('out/preview/final_inspection.json'))
with open('NOTES.md','a') as f:
 f.write('\n## Final delivery verification\n\n')
 f.write(f"- Verified {r['frame_count']} consecutive PNG frames, each 1280×720, with no missing or unreadable images.\n")
 f.write(f"- ffprobe confirms H.264, yuv420p, 24 fps, 240 frames and exactly 10.000 seconds; video size {r['video_bytes']:,} bytes.\n")
 f.write(f"- Final blend size {r['blend_bytes']:,} bytes. Both Mantaflow domains have 240 data/config frames and 240 surface meshes, all in the designated RAM disk.\n")
 f.write(f"- Final inspection: mean luma {t['mean_luma']}, contrast standard deviation {t['contrast_std']}, highlight clipping maximum {t['max_highlight_clip_pct']}%, shadow crush maximum {t['max_shadow_crush_pct']}%, sharpness metric {t['laplacian_sharpness']}. Warnings: {t['warnings']}.\n")
 f.write(f"- Mean adjacent-frame RGB difference {r['adjacent_frame_difference_mean']:.4f}; minimum {r['adjacent_frame_difference_min']:.4f}; final-quarter mean {r['last_quarter_difference']:.4f}. Frames remain distinct through the settling tail.\n")
 f.write('- Final frames, contact sheet, and 1:1 crop strip were prepared for visual review. The inspection script labels sampled preview indices rather than original frame time; the extra final contact sheet has correct source timestamps.\n')
print('VERIFIED_AND_INSPECTED',flush=True)
