"""Aggregate original Pin feeds from public GitHub Pages projects under one claimed site."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import timezone
from email.utils import format_datetime, parsedate_to_datetime
from pathlib import Path
import os
import re
from urllib.error import HTTPError
from urllib.parse import unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import xml.etree.ElementTree as ET

from sitemap_index import repositories, eligible_projects

MEDIA = "http://search.yahoo.com/mrss/"
ATOM = "http://www.w3.org/2005/Atom"
ET.register_namespace("media", MEDIA)
ET.register_namespace("atom", ATOM)
MAX_BYTES = 10_000_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def get(url):
    # Feed retrieval is public; GitHub API credentials never go to Pages.
    with build_opener(NoRedirect()).open(Request(url, headers={"User-Agent":"ci-workflows-pinterest-index"}), timeout=20) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError(f"Pinterest feed too large: {url}")
    return data


def in_scope(url, base):
    p, b = urlsplit(url), urlsplit(base)
    path = unquote(p.path)
    scope = unquote(b.path)
    return (p.scheme == "https" and p.netloc == b.netloc and not p.query and not p.fragment
            and (path.startswith(scope) or path == scope.rstrip("/"))
            and "\\" not in path and "%" not in path
            and all(c not in {".",".."} for c in path.split("/"))
            and not any(ord(c) < 32 for c in path))


def parse(data, project, base):
    text = data.decode("utf-8-sig")
    if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
        raise ValueError("Pinterest feed contains forbidden DTD/entity declaration")
    root = ET.fromstring(text)
    channel = root.find("channel")
    if root.tag != "rss" or root.get("version") != "2.0" or channel is None:
        raise ValueError(f"Expected RSS 2.0: {project}")
    if channel.findtext("generator") != "ci-workflows Pinterest RSS":
        # Do not ingest arbitrary feeds or the central feed itself.
        return []
    items = []
    for node in channel.findall("item"):
        fields = {name: (node.findtext(name) or "").strip()
                  for name in ("title","description","link","guid","pubDate")}
        guid, link = fields["guid"], fields["link"]
        image = node.find(f"{{{MEDIA}}}content")
        src = image.get("url", "") if image is not None else ""
        mime = image.get("type", "") if image is not None else ""
        if (not fields["title"] or not fields["description"] or len(fields["title"]) > 100
                or len(fields["description"]) > 500 or not in_scope(link,base) or not in_scope(src,base)
                or not guid.startswith(base+"#pinterest-")
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}", guid.removeprefix(base+"#pinterest-"))
                or mime not in {"image/png","image/jpeg"} or image.get("medium") != "image"):
            raise ValueError(f"Invalid or out-of-scope Pinterest item: {project}")
        date = parsedate_to_datetime(fields["pubDate"])
        if date.tzinfo is None:
            raise ValueError("Pinterest publication date must have a timezone")
        items.append(dict(fields, project=project, image=src, mime=mime, date=date.astimezone(timezone.utc)))
    return items


def fetch_project(repo, base):
    name = repo["name"]
    try:
        data = get(base+"pinterest.rss")
    except HTTPError as error:
        if error.code in {404,410}:
            return []
        if error.code in {301,302,303,307,308}:
            print(f"Skipping redirected Pinterest feed: {name}")
            return []
        raise
    items = parse(data,name,base)
    if items:
        print(f"Discovered {name}: {len(items)} Pinterest cards")
    return items


def discover(owner, token):
    repos = [r for r in repositories(owner,token)
             if r.get("owner",{}).get("login","").casefold() == owner.casefold()]
    projects = list(eligible_projects(owner,repos))
    with ThreadPoolExecutor(max_workers=4) as pool:
        groups = list(pool.map(lambda pair: fetch_project(*pair), projects))
    return [item for group in groups for item in group]


def generate(owner, items, output, limit=1000):
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be 1..1000")
    base = f"https://{owner.lower()}.github.io/"
    unique = {}
    for item in items:
        key = item["guid"]
        if key in unique and unique[key] != item:
            raise ValueError(f"Conflicting Pinterest GUID: {key}")
        unique[key] = item
    selected = sorted(unique.values(), key=lambda i:(i["date"],i["guid"]), reverse=True)[:limit]
    root = ET.Element("rss",version="2.0")
    channel = ET.SubElement(root,"channel")
    for key,value in (("title",f"{owner} — project showcases"),
                      ("link",base),("description","Original project showcases, feature spotlights and release announcements"),
                      ("generator","ci-workflows Portfolio Pinterest RSS")):
        ET.SubElement(channel,key).text = value
    ET.SubElement(channel,f"{{{ATOM}}}link",href=base+"pinterest.rss",rel="self",type="application/rss+xml")
    for item in selected:
        node = ET.SubElement(channel,"item")
        for key in ("title","description","link"):
            ET.SubElement(node,key).text = item[key]
        ET.SubElement(node,"guid",isPermaLink="false").text = item["guid"]
        ET.SubElement(node,"pubDate").text = format_datetime(item["date"],usegmt=True)
        ET.SubElement(node,"category").text = item["project"]
        ET.SubElement(node,f"{{{MEDIA}}}content",url=item["image"],medium="image",type=item["mime"])
    ET.indent(root)
    data = ET.tostring(root,encoding="utf-8",xml_declaration=True)
    if len(data)>MAX_BYTES or len(ET.fromstring(data).findall("channel/item"))!=len(selected):
        raise ValueError("Invalid aggregated Pinterest RSS")
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_bytes(data+b"\n")
    print(f"Generated portfolio Pinterest RSS: {len(selected)} cards from {len({i['project'] for i in selected})} projects")


def add_discovery(index, verification):
    page = index.read_text(encoding="utf-8")
    if "</head>" not in page or "</main>" not in page:
        raise ValueError("Missing portfolio HTML structure")
    tag = '<link rel="alternate" type="application/rss+xml" title="Project showcases on Pinterest" href="/pinterest.rss">'
    if verification:
        if not re.fullmatch(r"[0-9a-fA-F]{32,64}",verification):
            raise ValueError("Invalid Pinterest domain verification token")
        tag += f'<meta name="p:domain_verify" content="{verification}">'
    page = page.replace("</head>",tag+"</head>",1)
    page = page.replace("</main>",'<p><a href="/pinterest.rss">Project showcases RSS</a></p></main>',1)
    index.write_text(page,encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--limit",type=int,default=1000)
    args = parser.parse_args()
    owner, repo = os.environ["GITHUB_REPOSITORY"].split("/")
    if repo.casefold() != f"{owner}.github.io".casefold():
        parser.error("Run only in the owner's root GitHub Pages repository")
    generate(owner, discover(owner,os.environ["GH_TOKEN"]), args.output/"pinterest.rss", args.limit)
    add_discovery(args.output/"index.html",os.getenv("PINTEREST_DOMAIN_VERIFY",""))


if __name__=="__main__":
    main()
