# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Fonts for every language and script, found on any system (decision D28).

    >>> fonts.cover("माझं वर्ष")            # a font file that has every character, or None
    >>> fonts.runs("2026: माझं वर्ष ✨")     # [(text, font), ...]: one font per stretch, falling back per script
    >>> print(fonts.available())             # families found, and which scripts each covers

Fonts are looked for in each system's usual places (macOS, Windows, Linux, the user's own folders)
plus any folder in $NIVEULER_FONTS (separated by the system's path separator) and any font file you
pass. Which characters a font holds is read with fontTools once and cached by file and date, so the
second lookup is instant. Nothing is downloaded: for missing scripts, install a font (the Noto
family covers nearly every script) or point $NIVEULER_FONTS at one.
"""
from __future__ import annotations

import json
import os
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import logging

from . import cache
from .result import Result

logging.getLogger("fontTools").setLevel(logging.ERROR)  # it warns about harmless quirks in system fonts

FONT_EXT = {".ttf", ".otf", ".ttc", ".otc"}
FORMAT = 1


def _dirs() -> list[Path]:
    home = Path.home()
    d = [Path(p) for p in os.environ.get("NIVEULER_FONTS", "").split(os.pathsep) if p]
    if sys.platform == "darwin":
        d += [Path("/System/Library/Fonts"), Path("/System/Library/Fonts/Supplemental"), Path("/Library/Fonts"),
              home / "Library/Fonts"]
    elif sys.platform == "win32":
        d += [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
              Path(os.environ.get("LOCALAPPDATA", home / "AppData/Local")) / "Microsoft/Windows/Fonts"]
    else:
        d += [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), home / ".local/share/fonts", home / ".fonts"]
    return [p for p in d if p.is_dir()]


@dataclass
class Face:
    path: str
    index: int            # face number inside a .ttc collection
    family: str
    style: str
    chars: frozenset      # code points it has
    color: bool           # a colour emoji font (bitmap strikes)
    strike: int | None    # the bitmap size a colour font must be drawn at

    @property
    def bold(self) -> bool:
        return any(w in self.style.lower() for w in ("bold", "black", "heavy", "semibold", "w6", "w7", "w8"))


def _read(path: Path) -> list[dict]:
    from fontTools.ttLib import TTCollection, TTFont
    out: list = []
    try:
        faces = TTCollection(str(path), lazy=True).fonts if path.suffix.lower() in (".ttc", ".otc") else [TTFont(str(path), lazy=True)]
    except Exception:
        return out
    for i, f in enumerate(faces):
        try:
            cmap = f.getBestCmap() or {}
            name = f["name"]
            fam = name.getBestFamilyName() or path.stem
            sty = name.getBestSubFamilyName() or "Regular"
            color = "sbix" in f or "CBDT" in f or "COLR" in f
            strike = None
            if "sbix" in f:
                strike = max(s.ppem for s in f["sbix"].strikes.values())
            elif "CBLC" in f:
                strike = max(s.bitmapSizeTable.ppemY for s in f["CBLC"].strikes)
            out.append({"index": i, "family": fam, "style": sty, "chars": sorted(cmap), "color": color, "strike": strike})
        except Exception:
            continue
    for f in faces:                          # lazy fonts hold their file open until closed (Windows locks it)
        try:
            f.close()
        except Exception:
            pass
    return out


_FACES: list[Face] | None = None


def faces(refresh: bool = False) -> list[Face]:
    """Every font face found, with the characters it has (cached on disk by file path and date)."""
    global _FACES
    if _FACES is not None and not refresh:
        return _FACES
    idx_file = cache.root() / "fonts.json"
    idx: dict = {}
    if idx_file.exists() and not refresh:
        try:
            d = json.loads(idx_file.read_text(encoding="utf-8"))
            idx = d["fonts"] if d.get("format") == FORMAT else {}
        except (ValueError, KeyError):
            idx = {}
    seen, changed = {}, False
    for root in _dirs():
        for p in root.rglob("*"):
            if p.suffix.lower() not in FONT_EXT or not p.is_file():
                continue
            key = str(p)
            mt = p.stat().st_mtime_ns
            if key in idx and idx[key]["mtime"] == mt:
                seen[key] = idx[key]
            else:
                seen[key] = {"mtime": mt, "faces": _read(p)}
                changed = True
    if changed or set(seen) != set(idx):
        idx_file.parent.mkdir(parents=True, exist_ok=True)
        from . import config
        config.write_text_atomic(idx_file, json.dumps({"format": FORMAT, "fonts": seen}))
    out: list = []
    for path, rec in seen.items():
        for f in rec["faces"]:
            if f["family"].startswith(".") or "LastResort" in f["family"]:
                continue  # system-internal and "missing glyph" fonts
            out.append(Face(path, f["index"], f["family"], f["style"], frozenset(f["chars"]), f["color"], f["strike"]))
    _FACES = out
    return out


def _needed(text: str) -> set[int]:
    # spaces, joiners and variation selectors are handled by the shaper, not drawn from a font
    return {ord(c) for c in text if not c.isspace() and unicodedata.category(c) != "Cf"
            and not 0xFE00 <= ord(c) <= 0xFE0F}


# Good default typefaces per script, best first, across macOS, Windows and Linux (Noto everywhere).
PREFS = {
    "LATIN": ["Helvetica Neue", "Avenir Next", "SF Pro", "Segoe UI", "Inter", "Noto Sans", "Roboto", "Open Sans",
              "DejaVu Sans", "Liberation Sans", "Arial", "Helvetica"],
    "DEVANAGARI": ["Kohinoor Devanagari", "Noto Sans Devanagari", "Nirmala UI", "Mukta", "ITF Devanagari", "Mangal",
                   "Devanagari Sangam MN", "Lohit Devanagari"],
    "BENGALI": ["Kohinoor Bangla", "Noto Sans Bengali", "Nirmala UI", "Bangla Sangam MN", "Vrinda", "Lohit Bengali"],
    "GUJARATI": ["Kohinoor Gujarati", "Noto Sans Gujarati", "Nirmala UI", "Gujarati Sangam MN", "Shruti"],
    "GURMUKHI": ["Noto Sans Gurmukhi", "Nirmala UI", "Gurmukhi Sangam MN", "Raavi", "Mukta Mahee"],
    "TAMIL": ["Tamil Sangam MN", "Noto Sans Tamil", "Nirmala UI", "Latha", "Lohit Tamil"],
    "TELUGU": ["Kohinoor Telugu", "Noto Sans Telugu", "Nirmala UI", "Telugu Sangam MN", "Gautami"],
    "KANNADA": ["Noto Sans Kannada", "Nirmala UI", "Kannada Sangam MN", "Tunga"],
    "MALAYALAM": ["Noto Sans Malayalam", "Nirmala UI", "Malayalam Sangam MN", "Kartika"],
    "ARABIC": ["Geeza Pro", "SF Arabic", "Noto Sans Arabic", "Segoe UI", "Noto Naskh Arabic", "Arial"],
    "HEBREW": ["SF Hebrew", "Arial Hebrew", "Noto Sans Hebrew", "Segoe UI", "Arial"],
    "THAI": ["Thonburi", "Noto Sans Thai", "Leelawadee UI", "Tahoma"],
    "GREEK": ["Helvetica Neue", "Segoe UI", "Noto Sans", "DejaVu Sans", "Arial"],
    "CYRILLIC": ["Helvetica Neue", "Segoe UI", "Noto Sans", "DejaVu Sans", "Arial"],
    "ja": ["Hiragino Sans", "Hiragino Kaku Gothic ProN", "Yu Gothic", "Noto Sans CJK JP", "Noto Sans JP", "Meiryo"],
    "zh": ["PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans CJK SC", "Noto Sans SC", "Heiti SC"],
    "zh-Hant": ["PingFang TC", "Microsoft JhengHei", "Noto Sans CJK TC", "Noto Sans TC", "Heiti TC"],
    "ko": ["Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans CJK KR", "Noto Sans KR", "NanumGothic"],
    "EMOJI": ["Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji", "Twemoji"],
}
MONO = ("mono", "menlo", "courier", "consol", "code", "typewriter", "andale")


def _script_of(ch: str) -> str | None:
    """LATIN, DEVANAGARI, ARABIC, HAN, KANA, HANGUL, EMOJI ... or None for neutral characters."""
    cat = unicodedata.category(ch)
    if ch.isspace() or cat[0] in "PZN" or cat == "Cf" or 0xFE00 <= ord(ch) <= 0xFE0F:
        return None
    if cat == "So" or 0x1F000 <= ord(ch) <= 0x1FAFF:
        return "EMOJI"
    if cat == "Mn" or cat == "Mc":
        return "MARK"  # a combining mark belongs to the letter before it
    word = unicodedata.name(ch, "").split(" ")[0]
    if word in ("HIRAGANA", "KATAKANA"):
        return "KANA"
    if word == "CJK":
        return "HAN"
    return word or None


def _pref_key(script: str, language: str | None) -> str:
    if script in ("HAN", "KANA", "HANGUL"):
        if language:
            lang = language.lower()
            if lang.startswith("ja"):
                return "ja"
            if lang.startswith("ko"):
                return "ko"
            if lang in ("zh-tw", "zh-hk", "zh-hant"):
                return "zh-Hant"
            return "zh"
        return {"KANA": "ja", "HANGUL": "ko"}.get(script, "zh")
    return script


def _rank(f: Face, prefs: list[str]) -> int:
    fam = f.family.lower()
    for i, p in enumerate(prefs):          # an exact family name first ...
        if fam == p.lower():
            return 2 * i
    for i, p in enumerate(prefs):          # ... then a family that starts with it ("Noto Sans" -> "Noto Sans Display")
        if fam.startswith(p.lower() + " "):
            return 2 * i + 1
    return 2 * len(prefs)


def _score(f: Face, bold: bool, prefer: tuple[str, ...], prefs: tuple[str, ...] | list[str] = ()) -> tuple:
    fam = f.family.lower()
    plain = f.style.lower() in ("regular", "w3", "book", "medium", "roman", "normal")
    return (any(p.lower() in fam for p in prefer), -_rank(f, list(prefs)), not any(m in fam for m in MONO),
            f.bold == bold, plain or bold, not f.color)


def _main_script(text: str) -> str:
    counts: dict[str, int] = {}
    has_kana = has_hangul = False
    for ch in text:
        sc = _script_of(ch)
        if sc in (None, "MARK"):
            continue
        has_kana |= sc == "KANA"
        has_hangul |= sc == "HANGUL"
        counts[sc] = counts.get(sc, 0) + 1
    if not counts:
        return "LATIN"
    main = max(counts, key=lambda k: counts[k])
    if main == "HAN" and has_kana:
        return "KANA"   # Japanese mixes kanji and kana: draw the kanji in a Japanese face
    if main == "HAN" and has_hangul:
        return "HANGUL"
    return main


def cover(text: str, *, bold: bool = False, prefer: tuple[str, ...] = (), font=None,
          language: str | None = None) -> Face | None:
    """A face that has every character in text, best for its main script (and language, for Chinese,
    Japanese and Korean, which share characters but draw them differently); None if no face covers it."""
    need = _needed(text)
    pool = [_face_from(font, bold=bold)] if font else faces()
    ok = [f for f in pool if need <= f.chars]
    if not ok:
        return None
    prefs = PREFS.get(_pref_key(_main_script(text), language), [])
    return max(ok, key=lambda f: _score(f, bold, prefer, prefs))


FONT_SUFFIXES = (".ttf", ".otf", ".ttc", ".otc", ".woff", ".woff2")


# Generic families (0.1.2): a style asked for by kind, resolved to the best face this machine has, so one notebook
# looks right on macOS, Windows and Linux without naming a font only one of them ships.
GENERIC = {
    "serif": ["Cormorant Garamond", "EB Garamond", "Baskerville", "Iowan Old Style", "Hoefler Text", "Georgia",
              "Noto Serif", "DejaVu Serif", "Liberation Serif", "Times New Roman"],
    "sans": ["Inter", "Avenir Next", "Helvetica Neue", "Segoe UI", "Noto Sans", "DejaVu Sans", "Liberation Sans", "Arial"],
    "display": ["Didot", "Bodoni 72", "Playfair Display", "Big Caslon", "Baskerville", "Georgia", "Noto Serif Display",
                "DejaVu Serif"],
    "mono": ["SF Mono", "Menlo", "JetBrains Mono", "Cascadia Mono", "Consolas", "DejaVu Sans Mono", "Courier New"],
}


def generic(kind: str) -> str | None:
    """The installed family niveuler uses for "serif", "sans", "display" or "mono"; None if it has none."""
    have = {f.family.casefold(): f.family for f in faces()}
    return next((have[n.casefold()] for n in GENERIC.get(kind.casefold(), []) if n.casefold() in have), None)


def _face_from(font, bold: bool = False) -> Face:
    """A font file (from Python code), or an installed font by family name such as "Noto Sans" (the only
    form a saved or agent-made title may use; QA round 3, finding 5)."""
    if isinstance(font, str) and font.strip().casefold() in GENERIC:
        found = generic(font.strip())
        if found is None:
            raise ValueError(f"no {font.strip()} font is installed here; nl.fonts.available() lists the fonts")
        font = found
    if isinstance(font, str) and not any(c in font for c in "/\\") and not font.lower().endswith(FONT_SUFFIXES):
        same = [f for f in faces() if f.family.casefold() == font.strip().casefold()]
        if not same:
            raise ValueError(f"there is no installed font named {font!r}; nl.fonts.available() lists them")
        def plain(f: Face) -> bool:
            return f.style.lower() in ("regular", "book", "roman", "")

        def heavy(f: Face) -> bool:
            return "bold" in f.style.lower() and "italic" not in f.style.lower() and "oblique" not in f.style.lower()
        # bold titles get the family's Bold, others its Regular (final QA: bold was ignored)
        return min(same, key=lambda f: (not heavy(f) if bold else not plain(f), "italic" in f.style.lower(), f.style))
    p = Path(font).expanduser()
    rec = _read(p)
    if not rec:
        raise ValueError(f"{p} is not a font niveuler can read")
    f = rec[0]
    return Face(str(p), f["index"], f["family"], f["style"], frozenset(f["chars"]), f["color"], f["strike"])


def runs(text: str, *, bold: bool = False, prefer: tuple[str, ...] = (), font=None,
         language: str | None = None) -> list[tuple[str, Face | None]]:
    """Split text into stretches by script, each drawn with the best face for that script.

    Spaces, digits and punctuation stay with the stretch around them; combining marks stay with
    their letter. A stretch no installed font covers comes back with face None, so the caller can
    say which script is missing instead of drawing empty boxes."""
    segs: list[list] = []  # [script, text]
    for ch in text:
        sc = _script_of(ch)
        if sc in ("KANA", "HAN"):
            sc = "CJK"
        if sc in (None, "MARK") or (segs and segs[-1][0] == sc):
            if segs:
                segs[-1][1] += ch
            else:
                segs.append([sc, ch])
            continue
        if segs and segs[-1][0] in (None, "MARK"):
            segs[-1][0] = sc  # leading neutral characters join the first real script
            segs[-1][1] += ch
        else:
            segs.append([sc, ch])
    if not segs:
        return []
    cjk_lang = language or ("ja" if any(_script_of(c) == "KANA" for c in text) else None)
    out: list[tuple[str, Face | None]] = []
    for sc, seg in segs:
        face = cover(seg, bold=bold, prefer=prefer, font=font, language=cjk_lang if sc == "CJK" else language)
        if face is None and font is not None:
            face = cover(seg, bold=bold, prefer=prefer, language=language)
        if face is None:  # no single face: fall back character by character
            for ch in seg:
                f = cover(ch, bold=bold, prefer=prefer, language=language)
                if out and out[-1][1] is f:
                    out[-1] = (out[-1][0] + ch, f)
                else:
                    out.append((ch, f))
            continue
        if out and out[-1][1] is face:
            out[-1] = (out[-1][0] + seg, face)
        else:
            out.append((seg, face))
    return out


def scripts(text: str) -> list[str]:
    """The scripts used in text (LATIN, DEVANAGARI, ARABIC, CJK, ...), from Unicode character names."""
    seen = []
    for c in text:
        if c.isspace() or not c.isprintable() or unicodedata.category(c)[0] in "PNSZ":
            if unicodedata.category(c) == "So" and "EMOJI" not in seen and ord(c) > 0x2000:
                seen.append("EMOJI")
            continue
        name = unicodedata.name(c, "")
        word = name.split(" ")[0]
        word = "CJK" if word in ("CJK", "HIRAGANA", "KATAKANA", "HANGUL") else word
        if word and word not in seen:
            seen.append(word)
    return seen


class Fonts(Result):
    """Installed font faces and the scripts each one covers."""
    kind = "fonts"

    def __init__(self, table):
        self.table = table

    def _fields(self) -> dict:
        return {"faces": self.table}

    def __str__(self) -> str:
        fams = self.table.groupby("family").size()
        return f"{len(self.table)} font faces in {len(fams)} families"


SAMPLES = {"Latin": "Aa", "Devanagari": "अक", "Bengali": "অক", "Tamil": "அக", "Telugu": "అక", "Gujarati": "અક",
           "Gurmukhi": "ਅਕ", "Kannada": "ಅಕ", "Malayalam": "അക", "Arabic": "اب", "Hebrew": "אב", "Thai": "กข",
           "Chinese": "中文", "Japanese": "かな", "Korean": "한글", "Cyrillic": "Жж", "Greek": "Ωω", "Emoji": "✨"}


def available():
    """A table of font families with the scripts each covers."""
    import pandas as pd
    rows = []
    for f in faces():
        rows.append({"family": f.family, "style": f.style, "path": f.path, "color": f.color,
                     **{s: {ord(c) for c in t} <= f.chars for s, t in SAMPLES.items()}})
    return Fonts(pd.DataFrame(rows))
