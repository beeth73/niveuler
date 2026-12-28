# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""A terminal that types and scrolls, as a clip for any cut (0.1.3).

    >>> nl.terminal(["$ pip install niveuler", "Successfully installed niveuler-0.1.3"], "install.mp4").apply()
    >>> tl.add("install.mp4")

A held picture of a terminal reads as a slide, and the critic flags it as a freeze; a terminal whose commands are
typed and whose output appears line by line, scrolling when the window fills, reads as someone at work. Lines that
start with a prompt ("$ ", ">>> ", "... ", "% ") are typed a character at a time; other lines are output and appear
whole. The window is drawn in niveuler's colours (amber commands, cream output on charcoal) with the installed
monospaced font; the film is encoded once, like a cut.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import _ff
from .plan import Plan, Step

PROMPTS = ("$ ", ">>> ", "... ", "% ", "> ")
CHARCOAL, AMBER, CREAM, DIM = (38, 38, 44), (255, 176, 59), (236, 232, 224), (140, 140, 150)
MAX_LINES = 2000
MAX_CHARS = 200_000     # all lines together: typing is planned one character at a time (security review)


def _font(size: int):
    from . import fonts
    fam = fonts.generic("mono")
    if fam is not None:
        try:
            f = fonts._face_from(fam)
            return ImageFont.truetype(f.path, size, index=f.index)
        except (OSError, ValueError):
            pass
    return ImageFont.load_default(size)


def _events(lines: list[str], cps: float, pause: float, start: float,
            beat: float = 1.0) -> tuple[list[tuple[float, int, int]], float]:
    """(time, whole lines shown, characters of the next line typed) at each change, and when the typing ends.
    `beat` scales the pauses before typing and for Enter, so a clip sped up to fit keeps every line."""
    t, ev = start, [(0.0, 0, 0)]
    for i, line in enumerate(lines):
        prompt = next((p for p in PROMPTS if line.startswith(p)), None)
        if prompt is not None:
            ev.append((t, i, len(prompt)))
            t += 0.25 * beat                                  # a beat before typing
            for k in range(len(prompt) + 1, len(line) + 1):
                t += 1.0 / cps
                ev.append((t, i, k))
            t += 0.35 * beat                                  # Enter
        else:
            t += pause
        ev.append((t, i + 1, 0))
    return ev, t


def terminal(lines, output, *, size=(1920, 1080), fps: float = 25.0, cps: float = 28.0, pause: float = 0.06,
             hold: float = 2.0, start: float = 0.4, title: str = "", font_size: int | None = None,
             seconds: float | None = None, overwrite: bool = False) -> Plan:
    """A plan for a clip of a terminal typing `lines` (a list, or one text split at line breaks) into `output`
    (.mp4, .mov or .mkv), `size` pixels (a name such as "9:16" too) at `fps`. Commands are typed at `cps`
    characters a second; each output line appears `pause` seconds after the last; the window holds `hold` seconds
    at the end with the cursor blinking. The text size fits about 64 columns across a 16:9 frame (36 in 9:16)
    unless `font_size` says otherwise; long lines wrap, and the window scrolls when it fills. With `seconds` the
    clip lasts exactly that long, to fit a scene: the typing speeds up if it must, and the end holds the rest."""
    from .theme import size as named
    from .timeline import _num
    if isinstance(lines, str):
        lines = lines.splitlines()
    if not isinstance(lines, (list, tuple)) or not all(isinstance(x, str) for x in lines):
        raise ValueError("lines is a list of text lines, or one text")
    if not lines or len(lines) > MAX_LINES:
        raise ValueError(f"a terminal needs 1 to {MAX_LINES} lines")
    if sum(map(len, lines)) > MAX_CHARS:
        raise ValueError(f"a terminal clip holds at most {MAX_CHARS:,} characters in all")
    W, H = named(size)
    fps = _num("fps", fps, 1.0, 120.0)
    cps = _num("cps", cps, 1.0, 1000.0)
    pause = _num("pause", pause, 0.0, 10.0)
    hold = _num("hold", hold, 0.0, 600.0)
    start = _num("start", start, 0.0, 60.0)
    out = Path(output).expanduser().resolve()
    if out.suffix.lower() not in (".mp4", ".mov", ".mkv", ".m4v"):
        raise ValueError("a terminal clip is written to .mp4, .mov or .mkv")
    cols = 64 if W >= H else 36
    fs = int(_num("font_size", font_size, 6, 400)) if font_size is not None else max(10, int(W * 0.9 / (cols * 0.6)))
    font = _font(fs)
    char_w = max(1.0, font.getlength("M"))
    pad = int(W * 0.05)
    cols = max(8, int((W - 2 * pad) / char_w))
    line_h = int(fs * 1.35)
    top = pad + int(fs * 2.2)
    rows = max(1, (H - top - pad) // line_h)

    def wrap(line: str) -> list[str]:
        return [line[i:i + cols] for i in range(0, max(1, len(line)), cols)] or [""]

    ev, end = _events(list(lines), cps, pause, start)
    if seconds is not None:
        seconds = _num("seconds", seconds, 0.5, 3600.0)
        room = seconds - 0.5 - start                      # half a second at least to read the last line
        if end - start > room:
            k = (end - start) / max(room, 0.1)
            ev, end = _events(list(lines), cps * k, pause / k, start, beat=1 / k)
        elif seconds - end > 3.0:                         # little to type: type it slower, so the scene never
            k = max((end - start) / max(seconds - 1.5 - start, 0.1), 8.0 / cps)   # sits still (a freeze)
            ev, end = _events(list(lines), cps * k, min(0.8, pause / k), start, beat=min(2.0, 1 / k))
        hold = max(0.0, seconds - end)
    seconds = seconds if seconds is not None else end + hold     # exact when asked, even if the last line is cut
    if seconds > 3600.0:
        raise ValueError(f"this terminal would last {seconds / 60:.0f} minutes: a clip is at most an hour "
                         f"(type faster with cps=, or pass seconds=)")
    n = int(round(seconds * fps))

    def draw(shown: int, typed: int, cursor: bool) -> bytes:
        img = Image.new("RGB", (W, H), CHARCOAL)
        d = ImageDraw.Draw(img)
        for k, c in enumerate(((237, 106, 94), (245, 191, 79), (98, 197, 84))):
            x = pad + k * fs * 1.4
            d.ellipse([x, pad, x + fs * 0.8, pad + fs * 0.8], fill=c)
        if title:
            d.text((W / 2, pad + fs * 0.4), title, font=font, fill=DIM, anchor="mm")
        body: list[tuple[str, tuple]] = []
        for line in lines[:shown]:
            colour = AMBER if line.startswith(PROMPTS) else CREAM
            body += [(part, colour) for part in wrap(line)]
        if shown < len(lines) and typed:
            body += [(part, AMBER) for part in wrap(lines[shown][:typed])]
        typing = shown < len(lines) and typed
        body = body[-(rows if typing else rows - 1):] if rows > 1 else body[-1:]   # idle: a row for the cursor
        y = top
        for part, colour in body:
            d.text((pad, y), part, font=font, fill=colour)
            y += line_h
        if cursor:
            last = body[-1][0] if body and typing else ""
            cy = top + (len(body) - (1 if last else 0)) * line_h
            if cy + line_h <= H - pad // 2:
                x = pad + font.getlength(last)
                d.rectangle([x, cy + fs * 0.1, x + char_w * 0.9, cy + fs * 1.15], fill=CREAM)
        return np.asarray(img, np.uint8).tobytes()

    from .effects import _encoder
    plan = Plan(f"a {seconds:.1f} s terminal of {len(lines)} lines to {out.name}", overwrite=overwrite)

    enc = _encoder(out)                           # a codec the file can't carry is refused now, not mid-render

    def run() -> None:
        from .config import temp_beside
        part = temp_beside(out)
        try:
            _write(part)
        except BaseException:                     # a failed or interrupted render leaves nothing behind
            part.unlink(missing_ok=True)
            raise
        part.replace(out)

    def _write(part: Path) -> None:
        cmd = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
               "-r", f"{fps:g}", "-i", "-", *enc, "-an", str(part)]
        cache: dict = {}
        j = 0
        w = _ff.popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)   # the same rules and time limit
        with w.p as p:
            assert p.stdin is not None
            try:
                for f in range(n):
                    t = f / fps
                    while j + 1 < len(ev) and ev[j + 1][0] <= t:
                        j += 1
                    _, shown, typed = ev[j]
                    typing = j + 1 < len(ev) and ev[j + 1][0] - t < 0.2
                    cursor = typing or int(t * 2) % 2 == 0          # steady while typing, blinking when idle
                    key = (shown, typed, cursor)
                    if key not in cache:
                        cache = {key: draw(shown, typed, cursor)}   # one frame kept: memory stays small
                    p.stdin.write(cache[key])
                p.stdin.close()
            except BrokenPipeError:
                pass
            err = p.stderr.read().decode(errors="replace") if p.stderr else ""
        w.finish()
        if p.returncode != 0:
            raise RuntimeError(f"FFmpeg could not write the terminal clip: {err.strip()[-300:]}")

    plan.steps.append(Step(f"{W}x{H} at {fps:g} fps, {len(lines)} lines typed at {cps:g} characters a second, "
                           f"encoded once", [str(out)], est_bytes=int(seconds * 1_000_000), est_seconds=seconds * 0.3,
                           run=run))
    return plan
