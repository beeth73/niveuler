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

import numpy as np
import pandas as pd

from . import _ff
from .result import Result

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
    max_jump_lu: float = 6.0       # a bigger step in loudness at a cut is heard as a fault, not a choice (0.1.4)
    max_true_peak_db: float | None = None  # None: the theme's ceiling (-1 dB unless changed)
    dissolves: bool = True         # find slow dissolves too, which the scene score misses between dark pictures (0.1.3)
    # How slow dissolves are told apart (0.1.4: these were fixed numbers inside the finder). They were set on one
    # film, Moonlight, so a film unlike it may need others; the theme-blind test set checks them on many.
    dissolve_min_s: float = 0.5    # the shortest and longest dissolves looked for
    dissolve_max_s: float = 3.0
    dissolve_change: float = 0.2   # how different the pictures either side must be (contrast-scaled mean difference)
    dissolve_hold: float = 0.3     # how still each side must hold, as a share of that change (movement is not a dissolve)
    title_area: float = 0.3        # a change touching under this share of the frame is a title coming or going

    def __post_init__(self):
        if not 0.1 <= self.dissolve_min_s <= self.dissolve_max_s <= 30:
            raise ValueError("dissolve_min_s and dissolve_max_s are seconds, from 0.1 to 30, the shorter first")
        for k in ("dissolve_change", "dissolve_hold", "title_area"):
            v = getattr(self, k)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 < v < 10:
                raise ValueError(f"{k} is a positive number, not {v!r}")




@dataclass(repr=False)
class Review(Result):
    """A film's review: `issues` (start_s, end_s, severity, kind, detail), `cuts`, `shots`, `loudness`."""
    path: str
    duration_s: float | None
    cuts: list[float]
    loudness: dict
    issues: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=COLS))
    channels: pd.DataFrame | None = None   # surround sound only: each speaker's level, peak and seconds of sound (0.1.3)
    accepted: list = field(default_factory=list)   # issues accepted with a reason (tl.accept("review.<kind>"), 0.1.4)

    kind = "review"

    def _fields(self) -> dict:
        d = {"path": self.path, "ok": self.ok, "duration_s": self.duration_s, "loudness": self.loudness,
             "issues": self.by_basis, "cuts": self.cuts}
        if self.channels is not None:
            d["channels"] = self.channels
        if self.accepted:
            d["accepted"] = self.accepted
        return d

    @property
    def problems(self) -> pd.DataFrame:
        """Issues that are wrong whatever the intent: flash cuts, freezes, loudness, peaks."""
        return self.issues[self.issues.severity == "problem"]

    @property
    def by_basis(self) -> pd.DataFrame:
        """The issues with what each rests on: `basis` is measured (a number from the file against a limit), rule (an
        editorial rule of thumb a film may break on purpose) or model (a model's opinion) (0.1.5)."""
        out = self.issues.copy()
        out["basis"] = [basis_of(k) for k in out.kind]
        return out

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
            lines.append(f"  {r.start_s:7.2f}{end} s  {r.severity:7s} {r.kind}: {r.detail} [{basis_of(r.kind)}]")
        for a in self.accepted:
            lines.append(f"  {a['at_s']:7.2f} s  accepted {a['kind'][7:]}: {a['words'][:80]} (because {a['why']})")
        return "\n".join(lines)


_NUM = r"(-?\d+(?:\.\d+)?)"
# "look": may be intended (a dip to black), check it by eye. "problem": wrong whatever the intent.
SEVERITY = {"layer": "look", "black": "look", "flash": "problem", "freeze": "problem", "loudness": "problem", "peak": "problem",
            "colour": "look", "jump": "look",
            # surround sound (0.1.3, D70)
            "silent channel": "look", "phase": "problem", "fold-down": "problem", "lfe": "look",
            "fold-down clip": "problem", "fold-down peak": "look"}


# What each kind of issue rests on (0.1.5, the outside review's ask): "measured" is a number taken from the file
# against a stated limit (loudness, peaks, black, frozen or too-short pictures, channel levels, titles touching);
# "rule" is an editorial rule of thumb a film may break on purpose (jump cuts, repeats, a wall of music, titles over a
# cut); "model" is a model's opinion. A kind not listed is a rule.
BASIS = dict.fromkeys(("black", "flash", "freeze", "loudness", "peak", "colour", "jump", "silent channel", "phase", "fold-down", "lfe", "fold-down clip", "fold-down peak", "song ends", "titles collide", "title over lettering", "small", "letterbox", "layer", "empty opening"), "measured")
BASES = ("measured", "rule", "model")


def basis_of(kind: str) -> str:
    """What a kind of review issue rests on: measured, rule or model (see BASIS)."""
    k = str(kind)
    return "model" if k.startswith("model") else BASIS.get(k, "rule")


GREY = (64, 36, 8.0)     # the dissolve finder's frames: width, height, frames a second


def _run_ffmpeg(path: str, rules: Rules, has_audio: bool, has_video: bool = True,
                frames: list | None = None) -> str:
    """FFmpeg's log for the picture checks, then (in a separate run) the loudness check. One run with both
    lets the two filter threads interleave their log lines (FFmpeg 7 and later), which garbled cut lines
    on CI now and then; separate runs keep every line whole. Sound decodes fast, so the cost is small.

    Given a list as `frames`, the picture run also writes small grey frames for the dissolve finder to a pipe,
    split off the same decode (0.1.4: the film's picture was decoded twice). They go to stdout, not the log,
    so no log line is interleaved; the bytes are appended to `frames`."""
    vf = (f"blackdetect=d={rules.black_min_s}:pix_th={rules.black_pixel},"
          f"freezedetect=n=-60dB:d={rules.max_freeze_s},"
          f"select='gt(scene\\,{rules.scene_threshold})',showinfo")
    logs = []
    if has_video:                                # a sound file gets the sound checks only (0.1.3)
        if frames is None:
            spec = ["-map", "0:v:0", "-vf", vf, "-f", "null", "-"]
        else:
            w, h, fps = GREY
            # the checks end in a nullsink inside the graph: a film with no hard cut passes no frame through
            # select, and an output that receives nothing fails the whole run
            spec = ["-filter_complex", f"[0:v:0]split=2[c][d];[c]{vf},nullsink;"
                    f"[d]fps={fps},scale={w}:{h}:flags=area,format=gray[grey]",
                    "-map", "[grey]", "-f", "rawvideo", "pipe:1"]
        out = _ff.run(["ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-i", path, *spec], capture_output=True)
        err = out.stderr.decode("utf-8", "replace")
        if out.returncode != 0:
            raise RuntimeError(err.strip().splitlines()[-1] if err.strip() else "ffmpeg failed")
        logs.append(err)
        if frames is not None:
            frames.append(out.stdout)
    if has_audio:
        out = _ff.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0", "-af", "ebur128=peak=true",
                       "-f", "null", "-"], capture_output=True, text=True)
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
    s = _ff.ebur128(log, silence_as_none=False)
    loud = {"integrated_lufs": s["I"], "range_lu": s["LRA"], "true_peak_db": s["Peak"]}
    short = [(float(a), float(b)) for a, b in re.findall(rf"\bt:\s*{_NUM}\s.*?\bS:\s*{_NUM}", log)]   # every 0.1 s
    return {"blacks": blacks, "freezes": freezes, "cuts": cuts, "loudness": loud, "short": short}


def _jumps(short: list, cuts: list[float], most: float) -> list:
    """Cuts where the sound steps by more than `most` LU (0.1.4): the 3 s loudness just before a cut against just
    after it, leaving out the half second around the cut and any side that is near silence. A record that came in
    9 LU louder than the one before jumped out of the film (Indo-Gothic, round 1); an editor would have matched it
    or meant it."""
    if not short:
        return []
    ts, ss = np.array([a for a, _ in short]), np.array([b for _, b in short])
    rows = []
    for c in cuts:
        # S is the loudness of the 3 s up to t: before the cut read at c - 0.5, after it at c + 3.5
        before, after = ss[np.abs(ts - (c - 0.5)) < 0.06], ss[np.abs(ts - (c + 3.5)) < 0.06]
        if not len(before) or not len(after) or min(before[0], after[0]) < -50:
            continue
        step = float(after[0] - before[0])
        if abs(step) > most:
            rows.append((c - 3.0, c + 3.0, "jump", f"the sound steps {'up' if step > 0 else 'down'} {abs(step):.1f} LU "
                                                 f"at the cut at {c:.2f} s (more than {most:.0f}): match the two sides "
                                                 f"(a further song: match=True), or accept it if it is meant"))
    return rows


def _gradual(raw_bytes: bytes, cuts: list[float], rules: Rules | None = None) -> list[float]:
    """The middles of slow dissolves (0.1.3). FFmpeg's scene score compares neighbouring frames, and a dissolve
    changes each frame a little, so between dark pictures it finds no cut (T14 counted 7 of 12 shots). Here the
    film is read small and grey at 8 frames a second, each frame scaled to its own contrast so a dark picture
    counts as much as a bright one, and a dissolve is a stretch where the picture before and the picture after
    each hold still while the two differ a lot. Movement inside a shot does not hold still, so it is not taken
    for a dissolve; a slow push-in on a still changes too little to count. A title coming or going, or a fade up
    from black, leaves the same picture on both sides, changed in one place or in brightness, so neither is counted
    (see `same`). The thresholds are the Rules' dissolve_* and title_area."""
    import numpy as np
    rules = rules or Rules()
    w, h, fps = GREY
    if not raw_bytes:
        return []
    f = np.frombuffer(raw_bytes, np.uint8)[: len(raw_bytes) // (w * h) * w * h].reshape(-1, w * h).astype(np.float32)
    raw, sd = f, f.std(1)
    flat = sd < 3.0                                       # black or one colour: the black edges cover those
    f = (f - f.mean(1, keepdims=True)) / np.maximum(sd, 3.0)[:, None]
    n = len(f)
    found: list[float] = []

    def diff(a, b):
        return float(np.abs(f[a] - f[b]).mean())

    def same(a, b) -> bool:
        """The same picture on both sides, changed in one place (a title) or in brightness (a fade).
        A title leaves most of the frame untouched: under 30% of it changes by more than a quarter of the
        picture's own contrast (Moonlight's titles 3% to 23%, its 1.6 s dissolves 74% to 96%). A fade leaves one side
        the other scaled: brighter or darker by over 10%, and within 20% of it once scaled."""
        thr = max(2.5, 0.25 * min(float(sd[a]), float(sd[b])))
        if float((np.abs(raw[a] - raw[b]) > thr).mean()) < rules.title_area:
            return True
        k = float(raw[a] @ raw[b]) / max(float(raw[b] @ raw[b]), 1e-9)
        rest = float(np.linalg.norm(raw[a] - k * raw[b])) / max(float(np.linalg.norm(raw[a])), 1e-9)
        return abs(k - 1) > 0.1 and rest < 0.2

    # the opening fade: until the picture stops brightening. A title often arrives during it, and a fade with a
    # title in it is neither a pure fade nor a pure title, so nothing before its end is taken for a dissolve
    bright = raw.mean(1)
    opened = next((i for i in range(n) if bright[i] > 3.0 and bright[i] >= 0.9 * float(np.max(bright[i:i + int(2 * fps)]))), 0)
    lo = max(1, round(rules.dissolve_min_s * fps / 2))
    hi = max(lo, round(rules.dissolve_max_s * fps / 2))
    for half in range(lo, hi + 1, 2):                     # a dissolve of 2 * half frames; 0.5 to 3 s by default
        for t in range(max(2 * half, opened + 2 * half), n - 2 * half):
            if flat[[t - 2 * half, t - half, t + half, t + 2 * half]].any():
                continue
            d = diff(t - half, t + half)
            if d < rules.dissolve_change:
                continue
            if same(t - half, t + half):
                continue        # the same picture before and after: a title coming or going, or a fade from black
            if max(diff(t - 2 * half, t - half), diff(t + half, t + 2 * half)) > rules.dissolve_hold * d:
                continue
            if any(diff(t - half, t + half) < diff(t + k - half, t + k + half) for k in (-1, 1)
                   if half <= t + k < n - half):
                continue                                  # not the middle of the change
            near = [u for u in range(max(half, t - half), min(n - half, t + half + 1))
                    if diff(u - half, u + half) >= 0.95 * d]      # the plateau: its middle is the dissolve's
            at = round(sum(near) / len(near) / fps, 3)
            if all(abs(at - c) > max(0.5, half / fps) for c in cuts + found):
                found.append(at)
    return sorted(found)


def review(path: str | os.PathLike, rules: Rules = Rules(), *, dissolves: dict[float, float] | None = None) -> Review:
    """Decode a film once and report what a careful viewer would object to.

    `dissolves` (0.1.4): the film's own dissolves, {middle in seconds: length in seconds}, when the caller knows
    them (a niveuler timeline does). Then nothing is guessed: those are the dissolves, any scene change the detector
    finds inside one is part of it, and the slow grey decode that finds dissolves is skipped."""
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
    told = dissolves is not None
    grey: list | None = [] if rules.dissolves and not sound_only and not told else None
    p = _parse(_run_ffmpeg(path, rules, has_audio=info["acodec"] is not None, has_video=not sound_only, frames=grey))
    # The scene score misses cuts between black and a dark shot (little luma change), so the
    # edges of every black run count as cuts too. Edges within 0.1 s of a found cut are merged.
    # A run of black that opens or closes the film is a fade, so its inner edge is no cut (0.1.3: Moonlight's
    # fade up counted as a shot of its own).
    opening = [be for bs, be in p["blacks"] if bs <= 0.05]
    closing = [bs for bs, be in p["blacks"] if dur is not None and be >= dur - END]
    # the scene score also fires as a picture first rises out of black: within half a second of the fade, no cut
    cuts = [c for c in p["cuts"] if not any(c <= e + 0.5 for e in opening) and not any(c >= b - 0.5 for b in closing)]
    inside = [(bs, be) for bs, be in p["blacks"] if bs > 0.05 and not (dur is not None and be >= dur - END)]
    edges_in = [x for run in inside for x in run]
    for t in edges_in:
        if 0.05 < t < (dur or float("inf")) - END and all(abs(t - c) > 0.1 for c in cuts):
            cuts.append(round(t, 3))
    if told:                       # the cut's own dissolves, as told: one cut at each middle, nothing inside it
        known = {round(float(m), 3): float(d) for m, d in (dissolves or {}).items()}
        cuts = [c for c in cuts if all(abs(c - m) > max(0.1, d / 2) for m, d in known.items())] + list(known)
    elif rules.dissolves and not sound_only:
        cuts += [t for t in _gradual(grey[0] if grey else b"", cuts, rules) if 0.3 < t < (dur or float("inf")) - 0.3]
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
    rows += _jumps(p["short"], p["cuts"], rules.max_jump_lu)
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


SAME_PSNR_DB = 40.0     # every frame at least this close (PSNR, at 320 px wide): the same picture to the eye
SAME_LUFS = 0.2         # integrated loudness within this
SAME_PEAK_DB = 0.5      # true peak within this


class Same(Result):
    """Whether two renders are the same film (0.1.4): byte for byte, or within the stated tolerances."""

    kind = "same_film"

    def __init__(self, a: str, b: str, identical: bool, frames: tuple[int, int], worst_psnr: float | None,
                 worst_at_s: float | None, loudness: tuple, peak: tuple):
        self.a, self.b, self.identical, self.frames = a, b, identical, frames
        self.worst_psnr, self.worst_at_s, self.loudness, self.peak = worst_psnr, worst_at_s, loudness, peak

    @property
    def ok(self) -> bool:
        if self.identical:
            return True
        la, lb = self.loudness
        pa, pb = self.peak
        sound = (la is None and lb is None) or (la is not None and lb is not None and abs(la - lb) <= SAME_LUFS
                                               and abs((pa or 0) - (pb or 0)) <= SAME_PEAK_DB)
        picture = self.frames == (0, 0) or (self.worst_psnr or 0) >= SAME_PSNR_DB   # sound alone has no picture to match
        return self.frames[0] == self.frames[1] and picture and sound

    def _fields(self) -> dict:
        return {"ok": self.ok, "identical": self.identical, "frames": list(self.frames),
                "worst_psnr_db": self.worst_psnr, "worst_at_s": self.worst_at_s, "loudness": list(self.loudness),
                "true_peak_db": list(self.peak)}

    def __str__(self) -> str:
        if self.identical:
            return f"the same film: {os.path.basename(self.a)} and {os.path.basename(self.b)} are byte for byte equal"
        head = "the same film, within tolerances" if self.ok else "NOT the same film"
        lines = [f"{head}: {self.frames[0]} and {self.frames[1]} frames"]
        if self.worst_psnr is not None:
            lines.append(f"  worst frame match {self.worst_psnr:.1f} dB PSNR at {self.worst_at_s:.2f} s "
                         f"(the same at {SAME_PSNR_DB:.0f} dB or more)")
        la, lb = self.loudness
        if la is not None and lb is not None:
            lines.append(f"  loudness {la:.1f} and {lb:.1f} LUFS (within {SAME_LUFS} LU), true peak "
                         f"{self.peak[0]:.1f} and {self.peak[1]:.1f} dB (within {SAME_PEAK_DB} dB)")
        return "\n".join(lines)


def same(a, b) -> Same:
    """Whether two renders are the same film (0.1.4): the same cut rendered twice on one machine is byte for byte
    equal; on two machines (other FFmpeg builds, other encoders) it must match frame for frame within
    `SAME_PSNR_DB`, with loudness within `SAME_LUFS` and true peak within `SAME_PEAK_DB`.
    On Windows two renders on one machine can still differ by a few shades (a known issue, being worked on:
    github.com/beeth73/niveuler/issues/34); they pass within the tolerances, but are not byte for byte equal.

        >>> nl.critique.same("cut-on-mac.mp4", "cut-on-linux.mp4")"""
    import hashlib
    from pathlib import Path

    import numpy as np

    from . import _ff
    pa, pb = Path(a), Path(b)

    def digest(p: Path) -> str:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    if digest(pa) == digest(pb):
        return Same(str(pa), str(pb), True, (0, 0), None, None, (None, None), (None, None))
    w, h = 320, None
    info = _ff.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                    "-of", "csv=p=0", str(pa)], capture_output=True, text=True, timeout=60)
    try:
        sw, sh = (int(v) for v in info.stdout.strip().split(",")[:2])
        h = max(2, round(w * sh / sw / 2) * 2)
    except ValueError:
        h = 180

    def frames(p: Path):
        import subprocess
        watched = _ff.popen(["ffmpeg", "-v", "error", "-nostdin", "-i", str(p), "-vf", f"scale={w}:{h}:flags=area",
                             "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], timeout=3600,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        proc = watched.p
        size = w * h * 3
        try:
            assert proc.stdout is not None
            while True:
                buf = proc.stdout.read(size)
                if len(buf) < size:
                    break
                yield np.frombuffer(buf, np.uint8).astype(np.float32)
        finally:
            if proc.stdout is not None:
                proc.stdout.close()
            proc.wait()
            watched.finish()
    na = nb = 0
    worst, worst_i = None, None
    fa, fb = frames(pa), frames(pb)
    for x in fa:
        na += 1
        y = next(fb, None)
        if y is None:
            continue
        nb += 1
        mse = float(((x - y) ** 2).mean())
        psnr = 99.0 if mse == 0 else 10 * np.log10(255 ** 2 / mse)
        if worst is None or psnr < worst:
            worst, worst_i = psnr, na - 1
    nb += sum(1 for _ in fb)
    rate = _ff.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=avg_frame_rate",
                    "-of", "csv=p=0", str(pa)], capture_output=True, text=True, timeout=60).stdout.strip()
    try:
        num, den = (float(v) for v in rate.split("/"))
        fps = num / den
    except (ValueError, ZeroDivisionError):
        fps = 25.0
    la, lb = (review(p).loudness for p in (pa, pb))
    return Same(str(pa), str(pb), False, (na, nb), None if worst is None else round(worst, 2),
                None if worst_i is None else round(worst_i / fps, 3),
                (la.get("integrated_lufs"), lb.get("integrated_lufs")), (la.get("true_peak_db"), lb.get("true_peak_db")))
