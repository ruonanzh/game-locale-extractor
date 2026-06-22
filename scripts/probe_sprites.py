"""Probe Demon Bluff for TextMeshPro / Unity sprite index mappings."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import UnityPy
from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator

GAME_ROOT = Path(r"e:\SteamLibrary\steamapps\common\Demon Bluff Demo")
DATA = GAME_ROOT / "Demon Bluff_Data"
UNITY = "2022.3.10f1"


def main() -> int:
    gen = TypeTreeGenerator(UNITY)
    gen.load_local_game(str(GAME_ROOT))

    # 1) Scan all asset files for TMP_SpriteAsset-like MonoBehaviours
    asset_files = list(DATA.glob("*.assets")) + list(
        (DATA / "StreamingAssets/aa/StandaloneWindows64").glob("*.bundle")
    )
    sprite_assets: list[t[str, dict]] = []
    for path in asset_files:
        env = UnityPy.load(str(path))
        env.typetree_generator = gen
        for obj in env.objects:
            if obj.type.name != "MonoBehaviour":
                continue
            try:
                d = obj.parse_as_dict()
            except Exception:
                continue
            script = d.get("m_Script") or {}
            cls = script.get("m_ClassName") or ""
            if "SpriteAsset" not in str(cls) and "TMP" not in str(cls):
                continue
            name = d.get("m_Name") or script.get("m_Name") or path.name
            sprite_assets.append((f"{path.name}:{name}", d))

    print(f"TMP/SpriteAsset MonoBehaviours found: {len(sprite_assets)}")
    for label, d in sprite_assets[:10]:
        keys = [k for k in d if "sprite" in k.lower() or "glyph" in k.lower()]
        print(label, "keys=", keys[:12])

    # 2) String search in binaries for hint paths
    for blob in [DATA / "resources.assets", DATA / "sharedassets0.assets"]:
        if not blob.is_file():
            continue
        raw = blob.read_bytes()
        hits = set(
            m.group(0).decode("ascii", "ignore")
            for m in re.finditer(rb"[A-Za-z0-9_./-]{0,40}[Ss]prite[A-Za-z0-9_./-]{0,40}", raw)
        )
        print(f"\n{blob.name} string hits ({len(hits)}):")
        for h in sorted(hits)[:25]:
            print(" ", h)

    # 3) catalog internal ids with sprite/icon
    cat = (DATA / "StreamingAssets/aa/catalog.json").read_text(encoding="utf-8")
    ids_ids = re.findall(r'"m_InternalId":"([^"]+)"', cat)
    for iid in locale_ids:
        low = iid.lower()
        if any(x in low for x in ("sprite", "icon", "glyph", "input", "keyboard", "tmp")):
            print("catalog:", iid)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
