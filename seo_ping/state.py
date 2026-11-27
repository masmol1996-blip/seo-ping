"""Persistenter Zustand zwischen den Läufen (state.json, wird vom Workflow committet)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

EMPTY: dict[str, Any] = {
    "version": 1,
    "pages": {},         # url → {hash, etag, last_modified, title, first_seen, last_changed, eduki_links}
    "items": {},         # quelle → letzte erfolgreiche Item-Liste (Fallback bei Fehlern)
    "health": {},        # url → {status, checked_at, ok}
    "last_submission": {},  # host → {at, count, status}
}


def load(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        return json.loads(json.dumps(EMPTY))
    data = json.loads(p.read_text(encoding="utf-8"))
    for key, value in EMPTY.items():
        data.setdefault(key, json.loads(json.dumps(value)))
    return data


def save(path: str | Path, data: dict[str, Any]) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    if not p.exists() or p.read_text(encoding="utf-8") != text:
        p.write_text(text, encoding="utf-8")
