# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Text in any language and script, drawn right: titles, captions and subtitles (decision D28).

    >>> img = render("माझं वर्ष ✨", size=96)                       # shaped Devanagari + colour emoji, RGBA
    >>> card("My Supposedly Ordinary Year", like="clip.mp4").save("title.png")
    >>> p = overlay_plan("clip.mp4", "title.png", "clip_title.mov", at_s=1, seconds=3); p.apply()
    >>> write_subtitles(nl.speech.transcribe("talk.mp4"), "talk.srt")
    >>> mux_subtitles_plan("talk.mp4", "talk.srt", "talk_subs.mp4", language="mr").apply()

Shaping (conjuncts and vowel signs in Indic scripts, joining in Arabic, right-to-left order) is done by
HarfBuzz and FriBiDi through Pillow's Raqm layout, the same on every system; FFmpeg's own text
filters are not used because many builds lack them. Each stretch of a line is drawn in the best font
for its script (fonts.runs), so one title can mix English, Marathi and emoji. A script with no
installed font raises MissingFont naming the script, instead of drawing empty boxes.
"""
from __future__ import annotations

import functools
import hashlib
import os
import unicodedata
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

from . import _color, _ff, cache, config, fonts

if TYPE_CHECKING:
    import pandas as pd

from ._graphemes import clusters
from .plan import Plan, Step
from .theme import get, pick

RTL = {"ARABIC", "HEBREW", "SYRIAC", "THAANA", "NKO", "ADLAM"}
CAN_SHAPE = features.check("raqm") and os.environ.get("NIVEULER_NO_SHAPING") != "1"  # the variable simulates a machine without FriBiDi


class MissingFont(LookupError):
    """No installed font has some of the characters. The message names the script and a font to install."""


def _rgba(color) -> tuple[int, int, int, int]:
    """#rgb, #rgba, #rrggbb, #rrggbbaa, or an (r, g, b[, a]) tuple."""
    if isinstance(color, str):
        c = color.strip().lstrip("#")
        if len(c) in (3, 4):
            c = "".join(ch * 2 for ch in c)          # CSS shorthand: #fff is #ffffff
        if len(c) == 6:
            c += "ff"
        if len(c) != 8 or any(ch not in "0123456789abcdefABCDEF" for ch in c):
            raise ValueError(f"colour {color!r}: use #rgb, #rrggbb or #rrggbbaa")
        r, g, b, a = (int(c[i:i + 2], 16) for i in (0, 2, 4, 6))
        return r, g, b, a
    return tuple(color) + ((255,) if len(color) == 3 else ())


def _font(face: fonts.Face, size: int):
    eng = ImageFont.Layout.RAQM if CAN_SHAPE else ImageFont.Layout.BASIC
    px = face.strike if face.color and face.strike else size
    return ImageFont.truetype(face.path, px, index=face.index, layout_engine=eng)


def _direction(text: str) -> str:
    for ch in text:
        bidi = unicodedata.bidirectional(ch)
        if bidi in ("R", "AL"):
            return "rtl"
        if bidi == "L":
            return "ltr"
    return "ltr"


def _missing(seg: str) -> MissingFont:
    sc = fonts.scripts(seg) or ["UNKNOWN"]
    name = sc[0].title()
    return MissingFont(f"no installed font has the {name} characters in {seg!r}. Install one (for example "
                       f"'Noto Sans {name}', free from fonts.google.com/noto) or set NIVEULER_FONTS to a folder with one.")


def _draw_run(seg: str, face: fonts.Face, size: int, color, language: str | None) -> tuple[Image.Image, int]:
    """One stretch in one face, cropped to its advance and the face's ascent + descent (or its ink, if that is
    larger), and its ascent
    (pixels from the top to the baseline), so stretches in different faces can share one baseline."""
    f = _font(face, size)
    kw: dict[str, Any] = {}
    if CAN_SHAPE:
        kw["direction"] = _direction(seg)
        if language:
            kw["language"] = language
    adv = f.getlength(seg, **kw)
    asc, desc = f.getmetrics()
    # marks may reach past the face's ascent and descent (Devanagari's i-matra loop and chandra, stacked Vietnamese
    # or Thai marks): the canvas grows to the ink, or they were sliced off flat at the ascent line
    x0, y0, x1, y1 = f.getbbox(seg, **kw) if seg.strip() else (0, 0, 0, 0)
    left, top = max(0, -x0), max(0, -y0)
    w, h = max(1, int(np.ceil(adv)) + 2, x1 + 2) + left, max(asc + desc, y1) + top
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if face.color:
        d.text((left, top), seg, font=f, embedded_color=True, **kw)
        k = size / f.size
        im = im.resize((max(1, round(w * k)), max(1, round(h * k))), Image.Resampling.LANCZOS)
        return im, round((asc + top) * k)
    d.text((left, top), seg, font=f, fill=_rgba(color), **kw)
    return im, asc + top


NEEDS_SHAPING = {"DEVANAGARI", "BENGALI", "GURMUKHI", "GUJARATI", "ORIYA", "TAMIL", "TELUGU", "KANNADA",
                 "MALAYALAM", "SINHALA", "ARABIC", "HEBREW", "SYRIAC", "THAANA", "THAI", "LAO", "TIBETAN",
                 "MYANMAR", "KHMER"}  # as fonts._script_of names them


class NeedsShaping(RuntimeError):
    """The text needs a shaping engine (Raqm with FriBiDi) that Pillow cannot find on this machine."""


def _check_shaping(line: str) -> None:
    if CAN_SHAPE:
        return
    need = sorted(n.title() for n in {fonts._script_of(ch) or "" for ch in line} & NEEDS_SHAPING)
    if need:
        raise NeedsShaping(
            f"{', '.join(need)} text needs shaping (joined letters, conjuncts, right-to-left), and Pillow cannot "
            f"find FriBiDi here, so it would draw it wrongly. Install FriBiDi: macOS `brew install fribidi`, "
            f"Debian/Ubuntu `apt install libfribidi0`, Fedora `dnf install fribidi`; on Windows put fribidi.dll "
            f"on PATH. `niveuler doctor` shows whether shaping works.")


def _line_image(line: str, size: int, color, bold: bool, language: str | None, font) -> Image.Image:
    _check_shaping(line)
    runs = fonts.runs(line, bold=bold, font=font, language=language)
    parts = []
    for seg, face in runs:
        if face is None:
            if seg.strip():
                raise _missing(seg)
            continue
        parts.append(_draw_run(seg, face, size, color, language))
    if _direction(line) == "rtl":
        parts.reverse()  # a right-to-left line places its stretches from the right
    if not parts:
        return Image.new("RGBA", (1, max(1, size)), (0, 0, 0, 0))
    # every stretch sits on one baseline: below the tallest ascent among them
    base = max(a for _, a in parts)
    deep = max(p.height - a for p, a in parts)
    line_h = max(base + deep, int(size * 1.3))
    top = (line_h - (base + deep)) // 2            # centre the inked band in the line's height
    out = Image.new("RGBA", (sum(p.width for p, _ in parts), line_h), (0, 0, 0, 0))
    x = 0
    for p, a in parts:
        out.alpha_composite(p, (x, top + base - a))
        x += p.width
    return out


def _measure(text: str, size: int, bold: bool, language: str | None, font) -> float:
    return sum(_font(face, size).getlength(seg) * ((size / face.strike) if face.color and face.strike else 1)
               for seg, face in fonts.runs(text, bold=bold, font=font, language=language) if face)


def wrap(text: str, width_px: int, *, size: int, bold: bool = False, language: str | None = None, font=None) -> list[str]:
    """Break text into lines no wider than width_px. Words break at spaces; Chinese, Japanese and
    Thai, which do not use spaces, may break between characters, never inside a letter with its marks or a conjunct."""
    lines: list[str] = []
    for para in text.split("\n"):
        words = para.split(" ")
        cur = ""
        for w in words:
            trial = (cur + " " + w).strip() if cur else w
            if _measure(trial, size, bold, language, font) <= width_px or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = w
            # a single word or a spaceless CJK/Thai run wider than the line: break between characters
            while _measure(cur, size, bold, language, font) > width_px and len(parts := clusters(cur)) > 1:
                cut = len(parts)
                while cut > 1 and _measure("".join(parts[:cut]), size, bold, language, font) > width_px:
                    cut -= 1
                lines.append("".join(parts[:cut]))
                cur = "".join(parts[cut:])
        lines.append(cur)
    return lines


def render(text: str, *, size: int = 72, color="#ffffff", width: int | None = None, align: str = "center",
           bold: bool = False, language: str | None = None, font=None, line_spacing: float = 1.15,
           shadow: float = 0.0, outline: int = 0, outline_color="#000000") -> Image.Image:
    """Draw text as an RGBA image. `width` wraps it; `shadow` (0..1) adds a soft drop shadow; `outline`
    adds a border in pixels (for subtitles over busy pictures). `language` (e.g. "mr", "ja", "sr")
    picks language-specific letter forms and, for Chinese, Japanese and Korean, the right font."""
    lines = wrap(text, width, size=size, bold=bold, language=language, font=font) if width else text.split("\n")
    imgs = [_line_image(l, size, color, bold, language, font) for l in lines]
    step = int(size * line_spacing * 1.15)
    W = max(i.width for i in imgs)
    H = step * (len(imgs) - 1) + imgs[-1].height
    pad = int(size * 0.25) + outline
    out = Image.new("RGBA", (W + 2 * pad, H + 2 * pad), (0, 0, 0, 0))
    for k, im in enumerate(imgs):
        x = pad + {"left": 0, "center": (W - im.width) // 2, "right": W - im.width}[align]
        out.alpha_composite(im, (x, pad + k * step))
    if outline:
        a = out.getchannel("A").filter(ImageFilter.MaxFilter(2 * outline + 1))
        ring = Image.new("RGBA", out.size, _rgba(outline_color))
        ring.putalpha(a)
        ring.alpha_composite(out)
        out = ring
    if shadow > 0:
        a = out.getchannel("A").filter(ImageFilter.GaussianBlur(size * 0.06))
        sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
        sh.putalpha(a.point(lambda v: min(255, int(v * shadow * 1.3))))
        base = Image.new("RGBA", (out.width + size // 20, out.height + size // 20), (0, 0, 0, 0))
        base.alpha_composite(sh, (size // 20, size // 20))
        base.alpha_composite(out, (0, 0))
        out = base
    return out


def safe_box(frame: tuple[int, int], safe=None) -> tuple[int, int, int, int]:
    """The part of the frame titles stay inside, as (left, top, right, bottom) pixels: the frame less the theme's
    safe_area (top, right, bottom, left as fractions), where a platform's buttons and captions cover the picture
    (0.1.3)."""
    t, r, b, l = pick(safe, "safe_area")
    W, H = frame
    return int(W * l), int(H * t), int(W * (1 - r)), int(H * (1 - b))


def check_fits(text: str, *, frame: tuple[int, int], size: int | None = None, position: str | None = None,
               margin: float = 0.08, bold: bool | None = None, language: str | None = None, font=None,
               **_ignored) -> int:
    """The text size a title card would use, after checking that its wrapped lines fit the frame's height.
    Measures glyph widths only, so nothing large is allocated (QA round 3, finding 1: a 499-character title
    at the frame's height passed every option check, then needed 10 GB to draw). Raises ValueError."""
    position, bold, font = pick(position, "title_position"), pick(bold, "bold_titles"), pick(font, "font")
    W, H = frame
    x0, y0, x1, y1 = safe_box(frame, _ignored.get("safe"))
    size = size or max(24, int(min(W, H) * (0.09 if position == "center" else 0.068)))
    lines = wrap(text, int((x1 - x0) * (1 - 2 * margin)), size=size, bold=bold, language=language, font=font)
    tall = int(size * 1.15 * 1.15) * (len(lines) - 1) + int(size * 1.4)
    if tall > y1 - y0:
        raise ValueError(f"the title does not fit the frame: {len(lines)} line(s) at {size} px need about {tall} px "
                         f"of a {H} px frame; use a smaller size or fewer words")
    return size


def card(text: str, *, like=None, frame: tuple[int, int] = (1920, 1080), position: str | None = None,
         size: int | None = None, color=None, bold: bool | None = None, language: str | None = None, font=None,
         shadow: float | None = None, background=None, margin: float = 0.08, scrim: float | None = None,
         safe=None) -> Image.Image:
    """A full-frame RGBA title card: text placed in the frame (center, lower-third, top), transparent
    around it unless `background` is a colour. `like=` a video or still takes its size.

    Readable over any picture by default: a soft drop shadow always, and for lower thirds a feathered
    dark band behind the text (`scrim`, 0 to turn it off), because a caption that disappears into a
    white shirt is worse than none. Text stays inside the theme's safe_area (or `safe`, as (top, right, bottom,
    left) fractions), clear of where Instagram, Shorts or TikTok draw their buttons and captions (0.1.3)."""
    position, color, bold = pick(position, "title_position"), pick(color, "title_color"), pick(bold, "bold_titles")
    shadow, font, scrim = pick(shadow, "shadow"), pick(font, "font"), pick(scrim, "scrim")
    if like is not None:
        from . import _probe
        from .effects import shape_of
        frame = shape_of(like, long_side=4096, even=_probe.kind_of(Path(like), probe=True) != "photo")
    W, H = frame
    # size by the short side, so a vertical 9:16 frame gets the same weight as 16:9; refused if it cannot fit
    size = check_fits(text, frame=frame, size=size, position=position, margin=margin, bold=bold,
                      language=language, font=font, safe=safe)
    x0, y0, x1, y1 = safe_box(frame, safe)
    sw, sh = x1 - x0, y1 - y0
    img = render(text, size=size, color=color, width=int(sw * (1 - 2 * margin)), bold=bold, language=language,
                 font=font, shadow=shadow)
    out = Image.new("RGBA", (W, H), _rgba(background) if background else (0, 0, 0, 0))
    x = x0 + (sw - img.width) // 2
    y = y0 + {"center": (sh - img.height) // 2, "lower-third": int(sh * 0.78) - img.height // 2,
              "top": int(sh * margin)}[position]
    y = max(y0, min(y, y1 - img.height))    # a tall block moves up rather than losing lines (final QA)
    scrim = (0.45 if position == "lower-third" else 0.0) if scrim is None else scrim
    if scrim > 0 and background is None:
        band = Image.new("L", (W, H), 0)
        bd = ImageDraw.Draw(band)
        padx, pady = int(size * 1.2), int(size * 0.35)
        bd.rounded_rectangle((max(0, x - padx), max(0, y - pady), min(W, x + img.width + padx), min(H, y + img.height + pady)),
                             radius=int(size * 0.6), fill=int(255 * scrim))
        band = band.filter(ImageFilter.GaussianBlur(size * 0.6))  # feathered: no hard box edge
        dark = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dark.putalpha(band)
        out.alpha_composite(dark)
    out.alpha_composite(img, (max(0, x), max(0, y)))
    return out


def save_card(img: Image.Image) -> Path:
    """Save a card into niveuler's cache, named by its content."""
    h = hashlib.sha256(img.tobytes() + str(img.size).encode()).hexdigest()[:24]
    p = cache.root() / "cards" / f"{h}.png"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        img.save(p)
    return p


# ---------------------------------------------------------------- titles over footage

def overlay_plan(source, title, output, *, at_s: float = 0.0, seconds: float | None = None, fade: float | None = None,
                 overwrite: bool = False) -> Plan:
    """Plan laying a title card (an RGBA image or PNG, the source's size) over a video, fading in and out.
    Encoded once, like effects: .mov ProRes master, .mkv lossless, .mp4 H.264."""
    from . import effects
    seconds, fade = pick(seconds, "title_seconds"), pick(fade, "fade")
    src = Path(source).expanduser().resolve()
    out = Path(output).expanduser().resolve()
    png = save_card(title) if isinstance(title, Image.Image) else Path(title).expanduser().resolve()
    info = effects._video_info(src)
    with Image.open(png) as im:
        tw, th = im.size
    if (tw, th) != (info["w"], info["h"]) and abs(tw / th - info["w"] / info["h"]) > 0.02 * info["w"] / info["h"]:
        raise ValueError(f"the title is {tw}x{th} but {src.name} is {info['w']}x{info['h']}: make it with like={src.name!r}")
    end = at_s + seconds
    fc = (f"[1:v]scale={info['w']}:{info['h']},format=rgba,"
          f"fade=t=in:st={at_s}:d={fade}:alpha=1,fade=t=out:st={end - fade}:d={fade}:alpha=1[t];"
          f"[0:v]{_color.filter_709()}[base];[base][t]overlay=0:0:enable='between(t,{at_s},{end})':format=auto[v]")
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(src), "-loop", "1", "-framerate", str(info["fps"]),
           "-t", f"{info['dur']:.4f}", "-i", str(png), "-filter_complex", fc, "-map", "[v]",
           *effects._audio(out, info["acodec"]), *effects._encoder(out), "-r", str(info["fps"])]
    plan = Plan(f"title over {src.name} from {at_s:.2f} to {end:.2f} s", overwrite=overwrite)

    def run():
        tmp = config.temp_beside(out)
        r = _ff.run(cmd + [str(tmp)], capture_output=True, text=True)
        if r.returncode != 0:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(_ff.explain("FFmpeg could not lay the title", r.stderr, tail=400))
        tmp.replace(out)

    plan.steps.append(Step(f"overlay title, fade {fade:.1f} s, encode once to {out.suffix}", [str(out)],
                           est_seconds=info["dur"] * 0.5, run=run))
    return plan


# ---------------------------------------------------------------- subtitles

def _ts(t: float, sep: str) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def write_subtitles(transcript, path, *, max_chars: int | None = None, overwrite: bool = False) -> Path:
    """Write a transcript (or a DataFrame with start_s, end_s, text) as SRT or WebVTT (by extension),
    UTF-8, any language. Long lines are split at a space near the middle into two lines. An existing file
    is replaced only with overwrite=True."""
    max_chars = pick(max_chars, "subtitle_chars")
    segs = transcript.segments if hasattr(transcript, "segments") else transcript
    out = Path(path).expanduser()
    vtt = out.suffix.lower() == ".vtt"
    lines = ["WEBVTT", ""] if vtt else []
    n = 0
    for r in segs.itertuples():
        given = [" ".join(l.split()) for l in str(r.text).strip().split("\n")]
        txt = "\n".join(l for l in given if l)   # line breaks someone chose are kept
        if not txt:
            continue
        if "\n" not in txt and len(txt) > max_chars and " " in txt:
            mid = len(txt) // 2
            cut = min((i for i, c in enumerate(txt) if c == " "), key=lambda i: abs(i - mid))
            txt = txt[:cut] + "\n" + txt[cut + 1:]
        n += 1
        if not vtt:
            lines.append(str(n))
        lines.append(f"{_ts(r.start_s, '.' if vtt else ',')} --> {_ts(r.end_s, '.' if vtt else ',')}")
        lines += [txt, ""]
    # the plan rules (QA round 2, finding 13): never among originals, and never over an existing file unless
    # overwrite=True (a hand-edited .srt looks like niveuler's own, so none is replaced unasked)
    from .plan import check_write
    out = check_write(out, overwrite=overwrite)
    config.write_text_atomic(out, "\n".join(lines))
    return out


ISO639_2 = {"en": "eng", "mr": "mar", "hi": "hin", "bn": "ben", "ta": "tam", "te": "tel", "gu": "guj", "pa": "pan",
            "kn": "kan", "ml": "mal", "ur": "urd", "ar": "ara", "he": "heb", "fr": "fra", "de": "deu", "es": "spa",
            "it": "ita", "pt": "por", "ru": "rus", "ja": "jpn", "zh": "zho", "ko": "kor", "th": "tha", "tr": "tur",
            "fa": "fas", "nl": "nld", "sv": "swe", "pl": "pol", "uk": "ukr", "el": "ell", "id": "ind", "vi": "vie"}


def mux_subtitles_plan(video, subtitles, output, *, language: str | None = None, overwrite: bool = False) -> Plan:
    """Plan adding subtitles as a switchable track (video and sound copied, not re-encoded), tagged
    with the language so players list it by name. .mp4/.mov get mov_text, .mkv keeps SRT."""
    src, sub, out = (Path(p).expanduser().resolve() for p in (video, subtitles, output))
    codec = "srt" if out.suffix.lower() == ".mkv" else "mov_text"
    lang = ISO639_2.get((language or "").split("-")[0].lower(), language or "und")
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(src), "-i", str(sub), "-map", "0:v", "-map", "0:a?",
           "-map", "1:0", "-c:v", "copy", "-c:a", "copy", "-c:s", codec, "-metadata:s:s:0", f"language={lang}"]
    plan = Plan(f"add {lang} subtitles to {src.name}", overwrite=overwrite)

    def run():
        tmp = config.temp_beside(out)
        r = _ff.run(cmd + [str(tmp)], capture_output=True, text=True)
        if r.returncode != 0:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(_ff.explain("FFmpeg could not add the subtitles", r.stderr, tail=300))
        tmp.replace(out)

    plan.steps.append(Step(f"copy picture and sound, add a {codec} track ({lang})", [str(out)],
                           est_bytes=src.stat().st_size, est_seconds=2, run=run))
    return plan


def read_subtitles(path) -> pd.DataFrame:
    """Read an .srt or .vtt file into a table of start_s, end_s, text (any language).

    Accepts what real files contain (QA round 2, finding 8): WebVTT's short mm:ss.mmm times, cue settings
    after the times, voice and style tags (<v Asha>, <i>, <b>, <c.x>), HTML entities, and files saved in
    the old Windows encoding (cp1252) instead of UTF-8. The table's `attrs["encoding"]` says which was used."""
    import html
    import re

    import pandas as pd
    raw = Path(path).expanduser().read_bytes()
    try:
        body, enc = raw.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        body, enc = raw.decode("cp1252", errors="replace"), "cp1252"
    t = r"(?:(\d+):)?(\d{1,2}):(\d\d)[,.](\d{1,3})"
    rows = []
    for block in re.split(r"\n\s*\n", body.replace("\r\n", "\n").replace("\r", "\n")):
        lines = [ln for ln in block.strip().split("\n") if ln.strip()]
        for i, ln in enumerate(lines):
            m = re.match(rf"\s*{t}\s*-->\s*{t}", ln)
            if m:
                g = m.groups()

                def secs(h, mi, se, ms):
                    return int(h or 0) * 3600 + int(mi) * 60 + int(se) + int(ms.ljust(3, "0")) / 1000
                words = "\n".join(lines[i + 1:])
                words = html.unescape(re.sub(r"</?(?:v|i|b|u|c|lang|ruby|rt)(?:[ .][^>]*)?>", "", words))
                rows.append((secs(*g[:4]), secs(*g[4:]), words.strip()))
                break
    out = pd.DataFrame(rows, columns=["start_s", "end_s", "text"])
    out.attrs["encoding"] = enc
    return out


def _cue_at(frame: tuple[int, int], cue: tuple[int, int], place: str) -> tuple[int, int]:
    """Where a subtitle card goes: centred, low or high inside the safe area, clear of an app's captions and buttons."""
    x0, y0, x1, y1 = safe_box(frame)
    margin = int(frame[1] * 0.08)
    y = y0 + margin if place == "top" else y1 - margin - cue[1]
    return x0 + (x1 - x0 - cue[0]) // 2, max(0, min(y, frame[1] - cue[1]))


def burn_plan(video, subtitles, output, *, size: int | None = None, language: str | None = None,
              color=None, outline: int | None = None, overwrite: bool = False) -> Plan:
    """Plan drawing subtitles into the picture (for Instagram and players that ignore subtitle tracks).
    `subtitles` is a transcript, a table (start_s, end_s, text) or an .srt/.vtt file. Each cue is shaped
    like any title (every script, emoji), outlined for busy pictures, placed low in the frame (or high where a
    `position` column says "top", as `nl.captions.place` gives), and everything is encoded once."""
    from . import effects
    if isinstance(subtitles, (str, Path)):
        segs = read_subtitles(subtitles)
    else:
        segs = subtitles.segments if hasattr(subtitles, "segments") else subtitles
        if language is None:
            language = getattr(subtitles, "language", None)
    src, out = Path(video).expanduser().resolve(), Path(output).expanduser().resolve()
    info = effects._video_info(src)
    W, H = info["w"], info["h"]
    short = min(W, H)
    size = size or max(20, int(short * 0.055))
    outline = max(2, size // 14) if outline is None else outline
    color = pick(color, "title_color")
    places = list(segs["position"]) if "position" in getattr(segs, "columns", ()) else ["bottom"] * len(segs)
    unknown = sorted({str(v) for v in places} - {"top", "bottom"})
    if unknown:
        raise ValueError(f"position is top or bottom, not {', '.join(unknown[:3])}: take it from nl.captions.place, "
                         f"or drop the column")
    cues = []
    for r, place in zip(segs.itertuples(), places):
        words = " ".join(str(r.text).split()) if "\n" not in str(r.text) else str(r.text).strip()
        if not words or r.end_s <= r.start_s:
            continue
        img = render(words, size=size, color=color, width=int(W * 0.84), language=language, outline=outline,
                     shadow=0.5)
        frame = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        frame.alpha_composite(img, _cue_at((W, H), img.size, place))
        cues.append((float(r.start_s), float(r.end_s), save_card(frame)))
    if not cues:
        raise ValueError("no subtitle cues with text: pass a subtitle file or table with words")
    # One overlay stream, not one input per cue (QA round 2, finding 7): the cue cards and transparent gaps
    # play in order through FFmpeg's concat demuxer, each for its exact length, so the command stays short
    # (Windows allows 32,767 characters) and one card is in memory at a time. Overlapping cues are cut at
    # the next cue's start, since one line of subtitles shows at a time.
    cues.sort(key=lambda c: c[0])
    blank = save_card(Image.new("RGBA", (W, H), (0, 0, 0, 0)))
    entries: list = []
    t = 0.0
    for k, (a, b, png) in enumerate(cues):
        b = min(b, cues[k + 1][0]) if k + 1 < len(cues) else b
        if b - max(a, t) <= 0.0005:
            continue
        if a - t > 0.0005:
            entries.append((blank, a - t))
        entries.append((png, b - max(a, t)))
        t = b
    entries += [(blank, max(1.0, info["dur"] - t + 1.0)), blank]   # the demuxer needs the last file twice
    cue_list = _ff.concat_list(entries)     # written when the plan runs, in a folder removed after it
    graph = [f"[0:v]{_color.filter_709()}[base]", "[1:v]format=rgba[subs]",
             "[base][subs]overlay=0:0:format=auto:eof_action=pass:shortest=0[out]"]
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(src), "-f", "concat", "-safe", "0", "-i", "@CUES@",
           "-filter_complex", ";".join(graph), "-map", "[out]",
           *effects._audio(out, info["acodec"]), *effects._encoder(out), "-r", str(info["fps"])]
    plan = Plan(f"burn {len(cues)} subtitles into {src.name}", overwrite=overwrite)
    plan.command = cmd

    def run():
        tmp = config.temp_beside(out)
        import tempfile
        with tempfile.TemporaryDirectory(prefix="burn.", dir=cache.root()) as d:   # QA round 3, finding 3
            lst = Path(d) / "cues.txt"
            lst.write_text(cue_list, encoding="utf-8")
            r = _ff.run([str(lst) if a == "@CUES@" else a for a in cmd] + [str(tmp)], capture_output=True, text=True)
        if r.returncode != 0:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(_ff.explain("FFmpeg could not burn the subtitles", r.stderr, tail=400))
        tmp.replace(out)

    plan.steps.append(Step(f"draw {len(cues)} cues ({size} px, outlined), encode once to {out.suffix}", [str(out)],
                           est_seconds=info["dur"] * 0.6, run=run))
    return plan


def title_box(words: str, frame: tuple[int, int], options) -> tuple[int, int, int, int] | None:
    """Where a title's ink falls in the frame, (x0, y0, x1, y1), or None for an empty card (0.1.4: the critic asked
    this by drawing the card again for every layer it checked; now each title is drawn once and remembered, per theme,
    since safe_area, position, font and more move the ink; audit, 0.1.4)."""
    key = tuple(sorted(dict(options).items(), key=lambda kv: kv[0]))
    try:
        hash(key)
    except TypeError:                                       # an option given as a list: drawn, not remembered
        return _title_box.__wrapped__(words, tuple(frame), key, None)
    return _title_box(words, tuple(frame), key, repr(get()))   # the whole theme: no field can be missed


@functools.lru_cache(maxsize=256)
def _title_box(words, frame, options, _theme):
    import numpy as np
    a = np.asarray(card(words, frame=frame, **dict(options)))[..., 3]
    ys, xs = np.nonzero(a > 32)
    return None if not len(xs) else (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
