# SEO audit composite action

Audit the live, deployed HTTPS site, not just build source files. The composite action works without a caller checkout, does not need a token or webmaster credentials, and does not modify the site or submit URLs.

## Usage

Run after the Pages deployment or from a scheduled/manual workflow:

```yaml
jobs:
  seo:
    runs-on: ubuntu-slim
    timeout-minutes: 10
    permissions:
      contents: read
    steps:
      - uses: RuchirChawdhry/ci-workflows/actions/seo-audit@main
        with:
          site-url: https://OWNER.github.io/REPO/
          max-pages: '20'
          fail-on-error: 'true'
```

For an owner-site repository, omit `site-url` to infer `https://OWNER.github.io/`; for a project repository, the inferred scope is `https://OWNER.github.io/REPO/`. For a custom domain, set its public HTTPS base URL explicitly. Pin a reviewed commit SHA instead of `main` for production reproducibility.

## Inputs

| Input | Default | Description |
|---|---|---|
| `site-url` | inferred | Published HTTPS base; only same-origin pages within that path are audited. Host-root robots.txt is checked even on project sites. |
| `max-pages` | 20 | Homepage plus unique sitemap URLs, capped at 1–200. Set a higher runner timeout for larger audits. |
| `indexnow-key` | empty | Public IndexNow key; verifies the host-root key file contains the expected key, without sending submissions. |
| `fail-on-error` | true | Strict gate on required checks. Use false to collect baseline evidence without blocking a deployment. |
| `report-path` | .artifacts/seo-audit/report.json | Relative JSON file in the caller workspace. |
| `artifact-name` | seo-audit | Unique report artifact name, especially for matrices. |

## Checks

- Site: root robots.txt is a nonempty UTF-8 text file, explicit crawler groups and allow directive, effective access for common search and AI bots, sitemap directives and sitemap XML/index expansion (same scope), llms.txt/llms-all.txt and RSS.
- Pages: HTTP 200 HTML, title <70 characters, one H1, unique nonempty description per page, relevant meta keywords as a project convention, self-canonical, Open Graph, no robots meta or X-Robots-Tag noindex/none, parseable typed Schema.org JSON-LD, language/main landmark, crawlable internal links.
- Optional public IndexNow key check. Webmaster tool ownership, actual indexing/rank, persuasive copy, full accessibility, JS rendering and rich-result quality are reported as unknown/manual rather than falsely passed.

The audit samples the homepage and sitemap entries; it is not a full graph crawler or a browser-rendered accessibility audit. By default it checks up to 20 pages and 25 sitemap files, with 4 MiB per response and 12-second request timeout. It follows only in-scope HTTPS redirects and will not fetch a page disallowed for its own audit user-agent. Use it only on sites you are authorized to audit. No credentials are passed to the target. The strict gate checks objective conventions, not guarantees of indexing or ranking.

Outputs: `report-path`, `errors`, `warnings`, `pages-audited`. The JSON artifact contains status, rule IDs, URLs and evidence for each check; the job summary aggregates errors by rule. Reports are uploaded even when a strict audit fails. Use unique artifact names for parallel sites. Consult the [page checklist](https://github.com/RuchirChawdhry/Checklists/blob/main/seo-page-checklist.md) and [site checklist](https://github.com/RuchirChawdhry/Checklists/blob/main/seo-site-checklist.md) for the full policy.
