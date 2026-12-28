# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""House style, set once (decision D29, after seaborn's set_theme).

    >>> nl.set_theme(title_color="#fff3dc", loudness=-16)     # every title and mix from now on
    >>> with nl.theme(fade=0.8):                               # just for this block
    ...     nl.title("clip.mp4", "माझं वर्ष", "clip_title.mov").apply()

Every default that is a matter of taste lives here, not scattered through the modules, so a film keeps
one look and one loudness without repeating arguments. Explicit arguments always win over the theme.
"""
from __future__ import annotations

from typing import Any

import contextlib
from dataclasses import asdict, dataclass, fields, replace


@dataclass(frozen=True)
class Theme:
    """The house style: how titles look, the frame and frame rate, how shots of another shape fit, how stills
    move, the loudness and the master format. Change it with nl.set_theme(...) or `with nl.theme(...)`;
    presets set what a destination needs (instagram, youtube, broadcast, master)."""
    # text
    font: str | None = None            # a family name or font file; None = the best installed face per script
    bold_titles: bool = True
    title_color: str = "#ffffff"
    title_position: str = "center"     # center, lower-third, top
    shadow: float = 0.85               # soft drop shadow strength, 0..1
    scrim: float | None = None         # dark band behind text; None = only for lower thirds
    subtitle_chars: int = 42           # longest subtitle line before it is split in two
    # time
    fade: float = 0.4                  # seconds for title and layer fades
    title_seconds: float = 3.0
    # sound
    loudness: float | None = -14.0     # integrated LUFS for finished mixes (streaming services' level); None = leave
    ceiling_db: float = -1.0           # sample-peak ceiling, dBFS
    max_limit_db: float = 6.0          # the most the peak limiter may take off before the whole mix is lowered
    clip_sound_db: float = -12.0       # clips' own sound under a song, dB (None in a timeline = leave it out)
    song_fade: float = 1.5             # the song fades out over this many seconds at the end of a cut
    picture_fade: float = 0.0          # seconds the picture fades up from black at the start and down at the end (0.1.2)
    channels: str = "stereo"           # the mix's channel layout: mono, stereo, quad, 5.1 or 7.1 (0.1.3)
    max_channels: str | None = None    # the widest layout the destination plays; a wider mix is folded down to it
                                       # (ITU gains, with a note), e.g. "stereo" for Instagram (0.1.3)
    protect_fold_down: bool = True     # a surround mix's stereo fold-down kept under the ceiling too (0.1.3)
    audio_codec: str = "auto"          # auto (AAC in .mp4, PCM in .mov and .mkv), aac, ac3, eac3 or pcm (0.1.3)
    dialogue_effects: tuple = ()       # named nl.dsp settings on the voice track of every cut (0.1.3)
    music_effects: tuple = ()          # and on the song
    duck_db: float = -12.0             # how far the song dips under a shot marked voice=True
    duck_ramp: float = 0.35            # seconds the dip takes to go down and come back
    # pictures
    frame: tuple = (1920, 1080)        # a timeline's frame when none is given
    fps: float = 25.0
    master: str = ".mov"               # container for masters: .mov ProRes, .mkv lossless, .mp4 H.264
    fit: str = "contain"               # a shot of another shape: contain (whole, black bars), cover (crop) or blur
                                       # (whole, over a soft blurred copy of itself, as reels and news do; 0.1.2)
    still_motion: str = "none"         # stills: none (held), or push (a slow 6% push-in, so photos breathe; 0.1.2)
    trim_borders: bool = False         # cut a plain black or white mount from stills (scans, museum photos; 0.1.2)
    look: str | None = None            # a built-in nl.grade look on every cut, e.g. "warm film" (0.1.3)
    letterbox: str | None = None       # bars to a shape on every cut, e.g. "2.39" (0.1.3)
    photo_seconds: float = 3.0         # how long a still stays on screen in a timeline
    shortest_shot: float = 0.6         # snapping to the beat never makes a shot shorter than this

    def to_dict(self) -> dict:
        """The theme's settings as a plain dict."""
        return asdict(self)

    def __str__(self) -> str:
        changed = {f.name: getattr(self, f.name) for f in fields(self) if getattr(self, f.name) != f.default}
        return "niveuler theme: " + (", ".join(f"{k}={v!r}" for k, v in changed.items()) if changed else "defaults")


# Where the film is going (seaborn's set_context): each preset changes only what that place needs.
PRESETS: dict[str, dict[str, Any]] = {
    # Instagram plays stereo only: a 5.1 mix made for it is folded down to stereo before its loudness is set (0.1.3)
    "instagram": dict(frame=(1080, 1920), fps=30.0, fit="blur", master=".mp4", loudness=-14.0, title_position="center",
                      max_channels="stereo"),
    "youtube": dict(frame=(1920, 1080), fps=25.0, fit="blur", master=".mp4", loudness=-14.0),
    "broadcast": dict(frame=(1920, 1080), fps=25.0, fit="contain", master=".mov", loudness=-23.0, ceiling_db=-1.0),
    "master": dict(frame=(1920, 1080), fps=25.0, fit="contain", master=".mov", loudness=None),
    # 5.1 for home cinema and streaming: -24 LUFS and -2 dBTP as ATSC A/85 and the streaming services' 5.1 specs ask;
    # a theatre is calibrated by sound pressure, not LUFS, so this is the level for screens at home (D63)
    "cinema": dict(frame=(1920, 1080), fps=24.0, fit="contain", master=".mov", loudness=-24.0, ceiling_db=-2.0,
                   channels="5.1"),
}

# How the film feels, as a cinematographer and a sound mixer would set it up (0.1.3, D67). A recipe changes only
# picture and sound style, so it goes on top of a destination: set_theme("instagram", recipe="film").
RECIPES: dict[str, tuple[str, dict[str, Any]]] = {
    "film": ("a feature film: 24 fps, 2.39 scope bars, warm print film, slow fades, photos that breathe",
             dict(fps=24.0, look="warm film", letterbox="2.39", picture_fade=1.0, song_fade=3.0, still_motion="push",
                  dialogue_effects=("voice clarity",))),
    "trailer": ("a trailer: 24 fps, scope bars, teal and orange, quick fades, bright music",
                dict(fps=24.0, look="teal and orange", letterbox="2.39", picture_fade=0.5, still_motion="push",
                     music_effects=("music bright",), dialogue_effects=("voice clarity",))),
    "documentary": ("a documentary: natural colour with a soft matte, 1.85 bars, clear voices",
                    dict(look="matte", letterbox="1.85", picture_fade=0.75, dialogue_effects=("voice clarity",),
                         music_effects=("music under dialogue",))),
    "noir": ("film noir: hard black and white, 1.85 bars, long fades",
             dict(fps=24.0, look="noir", letterbox="1.85", picture_fade=1.5, song_fade=3.0)),
    "vintage": ("an old print: faded colour in a 4:3 frame, a warm voice",
                dict(fps=24.0, look="faded", letterbox="4:3", picture_fade=1.0, dialogue_effects=("voice warm",))),
    "music video": ("a music video: vivid colour, scope bars, every frame filled, photos that push in",
                    dict(look="vivid", letterbox="2.39", fit="cover", still_motion="push", picture_fade=0.25)),
    "night": ("a night film: cool and dark, scope bars",
              dict(fps=24.0, look="cool night", letterbox="2.39", picture_fade=1.0)),
    "golden": ("late-sun warmth: golden highlights, 2:1 bars, gentle fades",
               dict(fps=24.0, look="golden hour", letterbox="2:1", picture_fade=1.0, still_motion="push")),
}

_current = Theme()


def get() -> Theme:
    """The theme in force now: the last `set_theme`, or the one inside a `with nl.theme(...)` block."""
    return _current


FITS = ("contain", "cover", "blur")
MOTIONS = ("none", "push")


POSITIONS = ("center", "lower-third", "top")
MASTERS = (".mov", ".mp4", ".m4v", ".mkv")
AUDIO_CODECS = ("auto", "aac", "ac3", "eac3", "pcm")


def _check(t: Theme) -> None:
    """Refuse a theme that would fail later, mid-render, naming what is allowed (0.1.3: before, only fit,
    still_motion and channels were checked, so fps=-3 or title_position="middle" failed far from the cause)."""
    import math

    def num(name, lo=-math.inf, hi=math.inf, *, none=False, lo_open=False):
        v = getattr(t, name)
        if v is None and none:
            return
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) \
                or v < lo or v > hi or (lo_open and v == lo):
            rng = f"above {lo:g}" if lo_open else f"of {lo:g} or more" if hi == math.inf else f"from {lo:g} to {hi:g}"
            if lo == -math.inf:
                rng = f"at most {hi:g}"
            raise ValueError(f"{name} must be a number {rng}{' or None' if none else ''}, not {v!r}")

    if t.title_position not in POSITIONS:
        raise ValueError(f"title_position must be one of {', '.join(POSITIONS)}, not {t.title_position!r}")
    if str(t.master).lower() not in MASTERS:
        raise ValueError(f"master must be one of {', '.join(MASTERS)}, not {t.master!r}")
    try:
        from PIL import ImageColor
        ImageColor.getrgb(t.title_color)
    except (ValueError, AttributeError, TypeError):
        raise ValueError(f"title_color must be a colour such as '#fff3dc' or 'white', not {t.title_color!r}") from None
    f = t.frame
    if not (isinstance(f, (tuple, list)) and len(f) == 2 and all(isinstance(v, int) and not isinstance(v, bool)
                                                                and 16 <= v <= 16384 for v in f)):
        raise ValueError(f"frame must be (width, height) in whole pixels from 16 to 16384, not {f!r}")
    num("fps", 0, 240, lo_open=True)
    num("loudness", -70, 0, none=True)
    num("ceiling_db", -60, 0)
    num("max_limit_db", 0, 40)
    num("clip_sound_db", hi=24, none=True)
    num("duck_db", hi=0)
    for name in ("fade", "title_seconds", "song_fade", "picture_fade", "duck_ramp", "photo_seconds", "shortest_shot"):
        num(name, 0)
    num("title_seconds", 0, lo_open=True)
    num("photo_seconds", 0, lo_open=True)
    num("shadow", 0, 1)
    num("scrim", 0, 1, none=True)
    if t.look is not None or t.letterbox is not None:
        from . import grade
        if t.look is not None:
            grade.Grade(t.look)
        if t.letterbox is not None:
            grade.ratio(t.letterbox)
    for name in ("dialogue_effects", "music_effects"):
        v = getattr(t, name)
        if not isinstance(v, (tuple, list)) or not all(isinstance(e, str) for e in v):
            raise ValueError(f"{name} must be a list of effect setting names (nl.dsp.SETTINGS), not {v!r}")
        from . import dsp
        dsp.chain(list(v))
    if not isinstance(t.subtitle_chars, int) or isinstance(t.subtitle_chars, bool) or t.subtitle_chars < 8:
        raise ValueError(f"subtitle_chars must be a whole number of 8 or more, not {t.subtitle_chars!r}")


def recipes() -> str:
    """Every recipe, in words."""
    return "\n".join(f"{k:<12} {why}" for k, (why, _) in RECIPES.items())


def set_theme(theme: Theme | str | None = None, *, recipe: str | None = None, **changes) -> Theme:
    """Change the house style for the rest of the session. With no arguments, back to the defaults.
    A preset name sets what a destination needs, on top of the defaults: "instagram" (1080x1920, 30 fps,
    other shapes whole over a blurred fill, .mp4), "youtube" (1920x1080 .mp4, the same fill), "broadcast" (ProRes at EBU R128's -23 LUFS),
    "master" (ProRes, level left alone), "cinema" (5.1 sound at -24 LUFS, 24 fps, ProRes). Further keyword changes apply on top of the preset.
    `recipe` sets how the film looks and sounds, on top of the preset: "film", "trailer", "documentary", "noir",
    "vintage", "music video", "night" or "golden" (`nl.recipes()` says what each does). A recipe name alone, as
    the first argument, works too."""
    global _current
    if isinstance(theme, str) and theme not in PRESETS and theme in RECIPES and recipe is None:
        theme, recipe = None, theme
    if recipe is not None:
        if recipe not in RECIPES:
            raise ValueError(f"no recipe called {recipe!r}; recipes are {', '.join(RECIPES)}")
        if isinstance(theme, str) and theme not in PRESETS:
            raise ValueError(f"no preset called {theme!r}; presets are {', '.join(PRESETS)}")
        base = replace(Theme(), **PRESETS[theme]) if isinstance(theme, str) else (theme or Theme())
        return set_theme(replace(base, **RECIPES[recipe][1]), **{"fit": RECIPES[recipe][1].get("fit", base.fit), **changes})
    if isinstance(theme, str):
        if theme not in PRESETS:
            raise ValueError(f"no preset called {theme!r}; presets are {', '.join(PRESETS)}")
        theme = replace(Theme(), **PRESETS[theme])
        if not changes:
            _current = theme
            return _current
    if theme is None and not changes:
        _current = Theme()
    else:
        unknown = set(changes) - {f.name for f in fields(Theme)}
        if unknown:
            raise TypeError(f"no theme setting called {', '.join(sorted(unknown))}; "
                            f"settings are {', '.join(f.name for f in fields(Theme))}")
        new = replace(theme or _current, **changes)
        if new.fit not in FITS:
            raise ValueError(f"fit must be one of {', '.join(FITS)}, not {new.fit!r}")
        if new.still_motion not in MOTIONS:
            raise ValueError(f"still_motion must be one of {', '.join(MOTIONS)}, not {new.still_motion!r}")
        from . import layouts
        if str(new.channels).lower() not in layouts.LAYOUTS:
            raise ValueError(f"channels must be one of {', '.join(layouts.LAYOUTS)}, not {new.channels!r}")
        new = replace(new, channels=str(new.channels).lower())
        if new.max_channels is not None:
            if str(new.max_channels).lower() not in layouts.LAYOUTS:
                raise ValueError(f"max_channels must be None or one of {', '.join(layouts.LAYOUTS)}, "
                                 f"not {new.max_channels!r}")
            new = replace(new, max_channels=str(new.max_channels).lower())
        if new.audio_codec not in AUDIO_CODECS:
            raise ValueError(f"audio_codec must be one of {', '.join(AUDIO_CODECS)}, not {new.audio_codec!r}")
        _check(new)
        _current = new
    return _current


@contextlib.contextmanager
def theme(preset: str | None = None, *, recipe: str | None = None, **changes):
    """Change the house style inside a `with` block only (a preset or recipe name too)."""
    global _current
    before = _current
    set_theme(preset, recipe=recipe, **changes)
    try:
        yield _current
    finally:
        _current = before


def pick(value, name: str):
    """An explicit argument if one was given, otherwise the theme's value."""
    return getattr(_current, name) if value is None else value
