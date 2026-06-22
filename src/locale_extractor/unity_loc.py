"""Unity Localization extraction core.

Unity's Localization package splits data across two asset kinds:

* ``SharedTableData`` (one per *table collection*, shared across locales):
  holds ``m_Entries`` of ``{ m_Id, m_Key }`` -- the stable string Key <-> Id map.
* ``StringTable`` (one per locale per collection): holds ``m_TableData`` of
  ``{ m_Id, m_Localized }`` -- the actual translated text keyed by Id.

To get a useful ``Key -> text`` mapping we read both and join on Id. The Ids
produced by Unity's default key generator are unique across the whole project,
so a single merged ``Id -> (collection, key)`` index is safe and lets us avoid
fragile cross-bundle PPtr resolution.

For IL2CPP games the MonoBehaviour typetrees are not embedded in the bundles;
UnityPy reconstructs them from ``GameAssembly.dll`` + ``global-metadata.dat`` via
``TypeTreeGenerator.load_local_game(game_root)``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

from locale_extractor.embedded_names import extract_embedded_character_names
from locale_extractor.text_clean import clean_localized_text
import UnityPy
from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator

_VERSION_RE = re.compile(rb"\d{4}\.\d+\.[0-9a-zA-Z]+")


@dataclass(frozen=True)
class ExtractConfig:
    """Inputs for one game's localization extraction."""

    game_root: Path
    bundles_dir: Path
    shared_bundle: str
    # locale code -> bundle filename, e.g. {"en": "...english(en)...bundle"}
    locale_bundles: dict[str, str]
    unity_version: str | None = None
    # collections to keep (substring match on m_TableCollectionName); empty = all
    include_collections: list[str] = field(default_factory=list)
    clean_text: bool = True
    enrich_sprites: bool = True
    sprite_labels: dict[str, dict[str, str]] = field(default_factory=dict)
    # Optional .assets file with embedded Character Names (locale blocks not in Addressables).
    embedded_assets: str | None = None
    embedded_locale: str = "zh-CN"
    embedded_lookback_bytes: int = 4000


@dataclass(frozen=True)
class LocaleEntry:
    collection: str
    key: str
    values: dict[str, str]  # locale code -> text


def detect_unity_version(bundle_path: Path) -> str | None:
    """Best-effort Unity version from a bundle header (e.g. ``2022.3.10f1``)."""
    head = bundle_path.read_bytes()[:256]
    match = _VERSION_RE.search(head)
    return match.group(0).decode("latin1") if match else None


def make_generator(game_root: Path, unity_version: str) -> TypeTreeGenerator:
    """Build a TypeTreeGenerator that auto-resolves IL2CPP typetrees."""
    generator = TypeTreeGenerator(unity_version)
    # load_local_game finds GameAssembly.dll + global-metadata.dat (IL2CPP) or
    # the Managed dll folder (Mono) under the game root automatically.
    generator.load_local_game(str(game_root))
    return generator


def iter_monobehaviours(
    bundle_path: Path, generator: TypeTreeGenerator
) -> Iterator[dict[str, Any]]:
    """Yield each MonoBehaviour in a bundle as a parsed dict (typetree-aware)."""
    env = UnityPy.load(str(bundle_path))
    env.typetree_generator = generator
    for obj in env.objects:
        if obj.type.name != "MonoBehaviour":
            continue
        try:
            tree = obj.parse_as_dict()
        except Exception:
            continue
        if isinstance(tree, dict):
            yield tree


def build_shared_index(
    shared_path: Path, generator: TypeTreeGenerator
) -> dict[int, tuple[str, str]]:
    """Merge all SharedTableData -> ``{id: (collection_name, key)}``."""
    index: dict[int, tuple[str, str]] = {}
    for tree in iter_monobehaviours(shared_path, generator):
        entries = tree.get("m_Entries")
        if not isinstance(entries, list) or "m_TableCollectionName" not in tree:
            continue
        collection = str(tree.get("m_TableCollectionName") or "")
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            entry_id = entry.get("m_Id")
            key = entry.get("m_Key")
            if entry_id is None or key is None:
                continue
            index[int(entry_id)] = (collection, str(key))
    return index


def build_locale_map(
    bundle_path: Path, generator: TypeTreeGenerator
) -> dict[int, str]:
    """StringTable -> ``{id: localized_text}`` for a single locale bundle."""
    out: dict[int, str] = {}
    for tree in iter_monobehaviours(bundle_path, generator):
        table_data = tree.get("m_TableData")
        if not isinstance(table_data, list):
            continue
        for entry in table_data:
            if not isinstance(entry, dict):
                continue
            entry_id = entry.get("m_Id")
            text = entry.get("m_Localized")
            if entry_id is None or not text:
                continue
            out[int(entry_id)] = str(text)
    return out


def extract(config: ExtractConfig) -> list[LocaleEntry]:
    """Run the full join and return one entry per (collection, key)."""
    shared_path = config.bundles_dir / config.shared_bundle
    if not shared_path.is_file():
        raise FileNotFoundError(f"shared bundle not found: {shared_path}")

    unity_version = config.unity_version or detect_unity_version(shared_path)
    if not unity_version:
        raise RuntimeError(
            "could not detect Unity version; set unity_version in the game config"
        )

    generator = make_generator(config.game_root, unity_version)
    shared_index = build_shared_index(shared_path, generator)

    locale_maps: dict[str, dict[int, str]] = {}
    for code, filename in config.locale_bundles.items():
        path = config.bundles_dir / filename
        if not path.is_file():
            raise FileNotFoundError(f"locale bundle not found ({code}): {path}")
        locale_maps[code] = build_locale_map(path, generator)

    includes = [c.lower() for c in config.include_collections]

    entries: list[LocaleEntry] = []
    for entry_id, (collection, key) in sorted(shared_index.items()):
        if includes and not any(inc in collection.lower() for inc in includes):
            continue
        values = {
            code: (
                clean_localized_text(
                    locale_maps[code][entry_id],
                    locale=code,
                    sprite_labels=config.sprite_labels
                    if config.enrich_sprites
                    else None,
                )
                if config.clean_text
                else locale_maps[code][entry_id]
            )
            for code in config.locale_bundles
            if entry_id in locale_maps[code]
        }
        if not values:
            continue
        entries.append(LocaleEntry(collection=collection, key=key, values=values))

    if config.embedded_assets:
        entries = _merge_embedded_character_names(entries, config)

    return entries


def _merge_embedded_character_names(
    entries: list[LocaleEntry], config: ExtractConfig
) -> list[LocaleEntry]:
    """Fill missing Character Names locale text from embedded shared assets."""
    assets_path = config.game_root / config.embedded_assets
    if not assets_path.is_file():
        raise FileNotFoundError(f"embedded assets not found: {assets_path}")

    zh_code = "zh" if config.embedded_locale.startswith("zh") else config.embedded_locale

    name_rows: dict[str, LocaleEntry] = {}
    english_names: set[str] = set()
    for entry in entries:
        if entry.collection != "Character Names":
            continue
        if entry.key.startswith("characterNamePast_"):
            continue
        en = entry.values.get("en")
        if not en:
            continue
        english_names.add(en)
        if zh_code not in entry.values:
            name_rows[entry.key] = entry

    if not name_rows:
        return entries

    embedded = extract_embedded_character_names(
        assets_path,
        english_names,
        locale=config.embedded_locale,
        lookback_bytes=config.embedded_lookback_bytes,
    )

    by_key: dict[tuple[str, str], LocaleEntry] = {
        (e.collection, e.key): e for e in entries
    }
    filled = 0
    for key, entry in name_rows.items():
        en = entry.values["en"]
        zh_pair = embedded.get(en)
        if not zh_pair:
            continue
        zh, zh_past = zh_pair
        updated = dict(entry.values)
        updated[zh_code] = zh
        by_key[(entry.collection, entry.key)] = LocaleEntry(
            collection=entry.collection, key=entry.key, values=updated
        )
        filled += 1

        past_key = key.replace("characterName_", "characterNamePast_", 1)
        past_entry = by_key.get(("Character Names", past_key))
        if past_entry is not None and zh_code not in past_entry.values:
            past_values = dict(past_entry.values)
            past_values[zh_code] = zh_past
            by_key[("Character Names", past_key)] = LocaleEntry(
                collection=past_entry.collection,
                key=past_entry.key,
                values=past_values,
            )

    if filled:
        print(
            f"[locale-extractor] embedded Character Names: filled {filled}/{len(name_rows)} "
            f"from {assets_path.name}"
        )

    return list(by_key.values())
