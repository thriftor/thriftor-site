"""Build thriftor.ai/docs/ from the Markdown in the open-source repo.

The repo's docs/ folder is the one source of truth; this turns it into
pages styled like the rest of the site. Run it after changing the docs:

    python tools/build_docs.py ../thriftor/docs

Needs the `markdown` package (pip install markdown). Pages that aren't
published here (for example a method note still under review) are simply
not linked: rows that point to them are dropped, other links become text.
"""

from __future__ import annotations

import html
import os
import re
import sys

import markdown

# (source file, URL slug, title in the sidebar). Order = sidebar order.
PAGES = [
    ("README.md", "", "Overview"),
    ("quickstart.md", "quickstart", "Quickstart"),
    ("frameworks.md", "frameworks", "Framework guides"),
    ("gateway.md", "gateway", "The gateway"),
    ("trial.md", "trial", "Watch-only trial"),
    ("data-and-security.md", "data-and-security", "Data and security"),
    ("troubleshooting.md", "troubleshooting", "Troubleshooting"),
    ("OPEN_SAVINGS_METHOD.md", "open-savings-method", "The Open Savings Method"),
]
SLUGS = {src: slug for src, slug, _ in PAGES}
SITE = "https://thriftor.ai"

LOGO = ('<svg viewBox="0 0 64 64" fill="none" aria-hidden="true"><path d="M32 29c0 11 16 9 16 22" '
        'stroke="#12B886" stroke-width="8" stroke-linecap="round"/><path d="M14 15H50" stroke="#FFFFFF" '
        'stroke-width="8" stroke-linecap="round"/><path d="M32 15V51" stroke="#FFFFFF" stroke-width="8" '
        'stroke-linecap="round"/></svg>')

CSS = """
:root {
  --night: #070B16; --night-line: rgba(255,255,255,.09); --night-fg: #E8EDF7; --night-dim: #94A0B8;
  --bg: #FFFFFF; --bg-soft: #F5F7FB; --ink: #0A1022; --ink-2: #4B5670; --line: #E3E8F1;
  --green: #12B886; --green-strong: #0B9A6F; --cyan: #38BDF8;
  --sans: "Geist", "Inter", system-ui, -apple-system, "Segoe UI", sans-serif;
  --mono: "Geist Mono", ui-monospace, "SFMono-Regular", Consolas, monospace;
  color-scheme: light;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
@media (prefers-reduced-motion: reduce) { html { scroll-behavior: auto; } }
body { margin: 0; background: var(--bg); color: var(--ink); font-family: var(--sans); font-size: 1rem; line-height: 1.65; -webkit-font-smoothing: antialiased; }
a { color: inherit; }
:focus-visible { outline: 2px solid var(--green); outline-offset: 3px; border-radius: 6px; }
.wrap { max-width: 1200px; margin: 0 auto; padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
.btn { display: inline-flex; align-items: center; justify-content: center; font: 600 .9rem/1 var(--sans); text-decoration: none; padding: 10px 16px; border-radius: 10px; }
.btn-primary { background: var(--green); color: #04130D; }
.btn-primary:hover { background: #1FCB97; }

.site-header { position: sticky; top: 0; z-index: 20; background: rgba(7,11,22,.88); backdrop-filter: saturate(160%) blur(14px); -webkit-backdrop-filter: saturate(160%) blur(14px); border-bottom: 1px solid var(--night-line); color: var(--night-fg); }
.site-header .wrap { display: flex; align-items: center; gap: 28px; height: 64px; }
.brand { display: inline-flex; align-items: center; gap: 8px; text-decoration: none; font-weight: 600; font-size: 1.35rem; letter-spacing: -0.05em; line-height: 1; color: #fff; }
.brand svg { width: 30px; height: 30px; flex: none; }
.nav { display: flex; gap: 26px; margin-left: 12px; }
.nav a { text-decoration: none; color: var(--night-dim); font-size: .93rem; font-weight: 500; }
.nav a:hover, .nav a[aria-current] { color: #fff; }
.header-cta { margin-left: auto; }
@media (max-width: 880px) { .nav { display: none; } }

.d-hero { background: var(--night); color: var(--night-fg); border-bottom: 1px solid var(--night-line); position: relative; overflow: hidden; isolation: isolate; }
.d-hero::before { content: ""; position: absolute; inset: 0; z-index: -1; background: radial-gradient(50% 90% at 0% 0%, rgba(18,184,134,.22), transparent 70%); }
.d-hero .wrap { padding-block: 26px 24px; display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 14px; }
.d-hero .label { font-family: var(--mono); font-size: .75rem; letter-spacing: .06em; text-transform: uppercase; color: #5EEAB8; }
.d-hero .sub { color: var(--night-dim); font-size: .92rem; }

.layout { display: grid; grid-template-columns: 230px minmax(0, 1fr); gap: 56px; padding-block: 40px 88px; }
.side { position: sticky; top: 88px; align-self: start; font-size: .92rem; }
.side ol { list-style: none; margin: 0; padding: 0; }
.side > ol > li + li { margin-top: 2px; }
.side a { display: block; padding: 7px 12px; border-radius: 8px; text-decoration: none; color: var(--ink-2); line-height: 1.35; }
.side a:hover { color: var(--ink); background: var(--bg-soft); }
.side a[aria-current] { color: var(--ink); background: var(--bg-soft); font-weight: 600; }
.side .here { margin: 4px 0 8px 12px; border-left: 1px solid var(--line); }
.side .here a { padding: 4px 0 4px 12px; border-radius: 0; font-size: .85rem; }
.side .here a:hover { background: none; }
.side-foot { margin-top: 22px; padding: 14px 12px 0; border-top: 1px solid var(--line); font-size: .85rem; color: var(--ink-2); }
.side-foot a { display: inline; padding: 0; color: var(--green-strong); }
.side-foot a:hover { background: none; }
.mobile-nav { display: none; }
@media (max-width: 920px) {
  .layout { grid-template-columns: minmax(0, 1fr); gap: 0; padding-block: 20px 64px; }
  .side { display: none; }
  .mobile-nav { display: block; margin-bottom: 18px; }
  .mobile-nav select { width: 100%; font: inherit; padding: 10px 12px; border-radius: 10px; border: 1px solid var(--line); background: var(--bg); color: var(--ink); }
}

article { max-width: 760px; min-width: 0; }
article > * + * { margin-top: 1.1em; }
article h1 { margin: 0; font-size: clamp(1.9rem, 1.4rem + 2vw, 2.6rem); letter-spacing: -0.035em; line-height: 1.12; font-weight: 650; text-wrap: balance; }
article h2 { margin-top: 2.2em; font-size: clamp(1.35rem, 1.15rem + .8vw, 1.7rem); letter-spacing: -0.03em; line-height: 1.2; font-weight: 650; scroll-margin-top: 88px; }
article h3 { margin-top: 1.8em; font-size: 1.15rem; letter-spacing: -0.02em; font-weight: 650; scroll-margin-top: 88px; }
article h2 + *, article h3 + * { margin-top: .7em; }
article h1 + p { font-size: 1.15rem; color: #2A334A; }
article p, article li { color: #2A334A; }
article ul, article ol { padding-left: 1.3em; }
article li + li { margin-top: .4em; }
article li::marker { color: var(--green-strong); }
article a { color: var(--green-strong); text-decoration-thickness: 1px; text-underline-offset: 3px; }
article strong { color: var(--ink); font-weight: 600; }
article code { font-family: var(--mono); font-size: .86em; background: var(--bg-soft); border: 1px solid var(--line); border-radius: 6px; padding: .08em .38em; overflow-wrap: anywhere; }
.code { border-radius: 14px; background: var(--night); color: #D6DEEE; border: 1px solid #1B2440; overflow: hidden; }
.code-top { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 8px 10px 8px 16px; border-bottom: 1px solid var(--night-line); font-family: var(--mono); font-size: .74rem; color: var(--night-dim); }
.code-top button { font: 500 .74rem var(--mono); color: var(--night-dim); background: rgba(255,255,255,.06); border: 1px solid rgba(255,255,255,.12); border-radius: 7px; padding: 5px 10px; cursor: pointer; }
.code-top button:hover { color: #fff; }
.code pre { margin: 0; padding: 16px 18px 18px; overflow-x: auto; font-family: var(--mono); font-size: .84rem; line-height: 1.7; }
.code pre code { background: none; border: 0; padding: 0; font-size: inherit; color: inherit; overflow-wrap: normal; }
.table { overflow-x: auto; border: 1px solid var(--line); border-radius: 12px; }
table { border-collapse: collapse; width: 100%; font-size: .93rem; }
th, td { text-align: left; vertical-align: top; padding: 10px 14px; border-bottom: 1px solid var(--line); }
th { background: var(--bg-soft); font-weight: 600; color: var(--ink); white-space: nowrap; }
tr:last-child td { border-bottom: 0; }
td code { white-space: nowrap; }
.check { list-style: none; padding-left: 0; }
.check li { position: relative; padding-left: 30px; }
.check li::before { content: ""; position: absolute; left: 0; top: .3em; width: 16px; height: 16px; border: 1.5px solid var(--green-strong); border-radius: 4px; }
.pager { margin-top: 3em; padding-top: 22px; border-top: 1px solid var(--line); display: flex; justify-content: space-between; gap: 16px; }
.pager a { display: block; max-width: 48%; padding: 14px 16px; border: 1px solid var(--line); border-radius: 12px; text-decoration: none; color: var(--ink); }
.pager a:hover { border-color: #CFD8E6; }
.pager span { display: block; font-family: var(--mono); font-size: .72rem; letter-spacing: .05em; text-transform: uppercase; color: var(--ink-2); }
.pager .next { margin-left: auto; text-align: right; }
.help { margin-top: 2.4em; padding: 20px 22px; border-radius: 14px; background: var(--bg-soft); border: 1px solid var(--line); font-size: .95rem; color: var(--ink-2); }
.help a { color: var(--green-strong); }

footer { background: var(--night); color: var(--night-dim); }
footer .wrap { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 14px 24px; padding-block: 34px 40px; font-size: .9rem; }
footer .brand { font-size: 1rem; }
footer .brand svg { width: 22px; height: 22px; }
footer nav { display: flex; flex-wrap: wrap; gap: 20px; }
footer a { text-decoration: none; }
footer nav a:hover { color: #fff; }
"""

SCRIPT = """
(function () {
  document.querySelectorAll(".code-top button").forEach(function (b) {
    b.addEventListener("click", function () {
      var text = b.closest(".code").querySelector("pre").innerText;
      try { navigator.clipboard.writeText(text); b.textContent = "Copied"; setTimeout(function () { b.textContent = "Copy"; }, 1500); } catch (e) {}
    });
  });
  var s = document.getElementById("doc-jump");
  if (s) s.addEventListener("change", function () { location.href = s.value; });
})();
"""


def _href(root: str, slug: str) -> str:
    return f"{root}docs/{slug + '/' if slug else ''}"


def _rewrite_links(md_text: str, root: str, external_base: str) -> str:
    """Point .md links at the published pages; unpublished ones lose the link."""
    def table_row_ok(line: str) -> bool:
        for target in re.findall(r"\]\(([^)#]+\.md)(?:#[^)]*)?\)", line):
            if target not in SLUGS:
                return False
        return True

    lines = [ln for ln in md_text.splitlines() if not (ln.startswith("|") and not table_row_ok(ln))]
    text = "\n".join(lines)

    def repl(m: "re.Match[str]") -> str:
        label, target, anchor = m.group(1), m.group(2), m.group(3) or ""
        if target in SLUGS:
            return f"[{label}]({_href(root, SLUGS[target])}{anchor})"
        return label  # not published on the site

    return re.sub(r"\[([^\]]+)\]\(([^)#\s]+\.md)(#[^)]*)?\)", repl, text)


def _checklists(md_text: str) -> str:
    out, in_list = [], False
    for line in md_text.splitlines():
        if line.startswith("- [ ] "):
            if not in_list:
                out.append('<ul class="check">')
                in_list = True
            item = markdown.markdown(line[6:]).removeprefix("<p>").removesuffix("</p>")
            out.append(f"<li>{item}</li>")
            continue
        if in_list:
            out.append("</ul>")
            in_list = False
        out.append(line)
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def _dress(body: str) -> str:
    """Code blocks get a header with a copy button; tables get a scroll box."""
    def code(m: "re.Match[str]") -> str:
        lang = m.group(1) or ""
        label = {"python": "Python", "bash": "Shell", "json": "JSON", "text": "Text",
                 "powershell": "PowerShell"}.get(lang, lang.capitalize() or "Code")
        return (f'<div class="code"><div class="code-top"><span>{label}</span>'
                f'<button type="button">Copy</button></div><pre>{m.group(2)}</pre></div>')

    body = re.sub(r'<pre><code(?: class="language-(\w+)")?>(.*?)</code></pre>',
                  lambda m: code(m), body, flags=re.S)
    body = body.replace("<table>", '<div class="table"><table>').replace("</table>", "</table></div>")
    return body


def build(src_dir: str, out_dir: str) -> list:
    written = []
    for i, (src, slug, nav_title) in enumerate(PAGES):
        depth = 2 if slug else 1  # /docs/ or /docs/<slug>/
        root = "../" * depth
        raw = open(os.path.join(src_dir, src), encoding="utf-8").read()
        text = _checklists(_rewrite_links(raw, root, ""))
        md = markdown.Markdown(extensions=["tables", "fenced_code", "toc", "sane_lists"],
                               extension_configs={"toc": {"toc_depth": "2-2"}})
        body = _dress(md.convert(text))
        title = re.search(r"^# (.+)$", raw, re.M).group(1).strip()
        intro = re.search(r"^# .+\n\n(.+?)\n", raw, re.M)
        desc = re.sub(r"[*`\[\]]|\(([^)]*)\)", "", intro.group(1)).strip() if intro else title
        desc = (desc[:155] + "…") if len(desc) > 156 else desc
        here = "".join(f'<li><a href="#{t["id"]}">{html.escape(t["name"])}</a></li>' for t in md.toc_tokens
                       for t in ([t] + t.get("children", [])) if t["level"] == 2)

        side, options = [], []
        for s_src, s_slug, s_title in PAGES:
            href = _href(root, s_slug)
            cur = ' aria-current="page"' if s_slug == slug else ""
            side.append(f'<li><a href="{href}"{cur}>{s_title}</a>'
                        + (f'<ol class="here">{here}</ol>' if s_slug == slug and here else "") + "</li>")
            options.append(f'<option value="{href}"{" selected" if s_slug == slug else ""}>{s_title}</option>')

        prev_p = PAGES[i - 1] if i > 0 else None
        next_p = PAGES[i + 1] if i + 1 < len(PAGES) else None
        pager = '<nav class="pager" aria-label="Previous and next">'
        if prev_p:
            pager += f'<a href="{_href(root, prev_p[1])}"><span>Previous</span>{prev_p[2]}</a>'
        if next_p:
            pager += f'<a class="next" href="{_href(root, next_p[1])}"><span>Next</span>{next_p[2]}</a>'
        pager += "</nav>"

        url = f"{SITE}/docs/{slug + '/' if slug else ''}"
        page_title = "Thriftor documentation" if not slug else f"{title} · Thriftor docs"
        doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#070B16">
<title>{html.escape(page_title)}</title>
<meta name="description" content="{html.escape(desc)}">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:type" content="article">
<meta property="og:image" content="{SITE}/brand/thriftor-icon-512.png">
<link rel="canonical" href="{url}">
<link rel="icon" href="{root}favicon.svg" type="image/svg+xml">
<link rel="icon" href="{root}favicon-32.png" type="image/png" sizes="32x32">
<link rel="apple-touch-icon" href="{root}apple-touch-icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600;700&family=Geist+Mono:wght@400;500&display=swap">
<style>{CSS}</style>
</head>
<body>
<!-- Built by tools/build_docs.py from the thriftor repo's docs/ folder. Edit the Markdown there, not this file. -->
<header class="site-header">
  <div class="wrap">
    <a class="brand" href="{root}" aria-label="Thriftor home">{LOGO}thriftor</a>
    <nav class="nav" aria-label="Main">
      <a href="{root}#outcomes">Product</a>
      <a href="{root}#trial">How it works</a>
      <a href="{root}#pricing">Pricing</a>
      <a href="{root}#security">Security</a>
      <a href="{root}docs/" aria-current="page">Docs</a>
      <a href="{root}blog/">Blog</a>
      <a href="{root}#team">Company</a>
    </nav>
    <a class="btn btn-primary header-cta" href="{root}#contact">Talk to us</a>
  </div>
</header>
<div class="d-hero"><div class="wrap"><span class="label">Documentation</span><span class="sub">For the engineers setting Thriftor up · open-source core</span></div></div>
<main class="wrap layout">
  <aside class="side" aria-label="Documentation">
    <ol>{"".join(side)}</ol>
    <div class="side-foot">Stuck? <a href="mailto:sayed@thriftor.ai">Email us</a>.</div>
  </aside>
  <article>
    <div class="mobile-nav"><label class="sr-only" for="doc-jump" style="position:absolute;left:-9999px">Go to page</label><select id="doc-jump">{"".join(options)}</select></div>
{body}
    <div class="help">Something here wrong, unclear or missing? <a href="mailto:sayed@thriftor.ai?subject=Docs:%20{html.escape(nav_title)}">Tell us</a>, and we'll fix the page.</div>
    {pager}
  </article>
</main>
<footer>
  <div class="wrap">
    <a class="brand" href="{root}">{LOGO}thriftor</a>
    <span>© <span id="year">2026</span> Thriftor, Inc. · Seattle area</span>
    <nav aria-label="Footer">
      <a href="{root}#trial">How it works</a>
      <a href="{root}#pricing">Pricing</a>
      <a href="{root}docs/">Docs</a>
      <a href="{root}blog/">Blog</a>
      <a href="{root}privacy.html">Privacy</a>
      <a href="mailto:sayed@thriftor.ai">Contact</a>
    </nav>
  </div>
</footer>
<script>{SCRIPT}
(function () {{ var y = document.getElementById("year"); if (y) y.textContent = String(new Date().getFullYear()); }})();
</script>
</body>
</html>
"""
        folder = os.path.join(out_dir, slug) if slug else out_dir
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "index.html")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(doc)
        written.append(path)
    return written


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "..", "..", "thriftor", "docs")
    for p in build(src, os.path.join(here, "..", "docs")):
        print("wrote", os.path.relpath(p, os.path.join(here, "..")))
