# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Sound that leads (issue #13, minimum viable in 0.1.5): J cuts proposed before they are applied, chosen silence or
room tone over a span or a few frames before an impact, and the review's note when one song covers the whole film.

Silence is volume automation (tl.volume) down to its floor, -60 dB, merged with any automation already there. Not
yet: L cuts proposed, cutting the music to the picture (dropping a bar), and the named moves (drop-out before a
swell, a rising drone)."""
from __future__ import annotations

from pathlib import Path

import numpy as np

SILENT_DB = -60.0        # the floor of tl.volume
ROOM_DB = -18.0          # room tone: the location sound kept, low
WALL_AFTER_S = 90.0      # the wall-of-music note only for films longer than this
RAMP_S = 0.04            # into and out of a silence: short enough to read as a cut, long enough not to click


def _starts(tl) -> list[float]:
    return [0.0] + tl.cuts()


def _has_sound(s) -> bool:
    return not s.still and s.sound


def prelap(tl, shot: int | None = None, seconds: float = 0.5):
    """With no shot: proposals, as [{"shot", "seconds", "why"}], for each clip whose sound can start before its
    picture (it has sound, and that much of the clip before its in point); nothing is changed. With a shot: that
    shot's sound leads its picture by `seconds` (a J cut)."""
    if not 0 < float(seconds) <= 30:
        raise ValueError(f"seconds must be more than 0 and at most 30, not {seconds!r}")
    if shot is None:
        props = []
        for i, s in enumerate(tl.shots[1:], 2):
            if _has_sound(s) and s.start > 0.05 and not s.lead:
                lead = round(min(float(seconds), s.start), 3)
                why = ("someone speaks in it: hear them before we see them" if s.voice
                       else "its sound can pull us into the shot before the picture changes")
                props.append({"shot": i, "seconds": lead, "why": why})
        return props
    if not isinstance(shot, int) or isinstance(shot, bool) or not 1 <= shot <= len(tl.shots):
        raise ValueError(f"there is no shot {shot!r}: shots are numbered 1 to {len(tl.shots)}")
    s = tl.shots[shot - 1]
    if not _has_sound(s):
        raise ValueError(f"shot {shot} has no sound to lead its picture")
    if s.start < float(seconds) - 1e-6:
        raise ValueError(f"shot {shot} starts {s.start:.2f} s into its clip: not room for {float(seconds):.2f} s of "
                         f"sound before it; lead at most {s.start:.2f} s")
    s.lead = round(float(seconds), 3)
    return tl


def cut_sound(tl, at: float | None = None, seconds: float | None = None, *, to: str = "silence",
              before: int | None = None, frames: int = 3, tracks=None):
    """Chosen silence: every sound track drops to silence (or, with to="room tone", the clips' own sound stays, low)
    from `at` for `seconds`; or, with `before=n`, for `frames` frames just before shot n, so its impact lands out of
    quiet. Automation already on a track is kept around the span."""
    if to not in ("silence", "room tone"):
        raise ValueError(f"to is \"silence\" or \"room tone\", not {to!r}")
    if before is not None:
        if at is not None or seconds is not None:
            raise ValueError("give at= and seconds=, or before= and frames=, not both")
        if not isinstance(before, int) or isinstance(before, bool) or not 2 <= before <= len(tl.shots):
            raise ValueError(f"before is a shot from 2 to {len(tl.shots)}, not {before!r}")
        if isinstance(frames, bool) or not isinstance(frames, int) or not 1 <= frames <= 250:
            raise ValueError(f"frames is from 1 to 250, not {frames!r}")
        end = _starts(tl)[before - 1]
        at, seconds = max(0.0, end - frames / tl.fps), min(end, frames / tl.fps)
    if at is None or seconds is None:
        raise ValueError("give at= and seconds= (or before= and frames=)")
    at, seconds = float(at), float(seconds)
    if at < 0 or seconds <= 0 or at + seconds > tl.duration + 1e-6:
        raise ValueError(f"the silence must lie inside the cut (0 to {tl.duration:.2f} s), not {at:g} s for {seconds:g} s")
    names = list(tracks) if tracks is not None else ["music", "dialogue", "clips", "effects", *tl.tracks]
    for name in dict.fromkeys(names):
        tl._sound_track(name)
        floor = ROOM_DB if (to == "room tone" and name == "clips") else SILENT_DB
        ts, gs = tl.levels.get(name, [[], []])
        ts, gs = list(ts), list(gs)
        a, b = max(0.0, at - RAMP_S), at + seconds

        before_g, after_g = ((float(np.interp(x, ts, gs)) if ts else 0.0) for x in (a, b + RAMP_S))
        keep = [(t, v) for t, v in zip(ts, gs) if t < a or t > b + RAMP_S]
        new = keep + [(a, before_g), (at, floor), (b, floor), (b + RAMP_S, after_g)]
        if not any(t < a for t, _ in keep):
            new.insert(0, (0.0, before_g))
        if not any(t > b + RAMP_S for t, _ in keep):
            new.append((max(tl.duration, b + RAMP_S + 0.01), after_g))
        new.sort(key=lambda p: p[0])
        merged: list = []
        for t, v in new:
            if merged and abs(merged[-1][0] - t) < 1e-9 and merged[-1][1] != floor:
                merged[-1] = (t, v)
            elif not (merged and abs(merged[-1][0] - t) < 1e-9):
                merged.append((t, v))
        tl.volume(name, [round(t, 6) for t, _ in merged], [v for _, v in merged])
    return tl


def wall_of_music(tl) -> tuple[float, float, str] | None:
    """A review note when one song plays under the whole film at one level: nothing breathes (no voice it ducks
    under, no volume automation on it, no chosen silence)."""
    if tl.music is None or tl.duration < WALL_AFTER_S:      # a short reel under one song is normal
        return None
    if any(s.voice for s in tl.shots) or tl.levels.get("music") or tl.songs:
        return None
    from . import audio
    try:
        covers = min(tl.duration, audio.duration(tl.music.source) - tl.music.start) / tl.duration
    except Exception:
        covers = 1.0
    if covers < 0.95:
        return None
    return (0.0, tl.duration, f"{Path(tl.music.source).name} plays under the whole film at one level; a moment of "
                              f"silence (tl.cut_sound) or a voice it steps back for lets the film breathe")


def postlap(tl, shot: int | None = None, seconds: float = 0.5):
    """The L cut, as prelap is the J cut (0.1.5): with no shot, proposals [{"shot", "seconds", "why"}] for each clip
    whose sound can run on under the next shot (it has sound, the clip goes on that long after its out point, and
    the next shot is not someone speaking); nothing is changed. With a shot: its sound trails by `seconds`."""
    if not 0 < float(seconds) <= 30:
        raise ValueError(f"seconds must be more than 0 and at most 30, not {seconds!r}")
    if shot is None:
        props = []
        for i, s in enumerate(tl.shots[:-1], 1):
            nxt = tl.shots[i]
            if _has_sound(s) and not s.tail and not (nxt.voice and nxt.sound):
                room = tl._room(s, scaled=False) if s.speed == 1.0 and not s.reverse else 0.0
                if room > 0.05:
                    why = ("they are still speaking: let us hear the end of it over what comes next" if s.voice
                           else "its sound can carry us across the cut, so the change of picture is felt, not heard")
                    props.append({"shot": i, "seconds": round(min(float(seconds), room), 3), "why": why})
        return props
    if not isinstance(shot, int) or isinstance(shot, bool) or not 1 <= shot < len(tl.shots):
        raise ValueError(f"shot is from 1 to {len(tl.shots) - 1} (the last has nothing after it), not {shot!r}")
    s = tl.shots[shot - 1]
    if not _has_sound(s):
        raise ValueError(f"shot {shot} has no sound to run on")
    room = tl._room(s, scaled=False)
    if room < float(seconds) - 1e-6:
        raise ValueError(f"shot {shot}'s clip has {room:.2f} s after its out point: trail at most {room:.2f} s")
    s.tail = round(float(seconds), 3)
    return tl


def _drone_file(seconds: float, hz: float, rise: float) -> str:
    """A drone made here, no model (0.1.5): a low tone and its fifth over soft noise, its pitch rising by `rise`
    semitones and its level from silence, ending at full on the last sample. Cached by its settings."""
    import hashlib
    import wave

    from . import cache, config
    key = hashlib.sha256(f"drone1|{seconds:.3f}|{hz:.2f}|{rise:.2f}".encode()).hexdigest()[:16]
    path = cache.root() / "made-sounds" / f"drone-{key}.wav"
    if path.exists():
        return str(path)
    sr = 48000
    n = int(round(seconds * sr))
    t = np.arange(n) / sr
    f = hz * 2 ** (rise / 12 * (t / seconds) ** 2)                 # slow at first, faster near the hit
    ph = 2 * np.pi * np.cumsum(f) / sr
    rng = np.random.default_rng(7)
    noise = np.convolve(rng.standard_normal(n), np.ones(64) / 64, mode="same")
    x = 0.55 * np.sin(ph) + 0.25 * np.sin(1.5 * ph) + 0.2 * noise / max(1e-9, np.abs(noise).max())
    x *= (t / seconds) ** 1.5                                       # from nothing to full
    x = 0.5 * x / max(1e-9, np.abs(x).max())
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = config.new_temp(path.parent, "drone-", ".wav")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    tmp.replace(path)
    return str(path)


def drone(tl, before: int, seconds: float = 4.0, *, hz: float = 55.0, rise: float = 7.0, gain_db: float = -12.0,
          cut: bool = True):
    """The rising drone (0.1.5): a low drone climbs in pitch and level over the `seconds` before shot `before` and,
    with `cut=True`, stops dead on its first frame (the drop that makes the shot land). Made here, no model."""
    if not isinstance(before, int) or isinstance(before, bool) or not 2 <= before <= len(tl.shots):
        raise ValueError(f"before is a shot from 2 to {len(tl.shots)}, not {before!r}")
    if not 0.5 <= float(seconds) <= 60:
        raise ValueError(f"seconds is from 0.5 to 60, not {seconds!r}")
    if not 20 <= float(hz) <= 400 or not 0 <= float(rise) <= 24:
        raise ValueError("hz is from 20 to 400 and rise from 0 to 24 semitones")
    end = _starts(tl)[before - 1]
    seconds = min(float(seconds), end)
    if seconds < 0.5:
        raise ValueError(f"shot {before} starts {end:.2f} s in: not room for a drone before it")
    path = _drone_file(round(seconds, 3), float(hz), float(rise))
    tl.sound(path, end - seconds, align="start", gain_db=gain_db, licence="made by niveuler (no licence needed)",
             **({"seconds": seconds} if cut else {}))
    tl._note(f"a rising drone over the {seconds:.1f} s before shot {before}"
             + (", cut dead on its first frame" if cut else ""))
    return tl


def solo(tl, keep: str, at: float, seconds: float, *, by_db: float = -18.0):
    """Duck all but one (0.1.5): every sound track but `keep` drops by `by_db` from `at` for `seconds`, with the
    same short ramps as chosen silence, so one voice or sound stands alone; automation around the span is kept."""
    if not -60 <= float(by_db) < 0:
        raise ValueError(f"by_db is below 0 and at least -60, not {by_db!r}")
    names = [n for n in dict.fromkeys(["music", "dialogue", "clips", "effects", *tl.tracks]) if n != keep]
    if keep not in ["music", "dialogue", "clips", "effects", *tl.tracks]:
        raise ValueError(f"there is no sound track {keep!r}: the tracks are music, dialogue, clips, effects"
                         + "".join(f", {n}" for n in tl.tracks))
    at, seconds = float(at), float(seconds)
    if at < 0 or seconds <= 0 or at + seconds > tl.duration + 1e-6:
        raise ValueError(f"the span must lie inside the cut (0 to {tl.duration:.2f} s)")
    for name in names:
        tl._sound_track(name)
        ts, gs = (list(v) for v in tl.levels.get(name, [[], []]))
        a, b = max(0.0, at - RAMP_S), at + seconds
        g0, g1 = ((float(np.interp(x, ts, gs)) if ts else 0.0) for x in (a, b + RAMP_S))
        dip0, dip1 = ((float(np.interp(x, ts, gs)) if ts else 0.0) + float(by_db) for x in (at, b))
        keep_pts = [(t, v) for t, v in zip(ts, gs) if t < a or t > b + RAMP_S]
        inside = [(t, v + float(by_db)) for t, v in zip(ts, gs) if at < t < b]
        new = sorted(keep_pts + [(a, g0), (at, dip0), *inside, (b, dip1), (b + RAMP_S, g1)], key=lambda p: p[0])
        if not any(t < a for t, _ in keep_pts):
            new.insert(0, (0.0, g0))
        if not any(t > b + RAMP_S for t, _ in keep_pts):
            new.append((max(tl.duration, b + RAMP_S + 0.01), g1))
        tl.levels[name] = [[round(t, 4) for t, _ in new], [round(v, 3) for _, v in new]]
    tl._note(f"all but {keep} ducked {by_db:g} dB from {at:.2f} s for {seconds:.2f} s")
    return tl
