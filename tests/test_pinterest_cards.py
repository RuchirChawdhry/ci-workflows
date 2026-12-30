from datetime import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image, UnidentifiedImageError

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("pinterest_cards", ROOT / "actions/pinterest-feed/cards.py")
cards = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cards)


class CardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.output = self.root / "site"
        (self.root / "screenshots").mkdir()
        # Deliberately wide: ensures layout handles landscape screenshots without cropping.
        im = Image.new("RGB", (800, 400), "#114477")
        im.paste("#FF0033", (0, 0, 25, 400))
        im.paste("#33FF00", (775, 0, 800, 400))
        im.save(self.root / "screenshots/app.png")
        self.brand = {"name": "FluentX", "accent": "#53B2FF"}
        self.item = {"id": "demo", "title": "Native Windows UI", "description": "Real screenshot.",
                     "link": "./", "published_at": "2026-12-29T00:00:00Z",
                     "card": {"type": "showcase", "screenshots": ["screenshots/app.png"]}}

    def test_all_three_cards_are_deterministic_pngs_and_preserve_full_image(self):
        hashes = set()
        for kind in ("showcase", "feature", "release"):
            self.item["card"]["type"] = kind
            if kind == "release":
                self.item["card"].update(version="v1.0.0", highlights=["Improved UI", "New docs"])
            path = self.output / f"{kind}.png"
            cards.render(self.brand, self.item, self.root, path, repository="RuchirChawdhry/FluentX")
            first = path.read_bytes()
            cards.render(self.brand, self.item, self.root, path, repository="RuchirChawdhry/FluentX")
            self.assertEqual(first, path.read_bytes())
            hashes.add(hashlib.sha256(first).hexdigest())
            with Image.open(path) as image:
                self.assertEqual(image.size, (1000, 1500))
                colors = set(image.get_flattened_data())
                self.assertIn((255, 0, 51), colors)
                self.assertIn((51, 255, 0), colors)
        self.assertEqual(len(hashes), 3)

    def test_spotlight_detail_crop_retains_original_panel(self):
        self.item["card"].update(type="feature", detail=[0,0,1,.2])
        path = self.output / "detail.png"
        cards.render(self.brand, self.item, self.root, path, repository="RuchirChawdhry/FluentX")
        self.assertTrue(path.is_file())
        with self.assertRaises(ValueError):
            cards.detail_crop(Image.new("RGB", (100,100)), [0,0,2,1])

    def test_repository_attribution_is_in_footer_only(self):
        one, two = self.output / "one.png", self.output / "two.png"
        cards.render(self.brand, self.item, self.root, one, repository="RuchirChawdhry/FluentX")
        cards.render(self.brand, self.item, self.root, two, repository="OtherOwner/DifferentRepo")
        with Image.open(one) as a, Image.open(two) as b:
            self.assertEqual(a.crop((0,0,1000,1376)).tobytes(), b.crop((0,0,1000,1376)).tobytes())
            self.assertNotEqual(a.crop((0,1376,1000,1500)).tobytes(), b.crop((0,1376,1000,1500)).tobytes())

    def test_generated_path_and_existing_images(self):
        manual = {"id": "manual", "image": "pins/manual.png"}
        manifest = {"brand": self.brand, "items": [self.item, manual]}
        result, generated = cards.prepare(manifest, self.root, self.output, repository="RuchirChawdhry/FluentX")
        self.assertEqual(generated, {"demo"})
        self.assertEqual(result["items"][0]["image"], "pins/generated/demo.png")
        self.assertEqual(result["items"][1], manual)
        self.assertNotIn("image", self.item)
        self.assertTrue((self.output / "pins/generated/demo.png").is_file())

    def test_rejects_escaping_and_invalid_source_paths(self):
        for path in ("../secret.png", "/secret.png", "screenshots/missing.png"):
            self.item["card"]["screenshots"] = [path]
            with self.subTest(path=path), self.assertRaises((ValueError, FileNotFoundError)):
                cards.render(self.brand, self.item, self.root, self.output / "bad.png", repository="RuchirChawdhry/FluentX")

    def test_only_png_and_jpeg_decoders_are_allowed(self):
        # File extensions alone must not permit other Pillow decoders.
        disguised = self.root / "screenshots/disguised.png"
        Image.new("RGB", (64, 64)).save(disguised, format="TIFF")
        with self.assertRaises(UnidentifiedImageError):
            cards.read_screenshot(self.root, "screenshots/disguised.png")
        jpeg = self.root / "screenshots/valid.jpeg"
        Image.new("RGB", (64, 64)).save(jpeg, format="JPEG")
        self.assertEqual(cards.read_screenshot(self.root, "screenshots/valid.jpeg").mode, "RGBA")

    def test_rejects_duplicate_ids_and_manual_generated_collision(self):
        with self.assertRaisesRegex(ValueError, "Duplicate item id"):
            cards.prepare({"brand": self.brand, "items": [self.item, self.item]}, self.root,self.output, repository="RuchirChawdhry/FluentX")
        with self.assertRaisesRegex(ValueError, "Duplicate image path"):
            cards.prepare({"brand": self.brand, "items": [self.item, {"id":"other","image":"pins/generated/demo.png"}]}, self.root,self.output, repository="RuchirChawdhry/FluentX")

    def test_release_entries_use_published_stable_release_ids_and_real_notes(self):
        cfg = {"brand": self.brand, "items": [self.item], "auto_releases": {
            "link": "docs/releases/", "screenshots": ["screenshots/app.png"], "limit": 5,
            "since":"2026-12-27T00:00:00Z"}}
        stable = {"id": 42, "name": "Version one", "tag_name": "v1.0.0",
                  "body": "## Changes\n- Better **UI**\n- Updated [docs](https://example.com)\n",
                  "published_at": "2026-12-29T00:00:00Z", "draft": False, "prerelease": False}
        releases = [stable, dict(stable,id=43,draft=True), dict(stable,id=44,prerelease=True),
                    dict(stable,id=45,published_at="2026-12-01T00:00:00Z")]
        entries = cards.release_entries(cfg, releases)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["id"], "github-release-42")
        self.assertEqual(entries[0]["card"]["highlights"], ["Better UI", "Updated docs"])
        result, generated = cards.prepare(cfg, self.root, self.output, releases=releases, repository="RuchirChawdhry/FluentX")
        self.assertEqual(generated, {"demo", "github-release-42"})
        self.assertEqual(result["items"][1]["image"], "pins/generated/github-release-42.png")
        self.assertEqual(cards.release_entries(cfg, []), [])
