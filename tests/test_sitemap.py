from seo_ping.sitemap import fingerprint, lastmod_is_reliable, parse_sitemap, scan_site, SitemapEntry
from tests.fakes import FakeHttp, Resp

SITEMAP = """<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://example.org/</loc><lastmod>2026-11-27T11:48:16Z</lastmod></url>
<url><loc>https://example.org/a</loc><lastmod>2026-11-27T11:48:16Z</lastmod></url>
</urlset>"""

INDEX = """<?xml version="1.0"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<sitemap><loc>https://example.org/s1.xml</loc></sitemap></sitemapindex>"""


def page(body, build="abc", nonce="n1"):
    return (f'<html><head><title>T</title><script nonce="{nonce}" src="/_next/{build}.js"></script>'
            f'<style>.x{{}}</style></head><body><div data-build="{build}">{body}</div>'
            f'<a href="https://eduki.com/de/material/123/foo-bar">eduki</a></body></html>')


def test_parse_urlset_and_index():
    entries, subs = parse_sitemap(SITEMAP.encode())
    assert [e.url for e in entries] == ["https://example.org/", "https://example.org/a"]
    assert subs == []
    entries, subs = parse_sitemap(INDEX.encode())
    assert entries == [] and subs == ["https://example.org/s1.xml"]


def test_identical_lastmod_is_unreliable():
    same = [SitemapEntry("u1", "2026-01-01"), SitemapEntry("u2", "2026-01-01")]
    differ = [SitemapEntry("u1", "2026-01-01"), SitemapEntry("u2", "2026-02-01")]
    assert not lastmod_is_reliable(same)
    assert lastmod_is_reliable(differ)
    assert not lastmod_is_reliable([SitemapEntry("u1", None), SitemapEntry("u2", "x")])


def test_fingerprint_ignores_build_ids_and_nonces():
    a, title = fingerprint(page("Hallo Welt", build="b1", nonce="x"))
    b, _ = fingerprint(page("Hallo   Welt", build="b2", nonce="y"))
    c, _ = fingerprint(page("Hallo neue Welt"))
    assert a == b
    assert a != c
    assert title == "T"


def _http(body_a="A"):
    import re  # noqa: F401
    return FakeHttp({
        "https://example.org/sitemap.xml": Resp(200, SITEMAP),
        "https://example.org/": Resp(200, page("Start"), {"ETag": '"e1"'}),
        "https://example.org/a": Resp(200, page(body_a)),
    })


def test_scan_detects_new_then_unchanged_then_changed():
    import re
    pat = re.compile(r"https://eduki\.com/[a-z]{2}/material/\d+/[\w-]*")
    site = {"host": "example.org", "sitemap": "https://example.org/sitemap.xml"}
    pages = {}
    s1 = scan_site(_http(), site, pages, "t1", 2, pat)
    assert sorted(s1.new) == ["https://example.org/", "https://example.org/a"]
    assert pages["https://example.org/a"]["eduki_links"] == ["https://eduki.com/de/material/123/foo-bar"]

    s2 = scan_site(_http(), site, pages, "t2", 2, pat)
    assert s2.to_submit == [] and s2.unchanged == 2

    s3 = scan_site(_http("B"), site, pages, "t3", 2, pat)
    assert s3.changed == ["https://example.org/a"]
    assert pages["https://example.org/a"]["first_seen"] == "t1"
    assert pages["https://example.org/a"]["last_changed"] == "t3"


def test_scan_sends_conditional_request_and_handles_304():
    site = {"host": "example.org", "sitemap": "https://example.org/sitemap.xml"}
    pages = {}
    scan_site(_http(), site, pages, "t1", 1)
    http = _http()
    http.routes["https://example.org/"] = lambda h: Resp(304) if h.get("If-None-Match") == '"e1"' else Resp(500)
    s = scan_site(http, site, pages, "t2", 1)
    assert s.to_submit == [] and not s.broken


def test_removed_and_broken_pages():
    site = {"host": "example.org", "sitemap": "https://example.org/sitemap.xml"}
    pages = {"https://example.org/old": {"host": "example.org", "hash": "x"}}
    http = _http()
    http.routes["https://example.org/a"] = Resp(500)
    s = scan_site(http, site, pages, "t1", 1)
    assert s.removed == ["https://example.org/old"]
    assert s.broken == [("https://example.org/a", "HTTP 500")]
    assert "https://example.org/old" in s.to_submit
