# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""An HDR or wide-gamut clip on an FFmpeg that cannot convert primaries is refused when planning (0.1.5).

Before, FFmpeg older than 8 converted the matrix only and niveuler still tagged the frames Rec.709, so an HDR clip
came out labelled SDR with HDR pixels: washed out, and the label a lie (third-party audit, 30 Dec 2026). Text that
cannot be shaped is refused rather than drawn wrongly; colour now follows the same rule."""
import subprocess

import pytest

import niveuler as nl

from .conftest import needs_ffmpeg


def _tagged(path, primaries, transfer, matrix):
    """A one-second clip carrying colour tags, made without libx265 (FFV1 in Matroska keeps the tags)."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=25:duration=1",
                    "-vf", f"setparams=color_primaries={primaries}:color_trc={transfer}:colorspace={matrix}",
                    "-c:v", "ffv1", "-color_primaries", primaries, "-color_trc", transfer, "-colorspace", matrix,
                    str(path)], check=True)
    return path


@needs_ffmpeg
@pytest.mark.parametrize("prim,trc,matrix,said", [("bt2020", "arib-std-b67", "bt2020nc", "HDR (HLG)"),
                                                  ("bt2020", "smpte2084", "bt2020nc", "HDR (PQ)"),
                                                  ("bt2020", "bt709", "bt2020nc", "wide gamut (bt2020)")])
def test_hdr_or_wide_gamut_is_refused_where_ffmpeg_cannot_convert(tmp_path, monkeypatch, prim, trc, matrix, said):
    from niveuler import _ff, _probe
    clip = _tagged(tmp_path / "hdr.mkv", prim, trc, matrix)
    assert _probe.av_fields(clip)["color"] == said
    monkeypatch.setattr(_ff, "scale_converts_colour", lambda: False)
    tl = nl.Timeline(size=(160, 90), fps=25).add(str(clip), seconds=1.0)
    with pytest.raises(nl.grade.CannotConvertColour) as e:
        tl.plan(tmp_path / "cut.mp4")
    msg = str(e.value)
    assert "hdr.mkv" in msg and said in msg and "FFmpeg 8" in msg and "doctor" in msg
    assert not (tmp_path / "cut.mp4").exists()


@needs_ffmpeg
def test_the_same_clip_plans_where_ffmpeg_can_convert(tmp_path, monkeypatch):
    from niveuler import _ff
    clip = _tagged(tmp_path / "hdr.mkv", "bt2020", "arib-std-b67", "bt2020nc")
    monkeypatch.setattr(_ff, "scale_converts_colour", lambda: True)
    nl.Timeline(size=(160, 90), fps=25).add(str(clip), seconds=1.0).plan(tmp_path / "cut.mp4")   # no refusal


@needs_ffmpeg
def test_a_shot_with_its_own_lut_is_not_refused(tmp_path, monkeypatch):
    """A camera LUT is the person's own conversion to Rec.709: niveuler does not second-guess it."""
    from niveuler import _ff
    clip = _tagged(tmp_path / "log.mkv", "bt2020", "arib-std-b67", "bt2020nc")
    cube = tmp_path / "id.cube"
    cube.write_text("LUT_3D_SIZE 2\n" + "".join(f"{r} {g} {b}\n" for b in (0, 1) for g in (0, 1) for r in (0, 1)))
    monkeypatch.setattr(_ff, "scale_converts_colour", lambda: False)
    nl.Timeline(size=(160, 90), fps=25).add(str(clip), seconds=1.0, lut=str(cube)).plan(tmp_path / "cut.mp4")


def test_a_slow_answer_from_ffmpeg_does_not_switch_the_colour_path(monkeypatch):
    # a busy machine timed the probe out once and then used the matrix-only path for the whole run: the same cut
    # came out a shade different from another run (0.1.5.1)
    import subprocess

    from niveuler import _ff
    real, calls = subprocess.run, []
    def slow_once(cmd, **kw):
        calls.append(cmd)
        if len(calls) == 1:
            raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))
        return subprocess.CompletedProcess(cmd, 0, "Filter scale\\n  out_primaries  ...\\n  out_transfer  ...\\n", "")
    monkeypatch.setattr(_ff.subprocess, "run", slow_once)
    _ff.scale_converts_colour.cache_clear()
    try:
        assert _ff.scale_converts_colour() is True and len(calls) == 2
    finally:
        _ff.scale_converts_colour.cache_clear()
    monkeypatch.setattr(_ff.subprocess, "run", real)
