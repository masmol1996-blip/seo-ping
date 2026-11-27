"""Sitemaps lesen und geänderte Seiten per Inhalts-Hash erkennen."""
from __future__ import annotations

import gzip
import hashlib
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any

import requests

from .http import Http

NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
SKIP_TAGS = {"script", "style", "noscript", "svg", "template", "iframe"}


@dataclass
class SitemapEntry:
    url: str
    lastmod: str | None = None


@dataclass
class PageInfo:
    url: str
    status: int
    hash: str | None = None
    title: str | None = None
    etag: str | None = None
    last_modified: str | None = None
    eduki_links: list[str] = field(default_factory=list)
    not_modified: bool = False
    error: str | None = None


@dataclass
class SiteScan:
    host: str
    entries: list[SitemapEntry] = field(default_factory=list)
    new: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    unchanged: int = 0
    removed: list[str] = field(default_factory=list)
    broken: list[tuple[str, str]] = field(default_factory=list)
    lastmod_reliable: bool = False
    error: str | None = None

    @property
    def to_submit(self) -> list[str]:
        # Gelöschte Seiten meldet IndexNow ebenfalls – Suchmaschinen sehen dann den 404.
        return self.new + self.changed + self.removed


# --------------------------------------------------------------------------- Sitemap

def _xml(content: bytes) -> ET.Element:
    if content[:2] == b"\x1f\x8b":
        content = gzip.decompress(content)
    return ET.fromstring(content)


def parse_sitemap(content: bytes) -> tuple[list[SitemapEntry], list[str]]:
    """Gibt (URL-Einträge, Unter-Sitemaps) zurück."""
    root = _xml(content)
    tag = root.tag.replace(NS, "")
    if tag == "sitemapindex":
        subs = [(el.findtext(f"{NS}loc") or "").strip() for el in root.findall(f"{NS}sitemap")]
        return [], [s for s in subs if s]
    entries = []
    for el in root.findall(f"{NS}url"):
        loc = (el.findtext(f"{NS}loc") or "").strip()
        if loc:
            lastmod = (el.findtext(f"{NS}lastmod") or "").strip() or None
            entries.append(SitemapEntry(loc, lastmod))
    return entries, []


def fetch_sitemap(http: Http, url: str, _depth: int = 0) -> list[SitemapEntry]:
    r = http.get(url)
    r.raise_for_status()
    entries, subs = parse_sitemap(r.content)
    if _depth < 2:
        for sub in subs:
            entries.extend(fetch_sitemap(http, sub, _depth + 1))
    seen, unique = set(), []
    for e in entries:
        if e.url not in seen:
            seen.add(e.url)
            unique.append(e)
    return unique


def lastmod_is_reliable(entries: list[SitemapEntry]) -> bool:
    """Viele Next.js-Sitemaps setzen lastmod bei jedem Abruf auf „jetzt“ – dann ist es wertlos."""
    values = [e.lastmod for e in entries if e.lastmod]
    if len(values) < len(entries) or len(entries) < 2:
        return False
    return len(set(values)) > 1


# --------------------------------------------------------------------------- Seiten

class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0
        self.in_title = False
        self.title = ""
        self.og_title = None
        self.description = None
        self.canonical = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in SKIP_TAGS:
            self.skip += 1
        elif tag == "title":
            self.in_title = True
        elif tag == "meta":
            prop = (a.get("property") or a.get("name") or "").lower()
            if prop == "og:title":
                self.og_title = a.get("content")
            elif prop == "description":
                self.description = a.get("content")
        elif tag == "link" and (a.get("rel") or "").lower() == "canonical":
            self.canonical = a.get("href")

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS and self.skip:
            self.skip -= 1
        elif tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.skip:
            self.parts.append(data)


def fingerprint(html: str) -> tuple[str, str | None]:
    """Hash über den sichtbaren Text + Titel/Description/Canonical.

    Skripte, Styles und Attribute fliegen raus – Build-IDs, Nonces und
    Asset-Hashes eines neuen Deploys lösen so keine Falschmeldung aus.
    """
    p = _TextExtractor()
    p.feed(html)
    p.close()
    text = re.sub(r"\s+", " ", " ".join(p.parts)).strip()
    meta = "|".join(x or "" for x in (p.title.strip(), p.description, p.canonical))
    digest = hashlib.sha256(f"{meta}\n{text}".encode("utf-8")).hexdigest()[:20]
    title = (p.og_title or p.title or "").strip() or None
    return digest, title


def fetch_page(http: Http, url: str, previous: dict[str, Any] | None,
               eduki_pattern: re.Pattern | None) -> PageInfo:
    headers = {}
    if previous and previous.get("hash"):
        if previous.get("etag"):
            headers["If-None-Match"] = previous["etag"]
        if previous.get("last_modified"):
            headers["If-Modified-Since"] = previous["last_modified"]
    try:
        r = http.get(url, headers=headers)
    except requests.RequestException as exc:
        return PageInfo(url, 0, error=type(exc).__name__)
    if r.status_code == 304 and previous:
        return PageInfo(url, 304, hash=previous.get("hash"), title=previous.get("title"),
                        etag=previous.get("etag"), last_modified=previous.get("last_modified"),
                        eduki_links=previous.get("eduki_links", []), not_modified=True)
    if r.status_code >= 400:
        return PageInfo(url, r.status_code, error=f"HTTP {r.status_code}")
    html = r.text
    digest, title = fingerprint(html)
    links: list[str] = []
    if eduki_pattern:
        links = sorted(set(m.group(0).rstrip("\\/.,)") for m in eduki_pattern.finditer(html)))
    return PageInfo(url, r.status_code, hash=digest, title=title, etag=r.headers.get("ETag"),
                    last_modified=r.headers.get("Last-Modified"), eduki_links=links)


def scan_site(http: Http, site: dict[str, Any], pages: dict[str, Any], now: str,
              workers: int = 4, eduki_pattern: re.Pattern | None = None) -> SiteScan:
    host = site["host"]
    scan = SiteScan(host)
    try:
        scan.entries = fetch_sitemap(http, site["sitemap"])
    except (requests.RequestException, ET.ParseError) as exc:
        scan.error = f"Sitemap nicht lesbar: {exc}"
        return scan
    scan.lastmod_reliable = lastmod_is_reliable(scan.entries)

    to_fetch: list[SitemapEntry] = []
    for e in scan.entries:
        prev = pages.get(e.url)
        if scan.lastmod_reliable and prev and prev.get("hash") and prev.get("lastmod") == e.lastmod:
            scan.unchanged += 1  # lastmod verlässlich und gleich → nicht abrufen
            continue
        to_fetch.append(e)

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        results = list(pool.map(lambda e: (e, fetch_page(http, e.url, pages.get(e.url), eduki_pattern)), to_fetch))

    for e, info in results:
        prev = pages.get(e.url)
        if info.error:
            scan.broken.append((e.url, info.error))
            continue
        record = dict(prev or {})
        record.update({
            "hash": info.hash, "title": info.title, "etag": info.etag,
            "last_modified": info.last_modified, "lastmod": e.lastmod,
            "eduki_links": info.eduki_links, "host": host,
        })
        record.setdefault("first_seen", now)
        if not prev or not prev.get("hash"):
            scan.new.append(e.url)
            record["last_changed"] = now
        elif prev.get("hash") != info.hash:
            scan.changed.append(e.url)
            record["last_changed"] = now
        else:
            scan.unchanged += 1
        pages[e.url] = record

    current = {e.url for e in scan.entries}
    for url, rec in list(pages.items()):
        if rec.get("host") == host and url not in current:
            scan.removed.append(url)
            del pages[url]
    return scan
