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
__version__ = "0.1.2"  # set first: modules read it while the package loads

from . import accessor, audio, dsp, grade, layouts, spatial, catalog, config, critique, effects, examples, fonts, integrations, look as _look_module, manifest, mcp, picture, plan, models, scoring, sfx, sound, speech, text, theme as _theme_module, timeline, tools, quick
from .catalog import scan
from .look import look, strip
from .manifest import Manifest
from .examples import example
from .quick import light, subtitle, title
from .theme import Theme, recipes, set_theme, theme
from .timeline import Timeline


def help(topic=None):  # noqa: A001 - nl.help, as the roadmap promised; Python's own help() is untouched
    """What niveuler can do. nl.help() maps the topics, nl.help("cut") opens one, nl.help(nl.Timeline.title)
    shows one call in full. The same text is at the command line: `niveuler help cut`."""
    from ._help import text
    return text(topic)

__all__ = ["help", "scan", "look", "strip", "Manifest", "title", "subtitle", "light", "example", "set_theme", "recipes", "theme", "Theme", "examples", "quick", "Timeline", "timeline", "plan", "tools", "integrations", "speech", "audio", "sound", "sfx", "effects", "fonts", "layouts", "spatial", "dsp", "grade", "text", "models", "mcp", "config", "catalog", "picture", "critique", "manifest", "scoring", "__version__"]
