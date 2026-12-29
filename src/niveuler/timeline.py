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

import json
import re
from dataclasses import asdict, dataclass, field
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

    def __post_init__(self):
        if not self.id:
            import secrets
            self.id = secrets.token_hex(4)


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
    if not (isinstance(pan, (list, tuple)) and len(pan) == 2 and all(isinstance(v, (list, tuple)) for v in pan)):
        raise ValueError("pan keyframes are ([times], [angles])")
    ts, angs = pan
    if len(ts) != len(angs) or not ts or len(ts) > 1000:
        raise ValueError("pan keyframes need the same number of times and angles (1 to 1000)")
    for t in ts:
        if isinstance(t, bool) or not isinstance(t, (int, float, np.number)):
            raise ValueError("pan keyframe times are numbers of seconds")
        _num("pan time", t, 0.0, MAX_SECONDS)
    if any(b < a for a, b in zip(ts, ts[1:])):
        raise ValueError("pan keyframe times must be in order")
    for a in angs:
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
    import re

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
        self.notes: list[str] = []   # what the last render had to compromise on, in words
        self.mixed = None            # the last render's mix, for stems_plan() (0.1.3)
        self._kept: list[str] = []   # notes from building the timeline, carried into every plan (0.1.1)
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

    # ------------------------------------------------------------ building

    def add(self, source, *, start: float = 0.0, seconds: float | None = None, sound: bool = True,
            voice: bool | str = False, lut=None, lead: float = 0.0, tail: float = 0.0) -> Timeline:
        """Append a shot: a stretch of a clip, or a still (shown theme.photo_seconds unless told).
        `voice=True` marks a clip whose own sound is the point (someone speaking): it plays at full level
        and the song dips under it by theme.duck_db, easing down and back over theme.duck_ramp.
        `voice="auto"` decides from the clip's local transcript (Whisper on this machine, cached after the
        first time): a voice if anyone speaks for at least half a second within the shot. `lut` is a .cube file
        for this shot alone, run before anything else (a camera's log-to-Rec.709 LUT, or a shot's own look).
        `lead` and `tail` (0.1.3) let a clip's sound start before its picture (a J cut: we hear the next scene
        coming) or run on under the next shot (an L cut), in seconds, faded in and out over a quarter of a second."""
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
        return self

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

    def song(self, source, *, start: float = 0.0, gain_db: float = 0.0) -> Timeline:
        """The soundtrack, from `start` seconds into it."""
        src = Path(source).expanduser().resolve()
        if not src.is_file():
            raise FileNotFoundError(f"{src} is not a file")
        self.music = Song(str(src), _num("song start", start, 0.0, MAX_AT), _num("gain_db", gain_db, -60.0, 24.0))
        _check_song_start(self.music)
        return self

    def narrate(self, source, *, at: float = 0.0, start: float = 0.0, seconds: float | None = None,
                gain_db: float = 0.0, subtitles: bool | str = False) -> Timeline:
        """Narration over the cut (0.1.3): a voice file played from `at` seconds into the cut, over whatever shots
        are there, at full level on the dialogue track (the centre speaker in 5.1). The song dips under it by
        theme.duck_db wherever the voice actually speaks (measured from the file, so pauses let the music back up).
        `subtitles=True` (or a language code such as "en") transcribes it on this machine with whisper.cpp and adds
        each line as a caption at the foot of the frame, timed to the voice; `tl.subtitles_plan("film.srt")` writes
        them as a file instead of, or as well as, drawing them.

            >>> tl.narrate("voice.m4a", at=1.0, subtitles=True)"""
        src = Path(source).expanduser().resolve()
        if not src.is_file():
            raise FileNotFoundError(f"{src} is not a file")
        info = _probe.av_fields(src)
        if info.get("acodec") is None:
            raise ValueError(f"{src.name} has no sound to narrate with")
        at = _num("narration at", at, 0.0, MAX_AT)
        start = _num("narration start", start, 0.0, MAX_AT)
        if seconds is not None:
            seconds = _num("narration seconds", seconds, 0.0, MAX_SECONDS * 6, lo_open=True)
        dur = info.get("dur_s")
        if dur and start >= dur:
            raise ValueError(f"{src.name} is {dur:.1f} s long; it has nothing after {start:g} s")
        voice = Voice(str(src), at, start, seconds, _num("gain_db", gain_db, -60.0, 24.0))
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
        return self

    @property
    def duration(self) -> float:
        return float(sum(s.seconds for s in self.shots))

    def cuts(self) -> list[float]:
        """Times in the cut where one shot ends and the next begins."""
        return list(np.cumsum([s.seconds for s in self.shots])[:-1])

    def snap(self, to: str = "beat") -> Timeline:
        """Move every cut to the nearest beat, bar or phrase of the song, never making a shot shorter than
        theme.shortest_shot or longer than its clip allows. Needs a song."""
        if self.music is None:
            raise ValueError("snap needs a song: call song() first")
        from . import sound
        m = sound.analyze(self.music.source)
        grid = np.array({"beat": m.beats, "bar": m.bars, "phrase": m.phrases}[to]) - self.music.start
        grid = grid[grid > 0]
        if len(grid) == 0:
            why = "no steady beat was found in it" if not m.beats else f"it has no {to}s after {self.music.start:.1f} s"
            self._note(f"cuts left where they were: {why}")
            return self
        shortest = get().shortest_shot
        t = 0.0
        for s in self.shots[:-1]:
            room = self._room(s)
            want = t + s.seconds
            ok = grid[(grid >= t + shortest) & (grid <= t + s.seconds + room)]
            if len(ok):
                s.seconds = float(ok[np.argmin(np.abs(ok - want))] - t)
            t += s.seconds
        # the last shot ends on a beat too, so the song can resolve with the picture
        last = self.shots[-1]
        ok = grid[(grid >= t + shortest) & (grid <= t + last.seconds + self._room(last))]
        if len(ok):
            last.seconds = float(ok[np.argmin(np.abs(ok - (t + last.seconds)))] - t)
        self.snapped = to
        return self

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
        try:
            song_len = _probe.av_fields(Path(self.music.source)).get("dur_s") or 0.0
        except Exception:
            return None
        left = song_len - self.music.start
        if not song_len or left >= self.duration - 1.0:
            return None
        return max(0.0, left), (f"the song ends {left:.1f} s into the {self.duration:.1f} s cut (it starts at "
                                f"{self.music.start:g} s of {song_len:.1f} s); start it earlier or shorten the cut")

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

    def diff(self, other: Timeline):
        """What changed from this cut to `other`, shot by shot: removed, added, moved, trimmed, replaced, split,
        and titles and the song. `print(old.diff(tl))` reads like an editor's notes; `.table` and `to_dict()` are for
        code and agents. Keep a copy before editing to compare: `old = tl.copy()`."""
        from . import _edit
        return _edit.Diff(self, other)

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
            from . import sound
            m = sound.analyze(self.music.source)
            marks = np.array({"phrase": m.phrases, "drop": m.drops, "bar": m.bars}[on]) - self.music.start
            for i, c in enumerate(self.cuts(), 1):
                if len(marks) and np.min(np.abs(marks - c)) < 0.15:
                    chosen.add(i)
            if not chosen:   # say so rather than return quietly unchanged (newcomer test 4)
                inside = [float(x) for x in marks if 0 < x < self.duration]
                self._note(f"no dissolves: no cut falls on a {on} change" + (
                    f" (the song's {on} changes in this cut are at {', '.join(f'{x:.1f}' for x in inside[:5])} s)"
                    if inside else f" (the song has none inside this {self.duration:.1f} s cut)"))
        for i in sorted(chosen):
            if not 1 <= i < len(self.shots):
                raise ValueError(f"there is no cut {i}: cuts are 1 to {len(self.shots) - 1}")
            a, b = self.shots[i - 1], self.shots[i]
            self.dissolves[i] = round(min(seconds, 0.4 * a.seconds, 0.4 * b.seconds), 3)
        return self

    def _room(self, s: Shot) -> float:
        """How much longer this shot could run."""
        if s.still:
            return 10.0
        from .effects import _video_info
        return max(0.0, _video_info(Path(s.source))["dur"] - s.start - s.seconds)

    def repeats(self, threshold: float = 0.035) -> list[tuple[int, int]]:
        """Pairs of shots (1-based) that show the same picture: the same file over overlapping time, or two
        files that look alike at the middle of each shot (an original and its copy). An accidental repeat
        is the first thing a viewer notices.

        Another moment of the same clip is a choice, not a repeat, so one file is judged only by its time. Two
        files must match in both their tones and their edges (text, outlines), so title cards on one background,
        or two quiet landscapes, are not taken for copies of each other (0.1.2)."""
        from . import _decode
        from .effects import _frame_at
        prints: list = []
        for s in self.shots:
            try:
                if s.still:
                    with Image.open(_decode.as_png(s.source)) as _im:
                        img = _im.convert("L").resize((128, 72), Image.Resampling.BOX)
                    prints.append([np.asarray(img, np.float32) / 255.0])
                else:
                    # 128x72 (64x36 before 0.1.3): at the smaller size a few lines of terminal text averaged away,
                    # and a terminal read as the same picture as an empty card of its colour. A clip is printed at
                    # three moments, and a copy must match at all of them: two terminals with little typed yet look
                    # alike at one moment, never at all three (the explainer, 0.1.3)
                    prints.append([_frame_at(Path(s.source), s.start + s.seconds * f, 128, 72).mean(2)
                                   for f in (0.3, 0.5, 0.7)])
            except Exception:
                prints.append(None)

        def edges(a):
            return np.abs(np.diff(a, axis=0))[:, :-1] + np.abs(np.diff(a, axis=1))[:-1, :]

        def same(pa, pb) -> bool:
            ea, eb = edges(pa), edges(pb)
            # the edges must match for their amount too: two dark terminals with a few different lines differ
            # little in absolute terms, but their text is in different places (0.1.3)
            return float(np.abs(pa - pb).mean()) < threshold and \
                float(np.abs(ea - eb).mean()) < min(threshold / 3, 0.5 * float(ea.mean() + eb.mean()) + 1e-4)

        out = []
        for j in range(len(self.shots)):
            for i in range(j):
                a, b = self.shots[i], self.shots[j]
                if a.source == b.source:
                    hit = a.still or (a.start < b.start + b.seconds and b.start < a.start + a.seconds)
                else:
                    pa, pb = prints[i], prints[j]
                    hit = pa is not None and pb is not None and all(
                        same(pa[min(k, len(pa) - 1)], pb[min(k, len(pb) - 1)]) for k in range(max(len(pa), len(pb))))
                if hit:
                    out.append((i + 1, j + 1))
                    break
        return out

    def review(self):
        """What a careful editor would point out before rendering: flash shots, jump cuts (the same clip
        twice in a row, close in time), repeated pictures, and shots that would fill little of the frame.
        Returns a critique.Review (issues with severity "problem" or "look"), without rendering anything."""
        import pandas as pd

        from . import _decode
        from .critique import COLS, Review, Rules
        from .effects import _video_info
        rules, rows = Rules(), []
        W, H = self.size
        starts = [0.0] + self.cuts()
        for i, s in enumerate(self.shots):
            a, b = starts[i], starts[i] + s.seconds
            if s.seconds < rules.min_shot_s:
                rows.append((a, b, "problem", "flash", f"shot {i + 1} is {s.seconds:.2f} s; under {rules.min_shot_s} s reads as a flash"))
            if i and self.shots[i - 1].source == s.source:
                prev = self.shots[i - 1]
                gap = s.start - (prev.start + prev.seconds)
                if s.still or abs(gap) < 3.0:
                    rows.append((a, a, "look", "jump cut", f"shots {i} and {i + 1} are the same "
                                 f"{'still' if s.still else f'clip {gap:+.1f} s apart'}; a jump cut unless meant"))
            try:
                if s.still:
                    with Image.open(_decode.as_png(s.source)) as _im:
                        w, h = _im.size
                else:
                    info = _video_info(Path(s.source))
                    w, h = info["w"], info["h"]
                k = max(W / w, H / h) if get().fit in ("cover", "smart") else min(W / w, H / h)
                fill = min(1.0, w * k * h * k / (W * H))
                if get().fit == "contain" and fill < 0.6:
                    rows.append((a, b, "look", "small", f"shot {i + 1} fills {fill:.0%} of the frame "
                                 f"({w}x{h} in {W}x{H}), the rest black; theme fit='blur' fills it with a soft copy "
                                 f"of the picture, fit='cover' crops it"))
            except Exception:
                pass
        for i, j in self.repeats():
            rows.append((starts[j - 1], starts[j - 1], "look", "repeat", f"shot {j} shows the same picture as shot {i}"))
        for ti in self._fitted_titles()[0]:
            crossed = [c for c in self.cuts() if ti.at + 0.15 < c < ti.at + ti.seconds - 0.15]
            if crossed:
                rows.append((ti.at, ti.at + ti.seconds, "look", "title over a cut",
                             f"a title runs across the cut at {crossed[0]:.2f} s; title(..., shot=n) keeps it on one shot"))
        ends = self._song_runs_out()
        if ends:
            rows.append((ends[0], self.duration, "problem", "song ends", ends[1]))
        issues = pd.DataFrame(rows, columns=COLS).sort_values("start_s", kind="stable").reset_index(drop=True)
        return Review("(timeline, not rendered)", round(self.duration, 3), [round(c, 3) for c in self.cuts()], {}, issues)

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

    SOUND_TRACKS = ("music", "dialogue", "clips", "effects")

    def volume(self, track: str, times=(), gains_db=()) -> Timeline:
        """Volume automation on one of the cut's sound tracks ("music", "dialogue", "clips" or "effects"): gains in
        dB at times in seconds into the film, joined in straight lines and held at the ends (0.1.3). It dips a
        song under a moment that should be heard, as a mixer rides a fader. No times clears it.

            >>> tl.volume("music", [8.2, 8.5, 10.3, 10.8], [0, -8, -8, 0])     # the song steps back for 2 s"""
        if track not in self.SOUND_TRACKS:
            raise ValueError(f"no sound track called {track!r}; a cut's tracks are {', '.join(self.SOUND_TRACKS)}")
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
              seconds: float | None = None, licence: str | None = None, pack=None) -> Timeline:
        """A sound effect on the cut, placed so its hit lands `at` seconds into the film, on the "effects" track
        (0.1.3). `source` is a sound file, a row of a sound pack (with `pack=` the nl.sfx.register library it came
        from, whose licence it carries), or a sound made by nl.sfx.generate or foley.

        - `align`: "attack" (the steepest rise: knocks, clicks, impacts; the default), "peak" (the loudest moment:
          whooshes, risers) or "start" (the file's start), measured once when added.
        - `pan`: where it sits in the room in a surround cut ("rear left", an angle), or keyframes
          ([times], [angles]) for a sound that moves, times from the file's start; None keeps the file's channels.
        - `seconds`: keep at most this long after the hit (a long ambience), faded out.
        - `licence`: the sound's licence for the credits (a made sound or a pack row brings its own).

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
        self.cues.append(Cue(str(path.resolve()), _num("at", at, 0.0, MAX_AT), _num("gain_db", gain_db, -60.0, 24.0),
                             _pan_value(pan), align, round(offset, 4),
                             None if seconds is None else _num("seconds", seconds, 0.0, MAX_SECONDS, lo_open=True),
                             licence, credit))
        return self

    def effects(self, track: str, *settings: str) -> Timeline:
        """Effects on one of the cut's sound tracks: "music" (the song), "dialogue" (clips marked voice=True) or
        "clips" (other clips' own sound), by name: `tl.effects("dialogue", "voice clarity", "small room")`.
        Names are `nl.dsp.SETTINGS` and `nl.dsp.ROOMS`; no names clears the track. A timeline holds names only, never
        raw FFmpeg filters, so a timeline file from someone else cannot run a filter of its choosing (D66)."""
        from . import dsp
        if track not in self.SOUND_TRACKS:
            raise ValueError(f"no sound track called {track!r}; a cut's tracks are {', '.join(self.SOUND_TRACKS)}")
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

    def stems_plan(self, folder, *, bits: int = 24, suffix: str = ".wav", overwrite: bool = False):
        """A plan to write the last render's sound as stems: `music`, `dialogue` (clips marked voice=True) and
        `clips` (the other clips' own sound), at the film's loudness gain and in its layout (0.1.3)."""
        mixed = getattr(self, "mixed", None)
        if mixed is None:
            raise ValueError("render the cut first (tl.plan(...).apply()): stems are the parts of a finished mix")
        return mixed.stems_plan(folder, bits=bits, suffix=suffix, overwrite=overwrite)

    def check(self, path):
        """critique.review of a rendered cut, told where the real cuts are: a "flash" found inside one
        shot is the scene detector reading fast movement (a handheld run, a whip pan) as cuts, so it is
        reported as "motion" to look at, not as a problem."""
        from . import critique
        r = critique.review(path)
        cuts = self.cuts()
        edges = [(0.0, 0.1)] + [(c, 0.1 + self.dissolves.get(i, 0.0) / 2) for i, c in enumerate(cuts, 1)] + \
                [(self.duration, 0.1)]

        def real(t):   # one of niveuler's own cuts (or the start or end), allowing for that cut's dissolve
            return any(abs(t - e) <= tol for e, tol in edges)

        def inside_one_shot(a, b):
            return not (real(a) and real(b))   # a true flash runs from one real cut to the next
        iss = r.issues.copy()
        for k, row in iss.iterrows():
            if row.kind == "flash" and inside_one_shot(row.start_s, row.end_s):
                iss.at[k, "severity"], iss.at[k, "kind"] = "look", "motion"
                iss.at[k, "detail"] = "fast movement inside a shot (read as cuts by the scene detector); check it plays well"
        r.issues = iss
        r.cuts = [round(c, 3) for c in self.cuts()]   # the cuts niveuler made, not the detector's guesses
        return r

    # ------------------------------------------------------------ data

    def _fields(self) -> dict:
        return {"size": list(self.size), "fps": self.fps, "snapped": self.snapped,
                "shots": [asdict(s) for s in self.shots], "titles": [asdict(t) for t in self.titles],
                "song": asdict(self.music) if self.music else None, "duration_s": round(self.duration, 3), "notes": [notes_mod.save(n) for n in self.notes],
                "edits": [notes_mod.save(n) for n in self.edits],
                "dissolves": {str(k): v for k, v in sorted(self.dissolves.items())},
                "sound_effects": {k: list(v) for k, v in self.sound_effects.items()},
                "sounds": [asdict(c) for c in self.cues],
                "volume": {k: [list(v[0]), list(v[1])] for k, v in self.levels.items()},
                "narration": [asdict(v) for v in self.voices], "captions": [list(c) for c in self.captions],
                "room": self.ambience,
                "grade": self.grading.to_dict() if self.grading is not None else None, "letterbox": self.bars}

    @staticmethod
    def _check_still(src: Path) -> None:
        """A photo must really decode, or FFmpeg would loop on it until the time limit (review finding 7).
        Pillow's header check is cheap; formats Pillow cannot open go to the full decoder."""
        from PIL import Image, UnidentifiedImageError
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

    @classmethod
    def load(cls, path_or_dict, *, from_agent: bool = False) -> Timeline:
        """A timeline from save()'s JSON: a path, the JSON text, or a dict. Every value is checked as add() and
        title() check them (review finding 9). `from_agent=True`, for JSON an agent proposed, also requires
        every shot and the song to be inside the folders agents may read (nl.config.media_roots)."""
        if isinstance(path_or_dict, dict):
            d = path_or_dict
        elif isinstance(path_or_dict, str) and path_or_dict.lstrip().startswith("{"):
            d = json.loads(path_or_dict)                  # the JSON itself, as propose_cut hands it back
        else:
            d = json.loads(Path(path_or_dict).expanduser().read_text(encoding="utf-8"))
        if not isinstance(d, dict):
            raise ValueError("a timeline must be a JSON object")

        def fields(cls_, raw, what):
            import dataclasses
            if not isinstance(raw, dict):
                raise ValueError(f"each {what} must be an object")
            known = dataclasses.fields(cls_)
            unknown = sorted(set(raw) - {f.name for f in known})
            if unknown:
                raise ValueError(f"{what} has unknown field(s) {unknown}")
            missing = [f.name for f in known if f.name not in raw and f.default is dataclasses.MISSING
                       and f.default_factory is dataclasses.MISSING]
            if missing:
                raise ValueError(f"{what} is missing {missing}")   # found by fuzzing (0.1.1)
            return cls_(**raw)

        size = d.get("size")
        if not (isinstance(size, list | tuple) and len(size) == 2):
            raise ValueError("size must be [width, height]")
        tl = cls(size=tuple(size), fps=d.get("fps"))
        for what in ("shots", "titles"):
            if not isinstance(d.get(what, []), list) or len(d.get(what, [])) > MAX_SHOTS:
                raise ValueError(f"{what} must be a list of at most {MAX_SHOTS}")
        shots = [fields(Shot, s, "shot") for s in d.get("shots", [])]
        for i, s in enumerate(shots, 1):
            if not isinstance(s.source, str):
                raise ValueError(f"shot {i}: source must be a path")
            s.start = _num(f"shot {i} start", s.start, 0.0, MAX_AT)
            s.seconds = _num(f"shot {i} seconds", s.seconds, 0.0, MAX_SECONDS, lo_open=True)
            s.still, s.sound, s.voice = bool(s.still), bool(s.sound), bool(s.voice)
            s.lead = _num(f"shot {i} lead", s.lead, 0.0, 30.0)
            s.tail = _num(f"shot {i} tail", s.tail, 0.0, 30.0)
            if not isinstance(s.id, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", s.id):
                raise ValueError(f"shot {i}: id must be 1 to 64 letters, digits, dots, dashes or underscores")
            if s.lut is not None:
                from . import grade
                if not isinstance(s.lut, str):
                    raise ValueError(f"shot {i}: lut must be a path to a .cube file")
                if from_agent:                              # refused before the file is opened at all
                    from . import config
                    ok, why = config.allowed_for_agents(s.lut)
                    if not ok:
                        raise PermissionError(f"an agent may not use the LUT {s.lut}: {why}")
                grade.read_cube(s.lut)
        if len({s.id for s in shots}) < len(shots):
            raise ValueError("two shots share an id; each shot's id must be its own")
        titles = [fields(Title, t, "title") for t in d.get("titles", [])]
        for i, t in enumerate(titles, 1):
            if not isinstance(t.words, str) or len(t.words) > MAX_WORDS:
                raise ValueError(f"title {i}: words must be text of at most {MAX_WORDS} characters")
            t.at = _num(f"title {i} at", t.at, 0.0, MAX_AT)
            t.seconds = _num(f"title {i} seconds", t.seconds, 0.0, MAX_SECONDS, lo_open=True)
            if t.options is not None and not isinstance(t.options, dict):
                raise ValueError(f"title {i}: options must be an object")   # found by fuzzing (0.1.1)
            t.options = _title_options(dict(t.options or {}), tl.size)
            from .text import check_fits
            check_fits(t.words, frame=tl.size, **t.options)
            if t.shot is not None and not (isinstance(t.shot, int) and 1 <= t.shot <= len(shots)):
                raise ValueError(f"title {i}: there is no shot {t.shot}")
            t.within = bool(t.within) and t.shot is not None
        music = fields(Song, d["song"], "song") if d.get("song") else None
        if music is not None:
            music.start = _num("song start", music.start, 0.0, MAX_AT)
            music.gain_db = _num("song gain_db", music.gain_db, -60.0, 24.0)
        if from_agent:                                      # before any file is looked at, so an error never
            from . import config  # tells an agent what exists outside its folders
            for src in [s.source for s in shots] + ([music.source] if music else []):
                ok, why = config.allowed_for_agents(src)
                if not ok:
                    raise ValueError(f"refused: {why}")
        if music is not None and Path(music.source).is_file():
            _check_song_start(music)
        tl.shots, tl.titles, tl.music = shots, titles, music
        tl.snapped = d.get("snapped") if isinstance(d.get("snapped"), str) else None
        notes = d.get("notes", [])
        if not isinstance(notes, list):
            raise ValueError("notes must be a list")   # found by fuzzing (0.1.1)
        tl.notes = [notes_mod.load(n) for n in notes[:100]]
        tl._kept = list(tl.notes)
        edits = d.get("edits", [])
        if not isinstance(edits, list):
            raise ValueError("edits must be a list")
        tl.edits = [notes_mod.load(n) for n in edits[:1000]]
        dis = d.get("dissolves", {})
        if not isinstance(dis, dict):
            raise ValueError("dissolves must be an object")
        tl.dissolves = {int(k): _num(f"dissolve {k}", v, 0.0, 10.0, lo_open=True) for k, v in dis.items()}
        fx = d.get("sound_effects", {})
        if not isinstance(fx, dict) or not all(isinstance(v, list) for v in fx.values()):
            raise ValueError("sound_effects must be an object of track names to lists of setting names")
        for track, names in fx.items():
            tl.effects(str(track), *names)                          # names only, each checked (D66)
        g = d.get("grade")
        if g is not None:
            if not isinstance(g, dict) or set(g) - {"look", "lut", "strength", "exposure", "contrast", "saturation",
                                                     "warmth", "tint"}:
                raise ValueError("grade must be an object of look, lut, strength, exposure, contrast, saturation, "
                                 "warmth and tint")
            for k in ("look", "lut"):
                if g.get(k) is not None and not isinstance(g[k], str):
                    raise ValueError(f"grade {k} must be text")
            for k in ("strength", "exposure", "contrast", "saturation", "warmth", "tint"):
                if g.get(k) is not None and (isinstance(g[k], bool) or not isinstance(g[k], (int, float))):
                    raise ValueError(f"grade {k} must be a number")
            if from_agent and isinstance(g.get("lut"), str):
                from . import config
                ok, why = config.allowed_for_agents(g["lut"])
                if not ok:
                    raise PermissionError(f"an agent may not use the LUT {g['lut']}: {why}")
            tl.grade(**g)
        if d.get("letterbox") is not None:
            tl.letterbox(d["letterbox"])
        vol = d.get("volume", {})
        if not isinstance(vol, dict) or not all(isinstance(v, list) and len(v) == 2 and all(isinstance(x, list) for x in v)
                                                for v in vol.values()):
            raise ValueError("volume must be an object of track names to [times, gains in dB]")
        for track, (ts, gs) in vol.items():
            tl.volume(str(track), ts, gs)
        cues = d.get("sounds", [])
        if not isinstance(cues, list) or len(cues) > MAX_SHOTS:
            raise ValueError(f"sounds must be a list of at most {MAX_SHOTS}")
        for i, raw in enumerate(cues, 1):
            c = fields(Cue, raw, "sound")
            if not isinstance(c.source, str):
                raise ValueError(f"sound {i}: source must be a path")
            c.at = _num(f"sound {i} at", c.at, 0.0, MAX_AT)
            c.gain_db = _num(f"sound {i} gain_db", c.gain_db, -60.0, 24.0)
            c.offset = _num(f"sound {i} offset", c.offset, 0.0, MAX_SECONDS)
            if c.seconds is not None:
                c.seconds = _num(f"sound {i} seconds", c.seconds, 0.0, MAX_SECONDS, lo_open=True)
            if c.align not in ("attack", "peak", "start"):
                raise ValueError(f"sound {i}: align must be attack, peak or start")
            _check_pan(c.pan)
            c.pan = _pan_value(c.pan)
            for k in ("licence", "credit"):
                v = getattr(c, k)
                if v is not None and (not isinstance(v, str) or len(v) > 500):
                    raise ValueError(f"sound {i}: {k} must be text of at most 500 characters")
            if from_agent:
                from . import config
                ok, why = config.allowed_for_agents(c.source)
                if not ok:
                    raise PermissionError(f"an agent may not use the sound {c.source}: {why}")
            tl.cues.append(c)
        voices = d.get("narration", [])
        if not isinstance(voices, list) or len(voices) > 100:
            raise ValueError("narration must be a list of at most 100")
        for i, raw in enumerate(voices, 1):
            v = fields(Voice, raw, "narration")
            if not isinstance(v.source, str):
                raise ValueError(f"narration {i}: source must be a path")
            v.at = _num(f"narration {i} at", v.at, 0.0, MAX_AT)
            v.start = _num(f"narration {i} start", v.start, 0.0, MAX_AT)
            v.gain_db = _num(f"narration {i} gain_db", v.gain_db, -60.0, 24.0)
            if v.seconds is not None:
                v.seconds = _num(f"narration {i} seconds", v.seconds, 0.0, MAX_SECONDS * 6, lo_open=True)
            if from_agent:
                from . import config
                ok, why = config.allowed_for_agents(v.source)
                if not ok:
                    raise PermissionError(f"an agent may not use the voice {v.source}: {why}")
            tl.voices.append(v)
        caps = d.get("captions", [])
        if not isinstance(caps, list) or len(caps) > 5000:
            raise ValueError("captions must be a list of at most 5000 [start, end, words]")
        for i, c in enumerate(caps, 1):
            if not (isinstance(c, list) and len(c) == 3 and isinstance(c[2], str) and len(c[2]) <= MAX_WORDS):
                raise ValueError(f"caption {i} must be [start, end, words]")
            a = _num(f"caption {i} start", c[0], 0.0, MAX_AT)
            b = _num(f"caption {i} end", c[1], a, MAX_AT, lo_open=True)
            tl.captions.append((a, b, c[2]))
        amb = d.get("room")
        if amb is not None:
            if not isinstance(amb, dict) or set(amb) - {"level_db", "room", "tracks"}:
                raise ValueError("room must be an object of level_db, room and tracks")
            tl.room(amb.get("level_db", -18.0), room=amb.get("room", "hall"),
                    tracks=tuple(amb.get("tracks", ("music", "effects"))))
        if from_agent:
            from . import config
            luts = [s.lut for s in shots if s.lut] + ([tl.grading.lut] if tl.grading is not None and tl.grading.lut else [])
            for lut in luts:
                ok, why = config.allowed_for_agents(lut)
                if not ok:
                    raise PermissionError(f"an agent may not use the LUT {lut}: {why}")
        return tl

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

    def to_otio(self, path, *, name: str = "niveuler cut", overwrite: bool = False) -> Path:
        """Write the cut as an OpenTimelineIO file (.otio) for DaVinci Resolve and other editors (see _otio).
        Same rules as save(): never among originals; replaces an earlier .otio, other files only with overwrite.
        OTIO carries no colour: a grade on the cut is written beside it as a .cube of the same name (load it on
        the timeline's node in Resolve), and shots' own LUTs are listed in the notes."""
        from ._otio import export
        from .plan import check_write, json_with
        p = check_write(path, overwrite=overwrite, ours=json_with("OTIO_SCHEMA"))
        out = export(self, p, name=name)
        look, bars = self._grading()
        if look is not None:
            cube = check_write(p.with_suffix(".cube"), overwrite=overwrite, ours=_our_cube)   # never someone's own LUT
            look.save_plan(cube, overwrite=True).apply()
            self.notes.append(f"the grade ({look}) is in {cube.name}: apply it to the whole timeline in your editor")
        if bars:
            self.notes.append(f"add a {bars} letterbox in your editor (OTIO has no frame lines)")
        luts = sorted({Path(s.lut).name for s in self.shots if s.lut})
        if luts:
            self.notes.append(f"shots use their own LUTs, which OTIO cannot carry: {', '.join(luts)}")
        if self.cues:
            self.notes.append(f"{len(self.cues)} sound effect(s) placed with tl.sound are not in the OTIO file; "
                              f"render the cut and use its effects stem (tl.stems_plan)")
        if self.voices:
            self.notes.append(f"{len(self.voices)} narration recording(s) are not in the OTIO file; render the cut and "
                              f"use its dialogue stem (tl.stems_plan)")
        if self.captions:
            self.notes.append("captions are not in the OTIO file; write them with tl.subtitles_plan and import them")
        if any(s.lead or s.tail for s in self.shots):
            self.notes.append("J and L cuts (lead, tail) are not in the OTIO file; extend those clips' sound there")
        if self.ambience:
            self.notes.append("the room (tl.room) is not in the OTIO file; it is in the rendered cut's room stem")
        return out

    def _mix(self, path: Path, ceiling_db: float | None = None, codec: str | None = None) -> None:
        from ._render import mix
        mix(self, path, ceiling_db, codec)

    def plan(self, output, *, overwrite: bool = False, draft: bool = False) -> Plan:
        """Plan rendering the cut: every shot fitted to the frame (theme.fit), titles faded in and out,
        sound mixed at the theme loudness, all encoded once (see _render). The file's name picks the format:
        .mov (ProRes, or theme video_codec="dnxhr"), .mp4 (H.264, or HEVC or AV1), .mkv (lossless), .webm (VP9 with
        Opus), .gif or .webp (moving pictures, no sound), or a sound file (.wav, .mp3, .m4a ...) for the sound alone.
        `draft=True` renders small (640 pixels on the long side) and fast, without the checks, to see a cut before
        the full render (0.1.3)."""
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
        import sys
        th = sys.modules["niveuler.theme"]       # the module: nl.theme is the `with` helper
        base = th.get()
        changes: dict = {}
        if to is not None:
            key = str(to).strip().lower()
            if key in th.PRESETS:
                changes.update(th.PRESETS[key])
            elif key in th.SIZES:
                changes.update({k: v for k, v in th.SIZES[key].items() if k != "about"})
            else:
                raise ValueError(f"no destination called {to!r}; presets are {', '.join(th.PRESETS)}, sizes are "
                                 f"{', '.join(th.SIZES)}")
        if size is not None:
            named = size.strip().lower() if isinstance(size, str) else ""
            changes.update({k: v for k, v in th.SIZES[named].items() if k != "about"} if named in th.SIZES
                           else {"frame": th.size(size)})
        for k, v in (("fps", fps), ("video_codec", video), ("audio_codec", audio), ("quality", quality)):
            if v is not None:
                changes[k] = v
        with th.theme(base, **changes) as t:
            # only what the destination or the call names changes: a timeline's own size or rate stays otherwise
            resize = "frame" in changes or "fps" in changes
            cut = self.copy(size=tuple(t.frame) if "frame" in changes else None,
                            fps=t.fps if "fps" in changes else None) if resize else self
            plan = cut.plan(output, overwrite=overwrite, draft=draft)
        if cut is not self and plan.steps:          # the render is the copy's: hand its mix and notes back
            last, run = plan.steps[-1], plan.steps[-1].run

            def back(run=run):
                out = run()
                self.mixed = cut.mixed
                self.notes[:] = cut.notes
                return out
            last.run = back
        return plan
