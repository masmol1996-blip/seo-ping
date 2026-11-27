"""Materialnest: neueste Produktseiten aus dem Sitemap-Scan (keine Extra-Abrufe)."""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from . import SourceError, item

SUFFIX = re.compile(r"\s*[|–—-]\s*Materialnest.*$", re.IGNORECASE)


def clean_title(title: str | None, url: str) -> str:
    if not title:
        return urlsplit(url).path.strip("/").replace("-", " ").replace("/", " · ")
    return SUFFIX.sub("", title).strip() or title


def collect(http, cfg: dict, pages: dict, **_) -> list[dict]:
    host = cfg.get("host", "materialnest.de")
    depth = int(cfg.get("item_path_depth", 2))
    candidates = []
    for order, (url, rec) in enumerate(pages.items()):
        if rec.get("host") != host:
            continue
        segments = [s for s in urlsplit(url).path.split("/") if s]
        if len(segments) != depth:
            continue
        candidates.append((rec.get("first_seen", ""), -order, url, rec))
    if not candidates:
        raise SourceError(f"keine Produktseiten von {host} im Scan gefunden")
    candidates.sort(reverse=True)  # zuerst neu entdeckte, sonst Sitemap-Reihenfolge
    items = []
    for first_seen, _, url, rec in candidates[: int(cfg.get("max_items", 12))]:
        links = rec.get("eduki_links") or []
        items.append(item("materialnest", clean_title(rec.get("title"), url), url,
                          date=(first_seen or "")[:10] or None,
                          eduki_url=links[0] if links else None))
    return items
