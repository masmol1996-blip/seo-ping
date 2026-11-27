"""Quellen für die Linkseite. Jede Quelle liefert eine Liste von Items (dicts)."""
from __future__ import annotations


class SourceError(Exception):
    """Quelle nicht abrufbar – der Lauf nutzt dann die letzte bekannte Liste."""


def item(platform: str, title: str, url: str, date: str | None = None,
         image: str | None = None, **extra) -> dict:
    data = {"platform": platform, "title": title.strip(), "url": url}
    if date:
        data["date"] = date
    if image:
        data["image"] = image
    data.update({k: v for k, v in extra.items() if v})
    return data
