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

Use unique, persistent IDs and original images (prefer portrait 2:3 PNG/JPEG graphics). Paths are relative to the project's published website base; for the homepage use `./`. Put the images in the website's public asset directory. Keep descriptions meaningful, use timezone-qualified ISO timestamps, and preserve IDs and timestamps for already published entries. Do not republish unchanged content with new IDs. Only include items intended for public distribution.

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

Artifact: `pinterest-feed` containing `pinterest.rss`. Download it into the existing static website build before uploading the Pages artifact. The workflow does not deploy Pages separately, create Pins or upload images to Pinterest. The site must serve the images and destination pages referenced in the feed.

## Composite action

Use in a site's existing build job after checking out the project:

```yaml
- uses: RuchirChawdhry/ci-workflows/actions/pinterest-feed@main
  with:
    manifest-path: website/pinterest.json
    output-path: website/dist/pinterest.rss
    site-dir: website/dist
```

The default base is `https://OWNER.github.io/REPO/` (or the owner-site root for `OWNER.github.io`). Override `site-url` for a custom HTTPS domain. The generator verifies manifest fields, unique IDs and image paths, HTTPS same-site destinations, timezone-qualified dates, XML round-trip and optionally local image signatures. A failed validation prevents artifact upload. Use a reviewed commit SHA for production.

## Astro Pages integration

Set `pinterest: true` in the existing `pages-astro.yml` workflow's `with` block. By default it uses `website/pinterest.json`, checks images in the site's `public/`, and generates `public/pinterest.rss` before the normal Astro build. Change `pinterest-manifest` and `pinterest-site-url` if needed.

## Verify and connect

1. Deploy the public site as usual; confirm `pinterest.rss`, every item destination and each image URL return HTTP 200. Confirm the feed is RSS 2.0 and that the image URLs return the expected raster media.
2. Claim the site's domain or subpath in Pinterest Business.
3. In Pinterest settings, under bulk Pin creation and auto-publish, connect the public feed URL to the intended board.
4. Verify the feed is accepted and wait for Pinterest to create the first Pin (up to 24 hours).

No automatic publishing happens until the feed is connected to a Pinterest account. The smoke test validates the reusable workflow and artifact without publishing anything.
