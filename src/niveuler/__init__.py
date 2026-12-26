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
    nl.title("clip.mp4", "माझं वर्ष").apply()         # a title in any language, house style
    nl.set_theme(title_color="#fff3dc")             # the house style, set once
"""
__version__ = "0.1.1"  # set first: modules read it while the package loads

from . import accessor, audio, catalog, config, critique, effects, examples, fonts, integrations, look as _look_module, manifest, mcp, picture, plan, models, scoring, sfx, sound, speech, text, theme as _theme_module, timeline, tools, quick
from .catalog import scan
from .look import look
from .manifest import Manifest
from .examples import example
from .quick import light, subtitle, title
from .theme import Theme, set_theme, theme
from .timeline import Timeline

__all__ = ["scan", "look", "Manifest", "title", "subtitle", "light", "example", "set_theme", "theme", "Theme", "examples", "quick", "Timeline", "timeline", "plan", "tools", "integrations", "speech", "audio", "sound", "sfx", "effects", "fonts", "text", "models", "mcp", "config", "catalog", "picture", "critique", "manifest", "scoring", "__version__"]
