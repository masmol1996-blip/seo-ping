"""Prüft Profil- und Item-Links. Fremde Hosts werden rotierend und höflich geprüft."""
from __future__ import annotations

from dataclasses import dataclass

import requests

from .http import Http, host_of


@dataclass
class Check:
    url: str
    status: int | None
    verdict: str  # ok | dead | blocked | skipped | error


def _is_blocking(url: str, blocking_hosts: list[str]) -> bool:
    host = host_of(url)
    return any(host == h or host.endswith("." + h) for h in blocking_hosts)


def check_url(http: Http, url: str, blocking_hosts: list[str]) -> Check:
    if not http.allowed(url):
        return Check(url, None, "skipped")
    try:
        r = http.head(url)
        if r.status_code in (403, 405, 501) and not _is_blocking(url, blocking_hosts):
            r = http.get(url, stream=True)  # manche Server können kein HEAD
            r.close()
    except requests.RequestException:
        return Check(url, None, "error")
    code = r.status_code
    if code < 400:
        return Check(url, code, "ok")
    if _is_blocking(url, blocking_hosts) and code in (400, 403, 429, 999):
        return Check(url, code, "blocked")
    if code in (404, 410):
        return Check(url, code, "dead")
    return Check(url, code, "error")


def select(urls: list[str], health: dict, http: Http, max_external: int) -> list[str]:
    """Eigene + nie geprüfte zuerst, dann die am längsten nicht geprüften fremden Links."""
    unique = list(dict.fromkeys(urls))
    own = [u for u in unique if http.is_own(u)]
    external = [u for u in unique if not http.is_own(u)]
    external.sort(key=lambda u: health.get(u, {}).get("checked_at", ""))
    return own + external[:max_external]


def run(http: Http, urls: list[str], health: dict, now: str, cfg: dict) -> list[Check]:
    chosen = select(urls, health, http, int(cfg.get("max_external_checks_per_run", 25)))
    blocking = cfg.get("bot_blocking_hosts", [])
    results = []
    for url in chosen:
        c = check_url(http, url, blocking)
        health[url] = {"status": c.status, "verdict": c.verdict, "checked_at": now}
        results.append(c)
    for url in list(health):  # nicht mehr verwendete Links vergessen
        if url not in urls:
            del health[url]
    return results
