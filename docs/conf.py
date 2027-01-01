# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Sphinx configuration for niveuler's documentation, laid out as Python's own is: a tutorial, the library
reference, how-to guides, setup and usage, a glossary, what's new, and an index. Build with

    python -m sphinx -W -b html docs docs/_build/html
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import niveuler  # noqa: E402

project = "niveuler"
author = "the niveuler authors"
copyright = "2026, the niveuler authors (MPL-2.0)"
release = niveuler.__version__
version = ".".join(release.split(".")[:2])

extensions = [
    "myst_parser",
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.napoleon",                   # the agent tools' "Args:" sections
    "sphinx.ext.viewcode",
      "sphinx_copybutton",
    "sphinxcontrib.mermaid",
]
source_suffix = {".rst": "restructuredtext", ".md": "markdown"}
root_doc = "index"
exclude_patterns = ["_build", "_extra", "notebooks", "gallery/*.md", "js", "**/.ipynb_checkpoints"]
suppress_warnings = ["myst.header"]           # the project records start at ## under a page title
myst_enable_extensions = ["colon_fence", "deflist", "fieldlist"]
myst_fence_as_directive = ["mermaid"]          # HOW_IT_WORKS draws its diagrams in Mermaid
myst_heading_anchors = 3
default_role = "code"                       # `name` in a docstring is code, as the docstrings mean it
nitpicky = False

autodoc_default_options = {"members": True,
                           "member-order": "bysource"}
autodoc_typehints = "description"
autodoc_typehints_format = "short"
autodoc_preserve_defaults = True
autodoc_mock_imports = ["cv2", "rawpy", "opentimelineio", "tqdm"]
autosummary_generate = False
napoleon_google_docstring = True
napoleon_numpy_docstring = False


copybutton_prompt_text = r">>> |\.\.\. |\$ "
copybutton_prompt_is_regexp = True

html_theme = "furo"
html_title = "niveuler: films from your photos, clips and music in Python"       # what search results show
html_short_title = "niveuler"
html_static_path: list[str] = []
html_extra_path = ["_extra"]                # CNAME (the custom domain), llms.txt and Google's site check, at the root
html_theme_options = {
    "source_repository": "https://github.com/beeth73/niveuler/",
    "source_branch": "main",
    "source_directory": "docs/",
    "light_css_variables": {"color-brand-primary": "#9a5b00", "color-brand-content": "#9a5b00"},
    "dark_css_variables": {"color-brand-primary": "#f0a830", "color-brand-content": "#f0a830"},
}
html_copy_source = False
html_show_sourcelink = False

# Search engines and link previews. The site's address is read from the CNAME file, so the domain is written in one
# place only; each page gets a canonical link (from html_baseurl), a description taken from its first paragraph,
# Open Graph and Twitter card tags, and the build writes sitemap.xml and robots.txt. No extension is needed.
_cname = Path(__file__).with_name("_extra") / "CNAME"
html_baseurl = f"https://{_cname.read_text().strip()}/" if _cname.exists() else ""
SITE_DESCRIPTION = ("niveuler is a Python library that edits your own photos, clips and music into a finished film: "
                    "a media table, timelines cut on the beat, titles in any script, measured sound and a critic, "
                    "safe for AI agents to drive.")
SOCIAL_IMAGE = "https://raw.githubusercontent.com/beeth73/niveuler/main/docs/overview.png"


def _description(doctree) -> str:
    """The page's first paragraph, cut at a word to at most 160 characters; the site's own line if it has none."""
    from docutils import nodes

    if doctree is not None:
        for para in doctree.findall(nodes.paragraph):
            text = " ".join(para.astext().split())
            if len(text) >= 40:
                return text if len(text) <= 160 else text[:157].rsplit(" ", 1)[0] + "..."
    return SITE_DESCRIPTION


def _page_tags(app, pagename, templatename, context, doctree):
    import html
    import re

    if not app.config.html_baseurl:
        return
    title = html.unescape(re.sub(r"<[^>]+>", "", context.get("title") or "niveuler"))
    url = app.config.html_baseurl + app.builder.get_target_uri(pagename)     # the same address as the canonical link
    tags = {"description": _description(doctree)}
    props = {"og:type": "website", "og:site_name": "niveuler",
             "og:title": title if pagename == "index" else f"{title} | niveuler", "og:url": url,
             "og:description": tags["description"], "og:image": SOCIAL_IMAGE}
    tags |= {"twitter:card": "summary_large_image"}
    lines = [f'<meta name="{k}" content="{html.escape(v)}">' for k, v in tags.items()]
    lines += [f'<meta property="{k}" content="{html.escape(v)}">' for k, v in props.items()]
    context["metatags"] = context.get("metatags", "") + "\n".join(lines) + "\n"


def _sitemap(app, exception):
    from xml.sax.saxutils import escape

    if exception is not None or app.builder.format != "html" or not app.config.html_baseurl:
        return
    base, out = app.config.html_baseurl, Path(app.outdir)
    pages = sorted(app.env.found_docs - {"genindex", "search"})
    urls = [base + app.builder.get_target_uri(d) for d in pages]
    (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                                     '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                     + "".join(f"  <url><loc>{escape(u)}</loc></url>\n" for u in urls)
                                     + "</urlset>\n", encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}sitemap.xml\n", encoding="utf-8")


def setup(app):
    app.connect("html-page-context", _page_tags)
    app.connect("build-finished", _sitemap)
    return {"parallel_read_safe": True}
