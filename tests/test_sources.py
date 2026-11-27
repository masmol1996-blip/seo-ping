import json

from seo_ping import feed as feedmod
from seo_ping import indexnow
from seo_ping.healthcheck import check_url, select
from seo_ping.sources import eduki, materialnest, orcid, youtube
from tests.fakes import FakeHttp, Resp

YT = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns:media="http://search.yahoo.com/mrss/" xmlns="http://www.w3.org/2005/Atom">
 <title>materialnest</title>
 <entry><yt:videoId>abc</yt:videoId><title>Video 1</title>
  <link rel="alternate" href="https://www.youtube.com/watch?v=abc"/>
  <published>2026-11-27T12:26:11+00:00</published>
  <media:group><media:thumbnail url="https://i.ytimg.com/vi/abc/hq.jpg"/></media:group></entry>
 <entry><yt:videoId>def</yt:videoId><title>Video 2</title>
  <link rel="alternate" href="https://www.youtube.com/shorts/def"/>
  <published>2026-11-26T06:40:04+00:00</published></entry>
</feed>"""


def test_youtube_feed():
    items = youtube.parse_feed(YT.encode(), 10)
    assert items[0] == {"platform": "youtube", "title": "Video 1", "url": "https://www.youtube.com/watch?v=abc",
                        "date": "2026-11-27", "image": "https://i.ytimg.com/vi/abc/hq.jpg"}
    assert items[1]["url"].endswith("/shorts/def") and "image" not in items[1]
    assert len(youtube.parse_feed(YT.encode(), 1)) == 1


PAGES = {
    "https://materialnest.de/": {"host": "materialnest.de", "first_seen": "t1", "title": "Start"},
    "https://materialnest.de/reihe/a1": {"host": "materialnest.de", "first_seen": "t1", "title": "Alt – Materialnest",
                                        "eduki_links": ["https://eduki.com/de/material/1/alt"]},
    "https://materialnest.de/reihe/b2": {"host": "materialnest.de", "first_seen": "t2", "title": "Neu | Materialnest",
                                        "eduki_links": ["https://eduki.com/de/material/2/neu"]},
    "https://martin-schaepe.de/x/y": {"host": "martin-schaepe.de", "first_seen": "t3", "title": "Fremd"},
}


def test_materialnest_newest_first_with_eduki_link():
    items = materialnest.collect(None, {"host": "materialnest.de", "item_path_depth": 2, "max_items": 5}, pages=PAGES)
    assert [i["title"] for i in items] == ["Neu", "Alt"]
    assert items[0]["eduki_url"] == "https://eduki.com/de/material/2/neu"


def test_eduki_links_from_own_pages():
    items = eduki.collect(None, {}, pages=PAGES)
    assert [i["url"] for i in items] == ["https://eduki.com/de/material/1/alt", "https://eduki.com/de/material/2/neu"]


def test_orcid_parse_prefers_doi():
    data = {"group": [
        {"work-summary": [{"title": {"title": {"value": "Paper A"}}, "publication-date": {"year": {"value": "2024"}},
                           "external-ids": {"external-id": [{"external-id-type": "doi", "external-id-value": "10.1/x"}]}}]},
        {"work-summary": [{"title": {"title": {"value": "Paper B"}}, "url": {"value": "https://ex.org/b"},
                           "publication-date": {"year": {"value": "2026"}}}]},
        {"work-summary": [{"title": {"title": {"value": "ohne URL"}}}]},
    ]}
    items = orcid.parse_works(data, 10)
    assert [(i["title"], i["url"]) for i in items] == [("Paper B", "https://ex.org/b"), ("Paper A", "https://doi.org/10.1/x")]


def test_orcid_unconfigured_is_silent():
    assert orcid.collect(None, {"orcid_id": ""}) == []


def test_feed_written_only_on_content_change(tmp_path):
    cfg = {"person": {"name": "M"}, "profiles": [{"platform": "youtube", "url": "u"}]}
    items = {"youtube": [{"platform": "youtube", "title": "V", "url": "v"}], "eduki": [{"url": "e"}]}
    path = tmp_path / "feed.json"
    assert feedmod.write_if_changed(path, feedmod.build(cfg, items, "t1"))
    assert not feedmod.write_if_changed(path, feedmod.build(cfg, items, "t2"))
    data = json.loads(path.read_text())
    assert data["generated_at"] == "t1" and data["eduki_material_count"] == 1
    assert [s["platform"] for s in data["sections"]] == ["youtube"]
    items["youtube"].append({"platform": "youtube", "title": "V2", "url": "v2"})
    assert feedmod.write_if_changed(path, feedmod.build(cfg, items, "t3"))


def test_indexnow_payload_and_key_check():
    http = FakeHttp({"https://example.org/k.txt": Resp(200, "k\n"),
                     "https://api.indexnow.org/indexnow": Resp(202)})
    assert indexnow.verify_key_file(http, "example.org", "k")[0]
    assert not indexnow.verify_key_file(http, "example.org", "other")[0]
    res = indexnow.submit(http, "https://api.indexnow.org/indexnow", "example.org", "k", ["https://example.org/a"])
    assert res[0].ok and res[0].count == 1
    payload = http.calls[-1][2]["json"]
    assert payload == {"host": "example.org", "key": "k", "keyLocation": "https://example.org/k.txt",
                       "urlList": ["https://example.org/a"]}
    assert indexnow.submit(http, "x", "example.org", "k", ["u"], dry_run=True)[0].status is None


def test_healthcheck_rotation_and_bot_blocking():
    http = FakeHttp({"https://www.researchgate.net/p": Resp(403), "https://eduki.com/gone": Resp(404),
                     "https://eduki.com/ok": Resp(200)})
    health = {"https://eduki.com/ok": {"checked_at": "2026-11-27"}}
    chosen = select(["https://example.org/x", "https://eduki.com/ok", "https://eduki.com/gone"], health, http, 1)
    assert chosen == ["https://example.org/x", "https://eduki.com/gone"]  # nie geprüft kommt zuerst
    assert check_url(http, "https://www.researchgate.net/p", ["researchgate.net"]).verdict == "blocked"
    assert check_url(http, "https://eduki.com/gone", []).verdict == "dead"
