# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Review a rendered film: black stretches, flash cuts, long freezes and loudness, in one decode; for surround
sound also silent speakers, phase, the LFE and the stereo fold-down (0.1.3, see niveuler._surround).

    >>> r = review("film.mp4")
    >>> print(r)              # a short written verdict
    >>> r.issues              # a DataFrame: start_s, end_s, kind, detail

These are the checks the year-end film ran on every version before anyone watched it. They catch
what is easy to miss at full speed: a 0.4 s shot that reads as a glitch, an unplanned black
gap, a render that froze, a mix that is too quiet for Instagram.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

import pandas as pd

from .result import Result
from . import _ff


COLS = ["start_s", "end_s", "severity", "kind", "detail"]


@dataclass(frozen=True)
class Rules:
    min_shot_s: float = 0.6        # shorter shots read as flashes (year-end film rule)
    scene_threshold: float = 0.3   # ffmpeg scene score that counts as a cut
    black_min_s: float = 0.08      # black runs shorter than this are ignored
    black_pixel: float = 0.10      # luma below this counts as black
    max_freeze_s: float = 8.0      # holds on stills are normal; a longer freeze is suspicious
    target_lufs: float | None = None       # None: the theme's loudness (-14 unless changed; a preset sets its own)
    lufs_tolerance: float = 1.0
    max_true_peak_db: float | None = None  # None: the theme's ceiling (-1 dB unless changed)


COLS = ["start_s", "end_s", "severity", "kind", "detail"]


@dataclass(repr=False)
class Review(Result):
    """A film's review: `issues` (start_s, end_s, severity, kind, detail), `cuts`, `shots`, `loudness`."""
    path: str
    duration_s: float | None
    cuts: list[float]
    loudness: dict
    issues: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=COLS))
    channels: pd.DataFrame | None = None   # surround sound only: each speaker's level, peak and seconds of sound (0.1.3)

    kind = "review"

    def _fields(self) -> dict:
        d = {"path": self.path, "ok": self.ok, "duration_s": self.duration_s, "loudness": self.loudness,
             "issues": self.issues, "cuts": self.cuts}
        if self.channels is not None:
            d["channels"] = self.channels
        return d

    @property
    def problems(self) -> pd.DataFrame:
        """Issues that are wrong whatever the intent: flash cuts, freezes, loudness, peaks."""
        return self.issues[self.issues.severity == "problem"]

    @property
    def ok(self) -> bool:
        """True when there are no problems. Items marked "look" (such as dips to black) still deserve a glance."""
        return self.problems.empty

    @property
    def shots(self) -> pd.DataFrame:
        """Shots between detected cuts: start_s, end_s, length_s."""
        edges = [0.0] + self.cuts + ([self.duration_s] if self.duration_s else [])
        s = pd.DataFrame({"start_s": edges[:-1], "end_s": edges[1:]})
        s["length_s"] = s.end_s - s.start_s
        return s

    def __str__(self) -> str:
        lines = [f"{os.path.basename(self.path)}: {self.duration_s or 0:.2f} s, {len(self.cuts) + 1} shots"]
        L = self.loudness
        if L.get("integrated_lufs") is not None:
            lines.append(f"loudness {L['integrated_lufs']:.1f} LUFS, range {L.get('range_lu', float('nan')):.1f} LU, "
                         f"true peak {L.get('true_peak_db', float('nan')):.1f} dB"
                         + (f" ({L['layout']})" if L.get("layout") else ""))
        if L.get("stereo_lufs") is not None:
            lines.append(f"folded to stereo {L['stereo_lufs']:.1f} LUFS, true peak "
                         f"{L.get('stereo_true_peak_db') if L.get('stereo_true_peak_db') is not None else float('nan'):.1f} dB")
        n_look = int((self.issues.severity == "look").sum())
        lines.append("no problems found" if self.ok else f"{len(self.problems)} problem(s)")
        if n_look:
            lines.append(f"{n_look} item(s) to look at, possibly intended")
        for r in self.issues.itertuples():
            end = f"-{r.end_s:.2f}" if pd.notna(r.end_s) and r.end_s != r.start_s else ""
            lines.append(f"  {r.start_s:7.2f}{end} s  {r.severity:7s} {r.kind}: {r.detail}")
        return "\n".join(lines)


_NUM = r"(-?\d+(?:\.\d+)?)"
# "look": may be intended (a dip to black), check it by eye. "problem": wrong whatever the intent.
SEVERITY = {"black": "look", "flash": "problem", "freeze": "problem", "loudness": "problem", "peak": "problem",
            "colour": "look",
            # surround sound (0.1.3, D70)
            "silent channel": "look", "phase": "problem", "fold-down": "problem", "lfe": "look",
            "fold-down clip": "problem", "fold-down peak": "look"}


def _run_ffmpeg(path: str, rules: Rules, has_audio: bool, has_video: bool = True) -> str:
    """FFmpeg's log for the picture checks, then (in a separate run) the loudness check. One run with both
    lets the two filter threads interleave their log lines (FFmpeg 7 and later), which garbled cut lines
    on CI now and then; separate runs keep every line whole. Sound decodes fast, so the cost is small."""
    vf = (f"blackdetect=d={rules.black_min_s}:pix_th={rules.black_pixel},"
          f"freezedetect=n=-60dB:d={rules.max_freeze_s},"
          f"select='gt(scene\\,{rules.scene_threshold})',showinfo")
    logs = []
    runs = [["-map", "0:v:0", "-vf", vf]] if has_video else []   # a sound file gets the sound checks only (0.1.3)
    if has_audio:
        runs.append(["-map", "0:a:0", "-af", "ebur128=peak=true"])
    for spec in runs:
        out = _ff.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, *spec, "-f", "null", "-"],
                      capture_output=True, text=True)
        if out.returncode != 0:
            raise RuntimeError(out.stderr.strip().splitlines()[-1] if out.stderr.strip() else "ffmpeg failed")
        logs.append(out.stderr)
    return "\n".join(logs)


def _parse(log: str) -> dict:
    blacks = [(float(a), float(b)) for a, b in
              re.findall(rf"black_start:{_NUM} black_end:{_NUM}", log)]
    starts = [float(x) for x in re.findall(rf"freeze_start: {_NUM}", log)]
    ends = [float(x) for x in re.findall(rf"freeze_end: {_NUM}", log)]
    freezes = list(zip(starts, ends + [None] * (len(starts) - len(ends))))
    cuts = sorted({round(float(t), 3) for t in re.findall(rf"\[Parsed_showinfo[^\]]*\].*?pts_time:{_NUM}", log)})
    summary = log[log.rfind("Summary:"):] if "Summary:" in log else ""
    def grab(label):
        m = re.search(rf"{label}:\s+{_NUM}", summary)
        return float(m.group(1)) if m else None
    loud = {"integrated_lufs": grab("I"), "range_lu": grab("LRA"), "true_peak_db": grab("Peak")}
    return {"blacks": blacks, "freezes": freezes, "cuts": cuts, "loudness": loud}


def review(path: str | os.PathLike, rules: Rules = Rules()) -> Review:
    """Decode a film once and report what a careful viewer would object to."""
    from ._probe import av_fields

    # a black run ending this close to the end is the fade out: blackdetect stops on the last frame's start, and
    # the sound often runs a frame past the picture, so 0.05 s read the final frame as a flash shot (0.1.2)
    END = 0.15
    path = os.fspath(path)
    if not os.path.isfile(path):
        raise FileNotFoundError(f"{path} is not a file")   # not FFmpeg's "file:...: No such file" (0.1.2)
    info = av_fields(path)
    dur = info["dur_s"]
    from ._probe import AUDIO
    sound_only = info.get("vcodec") is None or os.path.splitext(path)[1].lower() in AUDIO   # cover art is no picture
    p = _parse(_run_ffmpeg(path, rules, has_audio=info["acodec"] is not None, has_video=not sound_only))
    # The scene score misses cuts between black and a dark shot (little luma change), so the
    # edges of every black run count as cuts too. Edges within 0.1 s of a found cut are merged.
    cuts = list(p["cuts"])
    for t in (x for run in p["blacks"] for x in run):
        if 0.05 < t < (dur or float("inf")) - END and all(abs(t - c) > 0.1 for c in cuts):
            cuts.append(round(t, 3))
    p["cuts"] = sorted(cuts)
    rows = []

    def overlaps_black(a, b):
        return any(bs <= a + 0.05 and (b <= be + 0.05 or (dur is not None and be >= dur - END))
                   for bs, be in p["blacks"])

    for bs, be in p["blacks"]:
        edge = bs <= 0.05 or (dur is not None and be >= dur - END)
        if not edge:  # black at the very start or end is a fade, not a problem
            rows.append((bs, be, "black", f"{be - bs:.2f} s of black mid-film (a dip to black, or a gap?)"))
    edges = [0.0] + p["cuts"] + ([dur] if dur else [])
    for a, b in zip(edges[:-1], edges[1:]):
        if b - a < rules.min_shot_s and not overlaps_black(a, b):
            rows.append((a, b, "flash", f"{b - a:.2f} s shot (under {rules.min_shot_s} s reads as a glitch)"))
    for fs, fe in p["freezes"]:
        fe_ = fe if fe is not None else dur
        if not overlaps_black(fs, fe_ if fe_ is not None else fs):
            rows.append((fs, fe_, "freeze", f"picture frozen for over {rules.max_freeze_s:.0f} s"))
    L = p["loudness"]
    from .theme import get as _theme
    target = rules.target_lufs if rules.target_lufs is not None else _theme().loudness   # None: level left alone
    ceiling = rules.max_true_peak_db if rules.max_true_peak_db is not None else _theme().ceiling_db
    if target is not None and L["integrated_lufs"] is not None and abs(L["integrated_lufs"] - target) > rules.lufs_tolerance:
        rows.append((0.0, dur, "loudness", f"{L['integrated_lufs']:.1f} LUFS, target {target:.0f} "
                                           f"± {rules.lufs_tolerance:.0f}"))
    if L["true_peak_db"] is not None and L["true_peak_db"] > ceiling:
        rows.append((0.0, dur, "peak", f"true peak {L['true_peak_db']:.1f} dB, limit {ceiling:.0f} dB"))
    table = None
    if (info.get("channels") or 0) > 2 and info["acodec"] is not None:   # surround: what stereo and the LFE get
        from . import _surround
        got = _surround.check(path, int(info["channels"]), ceiling)
        if got is not None:
            more, table, extra = got
            rows += [(a, b if b is not None else dur, k, d) for a, b, k, d in more]
            L = {**L, **extra}
    colour = info.get("color")
    if colour and colour.startswith(("HDR", "wide gamut")):   # untagged is common and plays as Rec.709; these do not
        rows.append((0.0, dur, "colour", f"picture is {colour}: on ordinary screens and Instagram it looks washed out or "
                                         f"too bright unless converted to Rec.709, as niveuler's renders are (D43)"))
    issues = pd.DataFrame(rows, columns=["start_s", "end_s", "kind", "detail"])
    issues.insert(2, "severity", issues.kind.map(SEVERITY))
    issues = issues[COLS].sort_values("start_s", kind="stable")
    return Review(path, dur, p["cuts"], L, issues.reset_index(drop=True), table)
