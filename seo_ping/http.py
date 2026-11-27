"""HTTP-Zugriff mit höflichem Rate-Limit je Host und robots.txt-Prüfung."""
from __future__ import annotations

import threading
import time
import urllib.robotparser
from urllib.parse import urlsplit

import requests


def host_of(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


class Http:
    def __init__(self, user_agent: str, timeout: float, own_hosts: set[str],
                 own_delay: float, external_delay: float):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent, "Accept-Language": "de,en;q=0.8"})
        self.user_agent = user_agent
        self.timeout = timeout
        self.own_hosts = {h.lower() for h in own_hosts}
        self.own_delay = own_delay
        self.external_delay = external_delay
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}

    def is_own(self, url: str) -> bool:
        return host_of(url) in self.own_hosts

    def _wait(self, url: str) -> None:
        host = host_of(url)
        delay = self.own_delay if host in self.own_hosts else self.external_delay
        with self._lock:
            now = time.monotonic()
            ready = self._last.get(host, 0.0) + delay
            self._last[host] = max(now, ready)
        if ready > now:
            time.sleep(ready - now)

    def allowed(self, url: str) -> bool:
        """robots.txt fremder Hosts respektieren (eigene Domains gelten als erlaubt)."""
        if self.is_own(url):
            return True
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                self._wait(base)
                r = self.session.get(base + "/robots.txt", timeout=self.timeout)
                if r.status_code >= 400:
                    rp = None  # keine robots.txt → alles erlaubt
                else:
                    rp.parse(r.text.splitlines())
            except requests.RequestException:
                rp = None
            self._robots[base] = rp
        rp = self._robots[base]
        return True if rp is None else rp.can_fetch(self.user_agent, url)

    def get(self, url: str, **kw) -> requests.Response:
        self._wait(url)
        kw.setdefault("timeout", self.timeout)
        return self.session.get(url, **kw)

    def head(self, url: str, **kw) -> requests.Response:
        self._wait(url)
        kw.setdefault("timeout", self.timeout)
        kw.setdefault("allow_redirects", True)
        return self.session.head(url, **kw)

    def post(self, url: str, **kw) -> requests.Response:
        self._wait(url)
        kw.setdefault("timeout", self.timeout)
        return self.session.post(url, **kw)
