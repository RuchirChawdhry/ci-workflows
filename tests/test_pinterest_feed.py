import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("pinterest_feed", ROOT / "actions/pinterest-feed/generate.py")
feed = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(feed)


def entry(id="one", **kwargs):
    return dict(id=id, title="Windows <&> UI", description="A real screenshot & docs",
                link="docs/", image=f"pins/{id}.png",
                published_at="2026-12-28T18:30:00+05:30", **kwargs)


class PinterestFeedTests(unittest.TestCase):
    def setUp(self):
        self.manifest = {"title": "FluentX", "description": "Windows UI", "items": [entry()]}
        self.base = "https://owner.github.io/FluentX/"
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.output = Path(self.temp.name) / "pinterest.rss"

    def generate(self, **kwargs):
        feed.generate(self.manifest, self.base, self.output, **kwargs)
        return ET.parse(self.output).getroot()

    def test_rss_elements_and_escaping(self):
        root = self.generate()
        self.assertEqual(root.get("version"), "2.0")
        node = root.find("channel/item")
        self.assertEqual(node.findtext("title"), "Windows <&> UI")
        self.assertEqual(node.findtext("link"), self.base + "docs/")
        self.assertEqual(node.findtext("pubDate"), "Mon, 28 Dec 2026 13:00:00 GMT")
        self.assertEqual(node.findtext("guid"), self.base + "#pinterest-one")
        media = node.find(f"{{{feed.MEDIA}}}content")
        self.assertEqual(media.attrib, {"url": self.base + "pins/one.png", "medium": "image", "type": "image/png"})
        first = self.output.read_bytes()
        self.generate()
        self.assertEqual(first, self.output.read_bytes())

    def test_newest_first_limit_and_stable_id(self):
        two = entry("two")
        two["published_at"] = "2026-12-29T00:00:00Z"
        self.manifest["items"].append(two)
        root = self.generate(limit=1)
        self.assertEqual(len(root.findall("channel/item")), 1)
        self.assertEqual(root.findtext("channel/item/guid"), self.base + "#pinterest-two")
        two["title"] = "Edited title"
        self.assertEqual(self.generate(limit=1).findtext("channel/item/guid"), self.base + "#pinterest-two")

    def test_reject_external_and_traversal_paths(self):
        for key in ("link", "image"):
            for value in ("https://evil.example/foo.png", "//evil.example/foo.png", "../foo.png", "%2e%2e/foo.png", "/foo.png", r"a\b.png"):
                with self.subTest(key=key, value=value):
                    original = self.manifest["items"][0][key]
                    self.manifest["items"][0][key] = value
                    with self.assertRaises(ValueError):
                        self.generate()
                    self.manifest["items"][0][key] = original

    def test_duplicate_id_and_image(self):
        self.manifest["items"].append(copy.deepcopy(self.manifest["items"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate item id"):
            self.generate()
        self.manifest["items"][1]["id"] = "two"
        with self.assertRaisesRegex(ValueError, "Duplicate image path"):
            self.generate()

    def test_missing_metadata_and_naive_timestamp(self):
        del self.manifest["items"][0]["description"]
        with self.assertRaises(ValueError):
            self.generate()
        self.manifest["items"][0]["description"] = "Valid"
        self.manifest["items"][0]["published_at"] = "2026-12-29T00:00:00"
        with self.assertRaisesRegex(ValueError, "timezone"):
            self.generate()

    def test_local_image_validation(self):
        root = Path(self.temp.name)
        image = root / "pins/one.png"
        image.parent.mkdir()
        with self.assertRaises(FileNotFoundError):
            self.generate(site_dir=root)
        image.write_bytes(b"not a PNG")
        with self.assertRaisesRegex(ValueError, "signature"):
            self.generate(site_dir=root)
        image.write_bytes(b"\x89PNG\r\n\x1a\n")
        self.generate(site_dir=root)

    def test_custom_site_and_github_pages_defaults(self):
        self.assertEqual(feed.default_site("Owner/FluentX"), self.base)
        self.assertEqual(feed.default_site("Owner/Owner.github.io"), "https://owner.github.io/")
        for invalid in ("http://owner.github.io/", "https://a:b@example.com/", "https://example.com/?q=x", "https://example.com/../"):
            with self.assertRaises(ValueError):
                feed.site_base(invalid)

    def test_fixture_matches_repository_image(self):
        manifest = json.loads((ROOT / "tests/fixtures/pinterest.json").read_text())
        feed.generate(manifest, self.base, self.output, site_dir=ROOT)
        self.assertEqual(ET.parse(self.output).find("channel/item").findtext("link"), self.base)


if __name__ == "__main__":
    unittest.main()
