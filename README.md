# game-locale-extractor

Extract **Unity Localization** string tables from shipped games (including
**IL2CPP** builds) and join them into a `Key / language` mapping JSON that
game-playing agents (e.g. `claw-gamer`) can consume as a knowledge base.

It is intentionally a standalone tool: the heavy reverse-engineering deps
(`UnityPy`, `TypeTreeGeneratorAPI` + native libs) stay isolated from the agent
runtimes. The output is a plain JSON artifact; consumers only read that file.

## How it works

Unity's Localization package stores data in two asset kinds:

- **`SharedTableData`** (per *table collection*, shared across locales) -- the
  stable `Key <-> Id` map (`m_Entries`).
- **`StringTable`** (per locale) -- the translated text keyed by `Id`
  (`m_TableData` of `{ m_Id, m_Localized }`).

We read both, merge `Id -> (collection, key)` from the shared bundle, then join
each locale's `Id -> text`. For IL2CPP games, UnityPy reconstructs the
MonoBehaviour typetrees from `GameAssembly.dll` + `global-metadata.dat` via
`TypeTreeGenerator.load_local_game(game_root)` -- no manual Il2CppDumper step.

Some builds (including Demon Bluff Demo) ship **Character Names** Chinese text
only inside a main `.assets` file (`sharedassets0.assets`), not in the
Addressables zh StringTable bundle. When `embedded_assets` is set in the game
config, those rows are merged into the JSON after the bundle pass.

## Install

```bash
pdm install            # or: pip install -e .
```

Requires Python >= 3.10. `TypeTreeGeneratorAPI` ships native binaries.

## Usage

Each game has a config under `games/<id>.toml` describing where its bundles are
and which locale bundles to read:

```bash
pdm run extract --game demon_bluff
# -> out/demon_bluff_localization.json
```

Overrides:

```bash
pdm run extract --game demon_bluff --game-root "E:/path/to/Game"
pdm run extract --config games/demon_bluff.toml --out out/db.json
```

### Output

A JSON array of one row per `(collection, key)`:

```json
[
  { "collection": "UI", "key": "menu.play", "en": "Play", "zh": "开始" }
]
```

`key` / `en` align with English-only wikis; `zh` is the Chinese help-library text.

Localized strings are **cleaned by default**: formatting markup (`<b>`, `<color=...>`,
`<=...>`) and newlines are stripped. Sprite tags become readable labels via
`games/<game_id>_sprites.json` (e.g. `<sprite=81>` → `可发动能力的人物图标` in
`zh`, `<sprite name="space">` → `Space键`). Use `--raw-text` to skip cleaning,
`--no-sprite-labels` to keep `[icon:…]` / `[key:…]` placeholders.

## Adding a new game

1. Find the game's Addressables bundle dir (e.g.
   `<Game>_Data/StreamingAssets/aa/StandaloneWindows64`).
2. Identify `localization-assets-shared_*.bundle` and the per-locale
   `localization-string-tables-*_*.bundle` files.
3. Copy `games/demon_bluff.toml` to `games/<id>.toml` and edit paths/locales.
4. Optionally add `games/<id>_sprites.json` for sprite/key readable labels.
5. Run `pdm run extract --game <id>`.
