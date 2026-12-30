# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""`niveuler doctor`, feature by feature (0.1.5, #6): what works on this machine, and what each missing one needs."""
import json

from niveuler import _ff, integrations


def _features():
    return {f["feature"]: f for f in integrations.available().features}


def test_a_machine_without_the_extras_says_what_each_feature_needs(monkeypatch):
    monkeypatch.setattr(integrations.shutil, "which", lambda name, *a, **k: None)     # no FFmpeg, no other program
    monkeypatch.setattr(integrations, "blender_path", lambda: None)
    monkeypatch.setattr(integrations, "_installed", lambda module: False)
    got = _features()
    for name, need in [("cuts, sound and export", "FFmpeg"), ("3D titles, stone and ink", "Blender 4.2"),
                       ("light effects", "Blender"), ("transcripts", "whisper.cpp"), ("camera RAW", "niveuler[raw]"),
                       (".sofa head responses", "niveuler[sofa]")]:
        assert got[name]["works"] is False and need in got[name]["needs"], name


def test_an_older_ffmpeg_loses_only_the_features_that_need_a_newer_one(monkeypatch):
    monkeypatch.setattr(integrations.shutil, "which", lambda name, *a, **k: f"/bin/{name}")
    monkeypatch.setattr(_ff, "version", lambda: (7, 0))
    monkeypatch.setattr(_ff, "scale_converts_colour", lambda: False)
    monkeypatch.setattr(_ff, "encoders", lambda: frozenset({"libx264", "aac"}))
    monkeypatch.setattr(_ff, "filters", lambda: frozenset())
    got = _features()
    assert got["cuts, sound and export"]["works"] is True
    assert got["HEIC photos"]["works"] is False and "7.1" in got["HEIC photos"]["needs"]
    assert got["HDR and wide-gamut clips"]["works"] is False and "FFmpeg 8" in got["HDR and wide-gamut clips"]["needs"]
    assert got["tiled HEIC, as phones write it"]["works"] is False
    assert got["MP3 output"]["works"] is False and "libmp3lame" in got["MP3 output"]["needs"]


def test_the_report_has_a_line_for_each_feature_in_words_and_in_json():
    box = integrations.available()
    text = str(box)
    assert "tools on this machine:" in text and "features on this machine:" in text
    for f in box.features:
        assert f["feature"] in text and (f["works"] or f["needs"]), f
    assert json.loads(json.dumps(box.to_dict()))["features"] == box.features
