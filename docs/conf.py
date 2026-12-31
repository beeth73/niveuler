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
html_title = f"niveuler {release} documentation"
html_short_title = "niveuler"
html_static_path: list[str] = []
html_extra_path = ["_extra"]                # CNAME: the custom domain of the published site
html_theme_options = {
    "source_repository": "https://github.com/beeth73/niveuler/",
    "source_branch": "main",
    "source_directory": "docs/",
    "light_css_variables": {"color-brand-primary": "#9a5b00", "color-brand-content": "#9a5b00"},
    "dark_css_variables": {"color-brand-primary": "#f0a830", "color-brand-content": "#f0a830"},
}
html_copy_source = False
html_show_sourcelink = False
