"""OpenAI-compatible model calls. A per-request backend overrides the CLI default."""

import base64
import json
import os
import time
import urllib.request
import uuid
from pathlib import Path

from argus import config

BACKENDS = config.backends()
ACTIVE_BACKEND = BACKENDS["astra_sub500"]


def api_key(backend=None):
    return config.backend_key(backend or ACTIVE_BACKEND, BACKENDS)


def llm_call(prompt, images=(), json_mode=False, max_tokens=None, *, backend=None):
    backend = backend or ACTIVE_BACKEND
    if max_tokens is None:
        max_tokens = backend["max_tokens"]
    max_tokens = min(max_tokens, backend["max_tokens"])
    content = []
    for img_path in images:
        if os.path.exists(img_path):
            b64 = base64.b64encode(Path(img_path).read_bytes()).decode("ascii")
            mime = "image/png" if str(img_path).endswith(".png") else "image/jpeg"
            content.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})
    content.append({"type": "text", "text": prompt})
    body = {
        "model": backend["model"],
        "messages": [{"role": "user", "content": content if images else prompt}],
        "max_tokens": max_tokens,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    headers = {
        "Authorization": "Bearer " + api_key(backend),
        "Content-Type": "application/json",
        "User-Agent": "curl/8.7.1",
        "session_id": config.RELAY_SESSION_ID if config.is_relay(backend["base"]) else str(uuid.uuid4()),
    }
    config.require_base(backend["base"], "backend endpoint")
    use_stream = config.use_stream(backend["base"])
    wait = 8
    for attempt in range(25):
        try:
            b = dict(body)
            if use_stream:
                b["stream"] = True
                req = urllib.request.Request(
                    backend["base"] + "/chat/completions", data=json.dumps(b).encode(), headers=headers
                )
                parts = []
                with urllib.request.urlopen(req, timeout=200) as r:
                    for raw in r:
                        ln = raw.decode("utf-8", errors="ignore").strip()
                        if not ln.startswith("data:"):
                            continue
                        pl = ln[5:].strip()
                        if pl == "[DONE]":
                            break
                        try:
                            ch = json.loads(pl)
                            c0 = (ch.get("choices") or [{}])[0]
                            d = (c0.get("delta") or {}).get("content")
                            if d:
                                parts.append(d)
                        except Exception:
                            pass
                out_s = "".join(parts)
                if out_s.strip():
                    return out_s
                raise RuntimeError("Empty streamed response")
            req = urllib.request.Request(
                backend["base"] + "/chat/completions", data=json.dumps(b).encode(), headers=headers
            )
            with urllib.request.urlopen(req, timeout=300) as r:
                resp = json.load(r)
                return resp["choices"][0]["message"].get("content") or ""
        except Exception as e:
            print(f"[llm_call retry {attempt + 1}/25] {type(e).__name__}: {str(e)[:220]}", flush=True)
            if attempt == 24:
                raise
            time.sleep(wait)
            wait = min(wait * 2, 60)


def llm_json(prompt, images=(), max_tokens=16000, retries=4, *, backend=None):
    backend = backend or ACTIVE_BACKEND
    last_err = None
    for _ in range(retries):
        txt = llm_call(prompt, images=images, json_mode=True, max_tokens=max_tokens, backend=backend)
        try:
            txt_s = txt.strip()
            i, j = txt_s.find("{"), txt_s.rfind("}")
            if i >= 0 and j > i:
                return json.loads(txt_s[i : j + 1])
        except Exception as e:
            last_err = e
        prompt = (
            prompt
            + "\n\nIMPORTANT: Output compact, strictly valid JSON only (escape double quotes inside strings)."
        )
    raise RuntimeError(f"llm_json failed after {retries} retries: {last_err}")
