"""Blender 4.5 API name check for skill cards (Claude C1 2026-11-27).

Why: in the blind comparison the judge's decisive reasons were invented API names (mesh_concavity_* instead of
mesh_concave_*, a hard-coded enum, a socket the node does not have) — not missing evidence. These are checkable
offline against the real Blender 4.5.10 RNA (data/blender45_api.json, dumped by scripts/dump_blender_api.py with --factory-startup).
Checked: (1) attribute ASSIGNMENTS  x.name = ...  (assigning an unknown attribute on a bpy struct raises AttributeError),
(2) bpy.ops.<mod>.<op>( calls, (3) quoted enum values assigned to enum properties, (4) node socket names in
inputs['..'] / outputs['..'] when the node type is named in the same step. Unknown names are corrected when there is one
clear close match, otherwise the step is tagged so the student verifies with dir() before use.
"""
import difflib
import json
import os
import re

API_JSON = os.environ.get("ARGUS_BLENDER_API_JSON") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "blender45_api.json")
_API = None
ASSIGN_RE = re.compile(r"\b([A-Za-z_][\w\[\]'\"]*)\.([a-z_][a-z0-9_]*)\s*=(?!=)\s*(['\"][A-Z0-9_]+['\"])?")
OPS_RE = re.compile(r"\bbpy\.ops\.([a-z_]+)\.([a-z0-9_]+)\s*\(")
NODE_RE = re.compile(r"\b((?:ShaderNode|GeometryNode|FunctionNode|CompositorNode)[A-Za-z0-9]+)\b")
SOCK_RE = re.compile(r"\b(inputs|outputs)\[\s*['\"]([^'\"]{1,40})['\"]\s*\]")
# assignment targets that are plain Python / non-bpy objects (bmesh, mathutils, numpy, dicts) are not checked
NON_BPY = {"bm", "np", "math", "mathutils", "bmesh", "os", "sys", "json", "self", "args", "cfg", "params", "rng", "random"}


def api():
    global _API
    if _API is None:
        _API = json.load(open(API_JSON)) if os.path.exists(API_JSON) else {}
    return _API


BARE_RE = re.compile(r"(?<![\w.\[])([a-z][a-z0-9]*_[a-z0-9_]+)\s*=(?!=)")
_PY = _SOCK = None


def _pyset():
    global _PY
    if _PY is None:
        _PY = set(api().get("pyattrs", []))
    return _PY


def _socket_union():
    global _SOCK
    if _SOCK is None:
        si, so = set(), set()
        for v in api().get("sockets", {}).values():
            si.update(v["in"]); so.update(v["out"])
        _SOCK = (si, so)
    return _SOCK


def _close(name, pool, cutoff=0.8):
    m = difflib.get_close_matches(name, pool, n=2, cutoff=cutoff)
    if len(m) == 1 or (len(m) == 2 and difflib.SequenceMatcher(None, name, m[0]).ratio() - difflib.SequenceMatcher(None, name, m[1]).ratio() > 0.08):
        return m[0]
    return None


def check_step(text):
    """Return (new_text, issues). issues: [{'kind','name','fix' or None}]."""
    A = api()
    if not A:
        return text, []
    props, ops, sockets = A["props"], A["ops"], A["sockets"]
    pyset = _pyset()
    issues, fixes = [], {}
    for m in ASSIGN_RE.finditer(text):
        owner, attr, enum_val = m.group(1), m.group(2), m.group(3)
        if owner.split(".")[0].split("[")[0] in NON_BPY:
            continue
        if attr not in props and attr not in pyset:
            fix = _close(attr, list(props))
            issues.append({"kind": "property", "name": attr, "fix": fix})
            if fix:
                fixes[r"(?<=\.)" + re.escape(attr) + r"\b"] = fix
            continue
        if enum_val:
            val = enum_val.strip("'\"")
            enums = A.get("enums", {}).get(attr) or [e for d in props[attr] for e in d.get("enum", [])]
            if enums and val not in enums:
                issues.append({"kind": "enum", "name": f"{attr}='{val}'", "fix": None, "allowed": sorted(set(enums))[:12]})
    # bare `name=value` (no owner): only flag when it is NOT a real name but is a near-miss of one (likely misspelling);
    # plain Python locals like cola_mat=... are left alone
    for m in BARE_RE.finditer(text):
        attr = m.group(1)
        if attr in props or attr in pyset or any(i["name"] == attr for i in issues):
            continue
        fix = _close(attr, list(props), 0.85)
        if fix and fix.split("_")[0] == attr.split("_")[0]:   # same leading word (mesh_concavity_* -> mesh_concave_*), not sh_open -> is_open
            issues.append({"kind": "property", "name": attr, "fix": fix})
            fixes[r"(?<![\w.])" + re.escape(attr) + r"\b"] = fix
    for m in OPS_RE.finditer(text):
        op = f"{m.group(1)}.{m.group(2)}"
        if op not in ops:
            fix = _close(op, list(ops), 0.85)
            issues.append({"kind": "operator", "name": "bpy.ops." + op, "fix": fix and "bpy.ops." + fix})
            if fix:
                fixes[r"bpy\.ops\." + re.escape(op) + r"\b"] = "bpy.ops." + fix
    all_in, all_out = _socket_union()
    for m in SOCK_RE.finditer(text):
        pool = all_in if m.group(1) == "inputs" else all_out
        if m.group(2) not in pool:
            fix = _close(m.group(2), sorted(pool), 0.85)
            issues.append({"kind": "socket", "name": f"{m.group(1)}['{m.group(2)}']", "fix": fix and f"{m.group(1)}['{fix}']"})
            if fix:
                fixes[re.escape(m.group(0))] = f"{m.group(1)}['{fix}']"
    for pat, rep in fixes.items():
        text = re.sub(pat, rep, text)
    unfixed = [i for i in issues if not i["fix"]]
    if unfixed:
        note = "; ".join(i["name"] + (f" (valid: {', '.join(i['allowed'][:8])})" if i.get("allowed") else "") for i in unfixed)
        text += f" [API check: not found in Blender 4.5 RNA: {note} - verify with dir()/bl_rna before use]"
    fixed = [i for i in issues if i["fix"]]
    if fixed:
        text += " [API check: corrected " + ", ".join(f"{i['name']} -> {i['fix']}" for i in fixed) + "]"
    return text, issues


def check_cards(cards, log_fn=print):
    for c in cards:
        all_issues = []
        new = []
        for k, s in enumerate(c.get("do") or [], 1):
            t, iss = check_step(str(s))
            new.append(t)
            all_issues += [{"step": k, **i} for i in iss]
        c["do"] = new
        c["api_issues"] = all_issues
        if isinstance(c.get("grounding"), dict):
            c["grounding"]["api_issues"] = len(all_issues)
            c["grounding"]["api_autofixed"] = sum(1 for i in all_issues if i["fix"])
        if all_issues:
            log_fn(f"  [API Check] {c.get('name')}: {len(all_issues)} unknown Blender 4.5 names "
                   f"({sum(1 for i in all_issues if i['fix'])} auto-corrected): {[i['name'] for i in all_issues][:6]}")
    return cards


REF_RE = re.compile(r"\b[A-Za-z_][\w\]\['\"]*\.([a-z_][a-z0-9_]{2,})\b")


def used_props(text):
    """Real Blender RNA properties referenced in a step (owner.attr), with their official 4.5 descriptions."""
    A = api()
    out = {}
    for m in REF_RE.finditer(text):
        a = m.group(1)
        if a in A.get("props", {}) and a not in out and not A["props"][a][0]["desc"].startswith("(function)"):
            d = A["props"][a]
            out[a] = "; ".join(sorted({f"{x['type']}: {x['desc']}" for x in d[:3]}))[:260]
    return out


def repair_prompt(cards):
    """One repair message for the search model: unknown names + official descriptions of the properties it used."""
    unknown, used = [], {}
    for c in cards:
        for k, s in enumerate(c.get("do") or [], 1):
            _, iss = check_step(str(s))
            for i in iss:
                unknown.append(f"- card '{c.get('name')}' step {k}: {i['name']} not in Blender 4.5"
                               + (f" (closest valid: {i['fix']})" if i.get("fix") else "")
                               + (f" (valid values: {', '.join(i['allowed'][:10])})" if i.get("allowed") else ""))
            used.update(used_props(str(s)))
    if not unknown and not used:
        return None
    lines = ["API CHECK against the real Blender 4.5.10 RNA (dumped from the binary; authoritative):"]
    if unknown:
        lines += ["These identifiers do NOT exist in Blender 4.5:"] + unknown[:25]
    if used:
        lines += ["Official descriptions of the Blender properties your cards use (check each use matches its meaning):"]
        lines += [f"- {k}: {v}" for k, v in list(used.items())[:45]]
    lines += ["Fix every step that uses a non-existent name or uses a property contrary to its official description "
              "(e.g. treating an up-resolution factor as a size control). Do not change anything else; keep the evidence quotes "
              "as they are (quotes must stay verbatim). Output the COMPLETE final JSON object again (research_summary + cards)."]
    return "\n".join(lines)
