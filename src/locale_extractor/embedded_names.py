"""Extract Character Names zh text embedded in Unity .assets files.

Demon Bluff (and some other builds) ship Character Names in Addressables zh
StringTables empty while the runtime table lives inside a main assets file
(e.g. ``sharedassets0.assets``). Each entry stores locale blocks as Unity
length-prefixed UTF-8 strings (4-byte aligned), keyed internally by English
role names that appear shortly before the ``zh-CN`` block.
"""

from __future__ import annotations

import re
import struct
from pathlib import Path

_LOCALE_CODE = re.compile(r"^[a-z]{2}(?:-[A-Z]{2})?$")
_ZH_NAME = re.compile(r"^[\u4e00-\u9fff]{2,12}$")
_ID_RE = re.compile(r"^[a-z][a-z0-9_]*_\d+$")


def _align4(pos: int) -> int:
    return (pos + 3) & ~3


def _read_str(data: bytes, pos: int) -> tuple[str | None, int]:
    pos = _align4(pos)
    if pos + 4 > len(data):
        return None, pos
    length = struct.unpack_from("<I", data, pos)[0]
    if not (1 <= length <= 120) or pos + 4 + length > len(data):
        return None, pos + 1
    try:
        text = data[pos + 4 : pos + 4 + length].decode("utf-8")
    except UnicodeDecodeError:
        return None, pos + 1
    return text, _align4(pos + 4 + length)


def _read_locale_entry(data: bytes, pos: int) -> tuple[str, str, str, int] | None:
    locale, pos = _read_str(data, pos)
    if locale is None or not _LOCALE_CODE.match(locale):
        return None
    name, pos = _read_str(data, pos)
    past, pos = _read_str(data, pos)
    if name is None:
        return None
    return locale, name, past or name, pos


def _iter_zh_cn_name_blocks(data: bytes) -> list[tuple[str, str, int]]:
    """Yield ``(zh, zh_past, offset)`` for short Character-Name style zh-CN rows."""
    marker = b"\x05\x00\x00\x00zh-CN"
    out: list[tuple[str, str, int]] = []
    start = 0
    while True:
        hit = data.find(marker, start)
        if hit < 0:
            break
        entry = _read_locale_entry(data, hit)
        if entry:
            _, zh, zh_past, _ = entry
            if _ZH_NAME.fullmatch(str(zh)) and len(str(zh_past)) <= 20:
                out.append((str(zh), str(zh_past), hit))
        start = hit + 1
    return out


def _english_name_before(
    data: bytes,
    zh_offset: int,
    english_names: set[str],
    *,
    window: int,
) -> str | None:
    best: tuple[int, str] | None = None
    lo = max(0, zh_offset - window)
    for pos in range(lo, zh_offset, 4):
        text, _ = _read_str(data, pos)
        if text not in english_names:
            continue
        dist = zh_offset - pos
        if best is None or dist < best[0]:
            best = (dist, text)
    return best[1] if best else None


def extract_embedded_character_names(
    assets_path: Path,
    english_names: set[str],
    *,
    locale: str = "zh-CN",
    lookback_bytes: int = 4000,
) -> dict[str, tuple[str, str]]:
    """Map English role name -> ``(localized_name, localized_past)`` from embedded assets."""
    if locale != "zh-CN":
        raise ValueError(f"unsupported embedded locale: {locale}")

    data = assets_path.read_bytes()
    blocks = _iter_zh_cn_name_blocks(data)

    by_english: dict[str, tuple[str, str]] = {}
    for zh, zh_past, offset in blocks:
        english = _english_name_before(
            data, offset, english_names, window=lookback_bytes
        )
        if not english or english in by_english:
            continue
        by_english[english] = (zh, zh_past)
    return by_english
