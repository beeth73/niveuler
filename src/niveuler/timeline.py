# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The edit itself: shots in order, a song, titles; cut on the beat and rendered in one encode (decision D30).

    >>> tl = nl.Timeline(like="clip_a.mp4")                    # frame size and rate from a clip (or size=, fps=)
    >>> tl.add("clip_a.mp4", start=2.0, seconds=3)             # a stretch of a clip
    >>> tl.add("IMG_0412.RW2")                                 # a still, theme.photo_seconds long
    >>> tl.song("song.mp3", start=31.0)                        # the soundtrack, from 31 s into the song
    >>> tl.title("माझं वर्ष", at=0.5)
    >>> tl.snap("beat")                                        # every cut moved onto the nearest beat
    >>> print(tl); tl.save("cut.json")                          # readable, and a file you can diff
    >>> tl.plan("cut.mov").apply()                              # one FFmpeg run, one generation

The timeline is data (Remotion's idea): `to_dict()` / `Timeline.load()` round-trip it as JSON, so an edit
can be reviewed, versioned and changed by people, scripts or agents. Sound is mixed in numpy by sound.Mix
at the theme's loudness, so the finished cut has one measured level, never a guess.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from PIL import Image

from . import _probe
from . import notes as notes_mod
from .plan import Plan
from .result import Result
from .theme import get, pick

if TYPE_CHECKING:
    from .grade import Grade


@dataclass
class Shot:
    source: str
    start: float = 0.0          # seconds into the source (0 for a still)
    seconds: float = 3.0
    still: bool = False
    sound: bool = True          # keep this clip's own sound (under the song)
    voice: bool = False         # its sound is the point (someone speaking): full level, the song ducks under it
    lut: str | None = None      # a .cube LUT for this shot alone, e.g. a camera's log to Rec.709 (0.1.3)
    lead: float = 0.0           # seconds its sound starts before its picture: a J cut (0.1.3)
    tail: float = 0.0           # seconds its sound runs on under the next shot: an L cut (0.1.3)
    id: str = ""                # stable through edits, so tl.diff can say what moved (0.1.4); made when empty
    hold: str = ""              # a declared hold and why (tl.hold, tl.reveal; 0.1.5): the critic leaves it alone
    speed: float = 1.0          # how fast the clip plays: 2 shows twice as much of it in the same time (0.1.5)
    reverse: bool = False       # played backwards (0.1.5)
    freeze: bool = False        # one frame, the one at `start`, held for the shot's length (0.1.5)
    lut_from: str | None = None  # the look this shot fades from into `lut` (tl.look_state fade=; 0.1.5)
    lut_fade: float = 0.0       # over how many seconds from its first frame (0.1.5)
    speed_to: float = 0.0       # a ramp: the speed at its last frame, from `speed` at its first; 0 = no ramp (0.1.5)
    keep_pitch: bool = False    # a sped-up or slowed clip keeps its own sound, its pitch unchanged (0.1.5)

    def __post_init__(self):
        if not self.id:
            import secrets
            self.id = secrets.token_hex(4)


def _key(v):
    """A layer value as plain JSON: a number, or keyframes as two lists."""
    if isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(p, (list, tuple, np.ndarray)) for p in v):
        return [list(v[0]), list(v[1])]
    if not isinstance(v, bool) and np.ndim(v) == 0 and isinstance(v, (int, float, np.number)):
        return float(v)
    return v


def _check_pan(pan) -> None:
    """An angle, a place name, or keyframes [times, angles] of the same length with times in order."""
    from . import layouts
    if pan is None:
        return
    if isinstance(pan, bool):
        raise ValueError("pan is an angle, a place such as \"rear left\", or keyframes ([times], [angles])")
    if isinstance(pan, str) or (np.ndim(pan) == 0 and isinstance(pan, (int, float, np.number))):
        layouts.direction(pan if isinstance(pan, str) else float(pan))
        return
    from . import _keys
    if not _keys.is_keys(pan):
        raise ValueError("pan keyframes are ([times], [angles])")
    _keys.times("pan", pan[0], pan[1], MAX_SECONDS, max_keys=1000, noun="angles")
    for a in pan[1]:
        if isinstance(a, bool) or not isinstance(a, (int, float, str, np.number)):
            raise ValueError("pan angles are numbers or place names")
        layouts.direction(a if isinstance(a, str) else float(a))


def _pan_value(pan):
    if pan is not None and not isinstance(pan, str) and np.ndim(pan) == 0:
        return float(pan)                            # numpy numbers save as plain JSON
    if pan is None or isinstance(pan, (int, float, str)):
        return pan
    return [list(pan[0]), list(pan[1])]


@dataclass
class Cue:
    """A sound effect on a cut (0.1.3): a file played so its hit lands at `at` seconds, on the effects track."""
    source: str
    at: float
    gain_db: float = -6.0
    pan: float | str | list | None = None      # an angle or a name, or [times, angles] for a sound that moves
    align: str = "attack"                       # attack, peak or start: which moment of the file lands at `at`
    offset: float = 0.0                         # seconds from the file's start to that moment, measured when added
    seconds: float | None = None                # at most this long after the hit, faded out
    licence: str | None = None
    credit: str | None = None                   # how the credits name it (a made sound's model and prompt)
    track: str = "effects"                      # the sound track it plays on (0.1.4: any track the cut has)


@dataclass
class Voice:
    """Narration on a cut (0.1.3): a voice file over any shots, at full level on the dialogue track, the song
    ducked under it wherever it speaks."""
    source: str
    at: float = 0.0                             # where in the cut the file starts
    start: float = 0.0                          # seconds into the file
    seconds: float | None = None                # how much of it; None = to its end (or the cut's)
    gain_db: float = 0.0


@dataclass
class Title:
    words: str
    at: float
    seconds: float
    options: dict = field(default_factory=dict)
    shot: int | None = None     # pinned to this shot (1-based): it follows the shot when cuts move
    within: bool = False        # with shot: `at` and `seconds` count from the shot's start, kept inside it (0.1.2)


@dataclass
class Song:
    source: str
    start: float = 0.0
    gain_db: float = 0.0
    at: float = 0.0                 # where in the cut it comes in (0.1.4: a further song; the main song is at 0)
    fade: float = 0.0               # seconds of crossfade from the song before it
    match: bool = True              # a further song brought to the first one's loudness (0.1.4)
    licence: str | None = None      # for the music cue sheet and the credits (0.1.5)



MAX_SIDE = 8192            # pixels on a frame side (8K); title cards are drawn at this size, so it bounds memory
MAX_SECONDS = 3600.0       # one shot or title, in seconds
MAX_AT = 10 * 24 * 3600.0  # a place in the film, in seconds
FPS_RANGE = (1.0, 240.0)
# Title options a saved or agent-made timeline may carry (review finding 9): what text.card takes, minus `like`
# (a file to measure) and with `font` limited to a family name, so JSON cannot point niveuler at other files.
TITLE_OPTIONS = {"position", "size", "color", "bold", "language", "font", "shadow", "background", "margin", "scrim"}


def _num(name: str, v, lo: float, hi: float, *, lo_open: bool = False) -> float:
    """A finite number in range, or a ValueError that says which value and why."""
    import math
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError(f"{name} must be a finite number, not {v!r}")
    v = float(v)
    if (v <= lo if lo_open else v < lo) or v > hi:
        raise ValueError(f"{name} must be {'more than' if lo_open else 'at least'} {lo:g} and at most {hi:g}, not {v:g}")
    return v


POSITIONS = ("center", "lower-third", "top")
MAX_SHOTS = 2000           # shots, and also titles, in one timeline
MAX_WORDS = 500            # characters in one title


def _title_options(options: dict, frame: tuple[int, int] | None = None) -> dict:
    """Title options checked by name and by value (QA round 2, finding 5): a huge size grows memory with
    its square, an unknown position crashed, and a margin over a half leaves no room for text."""
    unknown = sorted(set(options) - TITLE_OPTIONS)
    if unknown:
        raise ValueError(f"title option(s) {unknown} are not allowed; use {sorted(TITLE_OPTIONS)}")
    font = options.get("font")

    from .fonts import FONT_SUFFIXES
    if font is not None and (not isinstance(font, str) or "/" in font or "\\" in font or font.startswith((".", "~"))
                             or re.match(r"^[A-Za-z]:", font) or font.lower().endswith(FONT_SUFFIXES)):
        raise ValueError(f"font must be an installed font's family name, such as \"Noto Sans\", not {font!r}")
    if options.get("position") is not None and options["position"] not in POSITIONS:
        raise ValueError(f"position must be one of {list(POSITIONS)}, not {options['position']!r}")
    if options.get("size") is not None:
        most = min(frame) if frame else MAX_SIDE
        if isinstance(options["size"], bool) or not isinstance(options["size"], int) or not 8 <= options["size"] <= most:
            raise ValueError(f"title size must be a whole number of pixels from 8 to {most} (the frame's short side)")
    if options.get("margin") is not None:
        _num("title margin", options["margin"], 0.0, 0.45)
    for k in ("shadow", "scrim"):
        if options.get(k) is not None:
            _num(f"title {k}", options[k], 0.0, 1.0)
    if options.get("bold") is not None and not isinstance(options["bold"], bool):
        raise ValueError("bold must be true or false")
    for k in ("color", "background"):
        v = options.get(k)
        if v is not None:
            from .text import _rgba
            if isinstance(v, bool) or not isinstance(v, (str, list, tuple)):
                raise ValueError(f"title {k} must be a colour such as \"#ffcc00\", not {v!r}")
            try:
                _rgba(tuple(v) if isinstance(v, list) else v)
            except (ValueError, TypeError) as e:
                raise ValueError(f"title {k} {v!r} is not a colour: {e}") from None
    if options.get("language") is not None and not (isinstance(options["language"], str)
                                                     and len(options["language"]) <= 35):
        raise ValueError("language must be a language tag such as \"mr\" or \"hi-IN\"")
    return options


def _our_cube(p: Path) -> bool:
    """A test for check_write's `ours`: a .cube niveuler wrote for a grade (its title starts "grade:"), which an
    export may replace; any other LUT is someone's own (security review of 0.1.3, finding 1)."""
    try:
        with p.open("r", encoding="ascii", errors="replace") as f:
            return f.readline().startswith('TITLE "grade:')
    except OSError:
        return False


def _check_song_start(music) -> None:
    """Refuse a song start at or past the song's end now, not at render time (newcomer test, 0.1.1)."""
    from . import _probe
    try:
        dur = _probe.av_fields(Path(music.source)).get("dur_s")
    except Exception:  # an unreadable song is reported by the render with its own message
        return
    if dur and music.start >= dur:
        raise ValueError(f"the song starts at {music.start:g} s, but {Path(music.source).name} is only "
                         f"{dur:.1f} s long: choose a start before {dur:.1f} s")


def check_cue(c, what: str = "sound"):
    """A sound effect's fields checked and made plain, the same for Timeline.sound and a loaded cut (0.1.4: they
    were checked by two copies of this). Returns the Cue."""
    if not isinstance(c.source, str):
        raise ValueError(f"{what}: source must be a path")
    c.at = _num(f"{what} at", c.at, 0.0, MAX_AT)
    c.gain_db = _num(f"{what} gain_db", c.gain_db, -60.0, 24.0)
    c.offset = _num(f"{what} offset", c.offset, 0.0, MAX_SECONDS)
    if c.seconds is not None:
        c.seconds = _num(f"{what} seconds", c.seconds, 0.0, MAX_SECONDS, lo_open=True)
    if c.align not in ("attack", "peak", "start"):
        raise ValueError(f"{what}: align must be attack, peak or start, not {c.align!r}")
    _check_pan(c.pan)
    c.pan = _pan_value(c.pan)
    for k in ("licence", "credit"):
        v = getattr(c, k)
        if v is not None and (not isinstance(v, str) or len(v) > 500):
            raise ValueError(f"{what}: {k} must be text of at most 500 characters")
    c.track = track_name(c.track)
    return c


TRACK_NAME = re.compile(r"[a-z][a-z0-9 _-]{0,31}")
MAX_TRACKS = 32


def track_name(name) -> str:
    """A sound track's name, checked: lower-case letters first, then letters, digits, spaces, _ or -, at most 32
    characters. "room" is the surround reverb's own stem, so no track takes it."""
    if not isinstance(name, str) or not TRACK_NAME.fullmatch(name) or name == "room":
        raise ValueError(f"a track name is 1 to 32 lower-case letters, digits, spaces, _ or -, starting with a "
                         f"letter (not \"room\"), not {name!r}")
    return name


def check_voice(v, what: str = "narration"):
    """Narration's fields checked, the same for Timeline.narrate and a loaded cut (0.1.4). Returns the Voice."""
    if not isinstance(v.source, str):
        raise ValueError(f"{what}: source must be a path")
    v.at = _num(f"{what} at", v.at, 0.0, MAX_AT)
    v.start = _num(f"{what} start", v.start, 0.0, MAX_AT)
    v.gain_db = _num(f"{what} gain_db", v.gain_db, -60.0, 24.0)
    if v.seconds is not None:
        v.seconds = _num(f"{what} seconds", v.seconds, 0.0, MAX_SECONDS * 6, lo_open=True)
    return v


class Timeline(Result):
    """An edit as data: shots, an optional song and titles, with the frame size and rate."""

    kind = "timeline"

    def __init__(self, *, like=None, size: tuple[int, int] | str | None = None, fps: float | None = None):
        if isinstance(size, str):                         # "4:5", "instagram reel", "1080x1350" (0.1.3)
            from .theme import size as named
            size = named(size)
        size, fps = tuple(pick(size, "frame")), pick(fps, "fps")
        if like is not None:
            from .effects import _video_info, shape_of
            size = shape_of(like, long_side=max(size))
            if _probe.kind_of(Path(like)) == "video":
                fps = _video_info(Path(like).expanduser().resolve())["fps"]
        w = _num("frame width", size[0], 16, MAX_SIDE)
        h = _num("frame height", size[1], 16, MAX_SIDE)
        self.size, self.fps = (int(w) // 2 * 2, int(h) // 2 * 2), _num("fps", fps, *FPS_RANGE)
        self.shots: list[Shot] = []
        self.titles: list[Title] = []
        self.music: Song | None = None
        self.snapped: str | None = None
        self.accepted: list[dict] = []          # notes the person accepted, with why (tl.accept, 0.1.4)
        self.notes: list[str] = []   # what the last render had to compromise on, in words
        self.mixed = None            # the last render's mix, for stems_plan() (0.1.3)
        self._kept: list[str] = []   # notes from building the timeline, carried into every plan (0.1.1)
        self.calls: list[dict] = []          # anchored cues: {"name", "on", "frames", "kind"} (tl.cue, 0.1.5)
        self.client_notes: list[dict] = []   # a client's notes, each open, addressed or declined (0.1.5)
        self.consent = None                  # an nl.consent.Register asked before every render (0.1.5)
        self.vow = None                      # an nl.vow the review holds the cut to (0.1.5)
        self.vow_reasons: dict[str, str] = {}   # why a rule of the vow was broken, by rule
        self.dissolves: dict[int, float] = {}   # cut number (1 = between shots 1 and 2) -> seconds
        self.sound_effects: dict[str, list[str]] = {}   # track -> named nl.dsp settings and rooms (0.1.3)
        self.grading: Grade | None = None        # an nl.grade.Grade for the whole cut; None = the theme's look (0.1.3)
        self.bars: str | None = None            # a letterbox shape such as "2.39"; None = the theme's (0.1.3)
        self.cues: list[Cue] = []               # sound effects placed on the cut (0.1.3)
        self.levels: dict[str, list[list[float]]] = {}   # track -> [times, gains in dB]: volume automation (0.1.3)
        self.voices: list[Voice] = []           # narration (0.1.3)
        self.captions: list[tuple[float, float, str]] = []   # (start, end, words) from narration, drawn low (0.1.3)
        self.ambience: dict | None = None       # a room in the rear speakers: {level_db, room, tracks} (0.1.3)
        self.edits: list = []                   # what each edit verb did, as notes, oldest first (0.1.4)
        self.lineage: dict | None = None        # the version this is, and the one it came from (0.1.4)
        self.conform: str | None = None         # "resample": clips at other frame rates are wanted so (0.1.4)
        self.tracks: dict[str, dict] = {}       # sound tracks the cut adds or sets: gain_db, mute, solo, pan, bus (0.1.4)
        self.songs: list[Song] = []             # further songs after the main one, in order of `at` (0.1.4)
        self.layers: list = []                  # picture layers over the cut, bottom first (0.1.4)
        self.disclosure: dict | None = None     # what tl.disclose() put on the end card: lines, extra, seconds (0.1.4)
        self.ending: dict | None = None         # what tl.end() chose: on, at, tail, score (0.1.4)

    # ------------------------------------------------------------ building

    def add(self, source, *, start: float = 0.0, seconds: float | None = None, sound: bool = True,
            voice: bool | str = False, lut=None, lead: float = 0.0, tail: float = 0.0, src_in: str | None = None,
            src_out: str | None = None) -> Timeline:
        """Append a shot: a stretch of a clip, or a still (shown theme.photo_seconds unless told).
        `voice=True` marks a clip whose own sound is the point (someone speaking): it plays at full level
        and the song dips under it by theme.duck_db, easing down and back over theme.duck_ramp.
        `voice="auto"` decides from the clip's local transcript (Whisper on this machine, cached after the
        first time): a voice if anyone speaks for at least half a second within the shot. `lut` is a .cube file
        for this shot alone, run before anything else (a camera's log-to-Rec.709 LUT, or a shot's own look).
        `lead` and `tail` (0.1.3) let a clip's sound start before its picture (a J cut: we hear the next scene
        coming) or run on under the next shot (an L cut), in seconds, faded in and out over a quarter of a second.
        `src_in` and `src_out` (0.1.4) place a clip by its own timecode, as an editor's notes and EDLs name it
        ("10:04:12:08"), counted at the clip's frame rate from the timecode the camera recorded. They need the clip
        and the cut at the same rate, since a frame-accurate shot cannot be resampled; a clip at another rate added
        by seconds plays with frames repeated or dropped, and a note says so (`tl.conform = "resample"` says that
        is wanted)."""
        lead = _num("lead", lead, 0.0, 30.0)
        tail = _num("tail", tail, 0.0, 30.0)
        if lut is not None:
            from . import grade
            lut = str(Path(lut).expanduser().resolve())
            grade.read_cube(lut)                                   # refused now, not mid-render
        src = Path(source).expanduser().resolve()
        if not src.is_file():
            raise FileNotFoundError(f"{src} is not a file")
        if seconds is not None:
            seconds = _num("seconds", seconds, 0.0, MAX_SECONDS, lo_open=True)
        start = _num("start", start, 0.0, MAX_AT)
        kind = _probe.kind_of(src, probe=True)
        if kind == "photo":
            self._check_still(src)
            if lead or tail:
                raise ValueError(f"{src.name} is a still, with no sound to lead or trail its picture")
            self.shots.append(Shot(str(src), 0.0, pick(seconds, "photo_seconds"), still=True, sound=False, lut=lut))
        elif kind == "video":
            from .effects import _video_info
            info = _video_info(src)
            if src_in is not None or src_out is not None:
                start, seconds = self._by_timecode(src, info, start, seconds, src_in, src_out)
            else:
                self._check_rate(src, info["fps"])
            left = info["dur"] - start
            if left <= 0.05:
                raise ValueError(f"{src.name} is {info['dur']:.2f} s long; it has nothing after {start:.2f} s")
            secs = left if seconds is None else min(seconds, left)
            has = info["acodec"] is not None
            if voice == "auto":
                voice = has and self._speaks(src, float(start), float(secs))
            if voice and not has:
                raise ValueError(f"{src.name} has no sound, so it cannot carry a voice")
            if (lead or tail) and not has:
                raise ValueError(f"{src.name} has no sound to lead or trail its picture")
            self.shots.append(Shot(str(src), float(start), float(secs), sound=bool((sound or voice) and has),
                                   voice=bool(voice and has), lut=lut, lead=lead, tail=tail))
        else:
            raise ValueError(f"{src.name} is {kind}, not a picture; use song() for sound")
        from . import _edit
        made = self.shots.pop()
        j = _edit.before_the_end(self)
        if j < len(self.shots):                       # the ending's black and the card stay last
            _edit.put(self, made, j)
        else:
            self.shots.append(made)
        return self

    def _by_timecode(self, src: Path, info: dict, start, seconds, src_in, src_out) -> tuple[float, float | None]:
        """start and seconds in the clip from its own timecode (0.1.4)."""
        from . import timecode
        if start or seconds is not None:
            raise ValueError("give src_in/src_out (timecode) or start/seconds, not both")
        try:
            r = timecode.rate(info["fps"])
        except ValueError as e:
            raise ValueError(f"{src.name}: {e}") from None
        if abs(float(r.fps) - self.fps) > 0.001:
            raise ValueError(f"{src.name} is {r.name} fps and the cut {self.fps:g}: a shot placed by timecode must "
                             f"be at the cut's rate (make the cut at {float(r.fps):g} fps, or place it by seconds)")
        zero = _probe.av_fields(src).get("timecode") or "00:00:00:00"
        camera = timecode.TC.fullmatch(zero.strip())
        if r.drop and camera and camera.group(5) != ";":
            r = timecode.rate(r, drop=False)           # the camera counts non-drop (":" before the frames): so do we
        first = timecode.frames(zero, r)
        a = timecode.frames(src_in, r) - first if src_in is not None else 0
        if a < 0:
            raise ValueError(f"{src.name} starts at {zero}; {src_in} is before it")
        out = None
        if src_out is not None:
            b = timecode.frames(src_out, r) - first
            if b <= a:
                raise ValueError(f"src_out {src_out} must come after src_in {src_in or zero}")
            out = float((b - a) / r.fps)                # an EDL's out point is the first frame not used
        return float(a / r.fps), out

    def _check_rate(self, src: Path, fps: float) -> None:
        """A clip at another frame rate plays with frames repeated or dropped: said once per rate (0.1.4)."""
        if self.conform == "resample" or not fps or abs(fps - self.fps) < 0.01:
            return
        if abs(fps / self.fps - round(fps / self.fps)) < 0.001 and round(fps / self.fps) >= 1:
            return                                     # 50 in 25, 60 in 30: every other frame, nothing uneven
        said = f"{fps:.3f}".rstrip("0").rstrip(".")
        if any(n.data.get("rate") == said for n in notes_mod.of(self._kept, "rate.mixed")):
            return
        self._note(notes_mod.Note(f"{src.name} is {said} fps in a {self.fps:g} fps cut: its frames are repeated or dropped "
                        f"to fit, which can judder; make the cut at its rate, or set tl.conform = \"resample\" to say "
                        f"this is wanted", "rate.mixed", rate=said))

    @staticmethod
    def _speaks(src: Path, start: float, seconds: float) -> bool:
        from . import speech
        segs = speech.transcribe(src, words=True).segments   # word timings: segments run across pauses
        said = 0.0
        for r in segs.itertuples():
            # Whisper sometimes stretches one word over seconds of music or crowd noise; no word lasts
            # that long, so such timings are not taken as speech
            if str(r.text).strip() and r.end_s - r.start_s <= 1.5:
                said += max(0.0, min(r.end_s, start + seconds) - max(r.start_s, start))
        return said >= 0.5

    def song(self, source, *, start: float = 0.0, gain_db: float = 0.0, at: float | None = None,
             crossfade: float = 0.0, on: str | None = None, match: bool = True,
             licence: str | None = None) -> Timeline:
        """The soundtrack, from `start` seconds into it. Given `at` (0.1.4), a further song instead: it comes in `at`
        seconds into the cut, `crossfade` seconds of equal-power fade from the song before it, and plays until the
        next song or the end. `on="phrase"` (or "harmony", "bar", "beat") moves its entry so the crossfade is centred
        on the outgoing song's nearest phrase, harmony change, bar or beat, and a note says where it went. A further
        song is brought to the loudness of the first, as heard in the cut (by at most 12 dB, and `gain_db` on top),
        so a record made louder than another does not jump out of it; `match=False` leaves it as it is.
        `licence` (0.1.5) goes on the music cue sheet.

            >>> tl.song("first.wav").song("second.wav", at=42.0, crossfade=3.0, on="harmony")"""
        src = Path(source).expanduser().resolve()
        if not src.is_file():
            raise FileNotFoundError(f"{src} is not a file")
        if licence is not None and (not isinstance(licence, str) or len(licence) > 500):
            raise ValueError("licence must be text of at most 500 characters")
        song = Song(str(src), _num("song start", start, 0.0, MAX_AT), _num("gain_db", gain_db, -60.0, 24.0),
                    licence=licence)
        _check_song_start(song)
        if at is None:
            if crossfade or on:
                raise ValueError("crossfade and on are for a further song: give at= too")
            self.music = song
            return self
        if self.music is None:
            raise ValueError("a further song needs a first one: call song() without at= first")
        song.at = _num("song at", at, 0.0, MAX_AT, lo_open=True)
        song.fade = _num("crossfade", crossfade, 0.0, 30.0)
        song.match = bool(match)
        if on is not None:
            song.at = self._song_entry(song, on)
        if any(abs(s.at - song.at) < 0.05 for s in self.songs):
            raise ValueError(f"another song already comes in at {song.at:.2f} s")
        self.songs = sorted([*self.songs, song], key=lambda s: s.at)
        return self

    def layer(self, source, at: float = 0.0, seconds: float | None = None, *, x=0.5, y=0.5, scale=1.0, rotation=0.0,
              opacity=1.0, crop=(0.0, 0.0, 0.0, 0.0), blend: str = "normal", ease: str = "linear", steps: int = 1,
              offset: float = 0.0, name: str = "") -> Timeline:
        """A picture or clip over the cut (0.1.4), from `at` seconds for `seconds` (the clip's length, or to the end).
        Layers stack in the order they are added, each over the ones before, under the titles and captions, and are
        graded with the picture.

        - `x`, `y`: where its centre sits, as shares of the frame (0.5, 0.5 is the middle; beyond 0 or 1 is off frame).
        - `scale`: its width as a share of the frame's width. `rotation`: degrees clockwise. `opacity`: 0 to 1.
        - Any of those five can be keyframes `([times], [values])`, times from the layer's start, joined as `ease`
          says ("linear", "in", "out", "in out"). `steps=2` moves on twos, as animation does.
        - `crop`: shares cut from the left, top, right and bottom. `blend`: normal, screen, add, multiply, lighten,
          darken, overlay, soft light or difference, in 16-bit colour.

            >>> tl.layer("logo.png", 1.0, 5.0, x=0.88, y=0.12, scale=0.15, opacity=0.8)
            >>> tl.layer("sky.mov", 0.0, 8.0, blend="screen", opacity=([0, 2], [0, 1]))      # fade the flare in
            >>> tl.layer("paper.png", 0.0, 6.0, x=([0, 6], [0.5, 0.45]), steps=2, ease="in out")  # a slide on twos

        A layer changes what was filmed, so every one is listed in the manifest with its source and settings."""
        from . import _layers
        if len(self.layers) >= _layers.MAX_LAYERS:
            raise ValueError(f"a cut has at most {_layers.MAX_LAYERS} layers")
        src = Path(source).expanduser().resolve()
        if not src.is_file():
            raise FileNotFoundError(f"{src} is not a file")
        kind = _probe.kind_of(src, probe=True)
        if kind not in ("photo", "video"):
            raise ValueError(f"{src.name} is not a picture or a clip, so it cannot be a layer")
        still = kind == "photo"
        if seconds is None and not self.shots:
            raise ValueError("a layer with no seconds= runs to the end of the cut, and there are no shots yet: add "
                             "the shots first, or give seconds=")
        if seconds is None:
            if still:
                seconds = max(0.04, self.duration - at)
            else:
                dur = _probe.av_fields(src).get("dur_s") or 0.0
                seconds = max(0.04, min(dur - offset, self.duration - at))
        lay = _layers.check(_layers.Layer(str(src), at, seconds, offset, _key(x), _key(y), _key(scale),
                                          _key(rotation), _key(opacity), list(crop), blend, ease, steps, name, still))
        if lay.at >= self.duration and self.shots:
            self._note(notes_mod.Note(f"the layer {src.name} starts at {lay.at:.2f} s, after the cut's "
                                      f"{self.duration:.2f} s; it will not be seen", "layer.late", source=str(src)))
        self.layers.append(lay)
        return self

    def _song_entry(self, song: Song, on: str) -> float:
        """Where a further song comes in so its crossfade is centred on the outgoing song's nearest `on` point."""
        from . import sound
        grid_of = {"harmony": "phrase", "phrase": "phrase", "bar": "bar", "beat": "beat"}
        if on not in grid_of:
            raise ValueError(f"on is one of {', '.join(grid_of)}, not {on!r}")
        assert self.music is not None
        out: Song = max([self.music, *[s for s in self.songs if s.at < song.at]], key=lambda s: s.at)
        grid = getattr(sound.analyze(out.source), grid_of[on] + "s")
        centre = song.at + song.fade / 2
        here = [g - out.start + out.at for g in grid if g >= out.start]
        here = [h for h in here if h - song.fade / 2 > out.at]
        if not here:
            self._note(notes_mod.Note(f"{Path(out.source).name} has no {on} point after {out.at:.2f} s; "
                                      f"{Path(song.source).name} comes in at {song.at:.2f} s as asked", "song.entry"))
            return song.at
        best = min(here, key=lambda h: abs(h - centre))
        at = round(best - song.fade / 2, 3)
        self._note(notes_mod.Note(f"{Path(song.source).name} comes in at {at:.2f} s (asked {song.at:.2f}), so its "
                                  f"{song.fade:g} s crossfade is centred on {Path(out.source).name}'s {on} at "
                                  f"{best:.2f} s", "song.entry", at=at, asked=song.at))
        return at

    def narrate(self, source, *, at: float = 0.0, start: float = 0.0, seconds: float | None = None,
                gain_db: float = 0.0, subtitles: bool | str = False) -> Timeline:
        """Narration over the cut (0.1.3): a voice file played from `at` seconds into the cut, over whatever shots
        are there, at full level on the dialogue track (the centre speaker in 5.1). The song dips under it by
        theme.duck_db wherever the voice actually speaks (measured from the file, so pauses let the music back up).
        `subtitles=True` (or a language code such as "en") transcribes it on this machine with whisper.cpp and adds
        each line as a caption at the foot of the frame, timed to the voice; `tl.subtitles_plan("film.srt")` also
        writes them as a file. For captions as a file only, with the picture left clean, narrate without
        `subtitles` and write them with `nl.text.write_subtitles`.

            >>> tl.narrate("voice.m4a", at=1.0, subtitles=True)"""
        src = Path(source).expanduser().resolve()
        if not src.is_file():
            raise FileNotFoundError(f"{src} is not a file")
        info = _probe.av_fields(src)
        if info.get("acodec") is None:
            raise ValueError(f"{src.name} has no sound to narrate with")
        voice = check_voice(Voice(str(src), at, start, seconds, gain_db))
        at, start, seconds = voice.at, voice.start, voice.seconds
        dur = info.get("dur_s")
        if dur and start >= dur:
            raise ValueError(f"{src.name} is {dur:.1f} s long; it has nothing after {start:g} s")
        lines: list = []
        if subtitles:                               # transcribe first: if it fails, the timeline is unchanged
            from . import speech
            lang = subtitles if isinstance(subtitles, str) else "auto"
            segs = speech.transcribe(src, language=lang).segments
            end = start + (seconds if seconds is not None else float("inf"))
            for r in segs.itertuples():
                words = " ".join(str(r.text).split())
                if not words or r.end_s <= start or r.start_s >= end:
                    continue
                a = at + max(0.0, r.start_s - start)
                b = at + min(end, r.end_s) - start
                lines.append((round(a, 3), round(max(a + 0.3, b), 3), words))
        self.voices.append(voice)
        self.captions += lines
        return self

    def subtitles_plan(self, path, *, overwrite: bool = False):
        """A plan to write the narration's captions (from narrate(..., subtitles=True)) as SRT or WebVTT, by the
        extension; `.apply()` writes them. Like every plan it writes nothing until then (security review of 0.1.3:
        it used to write at once)."""
        import pandas as pd

        from .plan import Plan, Step
        from .text import write_subtitles
        if not self.captions:
            raise ValueError("there are no captions: narrate(..., subtitles=True) makes them from the voice")
        out = Path(path).expanduser().resolve()
        if out.suffix.lower() not in (".srt", ".vtt"):
            raise ValueError(f"captions are written as .srt or .vtt, not {out.suffix or 'a name without an extension'!r}")
        df = pd.DataFrame(self.captions, columns=["start_s", "end_s", "text"])
        return Plan(f"write {len(df)} captions to {out.name}", overwrite=overwrite,
                    steps=[Step(f"{len(df)} captions as {out.suffix[1:].upper()}", [str(out)], est_bytes=60 * len(df),
                                est_seconds=0.1, run=lambda: write_subtitles(df, out, overwrite=True))])

    def room(self, level_db: float | None = -18.0, *, room: str = "hall", tracks=("music", "effects")) -> Timeline:
        """A room in the rear speakers (0.1.3): the reverb of `tracks` sent to the surrounds only, `level_db` under
        the tracks themselves, so a 5.1 or 7.1 film surrounds the audience instead of playing from the front alone.
        Rooms are nl.dsp's ("small room", "room", "hall", "cathedral", "plate"). A stereo or mono mix has no rear
        speakers, so nothing is added there (a note says so). `room(None)` removes it.

            >>> tl.room(-16, room="hall")"""
        from . import dsp
        if level_db is None:
            self.ambience = None
            return self
        if room not in dsp.ROOMS:
            raise ValueError(f"no room called {room!r}; rooms are {', '.join(dsp.ROOMS)}")
        if isinstance(tracks, str) or not all(isinstance(t, str) and t for t in tracks) or not tracks:
            raise ValueError("tracks is a list of track names, such as [\"music\", \"effects\"]")
        self.ambience = {"level_db": _num("room level_db", level_db, -60.0, 0.0), "room": room,
                         "tracks": list(tracks)}
        return self

    def title(self, words: str, *, at: float | None = None, seconds: float | None = None, shot: int | None = None,
              **options) -> Timeline:
        """A title at `at` seconds into the cut (0.5 if not given), in the house style; options go to text.card.
        With `shot=n` it sits on shot n alone and follows the shot if snapping or edits move the cuts (a title
        that runs across a cut reads as a mistake): it fills the shot, or, given `at` or `seconds`, starts `at`
        seconds into the shot and lasts `seconds`, kept inside it (0.1.2; before, it always filled the shot)."""
        if shot is not None and not 1 <= shot <= len(self.shots):
            raise ValueError(f"there is no shot {shot}: shots are 1 to {len(self.shots)}")
        if not isinstance(words, str):
            raise ValueError(f"title words must be text, not {type(words).__name__}")
        within = shot is not None and (at is not None or seconds is not None)
        at = _num("title at", 0.5 if at is None else at, 0.0, MAX_AT)
        secs = _num("title seconds", pick(seconds, "title_seconds"), 0.0, MAX_SECONDS, lo_open=True)
        opts = _title_options(dict(options), self.size)
        from .text import check_fits
        check_fits(words, frame=self.size, **opts)          # refused now, not at render time
        self.titles.append(Title(words, at, secs, opts, shot, within))
        from . import _tala
        _tala.tihai_spans(self)                             # a note if it runs across a tihai (cut on the cycle)
        return self

    @property
    def duration(self) -> float:
        return float(sum(s.seconds for s in self.shots))

    def cuts(self) -> list[float]:
        """Times in the cut where one shot ends and the next begins."""
        return list(np.cumsum([s.seconds for s in self.shots])[:-1])

    def snap(self, to: str = "beat", *, tala: str | None = None, follow: str | None = None) -> Timeline:
        """Move every cut to the nearest beat, bar or phrase of the song, never making a shot shorter than
        theme.shortest_shot or longer than its clip allows. Needs a song.

        Hindustani music (0.1.4) cuts on its cycle instead: "sam" (a tihai's third landing wins over a nearer sam
        within one avartan), "khali", "tihai" (third landings only) or, for alaap and other music with no pulse,
        "nyas" (held notes, a resolved one preferred within 3 s; never even intervals). `tala` names the tala;
        without it the tala is heard, and while it is unsure the cuts stay where they are, with its question.
        `follow="voice"` keeps every cut out of a sung line or taan: only its landing is offered (0.1.4).
        `to="against"` cuts between the beats instead, so picture and music collide rather than agree (0.1.5)."""
        if self.music is None:
            raise ValueError("snap needs a song: call song() first")
        from . import _tala
        prefer, reach = np.zeros(0), 0.0
        if to in _tala.SNAPS:
            self._tala = tala
            grid, prefer, reach, why = _tala.snap_grid(self, to, tala)
        elif to == "against":                         # midway between beats: montage as collision (0.1.5, #12)
            beats, any_beats = self._heard("beat", follow)
            grid = (beats[:-1] + beats[1:]) / 2 if len(beats) > 1 else np.zeros(0)
            why = "no steady beat was found in it" if not any_beats else "it has too few beats"
        else:
            grid, any_beats = self._heard(to, follow)
            why = "no steady beat was found in it" if not any_beats else f"it has no {to}s after {self.music.start:.1f} s"
        if len(grid) == 0:
            self._note(f"cuts left where they were: {why}")
            return self

        def nearest(ok: np.ndarray, want: float) -> float:   # the strongest point in reach, else the nearest
            strong = ok[np.isin(ok, prefer) & (np.abs(ok - want) <= reach)]
            pool = strong if len(strong) else ok
            return float(pool[np.argmin(np.abs(pool - want))])
        shortest = get().shortest_shot
        t, moved, stayed = 0.0, 0, []

        def within(s, want: float) -> np.ndarray:
            # a cut moves at most half its shot, and at least 2 s: farther, the music is not worth the picture (a
            # sitar with no change for 12 s stretched a 6 s still to 18 s, making the Indo-Gothic film)
            far = max(2.0, 0.5 * s.seconds)
            return grid[(grid >= t + shortest) & (grid <= t + s.seconds + self._room(s)) & (np.abs(grid - want) <= far)]
        # the ending's black, the disclosure card and the cut end() put on the cadence stay where they are (snapping
        # again after an edit moved them; found in review)
        ids = [s.id for s in self.shots]
        fixed = {k for k, i in enumerate(ids) if i in ("ending", "disclosure")} | \
            {k - 1 for k, i in enumerate(ids) if i == "ending" and self.ending is not None}
        for k, s in enumerate(self.shots):
            if k in fixed:
                t += s.seconds
                continue
            want = t + s.seconds              # the last shot ends on a point too, so the song can resolve with it
            ok = within(s, want)
            if len(ok):
                s.seconds = nearest(ok, want) - t
                moved += 1
            elif s is not self.shots[-1]:
                stayed.append(want)
            t += s.seconds
        if not moved:      # it had changed nothing without a word (found making the Indo-Gothic film, 0.1.4)
            self._note(f"cuts left where they were: no {to} point is within reach of any cut (the song's {to} "
                       f"points are at {', '.join(f'{x:.1f}' for x in grid[:6])} s"
                       f"{', ...' if len(grid) > 6 else ''}; the cut runs to {self.duration:.1f} s)")
            return self
        if stayed:
            self._note(f"{len(stayed)} cut{' was' if len(stayed) == 1 else 's were'} left where {'it' if len(stayed) == 1 else 'they'} "
                       f"{'was' if len(stayed) == 1 else 'were'}, with no {to} point near enough to move to: at "
                       f"{', '.join(f'{x:.1f}' for x in stayed[:6])} s{', ...' if len(stayed) > 6 else ''}")
        self.snapped = to
        if to in _tala.SNAPS:
            _tala.tihai_spans(self)
        return self

    def _heard(self, kind: str, follow: str | None = None) -> tuple[np.ndarray, bool]:
        """The song's `kind` points ("beat", "bar", "phrase", "drop") in cut time, and whether any song has a beat.
        Each song offers its points while it is the one heard: from the middle of its own crossfade in to the
        middle of the next one's (0.1.4: with several songs, cuts under the second followed the first)."""
        from . import sound
        assert self.music is not None
        playing = [self.music, *sorted(self.songs, key=lambda s: s.at)]
        pts, any_beats = [], False
        for i, so in enumerate(playing):
            m = sound.analyze(so.source, follow=follow)
            any_beats = any_beats or bool(m.beats)
            lo = so.at + so.fade / 2 if i else 0.0
            hi = playing[i + 1].at + playing[i + 1].fade / 2 if i + 1 < len(playing) else float("inf")
            at = np.array({"beat": m.beats, "bar": m.bars, "phrase": m.phrases, "drop": m.drops}[kind]) - so.start + so.at
            pts.append(at[(at > lo) & (at < hi)])
        grid = np.sort(np.concatenate(pts)) if pts else np.zeros(0)
        return grid[grid > 0], any_beats

    def pace(self, base: float = 2.0, *, spread: float = 0.45, busy_weight: float = 0.5) -> Timeline:
        """Let shot lengths breathe with the song: longer holds where it is quiet and sparse, quicker cuts
        where it is loud and busy (many hits), around `base` seconds (from base/1.8 to base*1.8). `spread`
        sets how strongly the song counts; `busy_weight` how much busyness counts against loudness (0 to 1).
        Call before snap(). Needs a song; clips never run past their end."""
        if self.music is None:
            raise ValueError("pace needs a song: call song() first")
        from . import sound
        m = sound.analyze(self.music.source)
        tc, db = m.curve.t_s.to_numpy(), m.curve.db.to_numpy()
        ok = np.isfinite(db) & (db > db.max() - 40)       # ignore silence when finding the song's middle

        def zscore(x):
            mid = float(np.median(x[ok])) if ok.any() else 0.0
            q = np.percentile(x[ok], [25, 75]) if ok.any() else np.array([mid - 1, mid + 1])
            return (x - mid) / max(float(q[1] - q[0]), 1e-6 if x is not db else 1.0)
        z = zscore(db)
        if "busy" in m.curve and busy_weight > 0:
            z = (1 - busy_weight) * z + busy_weight * np.clip(zscore(m.curve.busy.to_numpy(float)), -3, 3)
        t = 0.0
        for s in self.shots:
            here = float(np.interp(self.music.start + t + base / 2, tc, z))
            want = base * float(np.clip(np.exp(-spread * here), 1 / 1.8, 1.8))
            if not s.still:
                want = min(want, s.seconds + self._room(s))
            s.seconds = round(want, 3)
            t += s.seconds
        return self

    def hold(self, shot: int, *, koma: int | None = None, seconds: float | None = None, until: str | None = None,
             why: str | None = None) -> Timeline:
        """Declare a hold (ma, 0.1.5): shot `shot` (1 = the first) runs `koma` frames, `seconds`, or `until="spent"`,
        until its movement and sound die down. The critic then leaves a frozen picture inside it alone, and `why`
        (or a plain description) is kept with the shot and saved.

            >>> tl.hold(3, koma=48)                    # two seconds at 24 fps, on purpose
            >>> tl.hold(5, until="spent")"""
        from . import _holds
        return _holds.hold(self, shot, koma=koma, seconds=seconds, until=until, why=why)

    def breathe(self) -> Timeline:
        """Hold every clip until its movement and sound are spent (stills and declared holds keep their length)."""
        from . import _holds
        return _holds.breathe(self)

    def reveal(self, shot: int, *, before: int = 2, quicken: float = 0.6, why: str | None = None) -> Timeline:
        """A page turn: the `before` shots ahead of shot `shot` quicken (to `quicken` of their length) and the reveal
        holds for the time saved, so the film keeps its length."""
        from . import _holds
        return _holds.reveal(self, shot, before=before, quicken=quicken, why=why)

    def rhythm(self):
        """The cut's rhythm as a table: each shot's start and length beside the song's energy there (0 to 1), and
        whether it is a declared hold. Needs a song."""
        from . import _holds
        return _holds.rhythm(self)

    def intensity(self, curve, *, calm: float = 1.6, tense: float = 0.5) -> Timeline:
        """Follow a drawn intensity curve, `[times, values]` with values from 0 (calm) to 1 (tense): shots lengthen
        where it is calm (up to `calm` times) and quicken where it is tense (down to `tense` times). Declared holds
        stay. A note says where a clip is too short to hold as the curve asks. (Shot lengths only, for now.)

            >>> tl.intensity([[0, 30, 60], [0.2, 0.9, 0.1]])"""
        from . import _holds
        return _holds.intensity(self, curve, calm=calm, tense=tense)

    def prelap(self, shot: int | None = None, seconds: float = 0.5):
        """J cuts (0.1.5). With no shot: a list of proposals, `{"shot", "seconds", "why"}`, for clips whose sound can
        start before their picture; nothing changes. With a shot: its sound leads its picture by `seconds`.

            >>> tl.prelap()                  # what could lead, and why
            >>> tl.prelap(4, seconds=0.6)    # apply one"""
        from . import _soundlead
        return _soundlead.prelap(self, shot, seconds)

    def cut_sound(self, at: float | None = None, seconds: float | None = None, *, to: str = "silence",
                  before: int | None = None, frames: int = 3, tracks=None) -> Timeline:
        """Chosen silence (0.1.5): every sound track drops to silence from `at` for `seconds`, or with to="room tone"
        the clips' own sound stays, low. `before=n` silences the `frames` frames just before shot n, so its impact
        lands out of quiet. Written as volume automation, kept with what is already there.

            >>> tl.cut_sound(at=41.0, seconds=1.2)
            >>> tl.cut_sound(before=9, frames=4)"""
        from . import _soundlead
        return _soundlead.cut_sound(self, at, seconds, to=to, before=before, frames=frames, tracks=tracks)

    def best_moments(self, *, faces: bool = False) -> Timeline:
        """Start each clip at its best stretch for its length (nl.scoring: sharp, well exposed, steady,
        and with faces=True, faces in view), away from the wobble at a clip's start and end. Shot lengths
        and cuts do not change."""
        from . import scoring
        moved = []
        for s in self.shots:
            if not s.still:
                t0, _ = scoring.best_moment(s.source, s.seconds, faces=faces)
                if abs(t0 - s.start) > 0.01:
                    moved.append(f"{Path(s.source).name} at {t0:.2f} s")
                s.start = t0
        if moved:
            self._note("best moments: started " + ", ".join(moved[:5]) + (f" and {len(moved) - 5} more" if len(moved) > 5 else "")
                       + " (sharpest, best exposed, steadiest stretch)")
        return self

    def _song_runs_out(self) -> tuple[float, str] | None:
        """Where the song ends inside the cut, with a sentence, when it ends more than a second before the cut
        does: the rest would be near silent (newcomer re-test 2)."""
        if self.music is None:
            return None
        from . import _probe
        last = [self.music, *[s for s in self.songs if s.at < self.duration]][-1]   # the song heard at the end:
        begins = last.at if last is not self.music else 0.0                         # the first had ended in time
        try:                                                                         # under a later one (audit)
            song_len = _probe.av_fields(Path(last.source)).get("dur_s") or 0.0
        except Exception:
            return None
        left = begins + song_len - last.start
        if not song_len or left >= self.duration - 1.0:
            return None
        return max(0.0, left), (f"the song ends {left:.1f} s into the {self.duration:.1f} s cut ({Path(last.source).name}"
                                f" starts at {last.start:g} s of {song_len:.1f} s); start it earlier or shorten the "
                                f"cut")

    def end(self, on: str = "cadence", *, tail: float = 3.0, reach: float = 4.0) -> Timeline:
        """End the film where the music resolves (0.1.4): the picture cuts to black on the song's strongest
        cadence near the cut's end (the harmony arriving home, best from the dominant; over a drone, the return to
        the tonic), and the music rings on over `tail` seconds of black, fading as it goes. The last shot moves by
        at most `reach` seconds either way, never shorter than theme.shortest_shot nor past its clip; a disclosure
        card stays last. Calling it again replaces the ending. A note says where it ended, from which point, and
        how strong the cadence was; with none near, nothing moves and a note says so.

            >>> tl.song("piano.wav").end(on="cadence")"""
        from . import _cadence, cache, sound
        if on not in ("cadence", "tonic"):
            raise ValueError(f"on is cadence or tonic, not {on!r}")
        tail = _num("tail", tail, 0.0, 30.0)
        reach = _num("reach", reach, 0.5, 30.0)
        if self.music is None:
            raise ValueError("end(on=...) needs a song: call song() first")
        card = self.shots.pop() if self.shots and self.shots[-1].id == "disclosure" else None
        was, old_tail = self.ending, None
        if self.ending is not None and self.shots and self.shots[-1].id == "ending":
            old_tail = self.shots.pop()                         # the black tail is replaced, never stacked
        self.ending = None
        try:
            if not self.shots:
                raise ValueError("end(on=...) needs shots to end")
            last = self.shots[-1]
            t0 = self.duration - last.seconds
            song = max([self.music, *[s for s in self.songs if s.at < self.duration]], key=lambda s: s.at)
            offset = song.start - song.at if song is not self.music else self.music.start
            m = sound.analyze(song.source)
            points = sorted(set(m.phrases) | set(m.bars))
            lo = max(t0 + get().shortest_shot, self.duration - reach)
            hi = min(t0 + last.seconds + self._room(last), self.duration + reach)
            near = [p - offset for p in points if lo <= p - offset <= hi]
            scored = _cadence.cadences(song.source, [p + offset for p in near]) if near else []
            if not scored:
                if old_tail is not None:                        # nothing moves: the earlier ending stays as it was
                    self.shots.append(old_tail)
                    self.ending = was
                self._note(notes_mod.Note(f"no cadence within {reach:g} s of the end ({self.duration:.2f} s): the "
                                          f"ending is left where it was", "end.none"))
                return self
            at_song, score = scored[0]
            at = round(at_song - offset, 3)
            asked = self.duration
            last.seconds = round(at - t0, 6)
            if tail > 0:
                png = cache.root() / "cards" / f"black-{self.size[0]}x{self.size[1]}.png"
                if not png.is_file():
                    from PIL import Image
                    png.parent.mkdir(parents=True, exist_ok=True)
                    Image.new("RGB", self.size, (0, 0, 0)).save(png)
                self.shots.append(Shot(str(png), 0.0, tail, still=True, sound=False, id="ending"))
            self.ending = {"on": on, "at": at, "tail": tail, "score": score}
            sure = "a clear" if score >= 1.0 else "a weak" if score < 0.6 else "a"
            moved = f"moved from {asked:.2f} s; " if abs(at - asked) >= 0.005 else "where it already ended; "
            self._note(notes_mod.Note(f"the film ends on {sure} cadence at {at:.2f} s ({moved}"
                                      f"{_cadence.tonic_name(song.source)}, score {score:.2f}), then {tail:g} s of "
                                      f"black while the music rings on", "end.cadence", at=at, was=asked,
                                      score=score, tail=tail))
            return self
        finally:
            if card is not None:
                self.shots.append(card)

    # ------------------------------------------------------------ editing (0.1.4; see _edit)

    def remove(self, *shots: int) -> Timeline:
        """Take shots out of the cut (1 for the first). Titles on them, and sounds, narration and volume keyframes
        that sat on their picture, go with them, each named in a note; the shots after close up.

            >>> tl.remove(4)                       # drop shot 4
            >>> tl.remove(2, 7)"""
        from . import _edit
        _edit.remove(self, shots)
        return self

    def move(self, shot: int, to: int) -> Timeline:
        """Move a shot to another place in the order; everything on it goes with it. `tl.move(9, to=2)`."""
        from . import _edit
        _edit.move(self, shot, to)
        return self

    def swap(self, a: int, b: int) -> Timeline:
        """Swap two shots, each taking what sits on it along. `tl.swap(3, 8)`."""
        from . import _edit
        _edit.swap(self, a, b)
        return self

    def trim(self, shot: int, *, head: float = 0.0, tail: float = 0.0, seconds: float | None = None) -> Timeline:
        """Tighten or open up a shot. `head` takes seconds off its start (negative opens it earlier, as far as the
        clip has picture), `tail` off its end (negative lets it run on), or `seconds` sets its length. A clip never
        runs past its own end. What sat on trimmed picture goes, with a note; the rest of the cut closes up or
        moves along.

            >>> tl.trim(7, tail=0.5)               # half a second off the end of shot 7
            >>> tl.trim(3, head=-0.4)              # shot 3 starts 0.4 s earlier in its clip"""
        from . import _edit
        _edit.trim(self, shot, head=head, tail=tail, seconds=seconds)
        return self

    def split(self, shot: int, at: float) -> Timeline:
        """Cut a shot in two, `at` seconds into it; titles on it stay on the first part. `tl.split(5, at=1.2)`."""
        from . import _edit
        _edit.split(self, shot, at)
        return self

    def replace(self, shot: int, source, *, start: float = 0.0, seconds: float | None = None, **add) -> Timeline:
        """Put another picture in a shot's place, the same length unless told, keeping what sits on it (titles,
        sounds, dissolves). Any `add` option (sound, voice, lut, lead, tail) applies to the new shot.

            >>> tl.replace(8, "cliff.mp4", start=12.0)"""
        from . import _edit
        _edit.replace(self, shot, source, start=start, seconds=seconds, **add)
        return self

    def insert(self, source, *, before: int | None = None, **add) -> Timeline:
        """Add a shot before shot `before` (at the end when not given); the shots after it move along.
        Takes `add`'s options. `tl.insert("wave.jpg", before=3, seconds=2)`."""
        from . import _edit
        _edit.insert(self, source, before=before, **add)
        return self

    def cut_words(self, transcript, keep, *, protect_pauses: bool = True, max_pause: float = 0.4,
                  long_pause: float = 0.7, sound: bool = True) -> Timeline:
        """Cut speech by its words (0.1.4): each run of kept words becomes a shot of the transcribed clip, its
        sound the voice, added to the end of the cut. `transcript` is `nl.speech.transcribe(clip, words=True)`;
        `keep` lists the runs as (first, last) word numbers, counted from 0 and inclusive.

        `protect_pauses` lets each cut fall inside the silence around the kept words, up to `max_pause` seconds of
        it, so the speech keeps its breath instead of being clipped to the word. A pause the edit removes that was
        longer than `long_pause` is named in a note, since a removed hesitation changes how someone sounds.

            >>> t = nl.speech.transcribe("interview.mp4", words=True)
            >>> t.segments.head(12)                                   # word numbers, times and words
            >>> tl.cut_words(t, keep=[(0, 11), (30, 52)])"""
        from . import _edit
        _edit.cut_words(self, transcript, keep, protect_pauses=protect_pauses, max_pause=max_pause,
                        long_pause=long_pause, sound=sound)
        return self

    def diff(self, other: Timeline):
        """What changed from this cut to `other`, shot by shot: removed, added, moved, trimmed, replaced, split,
        and titles and the song. `print(old.diff(tl))` reads like an editor's notes; `.table` and `to_dict()` are for
        code and agents. Keep a copy before editing to compare: `old = tl.copy()`."""
        from . import _edit
        return _edit.Diff(self, other)

    @property
    def notes(self) -> list:
        """What building and the last render had to compromise on, in words (each a `nl.notes.Note`). A note
        accepted with `tl.accept` is not here: it is in `tl.silenced`, with its reason."""
        return self._notes

    @notes.setter
    def notes(self, items) -> None:
        if items is getattr(self, "_notes", None):          # tl.notes += [...] hands the same list back: keep it,
            return                                          # since a plan may hold it (plan.notes is tl.notes)
        self._notes = notes_mod.NoteList(lambda: self.accepted, items or ())

    @property
    def silenced(self) -> list[dict]:
        """The notes held back by `tl.accept`, each with its kind, words and the reason given."""
        return list(self._notes.silenced)

    def altered(self) -> list[str]:
        """Every way this cut changes what was filmed, in words (0.1.4): the grade and shot LUTs, crops and the
        letterbox, motion on stills, sound effects, pauses taken out of speech, layers and made sounds. Nothing
        here happens unless asked, by you or by the theme or recipe you chose; the manifest lists it all."""
        from .theme import get
        out = []
        look, bars = self._grading()
        if look is not None:
            out.append(f"graded: the {look.look} look" + (f" with {Path(look.lut).name}" if look.lut else "") +
                       (f" at {look.strength:.0%}" if look.strength < 1 else ""))
        luts = [i for i, s in enumerate(self.shots, 1) if s.lut]
        if luts:
            out.append(f"a LUT of their own on shot(s) {', '.join(map(str, luts[:10]))}")
        if bars:
            out.append(f"letterboxed to {bars}")
        th = get()
        if th.fit in ("cover", "smart"):
            out.append(f"shots of another shape cropped to fill the frame (fit={th.fit})")
        if th.still_motion == "push" and any(s.still for s in self.shots):
            out.append("a slow push-in on stills")
        if th.trim_borders and any(s.still for s in self.shots):
            out.append("plain borders trimmed from stills")
        for track, names in self.sound_effects.items():
            out.append(f"{track} sound through {', '.join(names)}")
        for track_, fx in (("dialogue", th.dialogue_effects), ("music", th.music_effects)):
            if fx and track_ not in self.sound_effects:
                out.append(f"{track_} sound through {', '.join(map(str, fx))} (the theme)")
        cut = [e for e in self.edits if notes_mod.kind_of(e) in ("edit.cut_words", "edit.pause_removed")]
        if cut:
            out.append(f"speech cut by its words {len(cut)} time(s): words or pauses taken out")
        if self.layers:
            out.append(f"{len(self.layers)} picture layer(s) over what was filmed")
        made = self._not_filmed()
        out += [m for m in made if m.startswith(("sound at", "and "))]
        return out

    def removed(self, track: str = "dialogue"):
        """What the effects on one of the cut's sound tracks take away (0.1.4): a `dsp.Removed` to listen to
        (`tl.removed("dialogue").plan("removed.wav").apply()`), with the share of the sound that went and where,
        so a gate that ate the breaths or a voice setting that reshaped a drone is heard, not trusted."""
        from . import _render
        self._sound_track(track)
        return _render.build_bus(self).removed(track)

    def _not_filmed(self, extra=()) -> list[str]:
        """What in this cut was made, not filmed: made sounds, picture layers, and the lines the person adds."""
        from .sfx import GENERATED
        lines = []
        made = [c for c in self.cues if (c.credit or "").startswith(GENERATED)]
        for c in made[:6]:
            lines.append(f"sound at {c.at:.0f} s: {c.credit[len(GENERATED):][:70]}")   # type: ignore[index]
        if len(made) > 6:
            lines.append(f"and {len(made) - 6} more made sounds")
        named = list(dict.fromkeys(x.name for x in self.layers if x.name))     # each name once
        if named and len(named) <= 6:            # a named layer says what it is, said once, not once a line
            joined = "laid over the picture: " + "; ".join(named)
            lines += [joined] if len(joined) <= 110 else ["laid over the picture:", *named]
            rest = sum(1 for x in self.layers if not x.name)
            if rest:
                lines.append(f"and {rest} more picture layer{'s' if rest > 1 else ''}")
        elif self.layers:
            n = len(self.layers)
            lines.append(f"{n} picture layer{'s' if n > 1 else ''} laid over the picture")
        return lines + [str(e) for e in extra]

    def disclose(self, *extra: str, seconds: float | None = None) -> Timeline:
        """End the film with a card saying what in it was made, not filmed (0.1.4): every made sound (its model and
        prompt), the picture layers, and any lines you add for what niveuler cannot know, such as a synthesised
        voice or a restored photograph. It holds long enough to read (a second for every two and a half words, and
        a second and a half more, 4 s at least) unless `seconds` is given. The card is the last shot; calling
        disclose() again replaces it, and a
        render notes when the cut has changed since, so the card is never out of date unnoticed. The manifest
        carries the same lines.

            >>> tl.disclose("the narration is a synthesised voice", "photos restored from prints")"""
        from . import cache, text
        for e in extra:
            if not isinstance(e, str) or not e.strip() or len(e) > 120:
                raise ValueError("each line to disclose is text of 1 to 120 characters")
        if len(extra) > 8:
            raise ValueError("an end card holds at most 8 lines of your own")
        if seconds is not None:
            seconds = _num("seconds", seconds, 1.0, 30.0)
        if self.disclosure is not None and self.shots and self.shots[-1].id == "disclosure":
            self.shots.pop()                                    # the card is replaced, never stacked
        lines = self._not_filmed(extra)
        if not lines:
            self.disclosure = None
            self._note(notes_mod.Note("nothing to disclose: no made sounds or layers, and no lines given", "disclose.none"))
            return self
        words = "\n".join(["Made, not filmed", *lines])
        read = max(4.0, round(len(words.split()) / 2.5 + 1.5, 1))       # Gene: 50 words in 4 s could not be read
        if seconds is None:
            seconds = min(30.0, read)
        elif seconds < read - 0.5:
            self._note(notes_mod.Note(f"the end card holds {seconds:g} s; its {len(words.split())} words take about "
                                      f"{read:g} s to read", "disclose.short"))
        import hashlib
        key = hashlib.sha256(f"{words}{self.size}".encode()).hexdigest()[:16]
        png = cache.root() / "cards" / f"disclosure-{key}.png"
        if not png.is_file():
            from PIL import Image
            png.parent.mkdir(parents=True, exist_ok=True)
            img = Image.new("RGBA", self.size, (0, 0, 0, 255))
            card = None
            for size in range(max(12, int(min(self.size) * 0.06)), 9, -1):    # the largest size that fits
                try:
                    card = text.card(words, frame=self.size, position="center", size=size)
                    break
                except ValueError:
                    continue
            if card is None:
                raise ValueError(f"the end card's {len(lines) + 1} lines do not fit a {self.size[0]}x{self.size[1]} "
                                 f"frame even at 10 px: give fewer or shorter lines")
            img.alpha_composite(card)
            img.convert("RGB").save(png)
        self.shots.append(Shot(str(png), 0.0, seconds, still=True, sound=False, id="disclosure"))
        self.disclosure = {"lines": lines, "extra": list(extra), "seconds": seconds}
        return self

    def nudge(self, cut: int, *, frames: int | None = None, koma=None, sheet: int = 24) -> Timeline:
        """Move a cut by whole frames, or by seconds+koma at a timesheet's rate (0.1.4): the shot before it grows by
        what the shot after it gives up (a roll), so nothing else moves. Both shots then end on exact frames of the
        film's rate, so the cut never drifts a frame from adding up seconds.

            >>> tl.nudge(3, frames=-2)                       # two frames earlier
            >>> tl.nudge(3, koma="0+6")                      # six koma later, on a 24 a second sheet

        Koma at a sheet's rate that do not land on the film's frames move the nearest whole frame, with a note."""
        from . import _edit
        _edit.nudge(self, cut, frames=frames, koma=koma, sheet=sheet)
        return self

    def cut_frames(self) -> list[int]:
        """Each cut as a whole frame number of the film at its exact rate (0.1.4), cut 1 first."""
        from . import _edit
        return _edit.cut_frames(self)

    def accept(self, note, why: str) -> Timeline:
        """Accept a note with a reason (0.1.4): the critic objects, and never forbids. `note` is a note itself
        (that note, by its words), a kind such as "layer.safe" (every note of that kind; "layer." for the family),
        or "review.<kind>" for an issue `tl.check` finds ("review.flash"). Accepted notes leave `tl.notes` for
        `tl.silenced`, with the reason; both are saved with the timeline and written in the manifest.

            >>> tl.accept("layer.safe", "the logo sits in the corner on purpose")
            >>> tl.accept(tl.notes[0], "the repeat is the joke")"""
        if not isinstance(why, str) or not why.strip() or len(why) > 500:
            raise ValueError("say why, in up to 500 characters: an accepted note keeps its reason")
        if isinstance(note, str) and note.startswith("review.") and not notes_mod.KIND.fullmatch(note.rstrip(".")) \
                and len(note) < 80:
            note = notes_mod.review_kind(note[len("review."):])     # "review.song ends", as the review prints it
        if isinstance(note, str) and notes_mod.kind_of(note) == notes_mod.PLAIN and \
                (notes_mod.KIND.fullmatch(note.rstrip(".")) or (note.endswith(".") and note[:-1].isidentifier())):
            rule = {"match": note, "by": "kind", "why": why.strip()}
        elif isinstance(note, str) and note:
            rule = {"match": str(note)[:2000], "by": "words", "why": why.strip()}
        else:
            raise ValueError("accept a note, a kind such as \"layer.safe\", or \"review.<kind>\"")
        self.accepted = [r for r in self.accepted if r["match"] != rule["match"]] + [rule]
        if len(self.accepted) > 500:
            raise ValueError("a cut keeps at most 500 accepted notes")
        self._notes.refilter()
        return self

    def _note(self, words: str) -> None:
        """A note from building the timeline: shown now and kept in every later plan."""
        self._kept.append(words)
        self.notes.append(words)

    def manifest(self, film=None, *, name: str = "cut", preset: str = ""):
        """The cut's written record: every shot and the song by content fingerprint, and the rendered `film`
        with its checksum, so `nl.Manifest.load(path).verify()` (or the agents' `verify` tool) can later tell
        whether the film was changed or re-exported. Save it with `.save(path)`."""
        from .catalog import sha256
        from .manifest import Manifest
        m = Manifest(name)
        at = 0.0
        for s in self.shots:
            m.add_shot({"id": sha256(Path(s.source)), "path": s.source}, at_s=at, in_s=0.0 if s.still else s.start,
                       out_s=s.seconds if s.still else s.start + s.seconds)
            at += s.seconds
        if self.music is not None:
            m.add_shot({"id": sha256(Path(self.music.source)), "path": self.music.source}, at_s=0.0,
                       in_s=self.music.start, out_s=self.music.start + self.duration, track="sound")
        for so in self.songs:                           # further songs, each from where it comes in (0.1.4)
            m.add_shot({"id": sha256(Path(so.source)), "path": so.source}, at_s=so.at, in_s=so.start, track="sound",
                       recipe={"crossfade_s": so.fade, "gain_db": so.gain_db})
        m.altered = self.altered()   # nothing changes what was filmed without an entry here (0.1.4, D81)
        if self.vow is not None:     # what the maker vowed, and whether the cut kept it (0.1.5, #9)
            m.vow = self.vow.check(self, self.vow_reasons)._fields()
        if self.consent is not None:
            m.consent = self.consent.records(self, m)
        from . import masks  # each cut-out's record travels in its PNG (0.1.5, #18)
        m.masks = masks.records_of([x.source for x in self.layers] + [s.source for s in self.shots])
        if self.disclosure:   # what the end card says was made, not filmed (0.1.4)
            m.notes = "made, not filmed: " + "; ".join(self.disclosure["lines"])
        if self.accepted:   # what the critic said and the person accepted, with why (0.1.4)
            m.accepted = [dict(r) for r in self.accepted]
        for x in self.layers:   # nothing changes what was filmed without an entry here (0.1.4, the anime review)
            m.add_shot({"id": sha256(Path(x.source)), "path": x.source}, at_s=x.at, in_s=0.0 if x.still else x.offset,
                       out_s=x.seconds if x.still else x.offset + x.seconds, track="layer",
                       recipe={k: v for k, v in asdict(x).items() if k not in ("source", "at", "seconds", "offset")},
                       note=f"a layer ({x.blend}) over the picture" + (f": {x.name}" if x.name else ""))
        if film is not None:
            m.add_output(Path(film).expanduser(), preset=preset)
        return m

    def dissolve(self, cuts=None, *, on: str | None = None, seconds: float = 0.6) -> Timeline:
        """Soften chosen cuts into cross-dissolves centred on the cut, so the cut's beat and the length
        of the film stay the same. `cuts` are cut numbers (1 = between shots 1 and 2); `on="phrase"`
        picks the cuts that fall on the song's phrase changes, where an editor would let one image melt
        into the next; every other cut stays hard. One of the two is needed: with neither, nothing would change,
        so it is refused. A dissolve is never longer than 40% of either shot."""
        if cuts is None and on is None:   # it did nothing, silently: Moonlight cut hard for two releases (0.1.3)
            raise ValueError("dissolve() needs cuts or on=: dissolve(on=\"phrase\") melts the cuts on the song's "
                             "phrase changes, dissolve([1, 3]) chosen cuts, dissolve(range(1, len(tl.shots))) every cut")
        chosen = set(cuts or [])
        if isinstance(cuts, str):   # dissolve("phrase") is an easy guess (newcomer re-test 4)
            raise ValueError(f"dissolve({cuts!r}): pass on={cuts!r} to pick cuts from the song, or cut numbers "
                             f"such as dissolve([1, 3])")
        if on is not None:
            if self.music is None:
                raise ValueError("dissolve(on=...) needs a song")
            if on not in ("phrase", "drop", "bar"):
                raise ValueError(f"on is phrase, drop or bar, not {on!r}")
            marks, _ = self._heard(on)                  # whichever song is heard at each cut (0.1.4)
            for i, c in enumerate(self.cuts(), 1):
                if len(marks) and np.min(np.abs(marks - c)) < 0.15:
                    chosen.add(i)
            if not chosen:   # say so rather than return quietly unchanged (newcomer test 4)
                inside = [float(x) for x in marks if 0 < x < self.duration]
                self._note(f"no dissolves: no cut falls on a {on} change" + (
                    f" (the song's {on} changes in this cut are at {', '.join(f'{x:.1f}' for x in inside[:5])} s)"
                    if inside else f" (the song has none inside this {self.duration:.1f} s cut)"))
        from . import _tala
        chosen -= _tala.tihai_spans(self, cuts=chosen, asked=set(cuts or []))   # none across a tihai unless asked
        for i in sorted(chosen):
            if not 1 <= i < len(self.shots):
                raise ValueError(f"there is no cut {i}: cuts are 1 to {len(self.shots) - 1}")
            a, b = self.shots[i - 1], self.shots[i]
            self.dissolves[i] = round(min(seconds, 0.4 * a.seconds, 0.4 * b.seconds), 3)
        return self

    def _room(self, s: Shot, *, scaled: bool = True) -> float:
        """How much longer this shot could run, in the film's seconds (or, with scaled=False, the clip's: they differ
        when the shot plays at another speed)."""
        if s.still or s.freeze:
            return 10.0
        from .effects import _video_info
        left = max(0.0, _video_info(Path(s.source))["dur"] - s.start - s.seconds * s.speed)
        return left / s.speed if scaled else left

    def speed(self, shot: int, factor: float, *, reverse: bool = False, performance: bool = False,
              to: float | None = None, sound: str = "muted") -> Timeline:
        """Play shot `shot` (1-based) at `factor` times its speed, keeping its length in the film: 2 shows twice as
        much of the clip, 0.5 half as much, slowed (0.1.5). `reverse=True` plays it backwards. `to`: a ramp, the
        speed easing in a straight line from `factor` at the first frame to `to` at the last. `sound`: "muted" (the
        default, with a note) or "pitch kept", the clip's own sound stretched to match with its pitch unchanged (not
        for ramps or reverse). A shot marked as a voice is a performance, and is not changed unless
        `performance=True` says so. Not yet: timing the change to the music."""
        if sound not in ("muted", "pitch kept"):
            raise ValueError(f'sound is "muted" or "pitch kept", not {sound!r}')
        if to is not None and not 0.1 <= float(to) <= 8:
            raise ValueError(f"to (the ramp's last speed) must be from 0.1 to 8, not {to!r}")
        if sound == "pitch kept" and (reverse or to is not None):
            raise ValueError('sound="pitch kept" is for a steady speed forwards; mute the sound for a ramp or reverse')
        from ._holds import _shot
        s = _shot(self, shot)
        factor = float(factor)
        if not 0.1 <= factor <= 8:
            raise ValueError(f"speed must be from 0.1 to 8, not {factor:g}")
        if s.still or s.freeze:
            raise ValueError(f"shot {shot} is a still picture: it has no speed")
        if s.voice and not performance:
            raise ValueError(f"shot {shot} is someone's performance (a voice): changing its speed changes what "
                             f"they did; pass performance=True if that is meant")
        from .effects import _video_info
        have = _video_info(Path(s.source))["dur"] - s.start
        mean = (factor + float(to)) / 2 if to is not None else factor        # a straight ramp uses its mean speed
        if s.seconds * mean > have + 1e-3:
            raise ValueError(f"shot {shot} at {mean:g}x needs {s.seconds * mean:.2f} s of clip from "
                             f"{s.start:.2f} s, and the clip has {max(0.0, have):.2f} s there: start it earlier, "
                             f"shorten the shot or lower the speed")
        s.speed, s.reverse = factor, bool(reverse)
        s.speed_to = float(to) if to is not None else 0.0
        s.keep_pitch = sound == "pitch kept"
        return self

    def cue(self, name: str, *, on: str, frames: int = 0, kind: str = "cue") -> Timeline:
        """A cue anchored to something in the film (0.1.5): `on` is "shot N", "shot N end", "bar N", "beat N",
        "word W" (in the captions) or "t SECONDS"; `frames` moves it earlier (negative) or later. Its time is worked
        out when asked, so it follows the edit. kind="chapter" marks a chapter. See `cue_sheet`."""
        from . import _cues
        if not isinstance(name, str) or not 0 < len(name) <= 200:
            raise ValueError("a cue's name is text of 1 to 200 characters")
        if kind not in _cues.KINDS:
            raise ValueError(f"kind is one of {', '.join(_cues.KINDS)}, not {kind!r}")
        if isinstance(frames, bool) or not isinstance(frames, int) or abs(frames) > 10000:
            raise ValueError("frames is a whole number from -10000 to 10000")
        self.calls.append({"name": name, "on": _cues.check_anchor(on), "frames": frames, "kind": kind})
        return self

    def cue_sheet(self, kind: str = "show"):
        """The prompt book: each cue numbered in order with its time now and its standby a second before, and a cue
        whose anchor has gone from the cut said so (kind="show"); or the music cue sheet (kind="music"): each song's
        in, out, length and licence (0.1.5)."""
        from . import _cues
        if kind not in ("show", "music"):
            raise ValueError(f"kind is show or music, not {kind!r}")
        return _cues.sheet(self, kind)

    def propose_transitions(self):
        """A transition proposed for each cut with a reason; nothing changes until `accept_transitions` (0.1.5)."""
        from . import _proposals
        return _proposals.propose_transitions(self)

    def accept_transitions(self, proposals, cuts=None, *, seconds: float = 0.6) -> Timeline:
        """Apply proposed transitions: all of them, or only those at `cuts` (0.1.5)."""
        from . import _proposals
        return _proposals.accept_transitions(self, proposals, cuts, seconds=seconds)

    def rhymes(self, shot: int, n: int = 5):
        """Shots that could match-cut with shot `shot`: sharing a colour mass or a layout of edges (0.1.5)."""
        from . import _proposals
        return _proposals.rhymes(self, shot, n)

    def pada(self) -> Timeline:
        """Music between the spoken parts, treated as each (0.1.5): the song drops to silence under every voice shot
        and plays at full level between them, instead of ducking under the speech. Needs a song and voice shots."""
        if self.music is None:
            raise ValueError("pada needs a song: call song() first")
        voiced = [i for i, s in enumerate(self.shots) if s.voice]
        if not voiced:
            raise ValueError("pada needs voice shots (add(..., voice=True)): the song plays between them")
        starts = [0.0] + self.cuts()
        for i in voiced:
            self.cut_sound(at=starts[i], seconds=min(self.shots[i].seconds, self.duration - starts[i]),
                           tracks=["music"])
        return self

    def look_state(self, cube, shots, *, fade: float = 0.0) -> Timeline:
        """Light as a state (0.1.5): one look (a .cube) over a run of shots, `shots` = (first, last), 1-based, as a
        lighting state holds across a scene. Each shot in the run takes it as its own LUT. `fade` (seconds, a
        lighting cue's count): the first shot of the run fades into it from the look the shot before it had (or
        from no look), as a light cue goes in over a count instead of snapping."""
        from . import grade
        first, last = shots
        if not (isinstance(first, int) and isinstance(last, int) and 1 <= first <= last <= len(self.shots)):
            raise ValueError(f"shots is (first, last), from 1 to {len(self.shots)}, not {shots!r}")
        fade = float(fade)
        if not 0 <= fade <= self.shots[first - 1].seconds:
            raise ValueError(f"fade is from 0 to shot {first}'s {self.shots[first - 1].seconds:.2f} s, not {fade:g}")
        grade.shot_lut(cube)                                    # checked now, not at render time
        prev = self.shots[first - 2].lut if first > 1 else None
        for s in self.shots[first - 1:last]:
            s.lut = str(Path(cube).expanduser().resolve())
            s.lut_from, s.lut_fade = None, 0.0
        if fade > 0:
            s0 = self.shots[first - 1]
            s0.lut_from, s0.lut_fade = prev, round(fade, 4)
            self._note(f"shot {first} fades into {Path(cube).name} over {fade:g} s"
                       + (f" from {Path(prev).name}" if prev else " from no look"))
        return self

    def postlap(self, shot: int | None = None, seconds: float = 0.5):
        """L cuts (0.1.5): with no shot, proposals of which clips' sound can run on under the next shot, and why;
        nothing changes. With a shot, its sound trails by `seconds`. See `prelap` for J cuts."""
        from . import _soundlead
        return _soundlead.postlap(self, shot, seconds)

    def drone(self, before: int, seconds: float = 4.0, *, hz: float = 55.0, rise: float = 7.0,
              gain_db: float = -12.0, cut: bool = True) -> Timeline:
        """The rising drone (0.1.5): a low drone climbs in pitch and level over the `seconds` before shot `before`
        and stops dead on its first frame (`cut=False` lets it ring on). Made here, no model, no licence."""
        from . import _soundlead
        return _soundlead.drone(self, before, seconds, hz=hz, rise=rise, gain_db=gain_db, cut=cut)

    def solo(self, keep: str, at: float, seconds: float, *, by_db: float = -18.0) -> Timeline:
        """Duck all but one (0.1.5): every sound track but `keep` drops by `by_db` dB from `at` for `seconds`, so
        one voice or sound stands alone. Not the tracks' `solo=` switch, which silences the rest for the whole cut."""
        from . import _soundlead
        return _soundlead.solo(self, keep, at, seconds, by_db=by_db)

    def drop_bar(self, bar: int, *, crossfade: float = 0.03) -> Timeline:
        """Cut the music to the picture (0.1.5): bar `bar` of the main song (1 = its first) is left out, the song
        rejoining at the next bar line with a short crossfade, so it arrives one bar sooner. `repeat_bar` does the
        opposite. Both are further songs of the same file, so the cut saves and shows them as such."""
        return self._splice_bar(bar, +1, crossfade)

    def repeat_bar(self, bar: int, *, crossfade: float = 0.03) -> Timeline:
        """Play bar `bar` of the main song twice, extending its phrase by one bar to fit the picture (0.1.5)."""
        return self._splice_bar(bar, -1, crossfade)

    def _splice_bar(self, bar: int, way: int, crossfade: float) -> Timeline:
        from . import sound
        if self.music is None:
            raise ValueError("cutting the music needs a song: call song() first")
        if self.songs:
            raise ValueError("drop_bar and repeat_bar work on a single song; this cut already has further songs")
        bars = [b for b in sound.analyze(self.music.source).bars if b >= self.music.start]
        if not isinstance(bar, int) or not 1 <= bar < len(bars):
            raise ValueError(f"bar is from 1 to {len(bars) - 1} (bars of the song from where it starts), not {bar!r}")
        a, b = float(bars[bar - 1]), float(bars[bar])
        at_cut = (a if way > 0 else b) - self.music.start      # where in the cut the jump happens
        if at_cut >= self.duration:
            raise ValueError(f"bar {bar} comes after the cut ends")
        start = b if way > 0 else a                              # where in the file it carries on
        self.song(self.music.source, start=round(start, 4), at=round(at_cut, 4), crossfade=crossfade,
                  gain_db=self.music.gain_db, match=False)
        self._note(f"{'left out' if way > 0 else 'repeated'} bar {bar} of the song ({a:.2f}-{b:.2f} s in the file)")
        return self

    def drop_out(self, before: int, seconds: float = 1.0, *, to: str = "silence") -> Timeline:
        """A named sound move (0.1.5): everything drops out for `seconds` before shot `before` (1-based) and comes back
        on its first frame, so the shot lands in a held breath. `to="room tone"` keeps the clips' own sound, low."""
        if not isinstance(before, int) or not 2 <= before <= len(self.shots):
            raise ValueError(f"before is a shot from 2 to {len(self.shots)}, not {before!r}")
        at = sum(s.seconds for s in self.shots[: before - 1])
        seconds = min(float(seconds), at)
        return self.cut_sound(at=round(at - seconds, 4), seconds=round(seconds, 4), to=to)

    def kuleshov(self, shot: int, neighbours, *, first: bool = False) -> dict:
        """The same shot beside different neighbours, to compare: a copy of the cut for each neighbour, with shot
        `shot` right after it (or right before, `first=True`) (0.1.5)."""
        from . import _proposals
        return _proposals.kuleshov(self, shot, neighbours, first=first)

    def colour_story(self):
        """Each shot's colour as a strip, and the shot that breaks the film's palette named (0.1.5)."""
        from . import _proposals
        return _proposals.colour_story(self)

    def notes_import(self, csv_path):
        """A client's notes (time, note, who) read in, each open until addressed or declined (0.1.5)."""
        from . import _pipeline
        return _pipeline.notes_import(self, csv_path)

    def address(self, n: int, how: str):
        """Mark client note `n` addressed, saying how (0.1.5)."""
        from . import _pipeline
        return _pipeline.address(self, n, how)

    def decline(self, n: int, why: str):
        """Mark client note `n` declined, with the reason (0.1.5)."""
        from . import _pipeline
        return _pipeline.decline(self, n, why)

    def notes_table(self):
        """The client's notes: open, addressed and declined (0.1.5)."""
        from . import _pipeline
        return _pipeline.notes_table(self)

    def konte(self):
        """The cut as a konte: one row per cut with its file, start, seconds+koma, sound and hold (0.1.5)."""
        from . import _pipeline
        return _pipeline.konte(self)

    @classmethod
    def from_konte(cls, csv_path, size=(1920, 1080), fps: float = 24.0) -> Timeline:
        """A timeline built from a konte sheet a person or an agent wrote (0.1.5)."""
        from . import _pipeline
        return _pipeline.from_konte(csv_path, size, fps)

    def book(self, shot: int, levels, *, shift=(60, 0), on: int = 1) -> Timeline:
        """A parallax move over a still, like a pop-up book (0.1.5): `levels` are [(png, depth), ...], cut from one
        picture with `nl.masks.apply(...).save(...)` (the farthest usually the whole photo), depth 1 nearest. Each
        level becomes a layer over shot `shot`, moving `shift` pixels (as seen at depth 1), nearer levels further;
        `on` > 1 moves on twos or threes. All levels are added or none. The layers do not follow a later edit that
        moves the shot: build the book last. Where a cut-out slides over the photo it was cut from, a second copy
        of it shows behind; a note says how far."""
        from PIL import Image

        from . import _layers, masks
        from ._holds import _shot
        s = _shot(self, shot)
        paths = [Path(p).expanduser() for p, _ in levels]
        if len(self.layers) + len(paths) > _layers.MAX_LAYERS:
            raise ValueError(f"the book needs {len(paths)} layers and the cut has room for "
                             f"{_layers.MAX_LAYERS - len(self.layers)} (at most {_layers.MAX_LAYERS})")
        pics = []
        for p in paths:
            with Image.open(p) as im:
                pics.append(im.copy())
        plan = masks.multiplane([(im, d) for im, (_, d) in zip(pics, levels)], self.size, shift)
        at = sum(x.seconds for x in self.shots[: shot - 1])
        for e in plan:
            self.layer(str(paths[e["layer"]]), at=at, seconds=s.seconds, x=([0, s.seconds], list(e["x"])),
                       y=([0, s.seconds], list(e["y"])), scale=e["scale"], steps=on, ease="in out",
                       name=f"book {e['depth']:g}")
        ghost = max((e["uncovers"] for e in plan), default=0)
        if ghost > 4:
            self._note(f"the book over shot {shot}: a cut-out slides {ghost:.0f} px over the picture behind it; where "
                       f"that is the photo it was cut from, a second copy shows (fill the hole behind it to hide it)")
        return self

    def integrity(self, transcripts):
        """For each performer, what the cut did to their performance: lines cut inside, pauses shortened, takes
        joined mid-line, lines left out (0.1.5). `transcripts` maps each voice clip to its transcript."""
        from . import _performance
        return _performance.integrity(self, transcripts)

    def renditions(self) -> list[tuple[int, int, str]]:
        """Pairs of shots (1-based) that repeat a performance on purpose, with why; the review does not flag them
        as repeats or jump cuts (0.1.5)."""
        from . import _performance
        return _performance.renditions(self)

    def title_spot(self, seconds: float = 3.0, *, words: str | None = None, **options):
        """Where a title of `seconds` should go, with restraint (0.1.5): on a held note, off the film's peak, in the
        frame's emptiest third. Returns {"at", "position", "shot", "why"} and places nothing; given `words`, places
        the title there (options go to text.card) and returns the timeline."""
        from . import _titles
        s = _titles.spot(self, seconds)
        if words is None:
            return s
        options.setdefault("position", s["position"])
        return self.title(words, at=s["at"], seconds=seconds, **options)

    def freeze(self, shot: int, at: float, seconds: float = 2.0) -> Timeline:
        """Hold the frame `at` seconds into shot `shot` (1-based) for `seconds`, then let the shot run on: the shot
        is split and a held frame put between its halves, so the film grows by `seconds` (0.1.5). The critic
        leaves the held frame alone."""
        from ._holds import _shot
        s = _shot(self, shot)
        i = shot - 1
        if s.still or s.freeze:
            raise ValueError(f"shot {shot} is already a still picture")
        if not 0 < at < s.seconds:
            raise ValueError(f"at must be inside shot {shot}, from 0 to {s.seconds:g} s, not {at:g}")
        if not 0 < seconds <= 60:
            raise ValueError(f"seconds must be from 0 to 60, not {seconds:g}")
        src = s.start + at * s.speed
        first = replace(s, seconds=round(at, 4), id="")
        held = replace(s, start=round(src, 4), seconds=float(seconds), freeze=True, sound=False, id="",
                       hold=f"a frame held {seconds:g} s (tl.freeze)", lead=0.0, tail=0.0)
        rest = replace(s, start=round(src, 4) if not s.reverse else s.start, seconds=round(s.seconds - at, 4), id="",
                       lead=0.0)
        first.id = s.id                              # the first part keeps the shot's identity; the others are new
        self.shots[i:i + 1] = [first, held, rest]
        return self

    def repeats(self, threshold: float = 0.035) -> list[tuple[int, int]]:
        """Pairs of shots (1-based) that show the same picture: the same file over overlapping time, or two
        files that look alike at the middle of each shot (an original and its copy). An accidental repeat
        is the first thing a viewer notices.

        Another moment of the same clip is a choice, not a repeat, so one file is judged only by its time. Two
        files must match in both their tones and their edges (text, outlines), so title cards on one background,
        or two quiet landscapes, are not taken for copies of each other (0.1.2)."""
        from . import _review
        return _review.repeats(self, threshold)

    def review(self):
        """What a careful editor would point out before rendering: flash shots, jump cuts (the same clip
        twice in a row, close in time), repeated pictures, and shots that would fill little of the frame.
        Returns a critique.Review (issues with severity "problem" or "look"), without rendering anything."""
        from . import _review
        return _review.review(self)

    def grade(self, look=None, **settings) -> Timeline:
        """Grade the whole cut (titles stay as designed): a look by name ("warm film", "teal and orange" ...), a
        .cube file as `lut=`, controls (exposure, contrast, saturation, warmth, tint) and `strength`; or an
        nl.grade.Grade. `tl.grade(None)` with nothing else goes back to the theme's look. See nl.grade.describe()."""
        from . import grade
        self.grading = None if look is None and not settings else grade.make(look, **settings)
        return self

    def letterbox(self, shape=None) -> Timeline:
        """Black bars masking the picture to a wider (or narrower) shape: "2.39", "1.85", "2:1", "4:3" ...
        The picture is not squeezed or cropped; the bars cover it, as a camera's frame lines would. Titles sit
        over them. "none" means no bars even if the theme has them; None goes back to the theme's letterbox."""
        from . import grade
        if isinstance(shape, str) and shape.strip().lower() == "none":
            shape = "none"
        elif shape is not None:
            grade.ratio(shape)
            shape = str(shape)
        self.bars = shape
        return self

    def _grading(self):
        """The grade and letterbox in force: the timeline's, else the theme's."""
        from . import grade
        from .theme import get
        g = self.grading if self.grading is not None else (grade.Grade(get().look) if get().look else None)
        bars = self.bars if self.bars is not None else get().letterbox
        return (None if g is None or g.is_identity else g), (None if bars == "none" else bars)

    SOUND_TRACKS = ("music", "dialogue", "clips", "effects", "audience")   # audience: applause, a hall (0.1.4)

    def _sound_track(self, track: str) -> str:
        if track in self.SOUND_TRACKS or track in self.tracks:
            return track
        raise ValueError(f"no sound track called {track!r}; this cut's tracks are "
                         f"{', '.join([*self.SOUND_TRACKS, *self.tracks])} (tl.track(name) adds one)")

    def track(self, name: str, *, gain_db: float | None = None, mute: bool | None = None, solo: bool | None = None,
              pan=None, bus: str | None = None, effects=None) -> Timeline:
        """Add a sound track to the cut, or set one (0.1.4): any number, each with its volume in dB, mute, solo (when
        any track is soloed only soloed tracks play), `pan` (where in the room its sounds sit when they have no place
        of their own: an angle or a name such as "rear left"), the `bus` (stem) it feeds, and `effects` (setting
        names, as `tl.effects`). The cut's own tracks (music, dialogue, clips, effects, audience) take the same
        settings. Unset arguments keep what the track had.

            >>> tl.track("ambience", gain_db=-8, pan="rear", bus="effects")
            >>> tl.sound("crickets.wav", 0.0, align="start", track="ambience")
            >>> tl.track("music", solo=True)                 # listen to the song alone"""
        name = track_name(name)
        if name not in self.tracks and name not in self.SOUND_TRACKS and len(self.tracks) >= MAX_TRACKS:
            raise ValueError(f"a cut has at most {MAX_TRACKS} tracks of its own")
        t = dict(self.tracks.get(name, {}))
        if gain_db is not None:
            t["gain_db"] = _num("track gain_db", gain_db, -60.0, 24.0)
        for k, v in (("mute", mute), ("solo", solo)):
            if v is not None:
                if not isinstance(v, bool):
                    raise ValueError(f"{k} is true or false, not {v!r}")
                t[k] = v
        if pan is not None:
            _check_pan(pan)
            t["pan"] = _pan_value(pan)
        if bus is not None:
            t["bus"] = track_name(bus)
        self.tracks[name] = t
        if effects is not None:
            self.effects(name, *([effects] if isinstance(effects, str) else effects))
        return self

    def volume(self, track: str, times=(), gains_db=()) -> Timeline:
        """Volume automation on one of the cut's sound tracks ("music", "dialogue", "clips" or "effects"): gains in
        dB at times in seconds into the film, joined in straight lines and held at the ends (0.1.3). It dips a
        song under a moment that should be heard, as a mixer rides a fader. No times clears it.

            >>> tl.volume("music", [8.2, 8.5, 10.3, 10.8], [0, -8, -8, 0])     # the song steps back for 2 s"""
        self._sound_track(track)
        ts, gs = list(times), list(gains_db)
        if not ts and not gs:
            self.levels.pop(track, None)
            return self
        if len(ts) != len(gs) or len(ts) > 1000:
            raise ValueError("volume needs the same number of times and gains (at most 1000)")
        for v in ts + gs:
            if isinstance(v, bool) or not isinstance(v, (int, float, np.number)):
                raise ValueError("volume times and gains are numbers")
        ts = [_num("volume time", t, 0.0, MAX_AT) for t in ts]
        gs = [_num("volume gain_db", g, -60.0, 24.0) for g in gs]
        if any(b < a for a, b in zip(ts, ts[1:])):
            raise ValueError("volume times must be in order")
        self.levels[track] = [ts, gs]
        return self

    def sound(self, source, at: float, *, gain_db: float = -6.0, pan=None, align: str = "attack",
              seconds: float | None = None, licence: str | None = None, pack=None, track: str = "effects") -> Timeline:
        """A sound effect on the cut, placed so its hit lands `at` seconds into the film, on the "effects" track
        (0.1.3). `source` is a sound file, a row of a sound pack (with `pack=` the nl.sfx.register library it came
        from, whose licence it carries), or a sound made by nl.sfx.generate or foley.

        - `align`: "attack" (the steepest rise: knocks, clicks, impacts; the default), "peak" (the loudest moment:
          whooshes, risers) or "start" (the file's start), measured once when added.
        - `pan`: where it sits in the room in a surround cut ("rear left", an angle), or keyframes
          ([times], [angles]) for a sound that moves, times from the file's start; None keeps the file's channels.
        - `seconds`: keep at most this long after the hit (a long ambience), faded out.
        - `licence`: the sound's licence for the credits (a made sound or a pack row brings its own).
        - `track`: the sound track it plays on: "effects" unless told, "audience", or one added with tl.track.

        >>> tl.sound("knock.wav", 4.0, pan="rear left").sound(whoosh, 9.5, align="peak", pan=([0, 2], [-90, 90]))
        >>> tl.effects("effects", "hall")                              # the effects in a hall
        """
        from . import audio, sfx
        credit = None
        made = getattr(source, "note", None)
        if made is not None and hasattr(source, "path"):            # a GeneratedSound
            path, credit, licence = Path(source.path), source.source, licence or source.licence
        elif pack is not None:                                      # a row of a registered pack
            path = Path(pack.root) / source.path
            own = getattr(source, "licence", None)
            licence = licence or (own if isinstance(own, str) else None)
        else:
            path = Path(source).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"{path}: no such sound file")
        if align not in ("attack", "peak", "start"):
            raise ValueError(f"align must be attack, peak or start, not {align!r}")
        _check_pan(pan)
        mono = audio.read(path, sr=sfx.HSR, channels=1)[:, 0]
        if not len(mono):
            raise ValueError(f"{path.name} has no sound")
        attack, peak = sfx.hit_points(mono, sfx.HSR)
        offset = {"attack": attack, "peak": peak, "start": 0.0}[align]
        if credit is not None and len(credit) > 500:
            credit = credit[:497] + "..."             # a long prompt still saves and loads (load allows 500)
        if licence is not None and (not isinstance(licence, str) or len(licence) > 500):
            raise ValueError("licence must be text of at most 500 characters")
        self._sound_track(track)
        self.cues.append(check_cue(Cue(str(path.resolve()), at, gain_db, pan, align, round(offset, 4), seconds,
                                       licence, credit, track)))
        return self

    def effects(self, track: str, *settings: str) -> Timeline:
        """Effects on one of the cut's sound tracks: "music" (the song), "dialogue" (clips marked voice=True) or
        "clips" (other clips' own sound), by name: `tl.effects("dialogue", "voice clarity", "small room")`.
        Names are `nl.dsp.SETTINGS` and `nl.dsp.ROOMS`; no names clears the track. A timeline holds names only, never
        raw FFmpeg filters, so a timeline file from someone else cannot run a filter of its choosing (D66)."""
        from . import dsp
        self._sound_track(track)
        names = []
        for n in settings:
            if not isinstance(n, str):
                raise TypeError("a timeline's effects are setting names (nl.dsp.SETTINGS, nl.dsp.ROOMS); "
                                "custom effects go on a sound.Mix in code")
            dsp.chain(n)                                            # an unknown name is refused here, with the list
            names.append(n.strip().lower())
        if names:
            self.sound_effects[track] = names
        else:
            self.sound_effects.pop(track, None)
        return self

    def stems_plan(self, folder, *, bits: int = 24, suffix: str = ".wav", overwrite: bool = False, mne: bool = False):
        """A plan to write the last render's sound as stems: `music`, `dialogue` (clips marked voice=True) and
        `clips` (the other clips' own sound), at the film's loudness gain and in its layout (0.1.3); `mne=True` adds
        music and effects, everything but dialogue, in one file (0.1.5)."""
        mixed = getattr(self, "mixed", None)
        if mixed is None:
            raise ValueError("render the cut first (tl.plan(...).apply()): stems are the parts of a finished mix")
        return mixed.stems_plan(folder, bits=bits, suffix=suffix, overwrite=overwrite, mne=mne)

    def deliver(self, folder, *, name: str = "film", suffix: str = ".mp4", overwrite: bool = False,
                leader: bool = False, bars: float = 10.0, tone_db: float = -18.0, slate: dict | None = None,
                slate_s: float = 5.0, black: float = 2.0) -> Plan:
        """One plan for a delivery (0.1.5): the film, its textless version (`textless()`), and a QC sheet,
        `qc.json`, the review of the finished film with the basis of each issue, so whoever receives it sees what
        was checked. `leader=True` also writes `{name}-leader{suffix}`: colour bars with a 1 kHz line-up tone at
        `tone_db` dBFS, a slate (`slate`, a dict of fields such as title, version, duration), black, the film and
        black again, joined by a stream copy so the film is still encoded once; the tone's level is measured in
        that file and recorded in the QC sheet. Every value is a setting: no broadcaster's spec is claimed."""
        import json as _json

        from . import _leader, config
        from .plan import Step
        folder = Path(folder).expanduser()
        film, bare, qc = folder / f"{name}{suffix}", folder / f"{name}-textless{suffix}", folder / "qc.json"
        main = self.plan(film, overwrite=overwrite)
        clean = self.textless().plan(bare, overwrite=overwrite)
        extra: list = []
        found: dict = {}
        if leader:
            from .theme import theme as _scoped_theme
            fields = {"title": name, "duration": f"{self.duration:.2f} s", **(slate or {})}
            head = _leader.leader_cut(self, bars=bars, tone_db=tone_db, slate=fields, slate_s=slate_s, black=0.0)
            tail = _leader.leader_cut(self, bars=0.0, tone_db=tone_db, slate=None, slate_s=0.0, black=max(black, 0.04))
            pre = _leader.leader_cut(head, bars=0.0, tone_db=tone_db, slate=None, slate_s=0.0, black=black) \
                if black else None
            parts = [folder / f".{name}-lead{suffix}", *([folder / f".{name}-black{suffix}"] if pre else []),
                     film, folder / f".{name}-tail{suffix}"]
            led = folder / f"{name}-leader{suffix}"

            def render_leader() -> None:
                with _scoped_theme(loudness=None):         # the tone as asked, not brought to the film's loudness
                    head.plan(parts[0], overwrite=True).apply()
                    if pre:
                        pre.plan(parts[1], overwrite=True).apply()
                    tail.plan(parts[-1], overwrite=True).apply()
                try:
                    _leader.join(parts, led)
                finally:
                    for p in parts:
                        if p != film:
                            p.unlink(missing_ok=True)
                found["tone_dbfs"] = _leader.tone_level(led, bars) if bars else None

            extra.append(Step(f"render the leader (bars {bars:g} s, slate {slate_s:g} s, black {black:g} s) and join "
                              f"it to the film by a stream copy", [str(led)], run=render_leader))

        def sheet() -> None:
            r = self.check(film)
            d = {"film": film.name, "textless": bare.name, "ok": r.ok, "loudness": r.loudness,
                 "issues": r.by_basis.to_dict(orient="records"),
                 **({"leader": {"file": f"{name}-leader{suffix}", "bars_s": bars, "tone_asked_dbfs": tone_db,
                                "tone_measured_dbfs": found.get("tone_dbfs"), "slate_s": slate_s, "black_s": black}}
                    if leader else {})}
            config.write_text_atomic(qc, _json.dumps(d, indent=1, default=str))

        return Plan(f"deliver {name} to {folder.name}", overwrite=overwrite,
                    steps=[*main.steps, *clean.steps, *extra, Step("write the QC sheet", [str(qc)], run=sheet)],
                    notes=[*main.notes, *[n for n in clean.notes if n not in main.notes]],
                    refusals=[*main.refusals, *clean.refusals])

    def acts(self, boundaries, *, names=None, interval_after: int | None = None, interval_text: str = "Interval",
             interval_seconds: float = 6.0, bows=None) -> Timeline:
        """Acts, an interval and a curtain call on the cut (0.1.5): a chapter cue at each act's start (so the file
        carries them as chapters), the interval as a title card after act `interval_after`, and a card for each
        name in `bows` at the end. `boundaries`: the seconds each later act starts. See `nl.showreport.acts`."""
        from . import showreport
        d = showreport.acts(boundaries, names=names, duration=self.duration, interval_after=interval_after,
                            interval_text=interval_text, interval_seconds=interval_seconds, bows=bows)
        for c in d["chapters"]:
            self.cue(**c)
        iv = d["interval"]
        if iv:
            self.title(iv["text"], at=iv["at_s"], seconds=min(iv["seconds"], self.duration - iv["at_s"]))
        bows = d["bows"]
        if bows:                       # the curtain call over the film's last seconds, a card for each name in turn
            each = min(2.0, self.duration / (len(bows) + 1))
            start = self.duration - each * len(bows)
            for k, b in enumerate(bows):
                self.title(b["text"], at=round(start + k * each, 3), seconds=round(each, 3))
        return self

    def act_rhythm(self, boundaries=None):
        """Rhythm act by act (0.1.5): shots, mean and median length, cuts a minute, and each act's median against
        the film's, as a table. `boundaries` defaults to where the chapter cues fall."""
        import pandas as pd

        from . import _actrhythm, _cues
        if boundaries is None:
            boundaries = [t for t, _ in _cues.chapters(self) if t > 0.05]
        return pd.DataFrame(_actrhythm.act_rhythm([s.seconds for s in self.shots], list(boundaries)))

    def show_report(self, review=None, *, called=None, tolerance: float = 0.1):
        """The review as a stage manager's show report against the cue sheet (0.1.5): each cue went, held, late or
        missed. `review` is `tl.check(film)` of the rendered cut; `called`, the times cues were really called at a
        live showing. See `nl.showreport.report`."""
        from . import showreport
        if review is None:
            raise ValueError("render the cut and pass tl.check(film) as review: the report reads the finished film")
        return showreport.report(review, self.cue_sheet(), called=called, tolerance=tolerance)

    def grade_arc(self, arc="rise", *, warmth: float = 0.3) -> Timeline:
        """A grade that travels with the story (0.1.5): each shot gets a small warmth shift along `arc` ("rise",
        "fall", "peak", "valley", or levels from 0 to 1), cool at 0 and warm at 1, as its own LUT run before the
        cut's grade. Shots with a LUT of their own keep it, with a note. See `_arc.grade_arc`."""
        from . import _arc, cache, config, grade
        rows = _arc.grade_arc(arc, len(self.shots), warmth=warmth)
        kept = []
        for i, (s, r) in enumerate(zip(self.shots, rows, strict=True), 1):
            if s.lut:
                kept.append(i)
                continue
            w = float(r["warmth"])
            table = grade._identity(17)
            table = np.clip(table * np.array([1 + 0.25 * w, 1.0, 1 - 0.25 * w], np.float32), 0, 1)
            path = cache.root() / "made-looks" / f"warmth{w:+.3f}.cube"
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                config.write_text_atomic(path, grade.cube_text(table, f"warmth {w:+.3f}"))
            s.lut = str(path)
        if kept:
            self._note(f"grade arc: shots {', '.join(map(str, kept))} keep their own LUT")
        return self

    def intensity_report(self, mix=None) -> dict:
        """The cut's intensity, second by second (0.1.5): cutting rate, and colour from each shot's middle frame,
        with loudness and sound when `mix` (the rendered film or its sound) is given; the combined curve, its peak
        and the flattest stretch. See `_intensity.intensity_curve`."""
        from . import _intensity
        from ._proposals import _frame
        colours = [_frame(s).reshape(-1, 3).mean(axis=0).tolist() for s in self.shots]
        if isinstance(mix, (str, Path)):
            from . import _probe
            if not Path(mix).expanduser().is_file():
                raise FileNotFoundError(f"{mix}: no such file; render the cut first and pass the film or its sound")
            if not _probe.av_fields(Path(mix).expanduser()).get("acodec"):
                mix = None                       # a film with no sound: sound is left out of the curve
        return _intensity.intensity_curve([s.seconds for s in self.shots], mix=mix, colours=colours)

    def gallery_walk(self, photos, *, seconds: float = 4.0, wall=(34, 31, 28), spotlight: bool = True) -> Timeline:
        """A gallery walk (0.1.5): the photographs hung in a row on a wall, each in a mount and frame, and the view
        sliding along it, resting on each picture for most of its `seconds` and easing to the next. The photos are
        shown whole, as objects, never zoomed or cropped. `spotlight` darkens the wall towards the frame's edges.
        Appended to the cut as one shot with layers."""
        from PIL import Image, ImageOps

        from . import _decode, cache, config
        photos = [str(Path(p).expanduser()) for p in photos]
        if not 1 <= len(photos) <= 20:
            raise ValueError(f"a gallery walk hangs 1 to 20 photographs, not {len(photos)}: split a longer set")
        if not 1.5 <= float(seconds) <= 30:
            raise ValueError(f"seconds (each picture's time) is from 1.5 to 30, not {seconds!r}")
        W, H = self.size
        ph, mount, frame_px, gap = int(H * 0.56), max(4, H // 40), max(3, H // 90), int(H * 0.35)
        hung, centres, x = [], [], gap
        for src in photos:
            with Image.open(_decode.as_png(src)) as im:
                pic = ImageOps.exif_transpose(im).convert("RGB")
            pw = max(1, round(pic.width * ph / pic.height))
            pic = pic.resize((pw, ph), Image.Resampling.LANCZOS)
            framed = ImageOps.expand(ImageOps.expand(pic, mount, fill=(236, 232, 224)), frame_px, fill=(18, 16, 14))
            hung.append((framed, x))
            centres.append(x + framed.width / 2)
            x += framed.width + gap
        wall_img = Image.new("RGB", (x, H), tuple(wall))
        for framed, left in hung:
            wall_img.paste(framed, (left, (H - framed.height) // 2))
        key = hashlib.sha256(json.dumps([photos, [os.path.getmtime(p) for p in photos], seconds, list(wall),
                                         [W, H]]).encode()).hexdigest()[:16]
        folder = cache.root() / "made-pictures"
        folder.mkdir(parents=True, exist_ok=True)
        wall_png, base_png, light_png = (folder / f"{n}-{key}.png" for n in ("wall", "base", "light"))
        for path, img in ((wall_png, wall_img), (base_png, Image.new("RGB", (W, H), tuple(wall)))):
            tmp = config.new_temp(folder, path.stem + "-", ".png")
            img.save(tmp)
            tmp.replace(path)
        T = float(seconds)
        total = T * len(photos)
        at = self.duration
        self.add(str(base_png), seconds=total)
        share = x / W
        pos = [0.5 - (c - x / 2) / W for c in centres]
        times, xs = [], []
        for k, p in enumerate(pos):
            times += [k * T, k * T + 0.7 * T]
            xs += [p, p]
        times, xs = times[:-1] + [total], xs[:-1] + [pos[-1]]
        self.layer(str(wall_png), at=at, seconds=total, x=(times, xs), scale=share, ease="in out", name="gallery wall")
        if spotlight:
            yy, xx = np.mgrid[0:H, 0:W]
            r = np.hypot((xx - W / 2) / (W / 2), (yy - H / 2) / (H / 2))
            alpha = (np.clip((r - 0.55) / 0.6, 0, 1) * 200).astype(np.uint8)
            light = np.zeros((H, W, 4), np.uint8)
            light[..., 3] = alpha
            tmp = config.new_temp(folder, "light-", ".png")
            Image.fromarray(light, "RGBA").save(tmp)
            tmp.replace(light_png)
            self.layer(str(light_png), at=at, seconds=total, name="spotlight")
        self._note(f"a gallery walk past {len(photos)} photographs, {T:g} s each, shown whole")
        return self

    def textless(self) -> Timeline:
        """The same cut with no titles and no captions: the textless version a distributor asks for beside the
        film, to put their own text on (0.1.5). Layers stay: they are picture."""
        out = self.copy()
        out.titles, out.captions = [], []
        return out

    def check(self, path):
        """critique.review of a rendered cut, told where the real cuts are: a "flash" found inside one
        shot is the scene detector reading fast movement (a handheld run, a whip pan) as cuts, so it is
        reported as "motion" to look at, not as a problem."""
        from . import _review
        return _review.check(self, path)

    # ------------------------------------------------------------ data

    def _fields(self) -> dict:
        return {"size": list(self.size), "fps": self.fps, "snapped": self.snapped,
                "shots": [asdict(s) for s in self.shots], "titles": [asdict(t) for t in self.titles],
                "song": asdict(self.music) if self.music else None, "duration_s": round(self.duration, 3),
                # the held-back notes too: loading applies the acceptances again and holds them back (they were lost)
                "notes": [notes_mod.save(n) for n in [*self.notes, *(notes_mod.Note(s["words"], s["kind"])
                                                                     for s in self.silenced)]],
                **({"accepted": [dict(r) for r in self.accepted]} if self.accepted else {}),
                "edits": [notes_mod.save(n) for n in self.edits],
                **({"lineage": dict(self.lineage)} if self.lineage else {}),
                **({"conform": self.conform} if self.conform else {}),
                **({"tracks": {k: dict(v) for k, v in self.tracks.items()}} if self.tracks else {}),
                **({"songs": [asdict(s) for s in self.songs]} if self.songs else {}),
                **({"layers": [asdict(x) for x in self.layers]} if self.layers else {}),
                **({"disclosure": dict(self.disclosure)} if self.disclosure else {}),
                **({"ending": dict(self.ending)} if self.ending else {}),
                "dissolves": {str(k): v for k, v in sorted(self.dissolves.items())},
                "sound_effects": {k: list(v) for k, v in self.sound_effects.items()},
                "sounds": [asdict(c) for c in self.cues],
                "volume": {k: [list(v[0]), list(v[1])] for k, v in self.levels.items()},
                "narration": [asdict(v) for v in self.voices], "captions": [list(c) for c in self.captions],
                "room": self.ambience,
                "grade": self.grading.to_dict() if self.grading is not None else None, "letterbox": self.bars,
                **({"cues": [dict(c) for c in self.calls]} if self.calls else {}),
                **({"client_notes": [dict(r) for r in self.client_notes]} if self.client_notes else {}),
                **({"consent": self.consent.people} if self.consent is not None else {}),
                **({"vow": {"rules": list(self.vow.rules), "reasons": dict(self.vow_reasons)}}
                   if self.vow is not None else {})}

    @staticmethod
    def _check_still(src: Path) -> None:
        """A photo must really decode, or FFmpeg would loop on it until the time limit (review finding 7).
        Pillow's header check is cheap; formats Pillow cannot open go to the full decoder."""
        from PIL import UnidentifiedImageError
        try:
            with Image.open(src) as im:
                im.verify()
            return
        except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
            pass
        except Image.DecompressionBombError as e:
            raise ValueError(f"{src.name} cannot be read safely: {e}") from None
        from . import _decode
        try:
            _decode.image_with(src)
        except Exception as e:
            raise ValueError(f"{src.name} cannot be read as a picture: {str(e)[:160]}") from None

    def copy(self, *, size: tuple[int, int] | str | None = None, fps: float | None = None) -> Timeline:
        """The same cut (shots, titles, song, sound effects, grade and dissolves), checked again, at another frame size
        or frame rate: one edit delivered as a 16:9 film and a 9:16 reel (0.1.3).

            >>> reel = tl.copy(size=(1080, 1920))                    # then render it under the instagram theme"""
        d = json.loads(json.dumps(self.to_dict(), default=str))
        if size is not None:
            from .theme import size as named
            d["size"] = list(named(size))
        if fps is not None:
            d["fps"] = fps
        out = type(self).load(d)
        out.notes, out._kept = list(self._kept), list(self._kept)
        return out

    def save(self, path, *, overwrite: bool = False) -> Path:
        """Write the timeline as JSON. Never inside a folder of originals; replaces an earlier timeline file,
        but any other existing file only with overwrite=True."""
        from . import config
        from .plan import check_write, json_with
        p = check_write(path, overwrite=overwrite, ours=json_with("shots"))
        config.write_text_atomic(p, json.dumps(self.to_dict(), indent=2, ensure_ascii=False, default=str))
        return p

    def save_version(self, folder, name: str | None = None) -> Path:
        """Save the cut as its next version, named as an editor names them: `trip_v013_2026-12-29.json` in
        `folder`. The file records the version it came from (the last one saved or loaded), and nothing earlier is
        ever overwritten. The name stays with the cut, so later saves need only the folder.

            >>> tl.save_version("cuts", "trip")       # cuts/trip_v001_2026-12-29.json
            >>> tl.trim(4, tail=0.5).save_version("cuts")
            >>> print(nl.Timeline.version("cuts", "trip", 1).diff(tl))"""
        from . import _versions
        return _versions.save(self, folder, name)

    @classmethod
    def version(cls, folder, name: str, number: int | None = None) -> Timeline:
        """Load version `number` of the cut `name` from `folder` (the latest when not given)."""
        from . import _versions
        return _versions.load(cls, folder, name, number)

    @staticmethod
    def versions(folder, name: str | None = None):
        """Every version saved in `folder` (of `name` alone when given): file, the version it came from, when,
        shots and length. `print()` it, or `.table` for code."""
        from . import _versions
        return _versions.Versions(folder, name)

    @classmethod
    def load(cls, path_or_dict, *, from_agent: bool = False) -> Timeline:
        """A timeline from save()'s JSON: a path, the JSON text, or a dict. Every value is checked as add() and
        title() check them (review finding 9). `from_agent=True`, for JSON an agent proposed, also requires
        every shot and the song to be inside the folders agents may read (nl.config.media_roots)."""
        from . import _load
        return _load.load(cls, path_or_dict, from_agent=from_agent)

    def __str__(self) -> str:
        W, H = self.size
        head = f"timeline: {len(self.shots)} shots, {self.duration:.2f} s, {W}x{H} at {self.fps:g} fps"
        if self.music:
            head += f", song {Path(self.music.source).name} from {self.music.start:.1f} s"
        if self.snapped:
            head += f", cuts on the {self.snapped}"
        rows, t = [], 0.0
        for i, s in enumerate(self.shots, 1):
            what = "still" if s.still else f"from {s.start:.2f} s" + (", voice" if s.voice else "")
            rows.append(f"  {i:2d}. {t:7.2f}  {s.seconds:5.2f} s  {Path(s.source).name} ({what})")
            t += s.seconds
        rows += [f"  title at {x.at:.2f} s for {x.seconds:.1f} s{f' (on shot {x.shot})' if x.shot else ''}: "
                 f"{len(x.words)} characters" for x in self._fitted_titles()[0]]
        rows += [f"  dissolve at cut {c} ({v:.2f} s)" for c, v in sorted(self.dissolves.items())]
        rows += [f"  sound at {c.at:.2f} s: {Path(c.source).name}" + (f", {c.pan}" if isinstance(c.pan, (str, int, float))
                 else ", moving" if c.pan else "") for c in self.cues]
        rows += [f"  narration at {v.at:.2f} s: {Path(v.source).name}" for v in self.voices]
        if self.captions:
            rows.append(f"  {len(self.captions)} captions from the narration")
        if self.ambience:
            rows.append(f"  room in the rear speakers: {self.ambience['room']}, {self.ambience['level_db']:g} dB")
        rows += [f"  note: {n}" for n in self.notes]
        return "\n".join([head] + rows)

    # ------------------------------------------------------------ to other editors

    def _fitted_titles(self) -> tuple[list[Title], list[str]]:
        """Titles trimmed to the cut: one running past the end is shortened, one starting after it is left out."""
        out, notes, D = [], [], self.duration
        starts = [0.0] + self.cuts()
        for t in self.titles:
            if t.shot is not None and t.shot <= len(self.shots):
                a = starts[t.shot - 1]
                length = self.shots[t.shot - 1].seconds
                pad = min(0.25, length * 0.1)
                if t.within:
                    rel = min(max(pad, t.at), max(pad, length - pad - 0.3))
                    end = min(length - pad, rel + t.seconds)
                    fitted = Title(t.words, a + rel, max(0.3, end - rel), t.options, t.shot, True)
                    if abs(rel - t.at) > 0.05 or abs(fitted.seconds - t.seconds) > 0.05:
                        notes.append(f"the title on shot {t.shot} was kept inside it: {rel:.2f} s into the shot for "
                                     f"{fitted.seconds:.2f} s (asked: {t.at:.2f} s for {t.seconds:.2f} s)")
                    out.append(fitted) if fitted.at < D - 0.2 else None
                    continue
                fitted = Title(t.words, a + pad, max(0.3, length - 2 * pad), t.options, t.shot)
                if abs(fitted.at - t.at) > 0.05 or abs(fitted.seconds - t.seconds) > 0.05:   # newcomer re-test 3
                    notes.append(f"the title on shot {t.shot} fills its shot ({fitted.at:.2f}-"
                                 f"{fitted.at + fitted.seconds:.2f} s); give at= or seconds= to time it yourself")
                t = fitted
            if t.at >= D - 0.2:
                notes.append(f"a title at {t.at:.2f} s starts after the cut ends ({D:.2f} s); left out")
                continue
            secs = min(t.seconds, D - t.at)
            if secs < t.seconds - 1e-6:
                notes.append(f"the title at {t.at:.2f} s was shortened to {secs:.2f} s to end with the cut")
            out.append(Title(t.words, t.at, secs, t.options, t.shot, t.within))
        return out, notes

    def to_edl(self, path, *, name: str = "niveuler cut", overwrite: bool = False, handles: int = 0) -> Path:
        """Write the cut as a CMX3600 edit decision list (.edl), the plain text every editing system and online
        suite reads (0.1.4). Each shot is an event with its reel and its source in and out in the clip's own
        timecode; the programme starts at 01:00:00:00; dissolves are CMX dissolves and the song an audio event.
        The shots' own sound is on A2, split from the picture where the cut has J and L cuts; titles, sound effects
        and narration are locators at their times. Same rules as save(). What an EDL cannot hold is named in a note.
        `handles` (frames) widens each shot's source in and out as far as its clip allows, record times unchanged:
        a list for pulling media, not for conforming (see _edl).

            >>> tl.to_edl("cut.edl")
            >>> tl.to_edl("pull.edl", handles=12)          # 12 frames either side, for consolidation"""
        from . import _edl
        return _edl.write(self, path, name=name, overwrite=overwrite, handles=handles)

    @classmethod
    def from_otio(cls, path, *, size=None, fps: float | None = None, from_agent: bool = False) -> Timeline:
        """Read a cut from OpenTimelineIO (.otio), the format editors such as DaVinci Resolve export, or niveuler's own
        `to_otio` (0.1.4; tested on files niveuler writes and on the OTIO format itself, not on an editor's export). V1's clips become the shots, its dissolves the cut's dissolves, the first audio track's
        one clip the song, and niveuler's own title tracks its titles. A sound clip in sync with a shot is that
        shot's own sound, and where it starts before or runs past the picture becomes a J or L cut. niveuler's own
        markers bring their sound effects and narration back at the markers' times. A cut that comes back unchanged
        loads whole from the record niveuler wrote into it.

        Whatever cannot be carried is said in a note, loudly, never dropped quietly: gaps (closed up), other
        transitions (made dissolves), clip effects and speed changes, markers, offline clips, other tracks.
        `from_agent=True` checks every path first, as `load` does. Files are read, never fetched from a URL.

            >>> tl = nl.Timeline.from_otio("from-resolve.otio")
            >>> print(tl.notes)                                   # what it could not carry"""
        from . import _otio
        return _otio.read(cls, path, size=size, fps=fps, from_agent=from_agent)

    def to_otio(self, path, *, name: str = "niveuler cut", overwrite: bool = False, handles: int = 0) -> Path:
        """Write the cut as an OpenTimelineIO file (.otio), a format editors such as DaVinci Resolve read (see _otio;
        tested by writing and reading it back, not by importing it into an editor).
        Same rules as save(): never among originals; replaces an earlier .otio, other files only with overwrite.
        Shots, layers, titles, songs and the shots' own sound with their J and L cuts are carried; sound effects
        and narration are timeline markers. OTIO carries no colour: a grade on the cut is written beside it as a
        .cube of the same name (for a colour node in an editor that loads .cube LUTs), and shots' own LUTs are listed in the
        notes. `handles` (frames) goes into each clip's metadata, leaving the cut's timing alone (see _otio)."""
        from . import _otio
        return _otio.to_otio(self, path, name=name, overwrite=overwrite, handles=handles)

    def _mix(self, path: Path, ceiling_db: float | None = None, codec: str | None = None):
        from ._render import mix
        return mix(self, path, ceiling_db, codec)

    def plan(self, output, *, overwrite: bool = False, draft: bool = False) -> Plan:
        """Plan rendering the cut: every shot fitted to the frame (theme.fit), titles faded in and out,
        sound mixed at the theme loudness, all encoded once (see _render). The file's name picks the format:
        .mov (ProRes, or theme video_codec="dnxhr"), .mp4 (H.264, or HEVC or AV1), .mkv (lossless), .webm (VP9 with
        Opus), .gif or .webp (moving pictures, no sound), or a sound file (.wav, .mp3, .m4a ...) for the sound alone.
        `draft=True` renders small (640 pixels on the long side) and fast, without the checks, to see a cut before
        the full render (0.1.3)."""
        if self.consent is not None:                # refused while a file marked "no" is in the cut (0.1.5)
            self.consent.require(self)
        from ._render import plan
        return plan(self, output, overwrite=overwrite, draft=draft)

    def export(self, output, to: str | None = None, *, size=None, fps: float | None = None, video: str | None = None,
               audio: str | None = None, quality: str | None = None, draft: bool = False,
               overwrite: bool = False) -> Plan:
        """The cut for one destination, every export setting a choice with that destination's default, so no one has
        to finish in another editor (0.1.3). `to` is a preset ("instagram", "youtube", "broadcast", "master",
        "cinema") or a named size ("instagram reel", "4:5", "tiktok" ...; `nl.exports()` lists both); then any of:
        `size` ("1080x1350", a name, or (w, h)), `fps`, `video` (h264, hevc, av1, vp9, prores, dnxhr, ffv1), `audio`
        (aac, ac3, eac3, opus, pcm), `quality` (high, standard, small). Unset choices keep the destination's default.
        The theme in force is the base, and stays unchanged; the plan renders with these settings when applied.

            >>> tl.export("reel.mp4", "instagram reel").apply()
            >>> tl.export("film.webm", "youtube", video="av1", quality="standard").apply()"""
        from . import _export
        return _export.export(self, output, to, size=size, fps=fps, video=video, audio=audio, quality=quality,
                              draft=draft, overwrite=overwrite)
