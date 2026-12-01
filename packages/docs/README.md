# Ourogen Docs

MkDocs Material site published at **https://ourogen.ai/docs/**, on the same domain as the
marketing site (anote-ai/Ourogen-Landing-Page). It used to live at `docs.ourogen.ai`, which now
only redirects here.

## Develop

```bash
pip install -r requirements.txt
mkdocs serve          # http://127.0.0.1:8000/docs/
mkdocs build --strict # what CI and the deploy run
```

`site_url` defaults to `https://ourogen.ai/docs/`; set `DOCS_SITE_URL` to build for another
address. Keep links between pages relative (MkDocs does this for `[text](page.md)` links), since
the site is served from a sub-path.

## How it is served

```
ourogen.ai  ──CloudFront (marketing distribution)──▶  S3 site bucket
   /            → index.html (React landing page)        index.html, assets/…   ← Ourogen-Landing-Page deploy
   /docs/…      → docs/…/index.html                      docs/…                 ← this repo's deploy-docs.yml

docs.ourogen.ai ──CloudFront EK3EHTUQSOFMW──▶  S3 ourogen-docs   (redirects to ourogen.ai/docs/…)
```

The marketing deploy syncs with `--exclude "docs/*"`, so it never deletes the docs, and this
deploy only ever writes under `docs/`.

A CloudFront Function on the marketing distribution, **`ourogen-site-router`**
(code: `infra/cloudfront/ourogen-site-router.js` in Ourogen-Landing-Page), serves
`/docs/a/b/` from `docs/a/b/index.html` and adds missing trailing slashes with a 301. Without it,
the landing page's `index.html` still recovers docs URLs in the browser (it loads
`…/index.html` directly), so nothing 404s, but URLs look worse and search engines see a
JavaScript redirect, which is why the deploy keeps `docs.ourogen.ai` as a full copy until the
function is in place.

## Deploy

`.github/workflows/deploy-docs.yml` runs on every push to `main` that touches `packages/docs/**`
(or manually from **Actions → Deploy Docs → Run workflow**):

1. Builds with `--strict`.
2. Syncs `site/` to `s3://$S3_BUCKET_SITE/docs/` and invalidates `/docs/*` on the marketing
   distribution.
3. Checks that `https://ourogen.ai/docs/getting-started/installation/` returns the MkDocs page.
4. Updates `docs.ourogen.ai`:
   - if step 3 passed, with a redirect-only copy (`scripts/redirect_stubs.py`): every old URL
     answers with a canonical tag and an instant redirect to the same page under
     `ourogen.ai/docs/`, so bookmarks and search rankings carry over;
   - otherwise, with the full docs as before (no link breaks mid-migration), plus a warning in
     the run.

Repository variables (Settings → Secrets and variables → Actions → Variables):

| Variable | Value |
|---|---|
| `S3_BUCKET_SITE` | the bucket behind ourogen.ai (same value as in Ourogen-Landing-Page) |
| `CLOUDFRONT_DISTRIBUTION_ID_SITE` | the ourogen.ai distribution (same value as in Ourogen-Landing-Page) |
| `S3_BUCKET_DOCS` | `ourogen-docs` (legacy host; remove once retired) |
| `CLOUDFRONT_DISTRIBUTION_ID_DOCS` | `EK3EHTUQSOFMW` (legacy host; remove once retired) |

`AWS_REGION` and the `AWS_ROLE_ARN` secret are shared with the main deploy workflow. The role
(`github-panacea-role`) needs `s3:ListBucket` on the site bucket, `s3:PutObject`/`DeleteObject`/
`GetObject` on its `docs/*` objects, and `cloudfront:CreateInvalidation` on the marketing
distribution — it already has these for the landing page deploy.

## One-time AWS setup for ourogen.ai/docs/

Order matters: deploy the landing page change (which stops its sync deleting `docs/`) before the
first docs deploy to the site bucket.

1. **Router function.** From an Ourogen-Landing-Page checkout, with admin AWS credentials:

   ```bash
   infra/cloudfront/attach-function.sh ourogen-site-router <ourogen.ai distribution id>
   ```

   Or in the console (us-east-1): CloudFront → Functions → Create `ourogen-site-router`
   (runtime `cloudfront-js-2.0`), paste the file, Publish, then attach it to the ourogen.ai
   distribution's **default behavior** as a **Viewer request** function. Keep the existing
   403/404 → `/index.html` (200) error responses; the landing page needs them.
2. **Repository variables** `S3_BUCKET_SITE` and `CLOUDFRONT_DISTRIBUTION_ID_SITE` (above).
3. Run **Actions → Deploy Docs**. It publishes `ourogen.ai/docs/`, confirms it, and switches
   `docs.ourogen.ai` to redirects.

## Retiring docs.ourogen.ai

The redirect pages work on their own, but real HTTP 301s are better for search engines and
cheaper (CloudFront answers without reading S3):

1. Attach the legacy redirect function to the old distribution:

   ```bash
   infra/cloudfront/attach-function.sh docs-legacy-redirect EK3EHTUQSOFMW
   ```

   Until this is attached, the legacy distribution resolves folder URLs through its error
   response (which serves `/index.html`; the `docs-index-rewrite` function described in older
   versions of this README isn't attached), and that home page forwards the same path to
   `ourogen.ai/docs/` with JavaScript. Visitors land on the right page either way, but search
   engines treat a 301 as the definitive move. If the script reports another viewer-request
   function, re-run it with `--replace`.
2. In Google Search Console, add `ourogen.ai` if it isn't there and submit
   `https://ourogen.ai/sitemap.xml` (it includes `/docs/sitemap.xml`). Keep the
   `docs.ourogen.ai` property for a while to watch its pages drop out as the redirects are
   picked up. (The Change of address tool doesn't apply: it only handles whole-domain moves.)
3. Keep the 301s up for at least a year. After that the distribution, the `ourogen-docs`
   bucket, the `docs.ourogen.ai` certificate and Route 53 record, and the two `*_DOCS`
   variables can be deleted.
