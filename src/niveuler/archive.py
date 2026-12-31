# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The archive (0.1.5, #19): say what was done to an old file, and show a photograph as a museum shows it, with its
label beside it and nothing written over it.

    >>> nl.archive.label("The Gateway, from the harbour", "print.jpg", date="about 1930",
    ...                  source="family album", credit="scanned by me").save("label.png")
    >>> record = nl.archive.restoration("song_78rpm.wav", "song_clean.wav", "hiss reduced at 40%")
    >>> m = tl.manifest("film.mp4"); m.add_restoration(record)
"""
from __future__ import annotations

import os
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
from PIL import Image, ImageOps

from . import _color, _decode, _probe, text
from .catalog import sha256
from .plan import Plan, Step
from .result import Result

FIELD = 200        # characters in one field of a label or one line of a record
TONE_SR = 8000     # the rate a reference tone is looked for at
TONE_WINDOW = 65536  # samples in each window of the search: bins 0.12 Hz apart


def _words(name: str, value: object) -> str:
    if not isinstance(value, str) or len(value) > FIELD:
        raise ValueError(f"{name} is text of at most {FIELD} characters")
    return " ".join(value.split())


class Restoration(Result):
    """What was done to an old file: the original and the restored file, each by name and content fingerprint,
    and the steps between them in your words."""

    kind = "restoration"

    def __init__(self, original: dict[str, Any], restored: dict[str, Any], done: list[str]):
        self.original, self.restored, self.done = original, restored, done

    def _fields(self) -> dict[str, Any]:
        return {"original": dict(self.original), "restored": dict(self.restored), "done": list(self.done)}

    def __str__(self) -> str:
        return "\n".join([f"{Path(self.restored['path']).name} restored from {Path(self.original['path']).name}:",
                          *(f"  {d}" for d in self.done)])


def by_year(photos: Iterable[str | os.PathLike[str]],
            captions: Mapping[str, str] | None = None) -> pd.DataFrame:
    """Photographs in the order of their years, for material with no camera date.

    - `captions`: your captions, by file name or full path. The first year in a caption (1800 to 2099) dates the
      picture, ahead of the file's own date, since a scan is dated when it was scanned.
    - Without one, a year in the file's name ("Paris, 1889.jpg"): archives name scans by what they show (0.1.5).
    - Without either, the camera date, if there is one.

    Returns path, year and dated_by ("caption", "name", "camera" or empty), oldest first; undated pictures come last, in the
    order given. Nothing in any file is changed."""
    said = captions or {}
    rows: list[dict[str, Any]] = []
    for item in photos:
        p = Path(item).expanduser()
        if not p.is_file():
            raise FileNotFoundError(f"{p}: no such photograph: check the path")
        year, how = None, ""
        years = r"(?<!\d)(1[89]\d\d|20\d\d)(?!\d)"
        found = re.search(years, said.get(str(item)) or said.get(p.name) or "")
        counter = re.fullmatch(r"[A-Za-z]{1,6}[_-]?\d{3,}([_-]\d+)?", p.stem)   # IMG_1987, DSC01987: a camera's count
        named = None if counter else re.search(years, p.stem)
        if found:
            year, how = int(found[1]), "caption"
        elif named:
            year, how = int(named[1]), "name"
        else:
            try:
                taken = str(_probe.photo_fields(p).get("taken_at") or "")
            except Exception:  # a file that cannot be read is undated, not a reason to stop
                taken = ""
            if taken[:4].isdigit():
                year, how = int(taken[:4]), "camera"
        rows.append({"path": str(p), "year": year, "dated_by": how})
    rows.sort(key=lambda r: (r["year"] is None, r["year"] or 0))
    return pd.DataFrame(rows, columns=["path", "year", "dated_by"]).astype({"year": "Int64"})


def table(photos: Iterable[str | os.PathLike[str]], *, order: str = "year",
          captions: Mapping[str, str] | None = None) -> pd.DataFrame:
    """The photographs of an exhibit as a table, a row for each museum label: path, title, year and dated_by.

    - `order`: "year" (as `by_year` dates them, oldest first, undated last), "name" (by file name, numbers read as
      numbers, so 2 comes before 10) or "added" (the order you gave them).
    - `captions`: your captions, by file name or full path. A caption is the picture's title; without one the file's
      name is.

        >>> for row in nl.archive.table(photos, order="name", captions=said).itertuples():
        ...     nl.archive.label(row.title, row.path).save(f"label-{row.Index:02d}.png")"""
    if order not in ("year", "name", "added"):
        raise ValueError(f'order is "year", "name" or "added", not {order!r}')
    said = captions or {}
    given = list(photos)
    dated = by_year(given, captions)
    year = {str(r.path): (r.year, r.dated_by) for r in dated.itertuples()}
    paths = [str(Path(p).expanduser()) for p in given]
    if order == "year":
        paths = [str(p) for p in dated.path]
    elif order == "name":
        paths.sort(key=lambda p: [int(t) if t.isdecimal() else t.casefold()
                                  for t in re.split(r"(\d+)", Path(p).name)])
    words = {str(Path(p).expanduser()): said.get(str(p)) or said.get(Path(p).name) or "" for p in given}
    rows = [{"path": p, "title": " ".join(words[p].split())[:FIELD] or Path(p).stem, "year": year[p][0],
             "dated_by": year[p][1]} for p in paths]
    return pd.DataFrame(rows, columns=["path", "title", "year", "dated_by"]).astype({"year": "Int64"})


def restoration(original: str | os.PathLike[str], restored: str | os.PathLike[str], *done: object) -> Restoration:
    """Record a restoration: which file it came from, which file came out, and what was done.

    Each step is text ("speed corrected from 76 to 78 rpm") or the result of a niveuler step, such as what
    `nl.audio.clean` returned, whose first line is kept. niveuler records what you tell it: it cannot compare two
    files and find out what changed. Keep the original; the record is how someone gets back to it."""
    if not done:
        raise ValueError("say what was done: a restoration record with no steps records nothing")
    if len(done) > 50:
        raise ValueError("at most 50 steps")
    steps = [_words("each step", d if isinstance(d, str) else str(d).split("\n")[0][:FIELD]) for d in done]
    files = []
    for name in (original, restored):
        p = Path(name).expanduser()
        if not p.is_file():
            raise FileNotFoundError(f"{p}: no such file: check the path")
        files.append({"id": sha256(p), "path": str(p.resolve())})
    if files[0]["id"] == files[1]["id"]:
        raise ValueError("the restored file is the original, byte for byte: nothing was done to it: pass the restored copy")
    return Restoration(files[0], files[1], steps)


def label(title: str, photo: str | os.PathLike[str] | None = None, *, date: str = "", place: str = "", source: str = "", credit: str = "",
          frame: tuple[int, int] = (1920, 1080), like: Any = None, ground: str = "#f2efe8", ink: str = "#1c1b19",
          language: str | None = None, font: Any = None) -> Image.Image:
    """A museum label as a picture: the photograph (if given) on a plain ground, whole and as it is, and under it
    the title, the date and place, then the source and the credit. Nothing is written over the photograph, nothing
    is graded, and it is never enlarged.

    Returns an RGB image: `.save()` it, then add the file to a cut as a still. `like=` takes a film's shape."""
    head = _words("title", title)
    if not head:
        raise ValueError("a label needs a title")
    when = ", ".join(x for x in (_words("date", date), _words("place", place)) if x)
    lines = [(head, 0.045), (when, 0.028), (_words("source", source), 0.024), (_words("credit", credit), 0.024)]
    if like is not None:
        from .effects import shape_of
        frame = shape_of(like, long_side=4096)
    W, H = frame
    if W < 160 or H < 160 or W * H > 8192 * 8192:
        raise ValueError(f"a {W}x{H} frame cannot hold a label: pass a larger frame")
    margin, gap = int(min(W, H) * 0.06), int(min(W, H) * 0.012)
    sizes = [max(10, int(min(W, H) * share)) for words, share in lines if words]
    blocks = [text.render(words, size=size, color=ink, width=W - 2 * margin, align="left", language=language, font=font)
              for words, size in zip([w for w, _ in lines if w], sizes)]
    under = sum(b.height for b in blocks) + gap * (len(blocks) - 1)
    room = H - 2 * margin - under - (margin // 2 if photo is not None else 0)
    if room < (H // 4 if photo is not None else 0):
        raise ValueError(f"the label's text does not fit a {W}x{H} frame: give shorter lines")
    out = Image.new("RGB", (W, H), ground)
    y = margin + (room if photo is not None else room // 2)
    if photo is not None:
        path = Path(photo).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"{path}: no such photograph: check the path")
        with Image.open(_decode.as_png(str(path))) as f:
            picture = _color.to_srgb(ImageOps.exif_transpose(f)).convert("RGBA")
        picture.thumbnail((W - 2 * margin, room), Image.Resampling.LANCZOS)     # only ever smaller
        out.paste(picture, ((W - picture.width) // 2, margin + (room - picture.height) // 2), picture)
        y += margin // 2
    for b, size in zip(blocks, sizes):
        out.paste(b, (margin - int(size * 0.25), y), b)        # less render's own padding: one left edge
        y += b.height + gap
    return out


# ------------------------------------------------------------ speed and pitch of a transfer

def find_tone(sound: npt.NDArray[Any], sr: int, expected: float, *, within: float = 0.1) -> float:
    """The frequency of the strongest steady tone within `within` (a share) of `expected`, in Hz. Raises when nothing
    there stands clearly above its surroundings."""
    x = np.asarray(sound, float)
    x = x.mean(axis=1) if x.ndim == 2 else x
    if len(x) < sr:
        raise ValueError("finding a tone needs at least a second of sound")
    size = min(TONE_WINDOW, len(x))
    window = np.hanning(size)
    spectra = [np.abs(np.fft.rfft(x[at:at + size] * window, TONE_WINDOW)) ** 2
               for at in range(0, len(x) - size + 1, size // 2)]
    power = np.mean(spectra, axis=0)
    step = sr / TONE_WINDOW
    lo, hi = int(expected * (1 - within) / step), int(np.ceil(expected * (1 + within) / step))
    lo, hi = max(1, lo), min(len(power) - 2, hi)
    if hi <= lo:
        raise ValueError(f"{expected:g} Hz is out of the range this can look in (up to {sr / 2:g} Hz): pass a lower expected=")
    k = lo + int(np.argmax(power[lo:hi + 1]))
    if k in (lo, hi) or power[k] <= 30 * float(np.median(power[lo:hi + 1])) + 1e-20:
        raise ValueError(f"no clear tone within {within:.0%} of {expected:g} Hz: give measured=, or start= and "
                         f"seconds= of a stretch where the reference sounds alone")
    a, b, c = np.log(power[k - 1:k + 2] + 1e-30)
    shift = float(0.5 * (a - c) / (a - 2 * b + c))
    return float((k + shift) * step)


def pitch(recording: str | os.PathLike[str], output: str | os.PathLike[str], *, expected: float,
          measured: float | None = None, start: float = 0.0, seconds: float = 60.0,
          overwrite: bool = False) -> Plan:
    """A plan that corrects a transfer's speed, and with it its pitch, from a reference of known frequency: a tape or
    disc played a little fast is slowed by the same amount, so both come back together.

    - `expected`: what the reference should be in Hz: a tuning fork or announced pitch, or the mains hum (50 or 60).
    - `measured`: what it is in this transfer. Left out, the strongest steady tone near `expected` (within 10%) is
      looked for in `seconds` of sound from `start`; in music, pick a stretch where only the reference sounds.
    - `output`: a .wav or .flac file. The original is only read.

    After `apply()`, `plan.check` is the restoration record to add to a manifest. A wrong reference gives a wrong
    speed: listen to the result against something you trust.

        >>> done = nl.archive.pitch("reel.wav", "reel-corrected.wav", expected=50, measured=51.2).apply()
        >>> manifest.add_restoration(done.check)"""
    from . import _ff, _probe, audio
    from .plan import check_write
    src, out = Path(recording).expanduser(), Path(output).expanduser()
    if not src.is_file():
        raise FileNotFoundError(f"{src}: no such recording: check the path")
    if out.suffix.lower() not in (".wav", ".flac"):
        raise ValueError("a corrected transfer is written as .wav or .flac, so nothing more is lost")
    if not 20 <= expected <= 3900:
        raise ValueError("expected is a frequency from 20 to 3900 Hz")
    if measured is None:
        heard = audio.read(src, sr=TONE_SR, channels=1, start=start, dur=seconds)
        measured = find_tone(heard, TONE_SR, expected)
    if not measured > 0 or not 0.5 <= expected / measured <= 2.0:
        raise ValueError(f"a correction from {measured:g} Hz to {expected:g} Hz is more than twice or less than half: "
                         f"check the two numbers")
    factor = expected / measured
    fields = _probe.av_fields(src)
    rate = int(fields["sample_rate"] or 0)
    if not rate:
        raise ValueError(f"{src.name} has no sound: pass the recording of the transfer")
    done = (f"speed and pitch corrected by {factor:.5f}: a reference of {expected:g} Hz was measured at "
            f"{measured:.2f} Hz")
    plan = Plan(f"correct the speed of {src.name}", overwrite=overwrite)

    def run() -> None:
        target = check_write(out, overwrite=overwrite)
        tmp = target.with_name(f".{target.stem}.{os.getpid()}.part{target.suffix}")
        codec = ["-c:a", "pcm_s24le"] if target.suffix.lower() == ".wav" else ["-c:a", "flac"]
        try:
            r = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(src), "-map", "0:a:0", "-af",
                         f"asetrate={round(rate * factor)},aresample={rate}:resampler=swr:filter_size=64", *codec,
                         str(tmp)], capture_output=True, text=True)
            if r.returncode != 0:
                raise RuntimeError(_ff.explain("FFmpeg could not correct the speed", r.stderr))
            tmp.replace(target)
        finally:
            tmp.unlink(missing_ok=True)
        plan.check = restoration(src, target, done)

    length = float(fields["dur_s"] or 0) / factor
    plan.steps.append(Step(done, [str(out)], est_bytes=int(length * rate * 3 * int(fields["channels"] or 2)),
                           est_seconds=max(1.0, length / 50), run=run))
    plan.notes.append(f"{'longer' if factor < 1 else 'shorter'} by {abs(1 / factor - 1):.2%} than the transfer")
    return plan
