# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import json
import shutil
import subprocess

import pytest

from niveuler import integrations, speech


def test_toolbox_lists_every_known_tool_and_reads_both_ways():
    tb = integrations.available()
    names = [t.name for t in tb.tools]
    assert names == ["shaping", "faces", "ffmpeg", "whisper", "blender", "resolve", "yt-dlp"]
    json.dumps(tb.to_dict())
    assert "tools on this machine" in str(tb)
    assert tb.table.shape[0] == 7


def test_downloaders_are_off_until_enabled(monkeypatch):
    monkeypatch.delenv("NIVEULER_ENABLE", raising=False)
    yt = integrations.available()["yt-dlp"]
    assert yt.network is True and yt.enabled is False
    monkeypatch.setenv("NIVEULER_ENABLE", "yt-dlp")
    assert integrations.available()["yt-dlp"].enabled is True


def test_missing_whisper_model_is_explained(monkeypatch, tmp_path):
    monkeypatch.setenv("NIVEULER_WHISPER_MODEL", str(tmp_path / "none.bin"))
    tb = integrations.available()
    assert not tb.usable("whisper")
    f = tmp_path / "a.wav"
    f.write_bytes(b"RIFF")
    if integrations.whisper_cli():
        with pytest.raises(RuntimeError, match="no whisper.cpp model"):
            speech.transcribe(f)


def test_parse_whisper_json():
    data = {"result": {"language": "en"},
            "transcription": [{"offsets": {"from": 0, "to": 1500}, "text": " Hello there."},
                              {"offsets": {"from": 1500, "to": 1600}, "text": "  "},
                              {"offsets": {"from": 1600, "to": 3000}, "text": " General Kenobi."}]}
    segs, lang = speech.parse_whisper_json(data)
    assert lang == "en" and list(segs.start_s) == [0.0, 1.6] and segs.end_s.iloc[-1] == 3.0


needs_whisper = pytest.mark.skipif(
    not (integrations.whisper_cli() and integrations.whisper_model() and shutil.which("say") and shutil.which("ffmpeg")),
    reason="needs whisper.cpp with a model, macOS `say` and ffmpeg")


@pytest.fixture
def spoken(tmp_path):
    aiff = tmp_path / "speech.aiff"
    subprocess.run(["say", "-o", str(aiff), "The quick brown fox jumps over the lazy dog."], check=True)
    return aiff


@needs_whisper
def test_transcribe_locally_then_from_cache(spoken, monkeypatch):
    t = speech.transcribe(spoken, language="en")
    assert "fox" in t.text.lower() and t.language == "en" and not t.cached
    assert t.segments.end_s.max() > 1.0
    json.dumps(t.to_dict())
    again = speech.transcribe(spoken, language="en")
    assert again.cached and again.text == t.text


@needs_whisper
def test_word_timestamps(spoken):
    t = speech.transcribe(spoken, language="en", words=True)
    assert len(t.segments) >= 7  # about one row per word
    assert (t.segments.end_s >= t.segments.start_s).all()
    assert t.segments.start_s.is_monotonic_increasing


def test_file_without_audio_is_explained(tmp_path):
    if not (integrations.whisper_cli() and integrations.whisper_model() and shutil.which("ffmpeg")):
        pytest.skip("needs whisper and ffmpeg")
    from .conftest import ffmpeg
    v = tmp_path / "silent.mp4"
    ffmpeg("-f", "lavfi", "-i", "color=c=red:size=64x64:rate=10:duration=1", "-c:v", "libx264",
           "-pix_fmt", "yuv420p", str(v))
    with pytest.raises(RuntimeError, match="could not read audio"):
        speech.transcribe(v)
