"""Baut feed/profile-feed.json – die Datenquelle der Linkseite auf der Website."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SECTIONS = [
    ("materialnest", "Neu bei Materialnest"),
    ("youtube", "Neue Videos auf YouTube"),
    ("researchgate", "Veröffentlichungen"),
    ("instagram", "Instagram"),
    ("pinterest", "Pinterest"),
]


def build(config: dict[str, Any], items_by_source: dict[str, list[dict]], now: str) -> dict[str, Any]:
    by_platform: dict[str, list[dict]] = {}
    for source, items in items_by_source.items():
        if source == "eduki":
            continue  # eduki-Links hängen an den Materialnest-Items (eduki_url)
        for it in items:
            bucket = by_platform.setdefault(it["platform"], [])
            if all(existing["url"] != it["url"] for existing in bucket):
                bucket.append(it)
    sections = []
    known = {p for p, _ in SECTIONS}
    for platform, title in SECTIONS + [(p, p.capitalize()) for p in by_platform if p not in known]:
        if by_platform.get(platform):
            sections.append({"platform": platform, "title": title, "items": by_platform[platform]})
    return {
        "version": 1,
        "generated_at": now,
        "person": config.get("person", {}),
        "profiles": config.get("profiles", []),
        "eduki_material_count": len(items_by_source.get("eduki", [])),
        "sections": sections,
    }


def _comparable(feed: dict[str, Any]) -> str:
    return json.dumps({k: v for k, v in feed.items() if k != "generated_at"},
                      ensure_ascii=False, sort_keys=True)


def write_if_changed(path: str | Path, feed: dict[str, Any]) -> bool:
    """Schreibt nur bei inhaltlicher Änderung – sonst bleibt der Zeitstempel stehen."""
    p = Path(path)
    if p.exists():
        try:
            if _comparable(json.loads(p.read_text(encoding="utf-8"))) == _comparable(feed):
                return False
        except json.JSONDecodeError:
            pass
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(feed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return True
