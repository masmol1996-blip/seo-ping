"""Lesbarer Bericht für Konsole und GitHub-Job-Zusammenfassung."""
from __future__ import annotations

import os


def render(r: dict) -> str:
    out = [f"# seo-ping {'(Dry-Run) ' if r['dry_run'] else ''}– {r['now']}", ""]

    out.append("## Eigene Domains")
    out.append("| Domain | Seiten | neu | geändert | entfernt | gemeldet | IndexNow |")
    out.append("|---|---:|---:|---:|---:|---:|---|")
    for s in r["sites"]:
        out.append(f"| {s['host']} | {s['pages']} | {s['new']} | {s['changed']} | {s['removed']} "
                   f"| {s['submitted']} | {s['indexnow']} |")
    out.append("")

    out.append("## Quellen")
    for name, info in r["sources"].items():
        out.append(f"- **{name}**: {info}")
    out.append(f"- **Linkseite (Feed)**: {'aktualisiert' if r['feed_changed'] else 'unverändert'}")
    out.append("")

    if r["pings"]:
        out.append("## Ping-O-Matic")
        out.extend(f"- {p}" for p in r["pings"])
        out.append("")

    out.append("## Link-Check")
    h = r["health"]
    out.append(f"{h['ok']} ok · {h['blocked']} nicht prüfbar (Bot-Sperre) · {h['skipped']} per robots.txt übersprungen"
               f" · {h['dead']} tot · {h['error']} Fehler")
    for line in h["problems"]:
        out.append(f"- ⚠️ {line}")
    out.append("")

    if r["errors"]:
        out.append("## ❌ Fehler")
        out.extend(f"- {e}" for e in r["errors"])
        out.append("")
    if r["warnings"]:
        out.append("## Hinweise")
        out.extend(f"- {w}" for w in r["warnings"])
        out.append("")
    return "\n".join(out)


def publish(text: str) -> None:
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
