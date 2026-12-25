"""Finish every page of thriftor.ai the same way, and write the site-wide files.

    python tools/build_site.py            # rewrite pages and sitemap.xml
    python tools/build_site.py --check    # change nothing; exit 1 if anything is out of date

What it adds to each page (and keeps current when a page changes):

- the fonts, served from this site (no request to Google or anyone else);
- a Content-Security-Policy that lets only this page's own scripts run: the
  hash of each inline script is worked out here, so editing a script and
  forgetting to rebuild is caught by --check (and by tools/check_site.py);
- one set of share-card tags (Open Graph and X/Twitter), taken from the
  page's own title, description and address;
- structured data (JSON-LD): the company on the home page, the author and
  date on blog posts.

It also writes sitemap.xml (every page except the 404 page). Pages are plain HTML:
edit them, then run this.
Run it after tools/build_docs.py too, which rewrites the docs pages.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import os
import re
import sys
from typing import Dict, List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://thriftor.ai"
CARD = f"{SITE}/social/thriftor-card.png"
CARD_ALT = "Thriftor: pay less for every agent step, and prove it to finance."
NOT_PAGES = {".git", ".github", "tools", "apps-script", "fonts", "brand", "team", "social", ".well-known", "node_modules"}
NOT_IN_SITEMAP = {"404.html"}

FONT_FACE = (
    '@font-face{font-family:"Geist";font-style:normal;font-weight:100 900;font-display:swap;'
    'src:url(/fonts/geist-latin-wght.woff2) format("woff2-variations"),url(/fonts/geist-latin-wght.woff2) format("woff2");'
    "unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,"
    "U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD}"
    '@font-face{font-family:"Geist Mono";font-style:normal;font-weight:100 900;font-display:swap;'
    'src:url(/fonts/geist-mono-latin-wght.woff2) format("woff2-variations"),url(/fonts/geist-mono-latin-wght.woff2) format("woff2");'
    "unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,"
    "U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD}"
)

_GOOGLE_FONTS = re.compile(r'<link rel="(?:preconnect|stylesheet)" href="https://fonts\.(?:googleapis|gstatic)\.com[^>]*>\n?')
_OLD_BLOCKS = re.compile(r"<!-- site:csp -->.*?<!-- /site:csp -->\n?|<!-- site:head\b.*?<!-- /site:head -->\n?", re.S)
# Only the tags this script writes. A page's own og:title, og:description, og:type and article:* stay as the author set them.
_SHARE_TAGS = re.compile(r'<meta (?:property|name)="(?:og:url|og:image[^"]*|og:site_name|og:locale|twitter:[^"]*)" content="[^"]*">\n?')
_INLINE_SCRIPT = re.compile(r"<script(?![^>]*\bsrc=)(?![^>]*type=\"application/ld\+json\")[^>]*>(.*?)</script>", re.S)


def pages() -> List[str]:
    found = []
    for folder, dirs, files in os.walk(ROOT):
        dirs[:] = sorted(d for d in dirs if d not in NOT_PAGES)
        for f in sorted(files):
            if f.endswith(".html"):
                found.append(os.path.relpath(os.path.join(folder, f), ROOT).replace(os.sep, "/"))
    return found


def url_of(rel: str) -> str:
    if rel == "index.html":
        return SITE + "/"
    if rel.endswith("/index.html"):
        return f"{SITE}/{rel[:-len('index.html')]}"
    return f"{SITE}/{rel}"


def _grab(pattern: str, text: str) -> Optional[str]:
    m = re.search(pattern, text, re.S)
    return html.unescape(m.group(1)) if m else None


def _script_hash(code: str) -> str:
    # Line endings are normalised: git may check files out with CRLF, and the server sends LF.
    digest = hashlib.sha256(code.replace("\r\n", "\n").encode("utf-8")).digest()
    return "sha256-" + base64.b64encode(digest).decode("ascii")


def policy(text: str) -> str:
    hashes = sorted({_script_hash(m.group(1)) for m in _INLINE_SCRIPT.finditer(text)})
    scripts = " ".join(["'self'"] + [f"'{h}'" for h in hashes])
    has_form = "data-endpoint=" in text
    connect = "'self' https://script.google.com https://script.googleusercontent.com" if has_form else "'self'"
    return "; ".join(["default-src 'self'", f"script-src {scripts}", "style-src 'self' 'unsafe-inline'",
                      "img-src 'self' data:", "font-src 'self'", f"connect-src {connect}",
                      "form-action 'self'", "base-uri 'none'", "object-src 'none'"])


def _ld(data: Dict) -> str:
    body = json.dumps(data, ensure_ascii=False, indent=1).replace("</", "<\\/")
    return f'<script type="application/ld+json">\n{body}\n</script>'


def structured_data(rel: str, title: str, desc: str, url: str, published: Optional[str], text: str) -> str:
    org = {"@type": "Organization", "@id": f"{SITE}/#org", "name": "Thriftor", "legalName": "Thriftor, Inc.",
           "url": f"{SITE}/", "logo": f"{SITE}/brand/thriftor-icon-512.png", "email": "sayed@thriftor.ai",
           "address": {"@type": "PostalAddress", "addressRegion": "WA", "addressCountry": "US"}}
    if rel == "index.html":
        return _ld({"@context": "https://schema.org", "@graph": [
            org, {"@type": "WebSite", "@id": f"{SITE}/#site", "url": f"{SITE}/", "name": "Thriftor",
                  "description": desc, "inLanguage": "en", "publisher": {"@id": f"{SITE}/#org"}}]})
    if rel.startswith("blog/") and rel != "blog/index.html" and published:
        by = _grab(r'class="meta2">\s*([^·<]+?)\s*·', text)
        author = {"@type": "Person", "name": by} if by else {"@id": f"{SITE}/#org"}
        return _ld({"@context": "https://schema.org", "@type": "BlogPosting", "headline": title, "description": desc,
                    "datePublished": published, "author": author, "image": CARD, "inLanguage": "en",
                    "mainEntityOfPage": url, "publisher": {**org, "@id": f"{SITE}/#org"}})
    return ""


def finalize(rel: str, text: str) -> str:
    text = text.replace("\r\n", "\n")
    text = _OLD_BLOCKS.sub("", text)
    text = _SHARE_TAGS.sub("", text)
    text = _GOOGLE_FONTS.sub("", text)
    title_full = _grab(r"<title>(.*?)</title>", text) or "Thriftor"
    desc = _grab(r'<meta name="description" content="([^"]*)"', text) or ""
    canonical = _grab(r'<link rel="canonical" href="([^"]*)"', text)
    own = {k: _grab(rf'<meta property="{k}" content="([^"]*)"', text) for k in ("og:title", "og:description", "og:type")}
    og_title, og_desc, og_type = own["og:title"] or title_full, own["og:description"] or desc, own["og:type"] or "website"
    published = _grab(r'<meta property="article:published_time" content="([^"]*)"', text)

    e = lambda s: html.escape(s, quote=True)
    tags = []
    if canonical:
        tags.append(f'<meta property="og:url" content="{e(canonical)}">')
    tags += ['<meta property="og:site_name" content="Thriftor">', '<meta property="og:locale" content="en_US">']
    for key, value in (("og:type", og_type), ("og:title", og_title), ("og:description", og_desc)):
        if not own.get(key):
            tags.append(f'<meta property="{key}" content="{e(value)}">')
    tags += [f'<meta property="og:image" content="{CARD}">', '<meta property="og:image:width" content="1200">',
             '<meta property="og:image:height" content="630">', f'<meta property="og:image:alt" content="{e(CARD_ALT)}">']
    tags += ['<meta name="twitter:card" content="summary_large_image">', f'<meta name="twitter:title" content="{e(og_title)}">',
             f'<meta name="twitter:description" content="{e(og_desc)}">', f'<meta name="twitter:image" content="{CARD}">',
             f'<meta name="twitter:image:alt" content="{e(CARD_ALT)}">']
    head = ["<!-- site:head (written by tools/build_site.py; edit the page, not this block) -->",
            '<link rel="preload" href="/fonts/geist-latin-wght.woff2" as="font" type="font/woff2" crossorigin>',
            f"<style>{FONT_FACE}</style>", *tags]
    ld = structured_data(rel, og_title, og_desc, canonical or url_of(rel), published, text)
    if ld:
        head.append(ld)
    head.append("<!-- /site:head -->\n")
    text = text.replace("</head>", "\n".join(head) + "</head>", 1)

    # The policy goes right after the charset, so it covers everything that follows it.
    rules = policy(text).replace("&", "&amp;").replace('"', "&quot;")  # quotes in a policy are part of it: only the attribute needs care
    csp = f'<!-- site:csp -->\n<meta http-equiv="Content-Security-Policy" content="{rules}">\n<!-- /site:csp -->\n'
    return re.sub(r'(<meta charset="utf-8">\n)', lambda m: m.group(1) + csp, text, count=1)


def sitemap(found: List[str]) -> str:
    rows = []
    for rel in found:
        if rel in NOT_IN_SITEMAP:
            continue
        rows.append(f"  <url><loc>{html.escape(url_of(rel))}</loc></url>")
    # The home page first, then the rest in address order.
    rows.sort(key=lambda r: (not r.startswith(f"  <url><loc>{SITE}/</loc>"), r))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(rows) + "\n</urlset>\n")


def _read(path: str) -> str:
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def _write(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="change nothing; exit 1 if a page or sitemap.xml is out of date")
    args = ap.parse_args(argv)
    found = pages()
    stale = []
    for rel in found:
        path = os.path.join(ROOT, rel)
        old = _read(path)
        new = finalize(rel, old)
        if new != old.replace("\r\n", "\n") or "\r\n" in old:
            stale.append(rel)
            if not args.check:
                _write(path, new)
    smap_path = os.path.join(ROOT, "sitemap.xml")
    smap = sitemap(found)
    if not os.path.exists(smap_path) or _read(smap_path).replace("\r\n", "\n") != smap:
        stale.append("sitemap.xml")
        if not args.check:
            _write(smap_path, smap)
    if args.check:
        for rel in stale:
            print(f"out of date: {rel}", file=sys.stderr)
        if stale:
            print("run: python tools/build_site.py", file=sys.stderr)
        return 1 if stale else 0
    print(f"{len(found)} pages finished, {len(stale)} changed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
