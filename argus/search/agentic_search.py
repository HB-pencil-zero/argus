#!/usr/bin/env python3
"""
Argus Autonomous Multi-Turn 3D-Agent Knowledge Searcher (Code- & Stage-Aware).
- Accepts `code_context` (student script summary), `visual_quality` stage (1-5), and `rejected_cards` history.
- When `visual_quality >= 3`, shifts search focus from basic delivery to Cinema Look-Dev & Feature-VFX craft.
- Prevents repeating rejected card directions when a previous gate round stalled.
"""
import json
import os
import re

from argus.search import card_audit, http_fetch
from argus.search.card_audit import (
    GUESS_TAG,
    SUPPORT_PROMPT,
    _norm_txt,
    _nums,
    _split_sentences,
    _support_check,
    _url_key,
    quote_in_page,
)
from argus.search.http_fetch import (
    JUNK_HOST_PAT,
    JUNK_PATH_PAT,
    RELAY_BASE,
    RELAY_ENV,
    RELAY_MODEL,
    SEARCH_TOOLS,
    STOPWORDS,
    UA,
    _extract_urls_from_obj,
    _gh_query_once,
    _http_get,
    _post_chat,
    _post_chat_stream,
    _relay_key,
    _relay_responses,
    _se_query_once,
    _shorten_query,
    _terms,
    classify_url,
    is_junk_url,
    is_relevant,
    normalize_query,
    relay_read_url,
    relay_web_search,
    strip_html,
    tool_inspect_github_repo,
    tool_read_url,
    tool_search_arxiv,
    tool_search_github,
    tool_search_stackexchange,
    tool_web_search,
    url_layer,
)

MIN_CRAFT_READS = 3
MIN_TOTAL_READS = 10
MAX_REALITY_SHARE = 4
MIN_KEY_READS = {"reality": 2, "craft": 2}


def audit_cards_per_step(cards, read_urls, api_base, api_key, model, log_fn=print, given_text="", dropped_out=None, support_check_fn=None):
    """Delegate per-step auditing while honoring monkeypatches on agentic_search._support_check."""
    return card_audit.audit_cards_per_step(
        cards, read_urls, api_base, api_key, model,
        log_fn=log_fn, given_text=given_text, dropped_out=dropped_out,
        support_check_fn=support_check_fn or _support_check,
    )


def key_terms(key_event):
    """Word stems that identify the key event (name + real-world description from the diagnosis)."""
    ke = key_event or {}
    txt = " ".join([str(ke.get("name", ""))] * 2 + [str(ke.get("real_reference", ""))])
    generic = {
        "real", "look", "looks", "like", "frame", "frames", "shot", "event", "under", "then", "into", "onto", "each",
        "slow", "motion", "time", "visible", "above", "below", "with", "from", "that", "this", "they", "their",
        "clearly", "should", "must", "more", "less", "small", "large", "very",
    }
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
                need.append(
                    f"KEY EVENT FIRST: read >= {mn - kc[lay]} more {lay.upper()} page(s) about the KEY EVENT itself "
                    + ("(real footage / high-speed photography / physics of exactly this event)" if lay == "reality" else
                       "(how VFX artists / studios build exactly this event: destruction / fire / fluid breakdowns, tutorials)")
                )
    if n["craft"] < MIN_CRAFT_READS:
        need.append(
            f"read >= {MIN_CRAFT_READS - n['craft']} more CRAFT pages (how professional artists / studios / tutorials / "
            "production breakdowns / SideFX-Houdini or Blender manual workflow pages actually achieve this; read_url with layer='craft')"
        )
    if n["reality"] >= MAX_REALITY_SHARE:
        need.append("reality budget used: no more reality pages unless a step depends on a missing physical fact")
    if tot < MIN_TOTAL_READS:
        need.append(f"read >= {MIN_TOTAL_READS - tot} more pages in total before writing cards")
    kk = "" if key_pages is None else " key-event pages: " + str(_key_counts(read_layers, key_pages)) + "."
    return (
        f"[read budget] turn {turn + 1}/{max_turns}; pages read: reality={n['reality']} craft={n['craft']} api={n['api']}.{kk} "
        + ("; ".join(need) if need else "budget satisfied; read more only where a planned step still lacks a source.")
    )


def _budget_ok(read_layers, key_pages=None):
    if key_pages is not None:
        kc = _key_counts(read_layers, key_pages)
        if any(kc[k] < mn for k, mn in MIN_KEY_READS.items()):
            return False
    return sum(1 for v in read_layers.values() if v == "craft") >= MIN_CRAFT_READS and len(read_layers) >= MIN_TOTAL_READS


def _build_prompts(task_text, failures, search_mode, existing_skill_names, preserved_strengths, code_context, visual_quality, rejected_cards, ke, ke_weak, ke_ids):
    existing_note = f"\nAlready verified skills in library (do NOT duplicate these): {list(existing_skill_names)}\n" if existing_skill_names else ""
    rejected_note = (
        f"\nPreviously REJECTED candidate directions (do NOT repeat these exact approaches — try a deeper, cleaner technical mechanism instead):\n{json.dumps(list(rejected_cards)[-8:], indent=2, ensure_ascii=False)}\n"
        if rejected_cards else ""
    )
    preserve_note = (
        f"\nPreserved strengths from the current best round (candidate cards MUST NOT break these):\n{json.dumps(list(preserved_strengths), indent=2, ensure_ascii=False)}\n"
        if preserved_strengths else ""
    )
    code_note = (
        f"\nCurrent student script parameter/structure summary (anchor your surgical cards to real mechanisms in this script!):\n```python\n{code_context[:4500]}\n```\n"
        if code_context else ""
    )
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

    system_prompt = f"""You are the Autonomous 3D-Agent & Cinema VFX Knowledge Searcher of Argus ("Self-improving Visual Agents from Knowledge of Mixed Sources").

{stage_directive}
{key_note}
Research Protocol (the point of search is knowledge the student does NOT already have):
0. THREE LAYERS, in this order, for the top failures:
   (A) REALITY — what the real thing looks like / how it behaves (photography, optics, physics facts, e.g. how dark a thin
       stream of cola stays, how foam decays, how fur catches light). Use web_search with plain visual words.
   (B) CRAFT — how professional CG artists / commercials / VFX studios achieve that look (artist breakdowns, production
       talks, SIGGRAPH course notes, blenderartists / 80.lv / CG forums, tutorial pages).
   (C) API — only then the exact Blender 4.5 Python / node implementation (docs, StackExchange, code).
   READ BUDGET (enforced in code): reality is short (1-3 pages, at most {MAX_REALITY_SHARE}); CRAFT gets at least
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
STRICT RULES (enforced in code):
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
    return system_prompt, user_prompt


def _dispatch_tool(fn, args):
    if fn == "web_search":
        return tool_web_search(args.get("query", ""), int(args.get("max_results", 6)))
    if fn == "search_github":
        return tool_search_github(args.get("query", ""), int(args.get("max_repos", 5)))
    if fn == "inspect_github_repo":
        return tool_inspect_github_repo(args.get("repo", ""), args.get("path", ""), args.get("branch", "main"))
    if fn == "search_arxiv":
        return tool_search_arxiv(args.get("query", ""), int(args.get("max_results", 5)))
    if fn == "search_stackexchange":
        return tool_search_stackexchange(args.get("query", ""), int(args.get("max_items", 4)))
    if fn == "read_url":
        return tool_read_url(args.get("url", ""), int(args.get("max_chars", 5000)))
    return {"error": f"Unknown tool: {fn}"}


def _collect_unbacked_steps(cards, read_urls, api_base, api_key, model, given_text):
    pages_norm = {_url_key(k): _norm_txt(v) for k, v in read_urls.items()}
    n_steps, unbacked = 0, []
    for ci, c in enumerate(cards[:3], 1):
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
        verd = {}
        vq = [
            {"id": f"q{k + 1}", "url": ev.get("url", ""), "quote": ev.get("quote", "")}
            for k, ev in enumerate(e for e in (c.get("evidence") or []) if isinstance(e, dict))
            if pages_norm.get(_url_key(ev.get("url", ""))) and quote_in_page(ev.get("quote", ""), pages_norm[_url_key(ev.get("url", ""))])
        ]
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
    return n_steps, unbacked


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
    Argus Code- & Stage-Aware Multi-Turn 3D-Agent Knowledge Searcher:
    Researches domain-specific Cycles look-dev, physics, geometry nodes, and 3D-agent craft from mixed sources
    and distills strictly grounded, code-anchored, regression-safe candidate skill cards.
    """
    os.makedirs(out_dir, exist_ok=True)
    ke = key_event if isinstance(key_event, dict) else {}
    ke_weak = bool(ke.get("weak")) and bool(ke.get("name"))
    kterms = key_terms(ke) if ke_weak else []
    ke_ids = [str(x) for x in (ke.get("failure_ids") or [])] or (["F1"] if ke_weak else [])
    key_pages = set() if ke_weak else None

    system_prompt, user_prompt = _build_prompts(
        task_text, failures, search_mode, existing_skill_names, preserved_strengths,
        code_context, visual_quality, rejected_cards, ke, ke_weak, ke_ids,
    )
    msgs = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    trace, visited_urls, read_urls, read_layers = [], set(), {}, {}
    given_text = (task_text or "") + "\n" + json.dumps(failures, ensure_ascii=False)
    state = {"turn": 0}
    hard_cap = max_turns + 8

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
        res = _dispatch_tool(fn, args)
        _extract_urls_from_obj(res, visited_urls)
        new_read = []
        if fn == "read_url" and isinstance(res, dict) and not res.get("error") and len(res.get("content", "")) > 300:
            read_urls[res["url"]] = res.get("content", "")
            new_read.append((res["url"], args.get("layer", "")))
        elif fn == "inspect_github_repo" and isinstance(res, dict) and not res.get("error") and res.get("url"):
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
        trace.append({
            "turn": state["turn"], "tool": fn, "args": args, "urls_so_far": len(visited_urls),
            "layer": read_layers.get(new_read[0][0]) if new_read else None,
        })
        log_fn(f"  [Agentic Search t{state['turn']}] {fn}({json.dumps(args, ensure_ascii=False)[:110]}) -> total_urls={len(visited_urls)}")
        return out_s

    def _tool_phase(n_turns, phase, enforce_budget):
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
                    extra_budget_turns -= 1
                    n_turns += 1
                    msgs.append({
                        "role": "user",
                        "content": "Not yet. " + _budget_note(read_layers, state["turn"], hard_cap, key_pages)
                                   + " Keep researching with tools; write the cards only after the budget is met.",
                    })
                    log_fn(f"  [Read Budget] {phase}: model stopped early, budget not met -> extra turn")
                    continue
                d = _parse(msg.get("content") or "")
                if d is not None:
                    return d
                msgs.append({"role": "user", "content": "Please output strictly valid JSON with keys `research_summary` and `cards`."})
                continue
            for tc in tcs:
                msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": _run_tool(tc)})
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

    wrap_up = lambda: (
        "Wrap up your research now. Output ONLY the final valid JSON object with `research_summary` and `cards` "
        f"(at most 3 orthogonal, high-impact cards). Only cite pages you actually READ: {sorted(read_urls)[:30]}. "
        "One verbatim evidence quote PER `do` step (with its 1-based `step` index) that states what that step relies on; "
        "steps without such a quote must start with '[starting guess]'. Do not drop or shorten steps for lack of a quote: "
        "give the complete 4-6 step plan per card with concrete API names and values (unsourced values labelled as starting guesses)."
    )

    draft = _tool_phase(max_turns - 1, "research", enforce_budget=True)
    if draft is None:
        draft = _final_json(wrap_up())
    parsed = draft or {"research_summary": "", "cards": []}

    critique_info = {}
    if parsed.get("cards"):
        n_steps, unbacked = _collect_unbacked_steps(parsed["cards"], read_urls, api_base, api_key, model, given_text)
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
        critique_text = next(
            (m.get("content") for m in msgs[::-1] if m.get("role") == "assistant" and m.get("content") and not m.get("content", "").lstrip().startswith("{")),
            "",
        )
        critique_info = {
            "thin": thin, "unbacked_before": len(unbacked), "steps_before": n_steps, "extra_turns": n_extra,
            "pages_read_in_critique": len(read_urls) - n_read0, "rewritten": bool(rewritten and rewritten.get("cards")),
            "critique_text": (critique_text or "")[:3000],
        }
        log_fn(f"  [Plan Critique] thin={thin} unbacked={len(unbacked)}/{n_steps} extra_reads={len(read_urls) - n_read0} rewritten={critique_info['rewritten']}")
        if rewritten and rewritten.get("cards"):
            parsed = rewritten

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
    valid_cards = audit_cards_per_step(
        (parsed.get("cards") or [])[:3], read_urls, api_base, api_key, model, log_fn,
        given_text=given_text, dropped_out=dropped,
    )

    def _key_check(c):
        txt = f"{c.get('fixes', '')} {c.get('name', '')}"
        is_key = ke_weak and (any(re.search(r"\b" + re.escape(i) + r"\b", str(c.get("fixes", ""))) for i in ke_ids) or is_key_page(txt, kterms))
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
                dropped.append({
                    "name": c["name"],
                    "why": [
                        f"KEY-EVENT card: only {frac:.0%} of steps backed by a supporting quote and quote layers {sorted(x for x in lays if x)}; "
                        "needs >= 50% and the main mechanism backed by a REALITY or CRAFT page about the key event"
                    ],
                    "_card": c,
                })
                log_fn(f"  [Key Grounding] {c['name']}: {frac:.0%} sourced, layers={sorted(x for x in lays if x)} -> re-anchor")
            else:
                keep.append(c)
        valid_cards = keep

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
                f"{{\"cards\": [...]}} containing just these cards. Pages you read: {sorted(read_urls)[:30]}"
            )
            again = [
                c for c in ((d or {}).get("cards") or [])
                if isinstance(c, dict) and re.sub(r"[^a-z0-9-]+", "-", (c.get("name") or "").lower()).strip("-") in names
            ][:3]
            if again:
                rescued = audit_cards_per_step(again, read_urls, api_base, api_key, model, log_fn, given_text=given_text)
                rescue_info = [c["name"] for c in rescued]
                valid_cards += rescued[:max(0, 3 - len(valid_cards))]
            log_fn(f"  [Card Rescue] dropped={sorted(names)} rescued={rescue_info}")
        except Exception as e:
            log_fn(f"  [Card Rescue] skipped: {type(e).__name__}: {str(e)[:120]}")

    if ke_weak:
        have = {c["name"] for c in valid_cards}
        for x in dropped:
            if x.get("_card") is not None and x["name"] not in have and len(valid_cards) < 3:
                valid_cards.append(x["_card"])
        for c in valid_cards:
            _key_check(c)
        valid_cards.sort(key=lambda c: (not c.get("key_event_card"), not (c.get("key_grounding") or {}).get("ok")))
        log_fn(
            f"  [Key Event] '{ke.get('name')}': key pages read {_key_counts(read_layers, key_pages)}; cards = "
            + str([(c["name"], "KEY" if c.get("key_event_card") else "other", (c.get("key_grounding") or {}).get("sourced_fraction")) for c in valid_cards])
        )

    try:
        from argus.search import api_check
        api_check.check_cards(valid_cards, log_fn)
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
    with open(os.path.join(out_dir, "agentic_search_trace.json"), "w") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    with open(os.path.join(out_dir, "candidates.json"), "w") as f:
        json.dump(valid_cards, f, indent=2, ensure_ascii=False)
    log_fn(f"Agentic 3D-Agent Search finished: {len(trace)} tool calls, {len(visited_urls)} real URLs across {kind_counts}, {len(valid_cards)} audited cards.")
    return valid_cards
