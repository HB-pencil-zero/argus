#!/usr/bin/env python3
"""Qwen4 student (qwen4-max via the OpenAI-compatible relay (ARGUS_RELAY_BASE), vision + bash) for Argus rounds.
Usage: qw_student.py ROUND GPU [MINUTES]  (reads rounds/ROUND/TASK.md, logs student.log + _log/)."""
import argparse, base64, io, json, os, re, shutil, subprocess, sys, time, urllib.error, urllib.request, uuid
from PIL import Image

BASE = os.environ.get("ARGUS_RELAY_BASE") or sys.exit("set ARGUS_RELAY_BASE (OpenAI-compatible relay)")
MODEL = os.environ.get("QWEN_MODEL", "qwen4-max")
# Paths/endpoints from the environment (exported by the Argus runner; see argus/config.py and README "Configure").
WORKSPACE = os.environ.get("ARGUS_WORKSPACE") or sys.exit("set ARGUS_WORKSPACE")
KEY_DIR = os.environ.get("ARGUS_KEY_DIR") or os.path.join(WORKSPACE, "keys")
USERPREF = os.environ.get("ARGUS_BLENDER_USERPREF") or os.path.expanduser("~/.config/blender/4.5/config/userpref.blend")
RENDERER = os.environ.get("ARGUS_RENDERER", "blender")
WS_NAME = os.path.basename(WORKSPACE.rstrip("/"))
MAX_CALLS = 500
OUT_CAP = 8000
LEAK = ("<｜｜DSML｜｜", "<tool_call>", "<|tool_call", "<function_call", "<invoke name=")

def _stream_chat(url, body, headers, timeout=600):
    b = dict(body); b["stream"] = True
    req = urllib.request.Request(url, data=json.dumps(b).encode(), headers=headers)
    content_parts, reason_parts = [], []
    tc_map = {}
    finish_reason = None
    usage = {}
    with urllib.request.urlopen(req, timeout=timeout) as r:
        for raw in r:
            line = raw.decode("utf-8", errors="ignore").strip()
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if not payload or payload == "[DONE]":
                if payload == "[DONE]":
                    break
                continue
            try:
                ch = json.loads(payload)
            except Exception:
                continue
            if ch.get("usage"):
                usage = ch["usage"]
            choices = ch.get("choices") or []
            if not choices:
                continue
            c0 = choices[0]
            if c0.get("finish_reason"):
                finish_reason = c0["finish_reason"]
            delta = c0.get("delta") or {}
            if delta.get("content"):
                content_parts.append(delta["content"])
            if delta.get("reasoning_content"):
                reason_parts.append(delta["reasoning_content"])
            for tc in delta.get("tool_calls") or []:
                idx = tc.get("index", 0)
                cur = tc_map.setdefault(idx, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                if tc.get("id"):
                    cur["id"] = tc["id"]
                if tc.get("type"):
                    cur["type"] = tc["type"]
                fn = tc.get("function") or {}
                if fn.get("name"):
                    cur["function"]["name"] += fn["name"]
                if fn.get("arguments"):
                    cur["function"]["arguments"] += fn["arguments"]
    msg = {"role": "assistant", "content": "".join(content_parts) if content_parts else None}
    if reason_parts:
        msg["reasoning_content"] = "".join(reason_parts)
    if tc_map:
        msg["tool_calls"] = [tc_map[k] for k in sorted(tc_map.keys())]
    return {"choices": [{"message": msg, "finish_reason": finish_reason}], "usage": usage}

def post(body, key, sid, tries=150):
    t_start = time.time(); wait = 10; err = ""
    H = {"Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "curl/8.7.1", "session_id": sid}
    for k in range(tries):
        try:
            return _stream_chat(BASE + "/chat/completions", body, H, timeout=120), (time.time() - t_start if k > 0 else 0.0)
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:500]
            if e.code in (400, 401, 402, 404, 422) and "concurrency" not in msg.lower() and "rate" not in msg.lower():
                raise RuntimeError(f"HTTP {e.code}: {msg}")
            err = f"HTTP {e.code}: {msg[:200]}"
        except Exception as e:
            err = str(e)[:200]
        print(f"  retry {k + 1} at {time.strftime('%H:%M:%S')}: {err}", flush=True)
        time.sleep(wait); wait = min(wait * 2, 120)
    raise RuntimeError("relay kept failing: " + err)

def cap(s):
    return s if len(s) <= OUT_CAP else s[:OUT_CAP // 2] + f"\n... ({len(s) - OUT_CAP} characters cut) ...\n" + s[-OUT_CAP // 2:]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("round"); ap.add_argument("gpu"); ap.add_argument("minutes", type=float, nargs="?", default=60)
    a = ap.parse_args()
    key = os.environ.get("ARGUS_KEY_QWEN4") or os.environ.get("ARGUS_KEY_GLM") or open(os.path.join(KEY_DIR, ".sub2api_key")).read().strip()
    W = WORKSPACE; work = W + "/rounds/" + a.round; a.task = work + "/TASK.md"; log = work + "/_log"
    BLOCK = [r"rounds/(?!" + re.escape(a.round) + r"(/|\b))", r"/teacher", r"\bteacher/", r"codex_home", r"\.key\b", r"_key\b",
             r"library/(?!resources)", r"\.\./", re.escape(WS_NAME) + "_ds", r"argus_auto_runs", r"tasks3/", r"\bpkill\b", r"\bkillall\b", r"\bkill\s",
             r"nvidia-smi\s+-(r|-gpu-reset)", r"rm\s+-rf\s+/(\s|$)", r"\breboot\b", r"\bshutdown\b"]
    os.makedirs(log, exist_ok=True); os.makedirs(work + "/tmp", exist_ok=True)
    if RENDERER.startswith("blender"):
        os.makedirs(work + "/.config/blender/4.5/config", exist_ok=True)
        if os.path.exists(USERPREF) and not os.path.exists(work + "/.config/blender/4.5/config/userpref.blend"):
            shutil.copy2(USERPREF, work + "/.config/blender/4.5/config/userpref.blend")
    slog = open(work + "/student.log", "a")
    def say(x): slog.write(x + "\n"); slog.flush()
    say("START " + time.strftime("%F %T") + f" qwen {MODEL} relay, gpu {a.gpu}, {a.minutes} min")
    if os.path.exists(log + "/meta.json"):
        print("done already"); return
    task = open(a.task).read()
    p = (f"You are working on a Linux server with two tools: bash (runs one shell command, working directory {work}, at most"
         f" 10 minutes per command; start long jobs in the background with nohup and poll them) and view_image (shows you a PNG/JPG"
         f" from this folder). Your folder is {work}.\n\n" + task)
    open(log + "/prompt.txt", "w").write(p)
    tools = [
        {"type": "function", "function": {"name": "bash", "description": "Run one bash command on the Linux server; returns stdout and stderr. Working directory = your folder. At most 10 minutes.",
                                          "parameters": {"type": "object", "properties": {"cmd": {"type": "string"}}, "required": ["cmd"]}}},
        {"type": "function", "function": {"name": "view_image", "description": "Show one PNG/JPG image from your folder to you.",
                                          "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    ]
    msgs = [{"role": "user", "content": p}]; sid = str(uuid.uuid4())
    t0 = time.time(); calls = 0; status = "finished"; final = ""; usage = {"prompt": 0, "completion": 0}; lost = 0.0; nudges = 0
    rawf = open(log + "/raw.jsonl", "a")
    env = {"PATH": os.path.dirname(os.environ.get("ARGUS_PYTHON") or sys.executable) + ":/usr/local/bin:/usr/bin:/bin", "HOME": work, "TMPDIR": work + "/tmp", "LANG": "C.UTF-8",
           "CUDA_VISIBLE_DEVICES": str(a.gpu)}
    for ek in ("ARGUS_WORKSPACE", "ARGUS_BLENDER", "ARGUS_PYTHON", "ARGUS_RENDERER", "ARGUS_RENDER_PROFILE", "ARGUS_RENDER_CMD", "ARGUS_RENDER_WORKERS", "ARGUS_RENDER_PROMPT"):
        if os.environ.get(ek):
            env[ek] = os.environ[ek]
    def w(o):
        rawf.write(json.dumps(o, ensure_ascii=False) + "\n"); rawf.flush()
        if "tool" in o: say(f"[{o['t']/60:.1f} min] {o['tool']}: " + json.dumps(o['args'], ensure_ascii=False)[:300])
        elif "assistant" in o and o["assistant"].get("content"): say("assistant: " + str(o["assistant"]["content"])[:1500])
    try:
        while True:
            over = calls >= MAX_CALLS or (time.time() - t0 - lost) > a.minutes * 60
            body = dict(model=MODEL, messages=msgs, max_tokens=16000)
            if not over:
                body["tools"] = tools
            else:
                msgs.append({"role": "user", "content": "Time is up. Stop now and write your final notes (also make sure NOTES.md exists)."})
            t_req = time.time()
            d, l_retry = post(body, key, sid)
            lost += l_retry
            u = d.get("usage") or {}; usage["prompt"] += u.get("prompt_tokens") or 0; usage["completion"] += u.get("completion_tokens") or 0
            m = d["choices"][0]["message"]
            keep = {k: v for k, v in m.items() if k in ("role", "content", "tool_calls", "reasoning_content") and v is not None}
            keep["role"] = "assistant"
            msgs.append(keep); w({"t": round(time.time() - t0, 1), "lost": round(lost, 1), "assistant": keep})
            tcs = m.get("tool_calls") or []
            text_all = str(m.get("content") or "") + str(m.get("reasoning_content") or "")
            if over:
                final = str(m.get("content") or ""); status = "tool_limit" if calls >= MAX_CALLS else "time_limit"; break
            if not tcs:
                content = str(m.get("content") or "").strip()
                fr = d["choices"][0].get("finish_reason")
                leaked = any(x in text_all for x in LEAK)
                compacted = ("<analysis>" in content and "<summary>" in content)
                frames_n = len([f for f in os.listdir(work + "/out/frames") if f.endswith(".png")]) if os.path.isdir(work + "/out/frames") else 0
                has_mp4 = any(os.path.getsize(os.path.join(work + "/out", f)) > 50000 for f in os.listdir(work + "/out") if f.endswith(".mp4")) if os.path.isdir(work + "/out") else False
                has_notes = os.path.isfile(work + "/NOTES.md") and os.path.getsize(work + "/NOTES.md") > 100
                incomplete = (frames_n < 180 or not has_mp4 or not has_notes)
                if (not content or leaked or compacted or (incomplete and (time.time() - t0 - lost) < a.minutes * 60 * 0.85)) and nudges < 12:
                    nudges += 1
                    if leaked:
                        msg = "Your tool call was written as plain text instead of a real function call, so it did not run. Emit a proper function call (`bash` or `view_image`)."
                    elif compacted:
                        msg = "You wrote an internal summary instead of finishing the task. Keep calling `bash` and `view_image` until all 216 frames, out/*.mp4, look_check, and NOTES.md are finished and verified."
                    elif fr == "length" or not content:
                        msg = "Your last reply was empty or truncated. Write code to files and run small bash steps, then inspect the rendered frames with view_image."
                    else:
                        msg = f"Deliverables are not complete yet (frames={frames_n}, mp4={has_mp4}, NOTES.md={has_notes}). Keep calling `bash` and `view_image` until all outputs in out/ are rendered, checked with look_check, and documented in NOTES.md."
                    msgs.append({"role": "user", "content": msg}); w({"nudge": msg}); continue
                final = content; break
            images = []
            for tc in tcs:
                calls += 1; fn = tc["function"]["name"]
                try: args = json.loads(tc["function"].get("arguments") or "{}")
                except Exception: args = {}
                if not isinstance(args, dict): args = {}
                if fn == "bash":
                    cmd = args.get("cmd") or args.get("command") or next((v for v in args.values() if isinstance(v, str) and v.strip()), None)
                    hit = [b for b in BLOCK if cmd and re.search(b, cmd)]
                    if not cmd: out = "[error] bash needs the argument cmd"
                    elif hit: out = "[refused] this command touches something outside your task: " + hit[0]
                    else:
                        try:
                            r = subprocess.run(["/bin/bash", "-c", cmd], cwd=work, env=env, capture_output=True, text=True, errors="replace", timeout=600)
                            out = (r.stdout + ("\n[stderr]\n" + r.stderr if r.stderr.strip() else "")).strip() + f"\n[exit {r.returncode}]"
                        except subprocess.TimeoutExpired:
                            out = "[command ran over 10 minutes and was stopped]"
                elif fn == "view_image":
                    pth = args.get("path") or next((v for v in args.values() if isinstance(v, str) and v.strip()), "")
                    path = os.path.abspath(os.path.join(work, pth or ""))
                    if not pth or not path.startswith(work) or not os.path.isfile(path):
                        out = "only existing images inside your folder can be shown: " + path
                    else:
                        try:
                            im = Image.open(path).convert("RGB"); im.thumbnail((1280, 1280)); buf = io.BytesIO(); im.save(buf, "PNG")
                            images.append((path, base64.b64encode(buf.getvalue()).decode()))
                            out = f"image shown in the next message ({im.size[0]}x{im.size[1]})"
                        except Exception as e:
                            out = "cannot open image: " + str(e)[:200]
                else:
                    out = "unknown tool " + fn
                out = cap(out); msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": out})
                w({"t": round(time.time() - t0, 1), "tool": fn, "args": args, "out": out[:3000]})
            for path, b in images:
                msgs.append({"role": "user", "content": [{"type": "text", "text": "view_image: " + path},
                                                         {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b}}]})
    except Exception as e:
        status = "error: " + str(e)[:300]
    open(log + "/final.txt", "w").write(final)
    meta = dict(model=MODEL, run=work, task=a.task, status=status, minutes=round((time.time() - t0) / 60, 1),
                minutes_lost_to_relay=round(lost / 60, 1), tool_calls=calls, nudges=nudges, usage=usage)
    json.dump(meta, open(log + "/meta.json", "w"), ensure_ascii=False, indent=1); print(json.dumps(meta), flush=True)
    say(json.dumps(meta)); say("END " + time.strftime("%F %T") + " rc=" + ("0" if status == "finished" else "1") + " " + status)

if __name__ == "__main__":
    main()
