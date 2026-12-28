# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Command line.

  niveuler cut FOLDER [--song SONG] [--from S] [--seconds S] [--snap beat|bar|phrase|none]
              [--dissolve phrase|drop|bar] [--pace] [--mix] [--day-breaks] [--best] [--pick N] [--faces]
              [--title WORDS] [--for instagram|youtube|broadcast|master|cinema] [--size WxH] [--fps F] -o OUT
      a cut of every photo and clip in FOLDER (by date taken), on the song's beat, one encode;
      --dry-run prints the timeline and the plan without writing; --otio also writes an .otio for Resolve;
      --manifest also writes a record of the files used and the film's checksum (for `verify`);
      `niveuler cut --help` explains every option
  niveuler mcp       serve niveuler's tools over MCP (stdio)
  niveuler tools     list the tools
  niveuler doctor    which outside tools this machine has
  niveuler fonts [add PATH | google FAMILY [--italic] | forget PATH]   fonts found, yours added, Google's fetched
  niveuler protected [--release FOLDER]   folders holding originals (plans never write there)
  niveuler --version"""
from __future__ import annotations

import typing
import sys
from pathlib import Path


def _fail(prog: str, msg: str, code: int = 2) -> int:
    """One line on stderr instead of a traceback (newcomer test 3); the CLI's own flags, not Python's."""
    msg = msg.replace("pass overwrite=True to replace it", "pass --overwrite to replace it")
    print(f"{prog}: error: {msg}", file=sys.stderr)
    return code


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    cmd = args[0] if args else "help"
    if cmd in ("--version", "-V", "version"):
        from . import __version__
        print(f"niveuler {__version__}")
        return 0
    if cmd == "mcp":
        if any(a in ("-h", "--help") for a in args[1:]):   # before 0.1.3 this started the server and waited
            print("usage: niveuler mcp\n\nserve niveuler's tools to an AI agent over MCP (JSON-RPC on stdin and "
                  "stdout);\nan agent starts it, so run by hand it waits for input. `niveuler tools` lists the tools.")
            return 0
        from . import mcp
        mcp.serve()
        return 0
    if cmd == "tools":
        if any(a in ("-h", "--help") for a in args[1:]):
            print("usage: niveuler tools\n\nlist the tools agents can call (the same as the MCP server offers)")
            return 0
        from . import tools
        for t in tools.describe():
            print(f"{t['name']:<12} {t['description'].splitlines()[0]}")
        return 0
    if cmd == "cut":
        return _cut(args[1:])
    if cmd == "protected":
        from . import plan
        if any(a in ("-h", "--help") for a in args[1:]):
            print("usage: niveuler protected [--release FOLDER]\n\nfolders holding originals, where plans never "
                  "write; scanning a folder adds it. --release lets plans write there again.")
            return 0
        if len(args) >= 2 and args[1] == "--release":
            if len(args) < 3:
                return _fail("niveuler protected", "--release needs a folder")
            target = Path(args[2]).expanduser().resolve()
            if target not in plan.protected():
                return _fail("niveuler protected", f"{target} is not protected, so there is nothing to release", 1)
            plan.unprotect(target)
            print(f"released {target}: plans may write there again")
            return 0
        folders = sorted(plan.protected())
        for p in folders:
            print(p)
        if not folders:
            print("no folders are protected yet (scanning a folder protects it)")
        return 0
    if cmd == "doctor":
        if any(a in ("-h", "--help") for a in args[1:]):
            print("usage: niveuler doctor\n\nwhich outside tools this machine has (FFmpeg, text shaping, "
                  "whisper, Blender, ...),\ntheir versions, and what each one adds")
            return 0
        from . import integrations
        print(integrations.available())
        return 0
    if cmd == "fonts":
        return _fonts(args[1:])
    if cmd == "exports":                               # destinations, sizes and export choices (0.1.3)
        from .theme import exports
        print(exports())
        return 0
    if cmd in ("help", "-h", "--help"):
        if cmd == "help" and len(args) > 1 and args[1] in ("--open", "--html"):   # the offline guide (0.1.3)
            from . import _help
            print(_help.open_page(show=args[1] == "--open"))
            return 0
        if cmd == "help" and len(args) > 1:            # niveuler help cut: the same as nl.help("cut") (0.1.2)
            from . import _help
            try:
                print(_help.text(args[1]))
            except ValueError as e:
                print(f"niveuler: {e}", file=sys.stderr)
                return 2
            return 0
        print(__doc__)
        print("  niveuler help [TOPIC]   what niveuler can do, by topic (the same as nl.help() in Python)")
        print("  niveuler help --open    the whole guide as one offline HTML page, opened in the browser")
        print("  niveuler exports        destinations, named sizes and export choices")
        return 0
    print(f"niveuler: unknown command {cmd!r}\n", file=sys.stderr)
    print(__doc__, file=sys.stderr)
    return 2


FONTS_USAGE = """usage: niveuler fonts                       font families found, by source (system, yours, google)
       niveuler fonts add PATH              use a font file or a folder of them (.ttf .otf .ttc .woff .woff2),
                                            remembered for later runs; `forget PATH` undoes it
       niveuler fonts google FAMILY [--italic]   fetch a family from Google Fonts once, with its licence"""


def _fonts(argv: list[str]) -> int:
    from . import fonts
    prog = "niveuler fonts"
    if any(a in ("-h", "--help") for a in argv):
        print(FONTS_USAGE)
        return 0
    try:
        if not argv:
            t = fonts.available().table
            for (fam, src), g in t.groupby(["family", "source"]):
                print(f"{fam:<40} {src:<7} {', '.join(sorted(set(g['style'])))}")
            return 0
        if argv[0] in ("add", "forget") and len(argv) == 2:
            if argv[0] == "forget":
                print("forgotten" if fonts.forget(argv[1]) else f"{argv[1]} was not added, so nothing changed")
                return 0
            for fam in fonts.add(argv[1], keep=True):
                print(f"added {fam}")
            return 0
        if argv[0] == "google" and len(argv) >= 2:
            italic = "--italic" in argv[1:]
            name = " ".join(a for a in argv[1:] if a != "--italic")
            fam = fonts.google(name, italic=italic)
            print(f"ready: {fam} (use font=\"{fam}\")")
            return 0
    except (OSError, ValueError) as e:
        return _fail(prog, str(e), 1)
    print(FONTS_USAGE, file=sys.stderr)
    return 2


def _cut(argv: list[str]) -> int:
    import argparse
    class _Parser(argparse.ArgumentParser):
        def error(self, message: str) -> typing.NoReturn:   # one line and a pointer, not the whole usage block (newcomer re-test 5)
            print(f"{self.prog}: error: {message}\n  (`{self.prog} --help` explains every option)", file=sys.stderr)
            raise SystemExit(2)

    ap = _Parser(prog="niveuler cut", description="a beat-cut of a folder of photos and clips")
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
    ap.add_argument("--pick", type=int, metavar="N", help="use only the N best-scoring photos and clips (1 or more)")
    ap.add_argument("--faces", action="store_true", help="with --best/--pick, prefer moments with faces (needs niveuler[faces] and the YuNet model)")
    ap.add_argument("--mix", action="store_true", help="alternate stills and clips instead of plain date order")
    ap.add_argument("--title", action="append", default=[], help="a title at the start (repeatable)")
    ap.add_argument("--for", dest="preset", choices=["instagram", "youtube", "broadcast", "master", "cinema"],
                    help="where it is going: frame, rate, fit, container and loudness to suit")
    ap.add_argument("--size", help="WxH such as 1080x1350, or a named size such as \"4:5\" or \"instagram reel\" "
                    "(`niveuler exports` lists them; default: the preset's or 1920x1080)")
    ap.add_argument("--fps", type=float)
    ap.add_argument("--video", choices=["h264", "hevc", "av1", "vp9", "prores", "dnxhr", "ffv1"],
                    help="the video codec (default: the file type's own)")
    ap.add_argument("--audio", choices=["aac", "ac3", "eac3", "opus", "pcm"], help="the sound codec")
    ap.add_argument("--quality", choices=["high", "standard", "small"], help="how much a lossy encoder keeps")
    ap.add_argument("--draft", action="store_true", help="a small, fast render to look at, unchecked")
    ap.add_argument("--narration", help="a voice file over the whole cut; the song dips under it")
    ap.add_argument("--captions", action="store_true", help="with --narration, captions from it (needs whisper.cpp)")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--otio", action="store_true", help="also write OUTPUT.otio for DaVinci Resolve")
    ap.add_argument("--manifest", action="store_true",
                    help="also write OUTPUT.manifest.json: the files used and the film's checksum, for verify")
    ap.add_argument("--dry-run", action="store_true", help="print the timeline and the plan; write nothing")
    ap.add_argument("--overwrite", action="store_true", help="replace OUTPUT if it already exists")
    a = ap.parse_args(argv)
    size = None
    if a.size:                                            # QA round 3, finding 9: no traceback for a typo
        from .theme import size as named
        try:
            size = named(a.size)
        except ValueError as e:
            ap.error(f"--size: {e}")
    if a.captions and not a.narration:
        ap.error("--captions are made from the narration, so they need --narration")
    if a.narration and not Path(a.narration).expanduser().is_file():
        ap.error(f"--narration {a.narration}: no such file")
    if a.pick is not None and a.pick < 1:
        ap.error(f"--pick must be 1 or more, not {a.pick}")
    if a.dissolve and not a.song:
        ap.error("--dissolve follows the song's phrases, drops or bars, so it needs --song")
    if (a.pace) and not a.song:
        ap.error("--pace follows the song's loudness, so it needs --song")
    from . import catalog
    from .theme import set_theme
    if a.preset:
        set_theme(a.preset)
    from .theme import SIZES
    choices = {k: v for k, v in (("video_codec", a.video), ("audio_codec", a.audio), ("quality", a.quality)) if v}
    if a.size and a.size.strip().lower() in SIZES:
        choices["size"] = a.size                          # a named size brings its frame rate, fit and safe area
    if choices:
        try:
            set_theme(a.preset, **choices)
        except (ValueError, TypeError) as e:
            ap.error(str(e))
    folder = Path(a.folder).expanduser()
    if not folder.is_dir():
        ap.error(f"{a.folder} is not a folder" + (" (it is a file: give the folder that holds it)" if folder.is_file() else ""))
    if a.song and not Path(a.song).expanduser().is_file():
        ap.error(f"--song {a.song}: no such file")
    lib = catalog.scan(folder)
    if "taken_at" in lib.columns:
        lib = lib.sort_values(["taken_at", "path"], na_position="last")
    try:
        tl = lib.nl.timeline(song=a.song, song_start=a.song_start, seconds=a.seconds, start=a.start,
                             snap=None if a.snap == "none" else a.snap, size=size, fps=a.fps,
                             titles=[(t, 0.5 + 3.5 * i) for i, t in enumerate(a.title)],
                             order="mix" if a.mix else "table", pace=a.pace, day_breaks=a.day_breaks, best=a.best, pick=a.pick, faces=a.faces)
        if a.dissolve:
            tl.dissolve(on=a.dissolve)
        if a.narration:
            tl.narrate(a.narration, subtitles=a.captions)
        plan = tl.plan(a.output, overwrite=a.overwrite, draft=a.draft)
    except (ValueError, FileNotFoundError, RuntimeError) as e:   # a usage error or a missing tool, not a traceback
        return _fail("niveuler cut", str(e))
    print(tl)
    print(str(plan).replace("ready: call apply()", "dry run: nothing written" if a.dry_run else "starting")
          .replace("pass overwrite=True to replace it", "pass --overwrite to replace it"))
    otio = Path(a.output).with_suffix(".otio")
    manifest = Path(a.output).with_suffix(".manifest.json")
    if a.dry_run:
        if a.otio:
            print("would write", otio)                    # --dry-run writes nothing (review finding 6)
        if a.manifest:
            print("would write", manifest)
        return 1 if plan.problems() else 0
    from .plan import PlanRefused
    try:
        plan.apply()                                      # a refused render leaves no .otio behind (QA round 2)
    except PlanRefused as e:
        return _fail("niveuler cut", "; ".join(e.problems) + "; nothing was written", 1)
    print("wrote", a.output)
    if a.otio:
        print("wrote", tl.to_otio(otio, overwrite=a.overwrite))
    if a.manifest:
        tl.manifest(a.output, name=Path(a.output).stem, preset=a.preset or "").save(manifest, overwrite=a.overwrite)
        print("wrote", manifest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
