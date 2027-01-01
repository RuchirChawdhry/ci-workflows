from email.message import Message
import importlib.util
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("seo_audit", ROOT / "actions/seo-audit/audit.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

BASE = "https://owner.github.io/demo/"
ROOT_URL = "https://owner.github.io/"
NAMESPACE = "http://www.sitemaps.org/schemas/sitemap/0.9"


def response(url, body="", mime="text/plain", status=200, headers=()):
    h = Message()
    h["Content-Type"] = mime
    for k, v in headers:
        h[k] = v
    return status, url, h, body.encode("utf-8")


def html(url=BASE, extra="", title="Demo", h1="<h1>Demo</h1>", jsonld='{"@context":"https://schema.org","@type":"WebPage"}'):
    return f"""<!doctype html><html lang="en"><head><title>{title}</title>
    <meta name="description" content="Learn to use Demo."><meta name="keywords" content="demo">
    <link rel="canonical" href="{url}">
    <meta property="og:title" content="Demo"><meta property="og:description" content="Demo">
    <meta property="og:url" content="{url}"><meta property="og:image" content="{url}image.png">
    <script type="application/ld+json">{jsonld}</script>{extra}</head>
    <body><main>{h1}<a href="{BASE}">Home</a></main></body></html>"""


def fixture(page_html=None, robots=None, extra_headers=(), key=""):
    calls = []
    mapping = {
        ROOT_URL + "robots.txt": response(ROOT_URL + "robots.txt", robots if robots is not None else
            "\n".join(f"User-agent: {a}" for a in audit.AGENTS) + "\nAllow: /\nSitemap: " + BASE + "sitemap.xml"),
        BASE + "sitemap.xml": response(BASE + "sitemap.xml",
            f'<urlset xmlns="{NAMESPACE}"><url><loc>{BASE}</loc></url><url><loc>{BASE}docs/</loc></url></urlset>', "application/xml"),
        BASE + "llms.txt": response(BASE + "llms.txt", "# Demo"),
        BASE + "llms-all.txt": response(BASE + "llms-all.txt", "# Demo\nDocumentation"),
        BASE + "feed.rss": response(BASE + "feed.rss", "<rss><channel/></rss>", "application/rss+xml"),
        BASE: response(BASE, page_html if page_html is not None else html(), "text/html", headers=extra_headers),
        BASE + "docs/": response(BASE + "docs/", html(BASE + "docs/"), "text/html"),
    }
    if key:
        mapping[ROOT_URL + key + ".txt"] = response(ROOT_URL + key + ".txt", key)
    def fetch(url, scope):
        calls.append(url)
        assert audit.in_scope(url, scope)
        return mapping.get(url, response(url, status=404))
    return fetch, calls, mapping


def failed(report):
    return {f["rule"] for f in report["findings"] if f["status"] == "error"}


def test_site_derivation_and_scope():
    assert audit.site_url("", "Owner/owner.github.io") == ROOT_URL
    assert audit.site_url("", "Owner/demo") == BASE
    assert not audit.in_scope(ROOT_URL + "other/", BASE)
    assert not audit.in_scope("https://other.example/demo/", BASE)
    assert not audit.in_scope(BASE + "%2e%2e/private/", BASE)
    for invalid in ("http://example.org", "https://user@host.org", "https://example.org/?q=1"):
        with pytest.raises(ValueError):
            audit.site_url(invalid)


def test_successful_audit_and_key():
    fetch, calls, _ = fixture(key="example-key-123")
    report = audit.Audit(BASE, 2, fetch).run("example-key-123")
    assert not failed(report), report["findings"]
    assert report["pages_attempted"] == 2 and report["sitemap_urls"] == 2
    assert ROOT_URL + "example-key-123.txt" in calls
    assert report["counts"]["unknown"] == 3


def test_broken_page_meta_and_headers():
    body = html(extra='<meta name="Googlebot" content="NOINDEX">', title="x"*70,
                h1="<h1>A</h1><h1>B</h1>", jsonld="{ invalid }")
    fetch, _, mapping = fixture(body, extra_headers=(("X-Robots-Tag", "bingbot: noindex"),))
    del mapping[BASE + "llms-all.txt"]
    report = audit.Audit(BASE, 1, fetch).run()
    assert {"page.title", "page.h1", "page.noindex", "page.jsonld", "discovery.llms-all.txt"} <= failed(report)
    assert report["sample_limited"]


def test_robots_restrictions_and_no_fetch():
    fetch, calls, _ = fixture(robots="User-agent: *\nDisallow: /demo/\nSitemap: " + BASE + "sitemap.xml")
    report = audit.Audit(BASE, 1, fetch).run()
    assert {"robots.access", "robots.explicit-agents", "page.fetch"} <= failed(report)
    assert BASE not in calls


def test_nested_sitemap_scope_and_cycles():
    fetch, calls, mapping = fixture()
    child = BASE + "child.xml"
    mapping[BASE + "sitemap.xml"] = response(BASE + "sitemap.xml",
        f'<sitemapindex xmlns="{NAMESPACE}"><sitemap><loc>{child}</loc></sitemap><sitemap><loc>https://evil.example/a.xml</loc></sitemap></sitemapindex>')
    mapping[child] = response(child, f'<urlset xmlns="{NAMESPACE}"><url><loc>{BASE}</loc></url></urlset>')
    report = audit.Audit(BASE, 1, fetch).run()
    assert "sitemap.scope" in failed(report)
    assert "https://evil.example/a.xml" not in calls
    assert child in calls and report["sitemap_urls"] == 1


def test_bot_specific_header_and_invalid_jsonld_block():
    fetch, _, _ = fixture(html(extra='<script type="application/ld+json">bad</script>'),
                          extra_headers=(("X-Robots-Tag", "Googlebot: noindex"),))
    assert {"page.noindex", "page.jsonld"} <= failed(audit.Audit(BASE, 1, fetch).run())


def test_composite_and_smoke_contract():
    action = yaml.load((ROOT / "actions/seo-audit/action.yml").read_text(), Loader=yaml.BaseLoader)
    assert action["runs"]["using"] == "composite"
    assert action["inputs"]["fail-on-error"]["default"] == "true"
    assert action["inputs"]["max-pages"]["default"] == "20"
    assert "GITHUB_ACTION_PATH/audit.py" in action["runs"]["steps"][1]["run"]
    assert "always()" in action["runs"]["steps"][2]["if"]
    smoke = yaml.load((ROOT / ".github/workflows/seo-audit-smoke.yml").read_text(), Loader=yaml.BaseLoader)
    assert smoke["permissions"] == {"contents": "read"}
    assert smoke["jobs"]["audit"]["runs-on"] == "ubuntu-slim"
