# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

from pathlib import Path

import pytest

import niveuler as nl
from niveuler.plan import Plan, PlanRefused, Step, protected

from .conftest import needs_ffmpeg


def writer(path, data=b"x"):
    return lambda: path.write_bytes(data)


def test_nothing_happens_until_apply(tmp_path):
    out = tmp_path / "out" / "a.bin"
    p = Plan("write a file", [Step("write a.bin", [str(out)], est_bytes=1, run=writer(out))])
    assert "nothing written yet" in str(p) and "ready" in str(p)
    assert not out.exists()
    p.apply()
    assert out.read_bytes() == b"x" and p.applied and "(done)" in str(p)
    with pytest.raises(RuntimeError, match="already been applied"):
        p.apply()


def test_refuses_to_write_into_a_scanned_folder(media):
    nl.scan(media, probe=False)
    target = media / "trip" / "graded.png"
    p = Plan("save", [Step("save", [str(target)], run=writer(target))])
    assert any("holds originals" in x for x in p.problems())
    with pytest.raises(PlanRefused) as e:
        p.apply()
    assert not target.exists()
    assert "holds originals" in str(e.value)


def test_protection_survives_a_new_process(media):
    nl.scan(media, probe=False)
    import niveuler.plan as plan_mod
    plan_mod._PROTECTED.clear()  # as if this were a fresh session
    assert media.resolve() in protected()  # read back from the catalog cache


def test_refuses_to_overwrite_unless_asked(tmp_path):
    out = tmp_path / "a.bin"
    out.write_bytes(b"old")
    p = Plan("rewrite", [Step("write", [str(out)], run=writer(out, b"new"))])
    with pytest.raises(PlanRefused, match="already exists"):
        p.apply()
    assert out.read_bytes() == b"old"
    Plan("rewrite", [Step("write", [str(out)], run=writer(out, b"new"))], overwrite=True).apply()
    assert out.read_bytes() == b"new"


def test_refuses_when_the_disk_is_too_small(tmp_path):
    out = tmp_path / "huge.bin"
    p = Plan("render", [Step("render", [str(out)], est_bytes=10**18, run=writer(out))])
    assert any("GB is free" in x for x in p.problems())
    with pytest.raises(PlanRefused):
        p.apply()


def test_a_step_that_does_not_produce_its_output_is_reported(tmp_path):
    out = tmp_path / "never.bin"
    with pytest.raises(RuntimeError, match="did not produce"):
        Plan("broken", [Step("nothing", [str(out)], run=lambda: None)]).apply()


def test_plan_to_dict_is_json(tmp_path):
    import json
    out = tmp_path / "a.bin"
    d = Plan("write", [Step("write", [str(out)], est_bytes=5, run=writer(out))]).to_dict()
    json.dumps(d)
    assert d["kind"] == "plan" and d["problems"] == [] and d["steps"][0]["est_bytes"] == 5


def test_protection_survives_a_cleared_cache_and_can_be_released(tmp_path, monkeypatch):
    import shutil

    from niveuler import plan as P
    originals = tmp_path / "originals"
    originals.mkdir()
    P.protect(originals)
    P._PROTECTED.clear()                                         # a new session
    shutil.rmtree(Path(__import__("os").environ["NIVEULER_CACHE"]), ignore_errors=True)   # cache wiped
    assert originals.resolve() in P.protected()
    P.unprotect(originals)
    assert originals.resolve() not in P.protected()
    P.protect(originals)
    assert originals.resolve() in P.protected()


def test_a_decompression_bomb_is_refused(tmp_path, monkeypatch):
    from PIL import Image

    from niveuler import _decode
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 1000)
    Image.new("RGB", (100, 100)).save(tmp_path / "big.png")      # 10,000 px, twice the limit is an error
    with pytest.raises(Exception, match="(?i)bomb|pixels"):
        _decode.image(tmp_path / "big.png")


def _png_header(path, w, h):
    """A PNG that declares w x h pixels and holds none: enough for the size check, no memory used."""
    import struct
    import zlib
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IEND", b""))
    return path


# pytest replaces warning filters inside tests, so niveuler's own filter (D57) cannot act here; a subprocess
# test in test_review3.py shows real programs open such pictures without the warning
@pytest.mark.filterwarnings("ignore::PIL.Image.DecompressionBombWarning")
def test_the_pixel_limit_is_the_stated_400_megapixels(tmp_path):
    """Review finding 5: Pillow only refuses above twice its setting, so 401 to 800 MP used to get through."""
    from PIL import Image

    from niveuler import _decode
    assert _decode.MAX_PIXELS == 400_000_000
    with pytest.raises(Image.DecompressionBombError):
        _decode.image_with(_png_header(tmp_path / "big.png", 25_000, 20_000))      # 500 MP
    with pytest.raises(Image.DecompressionBombError):
        Image.open(_png_header(tmp_path / "big2.png", 28_000, 28_000))              # 784 MP, any Image.open
    Image.open(_png_header(tmp_path / "ok.png", 20_000, 19_000)).close()            # 380 MP opens


def test_saves_and_exports_respect_protected_folders(tmp_path):
    """Review finding 6: Timeline.save, to_otio and Manifest.save used to write anywhere, even over originals."""
    import niveuler as nl
    from niveuler.plan import PlanRefused
    src = tmp_path / "originals"
    src.mkdir()
    orig = src / "orig.jpg"
    orig.write_bytes((nl.example("photo")).read_bytes())
    nl.scan(src)                                        # protects the folder
    tl = nl.Timeline(size=(320, 180)).add(orig, seconds=1)
    before = orig.read_bytes()
    for write in (lambda: tl.save(orig), lambda: tl.save(src / "cut.json"), lambda: tl.to_otio(src / "cut.otio"),
                  lambda: nl.Manifest("m").save(src / "m.json")):
        with pytest.raises(PlanRefused):
            write()
    assert orig.read_bytes() == before and sorted(p.name for p in src.iterdir()) == ["orig.jpg"]
    out = tmp_path / "out"
    out.mkdir()
    (out / "notes.txt").write_text("mine")
    with pytest.raises(PlanRefused):
        tl.save(out / "notes.txt")                      # not a timeline: kept unless overwrite=True
    tl.save(out / "cut.json")
    tl.save(out / "cut.json")                           # its own earlier save may be replaced
    tl.to_otio(out / "cut.otio")
    tl.to_otio(out / "cut.otio")
    assert (out / "notes.txt").read_text() == "mine"


@needs_ffmpeg
def test_dry_run_writes_nothing_even_with_otio(tmp_path):
    import subprocess
    import sys

    import niveuler as nl
    out = tmp_path / "cut.mp4"
    r = subprocess.run([sys.executable, "-m", "niveuler", "cut", str(nl.example("folder")), "--song",
                        str(nl.example("song")), "--dry-run", "--otio", "-o", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert not list(tmp_path.iterdir()), list(tmp_path.iterdir())
