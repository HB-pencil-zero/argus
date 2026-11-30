"""Fit on real dev shots, seal the library, then score unseen shots and temporal controls."""
import argparse
import concurrent.futures
import math
from pathlib import Path

from argus.teacher.common import ART, DATA, LABELLED as ROUNDS, digest, frame_files, read_json, task_brief, write_json
from argus.library.rubric_runtime import KINDS, evaluate
from argus.teacher.telemetry import analyze, measure, STILL


def truth(record):
    return {'out_of_frame' if kind=='framing' else kind for kind in record['defects']}


def gate(tp,fp,npos):
    return npos>0 and tp>=math.ceil(2*npos/3) and fp<=(0 if npos==1 else 1)


def counts(pairs):
    pairs=list(pairs); tp=sum(actual and detected for actual,detected in pairs); fp=sum(not actual and detected for actual,detected in pairs); fn=sum(actual and not detected for actual,detected in pairs)
    return {'tp':tp,'fp':fp,'fn':fn,'tn':len(pairs)-tp-fp-fn,'precision':tp/(tp+fp) if tp+fp else None,'recall':tp/(tp+fn) if tp+fn else None}


def run_split(names,rules,offline):
    def review(name):
        folder=ROUNDS/name; data=measure(folder)
        results=evaluate(rules,data,ART/name,task_brief(folder),offline=offline)
        if any(v['fired'] is None for v in results.values()):
            raise ValueError(f'Incomplete measurement: {name}')
        return name,results
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        return dict(pool.map(review,names))


def fit(rules,dev,out,offline=False):
    results=run_split(dev,rules,offline); kept=[]; summary={}; panel=[dict(rule) for rule in rules if rule['kind']=='vlm']
    for rule in rules:
        stats=counts((rule['defect_kind'] in truth(record),results[name][rule['id']]['fired']) for name,record in dev.items()); ok=gate(stats['tp'],stats['fp'],stats['tp']+stats['fn']); summary[rule['id']]={**stats,'kept':ok}
        if ok:
            item={**rule,'verification':{'method':'real_dev','dev_counts':stats,'dev_set_hash':digest(sorted(dev))},'scope':'named beverage references' if rule['defect_kind']=='colour' else 'cross-task continuous shots'}
            if rule['kind']=='vlm': item['review_panel']=panel
            kept.append(item)
    library={'version':'6.3','dev_rounds':list(dev),'still_threshold':STILL,'candidate_hash':digest(rules),'rules':kept};write_json(out/'dev_candidates.json',results);write_json(out/'dev_gate.json',summary)
    write_json(out/'frozen_library.json',library);return library


def statistics(split,rows,library):
    return {kind:counts((kind in truth(record),any(rows[name][rule['id']]['fired'] for rule in library['rules'] if rule['defect_kind']==kind)) for name,record in split.items()) for kind in KINDS}


def controls(library,out,offline=False):
    wine='argus_v62_red_wine_pour'; silk='argus_v62_silk_drape'; clean=[wine+'_r0_g0',silk+'_r0_m2',wine+'_r0_g0']; donors=[wine+'_r0_g1',silk+'_r0_m1',wine+'_r0'];summary=[]
    for kind in ('pop','static'):
        for index,(base,donor) in enumerate(zip(clean,donors)):
            folder=out/'controls'/(kind+str(index+1)); original=frame_files(ROUNDS/base);sequence=original.copy(); start=int(len(sequence)*[.30,.50,.70][index]);length=index+1
            spec={'base':base,'type':kind}
            if kind=='pop':
                source=frame_files(ROUNDS/donor); source_start=len(source)-len(source)//4
                assert task_brief(ROUNDS/donor).splitlines()[0]==task_brief(ROUNDS/base).splitlines()[0], 'task mismatch'
                for offset in range(length): sequence[start+offset]=(sequence[start+offset][0],source[source_start+offset][1])
                spec.update(donor=donor,insert_at=sequence[start][0],source_frame=source[source_start][0],length=length)
            else:
                if index==2: sequence=sequence[24:-24]
                half=len(sequence)//2; still=sequence[half-1][1]; sequence=sequence[:half]+[(number,still) for number,_ in sequence[half:]];spec.update(start=sequence[0][0],end=sequence[-1][0],freeze_source=sequence[half-1][0])
            write_json(folder/'manifest.json',dict(spec,frames=[[number,str(path.relative_to(ROUNDS))] for number,path in sequence])); data=analyze(sequence,{'samples':{},'objects':{},'fps':24},folder);write_json(folder/'telemetry.json',data)
            tests=[rule for rule in library['rules'] if rule['defect_kind']==kind];result=evaluate(tests,data,folder,task_brief(ROUNDS/base),offline);summary.append({**spec,'pop_frame':data['pop_frame'],'pop_peak':data['pop_peak'],'still_fraction':data['still_fraction'],'fired':any(v['fired'] for v in result.values()),'results':result})
    write_json(out/'controls.json',summary)


def verify(candidates, out, library_path=None, offline=False, dev_only=False, do_controls=True):
    labels={name:record for name,record in read_json(DATA/'labels.json').items() if isinstance(record,dict)}
    dev={k:v for k,v in labels.items() if v['split']=='dev'}; frozen=fit(candidates,dev,out,offline)
    if library_path: write_json(library_path,frozen)
    if dev_only:return frozen
    held={k:v for k,v in labels.items() if v['split']=='heldout'}; signature=digest(frozen); held_results=run_split(held,candidates,offline);write_json(out/'heldout_candidates.json',held_results)
    rows={**read_json(out/'dev_candidates.json'),**held_results}; stats={split:statistics(subset,rows,frozen) for split,subset in [('dev',dev),('heldout',held)]}
    write_json(out/'scores.json',{'frozen_hash':signature,'stats':stats});
    if do_controls: controls(frozen,out,offline)
    assert digest(read_json(out/'frozen_library.json'))==signature
    return frozen


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--candidates',type=Path,default=ART/'search/all_candidates.json');parser.add_argument('--out',type=Path,default=ART/'final');parser.add_argument('--library',type=Path,default=DATA/'rubric_library.json');parser.add_argument('--offline',action='store_true');parser.add_argument('--dev-only',action='store_true');parser.add_argument('--no-controls',action='store_true'); args=parser.parse_args()
    verify(read_json(args.candidates),args.out,args.library,args.offline,args.dev_only,not args.no_controls)
