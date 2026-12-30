# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The documentation's examples run as written: every ```python block in the tutorial, the how-to guides and the first-hour page is
executed, page by page in one namespace, in an empty folder. Blocks meant only to be read (they need your own
media, a model or a program that may be missing) use MyST's ```{code-block} python instead and are skipped."""
import contextlib
import io
import os
import re
from pathlib import Path

import pytest

from .conftest import needs_ffmpeg

DOCS = Path(__file__).resolve().parents[1] / "docs"
PAGES = sorted([*DOCS.glob("tutorial/*.md"), *DOCS.glob("howto/*.md"), DOCS / "using" / "first-hour.md"])
BLOCK = re.compile(r"^```python\n(.*?)^```", re.DOTALL | re.MULTILINE)


def test_there_are_pages_to_run():
    assert len(PAGES) >= 8 and sum(len(BLOCK.findall(p.read_text(encoding="utf-8"))) for p in PAGES) >= 30


@needs_ffmpeg
@pytest.mark.parametrize("page", [p for p in PAGES if BLOCK.search(p.read_text(encoding="utf-8"))],
                         ids=lambda p: f"{p.parent.name}/{p.stem}")
def test_page_examples_run(page, tmp_path):
    import niveuler as nl
    here = os.getcwd()
    os.chdir(tmp_path)
    ns: dict = {}
    try:
        for i, code in enumerate(BLOCK.findall(page.read_text(encoding="utf-8")), 1):
            with contextlib.redirect_stdout(io.StringIO()):
                try:
                    exec(compile(code, f"{page.name} block {i}", "exec"), ns)  # noqa: S102 (our own docs)
                except nl.text.NeedsShaping as e:                            # refused, as documented, where Pillow
                    pytest.skip(f"{page.name}, block {i}: {str(e)[:60]}")    # has no FriBiDi (CI's Mac, Windows)
                except Exception as e:                                       # say which block, then fail
                    raise AssertionError(f"{page.name}, block {i} failed: {type(e).__name__}: {e}\n{code}") from e
    finally:
        os.chdir(here)
        nl.set_theme()


def test_every_public_name_has_a_docstring():
    """The library reference is made from docstrings, so an undocumented public name is a hole in it."""
    import importlib
    import inspect
    import pkgutil

    import niveuler as nl
    missing = []
    for m in (m.name for m in pkgutil.iter_modules(nl.__path__) if not m.name.startswith("_")):
        mod = importlib.import_module(f"niveuler.{m}")
        for n, o in vars(mod).items():
            if n.startswith("_") or getattr(o, "__module__", None) != mod.__name__:
                continue
            if (inspect.isfunction(o) or inspect.isclass(o)) and not (o.__doc__ or "").strip():
                missing.append(f"{m}.{n}")
            if inspect.isclass(o):
                missing += [f"{m}.{n}.{a}" for a, b in vars(o).items()
                            if not a.startswith("_") and inspect.isfunction(b) and not (b.__doc__ or "").strip()]
    assert not missing, missing


def test_every_module_has_a_reference_page():
    import pkgutil

    import niveuler as nl
    pages = {p.stem for p in (DOCS / "library").glob("*.md")}
    modules = {m.name for m in pkgutil.iter_modules(nl.__path__) if not m.name.startswith("_")}
    assert modules <= pages, sorted(modules - pages)
