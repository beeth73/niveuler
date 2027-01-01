# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""niveuler: personal films as data.

    import niveuler as nl
    lib = nl.scan("~/Movies/MyYear/media")        # the media table
    nl.picture.drift("original.jpg", "graded.png")  # did the grade go too far?
    print(nl.critique.review("film.mp4"))           # what a careful viewer would object to
    nl.look(lib.head(24))                           # a numbered contact sheet
    nl.strip("film.mp4")                            # a finished film at a glance
    nl.title("clip.mp4", "माझं वर्ष").apply()         # a title in any language, house style
    nl.set_theme(title_color="#fff3dc")             # the house style, set once
"""
__version__ = "0.1.5.1"  # set first: modules read it while the package loads

from . import (
    accessor,
    archive,
    audio,
    captions,
    catalog,
    config,
    consent,
    critique,
    delivery,
    dsp,
    effects,
    examples,
    fonts,
    grade,
    integrations,
    layouts,
    manifest,
    masks,
    mcp,
    models,
    notes,
    picture,
    plan,
    quick,
    scene,
    scoring,
    sfx,
    showreport,
    sound,
    spatial,
    speech,
    text,
    timecode,
    timeline,
    tools,
)
from . import look as _look_module
from . import theme as _theme_module
from ._performance import align_nights, selftape, takes, weave
from ._pipeline import dailies, load_selects, select, stringout
from ._sync import answer, multicam, sync
from ._turnover import turnover
from ._vow import vow
from .catalog import scan
from .examples import example
from .look import look, strip
from .manifest import Manifest
from .quick import light, subtitle, title
from .terminal import terminal
from .theme import Theme, exports, recipes, set_theme, size, sizes, theme
from .timeline import Timeline


def help(topic=None, *, open: bool = False):  # noqa: A001 - nl.help, as the roadmap promised; Python's own help() is untouched
    """What niveuler can do. nl.help() maps the topics, nl.help("cut") opens one, nl.help(nl.Timeline.title)
    shows one call in full. The same text is at the command line: `niveuler help cut`. `nl.help(open=True)` writes
    the whole guide as one offline HTML page, searchable, and opens it in the browser; it returns the page's path
    (0.1.3)."""
    if open:
        from ._help import open_page
        return open_page()
    from ._help import text
    return text(topic)

__all__ = ["help", "scan", "sync", "multicam", "answer", "select", "load_selects", "stringout", "dailies", "takes", "look", "strip", "Manifest", "title", "subtitle", "light", "example", "set_theme", "recipes", "size", "sizes", "exports", "theme", "Theme", "examples", "quick", "Timeline", "timeline", "terminal", "plan", "tools", "integrations", "speech", "audio", "sound", "sfx", "effects", "fonts", "layouts", "scene", "spatial", "dsp", "grade", "text", "models", "mcp", "config", "catalog", "picture", "critique", "manifest", "scoring", "notes", "timecode", "__version__", "archive", "captions", "consent", "masks", "vow", "showreport", "align_nights", "weave", "selftape", "delivery", "turnover"]
