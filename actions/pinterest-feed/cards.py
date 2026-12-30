"""Render original project screenshots into three repeatable portrait Pin designs."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from urllib.request import Request, build_opener, HTTPRedirectHandler

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageColor, ImageFilter

SIZE = (1000, 1500)
KINDS = {"showcase": "SHOWCASE", "feature": "FEATURE SPOTLIGHT", "release": "NEW RELEASE"}
ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}")


def font(size):
    # Pillow's bundled scalable Aileron font avoids machine-specific font dependencies.
    return ImageFont.load_default(size=size)


def wrap(draw, text, face, width):
    lines, line = [], ""
    for word in text.split():
        candidate = f"{line} {word}".strip()
        if draw.textlength(candidate, font=face) <= width:
            line = candidate
            continue
        if line:
            lines.append(line)
        line = ""
        for char in word:
            if line and draw.textlength(line + char, font=face) > width:
                lines.append(line)
                line = ""
            line += char
    if line:
        lines.append(line)
    return lines


def text_block(draw, text, x, y, width, height, *, size=56, minimum=30, color="#F5F7FF", bold=False):
    for n in range(size, minimum - 1, -1):
        face = font(n)
        lines = wrap(draw, text, face, width - 4)
        step = int(n * 1.2)
        if lines and step * len(lines) <= height:
            for i, line in enumerate(lines):
                draw.text((x, y + i * step), line, font=face, fill=color,
                          anchor="lt", stroke_width=1 if bold else 0)
            return y + len(lines) * step
    raise ValueError(f"Card text does not fit: {text[:80]!r}")


def read_screenshot(root, value):
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError("Screenshot paths must be repository-relative PNG or JPEG files")
    path = Path(value)
    if path.is_absolute() or ".." in path.parts or path.suffix.lower() not in {".png", ".jpg", ".jpeg"}:
        raise ValueError(f"Invalid screenshot path: {value}")
    path = (root / path).resolve(strict=True)
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError("Screenshot outside repository")
    # Restrict decoder selection before Pillow examines untrusted screenshot bytes.
    # GHSA-rr9w-vmjp-9cg9 concerns ImageMath integer arithmetic; this renderer
    # does not use ImageMath and must not accept TIFF or other image formats.
    with Image.open(path, formats=("PNG", "JPEG")) as raw:
        if raw.format not in {"PNG", "JPEG"} or raw.width < 32 or raw.height < 32:
            raise ValueError(f"Invalid screenshot: {value}")
        return ImageOps.exif_transpose(raw).convert("RGBA")


def background(accent):
    start, end = (12, 18, 36), (19, 28, 51)
    canvas = Image.new("RGB", SIZE)
    draw = ImageDraw.Draw(canvas)
    for y in range(SIZE[1]):
        t = y / (SIZE[1] - 1)
        draw.line((0, y, SIZE[0], y), fill=tuple(round(a*(1-t)+b*t) for a,b in zip(start,end)))
    glow = Image.new("RGBA", SIZE)
    gd = ImageDraw.Draw(glow)
    gd.ellipse((530, -320, 1390, 550), fill=(*accent, 105))
    gd.ellipse((-440, 960, 220, 1600), fill=(*accent, 45))
    canvas = Image.alpha_composite(canvas.convert("RGBA"), glow.filter(ImageFilter.GaussianBlur(120)))
    draw = ImageDraw.Draw(canvas)
    for x in range(60, 1000, 56):
        for y in range(290, 1430, 56):
            draw.ellipse((x, y, x+1, y+1), fill=(44, 55, 80, 255))
    return canvas


def screenshot_panel(canvas, photo, box):
    x, y, w, h = box
    fitted = ImageOps.contain(photo, (w-24, h-24), Image.Resampling.LANCZOS)
    px, py = x+(w-fitted.width)//2, y+(h-fitted.height)//2
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle((px-8,py-5,px+fitted.width+16,py+fitted.height+20), radius=18, fill="#090E20")
    d.rounded_rectangle((px-12,py-12,px+fitted.width+12,py+fitted.height+12),radius=16,
                        fill="#202D47", outline="#64748B", width=2)
    canvas.alpha_composite(fitted, (px, py))


def detail_crop(photo, rect):
    if (not isinstance(rect, list) or len(rect) != 4 or any(
            not isinstance(v, (int,float)) or not 0 <= v <= 1 for v in rect)
            or not rect[0] < rect[2] or not rect[1] < rect[3]):
        raise ValueError("detail must be normalized [left, top, right, bottom] coordinates")
    bounds = tuple(round(v * side) for v, side in zip(rect, (photo.width,photo.height)*2))
    if bounds[2]-bounds[0] < 8 or bounds[3]-bounds[1] < 8:
        raise ValueError("detail crop is too small")
    return photo.crop(bounds)


def render(brand, item, root, destination, *, repository):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository or ""):
        raise ValueError("Provide the GitHub owner/repository slug")
    card = item["card"]
    kind = card.get("type")
    if kind not in KINDS:
        raise ValueError(f"Unknown card type: {kind}")
    name = brand.get("name", "Open source")
    accent_raw = brand.get("accent", "#79D7FF")
    if (not isinstance(name, str) or not name.strip() or len(name) > 50
            or not isinstance(accent_raw, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", accent_raw)):
        raise ValueError("brand.name must be 1–50 characters and brand.accent must be #RRGGBB")
    accent = ImageColor.getrgb(accent_raw)
    accent = tuple(round(x*.73 + 255*.27) for x in accent)
    images = card.get("screenshots", [])
    if not isinstance(images, list) or not 1 <= len(images) <= (2 if kind == "showcase" else 1):
        raise ValueError(f"{kind} requires 1 screenshot (showcase permits 2)")
    photos = [read_screenshot(root, src) for src in images]
    canvas = background(accent)
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((60, 58, 79, 97), radius=7, fill=accent)
    text_block(draw, name, 96, 59, 480, 62, size=37, minimum=24, bold=True)
    label = KINDS[kind]
    label_font = font(24)
    label_width = int(draw.textlength(label, font=label_font)) + 44
    draw.rounded_rectangle((940-label_width, 53, 940, 104), radius=25, outline=accent, width=2)
    draw.text((940-label_width//2, 79), label, font=label_font, fill=accent, anchor="mm")
    headline = card.get("headline", item["title"])
    if not isinstance(headline, str) or not headline.strip():
        raise ValueError("headline must be nonempty text")
    if kind == "release":
        version = card.get("version")
        highlights = card.get("highlights")
        if (not isinstance(version, str) or not version.strip() or len(version) > 32
                or not isinstance(highlights, list) or not 1 <= len(highlights) <= 3
                or any(not isinstance(x, str) or not x.strip() or len(x) > 110 for x in highlights)):
            raise ValueError("release requires version and 1–3 concise highlights")
        text_block(draw, version, 60, 148, 880, 115, size=86, minimum=44, color=accent, bold=True)
        text_block(draw, headline, 60, 267, 880, 112, size=52, minimum=29, bold=True)
        screenshot_panel(canvas, photos[0], (60, 395, 880, 580))
        draw = ImageDraw.Draw(canvas)
        draw.text((60, 1010), "WHAT'S NEW", font=font(27), fill=accent, anchor="lt")
        for i, line in enumerate(highlights):
            y = 1060+i*83
            draw.rounded_rectangle((60,y+4,79,y+23), radius=5, fill=accent)
            text_block(draw,line,100,y,820,77,size=32,minimum=24)
    else:
        text_block(draw, headline, 60, 152, 880, 204, size=76 if kind=="showcase" else 70,
                   minimum=38, bold=True)
        if len(photos) == 2:
            screenshot_panel(canvas, photos[0], (60, 384, 880, 408))
            screenshot_panel(canvas, photos[1], (60, 812, 880, 408))
        elif kind == "feature" and "detail" in card:
            screenshot_panel(canvas, photos[0], (60, 360, 880, 550))
            draw = ImageDraw.Draw(canvas)
            draw.text((60, 925), "DETAIL / ENLARGED", font=font(26), fill=accent, anchor="lt")
            screenshot_panel(canvas, detail_crop(photos[0],card["detail"]), (60, 969, 880, 215))
        else:
            screenshot_panel(canvas, photos[0], (60, 384, 880, 790 if kind=="feature" else 810))
        draw = ImageDraw.Draw(canvas)
        text_block(draw, card.get("caption", item["description"]), 60, 1250, 880, 100,
                   size=36, minimum=24, color="#CFDAED")
    draw = ImageDraw.Draw(canvas)
    draw.line((60, 1376, 940, 1376), fill="#59708C", width=2)
    # The actual GitHub repository, not the project's display name, identifies the source.
    with Image.open(Path(__file__).with_name("github-mark.png")) as mark:
        logo = mark.convert("RGBA").resize((34, 34), Image.Resampling.LANCZOS)
    canvas.alpha_composite(logo, (60, 1400))
    draw = ImageDraw.Draw(canvas)
    text_block(draw, repository, 108, 1401, 832, 72, size=30, minimum=22,
               color="#F5F7FF")
    destination.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(destination, format="PNG", optimize=True)
    with Image.open(destination) as check:
        if check.size != SIZE or check.format != "PNG":
            raise ValueError("Generated card must be a 1000 × 1500 PNG")
        check.verify()


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_releases(repository, token):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Invalid GitHub repository")
    headers = {"User-Agent": "ci-workflows-pinterest", "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    # Read only the caller's official GitHub releases; do not send tokens to redirected hosts.
    request = Request(f"https://api.github.com/repos/{repository}/releases?per_page=100", headers=headers)
    with build_opener(NoRedirect()).open(request, timeout=30) as response:
        data = response.read(10_000_001)
    if len(data) > 10_000_000:
        raise ValueError("Release response too large")
    return json.loads(data)


def clean_line(text, limit):
    text = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[\x00-\x1f\ufffe\uffff]", " ", text)
    text = re.sub(r"[*_\u0060#]", "", text).strip()
    if len(text) > limit:
        text = text[:limit-3].rsplit(" ", 1)[0] + "..."
    return text


def release_entries(manifest, releases):
    config = manifest.get("auto_releases")
    if config is None:
        return []
    if not isinstance(config, dict):
        raise ValueError("auto_releases must be an object")
    count = config.get("limit", 5)
    if not isinstance(count, int) or not 1 <= count <= 20:
        raise ValueError("auto_releases.limit must be 1..20")
    since = datetime.fromisoformat(config["since"].replace("Z","+00:00")) if config.get("since") else None
    if since and since.tzinfo is None:
        raise ValueError("auto_releases.since must include timezone")
    valid = []
    for r in releases:
        if r.get("draft") or r.get("prerelease") or not r.get("published_at"):
            continue
        date = datetime.fromisoformat(r["published_at"].replace("Z","+00:00"))
        if since is not None and date < since:
            continue
        valid.append((date, r))
    items = []
    for _, r in sorted(valid, key=lambda x:(x[0],x[1]["id"]), reverse=True)[:count]:
        version = clean_line(r["tag_name"], 32)
        name = clean_line(r.get("name") or r["tag_name"], 80)
        body = r.get("body") or ""
        bullets = [clean_line(m.group(1), 100) for line in body.splitlines()
                   if (m := re.match(r"^\s*(?:[-*+]|\d+\.)\s+(.+)$", line))]
        highlights = [x for x in bullets if x][:3]
        if not highlights:
            highlights = [clean_line(x,100) for x in body.splitlines() if x.strip() and not x.lstrip().startswith("#")][:1]
        highlights = [x for x in highlights if x] or ["See the published release notes"]
        items.append({"id": f"github-release-{r['id']}", "title": f"{manifest['brand']['name']} {name}"[:100],
                      "description": f"{version}: " + "; ".join(highlights), "link": config["link"],
                      "published_at": r["published_at"],
                      "card": {"type":"release","version":version,"headline":name,
                               "highlights":highlights,"screenshots":config["screenshots"]}})
    return items


def prepare(manifest, root, output_dir, *, releases=None, repository=None):
    repository = repository or os.getenv("GITHUB_REPOSITORY")
    # Preserve existing image-only items; render only opt-in entries.
    brand = manifest.get("brand", {})
    if not isinstance(brand, dict):
        raise ValueError("brand must be an object")
    items = manifest.get("items")
    if not isinstance(items, list):
        raise ValueError("items must be a list")
    items = list(items)
    if manifest.get("auto_releases") is not None:
        if releases is None:
            releases = fetch_releases(repository or "", os.getenv("GH_TOKEN"))
        items += release_entries(manifest, releases)
    ids, names = set(), set()
    planned = []
    for original in items:
        if not isinstance(original, dict) or not isinstance(original.get("id"), str) or not ID.fullmatch(original["id"]):
            raise ValueError("Invalid item id")
        item = dict(original)
        if item["id"] in ids:
            raise ValueError("Duplicate item id")
        ids.add(item["id"])
        if "card" in item:
            if not isinstance(item["card"], dict):
                raise ValueError("card must be an object")
            if "image" in item:
                raise ValueError("Choose either a generated card or a pre-rendered image, not both")
            item["image"] = f"pins/generated/{item['id']}.png"
        if item.get("image") in names:
            raise ValueError("Duplicate image path")
        names.add(item.get("image"))
        planned.append(item)
    if sum("card" in item for item in planned) > 100:
        raise ValueError("At most 100 rendered cards per build")
    generated = set()
    for item in planned:
        if "card" not in item:
            continue
        dest = (output_dir / item["image"]).resolve()
        if not dest.is_relative_to(output_dir.resolve()):
            raise ValueError("Generated card outside output directory")
        render(brand, item, root, dest, repository=repository)
        generated.add(item["id"])
    return {**manifest, "items": planned}, generated
