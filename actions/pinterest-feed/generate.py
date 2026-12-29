"""Generate a deterministic Pinterest-compatible RSS 2.0 feed from a curated manifest."""
import argparse
from datetime import datetime, timezone
from email.utils import format_datetime
import json
import os
from pathlib import Path, PurePosixPath
import re
from urllib.parse import quote, urlsplit
import xml.etree.ElementTree as ET

MEDIA = "http://search.yahoo.com/mrss/"
ATOM = "http://www.w3.org/2005/Atom"
ET.register_namespace("media", MEDIA)
ET.register_namespace("atom", ATOM)
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def default_site(repository):
    owner, name = repository.split("/")
    root = f"https://{owner.lower()}.github.io/"
    return root if name.lower() == f"{owner.lower()}.github.io" else root + quote(name, safe="") + "/"


def site_base(value):
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment or "%" in parsed.path or "\\" in parsed.path
            or ".." in parsed.path.split("/") or any(c.isspace() for c in value)):
        raise ValueError("site-url must be an HTTPS website base without credentials, query or fragment")
    return value.rstrip("/") + "/"


def field(obj, name, limit):
    value = obj.get(name)
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"{name} must be nonempty text of at most {limit} characters")
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", value):
        raise ValueError(f"{name} contains invalid XML characters")
    return value.strip()


def relative(value, *, image=False):
    parsed = urlsplit(value)
    if (parsed.scheme or parsed.netloc or parsed.query or parsed.fragment
            or value.startswith("/") or "\\" in value or "%" in value
            or any(part == ".." for part in value.split("/"))
            or any(ord(c) < 32 for c in value)):
        raise ValueError("link and image must be paths relative to the project website")
    if image and PurePosixPath(value).suffix.lower() not in IMAGE_TYPES:
        raise ValueError("image must be a PNG or JPEG")
    if value == ".":
        return ""
    return value.removeprefix("./")


def validate_image(root, image):
    root = root.resolve(strict=True)
    path = (root / image).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"Image outside site directory or missing: {image}")
    with path.open("rb") as stream:
        magic = stream.read(8)
    suffix = path.suffix.lower()
    if not ((suffix == ".png" and magic == b"\x89PNG\r\n\x1a\n")
            or (suffix in (".jpg", ".jpeg") and magic.startswith(b"\xff\xd8\xff"))):
        raise ValueError(f"Invalid PNG/JPEG signature: {image}")


def generate(manifest, base, output, *, limit=100, site_dir=None, generated_ids=()):
    base = site_base(base)
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be in 1..1000")
    title = field(manifest, "title", 100)
    description = field(manifest, "description", 500)
    items = manifest.get("items")
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a nonempty list of original Pins")
    seen = set()
    images = set()
    entries = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Each item must be an object")
        ident = field(item, "id", 100)
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", ident) or ident in seen:
            raise ValueError(f"Invalid or duplicate item id: {ident}")
        seen.add(ident)
        image = relative(field(item, "image", 2048), image=True)
        if image in images:
            raise ValueError(f"Duplicate image path: {image}")
        images.add(image)
        if ident in generated_ids:
            validate_image(output.parent, image)
        elif site_dir is not None:
            validate_image(site_dir, image)
        link = relative(field(item, "link", 2048))
        stamp = datetime.fromisoformat(field(item, "published_at", 40).replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            raise ValueError("published_at must include a timezone")
        entries.append((stamp.astimezone(timezone.utc), ident, field(item, "title", 100),
                        field(item, "description", 500), link, image))
    root = ET.Element("rss", version="2.0")
    channel = ET.SubElement(root, "channel")
    for key, value in (("title", title), ("link", base), ("description", description),
                       ("generator", "ci-workflows Pinterest RSS")):
        ET.SubElement(channel, key).text = value
    ET.SubElement(channel, f"{{{ATOM}}}link", href=base + "pinterest.rss",
                  rel="self", type="application/rss+xml")
    for stamp, ident, title, description, link, image in sorted(entries, reverse=True)[:limit]:
        node = ET.SubElement(channel, "item")
        for key, value in (("title", title), ("description", description),
                           ("link", base + quote(link, safe="/")),
                           ("pubDate", format_datetime(stamp, usegmt=True))):
            ET.SubElement(node, key).text = value
        ET.SubElement(node, "guid", isPermaLink="false").text = base + "#pinterest-" + ident
        ET.SubElement(node, f"{{{MEDIA}}}content", url=base + quote(image, safe="/"),
                      medium="image", type=IMAGE_TYPES[PurePosixPath(image).suffix.lower()])
    ET.indent(root)
    data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    parsed = ET.fromstring(data)
    if len(parsed.findall("channel/item")) != min(limit, len(entries)):
        raise ValueError("Generated feed item count mismatch")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(data + b"\n")
    print(f"Validated {output}: {min(limit, len(entries))} unique Pins")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--site-url", default="")
    parser.add_argument("--repository", default=os.getenv("GITHUB_REPOSITORY", ""), help="GitHub owner/repo (defaults to Actions context)")
    parser.add_argument("--site-dir", type=Path)
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()
    if args.manifest.stat().st_size > 2_000_000:
        parser.error("Manifest exceeds 2 MB")
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        parser.error("Manifest must be an object")
    generated = ()
    if manifest.get("auto_releases") is not None or any(
        isinstance(item, dict) and "card" in item for item in manifest.get("items", [])
    ):
        from cards import prepare
        manifest, generated = prepare(manifest, Path.cwd(), args.output.parent, repository=args.repository)
    generate(manifest, args.site_url or default_site(args.repository),
             args.output, limit=args.limit, site_dir=args.site_dir, generated_ids=generated)


if __name__ == "__main__":
    main()
