#!/usr/bin/env python3
"""Regenerate project/frontend/sitemap.xml from the actual pages present
(audit #69): the file was hand-maintained and had drifted -- missing
roadmap.html, including embed.html (meant to be framed elsewhere, not a
search-landing page), and stuck on a July 2026 lastmod. Run this in CI
before each deploy so it can't go stale the same way again.

Usage: python tools/generate_sitemap.py
"""
from __future__ import annotations

import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "project" / "frontend"
BASE_URL = "https://antd-cr7.github.io/nigerian-dashboard"

# embed.html is meant to be framed on other sites, not landed on via search.
EXCLUDE = {"embed.html"}

# Pages worth ranking above the 0.6 default; everything else gets 0.6.
PRIORITY = {
    "index.html": 1.0,
    "analytics.html": 0.9,
    "api_docs.html": 0.9,
    "data_sources.html": 0.8,
    "whatsnew.html": 0.8,
    "about.html": 0.7,
}


def main() -> None:
    pages = sorted(p.name for p in FRONTEND.glob("*.html") if p.name not in EXCLUDE)
    today = datetime.date.today().isoformat()
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    # index.html maps to the bare site root, not /index.html.
    ordered = sorted(pages, key=lambda name: -PRIORITY.get(name, 0.6))
    for name in ordered:
        loc = BASE_URL + "/" if name == "index.html" else f"{BASE_URL}/{name}"
        priority = PRIORITY.get(name, 0.6)
        lines.append(f'  <url><loc>{loc}</loc><lastmod>{today}</lastmod><priority>{priority}</priority></url>')
    lines.append("</urlset>")
    (FRONTEND / "sitemap.xml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote sitemap.xml with {len(pages)} pages (lastmod {today}).")


if __name__ == "__main__":
    main()
