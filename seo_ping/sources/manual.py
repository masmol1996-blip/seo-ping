"""Handgepflegte Einträge aus config.yaml."""
from __future__ import annotations

from . import item


def collect(http, cfg: dict, **_) -> list[dict]:
    out = []
    for raw in cfg.get("items") or []:
        if raw.get("url") and raw.get("platform"):
            out.append(item(raw["platform"], raw.get("title") or raw["url"], raw["url"],
                            date=str(raw["date"]) if raw.get("date") else None,
                            image=raw.get("image")))
    return out
