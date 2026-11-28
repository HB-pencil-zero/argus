"""One tiny live call through the configured backend (a few tokens) to prove endpoint + credential work.
Usage: python scripts/smoke_relay.py [BACKEND]   (default astra_sub500). Prints the reply, never the key."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from argus import config
from argus.runner import base_v62 as client

name = sys.argv[1] if len(sys.argv) > 1 else "astra_sub500"
client.ACTIVE_BACKEND = client.BACKENDS[name]
ok, why = config.backend_ready(client.ACTIVE_BACKEND, client.BACKENDS)
print(f"backend={name} model={client.ACTIVE_BACKEND['model']} ready={ok} ({why})")
if not ok:
    sys.exit(2)
t = time.time()
reply = client.llm_call("Reply with exactly the word OK.", max_tokens=16)
print(f"reply={reply.strip()[:40]!r} in {time.time() - t:.1f}s")
sys.exit(0 if reply.strip() else 1)
