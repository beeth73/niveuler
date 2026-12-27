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
    photo_seconds: float = 3.0         # how long a still stays on screen in a timeline
    shortest_shot: float = 0.6         # snapping to the beat never makes a shot shorter than this

    def to_dict(self) -> dict:
        return asdict(self)

    def __str__(self) -> str:
        changed = {f.name: getattr(self, f.name) for f in fields(self) if getattr(self, f.name) != f.default}
        return "niveuler theme: " + (", ".join(f"{k}={v!r}" for k, v in changed.items()) if changed else "defaults")


# Where the film is going (seaborn's set_context): each preset changes only what that place needs.
PRESETS: dict[str, dict[str, Any]] = {
    "instagram": dict(frame=(1080, 1920), fps=30.0, fit="blur", master=".mp4", loudness=-14.0, title_position="center"),
    "youtube": dict(frame=(1920, 1080), fps=25.0, fit="blur", master=".mp4", loudness=-14.0),
    "broadcast": dict(frame=(1920, 1080), fps=25.0, fit="contain", master=".mov", loudness=-23.0, ceiling_db=-1.0),
    "master": dict(frame=(1920, 1080), fps=25.0, fit="contain", master=".mov", loudness=None),
    # 5.1 for home cinema and streaming: -24 LUFS and -2 dBTP as ATSC A/85 and the streaming services' 5.1 specs ask;
    # a theatre is calibrated by sound pressure, not LUFS, so this is the level for screens at home (D63)
    "cinema": dict(frame=(1920, 1080), fps=24.0, fit="contain", master=".mov", loudness=-24.0, ceiling_db=-2.0,
                   channels="5.1"),
}

_current = Theme()


def get() -> Theme:
    return _current


FITS = ("contain", "cover", "blur")
MOTIONS = ("none", "push")


def set_theme(theme: Theme | str | None = None, **changes) -> Theme:
    """Change the house style for the rest of the session. With no arguments, back to the defaults.
    A preset name sets what a destination needs, on top of the defaults: "instagram" (1080x1920, 30 fps,
    other shapes whole over a blurred fill, .mp4), "youtube" (1920x1080 .mp4, the same fill), "broadcast" (ProRes at EBU R128's -23 LUFS),
    "master" (ProRes, level left alone), "cinema" (5.1 sound at -24 LUFS, 24 fps, ProRes). Further keyword changes apply on top of the preset."""
    global _current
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
        _current = new
    return _current


@contextlib.contextmanager
def theme(preset: str | None = None, **changes):
    """Change the house style inside a `with` block only (a preset name too)."""
    global _current
    before = _current
    set_theme(preset, **changes)
    try:
        yield _current
    finally:
        _current = before


def pick(value, name: str):
    """An explicit argument if one was given, otherwise the theme's value."""
    return getattr(_current, name) if value is None else value
