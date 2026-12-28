# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was
# not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""nl.help(): what niveuler can do, by topic, in words (0.1.2). The topics name the calls; the one-line
descriptions are read from each call's own docstring, so the help cannot drift from the code."""
from __future__ import annotations

import inspect

# topic: (what it is for, a line to try, the calls behind it)
TOPICS: dict[str, tuple[str, str, list[str]]] = {
    "start": ("A folder in, a finished film out, on sample media made on your machine.",
              'tl = nl.scan(nl.example("folder")).nl.timeline(song=nl.example("song")); tl.plan("film.mp4").apply()',
              ["example", "scan", "Timeline", "strip"]),
    "folder": ("Your media folder as a pandas table, never changed: sort, filter and group with plain pandas.",
               'lib = nl.scan("~/Movies/trip"); lib[lib.kind == "photo"]',
               ["scan", "look", "accessor.MediaAccessor.scores", "accessor.MediaAccessor.copies",
                "accessor.MediaAccessor.timeline"]),
    "cut": ("A timeline: shots cut on a song's beat, read before it is rendered, rendered in one encode.",
            'tl = lib.nl.timeline(song="song.mp3", seconds=2); print(tl.review()); tl.plan("film.mp4").apply()',
            ["Timeline.add", "Timeline.song", "Timeline.snap", "Timeline.dissolve", "Timeline.pace",
             "Timeline.best_moments", "Timeline.review", "Timeline.plan", "Timeline.to_otio"]),
    "titles": ("Titles and subtitles in any script, kept inside one shot, refused rather than drawn wrong.",
               'tl.title("मेरा साल", shot=1)   # or nl.title("clip.mp4", "Day one")',
               ["Timeline.title", "title", "subtitle", "text.card", "fonts"]),
    "fonts": ("Your own font files and folders (web and variable fonts too), and families from Google Fonts.",
              'nl.fonts.google("Playfair Display"); tl.title("Our year", font="Playfair Display", bold=True)',
              ["fonts.add", "fonts.google", "fonts.forget", "fonts.available", "fonts.generic"]),
    "sound": ("The song analysed for beats and drops, the mix at a measured loudness with its peaks held, in any "
              "layout from mono to 7.1.",
              'nl.sound.analyze("song.mp3"); nl.set_theme("cinema")      # 5.1',
              ["sound.analyze", "sound.Mix", "layouts.get", "layouts.convert", "layouts.fold_down", "sfx",
               "layouts.pan_gains", "layouts.delivered", "sfx.generate", "sfx.foley", "spatial.binaural", "spatial.ambisonics", "Timeline.sound", "Timeline.stems_plan",
               "speech.transcribe"]),
    "mixing": ("EQ, compression, reverb and delay by name or by knob, on sound, tracks, buses and a cut.",
               'tl.effects("dialogue", "voice clarity", "small room"); print(nl.dsp.describe())',
               ["dsp.apply", "dsp.eq", "dsp.compressor", "dsp.reverb", "sound.Mix.track", "sound.Mix.bus_effects",
                "Timeline.effects"]),
    "look": ("A cinematic look: recipes, colour looks, your own .cube LUTs and letterbox bars.",
             'nl.set_theme("youtube", recipe="film"); tl.grade("teal and orange").letterbox("2.39")',
             ["recipes", "grade.Grade", "grade.Grade.preview", "grade.Grade.save_plan", "Timeline.grade",
              "Timeline.letterbox", "grade.read_cube"]),
    "shapes": ("One word sets a destination: frame, frame rate, fit and loudness.",
               'with nl.theme("instagram"): tl.plan("reel.mp4").apply()',
               ["set_theme", "theme", "Theme"]),
    "check": ("What a careful viewer would object to: black, flashes, frozen pictures, loudness, true peaks.",
              'print(nl.critique.review("film.mp4")); nl.strip("film.mp4")',
              ["critique.review", "Timeline.check", "strip", "picture.measure", "picture.drift"]),
    "safety": ("Every write is a plan first; your originals and existing files are never written over.",
               'p = tl.plan("film.mp4"); print(p); p.apply()',
               ["plan.Plan", "plan.protect", "plan.protected", "Manifest"]),
    "agents": ("niveuler's features as tools with strict schemas, for Claude and other agents, over MCP.",
               'print([t["name"] for t in nl.tools.describe()])   # or `niveuler mcp`',
               ["tools.describe", "tools.call", "mcp.serve", "config.set_media_roots"]),
    "models": ("Ask a vision model about your media; local first, media sent out only with allow_media=True.",
               'nl.models.ask("What is in this photo?", "photo.jpg")',
               ["models.add", "models.ask", "models.describe"]),
    "effects": ("Light leaks and other effects, as plans like everything else.",
                'nl.light("clip.mp4", "leak")',
                ["light", "effects"]),
}
ALIASES = {"scan": "folder", "table": "folder", "timeline": "cut", "edit": "cut", "text": "titles", "font": "fonts", "typeface": "fonts", "google fonts": "fonts", "woff": "fonts",
           "subtitles": "titles", "audio": "sound", "music": "sound", "presets": "shapes", "theme": "shapes",
           "aspect": "shapes", "surround": "sound", "ac3": "sound", "ac-3": "sound", "dolby": "sound", "fold-down": "sound", "foley": "sound", "binaural": "sound", "headphones": "sound", "ambisonics": "sound", "ambix": "sound", "360": "sound", "generate": "sound", "stable audio": "sound", "elevenlabs": "sound", "channels": "sound", "5.1": "sound", "critic": "check", "review": "check", "plan": "safety", "mcp": "agents",
           "tools": "agents", "ai": "models", "light": "effects",
           "eq": "mixing", "reverb": "mixing", "compressor": "mixing", "dsp": "mixing", "grade": "look",
           "grading": "look", "lut": "look", "luts": "look", "colour": "look", "color": "look", "recipe": "look",
           "recipes": "look", "letterbox": "look", "cinematic": "look"}


def _resolve(name: str):
    import niveuler as nl
    obj = nl
    for part in name.split("."):
        obj = getattr(obj, part)
    return obj


def _first_line(obj) -> str:
    doc = inspect.getdoc(obj) or ""
    para = doc.split("\n\n")[0].replace("\n", " ").strip()
    return para if len(para) <= 110 else para[:107].rsplit(" ", 1)[0] + "..."


class Help(str):
    """Help text that shows as itself at the prompt and in Jupyter."""

    def __repr__(self) -> str:
        return str(self)


def text(topic=None) -> Help:
    """The help for `topic` (a topic name or any niveuler object), or the map of topics."""
    import niveuler as nl
    if topic is None:
        rows = [f"niveuler {nl.__version__}: personal films as data, for people and AI agents.", ""]
        rows += [f"  {k:<8} {v[0]}" for k, v in TOPICS.items()]
        rows += ["", 'nl.help("cut") for a topic, nl.help(nl.Timeline.title) for one call; '
                 "`niveuler doctor` for what this machine can do."]
        return Help("\n".join(rows))
    if not isinstance(topic, str):
        name = getattr(topic, "__qualname__", None) or getattr(topic, "__name__", type(topic).__name__)
        sig = ""
        if callable(topic):
            try:
                sig = str(inspect.signature(topic))
            except (TypeError, ValueError):
                pass
        return Help(f"{name}{sig}\n\n{inspect.getdoc(topic) or 'No description yet.'}")
    key = ALIASES.get(topic.lower().strip(), topic.lower().strip())
    if key not in TOPICS:
        near = [k for k in TOPICS if k.startswith(key[:2])] or list(TOPICS)
        raise ValueError(f"no help topic called {topic!r}; topics are {', '.join(TOPICS)}"
                         + (f" (did you mean {near[0]!r}?)" if len(near) < len(TOPICS) else ""))
    what, example, calls = TOPICS[key]
    rows = [f"{key}: {what}", "", f"  >>> {example}", ""]
    width = max(len(c) for c in calls) + 5
    for c in calls:
        rows.append(f"  nl.{c:<{width - 3}} {_first_line(_resolve(c))}")
    rows += ["", "nl.help(nl.<name>) shows any of these in full."]
    return Help("\n".join(rows))
