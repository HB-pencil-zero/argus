from pathlib import Path
import subprocess,time,json
R=Path(__file__).resolve().parent;O=R/'out'
while not (O/'delivery_validation.json').exists():time.sleep(10)
subprocess.run(['@ARGUS_PYTHON@',str(R/'verify_delivery.py')],check=True)
v=json.loads((O/'delivery_validation.json').read_text());m=json.loads((O/'final_visual_metrics.json').read_text());a=v['streams'][0]
text=f'''\n## Final measured results\n\n- Delivered exactly 240 numbered, decoded PNGs at 1280×720. Independently decoded all {m['decoded_video_frames']} video frames.\n- ffprobe: {a['width']}×{a['height']}, {a['r_frame_rate']} fps, {a['nb_read_frames']} decoded frames, {a['duration']} seconds, {a['pix_fmt']}. Codec: H.264/libx264.\n- Four-worker rendering wall time: {v['render_wall_seconds']:.2f} seconds ({v['render_wall_seconds']/60:.2f} minutes), excluding look development and encoding. The requested 3–8 minute target was not met.\n- Final lookdev telemetry: mean luma {m['mean_luma']}, contrast standard deviation {m['contrast_std']}, Laplacian sharpness {m['laplacian_sharpness']}, maximum highlight clipping {m['max_highlight_clip_pct']}%, maximum shadow crush {m['max_shadow_crush_pct']}%.\n- Motion by shot quartile: {m['quartile_motion']}; adjacent-frame motion quartiles: {m['adjacent_frame_motion_quartiles']}.\n- Automated visual warnings: {m['warnings']}. Measurements describe the actual delivered frames rather than configured values.\n- Final review artifacts: out/hero_4k.jpg, out/sheet.jpg, out/detail.jpg and out/preview/lookdev_4k_grid.jpg, out/preview/lookdev_crop_1to1.jpg.\n'''
with (R/'NOTES.md').open('a') as f:f.write(text)
(O/'postprocess_complete.json').write_text(json.dumps({'complete':True,'frames':240,'video_seconds':float(a['duration'])},indent=2))
print('POSTPROCESS COMPLETE',flush=True)
