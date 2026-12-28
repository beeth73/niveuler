# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""0.1.3: your own fonts (files, folders, web fonts, variable fonts) and Google Fonts (D68).

Every font here is built on the fly with fontTools, and Google is a fake server, so the tests need no
installed font and no network."""
import json
import re
import warnings
from pathlib import Path

import pytest
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

import niveuler as nl
from niveuler import fonts, text

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"


def _box(width: int):
    pen = TTGlyphPen(None)
    pen.moveTo((50, 0)); pen.lineTo((50, 700)); pen.lineTo((50 + width, 700)); pen.lineTo((50 + width, 0))
    pen.closePath()
    return pen.glyph()


def _builder(family: str, style: str, stroke: int):
    names = [".notdef", "space"] + [f"g{ord(c)}" for c in LETTERS]
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(names)
    fb.setupCharacterMap({32: "space", **{ord(c): f"g{ord(c)}" for c in LETTERS}})
    glyphs = {n: _box(stroke) for n in names}
    glyphs["space"] = TTGlyphPen(None).glyph()
    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics(dict.fromkeys(names, (600, 50)))
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": family, "styleName": style})
    fb.setupOS2(sTypoAscender=800, sTypoDescender=-200, usWinAscent=800, usWinDescent=200)
    fb.setupPost()
    return fb


def make_font(path: Path, family="Test Brand", style="Regular", stroke=80, flavor=None) -> Path:
    fb = _builder(family, style, stroke)
    if flavor:
        fb.font.flavor = flavor
    fb.save(str(path))
    return path


def make_variable(path: Path, family="Test Flex") -> Path:
    """A variable font with a weight axis from 100 to 900 (strokes 20 to 300 units wide)."""
    from fontTools import varLib
    from fontTools.designspaceLib import AxisDescriptor, DesignSpaceDocument, SourceDescriptor
    ds = DesignSpaceDocument()
    ax = AxisDescriptor()
    ax.tag, ax.name, ax.minimum, ax.default, ax.maximum = "wght", "Weight", 100, 100, 900
    ds.addAxis(ax)
    for w, stroke in ((100, 20), (900, 300)):
        src = SourceDescriptor()
        src.font = _builder(family, "Thin" if w == 100 else "Black", stroke).font
        src.location = {"Weight": w}
        ds.addSource(src)
    vf, _, _ = varLib.build(ds)
    vf.save(str(path))
    return path


@pytest.fixture(autouse=True)
def _fresh(monkeypatch, tmp_path):
    """No fonts from this machine and none added by another test: only what each test builds."""
    monkeypatch.setattr(fonts, "_dirs", lambda: [])
    monkeypatch.setattr(fonts, "_ADDED", [])
    monkeypatch.delenv("NIVEULER_FONTS", raising=False)
    fonts._FACES = None
    yield
    fonts._FACES = None


def test_add_a_file_and_use_it_by_name(tmp_path):
    f = make_font(tmp_path / "brand.ttf")
    assert fonts.add(f) == ["Test Brand"]
    face = fonts._face_from("Test Brand")
    assert face.family == "Test Brand" and Path(face.path) == f.resolve()
    img = text.render("Hello", size=40, font="Test Brand")     # drawn with it, not a fallback
    assert img.getbbox() is not None
    table = fonts.available().table
    assert set(table.source) == {"yours"}


def test_add_a_folder_finds_every_font_and_new_ones(tmp_path):
    d = tmp_path / "type"
    (d / "sub").mkdir(parents=True)
    make_font(d / "a.ttf", "Alpha Sans")
    make_font(d / "sub" / "b.otf.ttf", "Beta Serif")
    assert sorted(fonts.add(d)) == ["Alpha Sans", "Beta Serif"]
    make_font(d / "c.ttf", "Gamma Mono")
    fams = {f.family for f in fonts.faces(refresh=True)}
    assert {"Alpha Sans", "Beta Serif", "Gamma Mono"} <= fams


def test_woff_is_converted_and_drawn(tmp_path):
    w = make_font(tmp_path / "web.woff", "Web Face", flavor="woff")
    assert fonts.add(w) == ["Web Face"]
    face = fonts._face_from("Web Face")
    assert face.path.endswith(".ttf") and fonts._own() in Path(face.path).parents   # a plain copy in the cache
    assert text.render("Web", size=32, font="Web Face").getbbox() is not None
    assert w.read_bytes()[:4] == b"wOFF"                                            # the original is untouched


def test_woff2_without_brotli_says_what_to_install(tmp_path, monkeypatch):
    w = tmp_path / "web.woff2"
    try:
        make_font(w, "Web Two", flavor="woff2")
    except ImportError:
        pytest.skip("brotli is not installed, so a WOFF2 test font cannot be built")
    import builtins
    real = builtins.__import__

    def no_brotli(name, *a, **k):
        if name.startswith("brotli"):
            raise ImportError("No module named 'brotli'")
        return real(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", no_brotli)
    with pytest.raises(fonts.FontError, match="pip install brotli"):
        fonts.add(w)


def test_variable_font_gives_a_real_bold(tmp_path):
    v = make_variable(tmp_path / "Flex[wght].ttf")
    assert fonts.add(v) == ["Test Flex"]
    styles = {f.style for f in fonts.faces() if f.family == "Test Flex"}
    assert styles == {"Regular", "Bold"}
    reg, bold = fonts._face_from("Test Flex"), fonts._face_from("Test Flex", bold=True)
    assert reg.style == "Regular" and bold.style == "Bold"
    from fontTools.ttLib import TTFont
    assert "fvar" not in TTFont(bold.path) and TTFont(bold.path)["OS/2"].usWeightClass == 700
    # the bold is drawn heavier: more ink in the same word
    import numpy as np
    ink = [np.asarray(text.render("HHHH", size=60, font="Test Flex", bold=b).convert("L")).astype(float).sum()
           for b in (False, True)]
    assert ink[1] > ink[0] * 1.5
    # a variable file passed straight from Python works too
    assert fonts._face_from(str(v), bold=True).style == "Bold"


def test_installed_variable_font_gets_a_bold_on_demand(tmp_path, monkeypatch):
    """A variable font the system has (not added) drew bold titles in its Regular before 0.1.3."""
    d = tmp_path / "system"
    d.mkdir()
    make_variable(d / "Flex[wght].ttf")
    monkeypatch.setattr(fonts, "_dirs", lambda: [d])
    fonts._FACES = None
    bold = fonts._face_from("Test Flex", bold=True)
    assert bold.style == "Bold" and bold.family == "Test Flex" and fonts._own() in Path(bold.path).parents
    assert fonts._face_from("Test Flex").path == str(d / "Flex[wght].ttf")   # regular titles use the file as it is


def test_keep_remembers_across_sessions_and_forget_undoes(tmp_path):
    f = make_font(tmp_path / "kept.ttf", "Kept Face")
    fonts.add(f, keep=True)
    fonts._ADDED.clear()                                   # a new Python session
    assert "Kept Face" in {x.family for x in fonts.faces(refresh=True)}
    assert fonts.forget(f) is True
    assert "Kept Face" not in {x.family for x in fonts.faces(refresh=True)}
    assert fonts.forget(f) is False


def test_bad_inputs_are_refused_with_the_reason(tmp_path):
    with pytest.raises(FileNotFoundError):
        fonts.add(tmp_path / "nope.ttf")
    (tmp_path / "notes.txt").write_text("hi")
    with pytest.raises(fonts.FontError, match="not a font file"):
        fonts.add(tmp_path / "notes.txt")
    (tmp_path / "empty").mkdir()
    with pytest.raises(fonts.FontError, match="no font files"):
        fonts.add(tmp_path / "empty")
    (tmp_path / "broken.ttf").write_bytes(b"\0" * 400)
    with pytest.raises(fonts.FontError):
        fonts.add(tmp_path / "broken.ttf")


def test_unknown_name_points_at_add_and_google():
    with pytest.raises(ValueError, match=r"fonts\.google\('Nope Sans'\)"):
        fonts._face_from("Nope Sans")


def test_saved_timeline_names_an_added_font(tmp_path):
    fonts.add(make_font(tmp_path / "brand.ttf"))
    tl = nl.Timeline()
    tl.title("Our year", font="Test Brand", seconds=1)
    assert tl.titles[-1].options["font"] == "Test Brand"
    with pytest.raises(ValueError, match="family name"):     # a saved title still may not name a file
        nl.Timeline().title("x", font=str(tmp_path / "brand.ttf"), seconds=1)


# ---- Google Fonts, against a fake server -----------------------------------------------------------------

class FakeGoogle:
    """fonts.googleapis.com, fonts.gstatic.com and the licence repo, from local bytes."""

    def __init__(self, tmp_path, family="Play Test", weights=(400, 700), italic=(), licence="ofl",
                 host="fonts.gstatic.com"):
        self.family, self.weights, self.italic, self.licence, self.host = family, weights, italic, licence, host
        self.calls: list[str] = []
        self.files = {}
        for w in weights:
            self.files[(0, w)] = make_font(tmp_path / f"g{w}.ttf", family, "Bold" if w >= 700 else "Regular",
                                           80 if w < 700 else 200).read_bytes()
        for w in italic:
            self.files[(1, w)] = make_font(tmp_path / f"g{w}i.ttf", family, "Italic", 80).read_bytes()

    def css(self, i, w):
        style = "italic" if i else "normal"
        return (f"@font-face {{\n  font-family: '{self.family}';\n  font-style: {style};\n  font-weight: {w};\n"
                f"  src: url(https://{self.host}/s/x/v1/{i}{w}.ttf) format('truetype');\n}}\n")

    def __call__(self, url, limit):
        self.calls.append(url)
        slug = self.family.lower().replace(" ", "")
        m = re.match(r"https://fonts\.googleapis\.com/css2\?family=([^:&]+)(?::ital,wght@(\d),(\d+))?$", url)
        if m:
            if m.group(1).replace("+", " ") != self.family:
                raise fonts._NotFound(url)
            if m.group(2) is None:
                return self.css(0, self.weights[0]).encode()
            i, w = int(m.group(2)), int(m.group(3))
            if (i, w) not in self.files:
                raise fonts._NotFound(url)
            return self.css(i, w).encode()
        m = re.match(r"https://fonts\.gstatic\.com/s/x/v1/(\d)(\d+)\.ttf$", url)
        if m:
            return self.files[(int(m.group(1)), int(m.group(2)))]
        if url.startswith(fonts.LICENCE_HOST) and f"/{self.licence}/{slug}/" in url:
            return b"Copyright 2026 The Play Test Authors\nSIL OPEN FONT LICENSE Version 1.1\n"
        raise fonts._NotFound(url)


def test_google_fetches_once_with_licence_then_offline(tmp_path, monkeypatch):
    fake = FakeGoogle(tmp_path)
    monkeypatch.setattr(fonts, "_get", fake)
    assert fonts.google("Play Test") == "Play Test"
    folder = fonts._own() / "google" / "playtest"
    note = json.loads((folder / "source.json").read_text())
    assert note["weights"] == [400, 700] and note["licence"] == "SIL Open Font License 1.1"
    assert "OPEN FONT LICENSE" in (folder / "LICENCE.txt").read_text()
    assert note["source"] == "https://fonts.google.com/specimen/Play%20Test"
    assert {f.style for f in fonts.faces() if f.family == "Play Test"} == {"Regular", "Bold"}
    assert fonts._face_from("Play Test", bold=True).style == "Bold"
    assert set(fonts.available().table.source) == {"google"}
    n = len(fake.calls)
    fonts._FACES = None
    assert fonts.google("Play Test") == "Play Test" and len(fake.calls) == n     # second call: no network
    assert all(u.startswith(("https://fonts.googleapis.com/", "https://fonts.gstatic.com/", fonts.LICENCE_HOST))
               for u in fake.calls)


def test_google_italic_and_missing_weights(tmp_path, monkeypatch):
    fake = FakeGoogle(tmp_path, weights=(400,), italic=(400,))
    monkeypatch.setattr(fonts, "_get", fake)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        fonts.google("Play Test", italic=True)
    assert any("700" in str(x.message) for x in w)                 # said, not silently dropped
    styles = {f.style for f in fonts.faces() if f.family == "Play Test"}
    assert styles == {"Regular", "Italic"}


def test_google_refuses_unknown_and_odd_names(tmp_path, monkeypatch):
    fake = FakeGoogle(tmp_path)
    monkeypatch.setattr(fonts, "_get", fake)
    with pytest.raises(fonts.FontError, match="no family named"):
        fonts.google("Nonesuch Grotesk")
    for bad in ("../etc", "Inter:wght@900", "Inter&x=1", "", "a" * 80, None):
        with pytest.raises(fonts.FontError):
            fonts.google(bad)
    with pytest.raises(fonts.FontError, match="between 100 and 1000"):
        fonts.google("Play Test", weights=(50,))
    assert not any("Nonesuch" not in u and ".." in u for u in fake.calls)


def test_google_refuses_files_from_another_host(tmp_path, monkeypatch):
    fake = FakeGoogle(tmp_path, host="evil.example.com")
    monkeypatch.setattr(fonts, "_get", fake)
    with pytest.raises(fonts.FontError, match="not on fonts.gstatic.com"):
        fonts.google("Play Test")
    assert not any("evil" in u for u in fake.calls)


def test_google_without_licence_still_records_the_source(tmp_path, monkeypatch):
    fake = FakeGoogle(tmp_path, licence="none")
    monkeypatch.setattr(fonts, "_get", fake)
    fonts.google("Play Test")
    note = json.loads((fonts._own() / "google" / "playtest" / "source.json").read_text())
    assert note["licence"] is None and note["source"].startswith("https://fonts.google.com/specimen/")


def test_get_only_uses_https():
    from niveuler import _net
    with pytest.raises(_net.UnsafeRequest):
        fonts._get("http://fonts.googleapis.com/css2?family=Inter", 1000)


def test_cli_fonts(tmp_path, monkeypatch, capsys):
    from niveuler.__main__ import main
    f = make_font(tmp_path / "cli.ttf", "Cli Face")
    assert main(["fonts", "add", str(f)]) == 0
    assert "Cli Face" in capsys.readouterr().out
    fonts._ADDED.clear()
    assert "Cli Face" in {x.family for x in fonts.faces(refresh=True)}      # the CLI keeps what it adds
    monkeypatch.setattr(fonts, "_get", FakeGoogle(tmp_path))
    assert main(["fonts", "google", "Play Test"]) == 0
    assert "Play Test" in capsys.readouterr().out
    assert main(["fonts"]) == 0
    out = capsys.readouterr().out
    assert "Cli Face" in out and "Play Test" in out
    assert main(["fonts", "google"]) == 2
