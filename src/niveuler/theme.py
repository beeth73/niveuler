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

import contextlib
import contextvars
from dataclasses import asdict, dataclass, fields, replace
from typing import Any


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
    dynamics: str = "auto"             # keep (never raised past its peaks), platform (always to loudness), or auto:
                                       # keep for a wide-ranging film (LRA 15 LU or more) or a live hall (0.1.4)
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
    video_codec: str = "auto"          # auto (by the file: H.264 in .mp4, ProRes in .mov, FFV1 in .mkv, VP9 in .webm),
                                       # h264, hevc, av1, vp9, prores, dnxhr or ffv1 (0.1.3)
    quality: str = "high"              # high, standard or small: how much the lossy encoders keep (0.1.3)
    safe_area: tuple = (0.0, 0.0, 0.0, 0.0)   # (top, right, bottom, left) fractions titles stay clear of (0.1.3)
    fit: str = "contain"               # a shot of another shape: contain (whole, black bars), cover (crop) or blur
                                       # (whole, over a soft blurred copy of itself, as reels and news do; 0.1.2),
                                       # or smart (cropped round its subject: a face, text, the busiest detail; 0.1.3)
    still_motion: str = "none"         # stills: none (held), or push (a slow 6% push-in, so photos breathe; 0.1.2)
    trim_borders: bool = False         # cut a plain black or white mount from stills (scans, museum photos; 0.1.2)
    shot_cache: bool = True            # keep a long cut's lossless pieces, so after an edit only changed pieces
                                       # render again; the film is the same either way (0.1.4)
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
                      max_channels="stereo", safe_area=(0.13, 0.12, 0.20, 0.06)),
    "youtube": dict(frame=(1920, 1080), fps=25.0, fit="blur", master=".mp4", loudness=-14.0,
                    safe_area=(0.05, 0.05, 0.05, 0.05)),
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

# Frame shapes by name (0.1.3), like a design tool's: the size, and where a platform has one, its frame rate, the
# fit it suits and the safe area its app leaves clear. The safe areas are niveuler's margins, kept clear of where
# each app draws its buttons, captions and progress bar as of 2026; apps change their layouts, so check a draft.
SIZES: dict[str, dict[str, Any]] = {
    "16:9": dict(frame=(1920, 1080), safe_area=(0.05, 0.05, 0.05, 0.05), about="widescreen HD"),
    "4k": dict(frame=(3840, 2160), safe_area=(0.05, 0.05, 0.05, 0.05), about="widescreen UHD"),
    "21:9": dict(frame=(2560, 1080), safe_area=(0.05, 0.05, 0.05, 0.05), about="ultrawide"),
    "4:3": dict(frame=(1440, 1080), safe_area=(0.05, 0.05, 0.05, 0.05), about="the old TV shape"),
    "1:1": dict(frame=(1080, 1080), safe_area=(0.05, 0.05, 0.05, 0.05), about="a square post"),
    "4:5": dict(frame=(1080, 1350), safe_area=(0.05, 0.05, 0.08, 0.05), about="a portrait post"),
    "9:16": dict(frame=(1080, 1920), safe_area=(0.10, 0.10, 0.15, 0.06), about="vertical video"),
    "instagram reel": dict(frame=(1080, 1920), fps=30.0, fit="blur", safe_area=(0.13, 0.12, 0.20, 0.06),
                           about="Instagram Reels: buttons on the right, caption and name at the foot"),
    "instagram story": dict(frame=(1080, 1920), fps=30.0, fit="blur", safe_area=(0.14, 0.06, 0.16, 0.06),
                            about="Instagram and Facebook stories: the progress bar on top, reply box below"),
    "instagram post": dict(frame=(1080, 1350), fps=30.0, fit="blur", safe_area=(0.05, 0.05, 0.08, 0.05),
                           about="an Instagram feed post, 4:5"),
    "youtube": dict(frame=(1920, 1080), fps=25.0, safe_area=(0.05, 0.05, 0.05, 0.05), about="a YouTube video"),
    "youtube shorts": dict(frame=(1080, 1920), fps=30.0, fit="blur", safe_area=(0.12, 0.14, 0.22, 0.06),
                           about="YouTube Shorts: buttons on the right, title and channel at the foot"),
    "youtube thumbnail": dict(frame=(1280, 720), safe_area=(0.05, 0.18, 0.12, 0.05),
                              about="a YouTube thumbnail: the length is drawn in the lower right corner"),
    "tiktok": dict(frame=(1080, 1920), fps=30.0, fit="blur", safe_area=(0.10, 0.14, 0.22, 0.06),
                   about="TikTok: buttons on the right, caption at the foot"),
    "linkedin": dict(frame=(1080, 1350), fps=30.0, safe_area=(0.05, 0.05, 0.08, 0.05), about="a LinkedIn feed video, 4:5"),
    "x": dict(frame=(1920, 1080), fps=30.0, safe_area=(0.05, 0.05, 0.08, 0.05), about="a video on X, 16:9"),
    "facebook feed": dict(frame=(1080, 1350), fps=30.0, safe_area=(0.05, 0.05, 0.10, 0.05),
                          about="a Facebook feed video, 4:5"),
    "facebook story": dict(frame=(1080, 1920), fps=30.0, fit="blur", safe_area=(0.14, 0.06, 0.16, 0.06),
                           about="a Facebook story"),
}


def size(name) -> tuple[int, int]:
    """A frame size from a name in SIZES ("4:5", "instagram reel" ...), "WIDTHxHEIGHT" ("1080x1350"), or a
    (width, height) pair, as whole even pixels from 16 to 16384 (0.1.3)."""
    import re
    if isinstance(name, str):
        key = name.strip().lower()
        if key in SIZES:
            return tuple(SIZES[key]["frame"])
        m = re.fullmatch(r"\s*(\d{2,5})\s*[x×X]\s*(\d{2,5})\s*", name)
        if not m:
            raise ValueError(f"no size called {name!r}: give WIDTHxHEIGHT such as \"1080x1350\", or one of "
                             f"{', '.join(SIZES)}")
        w, h = int(m.group(1)), int(m.group(2))
    elif isinstance(name, (tuple, list)) and len(name) == 2:
        w, h = name
    else:
        raise ValueError(f"a size is a name, \"WIDTHxHEIGHT\" or (width, height), not {name!r}")
    if not all(isinstance(v, int) and not isinstance(v, bool) and 16 <= v <= 16384 for v in (w, h)):
        raise ValueError(f"a size is whole pixels from 16 to 16384 on each side, not {name!r}")
    return (w // 2 * 2, h // 2 * 2)


def sizes() -> str:
    """Every named size, in words: its pixels, frame rate where it has one, and what it is for."""
    rows = []
    for k, v in SIZES.items():
        w, h = v["frame"]
        rate = f"{v['fps']:g} fps" if "fps" in v else ""
        rows.append(f"{k:<18} {f'{w}x{h}':<10} {rate:<7} {v['about']}")
    return "\n".join(rows)


def exports() -> str:
    """Every destination Timeline.export takes, with what it sets: the presets (where a film is going) and the named
    sizes (a frame shape, with its frame rate, fit and safe area). Any setting can still be changed on export."""
    rows = ["presets (frame, frame rate, file, loudness, sound):"]
    for k, v in PRESETS.items():
        t = replace(Theme(), **v)
        rows.append(f"  {k:<18} {t.frame[0]}x{t.frame[1]} {t.fps:g} fps, {t.master}, "
                    f"{'level left alone' if t.loudness is None else f'{t.loudness:g} LUFS'}, {t.channels}")
    rows.append("sizes (nl.sizes()):")
    rows += ["  " + line for line in sizes().splitlines()]
    rows.append("choices on export: size, fps, video (" + ", ".join(VIDEO_CODECS[1:]) + "), audio (" +
                ", ".join(AUDIO_CODECS[1:]) + "), quality (" + ", ".join(QUALITIES) + ")")
    return "\n".join(rows)


_session = Theme()   # set_theme outside any block: the style for every thread and task
_block: contextvars.ContextVar[Theme | None] = contextvars.ContextVar("niveuler_theme_block", default=None)
# Inside `with nl.theme(...)` the theme lives in this context variable, so a block belongs to the thread or asyncio
# task that opened it; before 0.1.5 it was one process global, and a block in one thread changed another's render
# (third-party audit, 30 Dec 2026).


def get() -> Theme:
    """The theme in force now: the one inside this thread's or task's `with nl.theme(...)` block, else the last
    `set_theme`."""
    return _block.get() or _session


def _put(t: Theme) -> Theme:
    """Make `t` the theme in force: the block's, inside a block, else the session's."""
    global _session
    if _block.get() is not None:
        _block.set(t)
    else:
        _session = t
    return t


FITS = ("contain", "cover", "blur", "smart")
MOTIONS = ("none", "push")
DYNAMICS = ("auto", "keep", "platform")


POSITIONS = ("center", "lower-third", "top")
MASTERS = (".mov", ".mp4", ".m4v", ".mkv", ".webm", ".gif", ".webp")
VIDEO_CODECS = ("auto", "h264", "hevc", "av1", "vp9", "prores", "dnxhr", "ffv1")
QUALITIES = ("high", "standard", "small")
AUDIO_CODECS = ("auto", "aac", "ac3", "eac3", "opus", "pcm")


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
    if t.video_codec not in VIDEO_CODECS:
        raise ValueError(f"video_codec must be one of {', '.join(VIDEO_CODECS)}, not {t.video_codec!r}")
    if t.quality not in QUALITIES:
        raise ValueError(f"quality must be one of {', '.join(QUALITIES)}, not {t.quality!r}")
    sa = t.safe_area
    if not (isinstance(sa, (tuple, list)) and len(sa) == 4 and all(
            isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 0.45 for v in sa)
            and sa[0] + sa[2] <= 0.6 and sa[1] + sa[3] <= 0.6):
        raise ValueError(f"safe_area is (top, right, bottom, left) as fractions of the frame, each 0 to 0.45 and "
                         f"each pair under 0.6, not {sa!r}: try (0.05, 0.05, 0.1, 0.05)")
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
    the first argument, works too. `size` sets the frame by name or pixels, with that shape's frame rate, fit and
    safe area: "4:5", "instagram reel", "youtube shorts", "1080x1350" ... (`nl.sizes()` lists them; 0.1.3)."""
    if "size" in changes:                      # a named or WIDTHxHEIGHT size: its frame, rate, fit and safe area (0.1.3)
        sz = changes.pop("size")
        key = sz.strip().lower() if isinstance(sz, str) else None
        extra = {k: v for k, v in SIZES[key].items() if k != "about"} if key in SIZES else {"frame": size(sz)}
        changes = {**extra, **changes}
    if isinstance(changes.get("frame"), str):
        changes["frame"] = size(changes["frame"])
    if isinstance(changes.get("safe_area"), list):
        changes["safe_area"] = tuple(changes["safe_area"])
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
            return _put(theme)
    if theme is None and not changes:
        return _put(Theme())
    else:
        unknown = set(changes) - {f.name for f in fields(Theme)}
        if unknown:
            raise TypeError(f"no theme setting called {', '.join(sorted(unknown))}; "
                            f"settings are {', '.join(f.name for f in fields(Theme))}")
        new = replace(theme or get(), **changes)
        if new.fit not in FITS:
            raise ValueError(f"fit must be one of {', '.join(FITS)}, not {new.fit!r}")
        if new.dynamics not in DYNAMICS:
            raise ValueError(f"dynamics must be one of {', '.join(DYNAMICS)}, not {new.dynamics!r}")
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
        return _put(new)
    return get()


@contextlib.contextmanager
def theme(preset: Theme | str | None = None, *, recipe: str | None = None, **changes):
    """Change the house style inside a `with` block only (a preset or recipe name too). The block belongs to the
    thread or asyncio task that opened it: other threads and tasks keep their own theme (0.1.5). A thread started
    inside the block starts from the session's theme, as Python gives new threads a fresh context."""
    token = _block.set(get())          # this thread's or task's own copy, until the block ends
    try:
        set_theme(preset, recipe=recipe, **changes)
        yield get()
    finally:
        _block.reset(token)


def pick(value, name: str):
    """An explicit argument if one was given, otherwise the theme's value."""
    return getattr(get(), name) if value is None else value
