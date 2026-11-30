from pathlib import Path
import subprocess,time
R=Path(__file__).resolve().parent
while not ((R/'out/hearth_delivery_validation.json').exists() and (R/'out/hearth_final_metrics.json').exists()):time.sleep(3)
# The metrics file is opened before the inspector writes it; wait for valid JSON.
import json
while True:
 try:json.loads((R/'out/hearth_final_metrics.json').read_text());break
 except (ValueError,OSError):time.sleep(1)
subprocess.run(['@ARGUS_PYTHON@',str(R/'hearth_finish.py')],check=True)
