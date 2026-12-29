# Pinterest RSS publishing

Generate `pinterest.rss` containing original visual content for Pinterest's [RSS auto-publish](https://help.pinterest.com/en/business/article/auto-publish-pins-from-your-rss-feed). This feed is separate from the release `feed.rss`. No Pinterest API credentials or third-party publisher are required.

## Pin manifest

Create `website/pinterest.json`:

```json
{
  "title": "FluentX – Windows UI patterns",
  "description": "Original Windows UI designs and developer examples.",
  "items": [
    {
      "id": "titlebar-dark-v1",
      "title": "Custom Windows 11 title bar in WPF",
      "description": "Explore FluentX's dark title bar with a native command bar.",
      "link": "docs/titlebar/",
      "image": "pins/titlebar-dark-v1.png",
      "published_at": "2026-12-29T00:00:00Z"
    }
  ]
}
```

Use unique, persistent IDs and original images (prefer portrait 2:3 PNG/JPEG graphics). A manual `image` entry remains supported. Paths are relative to the project's published website base; for the homepage use `./`. Put the images in the website's public asset directory. Keep descriptions meaningful, use timezone-qualified ISO timestamps, and preserve IDs and timestamps for already published entries. Do not republish unchanged content with new IDs. Only include items intended for public distribution.

## Automatic branded cards

To generate imagery instead of providing a finished image, replace an item's `image` with a `card` object. The central action renders actual repository screenshot PNGs/JPEGs with three different 1000 × 1500 portrait compositions. It keeps the whole screenshot visible (no crop), uses a single pinned Pillow renderer and bundles the generated PNGs alongside the feed. Every card includes the GitHub mark and actual caller repository slug in its footer. Local runs may supply `--repository OWNER/REPO`. No AI image generation or Pinterest credentials are needed.

Set the top-level brand once:

```json
"brand": { "name": "FluentX", "accent": "#62B8FF" }
```

For each Pin, choose a card type and provide screenshot paths relative to the **repository**, not the website:

| Type | Required card properties | Optional |
|---|---|---|
| `showcase` | `type`, `screenshots` (1–2) | `headline`, `caption` |
| `feature` | `type`, `screenshots` (1) | `headline`, `caption`, `detail` |
| `release` | `type`, `screenshots` (1), `version`, `highlights` (1–3) | `headline` |

```json
"card": {
  "type": "showcase",
  "screenshots": ["screenshots/gallery/wpf/overview.png"],
  "headline": "Build polished Windows UIs",
  "caption": "Native WPF and WinUI 3 controls"
}
```

For a feature spotlight, optionally set `detail: [0, 0, 1, 0.2]` (normalized left/top/right/bottom) to show an enlarged detail below the original full screenshot. The original view is preserved.

Each generated image is written at `pins/generated/<id>.png` beside the feed; the RSS automatically references its public HTTPS URL. Use readable, concise text and original screenshots from ScreenOx. Keep IDs and timestamps stable; create new entries only for genuinely new features or releases. Rendered cards require no checked-in PNG copies beyond the source screenshots. Up to 100 cards can be rendered per build.

### Automatic release announcements

Optionally add this top-level configuration:

```json
"auto_releases": {
  "link": "docs/releases/",
  "screenshots": ["screenshots/gallery/wpf/overview.png"],
  "limit": 5,
  "since": "2026-12-29T00:00:00Z"
}
```

The action fetches the caller's GitHub releases using the read-only GitHub token, excludes drafts and prereleases, uses the real publication date and stable release ID, and extracts up to three concise highlights from release notes. Set `link` to an existing public site page describing releases; the image must be an original repository asset. The optional `since` prevents flooding a new Pinterest board with older releases. Refresh the site's default-branch build on a schedule, or on a release-related source update. Existing release IDs remain stable even if the template is rebuilt. No release means no release announcement; do not fabricate one.

## Reusable workflow

```yaml
jobs:
  pinterest:
    uses: RuchirChawdhry/ci-workflows/.github/workflows/pinterest-rss.yml@main
    with:
      manifest-path: website/pinterest.json
      site-dir: website/public
      limit: 100
```

Artifact: `pinterest-feed` containing `pinterest.rss` and generated `pins/generated/*.png` (if configured). Download the entire artifact into the existing static website build before uploading the Pages artifact. The workflow does not deploy Pages separately, create Pins or upload images to Pinterest. The site must serve the images and destination pages referenced in the feed.

## Composite action

Use in a site's existing build job after checking out the project:

```yaml
- uses: RuchirChawdhry/ci-workflows/actions/pinterest-feed@main
  with:
    manifest-path: website/pinterest.json
    output-path: website/dist/pinterest.rss
    site-dir: website/dist
```

The default base is `https://OWNER.github.io/REPO/` (or the owner-site root for `OWNER.github.io`). Override `site-url` for a custom HTTPS domain. The renderer validates image paths and signatures, verifies 1000 × 1500 output and fails on overflowing text. The generator verifies manifest fields, unique IDs and image paths, HTTPS same-site destinations, timezone-qualified dates, XML round-trip and optionally local image signatures. A failed validation prevents artifact upload. Use a reviewed commit SHA for production.

## Astro Pages integration

Set `pinterest: true` in the existing `pages-astro.yml` workflow's `with` block. By default it uses `website/pinterest.json`, checks images in the site's `public/`, and generates `public/pinterest.rss` before the normal Astro build. Change `pinterest-manifest` and `pinterest-site-url` if needed.

## Verify and connect

1. Deploy the public site as usual; confirm `pinterest.rss`, every item destination and each image URL return HTTP 200. Confirm the feed is RSS 2.0 and that the image URLs return the expected raster media.
2. Claim the site's domain or subpath in Pinterest Business.
3. In Pinterest settings, under bulk Pin creation and auto-publish, connect the public feed URL to the intended board.
4. Verify the feed is accepted and wait for Pinterest to create the first Pin (up to 24 hours).

No automatic publishing happens until the feed is connected to a Pinterest account. The smoke test validates the reusable workflow and artifact without publishing anything.

## One central portfolio feed

Enable `pinterest: true` on the owner's `OWNER.github.io` caller of `sitemap-index.yml`. Optionally set `pinterest-domain-verify` to the public token from Pinterest's HTML tag and `pinterest-limit` (default 1000). Schedule the root workflow to refresh periodically.

The root workflow discovers public, owner-owned GitHub Pages projects independently of whether they have sitemaps, fetches their `pinterest.rss` files, and publishes a single `https://OWNER.github.io/pinterest.rss`. Missing feeds are skipped. It preserves stable project GUIDs, publication dates, descriptions, destination URLs and image URLs, verifies they belong to the same project path, and deduplicates exact GUIDs. Conflicting or malformed eligible feeds fail the build, preserving the previous deployed site.

Connect **only this root feed** to one public Pinterest board. Each project can add many unique cards without a new Pinterest connection. Pinterest binds a feed to one board; separate boards require separate feeds or API publishing. Keep each project's own feed and images deployed as the source of truth.
