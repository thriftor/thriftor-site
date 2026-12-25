"""Draw the share card (social/thriftor-card.png, 1200 x 630) that link previews show.

    python tools/make_card.py

It writes a throwaway HTML page with the site's own font and brand mark, and has
Microsoft Edge (or Chrome) take the picture, so the card matches the site.
Needs Edge or Chrome installed. Run it only when the headline or the brand changes;
the PNG is committed.
"""
from __future__ import annotations

import base64
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEADLINE = "Pay less for every agent step."
SUB = "Prove it to finance."
LINE = "thriftor.ai"
BROWSERS = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe", "msedge", "google-chrome", "chromium"]

MARK = ('<svg viewBox="0 0 64 64" fill="none"><path d="M32 29c0 11 16 9 16 22" stroke="#12B886" stroke-width="8" '
        'stroke-linecap="round"/><path d="M14 15H50" stroke="#FFFFFF" stroke-width="8" stroke-linecap="round"/>'
        '<path d="M32 15V51" stroke="#FFFFFF" stroke-width="8" stroke-linecap="round"/></svg>')


def font_data(name: str) -> str:
    with open(os.path.join(ROOT, "fonts", name), "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


def page() -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
@font-face{{font-family:"Geist";font-weight:100 900;src:url(data:font/woff2;base64,{font_data("geist-latin-wght.woff2")}) format("woff2")}}
@font-face{{font-family:"Geist Mono";font-weight:100 900;src:url(data:font/woff2;base64,{font_data("geist-mono-latin-wght.woff2")}) format("woff2")}}
*{{box-sizing:border-box;margin:0}}
body{{width:1200px;height:630px;background:#070B16;color:#E8EDF7;font-family:"Geist",system-ui,sans-serif;position:relative;overflow:hidden}}
.glow{{position:absolute;inset:0;background:radial-gradient(55% 80% at 0% 0%,rgba(18,184,134,.34),transparent 70%),radial-gradient(40% 60% at 100% 100%,rgba(56,189,248,.16),transparent 70%)}}
.wrap{{position:absolute;inset:0;padding:72px 84px;display:flex;flex-direction:column;justify-content:space-between}}
.brand{{display:flex;align-items:center;gap:14px;font-weight:600;font-size:44px;letter-spacing:-.05em;color:#fff}}
.brand svg{{width:56px;height:56px}}
h1{{font-size:78px;line-height:1.06;letter-spacing:-.045em;font-weight:650;color:#fff;max-width:1040px;white-space:nowrap}}
h1 span{{display:block;background:linear-gradient(90deg,#12B886,#38BDF8);-webkit-background-clip:text;background-clip:text;color:transparent}}
.foot{{font-family:"Geist Mono",monospace;font-size:26px;letter-spacing:.04em;color:#94A0B8}}
</style></head><body><div class="glow"></div><div class="wrap">
<div class="brand">{MARK}thriftor</div>
<h1>{HEADLINE}<span>{SUB}</span></h1>
<div class="foot">{LINE}</div></div></body></html>"""


def find_browser() -> str:
    for b in BROWSERS:
        if os.path.isabs(b) and os.path.exists(b):
            return b
        found = shutil.which(b)
        if found:
            return found
    raise SystemExit("Edge or Chrome is needed to draw the card.")


def main() -> int:
    out_dir = os.path.join(ROOT, "social")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "thriftor-card.png")
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "card.html")
        with open(src, "w", encoding="utf-8") as f:
            f.write(page())
        # A profile of its own, so this doesn't hand the job to a browser that is already open.
        run = subprocess.run([find_browser(), "--headless", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                              f"--user-data-dir={os.path.join(tmp, 'profile')}", "--window-size=1200,630",
                              f"--screenshot={out}", "file:///" + src.replace(os.sep, "/")],
                             timeout=120, capture_output=True, text=True)
        # The browser hands the job to a child process and may exit first: wait for the picture.
        for _ in range(60):
            if os.path.exists(out) and os.path.getsize(out) > 0:
                time.sleep(0.5)
                break
            time.sleep(0.5)
    if not os.path.exists(out):
        raise SystemExit(f"The browser drew nothing (exit {run.returncode}): {run.stderr[-400:]}")
    print(f"Wrote {out} ({os.path.getsize(out) // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
