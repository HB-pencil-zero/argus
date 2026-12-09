"""Per-step verbatim quote verification, numeric-claim filtering, and skill-card evidence audit."""
import html
import json
import re

from argus.search.http_fetch import _post_chat, classify_url, is_junk_url

GUESS_TAG = "[starting guess]"
_GUESS_WORDS = re.compile(r"starting guess|initial guess|estimate|tune|calibrat|e\.g\.|for example|try ", re.I)
_NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")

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


def _support_check(steps, quotes, api_base, api_key, model, given_text=""):
    lines = (["SHOT BRIEF / FAILURE TEXT (numbers from here are kind \"task\"):", given_text[:3000], ""] if given_text else [])
    lines += ["STEPS:"] + [f"{i}. {s}" for i, s in enumerate(steps, 1)] + ["", "QUOTES:"]
    lines += [f"{q['id']} ({q['url']}): \"{q['quote']}\"" for q in quotes]
    body = {
        "model": model,
        "messages": [{"role": "user", "content": SUPPORT_PROMPT + "\n\n" + "\n".join(lines)}],
        "max_tokens": 6000,
        "response_format": {"type": "json_object"},
    }
    raw = (_post_chat(api_base, api_key, model, body, tries=6)["choices"][0]["message"].get("content") or "").strip()
    i, j = raw.find("{"), raw.rfind("}")
    data = json.loads(raw[i:j + 1])
    return {int(r["step"]): r for r in data.get("steps", []) if isinstance(r, dict) and str(r.get("step", "")).isdigit()}


def _verify_quotes(evidence_list, pages):
    quotes, rejected_quotes = [], []
    for ev in (evidence_list or []):
        if not isinstance(ev, dict):
            continue
        page = pages.get(_url_key(ev.get("url", "")))
        if page and not is_junk_url(page[0]) and quote_in_page(ev.get("quote", ""), page[1]):
            quotes.append({
                "id": f"q{len(quotes) + 1}",
                "url": page[0],
                "quote": ev["quote"].strip(),
                "layer": ev.get("layer", ""),
                "author_step": ev.get("step", ev.get("supports", "")),
            })
        else:
            rejected_quotes.append({
                "url": ev.get("url", ""),
                "quote": (ev.get("quote") or "")[:200],
                "reason": "page not read" if not page else "quote not found verbatim on page",
            })
    return quotes, rejected_quotes


def _num_pattern(value):
    # Exclude digits embedded inside enum strings or identifiers such as '2D', 'F1', Material.001, x2.
    return r"(?<![\w.])" + re.escape(value) + r"(?![\w]|\.\d)"


def _filter_step_numbers(step_text, step_idx, verdict, sup, given_nums, dropped_claims, tagged_settings):
    allowed = set().union(*[_nums(q["quote"]) for q in sup]) if sup else set()
    bad_fact, bad_setting = [], []
    for nc in (verdict.get("numeric_claims") or []):
        try:
            val = float(str(nc.get("value", "")).strip().rstrip("%"))
        except ValueError:
            continue
        if val in allowed or val in given_nums or nc.get("labelled_guess") or nc.get("kind") == "task":
            continue
        (bad_fact if nc.get("kind") == "fact" else bad_setting).append(str(nc.get("value")).strip().rstrip("%"))

    keep = []
    for sent in _split_sentences(step_text):
        hit = [b for b in bad_fact if re.search(_num_pattern(b), sent)]
        if hit and not _GUESS_WORDS.search(sent):
            dropped_claims.append({"step": step_idx, "sentence": sent, "numbers": hit})
        else:
            keep.append(sent)
    text = " ".join(keep)
    if sup:
        for b in dict.fromkeys(bad_setting):
            text, n = re.subn(_num_pattern(b) + r"(?!\S*\s*\[starting guess\])", lambda m: m.group(0) + " " + GUESS_TAG, text, count=1)
            if n:
                tagged_settings.append({"step": step_idx, "value": b})
    return text


def audit_cards_per_step(cards, read_urls, api_base, api_key, model, log_fn=print, given_text="", dropped_out=None, support_check_fn=None):
    """Audit each card step for verbatim quote support and remove/tag unsourced numeric claims."""
    pages = {_url_key(k): (k, _norm_txt(v)) for k, v in read_urls.items()}
    given_nums = _nums(given_text)
    checker = support_check_fn or _support_check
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
        quotes, rejected_quotes = _verify_quotes(c.get("evidence"), pages)

        verdicts, check_status = {}, "llm_checked"
        if quotes:
            try:
                verdicts = checker(steps, quotes, api_base, api_key, model, given_text)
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
            text = _filter_step_numbers(s, i, v, sup, given_nums, dropped_claims, tagged_settings)
            if not text.strip():
                continue
            if not sourced:
                text = f"{GUESS_TAG} {text}"
            new_steps.append(text)
            step_ev.append({
                "step": len(new_steps),
                "status": "sourced" if sourced else "starting_guess",
                "quotes": [{"url": q["url"], "quote": q["quote"], "layer": q["layer"]} for q in sup],
                "why": v.get("why", ""),
            })

        n_src = sum(e["status"] == "sourced" for e in step_ev)
        c.update(
            do=new_steps,
            step_evidence=step_ev,
            dropped_numeric_claims=dropped_claims,
            guess_tagged_settings=tagged_settings,
            rejected_quotes=rejected_quotes,
            support_check=check_status,
            evidence=[{"step": e["step"], **q} for e in step_ev for q in e["quotes"]],
        )
        used = list(dict.fromkeys(q["url"] for e in step_ev for q in e["quotes"]))
        if not n_src:
            log_fn(f"  [Card Audit DROP] {name}: no step is backed by a verified, supporting quote (quotes verified={len(quotes)}, rejected={len(rejected_quotes)})")
            if dropped_out is not None:
                dropped_out.append({"name": name, "why": [e.get("why", "") for e in step_ev][:6]})
            continue
        c["sources"] = used[:5]
        c["source_kinds"] = sorted({classify_url(u) for u in used})
        c["grounding"] = {
            "steps": len(new_steps),
            "sourced_steps": n_src,
            "dropped_numeric_sentences": len(dropped_claims),
            "guess_tagged_settings": len(tagged_settings),
            "quotes_verified": len(quotes),
            "quotes_rejected": len(rejected_quotes),
        }
        log_fn(
            f"  [Card Audit PASS] {name}: {n_src}/{len(new_steps)} steps sourced, {len(dropped_claims)} unsourced numeric-fact "
            f"sentences dropped, {len(tagged_settings)} settings tagged as guesses, quotes ok/rejected={len(quotes)}/{len(rejected_quotes)}, sources={used[:3]}"
        )
        valid.append(c)
    return valid
