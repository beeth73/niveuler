# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The last partly-done items of #9, #15, #17 and #18: turnovers, delivery to a spec, mixed speech, what masks are
for, faces without consent, and a vow that holds against a recipe."""
import csv
import json

import numpy as np
import pandas as pd
import pytest
from PIL import Image

import niveuler as nl
from niveuler import _turnover, delivery, masks, speech
from niveuler.timeline import Shot


def _picture(path, colour=(200, 40, 40), size=(320, 180)):
    Image.new("RGB", size, colour).save(path)
    return path


def test_pieces_take_handles_only_as_far_as_the_clip_has_them():
    tl = nl.Timeline(size=(320, 180))
    tl.shots = [Shot("a.mp4", start=0.2, seconds=2.0, id="a"), Shot("b.mp4", start=3.0, seconds=1.0, speed=2.0, id="b"),
                Shot("c.png", still=True, seconds=1.5, id="c")]
    rows = _turnover.pieces(tl.shots, [10.0, 5.2, None], 0.5)
    assert (rows[0]["source_in_s"], rows[0]["source_out_s"], rows[0]["handle_in_s"]) == (0.0, 2.7, 0.2)
    assert (rows[1]["source_in_s"], rows[1]["source_out_s"], rows[1]["handle_out_s"]) == (2.5, 5.2, 0.2)
    assert rows[2]["record_in_s"] == 3.0 and rows[2]["source_out_s"] == 0.0


def test_changes_between_two_turnovers():
    def row(i, shot, a=0.0, seconds=1.0):
        return {"id": i, "shot": shot, "source": f"{i}.mp4", "seconds": seconds, "source_in_s": a, "source_out_s": a + 1}
    found = {r["id"]: r["change"] for r in _turnover.changes([row("a", 1), row("b", 2), row("c", 3)],
                                                               [row("b", 1), row("a", 2), row("d", 3)])}
    assert found == {"c": "removed", "a": "moved", "b": "moved", "d": "added"}
    again = _turnover.changes([row("a", 1)], [row("a", 1, a=0.5)])
    assert [r["change"] for r in again] == ["retimed"]


def test_a_turnover_writes_the_pieces_and_the_list(tmp_path):
    tl = nl.Timeline(size=(640, 360)).add(nl.example("clip"), start=1.0, seconds=2.0)
    tl.add(_picture(tmp_path / "still.png"), seconds=1.0)
    nl.turnover(tl, "color", tmp_path / "color", handles=12).apply()
    rows = list(csv.DictReader((tmp_path / "color" / "turnover.csv").open()))
    assert [(tmp_path / "color" / r["file"]).is_file() for r in rows] == [True, True]
    assert (tmp_path / "color" / "cut.edl").is_file()
    assert nl.delivery.check(tmp_path / "color" / rows[0]["file"], {"max_seconds": 3.1, "min_seconds": 2.9}).ok
    nl.turnover(tl, "sound", tmp_path / "sound", previous=tmp_path / "color" / "turnover.csv").apply()
    assert (tmp_path / "sound" / "guide.mp4").is_file() and len(list((tmp_path / "sound").glob("*.wav"))) == 1
    assert (tmp_path / "sound" / "changes.csv").read_text().strip() == "id,shot,source,change"


def test_a_spec_is_checked_and_compared():
    with pytest.raises(ValueError, match="cannot ask for"):
        delivery.load_spec({"colour": "blue"})
    with pytest.raises(ValueError, match="must be a number"):
        delivery.load_spec({"width": "wide"})
    rows = delivery.compare({"width": 1920, "loudness_lufs": -20.0, "seconds": 61.0},
                            {"width": 1920, "loudness_lufs": -23, "max_seconds": 60})
    assert [r["ok"] for r in rows] == [True, False, False]


def test_delivery_to_a_spec_renders_and_checks(tmp_path):
    tl = nl.Timeline(size=(640, 360)).song(nl.example("song")).add(_picture(tmp_path / "p.png"), seconds=4)
    spec = {"width": 640, "height": 360, "fps": 24, "video_codec": "h264", "audio_codec": "aac", "loudness_lufs": -23}
    delivery.deliver(tl, tmp_path / "out", spec).apply()
    said = json.loads((tmp_path / "out" / "spec_check.json").read_text())
    assert said["ok"], said["summary"]


def test_mixed_speech_hears_each_piece_in_its_own_language(tmp_path, monkeypatch):
    sr = 16000
    t = np.arange(sr) / sr
    tone = 0.3 * np.sin(2 * np.pi * 220 * t)
    x = np.concatenate([tone, np.zeros(sr), tone, np.zeros(sr), tone]).astype(np.float32)
    monkeypatch.setenv("NIVEULER_CACHE", str(tmp_path / "cache"))
    monkeypatch.setattr(nl.audio, "read", lambda *a, **k: x[:, None])
    heard = iter(["mr", "en", "cy", "mr"])
    asked = []

    def fake(piece, *, language="auto", **k):
        asked.append(language)
        lang = next(heard)
        return type("T", (), {"language": lang, "segments": pd.DataFrame([{"start_s": 0.1, "end_s": 0.9,
                                                                        "text": lang}])})()

    monkeypatch.setattr(speech, "transcribe", fake)
    (tmp_path / "talk.wav").write_bytes(b"x")
    got = speech.transcribe_mixed(tmp_path / "talk.wav", languages=("mr", "en"))
    assert list(got.language) == ["mr", "en", "mr"] and asked == ["auto", "auto", "auto", "mr"]
    assert got.start_s.is_monotonic_increasing and got.start_s.iloc[1] > 1.8


def test_a_title_behind_the_subject_and_a_grade_apart():
    picture = Image.new("RGB", (4, 2), (100, 50, 0))
    mask = np.zeros((2, 4), np.float32)
    mask[:, :2] = 1
    words = Image.new("RGBA", (4, 2), (255, 255, 255, 255))
    got = np.asarray(masks.behind(picture, mask, words))
    assert got[0, 0].tolist() == [100, 50, 0] and got[0, 3].tolist() == [255, 255, 255]
    dark = np.asarray(masks.grade_apart(picture, mask, background={"brightness": 0}))
    assert dark[0, 0].tolist() == [100, 50, 0] and dark[0, 3].tolist() == [0, 0, 0]
    with pytest.raises(ValueError, match="brightness, contrast and saturation"):
        masks.grade_apart(picture, mask, subject={"hue": 1})


def test_a_cut_is_made_once(tmp_path, monkeypatch):
    monkeypatch.setenv("NIVEULER_CACHE", str(tmp_path / "cache"))
    path = _picture(tmp_path / "wall.png", (0, 255, 0))
    first = masks.cut_cached(path, background="#00ff00")
    monkeypatch.setattr(masks, "cut", lambda *a, **k: pytest.fail("cut again"))
    assert np.array_equal(first, masks.cut_cached(path, background="#00ff00"))


def test_a_face_nobody_agreed_to_is_noted(tmp_path):
    asha, other = _picture(tmp_path / "asha.png"), _picture(tmp_path / "other.png", (1, 2, 3))
    register = nl.consent.Register().record("Asha", True, sources=[asha])
    tl = nl.Timeline(size=(320, 180)).add(asha, seconds=1).add(other, seconds=1)
    notes = register.faces_without_consent(tl, has_face=lambda p: True)
    assert [n.data["file"] for n in notes] == ["other.png"]


def test_a_vow_holds_against_a_recipe(tmp_path):
    with nl.theme(recipe="noir"):
        tl = nl.Timeline(size=(320, 180)).add(_picture(tmp_path / "p.png"), seconds=1)
        check = nl.vow("no grade").check(tl)
    assert not check.kept
