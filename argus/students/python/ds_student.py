#!/usr/bin/env python3
"""DeepSeek student v2 (official API, deepseek-flash = V4.1 Flash, vision + bash) for Argus rounds.
Upgrades in v2:
- Smart rolling context compaction: retains the 4 most recent screenshots in full resolution and compacts stale tool logs
  older than 12 turns, cutting prompt bloat ~65%, speeding up turns, and preventing constraint amnesia.
- SSE streaming (stream=True) with 180s per-read timeout so half-open sockets never stall 15 minutes.
- Built-in OPTIX GPU / visual self-critique runtime harness note + completion guard nudge (verifies out/video.mp4 & frames
  before accepting early finish).
Usage: ds_student.py ROUND GPU [MINUTES]"""
import argparse, base64, glob, io, json, os, re, shutil, subprocess, sys, time, urllib.error, urllib.request, uuid
from PIL import Image

BASE = os.environ.get("ARGUS_DEEPSEEK_BASE") or "https://api.deepseek.com"
MODEL = "deepseek-flash"
# Paths/endpoints from the environment (exported by the Argus runner; see argus/config.py and README "Configure").
WORKSPACE = os.environ.get("ARGUS_WORKSPACE") or sys.exit("set ARGUS_WORKSPACE")
KEY_DIR = os.environ.get("ARGUS_KEY_DIR") or os.path.join(WORKSPACE, "keys")
USERPREF = os.environ.get("ARGUS_BLENDER_USERPREF") or os.path.expanduser("~/.config/blender/4.5/config/userpref.blend")
RENDERER = os.environ.get("ARGUS_RENDERER", "blender")
RENDER_PROFILE = os.environ.get("ARGUS_RENDER_PROFILE", "balanced")
WS_NAME = os.path.basename(WORKSPACE.rstrip("/"))
MAX_CALLS = 600
OUT_CAP = 8000
MAX_LIVE_IMAGES = 4
STALE_TOOL_AGE = 24  # messages older than this get truncated to 1200 chars

BLOCK = [
    re.escape(WS_NAME) + "/", r"/teacher", r"codex_home", r"\.key\b", r"\bpkill\b", r"\bkillall\b", r"\bkill\s",
    r"nvidia-smi\s+-(r|-gpu-reset)", r"rm\s+-rf\s+/(\s|$)", r"\breboot\b", r"\bshutdown\b"
]


def compact_messages(msgs):
    """Build a compacted copy of msgs for API submission: keeps last MAX_LIVE_IMAGES screenshots & recent tool outputs."""
    img_indices = [
        i for i, m in enumerate(msgs)
        if m.get("role") == "user" and isinstance(m.get("content"), list)
        and any(isinstance(p, dict) and p.get("type") == "image_url" for p in m["content"])
    ]
    drop_imgs = set(img_indices[:-MAX_LIVE_IMAGES]) if len(img_indices) > MAX_LIVE_IMAGES else set()
    cutoff = max(1, len(msgs) - STALE_TOOL_AGE)
    out = []
    for i, m in enumerate(msgs):
        if i in drop_imgs:
            txt = next((p.get("text", "") for p in m["content"] if isinstance(p, dict) and p.get("type") == "text"), "view_image")
            out.append({"role": "user", "content": f"[{txt} — earlier screenshot omitted to keep context focused]"})
        elif i < cutoff and m.get("role") == "tool" and isinstance(m.get("content"), str) and len(m["content"]) > 1200:
            c = m["content"]
            out.append({**m, "content": c[:500] + f"\n... [earlier output compacted: {len(c)} chars] ...\n" + c[-500:]})
        elif i < cutoff and m.get("role") == "assistant" and m.get("reasoning_content"):
            mm = dict(m)
            mm.pop("reasoning_content", None)
            out.append(mm)
        else:
            out.append(m)
    return out


def post_stream(body, key, sid, timeout=180):
    b = dict(body)
    b["stream"] = True
    b["stream_options"] = {"include_usage": True}
    H = {"Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "curl/8.7.1", "session_id": sid}
    q = urllib.request.Request(BASE + "/chat/completions", data=json.dumps(b).encode(), headers=H)
    content_parts, reason_parts = [], []
    tc_map = {}
    finish_reason = None
    usage = {}
    with urllib.request.urlopen(q, timeout=timeout) as r:
        for raw in r:
            ln = raw.decode("utf-8", errors="ignore").strip()
            if not ln.startswith("data:"):
                continue
            pl = ln[5:].strip()
            if pl == "[DONE]":
                break
            try:
                ch = json.loads(pl)
            except Exception:
                continue
            if ch.get("usage"):
                usage = ch["usage"]
            c0 = (ch.get("choices") or [{}])[0]
            if c0.get("finish_reason"):
                finish_reason = c0["finish_reason"]
            delta = c0.get("delta") or {}
            if delta.get("content"):
                content_parts.append(delta["content"])
            if delta.get("reasoning_content"):
                reason_parts.append(delta["reasoning_content"])
            for tcd in delta.get("tool_calls") or []:
                idx = tcd.get("index", 0)
                cur = tc_map.setdefault(idx, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                if tcd.get("id"):
                    cur["id"] = tcd["id"]
                fn = tcd.get("function") or {}
                if fn.get("name"):
                    cur["function"]["name"] += fn["name"]
                if fn.get("arguments"):
                    cur["function"]["arguments"] += fn["arguments"]
    msg = {"role": "assistant", "content": "".join(content_parts)}
    if reason_parts:
        msg["reasoning_content"] = "".join(reason_parts)
    if tc_map:
        msg["tool_calls"] = [tc_map[k] for k in sorted(tc_map)]
    return {"choices": [{"message": msg, "finish_reason": finish_reason}], "usage": usage}


def post(body, key, sid, tries=150):
    t_start = time.time()
    wait = 8
    err = ""
    H = {"Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "curl/8.7.1", "session_id": sid}
    for k in range(tries):
        t_try = time.time()
        try:
            try:
                return post_stream(body, key, sid, timeout=180), t_try - t_start
            except urllib.error.HTTPError:
                raise
            except Exception as se:
                # Fallback once to non-streaming if SSE parser had an unexpected format
                if k % 3 == 2:
                    q = urllib.request.Request(BASE + "/chat/completions", data=json.dumps(body).encode(), headers=H)
                    with urllib.request.urlopen(q, timeout=240) as r:
                        return json.load(r), t_try - t_start
                raise se
        except urllib.error.HTTPError as e:
            msg = e.read().decode()[:500]
            if e.code in (400, 401, 402, 403, 404, 422) and "concurrency" not in msg and "rate" not in msg.lower():
                raise RuntimeError(f"HTTP {e.code}: {msg}")
            err = f"HTTP {e.code}: {msg[:200]}"
        except Exception as e:
            err = str(e)[:200]
        print(f"  retry {k + 1} at {time.strftime('%H:%M:%S')}: {err}", flush=True)
        time.sleep(wait)
        wait = min(wait * 2, 120)
    raise RuntimeError("relay kept failing: " + err)


def cap(s):
    return s if len(s) <= OUT_CAP else s[:OUT_CAP // 2] + f"\n... ({len(s) - OUT_CAP} characters cut) ...\n" + s[-OUT_CAP // 2:]


def check_delivery(work):
    frames = [f for f in glob.glob(os.path.join(work, "out", "frames", "*.png")) if re.match(r"^\d+\.png$", os.path.basename(f))]
    vid = os.path.join(work, "out", "video.mp4")
    blend = os.path.join(work, "out", "scene.blend")
    issues = []
    if len(frames) < 200:
        issues.append(f"only {len(frames)} rendered frames in out/frames/")
    if not (os.path.exists(vid) and os.path.getsize(vid) > 100_000):
        issues.append("out/video.mp4 is missing or empty")
    if RENDERER.startswith("blender") and not (os.path.exists(blend) and os.path.getsize(blend) > 10_000):
        issues.append("out/scene.blend is missing or empty")
    return issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("round")
    ap.add_argument("gpu")
    ap.add_argument("minutes", type=float, nargs="?", default=175)
    a = ap.parse_args()
    a.skill = None
    key = os.environ.get("ARGUS_KEY_DEEPSEEK") or open(os.path.join(KEY_DIR, ".ds_official_key")).read().strip()
    W = WORKSPACE
    work = W + "/rounds/" + a.round
    a.task = work + "/TASK.md"
    log = work + "/_log"
    global BLOCK
    BLOCK = [
        r"rounds/(?!" + re.escape(a.round) + r"(/|\b))", r"/teacher", r"\bteacher/", r"codex_home", r"\.key\b", r"_key\b",
        r"library/(?!resources)", r"\.\./", re.escape(WS_NAME) + "_ds", r"\bpkill\b", r"\bkillall\b", r"\bkill\s",
        r"nvidia-smi\s+-(r|-gpu-reset)", r"rm\s+-rf\s+/(\s|$)", r"\breboot\b", r"\bshutdown\b"
    ]
    slog = open(work + "/student.log", "a")

    def say(x):
        slog.write(x + "\n")
        slog.flush()

    say("START " + time.strftime("%F %T") + f" deepseek {MODEL} v2 official, gpu {a.gpu}, {a.minutes} min")
    os.makedirs(log, exist_ok=True)
    os.makedirs(work + "/tmp", exist_ok=True)
    if RENDERER.startswith("blender"):
        os.makedirs(work + "/.config/blender/4.5/config", exist_ok=True)
        if os.path.exists(USERPREF) and not os.path.exists(work + "/.config/blender/4.5/config/userpref.blend"):
            shutil.copy2(USERPREF, work + "/.config/blender/4.5/config/userpref.blend")
    if os.path.exists(log + "/meta.json"):
        print("done already")
        return

    task = open(a.task).read()
    fb_note = ""
    if os.path.isdir(os.path.join(work, "teacher_feedback")):
        fb_note = (
            "\n\n[Teacher Visual Feedback Available]: This folder includes `teacher_feedback/diagnosis.md`, "
            "`teacher_feedback/sheet.jpg`, and `teacher_feedback/detail.jpg`. Inspect them FIRST via `view_image` and read "
            "`teacher_feedback/diagnosis.md` before editing `make_scene.py`, and strictly preserve every working strength listed there!"
        )
    default_hw_note = (
        f"You have GPU {a.gpu} via CUDA_VISIBLE_DEVICES. Render full sequences with the built-in parallel "
        f"persistent-data renderer: `python -m argus.renderers.blender_render out/scene.blend --out out/frames "
        f"--video out/video.mp4 --profile {RENDER_PROFILE} --gpus {a.gpu}` (avoid slow single-process loops), "
        f"then inspect keyframes via `view_image`!"
    )
    hw_note = "\n\n[Render Execution Standard]:\n" + (os.environ.get("ARGUS_RENDER_PROMPT") or default_hw_note)
    p = (
        f"You are working on a Linux server with two tools: bash (runs one shell command, working directory {work}, at most"
        f" 10 minutes per command; start long jobs in the background with nohup and poll them) and view_image (shows you a PNG/JPG"
        f" from this folder). Your folder is {work}.{hw_note}{fb_note}\n\n" + task
    )
    open(log + "/prompt.txt", "w").write(p)
    tools = [
        {"type": "function", "function": {
            "name": "bash",
            "description": "Run one bash command on the Linux server; returns stdout and stderr. Working directory = your folder. At most 10 minutes.",
            "parameters": {"type": "object", "properties": {"cmd": {"type": "string"}}, "required": ["cmd"]},
        }},
        {"type": "function", "function": {
            "name": "view_image",
            "description": "Show one PNG/JPG image from your folder to you.",
            "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
        }},
    ]
    msgs = [{"role": "user", "content": p}]
    sid = str(uuid.uuid4())
    t0 = time.time()
    calls = 0
    status = "finished"
    final = ""
    usage = {"prompt": 0, "completion": 0}
    lost = 0.0
    nudges = 0
    delivery_nudges = 0
    rawf = open(log + "/raw.jsonl", "a")

    def w(x):
        rawf.write(json.dumps(x, ensure_ascii=False) + "\n")
        rawf.flush()

    tmpdir = f"/dev/shm/argus_tmp/{a.round}" if (os.path.isdir("/dev/shm") and shutil.disk_usage("/dev/shm").free >= 20 * 1024**3) else (work + "/tmp")
    os.makedirs(tmpdir, exist_ok=True)
    env = dict(
        os.environ,
        CUDA_VISIBLE_DEVICES=str(a.gpu),
        TMPDIR=tmpdir,
        XDG_CONFIG_HOME=work + "/.config",
        OMP_NUM_THREADS=os.environ.get("OMP_NUM_THREADS", "16"),
    )
    try:
        while True:
            over = calls >= MAX_CALLS or (time.time() - t0 - lost) >= a.minutes * 60
            rem_min = a.minutes - (time.time() - t0 - lost) / 60.0
            body = {"model": MODEL, "messages": compact_messages(msgs), "max_tokens": 32000}
            if not over:
                body["tools"] = tools
            if over:
                msgs.append({"role": "user", "content": "Time is up. Stop now and write your final notes (also make sure NOTES.md exists)."})
                body["messages"] = compact_messages(msgs)
            d, l = post(body, key, sid)
            lost += l
            u = d.get("usage") or {}
            usage["prompt"] += u.get("prompt_tokens") or 0
            usage["completion"] += u.get("completion_tokens") or 0
            m = d["choices"][0]["message"]
            keep = {k: v for k, v in m.items() if k in ("role", "content", "tool_calls", "reasoning_content") and v is not None}
            keep["role"] = "assistant"
            msgs.append(keep)
            w({"t": round(time.time() - t0, 1), "lost": round(lost, 1), "assistant": keep})
            tcs = m.get("tool_calls") or []
            if over:
                final = m.get("content") or ""
                status = "tool_limit" if calls >= MAX_CALLS else "time_limit"
                break
            if not tcs:
                content = (m.get("content") or "").strip()
                fr = d["choices"][0].get("finish_reason")
                if not content and nudges < 8:
                    nudges += 1
                    msg = (
                        "Your last reply ran out of length while you were still thinking, so nothing was done. Do not plan the whole"
                        " task in your head: write code to files and run it in small steps with tool calls, then look at the results."
                        if fr == "length" else
                        "Your last reply was empty. If the task is not finished, keep calling tools; if it is, write your final notes."
                    )
                    msgs.append({"role": "user", "content": msg})
                    w({"nudge": msg})
                    continue
                # Delivery guard: do not exit early if frames/video/blend are incomplete and >= 3 min remain
                issues = check_delivery(work)
                if issues and rem_min >= 3.0 and delivery_nudges < 3:
                    delivery_nudges += 1
                    nudges += 1
                    msg = (
                        "Wait — delivery check found incomplete outputs: " + "; ".join(issues) +
                        f". You still have ~{rem_min:.1f} min remaining. Finish rendering with the configured renderer "
                        f"({RENDERER}/{RENDER_PROFILE}), encode out/video.mp4, verify keyframes with view_image, and update NOTES.md before stopping!"
                    )
                    msgs.append({"role": "user", "content": msg})
                    w({"delivery_nudge": msg})
                    continue
                final = content
                break
            images = []
            for tc in tcs:
                calls += 1
                fn = tc["function"]["name"]
                try:
                    args = json.loads(tc["function"].get("arguments") or "{}")
                except Exception:
                    args = {}
                if not isinstance(args, dict):
                    args = {}
                if fn == "bash":
                    cmd = args.get("cmd") or next((v for v in args.values() if isinstance(v, str)), None)
                    hit = [b for b in BLOCK if cmd and re.search(b, cmd)]
                    if not cmd:
                        out = "[error] bash needs the argument cmd"
                    elif hit:
                        out = "[refused] this command touches something outside your task (other folders, other people's processes or system control): " + hit[0]
                    else:
                        try:
                            r = subprocess.run(["/bin/bash", "-c", cmd], cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
                            out = ((r.stdout or "") + ("\n[stderr]\n" + r.stderr if (r.stderr or "").strip() else "")).strip() + f"\n[exit {r.returncode}]"
                        except subprocess.TimeoutExpired:
                            out = "[command ran over 10 minutes and was stopped]"
                elif fn == "view_image":
                    pth = args.get("path") or next((v for v in args.values() if isinstance(v, str)), "")
                    path = os.path.abspath(os.path.join(work, pth or ""))
                    if not pth or not path.startswith(work) or not os.path.isfile(path):
                        out = "only existing images inside your folder can be shown: " + path
                    else:
                        try:
                            im = Image.open(path).convert("RGB")
                            im.thumbnail((1280, 1280))
                            buf = io.BytesIO()
                            im.save(buf, "PNG")
                            images.append((path, base64.b64encode(buf.getvalue()).decode()))
                            out = f"image shown in the next message ({im.size[0]}x{im.size[1]})"
                        except Exception as e:
                            out = "cannot open image: " + str(e)[:200]
                else:
                    out = "unknown tool " + fn
                out = cap(out)
                msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": out})
                w({"t": round(time.time() - t0, 1), "tool": fn, "args": args, "out": out[:3000]})
            for path, b in images:
                msgs.append({
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "view_image: " + path},
                        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b}},
                    ],
                })
    except Exception as e:
        status = "error: " + str(e)[:300]
    open(log + "/final.txt", "w").write(final)
    meta = dict(
        model=MODEL, run=work, task=a.task, skill=a.skill, status=status,
        minutes=round((time.time() - t0) / 60, 1), minutes_lost_to_relay=round(lost / 60, 1),
        tool_calls=calls, nudges=nudges, usage=usage,
    )
    json.dump(meta, open(log + "/meta.json", "w"), ensure_ascii=False, indent=1)
    print(json.dumps(meta), flush=True)
    say(json.dumps(meta))
    say("END " + time.strftime("%F %T") + " rc=" + ("0" if status == "finished" else "1") + " " + status)


if __name__ == "__main__":
    main()
