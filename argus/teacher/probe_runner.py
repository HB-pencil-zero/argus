import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from argus import config as argus_config
from argus.teacher.common import ART, DATA, HERE, ROUNDS, blend_file, digest, frame_files, read_json, task_brief, write_json


def probe(folder, numbers, brief, out):
    blend = blend_file(folder)
    if blend is None:
        return {'error':'no delivery blend', 'samples':{}, 'objects':{}}
    key = digest([str(blend.resolve()),blend.stat().st_mtime_ns, numbers,brief,(HERE/'camera_probe.py').read_text()])
    dest = out/'camera.json'
    if dest.exists():
        cached = read_json(dest)
        if cached.get('signature') == key:
            return cached
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as scratch:
        temp = Path(scratch).resolve()
        config = temp/'config.json'
        write_json(config, {'frames': sorted(set(numbers[::4] + numbers[-1:])), 'brief':brief, 'output':str(temp/'result.json')})
        blender = argus_config.BLENDER  # env ARGUS_BLENDER (or BLENDER)
        with (out/'probe.log').open('w') as log:
            try:
                subprocess.run([blender,'-b','-noaudio','-t','2','--disable-autoexec',str(blend.resolve()),'--python-exit-code','1','-P',str(HERE/'camera_probe.py'),'--',str(config)],
                               env=dict(os.environ,CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='1'),cwd=temp,stdout=log,stderr=subprocess.STDOUT,timeout=900,check=True)
                data = read_json(temp/'result.json')
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                return {'error':str(exc),'samples':{},'objects':{}}
    data.update(signature=key,blend=blend.name)
    write_json(dest,data)
    return data


def one(name):
    folder = ROUNDS/name
    result = probe(folder,[number for number,_ in frame_files(folder)],task_brief(folder),ART/name)
    print(name,result.get('error', f"{len(result['samples'])} samples"),flush=True)


if __name__ == '__main__':
    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(one,[name for name in read_json(DATA/'labels.json') if not name.startswith('_')]))
