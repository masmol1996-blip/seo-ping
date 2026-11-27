"""IndexNow: geänderte URLs gesammelt je Host melden."""
from __future__ import annotations

from dataclasses import dataclass

import requests

from .http import Http

MAX_URLS = 10_000

MEANING = {
    200: "angenommen",
    202: "angenommen (Schlüssel wird noch geprüft)",
    400: "ungültige Anfrage",
    403: "Schlüssel ungültig oder Schlüsseldatei nicht gefunden",
    422: "URLs passen nicht zum Host oder Schlüssel",
    429: "zu viele Anfragen (Rate-Limit)",
}


@dataclass
class Submission:
    host: str
    count: int
    status: int | None
    message: str

    @property
    def ok(self) -> bool:
        return self.status in (200, 202)


def key_location(host: str, key: str) -> str:
    return f"https://{host}/{key}.txt"


def verify_key_file(http: Http, host: str, key: str) -> tuple[bool, str]:
    url = key_location(host, key)
    try:
        r = http.get(url)
    except requests.RequestException as exc:
        return False, f"{url} nicht erreichbar ({type(exc).__name__})"
    if r.status_code != 200:
        return False, f"{url} liefert HTTP {r.status_code} – Schlüsseldatei noch nicht deployt?"
    if r.text.strip() != key:
        return False, f"{url} enthält nicht den Schlüssel aus config.yaml"
    return True, "ok"


def submit(http: Http, endpoint: str, host: str, key: str, urls: list[str],
           dry_run: bool = False) -> list[Submission]:
    results = []
    for i in range(0, len(urls), MAX_URLS):
        chunk = urls[i:i + MAX_URLS]
        if dry_run:
            results.append(Submission(host, len(chunk), None, "Dry-Run – nicht gesendet"))
            continue
        payload = {"host": host, "key": key, "keyLocation": key_location(host, key), "urlList": chunk}
        try:
            r = http.post(endpoint, json=payload,
                          headers={"Content-Type": "application/json; charset=utf-8"})
            msg = MEANING.get(r.status_code, r.text[:200] or "unbekannte Antwort")
            results.append(Submission(host, len(chunk), r.status_code, msg))
        except requests.RequestException as exc:
            results.append(Submission(host, len(chunk), None, f"Fehler: {type(exc).__name__}"))
    return results
