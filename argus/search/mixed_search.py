#!/usr/bin/env python3
"""
Argus Mixed-Source Knowledge Retriever:
Queries real external mixed sources without any teacher reference leak:
  1) Official Blender 4.5 Documentation (docs.blender.org)
  2) Q&A / Practitioner Forums (Blender StackExchange API with full accepted/top answer bodies)
  3) Open-Source Code Repositories (GitHub Repositories API + README / Python source snippets)
  4) Optional Codex Web Search bridge (papers, blogs, studio write-ups)
"""
import gzip, html, json, os, re, subprocess, sys, urllib.parse, urllib.request

UA = {"User-Agent": "Mozilla/5.0 ArgusSelfImprovingAgent/1.0"}

def _get(url, timeout=12):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        if r.info().get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
        return raw.decode("utf-8", errors="ignore")

def strip_html(text):
    text = re.sub(r"<pre><code>(.*?)</code></pre>", lambda m: "\n```python\n" + html.unescape(m.group(1)) + "\n```\n", text, flags=re.S)
    text = re.sub(r"<code>(.*?)</code>", lambda m: "`" + html.unescape(m.group(1)) + "`", text, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"[ \t]+", " ", text).strip()

def search_stackexchange(query, max_items=4):
    q = urllib.parse.quote(query)
    url = f"https://api.stackexchange.com/2.3/search/advanced?order=desc&sort=relevance&q={q}&site=blender&pagesize={max_items}&filter=withbody"
    out = []
    try:
        data = json.loads(_get(url))
        for it in data.get("items", [])[:max_items]:
            qid = it["question_id"]
            ans_url = f"https://api.stackexchange.com/2.3/questions/{qid}/answers?order=desc&sort=votes&site=blender&pagesize=2&filter=withbody"
            ans_data = json.loads(_get(ans_url))
            answers = []
            for a in ans_data.get("items", [])[:2]:
                answers.append(f"[Score {a.get('score', 0)}] " + strip_html(a.get("body", ""))[:1400])
            out.append({
                "kind": "Q&A (Blender StackExchange)",
                "title": html.unescape(it.get("title", "")),
                "url": it.get("link", ""),
                "question": strip_html(it.get("body", ""))[:700],
                "answers": answers,
            })
    except Exception as e:
        out.append({"kind": "Q&A error", "error": str(e)})
    return out

def search_github_repos(query, max_repos=3):
    q = urllib.parse.quote(query)
    url = f"https://api.github.com/search/repositories?q={q}&sort=stars&order=desc&per_page={max_repos}"
    out = []
    try:
        data = json.loads(_get(url))
        for repo in data.get("items", [])[:max_repos]:
            full = repo["full_name"]
            branch = repo.get("default_branch", "main")
            readme = ""
            for rn in ("README.md", "readme.md"):
                try:
                    readme = _get(f"https://raw.githubusercontent.com/{full}/{branch}/{rn}", timeout=8)[:1500]
                    break
                except Exception:
                    pass
            # Also try listing top-level .py files via contents API
            py_snippets = []
            try:
                tree = json.loads(_get(f"https://api.github.com/repos/{full}/contents", timeout=8))
                for f in tree:
                    if isinstance(f, dict) and f.get("name", "").endswith(".py") and f.get("download_url"):
                        code = _get(f["download_url"], timeout=8)[:1800]
                        py_snippets.append((f["name"], code))
                        if len(py_snippets) >= 2:
                            break
            except Exception:
                pass
            out.append({
                "kind": "Code Repository (GitHub)",
                "title": full,
                "url": repo.get("html_url", ""),
                "stars": repo.get("stargazers_count", 0),
                "description": repo.get("description") or "",
                "readme_excerpt": readme,
                "py_files": py_snippets,
            })
    except Exception as e:
        out.append({"kind": "GitHub error", "error": str(e)})
    return out

BLENDER_DOC_PATHS = {
    "fluid_domain": "https://docs.blender.org/manual/en/latest/physics/fluid/type/domain/settings.html",
    "fluid_liquid": "https://docs.blender.org/manual/en/latest/physics/fluid/type/domain/liquid/index.html",
    "fluid_mesh": "https://docs.blender.org/manual/en/latest/physics/fluid/type/domain/liquid/mesh.html",
    "fluid_flow": "https://docs.blender.org/manual/en/latest/physics/fluid/type/flow.html",
    "fluid_effector": "https://docs.blender.org/manual/en/latest/physics/fluid/type/effector.html",
    "principled_bsdf": "https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/principled.html",
    "hair_curves": "https://docs.blender.org/manual/en/latest/modeling/curves/primitives.html",
    "particles": "https://docs.blender.org/manual/en/latest/physics/particles/emitter/physics/newtonian.html",
    "ocean_modifier": "https://docs.blender.org/manual/en/latest/modeling/modifiers/physics/ocean.html",
    "volume_scatter": "https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/volume_principled.html",
}

def fetch_blender_docs(keys):
    out = []
    for k in keys:
        u = BLENDER_DOC_PATHS.get(k) if k in BLENDER_DOC_PATHS else (k if k.startswith("https://docs.blender.org/") else None)
        if not u:
            continue
        try:
            raw = _get(u, timeout=10)
            m = re.search(r"<main[^>]*>(.*?)</main>", raw, flags=re.S) or re.search(r"<article[^>]*>(.*?)</article>", raw, flags=re.S)
            body = strip_html(m.group(1) if m else raw)[:2200]
            out.append({"kind": "Official Docs (Blender Manual)", "url": u, "excerpt": body})
        except Exception as e:
            out.append({"kind": "Docs error", "url": u, "error": str(e)})
    return out

def search_all(se_queries, gh_queries=(), doc_keys=()):
    bundle = {"official_docs": fetch_blender_docs(doc_keys), "qa_forums": [], "code_repos": []}
    for q in se_queries:
        bundle["qa_forums"].extend(search_stackexchange(q, max_items=3))
    for q in gh_queries:
        bundle["code_repos"].extend(search_github_repos(q, max_repos=2))
    return bundle

if __name__ == "__main__":
    q = sys.argv[1] if len(sys.argv) > 1 else "mantaflow liquid effector leak"
    res = search_all([q], ["blender mantaflow python"], ["fluid_flow", "fluid_effector"])
    print(json.dumps(res, indent=2, ensure_ascii=False)[:2500])
