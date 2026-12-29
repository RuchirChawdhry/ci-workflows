from pathlib import Path
import sys
from unittest.mock import patch
from urllib.error import HTTPError
import xml.etree.ElementTree as ET

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import pinterest_feeds as feeds

MEDIA = feeds.MEDIA


def feed(project="Demo", item="card", link=None, image=None):
    base = f"https://owner.github.io/{project}/"
    return f'''<rss version="2.0" xmlns:media="{MEDIA}"><channel>
    <title>{project}</title><link>{base}</link><description>Demo</description>
    <generator>ci-workflows Pinterest RSS</generator>
    <item><title>Feature</title><description>Original card</description>
    <link>{link or base}</link><guid isPermaLink="false">{base}#pinterest-{item}</guid>
    <pubDate>Tue, 29 Dec 2026 00:00:00 GMT</pubDate>
    <media:content url="{image or base+'pins/generated/'+item+'.png'}" medium="image" type="image/png"/>
    </item></channel></rss>'''.encode()


def test_aggregate_across_projects_preserves_ids_and_images(tmp_path):
    one = feeds.parse(feed("One"),"One","https://owner.github.io/One/")
    two = feeds.parse(feed("Two"),"Two","https://owner.github.io/Two/")
    out = tmp_path/"pinterest.rss"
    feeds.generate("Owner",one+two+one,out)
    root = ET.parse(out).getroot()
    assert len(root.findall("channel/item"))==2
    assert {n.findtext("guid") for n in root.findall("channel/item")} == {
        "https://owner.github.io/One/#pinterest-card","https://owner.github.io/Two/#pinterest-card"}
    assert {n.find(f"{{{MEDIA}}}content").get("url") for n in root.findall("channel/item")} == {
        "https://owner.github.io/One/pins/generated/card.png","https://owner.github.io/Two/pins/generated/card.png"}
    assert root.find(f"channel/{{{feeds.ATOM}}}link").get("href")=="https://owner.github.io/pinterest.rss"
    first = out.read_bytes()
    feeds.generate("Owner",two+one,out)
    assert out.read_bytes()==first


@pytest.mark.parametrize("url",["https://evil.example/a.png","https://owner.github.io/Other/a.png",
                                "https://owner.github.io/Demo/%2e%2e/a.png"])
def test_reject_out_of_scope_urls(url):
    with pytest.raises(ValueError):
        feeds.parse(feed(image=url),"Demo","https://owner.github.io/Demo/")
    with pytest.raises(ValueError):
        feeds.parse(feed(link=url),"Demo","https://owner.github.io/Demo/")


def test_discovery_ignores_private_root_unpublished_and_missing_feeds():
    repos=[dict(name=x,owner={"login":"Owner"},private=p,has_pages=s)
           for x,p,s in [("Owner.github.io",False,True),("Demo",False,True),("NoFeed",False,True),
                         ("Hidden",True,True),("NoPages",False,False)]]
    def get(url):
        if "NoFeed" in url:
            raise HTTPError(url,404,"Missing",{},None)
        assert url=="https://owner.github.io/Demo/pinterest.rss"
        return feed()
    with patch.object(feeds,"repositories",return_value=repos),patch.object(feeds,"get",side_effect=get):
        items=feeds.discover("Owner","read-only-token")
    assert len(items)==1 and items[0]["project"]=="Demo"


def test_invalid_xml_and_conflicts_fail(tmp_path):
    with pytest.raises(ValueError):
        feeds.parse(b'<!DOCTYPE rss><rss/>',"Demo","https://owner.github.io/Demo/")
    items=feeds.parse(feed(),"Demo","https://owner.github.io/Demo/")
    with pytest.raises(ValueError,match="Conflicting"):
        feeds.generate("Owner",items+[dict(items[0],title="Different")],tmp_path/"pinterest.rss")


def test_footer_discovery_and_verification(tmp_path):
    p=tmp_path/"index.html"
    p.write_text("<html><head></head><body><main></main></body></html>")
    token="a"*32
    feeds.add_discovery(p,token)
    assert f'<meta name="p:domain_verify" content="{token}">' in p.read_text()
    assert 'href="/pinterest.rss"' in p.read_text()
    with pytest.raises(ValueError):
        feeds.add_discovery(p,'"><script>')


def test_central_workflow_pinterest_is_opt_in():
    workflow=yaml.load((ROOT/".github/workflows/sitemap-index.yml").read_text(),Loader=yaml.BaseLoader)
    assert workflow["on"]["workflow_call"]["inputs"]["pinterest"]["default"]=="false"
    steps=workflow["jobs"]["build"]["steps"]
    pin=next(s for s in steps if s["name"]=="Aggregate portfolio Pinterest cards")
    assert pin["if"]=="${{ inputs.pinterest }}"
    assert "pinterest_feeds.py" in pin["run"]
    assert steps.index(pin)<next(i for i,s in enumerate(steps) if s["name"]=="Upload GitHub Pages artifact")
