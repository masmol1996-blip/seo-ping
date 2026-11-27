"""Klassische XML-RPC-Pings (weblogUpdates.ping) – nur bei echten Änderungen."""
from __future__ import annotations

import xmlrpc.client
from dataclasses import dataclass

import requests

from .http import Http


@dataclass
class PingResult:
    endpoint: str
    site: str
    ok: bool
    message: str


def ping(http: Http, endpoint: str, site_name: str, site_url: str,
         dry_run: bool = False) -> PingResult:
    if dry_run:
        return PingResult(endpoint, site_url, True, "Dry-Run – nicht gesendet")
    body = xmlrpc.client.dumps((site_name, site_url), methodname="weblogUpdates.ping")
    try:
        r = http.post(endpoint, data=body.encode("utf-8"), headers={"Content-Type": "text/xml"})
        if r.status_code != 200:
            return PingResult(endpoint, site_url, False, f"HTTP {r.status_code}")
        (response,), _ = xmlrpc.client.loads(r.content)
        error = bool(response.get("flerror")) if isinstance(response, dict) else False
        message = response.get("message", "") if isinstance(response, dict) else str(response)
        return PingResult(endpoint, site_url, not error, message[:200])
    except (requests.RequestException, xmlrpc.client.Error, ValueError) as exc:
        return PingResult(endpoint, site_url, False, f"Fehler: {type(exc).__name__}")
