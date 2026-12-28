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
            ["Timeline.add", "Timeline.song", "Timeline.narrate", "Timeline.snap", "Timeline.dissolve", "Timeline.pace",
             "Timeline.best_moments", "Timeline.review", "Timeline.plan", "Timeline.export", "Timeline.to_otio",
             "terminal"]),
    "titles": ("Titles and subtitles in any script, kept inside one shot, refused rather than drawn wrong.",
               'tl.title("मेरा साल", shot=1)   # or nl.title("clip.mp4", "Day one")',
               ["Timeline.title", "Timeline.subtitles_plan", "title", "subtitle", "text.card", "fonts"]),
    "fonts": ("Your own font files and folders (web and variable fonts too), and families from Google Fonts.",
              'nl.fonts.google("Playfair Display"); tl.title("Our year", font="Playfair Display", bold=True)',
              ["fonts.add", "fonts.google", "fonts.forget", "fonts.available", "fonts.generic"]),
    "sound": ("The song analysed for beats and drops, the mix at a measured loudness with its peaks held, in any "
              "layout from mono to 7.1.",
              'nl.sound.analyze("song.mp3"); nl.set_theme("cinema")      # 5.1',
              ["sound.analyze", "sound.Mix", "layouts.get", "layouts.convert", "layouts.fold_down", "sfx",
               "layouts.pan_gains", "layouts.delivered", "sfx.generate", "sfx.foley", "spatial.binaural", "spatial.ambisonics", "Timeline.sound", "Timeline.volume",
               "Timeline.room", "Timeline.stems_plan", "audio.write_plan",
               "speech.transcribe"]),
    "mixing": ("EQ, compression, reverb and delay by name or by knob, on sound, tracks, buses and a cut.",
               'tl.effects("dialogue", "voice clarity", "small room"); print(nl.dsp.describe())',
               ["dsp.apply", "dsp.eq", "dsp.compressor", "dsp.reverb", "sound.Mix.track", "sound.Mix.bus_effects",
                "Timeline.effects"]),
    "look": ("A cinematic look: recipes, colour looks, your own .cube LUTs and letterbox bars.",
             'nl.set_theme("youtube", recipe="film"); tl.grade("teal and orange").letterbox("2.39")',
             ["recipes", "grade.Grade", "grade.Grade.preview", "grade.Grade.save_plan", "Timeline.grade",
              "Timeline.letterbox", "grade.read_cube"]),
    "shapes": ("One word sets a destination: frame, frame rate, fit, safe area and loudness; any size, any format.",
               'tl.export("reel.mp4", "instagram reel").apply()   # or tl.plan("look.mp4", draft=True)',
               ["set_theme", "theme", "Theme", "sizes", "size", "exports", "Timeline.export", "Timeline.copy",
                "picture.focus", "picture.info", "audio.info"]),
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
           "recipes": "look", "letterbox": "look", "cinematic": "look", "export": "shapes", "exports": "shapes",
           "size": "shapes", "sizes": "shapes", "formats": "shapes", "draft": "shapes", "gif": "shapes",
           "webm": "shapes", "hevc": "shapes", "av1": "shapes", "prores": "shapes", "reframe": "shapes",
           "safe area": "shapes", "narration": "cut", "voice": "cut", "voiceover": "cut", "terminal": "cut",
           "j cut": "cut", "l cut": "cut", "mp3": "sound", "opus": "sound", "room": "sound"}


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


CSS = """
:root{--bg:#fbfaf7;--fg:#1d1d22;--dim:#5d5d66;--line:#e4e1da;--accent:#b36b00;--code:#f1eee7}
@media (prefers-color-scheme:dark){:root{--bg:#1f1f24;--fg:#ece8e0;--dim:#a3a3ad;--line:#34343c;--accent:#ffb03b;--code:#2a2a31}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.55 system-ui,sans-serif}
header{padding:28px 32px 12px;border-bottom:1px solid var(--line)}h1{margin:0;font-size:26px}
header p{margin:6px 0 14px;color:var(--dim)}input{width:100%;max-width:520px;padding:9px 12px;font:inherit;
border:1px solid var(--line);border-radius:8px;background:var(--code);color:var(--fg)}
.wrap{display:flex}nav{position:sticky;top:0;align-self:flex-start;width:190px;padding:20px 12px 20px 32px;
font-size:14px}nav a{display:block;color:var(--dim);text-decoration:none;padding:2px 0}nav a:hover{color:var(--accent)}
main{flex:1;max-width:900px;padding:8px 32px 60px}section{border-bottom:1px solid var(--line);padding:18px 0}
h2{margin:0 0 4px;font-size:20px;color:var(--accent)}h3{margin:18px 0 2px;font:600 15px ui-monospace,Menlo,monospace}
pre{background:var(--code);padding:10px 12px;border-radius:8px;overflow:auto;font:13px/1.45 ui-monospace,Menlo,monospace;
white-space:pre-wrap}.sig{color:var(--dim);font:13px ui-monospace,Menlo,monospace}.doc{white-space:pre-wrap;margin:4px 0}
.hidden{display:none}footer{color:var(--dim);font-size:13px;padding:0 32px 30px}
@media (max-width:720px){nav{display:none}}
"""

JS = """
const q=document.getElementById('q');q.addEventListener('input',()=>{const t=q.value.toLowerCase().trim();
document.querySelectorAll('.call').forEach(c=>c.classList.toggle('hidden',t&&!c.textContent.toLowerCase().includes(t)));
document.querySelectorAll('section').forEach(s=>{const any=[...s.querySelectorAll('.call')].some(c=>!c.classList.contains('hidden'));
s.classList.toggle('hidden',t&&!any&&!s.querySelector('h2').textContent.toLowerCase().includes(t))})});
"""


def html() -> str:
    """The whole guide as one offline HTML page: every topic, what it is for, a line to try, and every call in it
    with its signature and full description, read from the code (0.1.3). CSS and a small search script are inline,
    so the file opens anywhere, with no network."""
    import html as h

    import niveuler as nl
    nav, body = [], []
    for key, (what, example, calls) in TOPICS.items():
        nav.append(f'<a href="#{key}">{h.escape(key)}</a>')
        parts = [f'<section id="{key}"><h2>{h.escape(key)}</h2><p>{h.escape(what)}</p>',
                 f"<pre>&gt;&gt;&gt; {h.escape(example)}</pre>"]
        for c in calls:
            obj = _resolve(c)
            sig = ""
            if callable(obj):
                try:
                    sig = str(inspect.signature(obj))
                except (TypeError, ValueError):
                    pass
            doc = inspect.getdoc(obj) or "No description yet."
            parts.append(f'<div class="call"><h3>nl.{h.escape(c)}</h3><div class="sig">{h.escape(sig)}</div>'
                         f'<div class="doc">{h.escape(doc)}</div></div>')
        body.append("".join(parts) + "</section>")
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>niveuler {nl.__version__}: the guide</title>'
            f"<style>{CSS}</style></head><body><header><h1>niveuler {h.escape(nl.__version__)}</h1>"
            f"<p>Personal films as data, for people and AI agents. Every call below is read from the code it "
            f"describes.</p><input id=\"q\" placeholder=\"Search calls and topics\" aria-label=\"Search\"></header>"
            f'<div class="wrap"><nav>{"".join(nav)}</nav><main>{"".join(body)}</main></div>'
            f"<footer>Made by nl.help(open=True). MPL-2.0.</footer><script>{JS}</script></body></html>")


def open_page(show: bool = True):
    """Write the guide (html()) into niveuler's cache and open it in the browser; returns its path."""
    import niveuler as nl

    from . import cache, config
    out = cache.root() / "help" / f"niveuler-{nl.__version__}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    config.write_text_atomic(out, html())
    if show:
        import webbrowser
        webbrowser.open(out.as_uri())
    return out
