"""game-locale-extractor: Unity Localization string-table extractor.

Pulls ``SharedTableData`` (Key <-> Id) and per-locale ``StringTable``
(Id -> text) out of Unity Addressables bundles -- including IL2CPP games via
UnityPy's TypeTreeGenerator -- and joins them into a Key/lang mapping that
game-playing agents (e.g. claw-gamer) can consume as a knowledge base.
"""

__version__ = "0.1.0"
