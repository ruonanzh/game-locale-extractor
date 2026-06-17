"""CLI for game-locale-extractor.

Usage:
    locale-extractor --game demon_bluff
    locale-extractor --config games/demon_bluff.toml --out out/demon_bluff.json
    locale-extractor --game demon_bluff --game-root "E:/path/to/Game"
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from pathlib import Path

from locale_extractor.unity_loc import ExtractConfig, extract

_REPO_ROOT = Path(__file__).resolve().parents[2]
_GAMES_DIR = _REPO_ROOT / "games"
_OUT_DIR = _REPO_ROOT / "out"


def _resolve_config_path(args: argparse.Namespace) -> Path:
    if args.config:
        return Path(args.config).resolve()
    if args.game:
        return (_GAMES_DIR / f"{args.game}.toml").resolve()
    raise SystemExit("error: pass --game <id> or --config <path>")


def _load_config(path: Path, args: argparse.Namespace) -> tuple[str, ExtractConfig]:
    if not path.is_file():
        raise SystemExit(f"error: game config not found: {path}")
    data = tomllib.loads(path.read_text(encoding="utf-8"))

    game_id = str(data.get("game_id") or path.stem)
    game_root = Path(args.game_root or data["game_root"]).resolve()
    bundles_dir = game_root / str(data["bundles_dir"])

    locale_bundles = data.get("locale_bundles") or {}
    if not isinstance(locale_bundles, dict) or not locale_bundles:
        raise SystemExit(f"error: {path} must define a non-empty [locale_bundles]")

    config = ExtractConfig(
        game_root=game_root,
        bundles_dir=bundles_dir,
        shared_bundle=str(data["shared_bundle"]),
        locale_bundles={str(k): str(v) for k, v in locale_bundles.items()},
        unity_version=data.get("unity_version"),
        include_collections=list(data.get("include_collections") or []),
    )
    return game_id, config


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="locale-extractor",
        description="Extract Unity Localization string tables into Key/lang JSON.",
    )
    parser.add_argument("--game", help="Game id; loads games/<id>.toml")
    parser.add_argument("--config", help="Explicit path to a game config TOML")
    parser.add_argument("--game-root", help="Override game_root from the config")
    parser.add_argument("--out", help="Output JSON path (default out/<game>_localization.json)")
    parser.add_argument(
        "--indent", type=int, default=2, help="JSON indent (default 2)"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config_path = _resolve_config_path(args)
    game_id, config = _load_config(config_path, args)

    print(f"[locale-extractor] game={game_id} root={config.game_root}")
    print(f"[locale-extractor] bundles_dir={config.bundles_dir}")
    print(f"[locale-extractor] locales={list(config.locale_bundles)}")

    entries = extract(config)

    rows = [
        {"collection": e.collection, "key": e.key, **e.values} for e in entries
    ]

    out_path = Path(args.out).resolve() if args.out else _OUT_DIR / f"{game_id}_localization.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(rows, ensure_ascii=False, indent=args.indent), encoding="utf-8"
    )
    print(f"[locale-extractor] wrote {len(rows)} entries -> {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
