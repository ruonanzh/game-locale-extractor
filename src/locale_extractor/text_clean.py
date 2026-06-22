"""
Strip Unity rich-text markup and line breaks from localized strings.

Game UI copy often embeds TextMeshPro-style tags (<b>, <color=...>, <size=...>)
and literal \\n / newline separators. For agent knowledge bases we want plain
readable text instead.

``<sprite=81>`` (icon index) and ``<sprite name="space">`` (named key) are
converted to ``[icon:…]`` / ``[key:…]`` placeholders, then optionally
replaced with human-readable labels from ``games/<id>_sprites.toml``.
"""

from __future__ import annotations

import re

from locale_extractor.sprite_labels import SpriteLabelMap

# Icon index vs named key — kept distinct so e.g. icon:3 (Undo) != key:3 (number key).
_SPRITE_NUM = re.compile(r"<sprite=(\d+)\s*/?>", re.IGNORECASE)
_SPRITE_NAME = re.compile(r'<sprite\s+name="([^"]+)"\s*/?>', re.IGNORECASE)
_PLACEHOLDER = re.compile(r"\[(icon|key):([^\]]+)\]")
# Remaining Unity / TextMeshPro formatting tags.
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def _lookup_label(
    kind: str, sprite_id: str, *, locale: str, labels: SpriteLabelMap
) -> str | None:
    key = f"{kind}:{sprite_id}"
    entry = labels.get(key)
    if not entry:
        return None
    if locale in entry:
        return entry[locale]
    return entry.get("en")


def enrich_sprite_placeholders(
    text: str, labels: SpriteLabelMap, *, locale: str
) -> str:
    """Replace ``[icon:81]`` / ``[key:space]`` with readable per-locale labels."""

    def repl(match: re.Match[str]) -> str:
        kind, sprite_id = match.group(1), match.group(2)
        label = _lookup_label(kind, sprite_id, locale=locale, labels=labels)
        if label:
            return f"{label} "
        return match.group(0)

    return _PLACEHOLDER.sub(repl, text)


def clean_localized_text(
    text: str,
    *,
    locale: str | None = None,
    sprite_labels: SpriteLabelMap | None = None,
) -> str:
    """Return plain text; optionally substitute sprite placeholders with labels."""
    if not text:
        return text
    cleaned = (
        text.replace("\\n", " ")
        .replace("\r\n", " ")
        .replace("\n", " ")
        .replace("\r", " ")
    )
    cleaned = _SPRITE_NAME.sub(r"[key:\1]", cleaned)
    cleaned = _SPRITE_NUM.sub(r"[icon:\1]", cleaned)
    cleaned = _TAG_RE.sub("", cleaned)
    cleaned = _WS_RE.sub(" ", cleaned).strip()
    if sprite_labels and locale:
        cleaned = enrich_sprite_placeholders(cleaned, sprite_labels, locale=locale)
        cleaned = _WS_RE.sub(" ", cleaned).strip()
    return cleaned
