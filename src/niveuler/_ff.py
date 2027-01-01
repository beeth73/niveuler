# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Every FFmpeg and ffprobe call goes through `run`, which keeps three rules (critique S3, S8, P3, P2).

1. Inputs are local files only. Each file input is passed as `file:/absolute/path` behind
   `-protocol_whitelist file,pipe`, so a string such as `https://...`, `concat:a|b` or `subfile,...`,
   or a playlist hidden inside a media file, cannot make FFmpeg fetch from the network or splice
   other files. Generated inputs (`-f lavfi`) and pipes (`-`) are left as they are.
2. The output is an absolute `file:` path too, so a name that starts with `-` is never read as an option.
3. Every call has a time limit: 60 s for ffprobe, an hour for ffmpeg unless the caller gives one, or
   $NIVEULER_FFMPEG_TIMEOUT. A corrupt file can no longer hang a scan or a render forever.
"""
from __future__ import annotations

import functools
import os
import re
import signal
import subprocess
import sys
from pathlib import Path

PROBE_TIMEOUT = 60.0
GENERATED = {"lavfi"}
# Files FFmpeg's image2 muxer and demuxer handle (`ffmpeg -h muxer=image2`). With a "%" in such a name, FFmpeg
# reads or writes a numbered sequence instead of the file named (review finding 8), so niveuler says it means
# one file: -pattern_type none on input, -update 1 on output. Other formats (MP4, HEIC) ignore "%" already.
IMAGE2 = {"bmp", "dpx", "exr", "jls", "jpeg", "jpg", "jxs", "jxl", "ljpg", "pam", "pbm", "pcx", "pfm", "pgm",
          "pgmyuv", "phm", "png", "ppm", "sgi", "tga", "tif", "tiff", "jp2", "j2c", "j2k", "xwd", "sun", "ras",
          "rs", "im1", "im8", "im24", "sunras", "vbn", "xbm", "xface", "pix", "y", "avif", "qoi", "hdr", "wbmp"}


def _sequence_risk(v: str) -> bool:
    # FFmpeg reads the pattern in the whole path, folders included (QA round 2, finding 3)
    return "%" in v and Path(v).suffix.lower().lstrip(".") in IMAGE2


def _numbered(v: str) -> bool:
    """Whether FFmpeg takes `v` for a frame pattern: exactly one %d (or %04d), any other % doubled. Only then is an
    input read by the image2 demuxer, the one that knows `-pattern_type`; "50% off/p.png" is read by the format's
    own demuxer, which refuses the option (0.1.5)."""
    kinds = re.findall(r"%[0-9]*(.?)", v)
    return kinds.count("d") == 1 and set(kinds) <= {"d", "%"}


def _file(v: str) -> str:
    if v.startswith("file:"):
        return v
    return "file:" + str(Path(v).expanduser().absolute())


def harden(cmd: list) -> list[str]:
    """The command with local-file-only inputs and output (see the module notes)."""
    cmd = [str(c) for c in cmd]
    tool = Path(cmd[0]).name.lower().removesuffix(".exe")
    if tool == "ffprobe":
        *head, last = cmd                 # every niveuler ffprobe call ends with its input (review finding 13)
        if last == "-" or last.startswith("pipe:"):
            return cmd
        extra = ["-pattern_type", "none"] if _sequence_risk(last) and _numbered(last) and "-pattern_type" not in head else []
        return [*head, "-protocol_whitelist", "file,pipe", *extra, _file(last)]
    if tool != "ffmpeg":
        return cmd
    out, fmt, pat, i = [cmd[0]], None, False, 1
    while i < len(cmd):
        a = cmd[i]
        if a == "-pattern_type":
            pat = True                    # the caller says how to read the next input (a real sequence)
        if a == "-f" and i + 1 < len(cmd):
            fmt = cmd[i + 1]
            out += [a, fmt]
            i += 2
            continue
        if a == "-i" and i + 1 < len(cmd):
            v = cmd[i + 1]
            if v == "-" or v.startswith("pipe:") or fmt in GENERATED:
                out += [a, v]
            else:
                extra = ["-pattern_type", "none"] if (_sequence_risk(v) and (fmt == "image2" or fmt is None and _numbered(v))
                                                     and not pat) else []
                out += ["-protocol_whitelist", "file,pipe", *extra, a, _file(v)]
            fmt, pat = None, False
            i += 2
            continue
        out.append(a)
        i += 1
    last = out[-1]  # ffmpeg's last argument is always its output: a pipe, or a file (even one named "-x.mp4")
    if len(out) > 1 and last != "-" and not last.startswith("pipe:"):
        out[-1] = _file(last)
        if _sequence_risk(last) and "-update" not in out:
            out[-1:-1] = ["-update", "1"]
    return out


def filter_path(path) -> str:
    """A file path as a filter option value, escaped for both of FFmpeg's levels (the option parser, then the graph
    parser) instead of quoted, so a folder named "O'Brien" or "a,b[c];d" stays one path (security review of 0.1.3)."""
    s = Path(path).as_posix()
    for ch in ("\\", "'", ":"):                      # level 1: the filter's own option parser
        s = s.replace(ch, "\\" + ch)
    for ch in ("\\", "'", "[", "]", ",", ";"):       # level 2: the filter graph around it
        s = s.replace(ch, "\\" + ch)
    return s


def concat_list(entries) -> str:
    """Text for FFmpeg's concat demuxer: `entries` are paths, or (path, seconds) pairs. Quotes in paths are
    escaped the way the demuxer reads them, so any file name works."""
    out = []
    for e in entries:
        path, secs = (e, None) if not isinstance(e, tuple) else e
        q = Path(path).as_posix().replace("'", "'\\''")
        out.append(f"file '{q}'\n" + (f"duration {secs:.6f}\n" if secs is not None else ""))
    return "".join(out)


def _limit(cmd: list[str], timeout: float | None) -> float:
    if timeout is not None:
        return timeout
    env = os.environ.get("NIVEULER_FFMPEG_TIMEOUT")
    if env:
        return float(env)
    return PROBE_TIMEOUT if Path(cmd[0]).name.lower().startswith("ffprobe") else 3600.0


def _kill_tree(p: subprocess.Popen) -> None:
    """Kill a child started in a group of its own, and whatever it started (0.1.5)."""
    if sys.platform != "win32":                       # spelled so type checkers on Windows follow it
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    else:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, timeout=30, check=False)
    p.kill()


def _run_tree(cmd: list[str], *, timeout: float, capture_output: bool = False, input=None, check: bool = False,
              **kw) -> subprocess.CompletedProcess:
    """subprocess.run, except that a timeout or an interrupt ends the whole process tree."""
    if capture_output:
        kw["stdout"] = kw["stderr"] = subprocess.PIPE
    if input is not None:
        kw["stdin"] = subprocess.PIPE
    with subprocess.Popen(cmd, start_new_session=os.name == "posix", **kw) as p:
        try:
            out, err = p.communicate(input, timeout=timeout)
        except BaseException:                    # Ctrl+C too: a group of its own does not get the terminal's signal
            _kill_tree(p)
            raise
    done = subprocess.CompletedProcess(p.args, p.returncode, out, err)
    if check:
        done.check_returncode()
    return done


def run(cmd: list, *, timeout: float | None = None, **kw) -> subprocess.CompletedProcess:
    """subprocess.run for ffmpeg/ffprobe with the rules above. A timeout raises RuntimeError naming the input."""
    flags = os.environ.get("NIVEULER_DIAG_CPUFLAGS")       # diagnostic branch only
    if flags and cmd and str(cmd[0]) == "ffmpeg":
        cmd = [cmd[0], "-cpuflags", flags, *cmd[1:]]
    hard = harden(cmd)
    limit = _limit(hard, timeout)
    if kw.get("text") and "encoding" not in kw:      # FFmpeg prints UTF-8 on every system (QA round 3, finding 4)
        kw.update(encoding="utf-8", errors="replace")
    try:
        return _run_tree(hard, timeout=limit, **kw)
    except subprocess.TimeoutExpired as e:
        inputs = [c for c in hard if c.startswith("file:")][:2]
        raise RuntimeError(f"{Path(hard[0]).name} did not finish within {limit:.0f} s on {', '.join(inputs) or 'its input'}; "
                           f"the file may be damaged. Set NIVEULER_FFMPEG_TIMEOUT for very long jobs.") from e


class Watched:
    """A streaming FFmpeg run (`popen`) under the same time limit as `run`: a watchdog kills it at the limit,
    and `finish()` raises RuntimeError if it did (security review of 0.1.3, finding 3)."""

    def __init__(self, cmd: list, timeout: float | None, kw: dict):
        import threading
        hard = harden(cmd)
        self.limit = _limit(hard, timeout)
        self.fired = False
        self.what = next((c for c in hard if c.startswith("file:")), "its input")
        self.tool = Path(hard[0]).name
        self.p = subprocess.Popen(hard, start_new_session=os.name == "posix", **kw)

        def kill() -> None:
            self.fired = True
            _kill_tree(self.p)
        self._timer = threading.Timer(self.limit, kill)
        self._timer.daemon = True
        self._timer.start()

    def finish(self) -> None:
        self._timer.cancel()
        if self.p.poll() is None:                 # still running when its reader stopped (an error, Ctrl+C): end
            _kill_tree(self.p)                    # it and what it started, since it no longer gets the terminal's
        if self.fired:
            raise RuntimeError(f"{self.tool} did not finish within {self.limit:.0f} s on {self.what}; "
                               f"set NIVEULER_FFMPEG_TIMEOUT for very long jobs")


def popen(cmd: list, *, timeout: float | None = None, **kw) -> Watched:
    """subprocess.Popen for ffmpeg/ffprobe with the rules above and a time limit; use `.p`, then `.finish()`."""
    return Watched(cmd, timeout, kw)


@functools.lru_cache(maxsize=1)
def encoders() -> frozenset[str]:
    """Video and audio encoders this FFmpeg build has."""
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=PROBE_TIMEOUT, encoding="utf-8", errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return frozenset()
    names = set()
    for line in r.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2 and len(parts[0]) == 6 and parts[0][0] in "VAS":
            names.add(parts[1])
    return frozenset(names)


@functools.lru_cache(maxsize=1)
def filters() -> frozenset[str]:
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True, timeout=PROBE_TIMEOUT, encoding="utf-8", errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return frozenset()
    # lines look like " TS overlay  VV->V  ..." (two or three flag characters, then name, then pads)
    return frozenset(p[1] for p in (line.split() for line in r.stdout.splitlines()) if len(p) >= 3 and "->" in p[2])


@functools.lru_cache(maxsize=1)
def scale_converts_colour() -> bool:
    """FFmpeg 8 and later: scale has out_primaries/out_transfer and converts HDR to SDR itself. A slow answer is
    asked again, then settled by the version: it once counted as "no", so a busy machine took the older, matrix-only
    colour path and the same cut came out a shade different from one run to the next (0.1.5.1)."""
    for _ in range(3):
        try:
            r = subprocess.run(["ffmpeg", "-hide_banner", "-h", "filter=scale"], capture_output=True, text=True,
                               timeout=PROBE_TIMEOUT, encoding="utf-8", errors="replace")
        except OSError:
            return False
        except subprocess.TimeoutExpired:
            continue
        if r.returncode == 0 and "scale" in r.stdout:
            return "out_primaries" in r.stdout and "out_transfer" in r.stdout
    return version() >= (8, 0)


@functools.lru_cache(maxsize=1)
def version() -> tuple[int, ...]:
    """FFmpeg's major.minor, or () if unknown (git builds)."""
    try:
        r = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, timeout=PROBE_TIMEOUT, encoding="utf-8", errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return ()
    import re
    m = re.search(r"ffmpeg version n?(\d+)\.(\d+)", r.stdout)
    return (int(m.group(1)), int(m.group(2))) if m else ()


H264 = [  # first one this build has wins; quality settings fit each encoder
    ("libx264", ["-crf", "14", "-preset", "slow"]),
    ("h264_videotoolbox", ["-q:v", "70"]),
    ("libopenh264", ["-b:v", "16M"]),
    ("mpeg4", ["-q:v", "2"]),
]


def h264() -> list[str]:
    have = encoders()
    for name, opts in H264:
        if name in have:
            return ["-c:v", name, *opts]
    raise RuntimeError("this FFmpeg has no H.264 or MPEG-4 encoder for .mp4; install an FFmpeg build with libx264, "
                       "or write a .mov master instead")


def ebur128(log: str, *, silence_as_none: bool = True) -> dict:
    """The summary FFmpeg's ebur128 filter writes at the end of `log`: {"I", "LRA", "Peak"} as floats, or None
    where missing (0.1.4: one parser where there were four). With `silence_as_none`, -70 or below (the gate's
    floor, which a silent file reports) and -inf read as None."""
    import re
    summary = log[log.rfind("Summary:"):] if "Summary:" in log else ""
    out: dict = {}
    for label in ("I", "LRA", "Peak"):
        m = re.search(rf"{label}:\s+(-?\d+(?:\.\d+)?|-inf)", summary)
        v = None if m is None or m.group(1) == "-inf" else float(m.group(1))
        out[label] = None if v is None or (silence_as_none and v <= -70) else v
    return out


# what FFmpeg's error text means, and what the person can do about it (0.1.5): the first match wins
_CAUSES = (
    (("No space left on device",), "the disk is full", "free some space (or render to another disk) and run it again"),
    (("Permission denied", "Operation not permitted"), "a file or folder cannot be written or read",
     "check that the output folder is yours to write to and that no other program holds the file open"),
    (("No such file or directory",), "a file it needs is missing",
     "check that every source file is still where the cut says (a moved or renamed clip, an unplugged drive)"),
    (("moov atom not found", "Invalid data found when processing input", "End of file"),
     "a source file is damaged or not finished copying",
     "copy the file again from the camera or card, or re-export it, then run again"),
    (("Unknown encoder", "Encoder not found", "Unrecognized option"),
     "this FFmpeg lacks an encoder or option the render needs",
     "run `python -m niveuler doctor` to see what this FFmpeg can do, and install a full FFmpeg build (8 or later)"),
    (("No such filter", "Filter not found"), "this FFmpeg lacks a filter the render needs",
     "run `python -m niveuler doctor`, and install a full FFmpeg build (8 or later)"),
    (("Decoder (codec",), "this FFmpeg cannot read one of the source formats",
     "convert that clip to H.264 or ProRes first, or install a full FFmpeg build"),
    (("Cannot allocate memory", "out of memory"), "the computer ran out of memory",
     "close other programs, or render a draft (draft=True) or a shorter stretch first"),
)


def explain(what: str, stderr: str | None, *, tail: int = 300) -> str:
    """An FFmpeg failure as a person can act on it: what failed, the likely cause and the fix, then FFmpeg's own
    last words for anyone reporting it. Unknown failures point to `doctor` and the issue tracker."""
    err = (stderr or "").strip()
    for needles, cause, fix in _CAUSES:
        if any(n in err for n in needles):
            head = f"{what}: {cause}. Fix: {fix}."
            break
    else:
        head = (f"{what}. Fix: run `python -m niveuler doctor`; if it finds everything, please report this at "
                "https://github.com/beeth73/niveuler/issues with the message below.")
    return head + (f"\nFFmpeg said: {err[-tail:]}" if err else "")
