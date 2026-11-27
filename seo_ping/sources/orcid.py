"""Veröffentlichungen über die offene ORCID-API (Ersatz für ResearchGate-Scraping)."""
from __future__ import annotations

import requests

from . import SourceError, item


def _get(d, *path):
    for key in path:
        if not isinstance(d, dict):
            return None
        d = d.get(key)
    return d


def parse_works(data: dict, max_items: int) -> list[dict]:
    items = []
    for group in data.get("group", []):
        summaries = group.get("work-summary") or []
        if not summaries:
            continue
        w = summaries[0]
        title = _get(w, "title", "title", "value")
        if not title:
            continue
        url = _get(w, "url", "value")
        for ext in _get(w, "external-ids", "external-id") or []:
            if ext.get("external-id-type") == "doi" and ext.get("external-id-value"):
                url = f"https://doi.org/{ext['external-id-value']}"
                break
        if not url:
            continue
        year = _get(w, "publication-date", "year", "value")
        items.append(item("researchgate", title, url, date=year))
    items.sort(key=lambda i: i.get("date") or "", reverse=True)
    return items[:max_items]


def collect(http, cfg: dict, **_) -> list[dict]:
    orcid = (cfg.get("orcid_id") or "").strip()
    if not orcid:
        return []  # nicht konfiguriert → still überspringen, manuelle Einträge greifen
    url = f"https://pub.orcid.org/v3.0/{orcid}/works"
    try:
        r = http.get(url, headers={"Accept": "application/json"})
    except requests.RequestException as exc:
        raise SourceError(f"ORCID nicht erreichbar ({type(exc).__name__})") from exc
    if r.status_code != 200:
        raise SourceError(f"ORCID liefert HTTP {r.status_code}")
    return parse_works(r.json(), int(cfg.get("max_items", 20)))
