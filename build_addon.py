#!/usr/bin/env python3
"""Build the Locator Heads .mcaddon.

Turns Minecraft skins into 64x64 head icons, bakes them into the resource pack,
tells the behaviour pack script which heads exist, bumps the pack version and
zips everything into dist/LocatorHeads.mcaddon.

Skin sources (both optional, combine freely):
  * PNG files you put in ./skins/  — file name = player name, e.g. skins/Steve_Builder.png
  * --fetch NAME [NAME ...]        — download skins online:
        1. GeyserMC global API (Bedrock gamertag -> XUID -> skin). Works only for
           players whose skin Geyser has cached, i.e. who have joined any
           Geyser-powered Java server at some point.
        2. Mojang API (Java Edition username), used if Geyser has nothing.
    Downloaded skins are saved into ./skins/ so later builds work offline.

Requires Pillow:  python3 -m pip install Pillow
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

try:
    from PIL import Image, ImageDraw
except ImportError:
    sys.exit("Pillow is required: python3 -m pip install Pillow")

ROOT = Path(__file__).resolve().parent
TEMPLATE_DIR = ROOT / "template"
ICON_SIZE = 64  # output head texture size in pixels
USER_AGENT = "locator-heads-builder/1.0"
HTTP_TIMEOUT = 15

BP_UUID = "c05fc88a-993f-45be-8926-2d6a4a3746c5"
RP_UUID = "f468ab23-8c46-49a4-b9d0-ce993e92fb21"


# --------------------------------------------------------------------------- #
# Naming
# --------------------------------------------------------------------------- #
def sanitise_key(name: str) -> str:
    """Must match toKey() in template/BP/scripts/main.js."""
    key = re.sub(r"[^a-z0-9_]", "_", name.lower())
    key = re.sub(r"_+", "_", key)
    return key.strip("_")


# --------------------------------------------------------------------------- #
# Skin -> head
# --------------------------------------------------------------------------- #
def extract_head(skin_path: Path) -> Image.Image:
    """Return the front face plus hat overlay, scaled to ICON_SIZE with nearest-neighbour."""
    skin = Image.open(skin_path).convert("RGBA")
    width, height = skin.size
    if width % 64 != 0 or height not in (width, width // 2):
        raise ValueError(f"{skin_path.name}: {width}x{height} is not a Minecraft skin layout (64x64, 64x32 or HD multiples)")

    scale = width // 64

    def crop(x: int, y: int) -> Image.Image:
        return skin.crop((x * scale, y * scale, (x + 8) * scale, (y + 8) * scale))

    face = crop(8, 8)
    hat = crop(40, 8)
    face.alpha_composite(hat)  # hat/hair layer sits on top of the face
    return face.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.NEAREST)


# --------------------------------------------------------------------------- #
# Online fetching
# --------------------------------------------------------------------------- #
def http_get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
        return response.read()


def http_json(url: str) -> dict | None:
    try:
        body = http_get(url)
    except urllib.error.HTTPError as error:
        if error.code in (204, 400, 404):
            return None
        raise
    return json.loads(body) if body.strip() else None


def fetch_bedrock_skin_url(gamertag: str) -> str | None:
    """GeyserMC global API: gamertag -> XUID -> cached skin texture id."""
    xuid_data = http_json(f"https://api.geysermc.org/v2/xbox/xuid/{urllib.parse.quote(gamertag)}")
    if not xuid_data or "xuid" not in xuid_data:
        return None
    skin_data = http_json(f"https://api.geysermc.org/v2/skin/{xuid_data['xuid']}")
    if not skin_data or not skin_data.get("texture_id"):
        return None
    return f"https://textures.minecraft.net/texture/{skin_data['texture_id']}"


def fetch_java_skin_url(username: str) -> str | None:
    """Mojang API: username -> UUID -> profile textures."""
    profile = http_json(f"https://api.mojang.com/users/profiles/minecraft/{urllib.parse.quote(username)}")
    if not profile or "id" not in profile:
        return None
    session = http_json(f"https://sessionserver.mojang.com/session/minecraft/profile/{profile['id']}")
    if not session:
        return None
    for prop in session.get("properties", []):
        if prop.get("name") == "textures":
            textures = json.loads(base64.b64decode(prop["value"]))
            return textures.get("textures", {}).get("SKIN", {}).get("url")
    return None


def fetch_skin(name: str, skins_dir: Path) -> bool:
    for label, resolver in (("Bedrock/Geyser", fetch_bedrock_skin_url), ("Java/Mojang", fetch_java_skin_url)):
        try:
            url = resolver(name)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            print(f"  ! {name}: {label} lookup failed ({error})")
            continue
        if url:
            data = http_get(url)
            (skins_dir / f"{name}.png").write_bytes(data)
            print(f"  + {name}: skin downloaded via {label}")
            return True
    print(f"  ! {name}: no skin found online — add skins/{name}.png manually")
    return False


# --------------------------------------------------------------------------- #
# Packaging
# --------------------------------------------------------------------------- #
# Bedrock reads each pack version component as an unsigned 16-bit integer
# (not stated in Microsoft's manifest docs, but builds stamped with
# [1, 261215, 143205] were rejected with "'modules/0/version' element is the
# wrong type" plus missing name / pack ID / version errors). Stay within range.
MAX_VERSION_COMPONENT = 65535


def next_version() -> list[int]:
    """Version from the current UTC time: [YY, MMDD, HHMM], e.g. [26, 1215, 1432].

    Bedrock caches packs by UUID + version, so every build needs a higher
    version or the game keeps the old textures. A timestamp always increases
    and needs no saved state. Each component stays well under 65535; the cost
    is one-minute resolution, so two builds in the same minute share a version.
    Must match buildVersion() in index.html.
    """
    now = datetime.now(timezone.utc)
    return [now.year % 100, now.month * 100 + now.day, now.hour * 100 + now.minute]


def validate_version(version: list[int]) -> None:
    if len(version) != 3 or not all(
        isinstance(part, int) and 0 <= part <= MAX_VERSION_COMPONENT for part in version
    ):
        raise ValueError(f"Invalid pack version {version}: need three integers in 0-{MAX_VERSION_COMPONENT}")


def set_manifest_versions(manifest_path: Path, version: list[int]) -> None:
    validate_version(version)
    manifest = json.loads(manifest_path.read_text())
    manifest["header"]["version"] = version
    for module in manifest["modules"]:
        module["version"] = version
    for dependency in manifest.get("dependencies", []):
        if dependency.get("uuid") in (BP_UUID, RP_UUID):
            dependency["version"] = version
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")


def make_pack_icon(heads: list[Image.Image]) -> Image.Image:
    icon = Image.new("RGBA", (128, 128), (40, 44, 52, 255))
    draw = ImageDraw.Draw(icon)
    draw.rectangle((8, 100, 120, 108), fill=(90, 96, 110, 255))  # the "bar"
    if heads:
        picks = heads[:3]
        for index, head in enumerate(picks):
            x = 64 - (len(picks) * 36) // 2 + index * 36
            icon.alpha_composite(head.resize((32, 32), Image.Resampling.NEAREST), (x, 60))
    else:
        for x in (36, 64, 92):
            draw.ellipse((x - 8, 68, x + 8, 84), fill=(230, 230, 230, 255))
    return icon


def build(skins_dir: Path, out_dir: Path) -> Path:
    skin_files = sorted(p for p in skins_dir.glob("*.png") if p.is_file())
    heads: dict[str, Image.Image] = {}
    for skin_path in skin_files:
        key = sanitise_key(skin_path.stem)
        if not key:
            print(f"  ! skipping {skin_path.name}: name has no usable characters")
            continue
        if key in heads:
            print(f"  ! skipping {skin_path.name}: duplicate of head '{key}'")
            continue
        try:
            heads[key] = extract_head(skin_path)
            print(f"  + head '{key}' from {skin_path.name}")
        except (ValueError, OSError) as error:
            print(f"  ! {error}")

    version = next_version()
    with tempfile.TemporaryDirectory() as tmp:
        staging = Path(tmp)
        bp_dir = staging / "LocatorHeads_BP"
        rp_dir = staging / "LocatorHeads_RP"
        shutil.copytree(TEMPLATE_DIR / "BP", bp_dir)
        shutil.copytree(TEMPLATE_DIR / "RP", rp_dir)

        texture_dir = rp_dir / "textures" / "locator_heads"
        texture_dir.mkdir(parents=True, exist_ok=True)
        for key, image in heads.items():
            image.save(texture_dir / f"{key}.png")

        (bp_dir / "scripts" / "heads.js").write_text(
            "// Generated by build_addon.py — do not edit.\n"
            f"export const HEADS = {json.dumps(sorted(heads))};\n"
        )

        icon = make_pack_icon(list(heads.values()))
        icon.save(bp_dir / "pack_icon.png")
        icon.save(rp_dir / "pack_icon.png")
        set_manifest_versions(bp_dir / "manifest.json", version)
        set_manifest_versions(rp_dir / "manifest.json", version)

        out_dir.mkdir(parents=True, exist_ok=True)
        addon_path = out_dir / "LocatorHeads.mcaddon"
        with zipfile.ZipFile(addon_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(staging.rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(staging).as_posix())

    print(f"\nBuilt {addon_path} (version {'.'.join(map(str, version))}, {len(heads)} head(s))")
    return addon_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fetch", nargs="+", metavar="NAME", default=[], help="player names to download skins for")
    parser.add_argument("--skins", type=Path, default=ROOT / "skins", help="folder of skin PNGs (default: ./skins)")
    parser.add_argument("--out", type=Path, default=ROOT / "dist", help="output folder (default: ./dist)")
    args = parser.parse_args()

    args.skins.mkdir(parents=True, exist_ok=True)
    if args.fetch:
        print("Fetching skins:")
        for name in args.fetch:
            fetch_skin(name, args.skins)
    print("Building heads:")
    build(args.skins, args.out)


if __name__ == "__main__":
    main()
