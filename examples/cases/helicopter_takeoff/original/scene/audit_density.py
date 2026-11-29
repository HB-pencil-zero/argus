"""Inspect existing simulation density without rebaking or changing it."""
import bpy, openvdb, numpy as np, json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
CACHE=Path('@ARGUS_TMP@/argus_v64_helicopter_r0_g0')
out=ROOT/'out/preview/density_validation'
out.mkdir(exist_ok=True)
report={}
for f in [1,96,160,224]:
    grid=openvdb.read(str(CACHE/'dust'/f'dust_{f:04d}.vdb'),'density')
    data=np.zeros((184,168,40),np.float32)
    grid.copyToArray(data)
    origin=np.array(grid.transform.indexToWorld((0,0,0)))
    x=np.arange(184)*.25+origin[0]; y=np.arange(168)*.25+origin[1]
    r=np.sqrt(x[:,None]**2+y[None,:]**2)
    column=data.sum(axis=2)*.25
    weights=column.ravel(); idx=np.argsort(r.ravel()); cumulative=np.cumsum(weights[idx])
    quantiles=[]
    if cumulative[-1]>0:
        quantiles=[float(r.ravel()[idx[np.searchsorted(cumulative,q*cumulative[-1])]]) for q in [.1,.5,.9]]
    report[str(f)]=dict(active_voxels=int(np.count_nonzero(data)),density_max=float(data.max()),
        integrated_density=float(data.sum()*.25**3),radial_mass_quantiles_m=quantiles,
        source=str(CACHE/'dust'/f'dust_{f:04d}.vdb'))
    # Fixed normalization across all frames, top-down optical-density projection.
    val=1-np.exp(-column.T*2)
    pixels=np.ones((168,184,4),np.float32)
    pixels[:,:,:3]=val[:,:,None]*np.array([1,.65,.25])[None,None,:]
    im=bpy.data.images.new(f'Raw density {f}',width=184,height=168,float_buffer=True)
    im.pixels.foreach_set(pixels.ravel())
    im.filepath_raw=str(out/f'{f:04d}.png');im.file_format='PNG';im.save()
(ROOT/'out/density_audit.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
