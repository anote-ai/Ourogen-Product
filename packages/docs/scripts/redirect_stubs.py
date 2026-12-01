"""Build a redirect-only copy of the docs for the legacy docs.ourogen.ai host.

The docs now live at https://ourogen.ai/docs/. Old links, bookmarks, and search
results still point at docs.ourogen.ai, which is a plain S3 + CloudFront static
host, so it can't send HTTP redirects without extra CloudFront setup. Instead,
for every page in the built site this writes a tiny HTML page at the same path
that:

* declares the new URL as canonical (search engines move ranking to it),
* redirects with an instant meta refresh (treated as a permanent redirect by
  Google and works without JavaScript), and
* redirects with JavaScript first, keeping any #anchor and ?query.

The home page and the 404 page redirect to the same path on the new host. A
distribution whose 403/404 error response serves /index.html (as
docs.ourogen.ai's does) therefore still sends every old deep link to the
matching page, and links to pages this script never saw land somewhere useful.

Usage:
    python scripts/redirect_stubs.py SITE_DIR OUT_DIR [--base https://ourogen.ai/docs/]
"""

from __future__ import annotations

import argparse
import html
import json
import shutil
from pathlib import Path

DEFAULT_BASE = "https://ourogen.ai/docs/"

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Moved to {target_text}</title>
<link rel="canonical" href="{target_attr}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<script>location.replace({target_js} + location.search + location.hash);</script>
<meta http-equiv="refresh" content="0; url={target_attr}">
<style>body{{font:16px/1.5 system-ui,sans-serif;margin:4rem auto;max-width:36rem;padding:0 1rem;color:#000;background:#fff}}a{{color:inherit}}@media (prefers-color-scheme:dark){{body{{color:#fff;background:#212121}}}}</style>
</head>
<body>
<p>The Ourogen docs have moved to <a href="{target_attr}">{target_text}</a>.</p>
</body>
</html>
"""

NOT_FOUND = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Ourogen Docs have moved</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<script>location.replace({base_js}.replace(/\\/$/, "") + location.pathname + location.search + location.hash);</script>
<meta http-equiv="refresh" content="0; url={base_attr}">
<style>body{{font:16px/1.5 system-ui,sans-serif;margin:4rem auto;max-width:36rem;padding:0 1rem;color:#000;background:#fff}}a{{color:inherit}}@media (prefers-color-scheme:dark){{body{{color:#fff;background:#212121}}}}</style>
</head>
<body>
<p>The Ourogen docs have moved to <a href="{base_attr}">{base_text}</a>.</p>
</body>
</html>
"""


HOME = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Moved to {base_text}</title>
<link rel="canonical" href="{base_attr}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<script>location.replace({base_js}.replace(/\\/$/, "") + location.pathname + location.search + location.hash);</script>
<meta http-equiv="refresh" content="0; url={base_attr}">
<style>body{{font:16px/1.5 system-ui,sans-serif;margin:4rem auto;max-width:36rem;padding:0 1rem;color:#000;background:#fff}}a{{color:inherit}}@media (prefers-color-scheme:dark){{body{{color:#fff;background:#212121}}}}</style>
</head>
<body>
<p>The Ourogen docs have moved to <a href="{base_attr}">{base_text}</a>.</p>
</body>
</html>
"""


def target_for(rel: Path, base: str) -> str:
    """Map a built file (e.g. cli/overview/index.html) to its new URL."""
    path = rel.as_posix()
    if path == "index.html":
        path = ""
    elif path.endswith("/index.html"):
        path = path[: -len("index.html")]
    return base + path


def render(template: str, **urls: str) -> str:
    values = {}
    for key, url in urls.items():
        values[f"{key}_attr"] = html.escape(url, quote=True)
        values[f"{key}_text"] = html.escape(url, quote=False)
        # json.dumps gives a valid JS string; escape "</" so it can't end the script.
        values[f"{key}_js"] = json.dumps(url).replace("</", "<\\/")
    return template.format(**values)


def build(site: Path, out: Path, base: str) -> int:
    if not base.endswith("/"):
        base += "/"
    if out.exists():
        shutil.rmtree(out)
    count = 0
    for page in sorted(site.rglob("*.html")):
        rel = page.relative_to(site)
        dest = out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if rel.as_posix() == "404.html":
            dest.write_text(render(NOT_FOUND, base=base), encoding="utf-8")
        elif rel.as_posix() == "index.html":
            dest.write_text(render(HOME, base=base), encoding="utf-8")
        else:
            dest.write_text(render(PAGE, target=target_for(rel, base)), encoding="utf-8")
        count += 1
    if not (out / "404.html").exists():
        (out / "404.html").write_text(render(NOT_FOUND, base=base), encoding="utf-8")
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("site", type=Path, help="built MkDocs site directory")
    parser.add_argument("out", type=Path, help="output directory (replaced)")
    parser.add_argument("--base", default=DEFAULT_BASE, help=f"new docs root URL (default {DEFAULT_BASE})")
    args = parser.parse_args()
    count = build(args.site, args.out, args.base)
    print(f"Wrote {count} redirect pages to {args.out} -> {args.base}")


if __name__ == "__main__":
    main()
