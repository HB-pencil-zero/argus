import json, hashlib
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parent
CACHE=Path('@ARGUS_TMP@/argus_v64_helicopter_r0_g0_g2')
p=json.loads((ROOT/'out/physics_audit.json').read_text());rows=p['records']
summary={k:v for k,v in p.items() if k!='records'}
summary['max_transfer_relative_error']=max(abs(r['grid_kg']-r['airborne_kg'])/max(r['airborne_kg'],1e-12) for r in rows)
summary['max_total_mass_error_kg']=max(abs(p['initial_reservoir_kg']-r['reservoir_kg']-r['airborne_kg']-r['settled_kg']-r['escaped_kg']) for r in rows)
summary['distinct_density_checksums']=len(set(r['checksum'] for r in rows))
summary['peak_airborne']=max(rows,key=lambda r:r['airborne_kg'])['airborne_kg']
summary['peak_frame']=max(rows,key=lambda r:r['airborne_kg'])['frame']
summary['final_airborne']=rows[-1]['airborne_kg']
summary['decline_from_peak_pct']=100*(1-summary['final_airborne']/summary['peak_airborne'])
summary['final_emission_kg_per_frame']=rows[-1]['emission_kg']
summary['mass_records']=[{k:r[k] for k in ('frame','airborne_kg','grid_kg','emission_kg','settled_kg','escaped_kg','z_quantiles_m','debris_above_20cm')} for r in rows if r['frame'] in (48,80,120,160,180,200,225,240)]
summary['radial_profiles']=[]
for r in rows:
 if r['frame'] in (48,80,120,160,180,200,225,240):
  hist=np.array(r['radial_mass_kg']);centers=np.arange(.25,40,.5);cdf=np.cumsum(hist)
  summary['radial_profiles'].append(dict(frame=r['frame'],peak_radius_m=float(centers[hist.argmax()]),r90_m=float(np.interp(.9*cdf[-1],cdf,centers)),mass_per_half_meter_kg=hist.tolist()))
grass=np.load(CACHE/'grass_bend.npy',mmap_mode='r');leaves=np.load(CACHE/'debris.npy',mmap_mode='r');local=np.load(CACHE/'debris_local.npy').reshape(-1,4,3)
summary['grass_frame_checksums']={str(f):hashlib.sha256(grass[f-1].tobytes()).hexdigest()[:16] for f in (48,80,120,160,200,225,240)}
summary['leaf_local_extent_m']={'min':local.min((0,1)).tolist(),'max':local.max((0,1)).tolist()}
summary['cache_files']={'vdb':len(list((CACHE/'dust').glob('*.vdb'))),'grass_shape':list(grass.shape),'debris_shape':list(leaves.shape)}
summary['stability_pass']=all(p['timestep']<=v for v in p['dt_limits'].values())
summary['emission_note']='Finite reservoirs; emission becomes small but does not reach exactly zero by frame 240. No global opacity fade or lifetime sink.'
(ROOT/'out/upgrade_measurements.json').write_text(json.dumps(summary,indent=2))
print({k:v for k,v in summary.items() if k not in ('mass_records','radial_profiles')})
