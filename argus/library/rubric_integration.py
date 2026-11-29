"""Adapter to the existing cinema loop. Only real-dev verified rules reach gates."""
from pathlib import Path

from argus.teacher.common import ART, DATA, ROUNDS, digest, read_json, task_brief, write_json
from argus.library.rubric_runtime import EXPR, evaluate
from argus.teacher.telemetry import measure


def runtime_rules(rules):
    """Severity proposed by search is not authority to veto a shot."""
    from argus.library.verify_rubrics import gate
    effective = []
    for rule in rules:
        verification = rule.get('verification', {})
        counts = verification.get('dev_counts', {})
        expr = EXPR.fullmatch(rule.get('expr', '')) if rule['kind'] == 'metric' else None
        eligible = (rule['severity'] == 'veto' and rule['defect_kind'] == 'pop' and expr and
                    expr[1] == 'pop_peak' and verification.get('method') == 'real_dev' and
                    all(key in counts for key in ('tp', 'fp', 'fn')) and
                    gate(counts['tp'], counts['fp'], counts['tp'] + counts['fn']))
        effective.append({**rule, 'severity': 'veto' if eligible else 'advisory'})
    return effective


def gate_counts(results):
    checks = [result for result in results.values() if result['severity'] == 'veto']
    return sum(result['passed'] for result in checks), len(checks)


def task_library(task, experiment, log):
    from argus.search.rubric_search import generate
    from argus.library.verify_rubrics import verify
    shared=read_json(DATA/'rubric_library.json'); directory=Path(experiment)/'library'/'rubrics_v63'/digest(task)[:16]; directory.mkdir(parents=True,exist_ok=True)
    cache=directory/'verified.json'
    if cache.exists() and read_json(cache)['shared_hash']==digest(shared):
        return runtime_rules(read_json(cache)['rules'])
    log('Searching for shot-specific reviewer criteria; only real-dev-verified candidates may supplement the shared library.')
    try:
        proposals=generate(directory,task)
        extra=verify(proposals,directory/'verification',dev_only=True)['rules']
    except (OSError,ValueError,KeyError,RuntimeError) as exc:
        write_json(directory/'search_error.json',{'error':str(exc),'fallback':'shared real-dev library'})
        log(f'Shot-specific candidates unavailable ({exc}); retaining the verified shared library only '
            '(validation needs the labelled rounds: set ARGUS_LABELLED_ROUNDS).')
        return runtime_rules(shared['rules'])
    rules=list(shared['rules']); ids={r['id'] for r in rules}
    for rule in extra:
        if rule['id'] not in ids:
            rules.append(rule); ids.add(rule['id'])
    rules=runtime_rules(rules)
    write_json(cache,{'rules':rules,'shared_hash':digest(shared)});return rules


def review_round(rules,folder,task='',offline=False):
    folder=Path(folder); brief=task_brief(folder) or task
    rules=runtime_rules(rules)
    try:
        data=measure(folder); return evaluate(rules,data,ART/folder.name,brief,offline)
    except (FileNotFoundError,ValueError,OSError,RuntimeError,KeyError) as exc:
        if offline: raise
        return {rule['id']:{'fired':None,'passed':False,'severity':rule['severity'],'defect_kind':rule['defect_kind'],
                            'reason':'Unscored: '+str(exc),'evidence':[]} for rule in rules}


def veto_regressions(base,candidate):
    return [key for key,result in candidate.items() if result['severity']=='veto' and
            (result['fired'] is None or result['fired'])]  # Claude 11-27: a pop is never deliverable, even if the base also pops


def failure_images(results):
    return list(dict.fromkeys(path for result in results.values() if result['fired'] for path in result['evidence']))


def public_checks(results):
    return {key:{**row,'evidence':[Path(path).name for path in row['evidence']]} for key,row in results.items()}


def single_report(name,offline=False):
    folder=ROUNDS/name; data=measure(folder); library=read_json(DATA/'rubric_library.json');results=evaluate(runtime_rules(library['rules']),data,ART/folder.name,task_brief(folder),offline)
    return {'round':folder.name,'library_hash':digest(library),'metrics':{key:data[key] for key in ('frame_count','fps','pop_peak','pop_frame','still_fraction','longest_still_s','action_end_s','camera_status','missing_intervals')},
            'failed':[key for key,row in results.items() if row['severity']=='veto' and not row['passed']],
            'advisories':[key for key,row in results.items() if row['severity']=='advisory' and not row['passed']], 'rules':results}
