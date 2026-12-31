# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Fonts for every language and script, found on any system (decision D28).

    >>> fonts.cover("माझं वर्ष")            # a font file that has every character, or None
    >>> fonts.runs("2026: माझं वर्ष ✨")     # [(text, font), ...]: one font per stretch, falling back per script
    >>> print(fonts.available())             # families found, and which scripts each covers

Your own fonts and Google Fonts (0.1.3, decision D68):

    >>> fonts.add("~/Downloads/Brand Sans.woff2")          # a file or a folder; keep=True remembers it
    >>> fonts.google("Playfair Display")                   # fetched once with its licence, then found by name
    >>> tl.title("Our year", font="Playfair Display", bold=True)

Fonts are looked for in each system's usual places (macOS, Windows, Linux, the user's own folders),
in any folder in $NIVEULER_FONTS (separated by the system's path separator), in files and folders
given to add(), and in the fonts google() fetched. Web fonts (.woff, .woff2) and variable fonts are
turned into ordinary font files in niveuler's cache, a variable font as its Regular and Bold, so a
bold title gets a real bold. Which characters a font holds is read with fontTools once and cached by
file and date, so the second lookup is instant. Only google() goes to the network, and only when called.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from . import cache
from .result import Result

logging.getLogger("fontTools").setLevel(logging.ERROR)  # it warns about harmless quirks in system fonts

FONT_EXT = {".ttf", ".otf", ".ttc", ".otc"}
WEB_EXT = {".woff", ".woff2"}
FORMAT = 2          # 2 (0.1.3): records of your own fonts may point at a converted copy


class FontError(ValueError):
    """A font file niveuler cannot use, or a font Google Fonts does not have. The message says why."""


_ADDED: list[Path] = []      # files and folders given to add() in this session


def _own() -> Path:
    """niveuler's own font folder in the cache: google/ (fetched) and made/ (converted copies)."""
    return cache.root() / "fonts"


def _kept_file() -> Path:
    from . import config
    return config.root() / "fonts.json"


def _kept() -> list[Path]:
    f = _kept_file()
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        return [Path(x) for x in d.get("paths", []) if isinstance(x, str)]
    except (OSError, ValueError, AttributeError):
        return []


def _user_roots() -> list[Path]:
    """Your fonts, in the order they win a tie: $NIVEULER_FONTS, add(), kept paths, then fetched ones."""
    env = [Path(p) for p in os.environ.get("NIVEULER_FONTS", "").split(os.pathsep) if p]
    out: list[Path] = []
    for p in env + _ADDED + _kept() + [_own() / "google"]:
        if p.exists() and p not in out:
            out.append(p)
    return out


def _dirs() -> list[Path]:
    home = Path.home()
    d: list[Path] = []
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


def _rescan() -> None:
    """Read the font folders again after a change, keeping the on-disk index (which notices changed files by date)."""
    global _FACES
    _FACES = None
    faces()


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
    def files(root: Path, mine: bool):
        if root.is_file():
            yield root
            return
        for p in sorted(root.rglob("*")):
            if (p.suffix.lower() in FONT_EXT or (mine and p.suffix.lower() in WEB_EXT)) and p.is_file():
                yield p
    for root, mine in [(r, True) for r in _user_roots()] + [(r, False) for r in _dirs()]:
        for p in files(root, mine):
            key = str(p)
            if key in seen:
                continue
            mt = p.stat().st_mtime_ns
            rec = idx.get(key)
            if rec and rec["mtime"] == mt and all(Path(f.get("path", key)).is_file() for f in rec["faces"]):
                seen[key] = rec
            else:
                seen[key] = {"mtime": mt, "faces": _read_yours(p) if mine else _read(p)}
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
            out.append(Face(f.get("path", path), f["index"], f["family"], f["style"], frozenset(f["chars"]),
                            f["color"], f["strike"]))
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
            raise ValueError(f"there is no installed font named {font!r}; nl.fonts.available() lists them. "
                             f"nl.fonts.add(file) adds your own, and nl.fonts.google({font.strip()!r}) fetches it "
                             f"if Google Fonts has it")
        def plain(f: Face) -> bool:
            return f.style.lower() in ("regular", "book", "roman", "")

        def heavy(f: Face) -> bool:
            return "bold" in f.style.lower() and "italic" not in f.style.lower() and "oblique" not in f.style.lower()
        if bold and not any(heavy(f) for f in same):   # an installed variable font: make its Bold once (D68)
            upright = [f for f in same if "italic" not in f.style.lower() and Path(f.path).suffix.lower()
                       in (".ttf", ".otf") and _is_variable(Path(f.path))]
            if upright:
                try:
                    made = [{**r, "path": str(m)} for m in _make_static(Path(upright[0].path)) for r in _read(m)]
                except FontError:
                    made = []
                for r in made:
                    if "bold" in r["style"].lower():
                        return Face(r["path"], r["index"], same[0].family, r["style"], frozenset(r["chars"]),
                                    r["color"], r["strike"])
        # bold titles get the family's Bold, others its Regular (final QA: bold was ignored)
        return min(same, key=lambda f: (not heavy(f) if bold else not plain(f), "italic" in f.style.lower(), f.style))
    p = Path(font).expanduser()
    if not p.is_file():
        raise ValueError(f"{p} is not a font file (no such file): check the path")
    rec = _read_yours(p, strict=True)
    if not rec:
        raise ValueError(f"{p} is not a font niveuler can read: use a .ttf or .otf file")
    if bold:   # a variable font gave a Regular and a Bold: the bold title gets the Bold
        rec.sort(key=lambda f: "bold" not in f["style"].lower())
    f = rec[0]
    return Face(f.get("path", str(p)), f["index"], f["family"], f["style"], frozenset(f["chars"]), f["color"],
                f["strike"])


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


def _source(path: str) -> str:
    p = Path(path)
    own = _own()
    if cache.inside(p, own / "google"):
        return "google"
    if cache.inside(p, own) or any(cache.inside(p, r) or p == r for r in _user_roots()):
        return "yours"
    return "system"


def available():
    """A table of font families with the scripts each covers, and where each came from (system, yours, google)."""
    import pandas as pd
    rows = []
    for f in faces():
        rows.append({"family": f.family, "style": f.style, "source": _source(f.path), "path": f.path, "color": f.color,
                     **{s: {ord(c) for c in t} <= f.chars for s, t in SAMPLES.items()}})
    return Fonts(pd.DataFrame(rows))


# ---- your own fonts and Google Fonts (0.1.3, D68) ----------------------------------------------------------

def _is_variable(path: Path) -> bool:
    from fontTools.ttLib import TTFont
    try:
        f = TTFont(str(path), lazy=True)
    except Exception:
        return False
    try:
        return "fvar" in f
    finally:
        f.close()


def _rename(f, family: str, style: str) -> None:
    """Give a static copy one plain family and style name, so it is found as "<family>" + "Bold"."""
    name = f["name"]
    for nid in (16, 17, 21, 22, 25):
        name.removeNames(nameID=nid)
    ps = f"{family}-{style}".replace(" ", "")
    for nid, val in ((1, family), (2, style), (4, f"{family} {style}"), (6, ps)):
        name.removeNames(nameID=nid)
        name.setName(val, nid, 3, 1, 0x409)
        name.setName(val, nid, 1, 0, 0)


def _made_dir(path: Path) -> Path:
    import hashlib
    st = path.stat()
    key = hashlib.sha256(f"{path.resolve()}|{st.st_mtime_ns}|{st.st_size}".encode()).hexdigest()[:16]
    return _own() / "made" / key


def _save(f, folder: Path, stem: str) -> Path:
    """Write a font into folder atomically (a half-written font is never found by a scan)."""
    from . import config
    folder.mkdir(parents=True, exist_ok=True)
    ext = ".otf" if ("CFF " in f or "CFF2" in f) else ".ttf"
    tmp = config.new_temp(folder, ".tmp-", ".font")
    try:
        f.save(str(tmp))
        out = folder / f"{stem}{ext}"
        os.replace(tmp, out)
        return out
    finally:
        tmp.unlink(missing_ok=True)


def _make_static(path: Path) -> list[Path]:
    """A web font as an ordinary font; a variable font as static Regular and Bold (within its weight range)."""
    from fontTools.ttLib import TTFont
    out_dir = _made_dir(path)
    complete = out_dir / "complete"                   # written last: a half-made conversion is made again
    if complete.is_file():
        done = sorted(p for p in out_dir.glob("*") if p.suffix in (".ttf", ".otf"))
        if done:
            return done
    try:
        f = TTFont(str(path))
    except ImportError as e:          # fontTools reads WOFF2 only with brotli installed
        raise FontError(f"{path.name} is a WOFF2 web font, which needs the brotli package to read: "
                        f"pip install brotli ({e})") from None
    except Exception as e:
        raise FontError(f"{path.name} is not a font niveuler can read ({type(e).__name__}: {e}): download it again, or use another font") from None
    try:
        made = _convert(f, path, out_dir)
    except FontError:
        raise
    except Exception as e:            # instancer or a missing table: one bad font must never break every lookup
        raise FontError(f"{path.name} could not be made into a static font ({type(e).__name__}: {e}): use a static .ttf of this family") from None
    complete.write_text("1", encoding="utf-8")
    return made


def _convert(f, path: Path, out_dir: Path) -> list[Path]:
    from fontTools.ttLib import TTFont
    if "fvar" not in f:
        f.flavor = None
        return [_save(f, out_dir, path.stem)]
    from fontTools.varLib import instancer
    nm = f["name"]
    family = nm.getBestFamilyName() or path.stem
    italic = "italic" in (nm.getBestSubFamilyName() or "").lower() or "italic" in path.stem.lower()
    axes = {a.axisTag: a for a in f["fvar"].axes}
    pins = {tag: a.defaultValue for tag, a in axes.items()}
    weights = [400.0]
    if "wght" in axes:
        lo, hi = axes["wght"].minValue, axes["wght"].maxValue
        weights = sorted({min(max(400.0, lo), hi), min(max(700.0, lo), hi)})
    made = []
    for w in weights:
        g = TTFont(str(path))
        g.flavor = None
        if "wght" in axes:
            pins["wght"] = w
        static = instancer.instantiateVariableFont(g, dict(pins))
        style = ("Bold" if w >= 600 else "Regular") if len(weights) > 1 or w >= 600 else "Regular"
        if italic:
            style = "Italic" if style == "Regular" else "Bold Italic"
        static["OS/2"].usWeightClass = int(w)
        _rename(static, family, style)
        made.append(_save(static, out_dir, f"{path.stem.split('[')[0]}-{style.replace(' ', '')}"))
    return made


def _read_yours(path: Path, strict: bool = False) -> list[dict]:
    """Faces of one of your fonts. A web or variable font is read from its converted copies, and each record
    names the copy it came from. strict=True raises FontError instead of skipping a font it cannot use."""
    try:
        if path.suffix.lower() in WEB_EXT or (path.suffix.lower() in (".ttf", ".otf") and _is_variable(path)):
            recs = []
            for made in _make_static(path):
                recs += [{**r, "path": str(made)} for r in _read(made)]
            return recs
    except FontError:
        if strict:
            raise
        return []
    recs = _read(path)
    if not recs and strict:
        raise FontError(f"{path.name} is not a font niveuler can read: use a .ttf or .otf file")
    return recs


def _font_files(p: Path) -> list[Path]:
    if p.is_file():
        return [p]
    return sorted(q for q in p.rglob("*") if q.is_file() and q.suffix.lower() in FONT_EXT | WEB_EXT)


def add(path, *, keep: bool = False) -> list[str]:
    """Use your own fonts: a font file (.ttf, .otf, .ttc, .woff, .woff2) or a folder of them. Returns the
    family names, which then work anywhere a font is named (titles, the theme, saved timelines).

    Web fonts and variable fonts are converted once into niveuler's cache (a variable font becomes its
    Regular and Bold). keep=True remembers the path for later sessions (in niveuler's settings folder);
    without it the fonts last until Python exits. forget(path) undoes either."""
    p = Path(path).expanduser()
    if not p.exists():
        raise FileNotFoundError(f"{p}: no such file or folder")
    p = p.resolve()
    found = _font_files(p)
    if p.is_file() and p.suffix.lower() not in FONT_EXT | WEB_EXT:
        raise FontError(f"{p.name} is not a font file (niveuler reads .ttf, .otf, .ttc, .otc, .woff and .woff2): convert it to one of these")
    if not found:
        raise FontError(f"{p} holds no font files (.ttf, .otf, .ttc, .otc, .woff, .woff2): point at a folder that holds fonts")
    families: list[str] = []
    for f in found:                              # convert and check now, so a bad file is named here
        for r in _read_yours(f, strict=p.is_file()):
            if r["family"] not in families:
                families.append(r["family"])
    if not families:
        raise FontError(f"none of the {len(found)} font files in {p} could be read: use .ttf or .otf files")
    if p not in _ADDED:
        _ADDED.append(p)
    if keep:
        from . import config
        kept = [str(x) for x in _kept()]
        if str(p) not in kept:
            config.write_json(_kept_file(), {"format": 1, "paths": kept + [str(p)]})
    _rescan()
    return families


def forget(path) -> bool:
    """Stop using fonts given to add(), in this session and (if kept) later ones. True if it was known."""
    p = Path(path).expanduser().resolve()
    known = p in _ADDED
    if known:
        _ADDED.remove(p)
    kept = [str(x) for x in _kept()]
    if str(p) in kept:
        from . import config
        config.write_json(_kept_file(), {"format": 1, "paths": [k for k in kept if k != str(p)]})
        known = True
    _rescan()
    return known


# Google Fonts: the public CSS API (no key) lists a family's files; an unrecognised user agent is served
# plain TrueType, which is what FreeType and fontTools read best. Only these hosts are ever contacted.
CSS_API = "https://fonts.googleapis.com/css2"
FILE_HOST = "fonts.gstatic.com"
LICENCE_URLS = [("ofl", "OFL.txt", "SIL Open Font License 1.1"), ("apache", "LICENSE.txt", "Apache License 2.0"),
                ("ufl", "UFL.txt", "Ubuntu Font Licence 1.0")]
LICENCE_HOST = "https://raw.githubusercontent.com/google/fonts/main"
MAX_FONT = 40 * 1024 * 1024
_FAMILY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ]{0,63}$")


class _NotFound(Exception):
    pass


def _get(url: str, limit: int) -> bytes:
    """One GET over https, no secrets sent, same-host redirects only, at most limit bytes."""
    import urllib.error
    import urllib.request

    from . import __version__, _net
    req = urllib.request.Request(url, headers={"User-Agent": f"niveuler/{__version__}"})  # noqa: S310 - https only
    if not url.startswith("https://"):
        raise _net.UnsafeRequest(f"{url}: fonts are fetched over https only")
    try:
        with _net.open(req, 30, sends_secret=False) as r:
            return _net.read(r, limit)
    except urllib.error.HTTPError as e:
        if e.code in (400, 404):
            raise _NotFound(f"Google Fonts has nothing at {url}: check the family name, or try again later") from None
        raise


def _slug(family: str) -> str:
    return family.lower().replace(" ", "")


def _css_faces(css: str) -> list[tuple[str, int, str]]:
    """(style, weight, url) for each @font-face in a Google Fonts stylesheet; only fonts.gstatic.com files."""
    import re
    import urllib.parse
    out = []
    for block in re.findall(r"@font-face\s*\{([^}]*)\}", css):
        style = re.search(r"font-style:\s*(\w+)", block)
        weight = re.search(r"font-weight:\s*(\d+)", block)
        url = re.search(r"url\(([^)]+)\)", block)
        if not (style and weight and url):
            continue
        u = url.group(1).strip("'\"")
        parts = urllib.parse.urlparse(u)
        if parts.scheme != "https" or parts.hostname != FILE_HOST:
            raise FontError(f"Google Fonts pointed at {u}, which is not on {FILE_HOST}; nothing was fetched: try again later")
        out.append((style.group(1), int(weight.group(1)), u))
    return out


def google(family: str, *, weights=(400, 700), italic: bool = False, refresh: bool = False) -> str:
    """Fetch a family from Google Fonts (fonts.google.com), once, and use it by name from then on.

    Returns the family name to pass as font=. Each weight in `weights` the family has is fetched (a family
    without one is fine: it is skipped and said so); italic=True also fetches the italics. The files, the
    family's licence (from Google's own font repository) and a note of where they came from are kept in
    niveuler's cache under fonts/google/, so the second call is offline. This is the only niveuler call
    that fetches fonts, and only fonts.googleapis.com, fonts.gstatic.com and raw.githubusercontent.com are
    contacted. Google Fonts' families are free to use in films (SIL OFL, Apache or Ubuntu licence)."""
    import datetime
    import urllib.parse

    from . import config
    if not isinstance(family, str) or not _FAMILY.match(family.strip()):
        raise FontError(f"{family!r} is not a Google Fonts family name; use the name as fonts.google.com shows "
                        f"it, such as \"Playfair Display\" (letters, digits and spaces)")
    family = " ".join(family.split())
    ws = sorted({int(w) for w in ([weights] if isinstance(weights, (int, float)) else weights)})
    if not ws or any(not 100 <= w <= 1000 for w in ws):
        raise FontError(f"weights must be between 100 and 1000 (400 is regular, 700 bold), not {weights!r}")
    folder = _own() / "google" / _slug(family)
    note = folder / "source.json"
    if note.is_file() and not refresh:
        try:
            have = json.loads(note.read_text(encoding="utf-8"))
            known = set(have.get("weights", [])) | set(have.get("asked_weights", []))   # asked, even if absent
            if set(ws) <= known and (not italic or have.get("italic") or have.get("asked_italic")):
                _rescan()
                return have["family"]
        except (ValueError, KeyError, TypeError):
            pass
    base = f"{CSS_API}?family={urllib.parse.quote_plus(family)}"
    try:
        _get(base, 1024 * 1024)                     # does the family exist at all?
    except _NotFound:
        raise FontError(f"Google Fonts has no family named {family!r}; check the spelling on fonts.google.com "
                        f"(names are as the site shows them, with spaces: \"Playfair Display\")") from None
    wanted = [(i, w) for i in ((0, 1) if italic else (0,)) for w in ws]
    got: dict[tuple[str, int], str] = {}
    missing = []
    for i, w in wanted:
        try:
            css = _get(f"{base}:ital,wght@{i},{w}", 1024 * 1024).decode("utf-8", "replace")
        except _NotFound:
            missing.append(f"{w}{' italic' if i else ''}")
            continue
        for style, weight, url in _css_faces(css):
            got.setdefault((style, weight), url)
    if not got:                                       # a family with none of the asked weights: take its default
        for style, weight, url in _css_faces(_get(base, 1024 * 1024).decode("utf-8", "replace")):
            got.setdefault((style, weight), url)
    if not got:
        raise FontError(f"Google Fonts listed no font files for {family!r}: check the family name")
    folder.mkdir(parents=True, exist_ok=True)
    files, name, fetched = [], family, set()
    for (style, weight), url in sorted(got.items()):
        if url in fetched:                            # one variable file can serve several weights
            continue
        fetched.add(url)
        data = _get(url, MAX_FONT)
        tmp = config.new_temp(folder, ".tmp-", ".font")
        try:
            tmp.write_bytes(data)
            recs = _read(tmp)
            if not recs:
                raise FontError(f"the file Google Fonts sent for {family} {weight} {style} is not a readable font: try again later")
            name = recs[0]["family"]
            out = folder / f"{_slug(family)}-{weight}{'i' if style == 'italic' else ''}.ttf"
            os.replace(tmp, out)
            files.append(out.name)
        finally:
            tmp.unlink(missing_ok=True)
    licence, licence_name = None, None
    for kind, fname, lname in LICENCE_URLS:
        try:
            text = _get(f"{LICENCE_HOST}/{kind}/{_slug(family)}/{fname}", 1024 * 1024)
        except _NotFound:
            continue
        config.write_text_atomic(folder / "LICENCE.txt", text.decode("utf-8", "replace"))
        licence, licence_name = "LICENCE.txt", lname
        break
    if folder.is_dir() and not refresh and note.is_file():
        try:                                       # weights asked before, and found missing, stay known
            old = json.loads(note.read_text(encoding="utf-8"))
            ws = sorted(set(ws) | set(old.get("asked_weights", [])))
            italic = italic or bool(old.get("asked_italic"))
        except (ValueError, TypeError):
            pass
    config.write_json(note, {"family": name, "asked": family, "asked_weights": ws, "asked_italic": bool(italic),
                             "weights": sorted({w for _, w in got}),
                             "italic": any(s == "italic" for s, _ in got), "files": files,
                             "missing": missing, "licence": licence_name, "licence_file": licence,
                             "source": f"https://fonts.google.com/specimen/{urllib.parse.quote(family)}",
                             "fetched": datetime.date.today().isoformat()})
    if missing:
        import warnings
        warnings.warn(f"{family} has no {', '.join(missing)} on Google Fonts; the nearest weights are used",
                      stacklevel=2)
    _rescan()
    return name
