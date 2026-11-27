"""YouTube: offizieller RSS-Feed eines Kanals (kein API-Key nötig)."""
from __future__ import annotations

import xml.etree.ElementTree as ET

import requests

from . import SourceError, item

ATOM = "{http://www.w3.org/2005/Atom}"
MEDIA = "{http://search.yahoo.com/mrss/}"
YT = "{http://www.youtube.com/xml/schemas/2015}"


def parse_feed(content: bytes, max_items: int) -> list[dict]:
    root = ET.fromstring(content)
    items = []
    for entry in root.findall(f"{ATOM}entry")[:max_items]:
        video_id = entry.findtext(f"{YT}videoId")
        link = entry.find(f"{ATOM}link")
        url = link.get("href") if link is not None else f"https://www.youtube.com/watch?v={video_id}"
        thumb = entry.find(f"{MEDIA}group/{MEDIA}thumbnail")
        items.append(item(
            "youtube",
            entry.findtext(f"{ATOM}title") or "Video",
            url,
            date=(entry.findtext(f"{ATOM}published") or "")[:10] or None,
            image=thumb.get("url") if thumb is not None else None,
        ))
    return items


def collect(http, cfg: dict, **_) -> list[dict]:
    channel = cfg.get("channel_id")
    if not channel:
        raise SourceError("keine channel_id in config.yaml")
    url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel}"
    try:
        r = http.get(url)
    except requests.RequestException as exc:
        raise SourceError(f"Feed nicht erreichbar ({type(exc).__name__})") from exc
    if r.status_code != 200:
        raise SourceError(f"Feed liefert HTTP {r.status_code}")
    try:
        return parse_feed(r.content, int(cfg.get("max_items", 12)))
    except ET.ParseError as exc:
        raise SourceError(f"Feed nicht lesbar: {exc}") from exc
