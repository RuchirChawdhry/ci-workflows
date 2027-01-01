"""Read-only SEO audit for deployed public GitHub Pages and HTTPS sites."""
from __future__ import annotations

import argparse
from collections import Counter
from email.message import Message
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser
import xml.etree.ElementTree as ET

MAX_BYTES = 4 * 1024 * 1024
MAX_SITEMAPS = 25
AGENTS = ("*", "Googlebot", "bingbot", "Baiduspider", "YandexBot", "Yeti",
          "SeznamBot", "DuckDuckBot", "OAI-SearchBot", "GPTBot", "ClaudeBot",
          "Claude-SearchBot", "PerplexityBot", "Google-Extended")
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"


def site_url(value: str, repo: str = "") -> str:
    if not value:
        owner, name = repo.split("/", 1)
        value = f"https://{owner.lower()}.github.io/"
        if name.lower() != f"{owner.lower()}.github.io":
            value += name + "/"
    p = urlsplit(value)
    if (p.scheme != "https" or not p.hostname or p.username or p.password
            or p.query or p.fragment or p.port not in (None, 443)
            or p.hostname == "localhost" or "." not in p.hostname
            or any(x in (".", "..") for x in unquote(p.path).split("/"))):
        raise ValueError("site-url must be a public HTTPS site base without credentials, query or fragment")
    return value.rstrip("/") + "/"


def in_scope(url: str, base: str) -> bool:
    try:
        p, b = urlsplit(url), urlsplit(base)
        path = unquote(p.path or "/")
        scope = unquote(b.path or "/")
        return (p.scheme == "https" and p.netloc.lower() == b.netloc.lower()
                and not p.username and not p.password and not p.query and not p.fragment
                and not any(x in (".", "..") for x in path.split("/"))
                and (path == scope.rstrip("/") or path.startswith(scope)))
    except ValueError:
        return False


class ScopedRedirect(HTTPRedirectHandler):
    def __init__(self, scope: str):
        self.scope = scope

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not in_scope(newurl, self.scope):
            raise ValueError("Redirect outside audit scope")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url: str, scope: str):
    if not in_scope(url, scope):
        raise ValueError("URL outside audit scope")
    opener = build_opener(ScopedRedirect(scope))
    request = Request(url, headers={"User-Agent": "CentralCI-SEO-Audit/1.0",
                                   "Accept": "*/*", "Accept-Encoding": "identity"})
    try:
        with opener.open(request, timeout=12) as response:
            data = response.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise ValueError("Response exceeds audit size limit")
            return response.status, response.geturl(), response.headers, data
    except HTTPError as exc:
        return exc.code, url, exc.headers, b""


class Page(HTMLParser):
    def __init__(self, html: str):
        super().__init__(convert_charrefs=True)
        self.titles, self.h1s, self.canonicals, self.jsonld, self.links = [], [], [], [], []
        self.meta: dict[str, list[str]] = {}
        self.lang = ""
        self.main = 0
        self.capture = None
        self.buffer: list[str] = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang") or ""
        if tag == "main" or a.get("role") == "main":
            self.main += 1
        if tag in ("title", "h1") or (tag == "script" and (a.get("type") or "").lower() == "application/ld+json"):
            self.capture = tag
            self.buffer = []
        if tag == "meta":
            name = (a.get("name") or a.get("property") or "").lower()
            self.meta.setdefault(name, []).append((a.get("content") or "").strip())
        if tag == "link" and "canonical" in (a.get("rel") or "").lower().split():
            self.canonicals.append(a.get("href") or "")
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])

    def handle_endtag(self, tag):
        if tag == self.capture:
            value = "".join(self.buffer).strip()
            {"title": self.titles, "h1": self.h1s, "script": self.jsonld}[tag].append(value)
            self.capture = None
            self.buffer = []

    def handle_data(self, data):
        if self.capture:
            self.buffer.append(data)


def tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z][a-z0-9-]*", text.lower()))


def schema_nodes(value, context=False):
    if isinstance(value, list):
        return any(schema_nodes(item, context) for item in value)
    if not isinstance(value, dict):
        return False
    own_context = value.get("@context", "")
    context = context or own_context in ("https://schema.org", "http://schema.org", "https://schema.org/")
    if isinstance(own_context, dict):
        context = context or own_context.get("@vocab") in ("https://schema.org/", "http://schema.org/")
    if isinstance(own_context, list):
        context = context or any(isinstance(item, str) and item.rstrip("/") in
                                 ("https://schema.org", "http://schema.org") for item in own_context)
    typed = value.get("@type")
    if context and (isinstance(typed, str) and typed.strip() or
                    isinstance(typed, list) and any(isinstance(v, str) and v.strip() for v in typed)):
        return True
    return schema_nodes(value.get("@graph"), context)


def sitemap_parse(data):
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("DOCTYPE/ENTITY not allowed")
    root = ET.fromstring(data)
    if root.tag == NS + "urlset":
        return "pages", [x.findtext(NS + "loc", "").strip() for x in root.findall(NS + "url")]
    if root.tag == NS + "sitemapindex":
        return "sitemaps", [x.findtext(NS + "loc", "").strip() for x in root.findall(NS + "sitemap")]
    raise ValueError("Expected sitemap urlset or sitemapindex")


class Audit:
    def __init__(self, base: str, max_pages: int, fetcher=fetch):
        self.base = base
        self.root = urljoin(base, "/")
        self.max_pages = max_pages
        self.fetcher = fetcher
        self.findings = []
        self.pages = []
        self.robots = None

    def check(self, rule, url, ok, detail, severity="error"):
        self.findings.append({"rule": rule, "url": url,
                              "status": "pass" if ok else severity, "detail": detail})

    def get(self, url, scope=None):
        try:
            status, final, headers, data = self.fetcher(url, scope or self.base)
            if not in_scope(final, scope or self.base):
                raise ValueError("Redirect outside audit scope")
            return status, final, headers, data
        except (OSError, URLError, ValueError) as exc:
            self.check("fetch", url, False, f"Fetch failed: {type(exc).__name__}")
            return 0, url, Message(), b""

    def audit_robots(self):
        url = urljoin(self.root, "robots.txt")
        status, _, headers, data = self.get(url, self.root)
        try:
            content = data.decode("utf-8-sig")
        except UnicodeError:
            content = ""
        valid = status == 200 and bool(content.strip()) and "text/plain" in headers.get("Content-Type", "").lower()
        self.check("robots.file", url, valid, f"Expected UTF-8 robots.txt (HTTP {status})")
        if not valid:
            return []
        lines = content.splitlines()
        self.robots = RobotFileParser()
        self.robots.parse(lines)
        named = {m.group(1).strip().lower() for line in lines
                 if (m := re.match(r"^\s*user-agent\s*:\s*([^#]+)", line, re.I))}
        missing = [agent for agent in AGENTS if agent.lower() not in named]
        self.check("robots.explicit-agents", url, not missing,
                   "All required agent groups present" if not missing else "Missing named groups: " + ", ".join(missing))
        self.check("robots.explicit-allow", url, bool(re.search(r"(?im)^\s*allow\s*:\s*/\s*(?:#.*)?$", content)),
                   "Explicit Allow: / directive")
        declared = self.robots.site_maps() or []
        self.check("robots.sitemap", url, bool(declared) and all(in_scope(x, self.root) for x in declared), "Absolute same-host sitemap directives present")
        return [x for x in declared if in_scope(x, self.base)]

    def discover(self, declared):
        # Prefer the site's own sitemap, not another project under the same host.
        candidates = [urljoin(self.base, p) for p in ("sitemap.xml", "sitemap-index.xml", "sitemap-0.xml")]
        pending = list(dict.fromkeys(candidates + declared))
        seen, urls = set(), []
        valid = 0
        while pending and len(seen) < MAX_SITEMAPS:
            link = pending.pop(0)
            if link in seen or not in_scope(link, self.base):
                continue
            seen.add(link)
            status, _, _, data = self.get(link)
            if status in (404, 410) and link in candidates and link not in declared:
                continue
            if status != 200:
                self.check("sitemap.fetch", link, False, f"HTTP {status}")
                continue
            try:
                kind, locations = sitemap_parse(data)
            except (ValueError, ET.ParseError):
                self.check("sitemap.xml", link, False, "Invalid sitemap XML")
                continue
            valid += 1
            bad = [x for x in locations if not in_scope(x, self.base)]
            self.check("sitemap.scope", link, bool(locations) and not bad,
                       f"{len(locations)} entries, {len(bad)} invalid/out-of-scope")
            if kind == "sitemaps":
                pending.extend(x for x in locations if in_scope(x, self.base))
            else:
                urls.extend(x for x in locations if in_scope(x, self.base))
        self.check("sitemap.present", self.base, valid > 0 and bool(urls),
                   f"{valid} valid sitemap files; {len(set(urls))} distinct page URLs")
        if pending:
            self.check("sitemap.limit", self.base, False, "Sitemap discovery cap reached", "warning")
        return list(dict.fromkeys(urls))

    def discovery_files(self, key):
        for name in ("llms.txt", "llms-all.txt", "feed.rss"):
            url = urljoin(self.base, name)
            status, _, headers, data = self.get(url)
            valid = status == 200 and bool(data.strip())
            if name.endswith(".txt"):
                try:
                    text = data.decode("utf-8-sig").strip()
                    valid = valid and bool(text) and "text/plain" in headers.get("Content-Type", "").lower()
                    if name == "llms.txt":
                        valid = valid and text.startswith("# ")
                except UnicodeError:
                    valid = False
            if name == "feed.rss" and valid:
                try:
                    root = ET.fromstring(data) if b"<!DOCTYPE" not in data.upper() else None
                    valid = root is not None and root.tag == "rss" and root.find("channel") is not None
                except ET.ParseError:
                    valid = False
            self.check("discovery." + name, url, valid, f"Expected valid public {name} (HTTP {status})")
        if key:
            url = urljoin(self.root, key + ".txt")
            status, _, _, data = self.get(url, self.root)
            self.check("indexnow.key", url, status == 200 and data.strip() == key.encode(),
                       f"Public key-file match (HTTP {status}); no URL submitted")
        else:
            self.check("indexnow.key", self.base, False,
                       "Not checked: supply the public IndexNow key to verify its root file", "unknown")
        self.check("webmaster.registration", self.base, False,
                   "Account ownership, sitemap submission, actual index coverage and rankings require console evidence", "unknown")

    def audit_page(self, url):
        if self.robots:
            blocked = [a for a in AGENTS if not self.robots.can_fetch(a, url)]
            self.check("robots.access", url, not blocked,
                       "All required crawlers allowed" if not blocked else "Blocked: " + ", ".join(blocked))
            # Do not retrieve a URL blocked for the audit crawler itself.
            if not self.robots.can_fetch("CentralCI-SEO-Audit", url):
                self.check("page.fetch", url, False, "Blocked for audit crawler; not fetched")
                return
        status, final, headers, data = self.get(url)
        self.pages.append(final)
        self.check("page.http", url, status == 200 and "text/html" in headers.get("Content-Type", "").lower(),
                   f"Expected HTTP 200 HTML (HTTP {status})")
        if status != 200 or "text/html" not in headers.get("Content-Type", "").lower():
            return
        try:
            page = Page(data.decode("utf-8"))
        except (UnicodeError, ValueError):
            self.check("page.html", final, False, "HTML cannot be parsed as UTF-8")
            return
        title = page.titles
        self.check("page.title", final, len(title) == 1 and 0 < len(title[0]) < 70,
                   f"{len(title)} title elements; length {len(title[0]) if title else 0}, maximum 69")
        self.check("page.h1", final, len(page.h1s) == 1 and bool(page.h1s[0]),
                   f"{len(page.h1s)} H1 elements")
        self.check("page.description", final, len(page.meta.get("description", [])) == 1 and bool(page.meta["description"][0]),
                   "One nonempty meta description; persuasive wording needs human review")
        self.check("page.keywords", final, bool(any(page.meta.get("keywords", []))),
                   "Relevant meta keywords required by project convention")
        self.check("page.canonical", final, len(page.canonicals) == 1 and page.canonicals[0] == final,
                   "Exactly one absolute self-referencing canonical URL")
        absent = [name for name in ("og:title", "og:description", "og:url", "og:image") if not any(page.meta.get(name, []))]
        self.check("page.open-graph", final, not absent,
                   "Core Open Graph tags present" if not absent else "Missing: " + ", ".join(absent))
        directives = []
        for name, values in page.meta.items():
            if name == "robots" or name in {a.lower() for a in AGENTS} or name.endswith("bot") or name.startswith("googlebot"):
                directives.extend(values)
        directives.extend(headers.get_all("X-Robots-Tag", []))
        blocked = any({"noindex", "none"} & tokens(x) for x in directives)
        self.check("page.noindex", final, not blocked, "No noindex/none in robots meta or X-Robots-Tag")
        try:
            valid = bool(page.jsonld) and any(schema_nodes(json.loads(x)) for x in page.jsonld)
            # Parse every block, not just the first successful one.
            for x in page.jsonld:
                json.loads(x)
        except (ValueError, TypeError, RecursionError):
            valid = False
        self.check("page.jsonld", final, valid, "Parseable JSON-LD with Schema.org context and type (not a rich-results validation)")
        self.check("page.structure", final, bool(page.lang) and page.main == 1,
                   "HTML language and one main landmark")
        links = [urljoin(final, x) for x in page.links]
        self.check("page.links", final, any(in_scope(x.split("#", 1)[0], self.base) for x in links),
                   "At least one crawlable internal HTML link", "warning")
        self.check("page.manual", final, False,
                   "Review copy, full accessibility, JS rendering, and rich-result eligibility separately", "unknown")

    def run(self, key=""):
        declared = self.audit_robots()
        urls = self.discover(declared)
        self.discovery_files(key)
        targets = list(dict.fromkeys([self.base] + urls))[:self.max_pages]
        for url in targets:
            self.audit_page(url)
        return {"site": self.base, "sitemap_urls": len(urls), "pages_attempted": len(targets),
                "pages_fetched": len(self.pages), "sample_limited": len(set([self.base] + urls)) > len(targets),
                "counts": dict(Counter(f["status"] for f in self.findings)), "findings": self.findings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site-url", default="")
    parser.add_argument("--max-pages", type=int, default=20)
    parser.add_argument("--indexnow-key", default="")
    parser.add_argument("--report-path", default=".artifacts/seo-audit/report.json")
    parser.add_argument("--fail-on-error", choices=("true", "false"), default="true")
    args = parser.parse_args()
    if not 1 <= args.max_pages <= 200:
        parser.error("max-pages must be within 1..200")
    if args.indexnow_key and not re.fullmatch(r"[A-Za-z0-9-]{8,128}", args.indexnow_key):
        parser.error("Invalid public IndexNow key")
    try:
        base = site_url(args.site_url, os.getenv("GITHUB_REPOSITORY", ""))
    except ValueError as exc:
        parser.error(str(exc))
    path = Path(args.report_path)
    if (path.is_absolute() or path.suffix.lower() != ".json" or any(c in args.report_path for c in "*?[]\r\n")
            or not path.resolve().is_relative_to(Path.cwd().resolve())):
        parser.error("report-path must be a workspace-relative JSON file, not a glob")
    report = Audit(base, args.max_pages).run(args.indexnow_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    counts = report["counts"]
    errors = counts.get("error", 0)
    print(f"SEO audit: {report['pages_attempted']} pages, {errors} errors, {counts.get('warning', 0)} warnings, {counts.get('pass', 0)} passes")
    if output := os.getenv("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as f:
            f.write(f"report-path={args.report_path}\nerrors={errors}\nwarnings={counts.get('warning', 0)}\npages-audited={report['pages_attempted']}\n")
    if summary := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as f:
            f.write(f"## SEO audit\n\nPages attempted: {report['pages_attempted']} of {report['sitemap_urls']} sitemap URLs (including homepage). "
                    f"Sampling limited: {report['sample_limited']}.\n\n")
            f.write("| Result | Checks |\n|---|---:|\n")
            for status in ("pass", "error", "warning", "unknown"):
                f.write(f"| {status} | {counts.get(status, 0)} |\n")
            f.write("\n### Failing checks by rule\n\n")
            for rule, n in sorted(Counter(x["rule"] for x in report["findings"] if x["status"] == "error").items()):
                f.write(f"- `{rule}`: {n}\n")
            f.write("\nSee the JSON report artifact for per-URL evidence.\n")
    return int(errors > 0 and args.fail_on_error == "true")


if __name__ == "__main__":
    raise SystemExit(main())
