import bpy, numpy as np, json, os
ROOT=os.path.dirname(os.path.abspath(__file__))
TMP='@ARGUS_TMP@/argus_v64_vase_shatter_r1_m2'
def read(label):
    im=bpy.data.images.load(TMP+'/'+label+'_0001.exr',check_existing=False)
    values=np.empty(len(im.pixels),np.float32);im.pixels.foreach_get(values)
    result=values.reshape(720,1280,4).copy();bpy.data.images.remove(im);return result
mask=read('isolated_mask')[:,:,0]>.99
for unused in range(8):
    inner=mask.copy();inner[1:-1,1:-1]=mask[1:-1,1:-1]&mask[:-2,1:-1]&mask[2:,1:-1]&mask[1:-1,:-2]&mask[1:-1,2:];mask=inner
isolated=read('isolated_direct')[:,:,:3]
on=read('on_direct')[:,:,:3];off=read('off_direct')[:,:,:3]
report=json.load(open(ROOT+'/out/gallery_light_linking.json'))
report.update(hero_interior_mask_erosion_pixels=8,hero_interior_pixels=int(mask.sum()),hero_interior_isolated_new_lights_direct_max_linear=float(isolated[mask].max()),hero_interior_isolated_new_lights_direct_mean_linear=float(isolated[mask].mean()),hero_interior_isolated_new_lights_nonzero_pixels=int(np.count_nonzero(isolated[mask].max(1)>1e-7)),hero_interior_on_off_signed_mean_relative_difference=float((on[mask]-off[mask]).mean()/off[mask].mean()))
json.dump(report,open(ROOT+'/out/gallery_light_linking.json','w'),indent=2)
print('DIRECT INTERIOR', {k:v for k,v in report.items() if 'interior' in k},flush=True)
