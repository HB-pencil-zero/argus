"""Model-backed visual review and a deliberately small grammar for metric rules."""

import hashlib
import json
import os
import re
import threading
from pathlib import Path

from argus import client
from argus.teacher.common import ART, digest, read_json, write_json

KINDS = ("pop", "static", "out_of_frame", "colour", "material", "penetration")
EVIDENCE = ("timeline", "subject", "pop", "still")
EXPR = re.compile(
    r"""T\[['"](pop_peak|still_fraction|longest_still_s|wrong_hue_fraction|cropped_vessel_fraction)['"]\]\s*(>=|>)\s*(\d+(?:\.\d+)?)"""
)
LOCK = threading.Lock()


def validate(rule):
    if (
        not re.fullmatch(r"[a-z][a-z0-9_]{1,100}", rule["id"])
        or rule["defect_kind"] not in KINDS
        or rule["severity"] not in ("veto", "major", "minor", "advisory")
    ):
        raise ValueError(f"invalid rubric: {rule}")
    if (
        not rule.get("rule_text")
        or not re.match("https?://", rule["source_url"])
        or not isinstance(rule["evidence"], list)
        or not rule["evidence"]
        or not set(rule["evidence"]) <= set(EVIDENCE)
    ):
        raise ValueError(f"missing provenance/evidence: {rule}")
    if rule["kind"] == "metric" and not EXPR.fullmatch(rule["expr"]):
        raise ValueError(f"unsupported expression: {rule['expr']}")
    if rule["kind"] not in ("metric", "vlm") or rule["kind"] == "vlm" and not rule.get("vlm_question"):
        raise ValueError(f"invalid rule kind: {rule}")


def call_json(purpose, prompt, imgs, limit):
    """Override only this request so concurrent reviews keep their chosen model."""
    backend = client.BACKENDS.get(os.environ.get("ARGUS_CHECK_BACKEND"), client.ACTIVE_BACKEND)

    def record(status):
        with LOCK:
            ART.mkdir(parents=True, exist_ok=True)
            with (ART / "llm_calls.jsonl").open("a") as log:
                print(
                    json.dumps(
                        dict(
                            purpose=purpose,
                            status=status,
                            max_tokens=limit,
                            chars=len(prompt),
                            images=len(imgs),
                            request=digest(prompt),
                        )
                    ),
                    file=log,
                )

    record("start")
    result = client.llm_json(
        prompt, images=[str(path) for path in imgs], max_tokens=limit, retries=1, backend=backend
    )
    record("ok")
    return result


def metric(rule, telemetry):
    validate(rule)
    field, op, cut = EXPR.fullmatch(rule["expr"]).groups()
    value = telemetry[field]
    if value is None:
        return None, f"{field} unavailable"
    return (
        value >= float(cut) if op == ">=" else value > float(cut)
    ), f"{field}={value:.4f}; fires when {op} {cut}"


def panel_results(panel, telemetry, folder, brief, offline=False):
    questions = []
    assets = []
    fixed = {}
    for rule in panel:
        short = {key: rule[key] for key in ("id", "rule_text", "vlm_question", "evidence")}
        if rule["defect_kind"] == "colour":
            refs = {
                drink: values
                for drink, values in rule["references"].items()
                if re.search(r"\b" + re.escape(drink) + r"\b", brief, re.I)
            }
            if not refs:
                fixed[rule["id"]] = (False, "Outside named reference families")
                continue
            short["display_sRGB_reference_range"] = refs
        questions.append(short)
        assets.extend(rule["evidence"])
    if not questions:
        return fixed
    keys = [key for key in EVIDENCE if key in assets]
    paths = [folder / telemetry["evidence"][key] for key in keys]
    frames = telemetry["rows"]
    colors = [row["colour"] for row in frames[:: max(1, len(frames) // 4)] if row["colour"]]
    camera = {}
    cp = folder / "camera.json"
    if cp.is_file():
        from statistics import median

        data = read_json(cp)
        for name, role in data["objects"].items():
            if role == "vessel" and not re.search("engraving|dew|label|handle", name, re.I):
                vals = [row[name]["visible_fraction"] for row in data["samples"].values() if name in row]
                areas = [row[name]["screen_area"] for row in data["samples"].values() if name in row]
                if vals:
                    camera[name] = dict(
                        median_visible=round(median(vals), 2),
                        fraction_mostly_out=round(sum(val < 0.5 for val in vals) / len(vals), 2),
                        median_screen_area=round(median(areas), 3),
                    )
    prompt = (
        "You are a professional VFX dailies reviewer. Judge the supplied visual evidence, not how the task was implemented. Images in order: "
        + ", ".join(keys)
        + '. Timeline is always uncropped. Subject = magnified details; never infer a framing failure from a crop. Distinguish camera motion/refraction/intentional close-ups from defects. Report YES only with positive visible evidence. Return JSON {"results": {"rule_id":{"fires":true or false,"why":"short observation, cite a visible panel"}}} for each question separately. No speculation.\nShot brief: '
        + brief.split("Assets (read only)")[0][:1600]
        + "\nQuestions: "
        + json.dumps(questions)
        + "\nApproximate bbox geometry (not occlusion): "
        + json.dumps(camera)
        + "\nDisplay pixel probes (mixed background possible, not ground truth): "
        + json.dumps(colors)
    )
    key = digest(
        [
            prompt,
            [(path.name, hashlib.sha256(path.read_bytes()).hexdigest()) for path in paths],
            "astra_sub500:gpt-6.1-sol",
        ]
    )
    dest = folder / "vlm" / f"{key}.json"
    if dest.exists():
        reply = read_json(dest)["reply"]
    elif offline:
        raise FileNotFoundError(f"No cached VLM response: {dest}")
    else:
        reply = call_json("shot_review", prompt, paths, 650)
    for question in questions:
        verdict = reply["results"][question["id"]]
        if type(verdict.get("fires")) is not bool or not isinstance(verdict.get("why"), str):
            raise ValueError(f"Invalid VLM answer for {question['id']}")
        fixed[question["id"]] = (verdict["fires"], verdict["why"])
    if not dest.exists():
        write_json(dest, {"model": "gpt-6.1-sol", "prompt": prompt, "images": keys, "reply": reply})
    return fixed


def evaluate(rules, telemetry, folder, brief, offline=False):
    from argus.library.rubric_features import drink_deviation, vessel_crop

    folder = Path(folder)
    results = {}
    seen = {}
    for rule in rules:
        validate(rule)
        if rule["kind"] == "metric":
            values = telemetry
            detail = ""
            if "wrong_hue_fraction" in rule["expr"]:
                fraction, detail = drink_deviation(telemetry["rows"], brief, rule["references"])
                values = dict(telemetry, wrong_hue_fraction=fraction)
            elif "cropped_vessel_fraction" in rule["expr"]:
                path = folder / "camera.json"
                fraction, detail = vessel_crop(read_json(path)) if path.exists() else (None, "no camera data")
                values = dict(telemetry, cropped_vessel_fraction=fraction)
            fired, why = metric(rule, values)
            if detail:
                why += "; " + detail
        else:
            panel = rule.get("review_panel") or [other for other in rules if other["kind"] == "vlm"]
            key = digest(panel)
            if key not in seen:
                seen[key] = panel_results(panel, telemetry, folder, brief, offline)
            fired, why = seen[key][rule["id"]]
        results[rule["id"]] = {
            "defect_kind": rule["defect_kind"],
            "severity": rule["severity"],
            "fired": fired,
            "passed": fired is False,
            "reason": why,
            "evidence": [str(folder / telemetry["evidence"][name]) for name in rule["evidence"]],
        }
    return results
