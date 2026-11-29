#!/usr/bin/env python3
"""
Argus v5 Autonomous Multi-Turn 3D-Agent Knowledge Searcher (Zero Hardcoded URL Lists, Code- & Stage-Aware).
Upgrades in v5:
- Accepts `code_context` (student script summary), `visual_quality` stage (1-5), and `rejected_cards` history.
- When `visual_quality >= 3`, shifts search focus from basic delivery to Cinema Look-Dev & Feature-VFX mastery
  (light separation / Light Path / Light Linking, volumetric atmosphere & clouds, AgX tone mapping,
  procedural weathering/occlusion shading, high-res physics secondary detail, DOF & motion blur).
- Prevents repeating rejected card directions when a previous gate round stalled.
"""
import gzip, html, json, os, re, time, urllib.error, urllib.parse, urllib.request, uuid, xml.etree.ElementTree as ET

from argus import config

UA = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
}

STOPWORDS = {
    "the", "and", "for", "with", "from", "into", "that", "this", "how", "using", "in", "on", "of", "to", "a", "an",
    "not", "realistic", "script", "python", "settings", "guide", "tutorial", "workflow", "best", "practices"
}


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


# --- Claude C1b 11-28: read budget per layer (reality / craft / api) ------------------------------------------------
# C1 found the reality layer ate the calls (new read 117 pages vs old 181) and the cards lost craft strategy. Each read
# page is assigned a layer (the model's own label if it gave one, else a URL heuristic); craft gets a guaranteed share.
_API_PAT = re.compile(r"(docs\.blender\.org/api|/api/current|bpy\.|stackexchange\.com|stackoverflow\.com|github\.com|"
                      r"raw\.githubusercontent|projects\.blender\.org|developer\.blender\.org)", re.I)
_REALITY_PAT = re.compile(r"(arxiv\.org|doi\.org|sciencedirect|springer|wiley|nature\.com|\.edu/|researchgate|"
                          r"semanticscholar|wikipedia\.org|nasa\.gov|faa\.gov|physics|journal|britannica)", re.I)
MIN_CRAFT_READS = 3
MIN_TOTAL_READS = 10
MAX_REALITY_SHARE = 4      # after this many reality pages, the budget note asks to move on


def url_layer(url, hint=""):
    h = (hint or "").strip().lower()
    if h in ("reality", "craft", "api"):
        return h
    u = (url or "").lower()
    if _API_PAT.search(u):
        return "api"
    if _REALITY_PAT.search(u):
        return "reality"
    return "craft"     # manuals (non-API), tutorials, artist breakdowns, forums, studio / SideFX docs


MIN_KEY_READS = {"reality": 2, "craft": 2}   # Claude C22 11-29: pages ABOUT THE KEY EVENT per layer, before any card


def key_terms(key_event):
    """Word stems that identify the key event (name + real-world description from the diagnosis)."""
    ke = key_event or {}
    txt = " ".join([str(ke.get("name", ""))] * 2 + [str(ke.get("real_reference", ""))])
    generic = {"real", "look", "looks", "like", "frame", "frames", "shot", "event", "under", "then", "into", "onto", "each",
               "slow", "motion", "time", "visible", "above", "below", "with", "from", "that", "this", "they", "their", "clearly", "should", "must", "more", "less", "small", "large", "very"}
    return sorted({t[:5] for t in _terms(txt) if len(t) >= 4 and t not in generic and not t.isdigit()})


def is_key_page(text, kterms):
    if not kterms:
        return False
    low = (text or "").lower()
    return sum(1 for t in kterms if t in low) >= min(2, len(kterms))


def _key_counts(read_layers, key_pages):
    return {k: sum(1 for u in key_pages if read_layers.get(u) == k) for k in ("reality", "craft", "api")}


def _budget_note(read_layers, turn, max_turns, key_pages=None):
    n = {k: sum(1 for v in read_layers.values() if v == k) for k in ("reality", "craft", "api")}
    tot = sum(n.values())
    need = []
    if key_pages is not None:
        kc = _key_counts(read_layers, key_pages)
        for lay, mn in MIN_KEY_READS.items():
            if kc[lay] < mn:
                need.append(f"KEY EVENT FIRST: read >= {mn - kc[lay]} more {lay.upper()} page(s) about the KEY EVENT itself "
                            + ("(real footage / high-speed photography / physics of exactly this event)" if lay == "reality" else
                               "(how VFX artists / studios build exactly this event: destruction / fire / fluid breakdowns, tutorials)"))
    if n["craft"] < MIN_CRAFT_READS:
        need.append(f"read >= {MIN_CRAFT_READS - n['craft']} more CRAFT pages (how professional artists / studios / tutorials / "
                    "production breakdowns / SideFX-Houdini or Blender manual workflow pages actually achieve this; read_url with layer='craft')")
    if n["reality"] >= MAX_REALITY_SHARE:
        need.append("reality budget used: no more reality pages unless a step depends on a missing physical fact")
    if tot < MIN_TOTAL_READS:
        need.append(f"read >= {MIN_TOTAL_READS - tot} more pages in total before writing cards")
    kk = "" if key_pages is None else " key-event pages: " + str(_key_counts(read_layers, key_pages)) + "."
    return (f"[read budget] turn {turn + 1}/{max_turns}; pages read: reality={n['reality']} craft={n['craft']} api={n['api']}.{kk} "
            + ("; ".join(need) if need else "budget satisfied; read more only where a planned step still lacks a source."))


def _budget_ok(read_layers, key_pages=None):
    if key_pages is not None:
        kc = _key_counts(read_layers, key_pages)
        if any(kc[k] < mn for k, mn in MIN_KEY_READS.items()):
            return False
    return (sum(1 for v in read_layers.values() if v == "craft") >= MIN_CRAFT_READS
            and len(read_layers) >= MIN_TOTAL_READS)


# --- Claude 11-27: junk-domain filter, query normalisation, relevance check -------------------------
JUNK_HOST_PAT = re.compile(r"(baike\.baidu|dictionary\.|iciba\.com|koolearn\.com|youdao\.com|zdic\.|wiktionary|"
                           r"store\.steampowered|download\.blender\.org|blendercn\.org|bllender\.com|yandex\.|xospic\.com|"
                           r"img\.hyun\.cc|softonic|filehippo|uptodown|apkpure|pinterest\.|facebook\.com|tiktok\.com)", re.I)
JUNK_PATH_PAT = re.compile(r"(/download(s)?(/|$|me)|/dict(ionary)?/|/word\?|/item/site)", re.I)


def is_junk_url(url):
    u = (url or "").lower()
    if not u.startswith("http"):
        return True
    if JUNK_HOST_PAT.search(u) or JUNK_PATH_PAT.search(u):
        return True
    if re.match(r"https?://(www\.)?blender\.org/?$", u):  # bare homepage carries no technique
        return True
    return False


def normalize_query(query):
    q = (query or "").strip()
    q = re.sub(r"\bsite\.(?=[a-z0-9-]+\.[a-z])", "site:", q, flags=re.I)   # "site.docs.blender.org" -> "site:docs.blender.org"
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
# ----------------------------------------------------------------------------------------------------


# --- Claude 11-27: real web search through the relay (Bing RSS from the CN server returns dictionary/spam pages) ---
RELAY_BASE = config.RELAY_BASE          # env ARGUS_RELAY_BASE
RELAY_ENV = str(config.SEARCH_KEY_ENV)  # env ARGUS_SEARCH_KEY_ENV
RELAY_MODEL = os.environ.get("ARGUS_SEARCH_MODEL", "gpt-6.2-astra")


def _relay_key():
    for ln in open(RELAY_ENV):
        m = re.match(r"(?:export\s+)?SUB2API_OPENAI_API_KEY=(.+)", ln.strip())
        if m:
            return m.group(1).strip().strip("\"'")
    raise RuntimeError("relay key missing")


def _relay_responses(prompt, timeout=150):
    body = {"model": RELAY_MODEL, "tools": [{"type": "web_search"}], "input": prompt}
    H = {"Authorization": "Bearer " + _relay_key(), "Content-Type": "application/json",
         "session_id": str(uuid.uuid4()), "User-Agent": "curl/8.7.1"}
    req = urllib.request.Request(config.require_base(RELAY_BASE, "ARGUS_RELAY_BASE (web search)") + "/responses", data=json.dumps(body).encode(), headers=H)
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
    prompt = (f"Web search for: {query}\nReturn ONLY a JSON array (max {max_results}) of real pages you found and opened: "
              '[{"title": ..., "url": ..., "quote": "one verbatim sentence from the page that is relevant"}]. '
              "Skip dictionary, download, store and homepage results.")
    txt, anns = _relay_responses(prompt)
    ann_urls = {a["url"].split("?utm_source")[0].rstrip("/") for a in anns}
    i, j = txt.find("["), txt.rfind("]")
    items = []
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
        out.append({"title": it.get("title", ""), "url": u, "kind": classify_url(u), "snippet": (it.get("quote") or "")[:400],
                    "seen_by_search_engine": u.rstrip("/") in ann_urls})
    if not out:
        for a in anns[:max_results]:
            u = a["url"].split("?utm_source")[0]
            if not is_junk_url(u):
                out.append({"title": a.get("title", ""), "url": u, "kind": classify_url(u), "snippet": ""})
    return out[:max_results]


def relay_read_url(url, max_chars=5000):
    prompt = (f"Open this exact page: {url}\nCopy out, VERBATIM, the passages (up to ~{max_chars} characters total) that contain the "
              "technical content (settings, values, explanations). No paraphrase, no commentary. If you cannot open it, reply CANNOT_OPEN.")
    txt, _ = _relay_responses(prompt)
    if "CANNOT_OPEN" in txt[:200] or len(txt) < 200:
        return {"url": url, "error": "could not open page (direct fetch blocked and relay could not open it)"}
    return {"url": url, "kind": classify_url(url), "content": txt[:max_chars], "via": "relay_web_search"}
# ----------------------------------------------------------------------------------------------------------------------

def tool_web_search(query, max_results=6):
    """Live open-web search via Bing RSS (tutorials, 3D agent blogs, guides, forums, docs)."""
    query = normalize_query(query)
    try:
        res = relay_web_search(query, max_results)
        if res:
            return res
    except Exception as e:
        relay_err = str(e)[:150]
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
        elif isinstance(data, dict) and data.get("download_url"):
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
    """Search arXiv papers on 3D agents, visual self-improvement, procedural 3D generation, and simulation."""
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
        answers = []
        for a in ans_data.get("items", [])[:2]:
            answers.append(f"[Score {a.get('score', 0)}] " + strip_html(a.get("body", ""))[:1300])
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
                    "layer": {"type": "string", "enum": ["reality", "craft", "api"],
                              "description": "which research layer this page serves: reality (how the real thing looks/behaves), craft (how artists/studios do it), api (Blender Python/node reference)"},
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


# --- Claude C1 11-27: per-step evidence audit ---------------------------------------------------------------
# Every `do` step must be backed by a verbatim quote (substring-verified against the text we actually fetched) that an
# independent check says supports THAT step (topic match is not enough). Unbacked steps are labelled "[starting guess]";
# numeric claims that no supporting quote contains are deleted (sentence removed) unless the text already labels them a guess.
GUESS_TAG = "[starting guess]"
_GUESS_WORDS = re.compile(r"starting guess|initial guess|estimate|tune|calibrat|e\.g\.|for example|try ", re.I)
_NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")


def _norm_txt(s):
    s = html.unescape(s or "")
    s = s.translate({0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"', 0x2013: "-", 0x2014: "-", 0x2212: "-", 0xA0: " ", 0x2026: "..."})
    s = re.sub(r"[`*_#>|\\]", " ", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def _url_key(u):
    u = (u or "").strip().split("#")[0].split("?utm_source")[0].rstrip("/").lower()
    return re.sub(r"^https?://(www\.)?", "", u)


def quote_in_page(quote, page_norm, min_len=15):
    """Verbatim check (whitespace/typography-normalised). '...' may join pieces that appear in order."""
    q = _norm_txt(quote).strip(" \"'")
    if len(q) < min_len:
        return False
    parts = [p.strip(" \"'") for p in re.split(r"\.\.\.", q) if len(p.strip(" \"'")) >= 8]
    if not parts:
        return False
    pos = 0
    for p in parts:
        k = page_norm.find(p, pos)
        if k < 0:
            return False
        pos = k + len(p)
    return True


def _nums(text):
    out = set()
    for n in _NUM_RE.findall(text or ""):
        try:
            out.add(float(n))
        except ValueError:
            pass
    return out


def _split_sentences(step):
    return [s for s in re.split(r"(?<=[.;!?])\s+(?=[A-Z(\[\"'])", step.strip()) if s.strip()]


SUPPORT_PROMPT = """You are a strict fact-checker for a Blender / VFX "skill card". The card's `do` steps are listed, followed by
verbatim quotes copied from web pages the author actually opened (already verified to be on those pages).
For EACH step:
1. `supported_by`: ids of quotes that SUPPORT the CORE of this specific step, i.e. the quote itself states the main technique,
   node / parameter / API, setting, or real-world visual/physical fact that the step's main action relies on. A quote that only
   backs a side remark or a minor sub-clause while the step's main action is unsupported does NOT count (e.g. a step "audit
   which mesh renders the stream" is not supported by "Remove all materials from the data-block"). A quote that only shows the page is about the
   same topic (e.g. "we need to achieve the perfect pour") does NOT support a step. A doc quote that names the parameter the
   step sets does support it. If no quote fits, return [].
2. `numeric_claims`: every number the step uses as a parameter value, physical quantity or fact (NOT frame numbers, list
   indices, counts of steps/objects, version numbers like "Blender 4.5", resolution of the delivery, or identifiers like
   "Material.001"). Copy each number exactly as written in the step. `kind`: "task" if the number comes from, or is derived
   by arithmetic from, the shot brief / failure text given below (frame counts, fps, shot duration, frame ranges, resolution,
   object sizes stated in the brief, e.g. "24 fps from 240 frames over 10 s"); "fact" if the step asserts it as true about the
   world or the software ("cola transmits 55% per cm", "the default is 0.5", "real streams are 4 mm thick"), "setting" if it
   is a value the student is told to use. `labelled_guess`: true if the step text itself presents that number as a starting
   guess / estimate / value to tune.
Return JSON only: {"steps": [{"step": 1, "supported_by": ["q2"], "why": "short reason", "numeric_claims": [{"value": "0.02", "kind": "setting", "labelled_guess": false}]}]}"""


def _support_check(steps, quotes, api_base, api_key, model, given_text=""):
    lines = (["SHOT BRIEF / FAILURE TEXT (numbers from here are kind \"task\"):", given_text[:3000], ""] if given_text else []) + ["STEPS:"] + [f"{i}. {s}" for i, s in enumerate(steps, 1)] + ["", "QUOTES:"]
    lines += [f"{q['id']} ({q['url']}): \"{q['quote']}\"" for q in quotes]
    body = {"model": model, "messages": [{"role": "user", "content": SUPPORT_PROMPT + "\n\n" + "\n".join(lines)}],
            "max_tokens": 6000, "response_format": {"type": "json_object"}}
    raw = (_post_chat(api_base, api_key, model, body, tries=6)["choices"][0]["message"].get("content") or "").strip()
    i, j = raw.find("{"), raw.rfind("}")
    data = json.loads(raw[i:j + 1])
    return {int(r["step"]): r for r in data.get("steps", []) if isinstance(r, dict) and str(r.get("step", "")).isdigit()}


def audit_cards_per_step(cards, read_urls, api_base, api_key, model, log_fn=print, given_text="", dropped_out=None):
    pages = {_url_key(k): (k, _norm_txt(v)) for k, v in read_urls.items()}
    # Claude C1b 11-28: numbers that come from the task / brief / failure text (frame counts, fps, durations) are not
    # world facts and must never be deleted or tagged (C1 deleted "24 fps derived from 240 frames over 10 seconds").
    given_nums = _nums(given_text)
    valid = []
    for c in cards:
        if not isinstance(c, dict):
            continue
        name = re.sub(r"[^a-z0-9-]+", "-", (c.get("name") or "").lower()).strip("-")
        steps = c.get("do")
        steps = [str(s) for s in steps] if isinstance(steps, list) else ([str(steps)] if steps else [])
        if not name or not steps or not c.get("check"):
            continue
        c["name"] = name
        c.setdefault("preserve", "Preserve working camera framing, lighting, physics simulation, and assets from the base round.")
        steps = [re.sub(r"^\s*\[?starting guess\]?\s*:?\s*", "", s, flags=re.I) for s in steps]
        quotes, rejected_quotes = [], []
        for ev in (c.get("evidence") or []):
            if not isinstance(ev, dict):
                continue
            page = pages.get(_url_key(ev.get("url", "")))
            if page and not is_junk_url(page[0]) and quote_in_page(ev.get("quote", ""), page[1]):
                quotes.append({"id": f"q{len(quotes) + 1}", "url": page[0], "quote": ev["quote"].strip(),
                               "layer": ev.get("layer", ""), "author_step": ev.get("step", ev.get("supports", ""))})
            else:
                rejected_quotes.append({"url": ev.get("url", ""), "quote": (ev.get("quote") or "")[:200],
                                        "reason": "page not read" if not page else "quote not found verbatim on page"})
        verdicts, check_status = {}, "llm_checked"
        if quotes:
            try:
                verdicts = _support_check(steps, quotes, api_base, api_key, model, given_text)
            except Exception as e:
                check_status = f"support check failed ({type(e).__name__}); only quotes the author attached to a step are used"
                for q in quotes:
                    m = re.search(r"\d+", str(q["author_step"]))
                    if m:
                        verdicts.setdefault(int(m.group()), {"supported_by": [], "numeric_claims": [], "why": "unchecked"})["supported_by"].append(q["id"])
        qmap = {q["id"]: q for q in quotes}
        new_steps, step_ev, dropped_claims, tagged_settings = [], [], [], []
        for i, s in enumerate(steps, 1):
            v = verdicts.get(i, {})
            sup = [qmap[x] for x in (v.get("supported_by") or []) if x in qmap]
            sourced = bool(sup)
            allowed = set().union(*[_nums(q["quote"]) for q in sup]) if sup else set()
            bad_fact, bad_setting = [], []
            for nc in (v.get("numeric_claims") or []):
                try:
                    val = float(str(nc.get("value", "")).strip().rstrip("%"))
                except ValueError:
                    continue
                if val in allowed or val in given_nums or nc.get("labelled_guess") or nc.get("kind") == "task":
                    continue
                (bad_fact if nc.get("kind") == "fact" else bad_setting).append(str(nc.get("value")).strip().rstrip("%"))
            def _pat(b):
                # Claude C1 11-27: not inside identifiers / enum strings ('2D', 'F1', Material.001, x2): letters,
                # digits, '_' or '.' on either side mean it is not a free-standing number
                return r"(?<![\w.])" + re.escape(b) + r"(?![\w]|\.\d)"
            # unsourced numeric FACTS: delete the sentence (in sourced and guess steps alike) unless it says it is a guess
            keep = []
            for sent in _split_sentences(s):
                hit = [b for b in bad_fact if re.search(_pat(b), sent)]
                if hit and not _GUESS_WORDS.search(sent):
                    dropped_claims.append({"step": i, "sentence": sent, "numbers": hit})
                else:
                    keep.append(sent)
            text = " ".join(keep)
            # unsourced SETTINGS inside a sourced step: keep the instruction, tag the number itself
            if sourced:
                for b in dict.fromkeys(bad_setting):
                    text, n = re.subn(_pat(b) + r"(?!\S*\s*\[starting guess\])", lambda m: m.group(0) + " " + GUESS_TAG, text, count=1)
                    if n:
                        tagged_settings.append({"step": i, "value": b})
            if not text.strip():
                continue
            if not sourced:
                text = f"{GUESS_TAG} {text}"
            new_steps.append(text)
            step_ev.append({"step": len(new_steps), "status": "sourced" if sourced else "starting_guess",
                            "quotes": [{"url": q["url"], "quote": q["quote"], "layer": q["layer"]} for q in sup],
                            "why": v.get("why", "")})
        n_src = sum(e["status"] == "sourced" for e in step_ev)
        c.update(do=new_steps, step_evidence=step_ev, dropped_numeric_claims=dropped_claims, guess_tagged_settings=tagged_settings, rejected_quotes=rejected_quotes,
                 support_check=check_status, evidence=[{"step": e["step"], **q} for e in step_ev for q in e["quotes"]])
        used = list(dict.fromkeys(q["url"] for e in step_ev for q in e["quotes"]))
        if not n_src:
            log_fn(f"  [Card Audit DROP] {name}: no step is backed by a verified, supporting quote "
                   f"(quotes verified={len(quotes)}, rejected={len(rejected_quotes)})")
            if dropped_out is not None:
                dropped_out.append({"name": name, "why": [e.get("why", "") for e in step_ev][:6]})
            continue
        c["sources"] = used[:5]
        c["source_kinds"] = sorted({classify_url(u) for u in used})
        c["grounding"] = {"steps": len(new_steps), "sourced_steps": n_src, "dropped_numeric_sentences": len(dropped_claims), "guess_tagged_settings": len(tagged_settings),
                          "quotes_verified": len(quotes), "quotes_rejected": len(rejected_quotes)}
        log_fn(f"  [Card Audit PASS] {name}: {n_src}/{len(new_steps)} steps sourced, {len(dropped_claims)} unsourced numeric-fact "
               f"sentences dropped, {len(tagged_settings)} settings tagged as guesses, quotes ok/rejected={len(quotes)}/{len(rejected_quotes)}, sources={used[:3]}")
        valid.append(c)
    return valid
# --------------------------------------------------------------------------------------------------------------

def run_agentic_search(
    task_text,
    failures,
    search_mode,
    api_base,
    api_key,
    model,
    max_tokens,
    out_dir,
    log_fn=print,
    max_turns=12,
    existing_skill_names=(),
    preserved_strengths=(),
    code_context="",
    visual_quality=1,
    rejected_cards=(),
    key_event=None,
):
    """
    Argus v5 Code- & Stage-Aware Multi-Turn 3D-Agent Knowledge Searcher:
    Researches domain-specific Cycles look-dev, physics, geometry nodes, and 3D-agent craft from mixed sources
    and distills strictly grounded, code-anchored, regression-safe candidate skill cards.
    """
    os.makedirs(out_dir, exist_ok=True)
    existing_note = (
        f"\nAlready verified skills in library (do NOT duplicate these): {list(existing_skill_names)}\n"
        if existing_skill_names
        else ""
    )
    rejected_note = (
        f"\nPreviously REJECTED candidate directions (do NOT repeat these exact approaches — try a deeper, cleaner technical mechanism instead):\n{json.dumps(list(rejected_cards)[-8:], indent=2, ensure_ascii=False)}\n"
        if rejected_cards
        else ""
    )
    preserve_note = (
        f"\nPreserved strengths from the current best round (candidate cards MUST NOT break these):\n{json.dumps(list(preserved_strengths), indent=2, ensure_ascii=False)}\n"
        if preserved_strengths
        else ""
    )
    code_note = (
        f"\nCurrent student script parameter/structure summary (anchor your surgical cards to real mechanisms in this script!):\n```python\n{code_context[:4500]}\n```\n"
        if code_context
        else ""
    )

    # Claude C22 11-29: KEY EVENT FIRST in the search itself. C11's fresh vase/campfire searches read 1 reality page (about
    # porcelain strength / forest litter, not the shatter / the flames), 11-12 API pages, and the prompt forced 3 'orthogonal'
    # cards (lighting / physics / material), so 2 of 3 cards always went to secondary looks while the key event stayed bad.
    ke = key_event if isinstance(key_event, dict) else {}
    ke_weak = bool(ke.get("weak")) and bool(ke.get("name"))
    kterms = key_terms(ke) if ke_weak else []
    ke_ids = [str(x) for x in (ke.get("failure_ids") or [])] or (["F1"] if ke_weak else [])
    key_pages = set() if ke_weak else None
    key_note = (f"""
KEY EVENT (weak in the current render — this is what the search is for): {ke.get('name')}
- frames {ke.get('frames')}; defects seen: {json.dumps(ke.get('defects') or [], ensure_ascii=False)[:900]}
- teacher's note on the real thing: {ke.get('real_reference', '')}
- failure ids about it: {ke_ids}
SEARCH ORDER FOR THE KEY EVENT (enforced in code; key-event pages are counted by their text):
  (A) REALITY of exactly this event first: what real footage / high-speed photography / physics shows (timing, gravity, how it breaks /
      burns / flows, sizes, shapes, light). At least {MIN_KEY_READS['reality']} pages.
  (B) CRAFT of exactly this event: how VFX artists / studios / tutorials build it (destruction, fracture, fire, fluid breakdowns).
      At least {MIN_KEY_READS['craft']} pages.
  (C) API: only then the Blender 4.5 implementation of the steps the craft pages describe.
CARDS: cards 1 and 2 MUST fix the key event (their `fixes` starts with one of {ke_ids}) through two DIFFERENT root-cause mechanisms
(e.g. simulation/physics vs geometry/fracture pattern vs timing/camera of the event). Card 3 may fix the key event too or the next
failure. In every key-event card, the step that carries the main mechanism must be backed by a verbatim quote from a REALITY or
CRAFT page (not only API docs); a key-event card where fewer than half of the steps are backed is sent back for re-anchoring.
""" if ke_weak else "")

    if visual_quality >= 3:
        stage_directive = """STAGE MODE = CINEMA ELEVATION (Current visual quality is already 3-4/5 — basic delivery works!).
DO NOT waste cards on generic beginner tips ("render on GPU", "save video", "add a camera") AND DO NOT waste cards on sub-threshold micro-tweaks affecting <5% of hero pixels (like faint edge bevels or subtle local fill) while macro visual bottlenecks remain!
Your mission is to bridge the FINAL GAP from "competent 3D render (3.5-4.2/5)" to "feature-film photorealistic VFX (4.5-5/5)" with BOLD, DELIVERY-SCALE VISUAL IMPACT:
- If a KEY EVENT is named below, it comes first, regardless of its pixel area. Otherwise attack the LARGEST screen-area photorealism gaps first: closing exposed straight horizon cutoffs with layered receding vistas & volumetric aerial haze, sculpting smooth featureless ground/terrain into real undulating relief with foreground anchors/boulders/drifts, replacing chunky/isolated volumes with multi-octave eroded wispy clouds/fog/halation, scaling weather/particle/fluid density & DOF bokeh/motion blur to authentic cinematic energy, and using Light Linking + AgX Medium High Contrast for dramatic warm/cool volumetric bloom.
- Every card MUST produce an unmistakable, immediately legible visual leap at 1280x720 hero camera distance — NEVER strip away natural edge masking/foliage to expose raw CG contact seams!
- Each card MUST give concrete Blender 4.5 Python API patterns, exact shader/modifier node connections, and realistic numerical parameter ranges so the student can make an unmistakable visual leap in a single gate pass!"""
    else:
        stage_directive = """STAGE MODE = FOUNDATION & PHYSICS BREAKTHROUGH (Current visual quality is <=2/5).
Focus on fixing broken delivery, unconvincing core physics/simulation, bad camera framing/scale, or crude lighting/materials using proven Blender 4.5 Python + Cycles OPTIX GPU + fast Look-Dev iteration techniques."""

    system_prompt = f"""You are the Autonomous 3D-Agent & Cinema VFX Knowledge Searcher of Argus v5 ("Self-improving Visual Agents from Knowledge of Mixed Sources").

{stage_directive}
{key_note}
Research Protocol (Claude 11-27 — the point of search is knowledge the student does NOT already have):
0. THREE LAYERS, in this order, for the top failures:
   (A) REALITY — what the real thing looks like / how it behaves (photography, optics, physics facts, e.g. how dark a thin
       stream of cola stays, how foam decays, how fur catches light). Use web_search with plain visual words.
   (B) CRAFT — how professional CG artists / commercials / VFX studios achieve that look (artist breakdowns, production
       talks, SIGGRAPH course notes, blenderartists / 80.lv / CG forums, tutorial pages).
   (C) API — only then the exact Blender 4.5 Python / node implementation (docs, StackExchange, code).
   READ BUDGET (Claude C1b 11-28, enforced in code): reality is short (1-3 pages, at most {MAX_REALITY_SHARE}); CRAFT gets at least
   {MIN_CRAFT_READS} read pages; read at least {MIN_TOTAL_READS} pages in total. Pass layer='reality'|'craft'|'api' to read_url.
   STRATEGY RULES the cards are judged on: attack the root cause, not the symptom; when one physical cause drives several
   symptoms (rotor air -> dust + grass + debris), drive them all from ONE shared field / simulation; include a decisive
   diagnostic test that separates candidate causes before the fix; scale numbers to the governing quantity with units
   (timestep / substeps from speed and cell size, texture frequency in cycles per metre of the real object, voxel size vs the
   smallest feature) instead of fixed caps.
   Use real search operators (site:docs.blender.org, not "site.docs..."). Do NOT read dictionary, download, store or
   homepage URLs. Only cite pages you actually opened with read_url / inspect_github_repo / search_stackexchange answers.
1. Search MIXED SOURCES across at least 3 distinct types (open-web Blender VFX tutorials/blogs, Blender StackExchange Q&A with concrete Python/node answers, GitHub 3D/Blender repositories, arXiv papers, official Blender 4.5 docs).
2. Use `read_url` and `inspect_github_repo` to READ real technical details, equations, node setups, and Blender 4.5 Python parameters — never stop at search snippets.
3. Anchor every card directly to the diagnosed failures (and `code_root_cause` / student script summary when provided) so applying the card causes a DRAMATIC, unmistakable visual or physical upgrade without breaking `preserved_strengths`.
4. Avoid repeating any previously rejected approach — if a subtle tweak failed to register visually, search for a cleaner, stronger, physically grounded mechanism.
5. Make the 3 candidate cards ORTHOGONAL in MECHANISM (each attacks a different root cause, so they can be combined in Consolidation).
   When a KEY EVENT is named, cards 1 and 2 both attack it (see KEY EVENT); do not spend cards on lighting / walls / floor / grading
   while the key event is weak.

When you have gathered concrete technical knowledge (typically 10-16 pages read, meeting the read budget), STOP calling tools and output ONLY a single valid JSON object with at most 3 high-impact SKILL CARDS:
{{
  "research_summary": "2-4 sentences summarizing what sources you read and the concrete Blender/VFX techniques you extracted.",
  "cards": [
    {{
      "name": "kebab-case-skill-name",
      "kind": "experience" | "tool" | "method",
      "fixes": "F_id - concise summary of the exact visual/code failure addressed",
      "when": "explicit precondition on task & initial t=0 scene state (so it never causes negative transfer)",
      "preserve": "explicit list of working scene elements (camera/lighting/physics/assets) that must NOT be broken",
      "do": [
        "Concrete step 1 with exact Blender 4.5 Python API / shader nodes / physical parameter ranges grounded in sources...",
        "Concrete step 2...",
        "Concrete step 3...",
        "Concrete step 4..."
      ],
      "check": "Concrete quantitative + high-res visual keyframe verification check (using lookdev_inspect.py) before full-sequence render",
      "sources": ["https://exact-url-you-READ-1", "https://exact-url-you-READ-2"],
      "evidence": [{{"step": 1, "url": "https://exact-url-you-READ-1", "quote": "verbatim sentence copied from that page that states what step 1 claims (>= 12 chars)", "layer": "reality|craft|api"}}]
    }}
  ]
}}
STRICT RULES (enforced in code — Claude C1 11-27):
- Every URL in `sources` MUST be a page you actually opened in this session. Never invent URLs.
- PER-STEP EVIDENCE: give one `evidence` entry per `do` step (`step` = 1-based index). Its quote must be copied VERBATIM
  from the page and must state the specific thing that step relies on (the technique, the node/parameter, the visual fact).
  A quote that only shows the page is about the same topic ("this page is about pouring") does NOT count.
  Every quote is substring-checked against the page text and then checked by an independent reviewer for support.
- A step you cannot back with such a quote must start with "[starting guess]". Unsupported steps are relabelled automatically.
- Numbers: a number counts as sourced only if it appears in that step's quote. Other numbers are starting guesses — say so.
  Numeric FACT claims about the world or the software (e.g. "cola absorbs 90% per cm", "default is 0.5") without a quote are deleted.
- A card in which NO step is supported by a quote is discarded.
- DO NOT SHORTEN THE PLAN TO FIT THE EVIDENCE. Write the COMPLETE fix (typically 4-6 `do` steps per card, each with concrete
  Blender 4.5 API names and concrete values). Evidence decides the LABEL of a step, never whether the step exists: a needed step
  without a quote stays in, starts with "[starting guess]", and still gives concrete starting values (labelled as guesses) plus
  how to tune them. Being honest about guesses is rewarded; omitting needed steps or values is not."""

    user_prompt = f"""Task being solved by the 3D student agent:
---
{task_text}
---

Current visual quality: {visual_quality}/5 | Search mode: {search_mode}
{('KEY EVENT (search for this first): ' + str(ke.get('name')) + chr(10)) if ke_weak else ''}Diagnosed failures / bottlenecks (with visual symptoms and code root causes):
{json.dumps(failures, indent=2, ensure_ascii=False)}
{preserve_note}{existing_note}{rejected_note}{code_note}
Start researching now! Keep `search_github` queries to 2-4 focused keywords, dig into Blender StackExchange / web VFX tutorials / docs / papers for concrete parameter-level recipes, and inspect actual pages before writing 3 orthogonal, high-impact cards."""

    msgs = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    trace = []
    visited_urls = set()
    read_urls = {}
    read_layers = {}       # Claude C1b 11-28: url -> reality|craft|api
    parsed = {"research_summary": "", "cards": []}
    given_text = (task_text or "") + "\n" + json.dumps(failures, ensure_ascii=False)
    state = {"turn": 0}
    hard_cap = max_turns + 8   # total model turns with tools, across research + critique phases

    def _parse(txt):
        i, j = (txt or "").find("{"), (txt or "").rfind("}")
        if i >= 0 and j > i:
            try:
                d = json.loads(txt[i:j + 1])
                if isinstance(d, dict) and isinstance(d.get("cards"), list):
                    return d
            except Exception:
                pass
        return None

    def _run_tool(tc):
        fn = tc["function"]["name"]
        try:
            args = json.loads(tc["function"].get("arguments") or "{}")
        except Exception:
            args = {}
        if not isinstance(args, dict):
            args = {}
        if fn == "web_search":
            res = tool_web_search(args.get("query", ""), int(args.get("max_results", 6)))
        elif fn == "search_github":
            res = tool_search_github(args.get("query", ""), int(args.get("max_repos", 5)))
        elif fn == "inspect_github_repo":
            res = tool_inspect_github_repo(args.get("repo", ""), args.get("path", ""), args.get("branch", "main"))
        elif fn == "search_arxiv":
            res = tool_search_arxiv(args.get("query", ""), int(args.get("max_results", 5)))
        elif fn == "search_stackexchange":
            res = tool_search_stackexchange(args.get("query", ""), int(args.get("max_items", 4)))
        elif fn == "read_url":
            res = tool_read_url(args.get("url", ""), int(args.get("max_chars", 5000)))
        else:
            res = {"error": f"Unknown tool: {fn}"}
        _extract_urls_from_obj(res, visited_urls)
        new_read = []
        if fn == "read_url" and isinstance(res, dict) and not res.get("error") and len(res.get("content", "")) > 300:
            read_urls[res["url"]] = res.get("content", "")
            new_read.append((res["url"], args.get("layer", "")))
        elif fn == "inspect_github_repo" and isinstance(res, dict) and not res.get("error") and res.get("url"):
            # Claude C1 11-27: store the RAW file text (json.dumps turned newlines into literal "\n", so verbatim quotes
            # spanning lines failed the audit) and only the page actually opened (listed sub-entries were never read).
            if res.get("content"):
                read_urls[res["url"]] = res["content"]
            else:
                read_urls.setdefault(res["url"], "\n".join(f"{e.get('path')} ({e.get('type')})" for e in res.get("entries", [])) or res.get("raw", ""))
            new_read.append((res["url"], "api"))
        elif fn == "search_stackexchange" and isinstance(res, list):
            for it in res:
                if isinstance(it, dict) and it.get("url") and it.get("answers"):
                    read_urls[it["url"]] = it.get("question", "") + "\n" + "\n".join(it["answers"])
                    new_read.append((it["url"], "api"))
        for u, hint in new_read:
            read_layers.setdefault(u, url_layer(u, hint))
            if key_pages is not None and is_key_page(read_urls.get(u, "")[:20000], kterms):
                key_pages.add(u)
        out_s = json.dumps(res, ensure_ascii=False)
        if len(out_s) > 7500:
            out_s = out_s[:7500] + "... [truncated]"
        trace.append({"turn": state["turn"], "tool": fn, "args": args, "urls_so_far": len(visited_urls),
                      "layer": read_layers.get(new_read[0][0]) if new_read else None})
        log_fn(f"  [Agentic Search t{state['turn']}] {fn}({json.dumps(args, ensure_ascii=False)[:110]}) -> total_urls={len(visited_urls)}")
        return out_s

    def _tool_phase(n_turns, phase, enforce_budget):
        """Run up to n_turns model turns with tools. Returns parsed JSON if the model wrote its cards, else None."""
        extra_budget_turns = (6 if key_pages is not None else 4) if enforce_budget else 0
        k = 0
        while k < n_turns and state["turn"] < hard_cap:
            body = {"model": model, "messages": msgs, "max_tokens": min(max_tokens, 16000), "tools": SEARCH_TOOLS}
            msg = _post_chat(api_base, api_key, model, body)["choices"][0]["message"]
            keep = {kk: v for kk, v in msg.items() if kk in ("role", "content", "tool_calls", "reasoning_content") and v is not None}
            keep["role"] = "assistant"
            msgs.append(keep)
            tcs = msg.get("tool_calls") or []
            k += 1
            state["turn"] += 1
            if not tcs:
                if enforce_budget and not _budget_ok(read_layers, key_pages) and extra_budget_turns > 0:
                    # read budget not met: the model wanted to stop early -> give it more turns, aimed at the craft layer
                    extra_budget_turns -= 1
                    n_turns += 1
                    msgs.append({"role": "user", "content": "Not yet. " + _budget_note(read_layers, state["turn"], hard_cap, key_pages)
                                 + " Keep researching with tools; write the cards only after the budget is met."})
                    log_fn(f"  [Read Budget] {phase}: model stopped early, budget not met -> extra turn")
                    continue
                d = _parse(msg.get("content") or "")
                if d is not None:
                    return d
                msgs.append({"role": "user", "content": "Please output strictly valid JSON with keys `research_summary` and `cards`."})
                continue
            for tc in tcs:
                out_s = _run_tool(tc)
                msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": out_s})
            # budget note goes with the turn's last tool result (user turns between tool results are not allowed)
            msgs[-1]["content"] += "\n" + _budget_note(read_layers, state["turn"], hard_cap, key_pages)
        return None

    def _final_json(instruction):
        msgs.append({"role": "user", "content": instruction})
        body = {"model": model, "messages": msgs, "max_tokens": min(max_tokens, 16000), "response_format": {"type": "json_object"}}
        for _ in range(2):
            raw_txt = (_post_chat(api_base, api_key, model, body)["choices"][0]["message"].get("content") or "").strip()
            d = _parse(raw_txt)
            if d is not None:
                msgs.append({"role": "assistant", "content": raw_txt})
                return d
            body["messages"] = msgs + [{"role": "user", "content": "Return strictly valid JSON with `research_summary` and `cards`."}]
        return None

    wrap_up = lambda: ("Wrap up your research now. Output ONLY the final valid JSON object with `research_summary` and `cards` "
                       f"(at most 3 orthogonal, high-impact cards). Only cite pages you actually READ: {sorted(read_urls)[:30]}. "
                       "One verbatim evidence quote PER `do` step (with its 1-based `step` index) that states what that step relies on; "
                       "steps without such a quote must start with '[starting guess]'. Do not drop or shorten steps for lack of a quote: "
                       "give the complete 4-6 step plan per card with concrete API names and values (unsourced values labelled as starting guesses).")

    # Phase 1: research (read budget enforced: craft share guaranteed, minimum page count)
    draft = _tool_phase(max_turns - 1, "research", enforce_budget=True)
    if draft is None:
        draft = _final_json(wrap_up())
    parsed = draft or {"research_summary": "", "cards": []}

    # Phase 2 (Claude C1b 11-28): plan critique. The model criticises its own cards against the defect and rewrites once.
    # If the cards are thin (many steps without a verbatim quote from a read page), it may read more pages first.
    critique_info = {}
    if parsed.get("cards"):
        pages_norm = {_url_key(k): _norm_txt(v) for k, v in read_urls.items()}
        n_steps, unbacked = 0, []
        for ci, c in enumerate(parsed["cards"][:3], 1):
            if not isinstance(c, dict):
                continue
            steps = c.get("do") if isinstance(c.get("do"), list) else []
            ok_steps = set()
            for ev in (c.get("evidence") or []):
                if isinstance(ev, dict):
                    pg = pages_norm.get(_url_key(ev.get("url", "")))
                    m = re.search(r"\d+", str(ev.get("step", "")))
                    if pg and m and quote_in_page(ev.get("quote", ""), pg):
                        ok_steps.add(int(m.group()))
            # Claude C1b 11-28: verbatim is not enough (GPU run: 0/12 'unbacked' here, then the audit dropped the
            # downwash card because no quote supported a step). Run the same support checker the audit uses.
            verd = {}
            vq = [{"id": f"q{k + 1}", "url": ev.get("url", ""), "quote": ev.get("quote", "")}
                  for k, ev in enumerate(e for e in (c.get("evidence") or []) if isinstance(e, dict))
                  if pages_norm.get(_url_key(ev.get("url", ""))) and quote_in_page(ev.get("quote", ""), pages_norm[_url_key(ev.get("url", ""))])]
            if vq and steps:
                try:
                    verd = _support_check([str(x) for x in steps], vq, api_base, api_key, model, given_text)
                    ok_steps = {i for i, r in verd.items() if r.get("supported_by")}
                except Exception:
                    pass
            for si, st in enumerate(steps, 1):
                n_steps += 1
                if si not in ok_steps:
                    why = (verd.get(si) or {}).get("why", "")
                    unbacked.append(f"card {ci} step {si}: {str(st)[:150]}" + (f"  [checker: {why[:120]}]" if why else ""))
            if steps and not (ok_steps & set(range(1, len(steps) + 1))):
                unbacked.append(f"card {ci} WILL BE DISCARDED unless at least one step gets a quote that supports its core action")
        thin = n_steps == 0 or len(unbacked) / max(n_steps, 1) > 0.35 or len(read_urls) < MIN_TOTAL_READS
        n_extra = 4 if thin else 1
        crit = f"""PLAN CRITIQUE TURN. Before your cards are audited, criticise them hard against the diagnosed defect(s), then rewrite them once.
Check each card and write the critique in 6-10 short lines (plain text, before any tool call or JSON):
1. ROOT CAUSE: does every step attack the root cause of the defect, or does it only mask the symptom (grading, lights, blur, opacity tricks)?
2. ONE MECHANISM: if the defect has several symptoms (e.g. dust, grass and debris all reacting to rotor air), are they driven by ONE shared
   physical cause / field / simulation instead of separate hand-tuned patches? Cards that patch symptoms independently are weaker.
3. DECISIVE TEST: is there a diagnostic test that tells apart the candidate causes BEFORE the fix (e.g. paint the material magenta to see which
   mesh renders the stream; bake with blur off to see whether gaps exist in the sim)? Add one if missing.
4. NUMBERS: does every value have a unit and is it SCALED to the governing quantity rather than a fixed cap? Timesteps / substeps from speed x dt / cell
   size (CFL), texture frequencies in cycles per metre relative to the real object size, voxel size relative to the smallest feature, masses from
   density x volume. Replace bare magic numbers with the formula plus a starting value.
5. REAL APPEARANCE: does the target look match what the reality pages say the real thing looks like?
6. API: are all Blender 4.5 names ones you saw in a doc page or are sure of? Mark doubtful ones.
{('7. KEY EVENT: do cards 1 and 2 both attack the key event (' + str(ke.get('name')) + ') by different mechanisms, and does what they produce match the REALITY pages about it? If not, rewrite them.' + chr(10)) if ke_weak else ''}Steps that still have NO verbatim quote from a page you read ({len(unbacked)} of {n_steps}):
{chr(10).join(unbacked[:14]) or '(none)'}
You may call tools for up to {n_extra} more turn(s) to read pages that would back or correct these steps (prefer CRAFT pages: artist
breakdowns, production talks, tutorials, studio docs; then exact API docs). Then output the REWRITTEN, complete JSON object (same schema,
per-step evidence, unsourced steps start with '[starting guess]', complete 4-6 step plans, at most 3 cards)."""
        msgs.append({"role": "user", "content": crit})
        n_read0 = len(read_urls)
        rewritten = _tool_phase(n_extra, "critique", enforce_budget=False)
        if rewritten is None:
            rewritten = _final_json("Now output ONLY the rewritten final JSON object. " + wrap_up())
        critique_text = next((m.get("content") for m in msgs[::-1] if m.get("role") == "assistant" and m.get("content")
                              and not m.get("content", "").lstrip().startswith("{")), "")
        critique_info = {"thin": thin, "unbacked_before": len(unbacked), "steps_before": n_steps, "extra_turns": n_extra,
                         "pages_read_in_critique": len(read_urls) - n_read0, "rewritten": bool(rewritten and rewritten.get("cards")),
                         "critique_text": (critique_text or "")[:3000]}
        log_fn(f"  [Plan Critique] thin={thin} unbacked={len(unbacked)}/{n_steps} extra_reads={len(read_urls) - n_read0} "
               f"rewritten={critique_info['rewritten']}")
        if rewritten and rewritten.get("cards"):
            parsed = rewritten

    # Claude C1 11-27: API repair turn. In the blind comparison the decisive faults were invented Blender names
    # (mesh_concavity_* for mesh_concave_*, enum 'FINAL', missing sockets) and misused properties (noise_scale as a size
    # control). Check names against the real Blender 4.5 RNA and show the model the official descriptions; one extra call.
    try:
        from argus.search import api_check
        rp = api_check.repair_prompt((parsed.get("cards") or [])[:3]) if parsed.get("cards") else None
        if rp:
            msgs.append({"role": "user", "content": rp})
            body = {"model": model, "messages": msgs, "max_tokens": min(max_tokens, 16000), "response_format": {"type": "json_object"}}
            raw_txt = (_post_chat(api_base, api_key, model, body)["choices"][0]["message"].get("content") or "").strip()
            i, j = raw_txt.find("{"), raw_txt.rfind("}")
            fixed = json.loads(raw_txt[i:j + 1])
            if isinstance(fixed.get("cards"), list) and fixed["cards"]:
                parsed = fixed
                log_fn(f"  [API Repair] cards revised after Blender 4.5 RNA check ({rp.count(chr(10))} lines of findings)")
    except Exception as e:
        log_fn(f"  [API Repair] skipped: {type(e).__name__}: {str(e)[:120]}")
    dropped = []
    valid_cards = audit_cards_per_step((parsed.get("cards") or [])[:3], read_urls, api_base, api_key, model, log_fn,
                                       given_text=given_text, dropped_out=dropped)

    def _key_check(c):
        """Claude C22 11-29: is this a key-event card, and is its mechanism backed by reality/craft quotes?"""
        txt = f"{c.get('fixes', '')} {c.get('name', '')}"
        is_key = ke_weak and (any(re.search(r"\b" + re.escape(i) + r"\b", str(c.get("fixes", ""))) for i in ke_ids)
                              or is_key_page(txt, kterms))
        g = c.get("grounding") or {}
        frac = g.get("sourced_steps", 0) / max(1, g.get("steps", 1))
        lays = {read_layers.get(q.get("url"), url_layer(q.get("url", ""))) for e in (c.get("step_evidence") or []) for q in e.get("quotes", [])}
        strong = frac >= 0.5 and bool(lays & {"reality", "craft"})
        c["key_event_card"] = bool(is_key)
        c["key_grounding"] = {"sourced_fraction": round(frac, 2), "layers": sorted(x for x in lays if x), "ok": strong}
        return is_key, strong, frac, lays

    if ke_weak:
        keep = []
        for c in valid_cards:
            is_key, strong, frac, lays = _key_check(c)
            if is_key and not strong:
                dropped.append({"name": c["name"], "why": [f"KEY-EVENT card: only {frac:.0%} of steps backed by a supporting quote and "
                                                          f"quote layers {sorted(x for x in lays if x)}; needs >= 50% and the main mechanism "
                                                          "backed by a REALITY or CRAFT page about the key event"], "_card": c})
                log_fn(f"  [Key Grounding] {c['name']}: {frac:.0%} sourced, layers={sorted(x for x in lays if x)} -> re-anchor")
            else:
                keep.append(c)
        valid_cards = keep
    # Claude C1b 11-28: a dropped card is often the one that attacks the main defect. One re-anchoring turn: the model
    # sees the checker's reasons and may re-quote from pages it READ (or rewrite a step to what a source really says).
    rescue_info = []
    if dropped:
        names = {d["name"] for d in dropped}
        try:
            d = _final_json(
                "AUDIT RESULT: these cards were DISCARDED (reasons in `why`; usually no `do` step had a quote that supports its core action): "
                + json.dumps([{k: v for k, v in x.items() if k != "_card"} for x in dropped], ensure_ascii=False)[:2500]
                + "\nFor each discarded card, output it again (same name) with evidence re-anchored: for each step copy a verbatim "
                "sentence from a page you READ that states the step's main technique / parameter / fact, or rewrite the step so it "
                "does what a read source actually says. Keep steps without support, labelled '[starting guess]'. Output ONLY JSON "
                f"{{\"cards\": [...]}} containing just these cards. Pages you read: {sorted(read_urls)[:30]}")
            again = [c for c in ((d or {}).get("cards") or []) if isinstance(c, dict)
                     and re.sub(r"[^a-z0-9-]+", "-", (c.get("name") or "").lower()).strip("-") in names][:3]
            if again:
                rescued = audit_cards_per_step(again, read_urls, api_base, api_key, model, log_fn, given_text=given_text)
                rescue_info = [c["name"] for c in rescued]
                valid_cards += rescued[:max(0, 3 - len(valid_cards))]
            log_fn(f"  [Card Rescue] dropped={sorted(names)} rescued={rescue_info}")
        except Exception as e:
            log_fn(f"  [Card Rescue] skipped: {type(e).__name__}: {str(e)[:120]}")
    if ke_weak:
        # a key-event card that is still thin after re-anchoring is kept (flagged) rather than leaving the key event without
        # any card; ordering puts well-grounded key-event cards first, so they are gated in the first batch
        have = {c["name"] for c in valid_cards}
        for x in dropped:
            if x.get("_card") is not None and x["name"] not in have and len(valid_cards) < 3:
                valid_cards.append(x["_card"])
        for c in valid_cards:
            _key_check(c)
        valid_cards.sort(key=lambda c: (not c.get("key_event_card"), not (c.get("key_grounding") or {}).get("ok")))
        log_fn(f"  [Key Event] '{ke.get('name')}': key pages read {_key_counts(read_layers, key_pages)}; cards = "
               + str([(c['name'], 'KEY' if c.get('key_event_card') else 'other', (c.get('key_grounding') or {}).get('sourced_fraction')) for c in valid_cards]))
    try:
        from argus.search import api_check
        api_check.check_cards(valid_cards, log_fn)   # leftovers: auto-correct unambiguous names, tag the rest in the step text
    except Exception as e:
        log_fn(f"  [API Check] skipped: {type(e).__name__}: {str(e)[:120]}")

    kind_counts = {}
    for u in visited_urls:
        k = classify_url(u)
        kind_counts[k] = kind_counts.get(k, 0) + 1

    summary = {
        "research_summary": parsed.get("research_summary", ""),
        "visual_quality_stage": visual_quality,
        "tool_calls": len(trace),
        "visited_urls_count": len(visited_urls),
        "visited_source_kinds": kind_counts,
        "visited_urls": sorted(visited_urls),
        "read_urls": sorted(read_urls),
        "read_layers": read_layers,
        "read_layer_counts": {k: sum(1 for v in read_layers.values() if v == k) for k in ("reality", "craft", "api")},
        "plan_critique": critique_info,
        "key_event": ke if ke_weak else None,
        "key_pages": sorted(key_pages) if key_pages is not None else None,
        "card_rescue": {"dropped": [d["name"] for d in dropped], "rescued": rescue_info},
        "junk_visited": sorted(u for u in visited_urls if is_junk_url(u)),
        "trace": trace,
        "cards": valid_cards,
    }
    open(os.path.join(out_dir, "agentic_search_trace.json"), "w").write(json.dumps(summary, indent=2, ensure_ascii=False))
    open(os.path.join(out_dir, "candidates.json"), "w").write(json.dumps(valid_cards, indent=2, ensure_ascii=False))
    log_fn(f"Agentic 3D-Agent Search finished: {len(trace)} tool calls, {len(visited_urls)} real URLs across {kind_counts}, {len(valid_cards)} audited cards.")
    return valid_cards
