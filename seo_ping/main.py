"""seo-ping – Hauptprogramm.

    python -m seo_ping.main            # normaler Lauf
    python -m seo_ping.main --dry-run  # nichts senden, Ergebnis nach .dry-run/
    python -m seo_ping.main --force    # alle Seiten einmalig neu melden
    python -m seo_ping.main --gen-key  # neuen IndexNow-Schlüssel erzeugen
"""
from __future__ import annotations

import argparse
import re
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import feed as feedmod
from . import healthcheck, indexnow, pingomatic, report
from . import state as statemod
from .http import Http
from .sitemap import scan_site
from .sources import SourceError
from .sources import eduki, manual, materialnest, orcid, youtube

# Reihenfolge zählt: materialnest/eduki lesen die Ergebnisse des Sitemap-Scans.
SOURCES = {"materialnest": materialnest, "eduki": eduki, "youtube": youtube,
           "orcid": orcid, "manual": manual}


def run(config_path: str, dry_run: bool, force: bool, no_health: bool) -> int:
    root = Path(config_path).resolve().parent
    cfg = yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
    out_cfg = cfg.get("output", {})
    base = root / ".dry-run" if dry_run else root
    feed_path = base / out_cfg.get("feed_file", "feed/profile-feed.json")
    state_path = base / out_cfg.get("state_file", "state.json")
    # Dry-Run startet vom echten Zustand, schreibt aber nur nach .dry-run/
    state = statemod.load(root / out_cfg.get("state_file", "state.json"))
    state.setdefault("pending", {})

    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    crawl = cfg.get("crawl", {})
    sites = cfg.get("sites", [])
    http = Http(crawl.get("user_agent", "seo-ping/1.0"), float(crawl.get("timeout_seconds", 20)),
                {s["host"] for s in sites}, float(crawl.get("own_site_delay_seconds", 0.2)),
                float(crawl.get("external_delay_seconds", 2.0)))
    key = cfg["indexnow"]["key"]
    endpoint = cfg["indexnow"].get("endpoint", "https://api.indexnow.org/indexnow")
    src_cfg = cfg.get("sources", {})
    eduki_pattern = None
    if src_cfg.get("eduki", {}).get("enabled"):
        eduki_pattern = re.compile(src_cfg["eduki"].get("link_pattern", r"https://eduki\.com/[a-z]{2}/material/\d+/[\w-]*"))

    errors: list[str] = []
    warnings: list[str] = []
    rep = {"now": now, "dry_run": dry_run, "sites": [], "sources": {}, "pings": [],
           "errors": errors, "warnings": warnings}

    # 1) Eigene Domains scannen und melden ---------------------------------------
    for site in sites:
        host = site["host"]
        scan = scan_site(http, site, state["pages"], now, int(crawl.get("own_site_workers", 4)), eduki_pattern)
        row = {"host": host, "pages": len(scan.entries), "new": len(scan.new), "changed": len(scan.changed),
               "removed": len(scan.removed), "submitted": 0, "indexnow": "–"}
        rep["sites"].append(row)
        if scan.error:
            errors.append(f"{host}: {scan.error}")
            row["indexnow"] = "übersprungen"
            continue
        if not scan.lastmod_reliable:
            warnings.append(f"{host}: lastmod in der Sitemap ist nicht aussagekräftig – Änderungen werden per Inhalts-Hash erkannt.")
        for url, why in scan.broken:
            errors.append(f"{host}: Seite aus der Sitemap nicht abrufbar ({why}): {url}")

        urls = [e.url for e in scan.entries] if force else scan.to_submit
        urls = list(dict.fromkeys(state["pending"].get(host, []) + urls))
        if not urls:
            row["indexnow"] = "nichts zu melden"
            continue
        ok, why = indexnow.verify_key_file(http, host, key)
        if not ok:
            errors.append(f"{host}: IndexNow-Schlüsseldatei fehlt – {why}")
            row["indexnow"] = "Schlüssel fehlt"
            if not dry_run:
                state["pending"][host] = urls  # beim nächsten Lauf erneut versuchen
            continue
        results = indexnow.submit(http, endpoint, host, key, urls, dry_run=dry_run)
        row["submitted"] = sum(r.count for r in results)
        row["indexnow"] = "; ".join(f"{r.status or '–'} {r.message}" for r in results)
        if dry_run:
            continue
        if all(r.ok for r in results):
            state["pending"].pop(host, None)
            state["last_submission"][host] = {"at": now, "count": row["submitted"]}
        else:
            state["pending"][host] = urls
            for r in results:
                if not r.ok:
                    (warnings if r.status == 429 else errors).append(f"{host}: IndexNow {r.status}: {r.message}")

        # Klassische Pings nur, wenn sich wirklich etwas geändert hat
        lp = cfg.get("legacy_pings", {})
        if lp.get("enabled") and (scan.new or scan.changed):
            for ep in lp.get("endpoints", []):
                p = pingomatic.ping(http, ep, cfg.get("person", {}).get("name", host), f"https://{host}/", dry_run)
                rep["pings"].append(f"{host} → {ep}: {'ok' if p.ok else 'fehlgeschlagen'} {p.message}".strip())

    # 2) Quellen für die Linkseite ---------------------------------------------
    items_by_source: dict[str, list[dict]] = {}
    for name, module in SOURCES.items():
        conf = src_cfg.get(name, {})
        if not conf.get("enabled", name == "manual"):
            continue
        try:
            items = module.collect(http, conf, pages=state["pages"])
            state["items"][name] = items
            rep["sources"][name] = f"{len(items)} Einträge" if items else "nicht konfiguriert / leer"
        except SourceError as exc:
            items = state["items"].get(name, [])
            rep["sources"][name] = f"⚠️ {exc} – nutze {len(items)} gespeicherte Einträge"
            warnings.append(f"Quelle {name}: {exc}")
        items_by_source[name] = items

    feed = feedmod.build(cfg, items_by_source, now)
    rep["feed_changed"] = feedmod.write_if_changed(feed_path, feed)

    # 3) Link-Check ------------------------------------------------------------
    h = {"ok": 0, "blocked": 0, "skipped": 0, "dead": 0, "error": 0, "problems": []}
    if not no_health:
        scanned = set(state["pages"])
        urls = [p["url"] for p in cfg.get("profiles", [])]
        for items in items_by_source.values():
            urls += [i["url"] for i in items]
        urls = [u for u in urls if u not in scanned]
        for c in healthcheck.run(http, urls, state["health"], now, cfg.get("healthcheck", {})):
            h[c.verdict] += 1
            if c.verdict in ("dead", "error"):
                h["problems"].append(f"{c.url} → {c.status or 'keine Antwort'}")
        if h["dead"] and cfg.get("healthcheck", {}).get("fail_on_dead_links", True):
            errors.append(f"{h['dead']} tote Links auf Profilen/Materialien (siehe Link-Check)")
    rep["health"] = h

    statemod.save(state_path, state)
    report.publish(report.render(rep))
    return 1 if errors else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="seo-ping", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--dry-run", action="store_true", help="nichts senden; Ergebnis nach .dry-run/")
    ap.add_argument("--force", action="store_true", help="alle Seiten aus den Sitemaps neu melden")
    ap.add_argument("--no-health", action="store_true", help="Link-Check überspringen")
    ap.add_argument("--gen-key", action="store_true", help="neuen IndexNow-Schlüssel ausgeben")
    args = ap.parse_args(argv)
    if args.gen_key:
        k = secrets.token_hex(16)
        print(f"Neuer Schlüssel: {k}\n1. In config.yaml unter indexnow.key eintragen\n"
              f"2. Datei public/{k}.txt mit genau diesem Inhalt in die Website legen und deployen")
        return 0
    return run(args.config, args.dry_run, args.force, args.no_health)


if __name__ == "__main__":
    sys.exit(main())
