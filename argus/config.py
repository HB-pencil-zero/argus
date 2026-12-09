"""Central configuration for Argus.

Every machine-specific path and every remote endpoint is read from an environment variable here, so no module
hard-codes a storage location, relay URL or key file. Defaults are documented in README.md ("Configure") and in
configs/argus.env.example. Run `python -m argus.config` to print the effective configuration (never prints keys).
"""
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _env(name, default):
    value = os.environ.get(name)
    return value if value not in (None, "") else default


# --- workspace layout -----------------------------------------------------------------------------------------
# WORKSPACE holds everything a run reads/writes: rounds/<round>/ (student folders), argus_auto_runs/<exp>/ (logs,
# library/skills.json), tasks, codex_home*/key.env (relay credentials for the Codex CLI students), tools/codex.
WORKSPACE = Path(_env("ARGUS_WORKSPACE", str(REPO / "workspace")))
ROUNDS = WORKSPACE / "rounds"
RUNS = WORKSPACE / "argus_auto_runs"
# Cache of teacher artefacts (telemetry, VLM verdicts, blind reviews). Keyed by content hash, safe to share.
ARTIFACTS = Path(_env("ARGUS_ARTIFACTS", str(WORKSPACE / "argus_artifacts")))
# Directory holding single-line key files for the python students/backends (.ds_official_key, .sub2api_key).
KEY_DIR = Path(_env("ARGUS_KEY_DIR", str(WORKSPACE / "keys")))
# The students Argus teaches: Codex CLI student / gate shell scripts (student.sh, gate.sh, ...) and the tool-calling
# python students (python/). Launched by the runner, never by hand.
SCRIPTS = Path(_env("ARGUS_SCRIPTS_DIR", str(REPO / "argus" / "students")))
STUDENTS = SCRIPTS / "python"
LOOKDEV_INSPECT = REPO / "argus" / "teacher" / "lookdev_inspect.py"

# --- tools --------------------------------------------------------------------------------------------------------
PYTHON = _env("ARGUS_PYTHON", sys.executable or "python3")
BLENDER = _env("ARGUS_BLENDER", _env("BLENDER", "blender"))
BLENDER_USERPREF = _env("ARGUS_BLENDER_USERPREF", os.path.expanduser("~/.config/blender/4.5/config/userpref.blend"))
CODEX_BIN = _env("ARGUS_CODEX_BIN", str(WORKSPACE / "tools" / "codex" / "node_modules" / ".bin" / "codex"))

# --- renderer configuration ---------------------------------------------------------------------------------------
RENDERER = _env("ARGUS_RENDERER", "blender")
RENDER_PROFILE = _env("ARGUS_RENDER_PROFILE", "balanced")
RENDER_CMD = _env("ARGUS_RENDER_CMD", "")
RENDER_WORKERS = _env("ARGUS_RENDER_WORKERS", "auto")
RENDER_INSTRUCTIONS = _env("ARGUS_RENDER_INSTRUCTIONS", "")

# --- model endpoints ----------------------------------------------------------------------------------------------
# OpenAI-compatible relay used by the gpt / astra_sub2 / qwen4 / glm backends and by web search
# (/v1/responses with the web_search tool). Empty = not configured -> only --dry-run / offline modes work.
RELAY_BASE = _env("ARGUS_RELAY_BASE", "")
# OpenAI-compatible endpoint used by the deepseek backend.
DEEPSEEK_BASE = _env("ARGUS_DEEPSEEK_BASE", "https://api.deepseek.com")
# session_id header sent to ARGUS_RELAY_BASE (other endpoints get a fresh uuid per request).
RELAY_SESSION_ID = _env("ARGUS_RELAY_SESSION_ID", "codex-cli-default")


def _default_codex_home(ws=None):
    """Prefer codex_home, with safe fallback to legacy codex_home_sub500 if only that key file exists."""
    root = Path(ws or WORKSPACE)
    if (root / "codex_home" / "key.env").exists() or not (root / "codex_home_sub500" / "key.env").exists():
        return "codex_home"
    return "codex_home_sub500"


# key.env read by the search tools (line `export SUB2API_OPENAI_API_KEY=...`).
SEARCH_KEY_ENV = Path(_env("ARGUS_SEARCH_KEY_ENV", str(WORKSPACE / _default_codex_home() / "key.env")))


def is_relay(base):
    """True for the primary relay (gets the fixed session_id header)."""
    return bool(base) and bool(RELAY_BASE) and base.rstrip("/") == RELAY_BASE.rstrip("/")


def use_stream(base):
    """All configured endpoints are called with stream=True (same as the original hostname check)."""
    return bool(base) and base.rstrip("/") in {b.rstrip("/") for b in (RELAY_BASE, DEEPSEEK_BASE) if b}


def require_base(base, what="model endpoint"):
    if not base:
        raise RuntimeError(f"{what} is not configured: set ARGUS_RELAY_BASE "
                           "(see README 'Configure'), or use --dry-run")
    return base


def key_from_env_file(path, var):
    """Read `export VAR=value` from a key.env file. The value is returned, never printed."""
    for ln in open(path):
        ln = ln.strip()
        if ln.startswith("export "):
            ln = ln[len("export "):]
        name, _, value = ln.partition("=")
        if name.strip() == var and value:
            return value.strip().strip("\"'")
    raise RuntimeError(f"Key {var} not found in {path}")


def backends():
    """Teacher/student model backends (a fresh dict per caller, so modules can compare entries by identity).

    Credentials: `env_file` backends read `export <env_var>=...` from $ARGUS_WORKSPACE/<codex_home>/key.env (the same
    file the Codex CLI student uses); `key_file` backends read a one-line file in $ARGUS_KEY_DIR. Either can be
    overridden with ARGUS_KEY_<BACKEND> (e.g. ARGUS_KEY_GPT, with ARGUS_KEY_ASTRA_SUB500 fallback).
    """
    ws = str(WORKSPACE)
    ch_name = _default_codex_home(ws)
    table = {
        "gpt": {
            "base": RELAY_BASE,
            "model": _env("ARGUS_MODEL", "gpt-6.1-sol"),
            "env_file": os.path.join(ws, ch_name, "key.env"),
            "env_var": "SUB2API_OPENAI_API_KEY",
            "codex_home": ch_name,
            "runner": "codex",
            "student_sh": "student.sh",
            "gate_sh": "gate.sh",
            "max_tokens": 16000,
        },
        "astra_sub2": {
            "base": RELAY_BASE,
            "model": "gpt-6-astra",
            "env_file": os.path.join(ws, "codex_home", "key.env"),
            "env_var": "SUB2API_OPENAI_API_KEY",
            "codex_home": "codex_home",
            "runner": "codex",
            "student_sh": "student.sh",
            "gate_sh": "gate.sh",
            "max_tokens": 16000,
        },
        "deepseek": {
            "base": DEEPSEEK_BASE,
            "model": "deepseek-flash",
            "key_file": ".ds_official_key",
            "runner": "python",
            "student_py": "ds_student.py",
            "gate_sh": "gate_ds.sh",
            "max_tokens": 32000,
        },
        "qwen4": {
            "base": RELAY_BASE,
            "model": "qwen4-max",
            "key_file": ".sub2api_key",
            "runner": "python",
            "student_py": "qw_student.py",
            "gate_sh": "gate_qw.sh",
            "max_tokens": 16000,
        },
        "glm": {
            "base": RELAY_BASE,
            "model": "glm-5.3-flash",
            "key_file": ".sub2api_key",
            "runner": "python",
            "student_py": "glm_student.py",
            "gate_sh": "gate_glm.sh",
            "max_tokens": 16000,
        },
    }
    # Backward-compatible alias for scripts/runs passing --backend astra_sub500.
    table["astra_sub500"] = table["gpt"]
    return table


def backend_name(backend, table):
    return next((k for k, v in table.items() if v is backend), "")


def backend_key(backend, table):
    """API key for a backend dict (never logged)."""
    name = backend_name(backend, table).upper()
    override = os.environ.get("ARGUS_KEY_" + name)
    if not override and name == "GPT":
        override = os.environ.get("ARGUS_KEY_ASTRA_SUB500")
    if override:
        return override
    if "env_file" in backend:
        return key_from_env_file(backend["env_file"], backend["env_var"])
    return open(KEY_DIR / backend["key_file"]).read().strip()


def backend_ready(backend, table):
    """(ok, reason) - whether a backend can make live calls (endpoint + credential present)."""
    if not backend.get("base"):
        return False, "endpoint not configured (ARGUS_RELAY_BASE)"
    try:
        backend_key(backend, table)
    except (OSError, RuntimeError) as exc:
        return False, f"credential unavailable ({type(exc).__name__})"
    return True, "ok"


def export_env():
    """Expose the resolved settings to child processes (student.sh / gate*.sh / python students)."""
    for name, value in (("ARGUS_WORKSPACE", WORKSPACE), ("ARGUS_KEY_DIR", KEY_DIR), ("ARGUS_PYTHON", PYTHON),
                        ("ARGUS_BLENDER", BLENDER), ("ARGUS_BLENDER_USERPREF", BLENDER_USERPREF),
                        ("ARGUS_CODEX_BIN", CODEX_BIN), ("ARGUS_LOOKDEV_INSPECT", LOOKDEV_INSPECT),
                        ("ARGUS_RELAY_BASE", RELAY_BASE), ("ARGUS_DEEPSEEK_BASE", DEEPSEEK_BASE),
                        ("ARGUS_RENDERER", RENDERER), ("ARGUS_RENDER_PROFILE", RENDER_PROFILE),
                        ("ARGUS_RENDER_CMD", RENDER_CMD), ("ARGUS_RENDER_WORKERS", RENDER_WORKERS),
                        ("ARGUS_RENDER_INSTRUCTIONS", RENDER_INSTRUCTIONS)):
        os.environ.setdefault(name, str(value))


def describe():
    def status(p):
        return "exists" if Path(p).exists() else "MISSING"
    rows = [
        ("ARGUS_WORKSPACE", WORKSPACE, status(WORKSPACE)),
        ("  rounds/", ROUNDS, status(ROUNDS)),
        ("  argus_auto_runs/", RUNS, status(RUNS)),
        ("ARGUS_ARTIFACTS", ARTIFACTS, status(ARTIFACTS)),
        ("ARGUS_KEY_DIR", KEY_DIR, status(KEY_DIR)),
        ("ARGUS_SCRIPTS_DIR", SCRIPTS, status(SCRIPTS)),
        ("ARGUS_PYTHON", PYTHON, status(PYTHON)),
        ("ARGUS_BLENDER", BLENDER, status(BLENDER) if os.sep in BLENDER else "on PATH?"),
        ("ARGUS_BLENDER_USERPREF", BLENDER_USERPREF, status(BLENDER_USERPREF)),
        ("ARGUS_CODEX_BIN", CODEX_BIN, status(CODEX_BIN)),
        ("ARGUS_RENDERER", RENDERER, "default: blender"),
        ("ARGUS_RENDER_PROFILE", RENDER_PROFILE, "balanced | fast | eevee | cinema"),
        ("ARGUS_RENDER_CMD", RENDER_CMD or "(unset)", "set" if RENDER_CMD else "optional (custom renderer)"),
        ("ARGUS_RENDER_WORKERS", RENDER_WORKERS, "auto or integer"),
        ("ARGUS_RELAY_BASE", RELAY_BASE or "(unset)", "set" if RELAY_BASE else "unset -> dry-run only"),
        ("ARGUS_DEEPSEEK_BASE", DEEPSEEK_BASE, "set"),
        ("ARGUS_SEARCH_KEY_ENV", SEARCH_KEY_ENV, status(SEARCH_KEY_ENV)),
    ]
    return "\n".join(f"{k:24s} {v}  [{s}]" for k, v, s in rows)


if __name__ == "__main__":
    print(describe())
