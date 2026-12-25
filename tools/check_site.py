"""Check the whole site for the mistakes that are easy to make and hard to see.

    python tools/check_site.py

Exit 1 if any error is found; warnings are printed but don't fail. It reads the
files only (no network). What it checks, page by page:

- a title, a description, a canonical address that matches where the page lives, one h1;
- share-card tags, and that the share card is a 1200 x 630 PNG;
- a Content-Security-Policy that names the hash of every inline script;
- nothing loaded from another site (scripts, styles, fonts, images, frames), and
  no plain-http links;
- every image has alt text, every form field a label;
- every internal link and #anchor leads somewhere, and links that open a new tab say rel="noopener";
- sitemap.xml lists exactly the pages, robots.txt points at it, security.txt hasn't (nearly) expired.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import struct
import sys
from collections import Counter
from typing import Dict, List, Set, Tuple
from urllib.parse import unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_site as bs  # noqa: E402

ROOT = bs.ROOT
SITE = bs.SITE
errors: List[str] = []
warnings: List[str] = []


def err(page: str, msg: str) -> None:
    errors.append(f"{page}: {msg}")


def warn(page: str, msg: str) -> None:
    warnings.append(f"{page}: {msg}")


def read(rel: str) -> str:
    with open(os.path.join(ROOT, rel), encoding="utf-8", newline="") as f:
        return f.read().replace("\r\n", "\n")


def attr(tag: str, name: str) -> str:
    m = re.search(rf'\b{name}\s*=\s*"([^"]*)"', tag)
    return m.group(1) if m else ""


def ids_in(text: str) -> Set[str]:
    return set(re.findall(r'\b(?:id|name)="([^"]+)"', text))


def resolve(page: str, href: str) -> Tuple[str, str]:
    """(file path relative to the site root, fragment) for an internal link."""
    path, _, frag = href.partition("#")
    path = unquote(path.split("?", 1)[0])
    if path == "":
        return page, frag
    base = path.lstrip("/") if path.startswith("/") else os.path.normpath(os.path.join(os.path.dirname(page), path))
    base = base.replace("\\", "/")
    if base in ("", "."):
        return "index.html", frag
    full = os.path.join(ROOT, base)
    if os.path.isdir(full) or path.endswith("/"):
        return base.rstrip("/") + "/index.html" if base != "index.html" else base, frag
    return base, frag


def png_size(rel: str) -> Tuple[int, int]:
    with open(os.path.join(ROOT, rel), "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return 0, 0
    return struct.unpack(">II", head[16:24])


def check_page(rel: str, texts: Dict[str, str], ids: Dict[str, Set[str]]) -> None:
    t = texts[rel]
    body = re.sub(r"(?s)<(script|style|svg)\b.*?</\1>", "", t)

    # -- head
    if not re.search(r'<html lang="en">', t):
        err(rel, 'missing <html lang="en">')
    for needle, what in (('<meta charset="utf-8">', "charset"), ('name="viewport"', "viewport")):
        if needle not in t:
            err(rel, f"missing {what}")
    title = bs._grab(r"<title>(.*?)</title>", t) or ""
    desc = bs._grab(r'<meta name="description" content="([^"]*)"', t) or ""
    if not title or len(title) > 80:
        err(rel, f"title is empty or over 80 characters ({len(title)})")
    if not (40 <= len(desc) <= 175):
        warn(rel, f"description is {len(desc)} characters (aim for 40 to 175)")
    if len(re.findall(r"<h1\b", t)) != 1:
        err(rel, f"needs exactly one h1 (has {len(re.findall(r'<h1\b', t))})")
    is_404 = rel in bs.NOT_IN_SITEMAP
    canonical = bs._grab(r'<link rel="canonical" href="([^"]*)"', t)
    if not is_404 and canonical != bs.url_of(rel):
        err(rel, f"canonical is {canonical!r}, expected {bs.url_of(rel)!r}")
    if is_404 and 'content="noindex"' not in t:
        err(rel, "the 404 page must be noindex")

    # -- share cards
    if not is_404:
        for prop in ("og:title", "og:description", "og:url", "og:image", "og:type"):
            if f'<meta property="{prop}"' not in t:
                err(rel, f"missing {prop}")
        for name in ("twitter:card", "twitter:title", "twitter:image"):
            if f'<meta name="{name}"' not in t:
                err(rel, f"missing {name}")

    # -- security policy
    m = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)"', t)
    if not m:
        err(rel, "no Content-Security-Policy")
    else:
        csp = m.group(1)
        if csp != bs.policy(re.sub(r"<!-- site:csp -->.*?<!-- /site:csp -->\n?", "", t, flags=re.S)).replace("&", "&amp;").replace('"', "&quot;") \
                and csp != bs.policy(re.sub(r"<!-- site:csp -->.*?<!-- /site:csp -->\n?", "", t, flags=re.S)):
            err(rel, "the Content-Security-Policy doesn't match the page's scripts: run tools/build_site.py")
        if "unsafe-inline" in csp.split("script-src", 1)[-1].split(";", 1)[0]:
            err(rel, "script-src allows unsafe-inline")
    if re.search(r"\son(?:click|change|load|submit|error|input|focus|blur|keydown|keyup|mouse\w+)\s*=", t):
        err(rel, "inline event handler attributes are blocked by the policy: use addEventListener")

    # -- nothing from other sites
    for tag in re.findall(r"<(?:script|link|img|iframe|source|video|audio|object|embed)\b[^>]*>", t):
        for a in ("src", "href", "srcset", "data"):
            v = attr(tag, a)
            if re.match(r"(?:https?:)?//", v) and not (tag.startswith("<link") and attr(tag, "rel") in ("canonical", "alternate", "me")):
                err(rel, f"loads {v} from outside the site")
    for href in re.findall(r'<a\b[^>]*\bhref="(http://[^"]*)"', t):
        err(rel, f"insecure link {href}")

    # -- images and forms
    for tag in re.findall(r"<img\b[^>]*>", body):
        if 'alt="' not in tag:
            err(rel, f"image without alt text: {tag[:80]}")
        if not attr(tag, "width") and not attr(tag, "height") and "style=" not in tag:
            warn(rel, f"image without a size can shift the page as it loads: {tag[:80]}")
    for tag in re.findall(r"<(?:input|select|textarea)\b[^>]*>", body):
        if attr(tag, "type") in ("hidden", "submit", "button") or "aria-hidden" in tag:
            continue
        fid = attr(tag, "id")
        if not (fid and re.search(rf'<label\b[^>]*\bfor="{re.escape(fid)}"', body)) and "aria-label" not in tag:
            err(rel, f"form field without a label: {tag[:80]}")

    # -- headings don't skip a level
    levels = [int(x) for x in re.findall(r"<h([1-6])\b", body)]
    for a, b in zip(levels, levels[1:]):
        if b > a + 1:
            warn(rel, f"heading jumps from h{a} to h{b}")
            break

    # -- links
    for tag in re.findall(r"<a\b[^>]*>", body):
        href = attr(tag, "href")
        if attr(tag, "target") == "_blank" and "noopener" not in attr(tag, "rel"):
            err(rel, f'target="_blank" without rel="noopener": {href}')
        if not href or re.match(r"(?:https?:|mailto:|tel:)", href):
            continue
        target, frag = resolve(rel, href)
        if not os.path.exists(os.path.join(ROOT, target)):
            err(rel, f"broken link {href} (no file {target})")
        elif frag and target.endswith(".html") and frag not in ids.get(target, set()):
            err(rel, f"broken anchor {href} (no #{frag} in {target})")
    for tag in re.findall(r"<(?:link|img|script)\b[^>]*>", t):
        for a in ("href", "src"):
            v = attr(tag, a)
            if v and not re.match(r"(?:https?:|mailto:|data:|#)", v) and not tag.startswith("<a"):
                target, _ = resolve(rel, v)
                if not os.path.exists(os.path.join(ROOT, target)):
                    err(rel, f"missing file {v} (expected {target})")

    if re.search(r"TODO|FIXME|lorem ipsum|XXX", body, re.I):
        warn(rel, "contains placeholder text (TODO, FIXME, lorem ipsum or XXX)")


def check_site_files(found: List[str]) -> None:
    # sitemap
    if not os.path.exists(os.path.join(ROOT, "sitemap.xml")):
        err("sitemap.xml", "missing")
    else:
        listed = set(re.findall(r"<loc>([^<]+)</loc>", read("sitemap.xml")))
        want = {bs.url_of(r) for r in found if r not in bs.NOT_IN_SITEMAP}
        for u in sorted(want - listed):
            err("sitemap.xml", f"does not list {u}")
        for u in sorted(listed - want):
            err("sitemap.xml", f"lists {u}, which is not a page")
    # robots
    if not os.path.exists(os.path.join(ROOT, "robots.txt")):
        err("robots.txt", "missing")
    elif f"Sitemap: {SITE}/sitemap.xml" not in read("robots.txt"):
        err("robots.txt", "doesn't point at the sitemap")
    # share card
    if png_size("social/thriftor-card.png") != (1200, 630):
        err("social/thriftor-card.png", f"must be 1200 x 630, is {png_size('social/thriftor-card.png')}")
    # fonts
    for f in ("geist-latin-wght.woff2", "geist-mono-latin-wght.woff2", "LICENSE-Geist.txt"):
        if not os.path.exists(os.path.join(ROOT, "fonts", f)):
            err(f"fonts/{f}", "missing")
    # security.txt
    sec = read(".well-known/security.txt")
    m = re.search(r"^Expires:\s*(\S+)", sec, re.M)
    if not m:
        err("security.txt", "has no Expires line")
    else:
        when = dt.datetime.fromisoformat(m.group(1).replace("Z", "+00:00"))
        left = (when - dt.datetime.now(dt.timezone.utc)).days
        if left < 0:
            err("security.txt", f"expired {-left} days ago")
        elif left < 60:
            warn("security.txt", f"expires in {left} days: renew it")
    # CNAME
    if read("CNAME").strip() != "thriftor.ai":
        err("CNAME", "must contain thriftor.ai")


def main() -> int:
    found = bs.pages()
    texts = {p: read(p) for p in found}
    ids = {p: ids_in(t) for p, t in texts.items()}
    for rel in found:
        check_page(rel, texts, ids)
    for what, values in (("title", {p: bs._grab(r"<title>(.*?)</title>", t) for p, t in texts.items()}),
                         ("description", {p: bs._grab(r'<meta name="description" content="([^"]*)"', t) for p, t in texts.items()})):
        for value, n in Counter(values.values()).items():
            if value and n > 1:
                pages = ", ".join(sorted(p for p, v in values.items() if v == value))
                (errors if what == "title" else warnings).append(f"{pages}: share one {what}")
    check_site_files(found)
    for w in warnings:
        print("warning:", w)
    for e in errors:
        print("ERROR:  ", e)
    print(f"{len(found)} pages checked: {len(errors)} error(s), {len(warnings)} warning(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
