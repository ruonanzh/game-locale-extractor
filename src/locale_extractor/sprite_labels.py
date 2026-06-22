"""Load and apply per-game sprite semantic labels."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

# ``icon:81`` / ``key:space`` -> {en, zh}
SpriteLabelMap = dict[str, dict[str, str]]


def _parse_label_entries(raw: dict) -> SpriteLabelMap:
    labels: SpriteLabelMap = {}
    for key, value in raw.items():
        if not isinstance(value, dict):
            continue
        entry: dict[str, str] = {}
        for lang in ("en", "zh"):
            text = value.get(lang)
            if isinstance(text, str) and text.strip():
                entry[lang] = text.strip()
        if entry:
            labels[str(key)] = entry
    return labels


def load_sprite_labels(path: Path) -> SpriteLabelMap:
    """Load sprite labels from ``*_sprites.json`` or ``*_sprites.toml``."""
    if not path.is_file():
        return {}

    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}
        return _parse_label_entries(data)

    data = tomllib.loads(path.read_text(encoding="utf-8"))
    raw = data.get("sprite_labels")
    if not isinstance(raw, dict):
        return {}
    return _parse_label_entries(raw)


def resolve_sprite_labels(game_id: str, games_dir: Path) -> SpriteLabelMap:
    """Default paths: ``games/<game_id>_sprites.json`` then ``.toml``."""
    for suffix in (".json", ".toml"):
        path = games_dir / f"{game_id}_sprites{suffix}"
        labels = load_sprite_labels(path)
        if labels:
            return labels
    return {}
