"""HTTP retrieval, external knowledge-source tools, URL filtering, and chat transport for search."""
import gzip
import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET

from argus import config

UA = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}

STOPWORDS = {
    "the", "and", "for", "with", "from", "into", "that", "this", "how", "using", "in", "on", "of", "to", "a", "an",
    "not", "realistic", "script", "python", "settings", "guide", "tutorial", "workflow", "best", "practices",
}

_API_PAT = re.compile(
    r"(docs\.blender\.org/api|/api/current|bpy\.|stackexchange\.com|stackoverflow\.com|github\.com|"
    r"raw\.githubusercontent|projects\.blender\.org|developer\.blender\.org)",
    re.I,
)
_REALITY_PAT = re.compile(
    r"(arxiv\.org|doi\.org|sciencedirect|springer|wiley|nature\.com|\.edu/|researchgate|"
    r"semanticscholar|wikipedia\.org|nasa\.gov|faa\.gov|physics|journal|britannica)",
    re.I,
)

JUNK_HOST_PAT = re.compile(
    r"(baike\.baidu|dictionary\.|iciba\.com|koolearn\.com|youdao\.com|zdic\.|wiktionary|"
    r"store\.steampowered|download\.blender\.org|blendercn\.org|bllender\.com|yandex\.|xospic\.com|"
    r"img\.hyun\.cc|softonic|filehippo|uptodown|apkpure|pinterest\.|facebook\.com|tiktok\.com)",
    re.I,
)
JUNK_PATH_PAT = re.compile(r"(/download(s)?(/|$|me)|/dict(ionary)?/|/word\?|/item/site)", re.I)

RELAY_BASE = config.RELAY_BASE
RELAY_ENV = str(config.SEARCH_KEY_ENV)
RELAY_MODEL = os.environ.get("ARGUS_SEARCH_MODEL", "gpt-6.2-astra")


def _http_get(url, timeout=14, extra_headers=None):
    hdrs = dict(UA)
    if extra_headers:
        hdrs.update(extra_headers)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        if r.info().get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
        return raw.decode("utf-8", errors="ignore")


def _shorten_query(query, max_terms=3):
    toks = [t for t in re.findall(r"[A-Za-z0-9_+-]+", query) if t.lower() not in STOPWORDS and len(t) > 1]
    if not toks:
        toks = query.split()
    return " ".join(toks[:max_terms])


def strip_html(text):
    text = re.sub(r"<script[^>]*>.*?</script>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<style[^>]*>.*?</style>", " ", text, flags=re.S | re.I)
    text = re.sub(
        r"<pre[^>]*><code[^>]*>(.*?)</code></pre>",
        lambda m: "\n```python\n" + html.unescape(m.group(1)) + "\n```\n",
        text,
        flags=re.S | re.I,
    )
    text = re.sub(r"<code[^>]*>(.*?)</code>", lambda m: "`" + html.unescape(m.group(1)) + "`", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"[ \t\r]+", " ", re.sub(r"\n{3,}", "\n\n", text)).strip()


def classify_url(url):
    u = (url or "").lower()
    if "github.com" in u or "raw.githubusercontent.com" in u:
        return "code_repo"
    if "arxiv.org" in u or "huggingface.co/papers" in u or "openreview.net" in u or "semanticscholar.org" in u:
        return "paper"
    if "stackexchange.com" in u or "stackoverflow.com" in u or "blenderartists.org" in u:
        return "qa_forum"
    if "docs.blender.org" in u:
        return "official_doc"
    return "web_tutorial"


def url_layer(url, hint=""):
    """Classify a URL into reality / craft / api research layers."""
    h = (hint or "").strip().lower()
    if h in ("reality", "craft", "api"):
        return h
    u = (url or "").lower()
    if _API_PAT.search(u):
        return "api"
    if _REALITY_PAT.search(u):
        return "reality"
    return "craft"


def is_junk_url(url):
    u = (url or "").lower()
    if not u.startswith("http"):
        return True
    if JUNK_HOST_PAT.search(u) or JUNK_PATH_PAT.search(u):
        return True
    if re.match(r"https?://(www\.)?blender\.org/?$", u):
        return True
    return False


def normalize_query(query):
    q = (query or "").strip()
    q = re.sub(r"\bsite\.(?=[a-z0-9-]+\.[a-z])", "site:", q, flags=re.I)
    q = re.sub(r"\bsite\s*:\s*", "site:", q, flags=re.I)
    return q


def _terms(text):
    return {t for t in re.findall(r"[a-z0-9]{3,}", (text or "").lower()) if t not in STOPWORDS and not t.startswith("site")}


def is_relevant(query, *texts):
    qt = _terms(re.sub(r"site:\S+", " ", query or ""))
    if not qt:
        return True
    hit = qt & _terms(" ".join(t or "" for t in texts))
    return len(hit) >= min(2, len(qt))


def _relay_key():
    with open(RELAY_ENV) as f:
        for ln in f:
            m = re.match(r"(?:export\s+)?SUB2API_OPENAI_API_KEY=(.+)", ln.strip())
            if m:
                return m.group(1).strip().strip("\"'")
    raise RuntimeError("relay key missing")


def _relay_responses(prompt, timeout=150):
    body = {"model": RELAY_MODEL, "tools": [{"type": "web_search"}], "input": prompt}
    headers = {
        "Authorization": "Bearer " + _relay_key(),
        "Content-Type": "application/json",
        "session_id": str(uuid.uuid4()),
        "User-Agent": "curl/8.7.1",
    }
    req = urllib.request.Request(
        config.require_base(RELAY_BASE, "ARGUS_RELAY_BASE (web search)") + "/responses",
        data=json.dumps(body).encode(),
        headers=headers,
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.loads(r.read())
    text, anns = [], []
    for o in d.get("output", []):
        if o.get("type") == "message":
            for c in o.get("content", []):
                text.append(c.get("text", ""))
                anns += [a for a in c.get("annotations", []) if a.get("url")]
    return "\n".join(text), anns


def relay_web_search(query, max_results=6):
    prompt = (
        f"Web search for: {query}\nReturn ONLY a JSON array (max {max_results}) of real pages you found and opened: "
        '[{"title": ..., "url": ..., "quote": "one verbatim sentence from the page that is relevant"}]. '
        "Skip dictionary, download, store and homepage results."
    )
    txt, anns = _relay_responses(prompt)
    ann_urls = {a["url"].split("?utm_source")[0].rstrip("/") for a in anns}
    i, j = txt.find("["), txt.rfind("]")
    try:
        items = json.loads(txt[i:j + 1]) if i >= 0 and j > i else []
    except Exception:
        items = []
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        u = (it.get("url") or "").split("?utm_source")[0]
        if not u or is_junk_url(u):
            continue
        out.append({
            "title": it.get("title", ""),
            "url": u,
            "kind": classify_url(u),
            "snippet": (it.get("quote") or "")[:400],
            "seen_by_search_engine": u.rstrip("/") in ann_urls,
        })
    if not out:
        for a in anns[:max_results]:
            u = a["url"].split("?utm_source")[0]
            if not is_junk_url(u):
                out.append({"title": a.get("title", ""), "url": u, "kind": classify_url(u), "snippet": ""})
    return out[:max_results]


def relay_read_url(url, max_chars=5000):
    prompt = (
        f"Open this exact page: {url}\nCopy out, VERBATIM, the passages (up to ~{max_chars} characters total) that contain the "
        "technical content (settings, values, explanations). No paraphrase, no commentary. If you cannot open it, reply CANNOT_OPEN."
    )
    txt, _ = _relay_responses(prompt)
    if "CANNOT_OPEN" in txt[:200] or len(txt) < 200:
        return {"url": url, "error": "could not open page (direct fetch blocked and relay could not open it)"}
    return {"url": url, "kind": classify_url(url), "content": txt[:max_chars], "via": "relay_web_search"}


def tool_web_search(query, max_results=6):
    """Search the open web via configured relay web_search, falling back to Bing RSS."""
    query = normalize_query(query)
    try:
        res = relay_web_search(query, max_results)
        if res:
            return res
    except Exception:
        pass
    q = urllib.parse.quote(query)
    url = f"https://www.bing.com/search?q={q}&format=rss&count=20"
    out, dropped = [], 0
    try:
        xml_txt = _http_get(url, timeout=12)
        root = ET.fromstring(xml_txt)
        for item in root.findall(".//item"):
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            desc = strip_html(item.findtext("description") or "")[:400]
            if not link or is_junk_url(link) or not is_relevant(query, title, desc, link):
                dropped += 1
                continue
            out.append({"title": title, "url": link, "kind": classify_url(link), "snippet": desc})
            if len(out) >= max_results:
                break
        if not out:
            out.append({"note": f"no relevant results ({dropped} junk/irrelevant dropped); rephrase with concrete visual or technique words"})
    except Exception as e:
        out.append({"error": str(e)[:200]})
    return out


def _gh_query_once(query, max_repos):
    q = urllib.parse.quote(query)
    url = f"https://api.github.com/search/repositories?q={q}&sort=stars&order=desc&per_page={max_repos}"
    data = json.loads(_http_get(url, timeout=12, extra_headers={"Accept": "application/vnd.github+json"}))
    out = []
    for repo in data.get("items", [])[:max_repos]:
        full = repo["full_name"]
        branch = repo.get("default_branch", "main")
        readme = ""
        for rn in ("README.md", "readme.md", "Readme.md"):
            try:
                readme = _http_get(f"https://raw.githubusercontent.com/{full}/{branch}/{rn}", timeout=8)[:1600]
                break
            except Exception:
                pass
        out.append({
            "repo": full,
            "url": repo.get("html_url", ""),
            "stars": repo.get("stargazers_count", 0),
            "default_branch": branch,
            "description": (repo.get("description") or "")[:300],
            "topics": repo.get("topics", [])[:8],
            "readme_excerpt": readme,
        })
    return out


def tool_search_github(query, max_repos=5):
    """Search GitHub repositories with automatic query-broadening fallback."""
    try:
        res = _gh_query_once(query, max_repos)
        if not res and len(query.split()) > 3:
            short_q = _shorten_query(query, max_terms=3)
            if short_q and short_q.lower() != query.lower():
                res = _gh_query_once(short_q, max_repos)
        if not res and len(query.split()) > 2:
            short_q2 = _shorten_query(query, max_terms=2)
            if short_q2 and short_q2.lower() != query.lower():
                res = _gh_query_once(short_q2, max_repos)
        return res
    except Exception as e:
        return [{"error": str(e)[:200]}]


def tool_inspect_github_repo(repo, path="", branch="main"):
    """List directory contents or read a specific file inside a GitHub repo."""
    repo = repo.strip().strip("/")
    path = path.strip().strip("/")
    try:
        api_url = f"https://api.github.com/repos/{repo}/contents/{path}" if path else f"https://api.github.com/repos/{repo}/contents"
        data = json.loads(_http_get(api_url, timeout=12, extra_headers={"Accept": "application/vnd.github+json"}))
        if isinstance(data, list):
            items = [{"name": x.get("name"), "type": x.get("type"), "path": x.get("path"), "url": x.get("html_url")} for x in data[:40]]
            return {"repo": repo, "path": path, "url": f"https://github.com/{repo}" + (f"/tree/{branch}/{path}" if path else ""), "entries": items}
        if isinstance(data, dict) and data.get("download_url"):
            content = _http_get(data["download_url"], timeout=12)[:5500]
            return {"repo": repo, "path": path, "url": data.get("html_url") or data["download_url"], "content": content}
        return {"repo": repo, "path": path, "raw": str(data)[:1000]}
    except Exception as e:
        if path:
            for br in (branch, "main", "master"):
                raw_url = f"https://raw.githubusercontent.com/{repo}/{br}/{path}"
                try:
                    content = _http_get(raw_url, timeout=10)[:5500]
                    return {"repo": repo, "path": path, "url": f"https://github.com/{repo}/blob/{br}/{path}", "content": content}
                except Exception:
                    pass
        return {"error": str(e)[:200]}


def tool_search_arxiv(query, max_results=5):
    """Search arXiv papers on 3D graphics, simulation, and visual agents."""
    q = urllib.parse.quote(query)
    url = f"https://export.arxiv.org/api/query?search_query=all:{q}&start=0&max_results={max_results}&sortBy=relevance&sortOrder=descending"
    out = []
    try:
        xml_txt = _http_get(url, timeout=14)
        root = ET.fromstring(xml_txt)
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for entry in root.findall("a:entry", ns)[:max_results]:
            aid = (entry.findtext("a:id", "", ns) or "").strip()
            title = re.sub(r"\s+", " ", (entry.findtext("a:title", "", ns) or "").strip())
            summary = re.sub(r"\s+", " ", (entry.findtext("a:summary", "", ns) or "").strip())[:900]
            published = (entry.findtext("a:published", "", ns) or "")[:10]
            if aid:
                out.append({"title": title, "url": aid, "published": published, "abstract": summary})
    except Exception as e:
        out.append({"error": str(e)[:200]})
    return out


def _se_query_once(query, max_items):
    q = urllib.parse.quote(query)
    url = f"https://api.stackexchange.com/2.3/search/advanced?order=desc&sort=relevance&q={q}&site=blender&pagesize={max_items}&filter=withbody"
    data = json.loads(_http_get(url, timeout=12))
    out = []
    for it in data.get("items", [])[:max_items]:
        qid = it["question_id"]
        ans_url = f"https://api.stackexchange.com/2.3/questions/{qid}/answers?order=desc&sort=votes&site=blender&pagesize=2&filter=withbody"
        ans_data = json.loads(_http_get(ans_url, timeout=12))
        answers = [f"[Score {a.get('score', 0)}] " + strip_html(a.get("body", ""))[:1300] for a in ans_data.get("items", [])[:2]]
        out.append({
            "title": html.unescape(it.get("title", "")),
            "url": it.get("link", ""),
            "question": strip_html(it.get("body", ""))[:500],
            "answers": answers,
        })
    return out


def tool_search_stackexchange(query, max_items=4):
    """Search Blender StackExchange Q&A with auto-broadening fallback."""
    try:
        res = _se_query_once(query, max_items)
        if not res and len(query.split()) > 4:
            short_q = _shorten_query(query, max_terms=4)
            if short_q and short_q.lower() != query.lower():
                res = _se_query_once(short_q, max_items)
        return res
    except Exception as e:
        return [{"error": str(e)[:200]}]


def tool_read_url(url, max_chars=5000):
    """Fetch and read a web page, tutorial, blog post, or arXiv HTML paper."""
    if not (url.startswith("http://") or url.startswith("https://")):
        return {"error": "Invalid URL"}
    if is_junk_url(url):
        return {"url": url, "error": "junk/irrelevant domain (dictionary, download or store page) - not a technique source"}
    try:
        raw = _http_get(url, timeout=14)
        m = re.search(r"<main[^>]*>(.*?)</main>", raw, flags=re.S | re.I) or re.search(r"<article[^>]*>(.*?)</article>", raw, flags=re.S | re.I)
        body = strip_html(m.group(1) if m else raw)[:max_chars]
        if len(body) < 300:
            raise RuntimeError("page body too short")
        return {"url": url, "kind": classify_url(url), "content": body}
    except Exception as e:
        try:
            return relay_read_url(url, max_chars)
        except Exception as e2:
            return {"url": url, "error": (str(e) + " | relay: " + str(e2))[:200]}


SEARCH_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the open web for Cycles look-dev, volumetric shaders, physics simulations, Blender 4.5 Python workflows, and 3D VFX articles.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query string"},
                    "max_results": {"type": "integer", "default": 6},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_github",
            "description": "Search open-source GitHub repositories (use 2-4 focused keywords, e.g. 'blender geometry nodes', 'blender cycles procedural', 'blender agent').",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Concise 2-4 word GitHub repository search query"},
                    "max_repos": {"type": "integer", "default": 5},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "inspect_github_repo",
            "description": "Browse a GitHub repo directory or read a specific file (README.md, SKILL.md, prompts, Python scripts).",
            "parameters": {
                "type": "object",
                "properties": {
                    "repo": {"type": "string", "description": "owner/name"},
                    "path": {"type": "string", "description": "File or directory path inside repo (empty for root)", "default": ""},
                    "branch": {"type": "string", "default": "main"},
                },
                "required": ["repo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_arxiv",
            "description": "Search arXiv research papers on 3D agents, procedural 3D graphics, volumetric/fluid/weather simulation, and visual self-improvement.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Paper search query"},
                    "max_results": {"type": "integer", "default": 5},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_stackexchange",
            "description": "Search Blender StackExchange practitioner Q&A with top-voted answers and Python snippets.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "max_items": {"type": "integer", "default": 4},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_url",
            "description": "Fetch and read a tutorial page, blog post, arXiv page, or Blender documentation discovered during search.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "max_chars": {"type": "integer", "default": 5000},
                    "layer": {
                        "type": "string",
                        "enum": ["reality", "craft", "api"],
                        "description": "which research layer this page serves: reality (how the real thing looks/behaves), craft (how artists/studios do it), api (Blender Python/node reference)",
                    },
                },
                "required": ["url"],
            },
        },
    },
]


def _extract_urls_from_obj(obj, seen):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "url" and isinstance(v, str) and v.startswith("http"):
                seen.add(v.strip())
            else:
                _extract_urls_from_obj(v, seen)
    elif isinstance(obj, list):
        for x in obj:
            _extract_urls_from_obj(x, seen)


def _post_chat_stream(api_base, headers, body, timeout=180):
    b = dict(body)
    b["stream"] = True
    req = urllib.request.Request(api_base + "/chat/completions", data=json.dumps(b).encode(), headers=headers)
    content_parts, reason_parts = [], []
    tc_map = {}
    with urllib.request.urlopen(req, timeout=timeout) as r:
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
            c0 = (ch.get("choices") or [{}])[0]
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
    return {"choices": [{"message": msg}]}


def _post_chat(api_base, api_key, model, body, tries=20):
    headers = {
        "Authorization": "Bearer " + api_key,
        "Content-Type": "application/json",
        "User-Agent": "curl/8.7.1",
        "session_id": config.RELAY_SESSION_ID if config.is_relay(api_base) else str(uuid.uuid4()),
    }
    wait = 6
    config.require_base(api_base)
    use_stream = config.use_stream(api_base)
    for attempt in range(tries):
        try:
            if use_stream:
                return _post_chat_stream(api_base, headers, body, timeout=180)
            req = urllib.request.Request(api_base + "/chat/completions", data=json.dumps(body).encode(), headers=headers)
            with urllib.request.urlopen(req, timeout=300) as r:
                return json.load(r)
        except Exception as e:
            print(f"[agentic_search retry {attempt + 1}/{tries}] {type(e).__name__}: {str(e)[:200]}", flush=True)
            if attempt == tries - 1:
                raise
            time.sleep(wait)
            wait = min(wait * 2, 60)
