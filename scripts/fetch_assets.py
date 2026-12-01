#!/usr/bin/env python3
"""Download the scene assets that tasks/*.md reference as ${ARGUS_ASSETS}/... (all CC0, from Poly Haven).

    python scripts/fetch_assets.py              # sink set only (~25 MB): enough for every task except campfire_push
    python scripts/fetch_assets.py --all        # + the outdoor set for campfire_push (~1.6 GB)
    python scripts/fetch_assets.py --dest DIR   # default: $ARGUS_ASSETS or $ARGUS_WORKSPACE/assets_scenes

Layout written (same as the original runs):
    sink/blinds_4k.hdr
    sky/hdri/<id>_2k.hdr
    sky/models/<id>/<id>_2k.blend (+ textures/)      sky/textures/<id>/<id>_2k.blend (+ textures/)
Files that already exist with the right MD5 are skipped, so the script can be re-run after an interruption.
"""
import argparse
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path

API = "https://api.polyhaven.com/files/"
UA = {"User-Agent": "argus-asset-fetch/1.0"}
SKY_MODELS = ["dandelion_01", "fir_sapling_medium", "fir_tree_01", "grass_bermuda_01", "grass_medium_01",
              "grass_medium_02", "island_tree_01", "painted_wooden_bench", "pine_tree_01", "rock_moss_set_01",
              "street_lamp_01", "tree_stump_01"]
SKY_TEXTURES = ["aerial_grass_rock", "brown_mud_leaves_01", "leafy_grass", "snow_02", "snow_field_aerial"]
SKY_HDRIS = ["snowy_forest", "snowy_park_01", "winter_evening"]


def default_dest():
    if os.environ.get("ARGUS_ASSETS"):
        return Path(os.environ["ARGUS_ASSETS"])
    repo = Path(__file__).resolve().parent.parent
    return Path(os.environ.get("ARGUS_WORKSPACE", str(repo / "workspace"))) / "assets_scenes"


def files(asset_id):
    with urllib.request.urlopen(urllib.request.Request(API + asset_id, headers=UA), timeout=60) as r:
        return json.load(r)


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(entry, path):
    path = Path(path)
    if path.exists() and md5(path) == entry["md5"]:
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    print(f"  {path.name}  ({entry['size'] / 1e6:.1f} MB)", flush=True)
    with urllib.request.urlopen(urllib.request.Request(entry["url"], headers=UA), timeout=120) as r, open(tmp, "wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
    if md5(tmp) != entry["md5"]:
        tmp.unlink()
        raise RuntimeError(f"MD5 mismatch for {entry['url']}")
    tmp.replace(path)
    return entry["size"]


def fetch_blend(asset_id, folder):
    """Poly Haven 2k .blend plus the texture files it references (saved next to it, as Poly Haven lays them out)."""
    b = files(asset_id)["blend"]["2k"]["blend"]
    n = fetch(b, folder / asset_id / f"{asset_id}_2k.blend")
    for rel, entry in b.get("include", {}).items():
        n += fetch(entry, folder / asset_id / rel)
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--all", action="store_true", help="also fetch the outdoor set used by campfire_push (~1.6 GB)")
    ap.add_argument("--dest", type=Path, default=None)
    a = ap.parse_args()
    dest = a.dest or default_dest()
    print(f"assets -> {dest}")
    total = fetch(files("blinds")["hdri"]["4k"]["hdr"], dest / "sink" / "blinds_4k.hdr")
    if a.all:
        for h in SKY_HDRIS:
            total += fetch(files(h)["hdri"]["2k"]["hdr"], dest / "sky" / "hdri" / f"{h}_2k.hdr")
        for m in SKY_MODELS:
            print(f"model {m}")
            total += fetch_blend(m, dest / "sky" / "models")
        for t in SKY_TEXTURES:
            print(f"texture {t}")
            total += fetch_blend(t, dest / "sky" / "textures")
    print(f"done: {total / 1e6:.1f} MB downloaded (Poly Haven, CC0)")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
