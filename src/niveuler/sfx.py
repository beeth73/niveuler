# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Sound effects that land where the picture changes (decision D22).

    >>> lib = register("~/Movies/MyYear/sfx")      # reads LICENCES.txt if the pack has one
    >>> print(lib)                                  # names, lengths, hit points, licences
    >>> shutter = lib.find("shutter").iloc[0]
    >>> place(mix, lib, shutter, at_s=24.0)         # the click lands at 24.0 s, not the file's start
    >>> on_times(mix, lib, shutter, cut_times, gain_db=-12)

Every sound has two hit points, measured once and cached by content: `attack_s`, the steepest rise
(the click of a shutter, the start of an impact) and `peak_s`, its loudest moment (the top of a
whoosh). Placing by the hit is what makes an effect feel synchronised; placing by the file start
is off by however much silence or swell the file begins with.

The pack folder is only read, and becomes protected like any scanned folder. Licences travel with
each placement into the mix's events, so a finished film can list what it used and under what terms.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from . import audio, cache
from .catalog import absolute, scan
from .result import Result

LICENCE_FILES = ("LICENCES.txt", "LICENSES.txt", "LICENCE.txt", "LICENSE.txt", "CREDITS.txt", "credits.txt")
FORMAT = 2                      # 2: the attack is the first hit, not the steepest (D74)
HSR = 22050


def parse_licences(text: str) -> dict[str, dict]:
    """Lines of `file  credit  licence` (fields separated by two or more spaces or a tab; the first field is the
    file name, the last the licence, anything between the credit or source), or `file: licence, credit`."""
    out = {}
    for line in text.splitlines():
        m = re.match(r"^\s*([^:\t]+\.\w+):\s+(.+?)\s*$", line)
        if m:                                           # door.wav: CC-BY 4.0, by A. Foley
            lic, _, credit = m.group(2).partition(",")
            out[m.group(1).strip()] = {"licence": lic.strip(), "credit": credit.strip()}
            continue
        parts = [p.strip() for p in re.split(r"\t+|\s{2,}", line.strip()) if p.strip()]
        if len(parts) >= 2 and "." in parts[0]:
            out[parts[0]] = {"licence": parts[-1], "credit": "  ".join(parts[1:-1])}
    return out


def hit_points(x: np.ndarray, sr: int = HSR) -> tuple[float, float]:
    """(attack_s, peak_s) of a mono sound: the first hit and the loudest 20 ms. The first hit is the first
    millisecond at 30% of the sound's loudest, so a knock of three thuds lands by its first thud, as an editor
    means, not by whichever thud rises fastest (D74)."""
    step = max(1, sr // 1000)
    n = len(x) // step
    if n < 3:
        return 0.0, 0.0
    e = np.abs(x[: n * step]).reshape(n, step).max(1)
    smooth = np.convolve(e, np.ones(20) / 20, mode="same")
    peak = int(np.argmax(smooth))
    top = e.max()
    attack = int(np.argmax(e >= 0.3 * top)) if top > 0 else 0
    return attack / 1000.0, peak / 1000.0


def _describe(path: Path, fid: str) -> dict:
    cdir = cache.root() / "sfx"
    cdir.mkdir(parents=True, exist_ok=True)
    key = cdir / f"{fid[:32]}.json"
    if key.exists():
        d = json.loads(key.read_text(encoding="utf-8"))
        if d.get("format") == FORMAT:
            return d
    x = audio.read(path, sr=HSR, channels=1, dur=30.0)[:, 0]   # hit points come from the first 30 s
    attack, peak = hit_points(x)
    d = {"format": FORMAT, "attack_s": round(attack, 3), "peak_s": round(peak, 3),
         "peak_db": round(audio.peak_db(x), 1)}
    key.write_text(json.dumps(d), encoding="utf-8")
    return d


def _tags(name: str) -> list[str]:
    words = re.split(r"[^a-zA-Z]+", Path(name).stem.lower())
    return [w for w in words if len(w) > 1]


class SfxLibrary(Result):
    """A sound-effects pack: one row per sound with tags, length, hit points, licence and credit."""

    kind = "sfx_library"

    def __init__(self, table: pd.DataFrame, root: str):
        self.table, self.root = table, root

    def find(self, *words: str) -> pd.DataFrame:
        """Sounds whose name contains every word (case does not matter)."""
        t = self.table
        for w in words:
            w = w.lower()
            t = t[t.tags.apply(lambda tags, w=w: any(w in x for x in tags)) | t.path.str.lower().str.contains(w, regex=False)]
        return t

    def unlicensed(self) -> pd.DataFrame:
        """The sounds with no licence recorded, to sort out before a film is shared."""
        return self.table[self.table.licence.isna()]

    def _fields(self) -> dict:
        return {"root": self.root, "sounds": self.table}

    def __str__(self) -> str:
        lines = [f"sound effects in {Path(self.root).name}: {len(self.table)} sounds, "
                 f"{len(self.unlicensed())} without a licence"]
        for r in self.table.itertuples():
            lic = r.licence if isinstance(r.licence, str) else "NO LICENCE"  # pandas turns None into NaN
            lines.append(f"  {r.short_id}  {Path(r.path).name:<28} {r.dur_s:5.1f} s  hit {r.attack_s:.2f}/{r.peak_s:.2f} s  {lic}")
        return "\n".join(lines)


def register(folder, *, licences: str | None = None) -> SfxLibrary:
    """Read a folder of sound effects (and its licence file, if any) into a library."""
    lib = scan(folder)
    root = Path(lib.attrs["root"])
    text = ""
    if licences:
        text = Path(licences).expanduser().read_text(errors="replace", encoding="utf-8")
    else:
        for name in LICENCE_FILES:
            if (root / name).is_file():
                text = (root / name).read_text(errors="replace", encoding="utf-8")
                break
    lic = parse_licences(text)
    rows = []
    for _, r in lib[lib.kind == "audio"].iterrows():
        d = _describe(absolute(lib, r), r.id)
        meta = lic.get(Path(r.path).name, {})
        rows.append({"id": r.id, "short_id": r.id[:6], "path": r.path, "tags": _tags(r.path), "dur_s": r.dur_s,
                     "attack_s": d["attack_s"], "peak_s": d["peak_s"], "peak_db": d["peak_db"],
                     "licence": meta.get("licence"), "credit": meta.get("credit")})
    cols = ["id", "short_id", "path", "tags", "dur_s", "attack_s", "peak_s", "peak_db", "licence", "credit"]
    return SfxLibrary(pd.DataFrame(rows, columns=cols), str(root))


def place(mix, lib: SfxLibrary, sound, at_s: float, *, align: str = "attack", gain_db: float = -6.0,
          fade_out: float = 0.05, max_s: float | None = None, track: str = "effects", pan=None) -> dict:
    """Put a sound on the mix so its hit lands at `at_s`, on the "effects" track unless told (0.1.3).
    pan:    where it sits in the room, or keyframes for a sound that moves (see `Mix.place`).

    align:  "attack" (default; clicks, impacts), "peak" (whooshes, risers) or "start" (the file start).
    max_s:  keep at most this many seconds after the hit (long ambiences), faded out.
    """
    if isinstance(sound, str):
        hit = lib.table[lib.table.id.str.startswith(sound)]
        if hit.empty:
            raise KeyError(f"no sound with id starting '{sound}'")
        sound = hit.iloc[0]
    offset = {"attack": sound.attack_s, "peak": sound.peak_s, "start": 0.0}[align]
    dur = None if max_s is None else offset + max_s
    x = audio.read(Path(lib.root) / sound.path, sr=mix.sr, dur=dur)
    lic = sound.licence if isinstance(sound.licence, str) else None
    return mix.place(x, at_s - offset, gain_db=gain_db, fade_out=fade_out, label=Path(sound.path).stem,
                     source=sound.path, licence=lic, track=track, pan=pan)


def on_times(mix, lib: SfxLibrary, sound, times, **kw) -> list[dict]:
    """Place the same sound at each time (cuts from a manifest, beats or drops from a SongMap)."""
    return [place(mix, lib, sound, t, **kw) for t in times]


def credits(events: pd.DataFrame, lib: SfxLibrary | None = None) -> list[str]:
    """One line per distinct sound used in a mix, with its credit and licence, for the film's description: library
    sounds (from `lib`) and sounds made by models (nl.sfx.generate, nl.sfx.foley; 0.1.3)."""
    used = events.dropna(subset=["source"]).source.unique() if len(events) else []
    t = lib.table.set_index("path") if lib is not None else pd.DataFrame()
    root = Path(lib.root).resolve() if lib is not None else None
    out = []
    lics = events.set_index("source").licence if len(events) and "licence" in events else pd.Series(dtype=object)

    def given(s):
        got = lics.get(s)
        got = got.dropna().iloc[0] if isinstance(got, pd.Series) and got.notna().any() else got
        return got if isinstance(got, str) else None
    for s in used:
        if not isinstance(s, str):
            continue
        if s.startswith(GENERATED):
            out.append(f"{s[len(GENERATED):]} ({given(s) or 'NO LICENCE'})")
            continue
        key = s
        if root is not None and Path(s).is_absolute():      # a pack sound placed on a timeline keeps its full path
            try:
                key = str(Path(s).resolve().relative_to(root))
            except ValueError:
                pass
        if key in t.index:
            r = t.loc[key]
            credit = r.credit if isinstance(r.credit, str) and r.credit else "no credit recorded"
            row_lic = r.licence if isinstance(r.licence, str) else (given(s) or "NO LICENCE")
            out.append(f"{Path(key).name}: {credit} ({row_lic})")
        else:                                                # a file of your own: named, with its licence if given
            out.append(f"{Path(s).name}: {given(s) or 'NO LICENCE RECORDED'}")
    return out


# ---- sounds made by models (0.1.3, D71) ------------------------------------------------------------------------

GENERATED = "generated: "      # how a made sound's source starts in a mix's events


class GeneratedSound(Result):
    """A sound a model made: the file (cached), its hit points, and where it came from, ready to place."""

    kind = "generated_sound"

    def __init__(self, path: Path, note: dict, cached: bool):
        self.path, self.note, self.cached = Path(path), note, cached
        mono = audio.read(self.path, sr=HSR, channels=1)[:, 0]
        self.seconds = len(mono) / HSR
        self.attack_s, self.peak_s = hit_points(mono, HSR)

    @property
    def licence(self) -> str:
        return self.note["licence"]

    @property
    def source(self) -> str:
        n = self.note
        how = "Foley" if n.get("foley") else "made"
        seed = f", seed {n['seed']}" if n.get("seed") is not None else ""
        return f'{GENERATED}{how} by {n["model"]} ({n["endpoint"]}{seed}) from "{n["prompt"]}"'

    def _fields(self) -> dict:
        return {"path": str(self.path), "seconds": round(self.seconds, 3), "attack_s": self.attack_s,
                "peak_s": self.peak_s, "cached": self.cached, **self.note}

    def __str__(self) -> str:
        n = self.note
        return (f'"{n["prompt"]}": {self.seconds:.2f} s by {n["model"]} via {n["endpoint"]}'
                f'{" (from the cache)" if self.cached else ""}; hit at {self.attack_s:.2f} s; licence: {n["licence"]}')

    def audio(self, sr: int = audio.SR) -> np.ndarray:
        """The sound as float32 (samples, channels)."""
        return audio.read(self.path, sr=sr)

    def place(self, mix, at_s: float, *, align: str = "attack", gain_db: float = -6.0, fade_out: float = 0.05,
              track: str = "effects", pan=None) -> dict:
        """Put the sound on a mix so its hit lands at `at_s`, as `place` does for a library sound; its model,
        prompt and licence go into the mix's events, so `credits(mix.events)` lists it."""
        offset = {"attack": self.attack_s, "peak": self.peak_s, "start": 0.0}[align]
        return mix.place(self.audio(mix.sr), at_s - offset, gain_db=gain_db, fade_out=fade_out,
                         label=self.note["prompt"][:40], source=self.source, licence=self.licence, track=track, pan=pan)


def generate(prompt: str, seconds: float = 3.0, *, endpoint=None, seed: int | None = None, loop: bool = False,
             refresh: bool = False) -> GeneratedSound:
    """A sound effect made from words by a model, through a sound endpoint added with nl.models.add (EXPERIMENTAL).

        >>> nl.models.add("sfx", "https://api.stability.ai", model="stable-audio-2.5", api="stability",
        ...               key_env="STABILITY_API_KEY")
        >>> door = nl.sfx.generate("a heavy wooden door slams in a stone hall", seconds=3)
        >>> door.place(mix, 12.0, pan="rear left")

    The words are sent to the endpoint as they are; nothing else is. The sound is cached by what was asked, so
    asking again is free; refresh=True makes a new one. A non-commercial licence is warned about before anything is
    made. See niveuler._soundgen for the four wire formats."""
    from . import _soundgen                      # experimental, and the only way in to nl.models from here (D55)
    path, note, cached = _soundgen.generate(prompt, float(seconds), endpoint=endpoint, seed=seed, loop=loop,
                                            refresh=refresh)
    return GeneratedSound(path, note, cached)


def foley(clip, prompt: str = "", *, start: float = 0.0, seconds: float | None = None, endpoint=None,
          seed: int | None = None, refresh: bool = False) -> GeneratedSound:
    """Sound made for a shot's own picture (Foley), by a video-to-audio model such as MMAudio on a 'sound' endpoint
    (EXPERIMENTAL). The span of `clip` from `start` for `seconds` is sent as a small silent MP4 (at most 640 px wide):
    only to an endpoint on this machine, or one added with allow_media=True. `prompt` may say what to listen for."""
    from . import _soundgen                      # experimental, and the only way in to nl.models from here (D55)
    path, note, cached = _soundgen.foley(Path(clip).expanduser(), prompt, start=start, seconds=seconds,
                                         endpoint=endpoint, seed=seed, refresh=refresh)
    return GeneratedSound(path, note, cached)
