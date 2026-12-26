# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Command line.

  niveuler cut FOLDER [--song SONG] [--from S] [--seconds S] [--snap beat|bar|phrase|none]
              [--dissolve phrase|drop|bar] [--pace] [--mix] [--day-breaks] [--best] [--pick N] [--faces]
              [--title WORDS] [--for instagram|youtube|broadcast|master] [--size WxH] [--fps F] -o OUT
      a cut of every photo and clip in FOLDER (by date taken), on the song's beat, one encode;
      --dry-run prints the timeline and the plan without writing; --otio also writes an .otio for Resolve;
      `niveuler cut --help` explains every option
  niveuler mcp       serve niveuler's tools over MCP (stdio)
  niveuler tools     list the tools
  niveuler doctor    which outside tools this machine has
  niveuler protected [--release FOLDER]   folders holding originals (plans never write there)"""
from __future__ import annotations

import re

import sys


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    cmd = args[0] if args else "help"
    if cmd == "mcp":
        from . import mcp
        mcp.serve()
        return 0
    if cmd == "tools":
        from . import tools
        for t in tools.describe():
            print(f"{t['name']:<12} {t['description'].splitlines()[0]}")
        return 0
    if cmd == "cut":
        return _cut(args[1:])
    if cmd == "protected":
        from . import plan
        if len(args) >= 3 and args[1] == "--release":
            plan.unprotect(args[2])
            print(f"released {args[2]}")
        for p in sorted(plan.protected()):
            print(p)
        return 0
    if cmd == "doctor":
        from . import integrations
        print(integrations.available())
        return 0
    print(__doc__)
    return 0 if cmd in ("help", "-h", "--help") else 2


def _cut(argv: list[str]) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="niveuler cut", description="a beat-cut of a folder of photos and clips")
    ap.add_argument("folder")
    ap.add_argument("--song")
    ap.add_argument("--from", dest="song_start", type=float, default=0.0, help="seconds into the song")
    ap.add_argument("--seconds", type=float, default=2.0, help="length of each shot before snapping")
    ap.add_argument("--start", type=float, default=0.0, help="seconds into each clip")
    ap.add_argument("--snap", default="beat", choices=["beat", "bar", "phrase", "none"])
    ap.add_argument("--dissolve", choices=["phrase", "drop", "bar"], help="soften the cuts on the song's phrase changes (or drops, bars)")
    ap.add_argument("--pace", action="store_true", help="shot lengths follow the song: longer when quiet, quicker when loud")
    ap.add_argument("--day-breaks", action="store_true", help="dissolve where the date taken changes")
    ap.add_argument("--best", action="store_true", help="start each clip at its best stretch (sharp, exposed, steady)")
    ap.add_argument("--pick", type=int, help="use only the N best-scoring photos and clips")
    ap.add_argument("--faces", action="store_true", help="with --best/--pick, prefer moments with faces (needs niveuler[faces] and the YuNet model)")
    ap.add_argument("--mix", action="store_true", help="alternate stills and clips instead of plain date order")
    ap.add_argument("--title", action="append", default=[], help="a title at the start (repeatable)")
    ap.add_argument("--for", dest="preset", choices=["instagram", "youtube", "broadcast", "master"],
                    help="where it is going: frame, rate, fit, container and loudness to suit")
    ap.add_argument("--size", help="WxH, e.g. 1920x1080 (default: the preset's or 1920x1080)")
    ap.add_argument("--fps", type=float)
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--otio", action="store_true", help="also write OUTPUT.otio for DaVinci Resolve")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    a = ap.parse_args(argv)
    size = None
    if a.size:                                            # QA round 3, finding 9: no traceback for a typo
        m = re.fullmatch(r"\s*(\d{2,5})\s*[xX×]\s*(\d{2,5})\s*", a.size)
        if not m:
            ap.error(f"--size must look like 1920x1080, not {a.size!r}")
        size = (int(m.group(1)), int(m.group(2)))
    if a.dissolve and not a.song:
        ap.error("--dissolve follows the song's phrases, drops or bars, so it needs --song")
    if (a.pace) and not a.song:
        ap.error("--pace follows the song's loudness, so it needs --song")
    from . import catalog
    from .theme import set_theme
    if a.preset:
        set_theme(a.preset)
    lib = catalog.scan(a.folder)
    if "taken_at" in lib.columns:
        lib = lib.sort_values(["taken_at", "path"], na_position="last")
    try:
        tl = lib.nl.timeline(song=a.song, song_start=a.song_start, seconds=a.seconds, start=a.start,
                             snap=None if a.snap == "none" else a.snap, size=size, fps=a.fps,
                             titles=[(t, 0.5 + 3.5 * i) for i, t in enumerate(a.title)],
                             order="mix" if a.mix else "table", pace=a.pace, day_breaks=a.day_breaks, best=a.best, pick=a.pick, faces=a.faces)
        if a.dissolve:
            tl.dissolve(on=a.dissolve)
        plan = tl.plan(a.output, overwrite=a.overwrite)
    except ValueError as e:                            # a usage error, not a traceback (final QA)
        ap.error(str(e))
    print(tl)
    from pathlib import Path
    print(str(plan).replace("ready: call apply()", "dry run: nothing written" if a.dry_run else "starting"))
    otio = Path(a.output).with_suffix(".otio")
    if a.dry_run:
        if a.otio:
            print("would write", otio)                    # --dry-run writes nothing (review finding 6)
        return 0
    plan.apply()                                          # a refused render leaves no .otio behind (QA round 2)
    print("wrote", a.output)
    if a.otio:
        print("wrote", tl.to_otio(otio, overwrite=a.overwrite))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
