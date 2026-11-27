"""Offline-Ersatz für seo_ping.http.Http."""


class Resp:
    def __init__(self, status=200, text="", headers=None):
        self.status_code = status
        self.text = text
        self.content = text.encode("utf-8")
        self.headers = headers or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)

    def close(self):
        pass


class FakeHttp:
    def __init__(self, routes, own_hosts=("example.org",)):
        self.routes = routes  # url → Resp oder callable(headers) → Resp
        self.own_hosts = set(own_hosts)
        self.calls = []

    def is_own(self, url):
        return any(h in url for h in self.own_hosts)

    def allowed(self, url):
        return True

    def get(self, url, headers=None, **kw):
        self.calls.append(("GET", url, headers or {}))
        r = self.routes.get(url, Resp(404))
        return r(headers or {}) if callable(r) else r

    head = get

    def post(self, url, **kw):
        self.calls.append(("POST", url, kw))
        return self.routes.get(url, Resp(200))
