"""Pluggable renderer registry and active-renderer state for Argus."""
from __future__ import annotations

import importlib
import inspect

from argus import config
from argus.renderers.base import BaseRenderer
from argus.renderers.blender import BLENDER_PROFILES, BlenderRenderer
from argus.renderers.custom import CustomRenderer

_ACTIVE_RENDERER: list[BaseRenderer] = []


def get_renderer(
    spec: str | None = None,
    profile: str | None = None,
    render_cmd: str | None = None,
    instructions: str | None = None,
    workers: str | None = None,
) -> BaseRenderer:
    """Resolve a renderer spec ('blender', 'blender-eevee', 'custom', or 'module:Class') into a BaseRenderer."""
    raw = (spec or config.RENDERER or "blender").strip()
    low = raw.lower()
    prof = (profile or config.RENDER_PROFILE or "balanced").strip().lower()
    w = str(workers or config.RENDER_WORKERS or "auto")

    if low == "blender":
        return BlenderRenderer(profile=prof, workers=w)
    if low.startswith("blender-"):
        sub_prof = low.split("-", 1)[1]
        return BlenderRenderer(profile=sub_prof, workers=w)
    if low == "custom":
        return CustomRenderer(render_cmd=render_cmd, instructions=instructions)

    if ":" in raw:
        mod_name, cls_name = raw.split(":", 1)
        mod = importlib.import_module(mod_name.strip())
        target = getattr(mod, cls_name.strip())
        if inspect.isclass(target):
            sig = inspect.signature(target.__init__)
            kwargs = {}
            for key, val in (("profile", prof), ("render_cmd", render_cmd), ("instructions", instructions), ("workers", w)):
                if key in sig.parameters and val is not None:
                    kwargs[key] = val
            inst = target(**kwargs)
        elif callable(target):
            inst = target()
        else:
            raise TypeError(f"Renderer target {raw!r} is neither a class nor callable")
        if not isinstance(inst, BaseRenderer):
            raise TypeError(f"Renderer {raw!r} must inherit from argus.renderers.base.BaseRenderer")
        return inst

    raise ValueError(
        f"Unknown renderer {raw!r}. Use 'blender', 'blender-fast', 'blender-balanced', "
        f"'blender-eevee', 'blender-cinema', 'custom', or 'module:Class'."
    )


def set_active_renderer(
    spec: str | None = None,
    profile: str | None = None,
    render_cmd: str | None = None,
    instructions: str | None = None,
    workers: str | None = None,
) -> BaseRenderer:
    """Instantiate and store the active renderer for the current process."""
    r = get_renderer(spec=spec, profile=profile, render_cmd=render_cmd, instructions=instructions, workers=workers)
    _ACTIVE_RENDERER[:] = [r]
    return r


def active_renderer() -> BaseRenderer:
    """Return the active renderer, lazily constructing the default from config if unset."""
    if not _ACTIVE_RENDERER:
        _ACTIVE_RENDERER[:] = [get_renderer()]
    return _ACTIVE_RENDERER[0]


def list_renderers() -> list[dict]:
    """Return metadata entries for all built-in renderer specs and profiles."""
    rows = []
    for prof in ("fast", "balanced", "eevee", "cinema"):
        info = BLENDER_PROFILES[prof]
        rows.append({
            "spec": f"blender-{prof}" + (" (default)" if prof == "balanced" else ""),
            "engine": info["engine"],
            "speed": info["speed_note"],
        })
    rows.append({
        "spec": "custom",
        "engine": "external CLI / custom pipeline",
        "speed": "Set via --render-cmd / ARGUS_RENDER_CMD (or --renderer pkg.mod:Class)",
    })
    return rows


__all__ = [
    "BLENDER_PROFILES",
    "BaseRenderer",
    "BlenderRenderer",
    "CustomRenderer",
    "active_renderer",
    "get_renderer",
    "list_renderers",
    "set_active_renderer",
]
