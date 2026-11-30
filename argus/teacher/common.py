"""Shared paths, shot metadata and atomic artifact I/O."""
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from argus import config

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / 'library' / 'data'   # frozen rubric library, labels, substance-check validation
ROOT = config.WORKSPACE                    # env ARGUS_WORKSPACE
ROUNDS = config.ROUNDS                     # $ARGUS_WORKSPACE/rounds
# Labelled rounds (library/data/labels.json) used to validate shot-specific rubric rules. A fresh workspace has none of
# them; point ARGUS_LABELLED_ROUNDS at a rounds/ folder that holds them, otherwise only the frozen shared rules run.
LABELLED = Path(os.environ.get('ARGUS_LABELLED_ROUNDS') or ROUNDS)
ART = config.ARTIFACTS                     # env ARGUS_ARTIFACTS (teacher cache)


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as out:
        json.dump(data, out, indent=1, ensure_ascii=False, allow_nan=False)
    os.replace(out.name, path)


def read_json(path):
    return json.loads(Path(path).read_text())


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def task_brief(folder):
    for file in ('TASK_original.md', 'TASK.md'):
        path = Path(folder) / file
        if path.exists():
            return path.read_text(errors='replace')
    return ''


def frame_files(folder):
    result = []
    for path in (Path(folder) / 'out' / 'frames').glob('*'):
        match = re.fullmatch(r'(?:frame[_-]?)?(\d+)\.(?:png|jpg|jpeg)', path.name, re.I)
        if match:
            result.append((int(match[1]), path))
    result.sort()
    if not result or len({number for number, _ in result}) != len(result):
        raise ValueError(f'{folder}: missing sequence or duplicate frame numbers')
    return result


def blend_file(folder):
    out = Path(folder) / 'out'
    return next((path for path in [out/'scene.blend', *sorted(out.glob('*.blend'))]
                 if path.is_file() and path.stat().st_size > 1024), None)
