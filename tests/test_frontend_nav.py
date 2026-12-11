# NPEDATA - frontend navbar consistency check.
#
# The navbar is hand-duplicated inline across every page in
# project/frontend/ (no shared partial/template, since the site is plain
# static HTML with no build step). That already drifted once, silently:
# 7 pages were missing the "API Docs" nav-cta button, and whatsnew.html's
# link list was missing the Roadmap link entirely -- both found only by a
# manual audit, not by any test. This guards against the same drift
# recurring undetected.

import re
from pathlib import Path

import pytest

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "project" / "frontend"

# embed.html is a deliberately nav-less embeddable widget (see its own
# markup: no <nav class="navbar"> at all), so it's excluded rather than
# expected to match the full-site nav shape.
EXCLUDED_PAGES = {"embed.html"}

_NAV_RE = re.compile(r'<nav class="navbar"[^>]*>(.*?)</nav>', re.DOTALL)
_LINK_RE = re.compile(r'href="([a-zA-Z_][a-zA-Z0-9_]*\.html)(?:[?#][^"]*)?"')


def _nav_pages():
    pages = sorted(
        p for p in FRONTEND_DIR.glob("*.html") if p.name not in EXCLUDED_PAGES
    )
    assert pages, f"no HTML pages found under {FRONTEND_DIR}"
    return pages


def _extract_nav(html: str) -> str:
    match = _NAV_RE.search(html)
    assert match, "no <nav class=\"navbar\"> block found"
    return match.group(1)


def test_every_page_has_a_navbar():
    for page in _nav_pages():
        html = page.read_text(encoding="utf-8")
        assert '<nav class="navbar"' in html, f"{page.name} has no navbar"


def test_navbar_link_set_matches_across_all_pages():
    """Every page's nav should link to the same set of other pages. A
    page missing one (like whatsnew.html missing roadmap.html) is either
    a genuine drift bug or a page that was never added to the shared
    link set -- either way, it needs a human decision, not a silent gap."""
    link_sets = {}
    for page in _nav_pages():
        html = page.read_text(encoding="utf-8")
        nav = _extract_nav(html)
        link_sets[page.name] = frozenset(_LINK_RE.findall(nav))

    reference_name, reference_links = next(iter(link_sets.items()))
    mismatches = {
        name: links
        for name, links in link_sets.items()
        if links != reference_links
    }
    if mismatches:
        details = "\n".join(
            f"  {name}: missing {sorted(reference_links - links)}, "
            f"extra {sorted(links - reference_links)}"
            for name, links in mismatches.items()
        )
        pytest.fail(
            f"navbar link set differs from {reference_name}:\n{details}"
        )


def test_every_page_has_exactly_one_nav_cta():
    """Every page should have exactly one "API Docs" nav-cta button. 7
    pages silently lost theirs (see this file's module docstring) before
    this was a test at all."""
    missing, duplicated = [], []
    for page in _nav_pages():
        html = page.read_text(encoding="utf-8")
        nav = _extract_nav(html)
        count = nav.count("nav-cta")
        if count == 0:
            missing.append(page.name)
        elif count > 1:
            duplicated.append(page.name)
    assert not missing, f"pages missing nav-cta: {missing}"
    assert not duplicated, f"pages with duplicated nav-cta: {duplicated}"
