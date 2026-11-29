import time,json,subprocess
from pathlib import Path
root=Path(__file__).resolve().parent
batch=root/'out/frames/batch.json'
while not batch.exists():time.sleep(3)
r=json.loads(batch.read_text());assert all(p['exit']==0 for p in r['results']),r
from finalize_delivery import finalize
finalize(64,6)
