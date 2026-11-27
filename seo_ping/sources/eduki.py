"""eduki: Material-Links, die auf deinen eigenen Seiten stehen.

eduki selbst wird dafür nicht abgefragt – die Autorenseite lädt ihre Liste nur per
JavaScript, und die Verkäufer-API braucht einen Login. Materialnest verlinkt aber
jedes Material, also lesen wir die Links beim Sitemap-Scan einfach mit.
"""
from __future__ import annotations

from . import SourceError, item
from .materialnest import clean_title


def collect(http, cfg: dict, pages: dict, **_) -> list[dict]:
    found: dict[str, str] = {}
    for url, rec in pages.items():
        for link in rec.get("eduki_links") or []:
            found.setdefault(link, clean_title(rec.get("title"), url))
    if not found:
        raise SourceError("keine eduki-Links auf den eigenen Seiten gefunden")
    return [item("eduki", title, link) for link, title in sorted(found.items())]
