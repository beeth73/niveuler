# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""0.1.3: sound made by models (D71), against a real HTTP server on this machine that speaks each wire format."""
import base64
import io
import json
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
import pytest

import niveuler as nl
from niveuler import _soundgen, models, sfx, sound

from .conftest import needs_ffmpeg

pytestmark = needs_ffmpeg


def click_wav(seconds=1.5, at=0.3, sr=48000) -> bytes:
    """Quiet noise with a sharp hit at `at` seconds, as WAV bytes."""
    rng = np.random.default_rng(1)
    x = rng.standard_normal(int(seconds * sr)) * 0.01
    a = int(at * sr)
    x[a:a + 2400] += np.exp(-np.arange(2400) / 300) * 0.8
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


class Fake(BaseHTTPRequestHandler):
    log: list = []
    jobs: dict = {}

    def log_message(self, *a):
        pass

    def _send(self, code, body=b"", ctype="audio/wav", headers=()):
        self.send_response(code)
        self.send_header("content-type", ctype)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("content-length", 0)))
        Fake.log.append(("POST", self.path, {k.lower(): v for k, v in self.headers.items()}, body))
        if self.path.startswith("/v1/sound-generation"):
            if self.headers.get("xi-api-key") != "k-test":
                return self._send(401, b"no key", "text/plain")
            return self._send(200, click_wav(), "audio/mpeg")
        if self.path == "/v2beta/audio/stable-audio-2/text-to-audio":
            return self._send(200, click_wav(), headers=[("seed", "1234")])
        if self.path == "/v2beta/audio/stable-audio/text-to-audio":
            Fake.jobs["job1"] = 2
            return self._send(202, b'{"id": "job1"}', "application/json")
        if self.path in ("/generate", "/foley"):
            req = json.loads(body)
            if self.path == "/foley":
                assert base64.b64decode(req["video"])[4:8] == b"ftyp"
            return self._send(200, click_wav(), headers=[("x-seed", "77")])
        self._send(404, b"?", "text/plain")

    def do_GET(self):
        Fake.log.append(("GET", self.path, dict(self.headers), b""))
        if self.path == "/v2beta/audio/results/job1":
            Fake.jobs["job1"] -= 1
            if Fake.jobs["job1"] > 0:
                return self._send(202, b'{"id": "job1", "status": "in-progress"}', "application/json")
            return self._send(200, click_wav(), headers=[("seed", "55")])
        self._send(404, b"?", "text/plain")


@pytest.fixture
def server(monkeypatch):
    Fake.log = []
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    monkeypatch.setenv("SFX_KEY", "k-test")
    monkeypatch.setattr(_soundgen, "POLL_S", 0.01)
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def test_local_server_makes_a_sound_placed_by_its_hit(server):
    models.add("local-sfx", server, model="stable-audio-open-1.0", api="sound",
               licence="Stability AI Community License")
    s = sfx.generate("a heavy door slams", seconds=1.5)
    assert not s.cached and s.note["seed"] == 77 and abs(s.attack_s - 0.3) < 0.02
    req = json.loads(Fake.log[-1][3])
    assert req == {"prompt": "a heavy door slams", "seconds": 1.5, "seed": None, "loop": False,
                   "model": "stable-audio-open-1.0"}                 # the words, and nothing else
    m = sound.Mix(4.0)
    ev = s.place(m, 2.0)
    assert abs(ev["at_s"] - 1.7) < 0.02                              # the hit lands on 2.0 s
    lines = sfx.credits(__import__("pandas").DataFrame(m.events))
    assert lines == ['made by stable-audio-open-1.0 (local-sfx, seed 77) from "a heavy door slams" '
                     '(Stability AI Community License)']
    n = len(Fake.log)
    again = sfx.generate("a heavy door slams", seconds=1.5)
    assert again.cached and len(Fake.log) == n                       # asked once, paid once
    sfx.generate("a heavy door slams", seconds=1.5, refresh=True)
    assert len(Fake.log) == n + 1


def test_elevenlabs_shape(server):
    models.add("el", server, model="eleven_text_to_sound_v2", api="elevenlabs", key_env="SFX_KEY")
    s = sfx.generate("rain on a tin roof", seconds=2, loop=True)
    method, path, headers, body = Fake.log[-1]
    assert path == "/v1/sound-generation?output_format=mp3_44100_128"
    assert json.loads(body) == {"text": "rain on a tin roof", "duration_seconds": 2.0, "loop": True,
                                "model_id": "eleven_text_to_sound_v2"}
    assert "ElevenLabs terms" in s.licence
    with pytest.raises(ValueError, match="no seed"):
        sfx.generate("rain", seconds=2, seed=3)
    with pytest.raises(ValueError, match="0.5 to 30"):
        sfx.generate("rain", seconds=45)


def test_stability_shapes_sync_and_job(server):
    models.add("sa", server, model="stable-audio-2.5", api="stability", key_env="SFX_KEY")
    s = sfx.generate("a thunderclap far away", seconds=4, seed=9, endpoint="sa")
    method, path, headers, body = Fake.log[-1]
    assert headers["authorization"] == "Bearer k-test" and headers["content-type"].startswith("multipart/form-data")
    assert b'name="prompt"\r\n\r\na thunderclap far away' in body and b'name="output_format"\r\n\r\nwav' in body
    assert s.note["seed"] == 1234
    models.add("sa3", server, model="stable-audio-3", api="stability-3", key_env="SFX_KEY")
    s3 = sfx.generate("a long ambience of a forest", seconds=200, endpoint="sa3")
    assert [p for _, p, *_ in Fake.log[-2:]] == ["/v2beta/audio/results/job1"] * 2
    assert s3.note["seed"] == 55


def test_foley_sends_the_shot_only_where_allowed(server, tmp_path):
    models.add("mm", server, model="mmaudio-large", api="sound", licence="CC BY-NC 4.0")
    with pytest.warns(UserWarning, match="non-commercial"):
        s = sfx.foley(nl.example("clip"), "footsteps on gravel", start=1, seconds=2)
    assert s.note["foley"] and Fake.log[-1][1] == "/foley"
    assert s.source.startswith('generated: Foley by mmaudio-large')
    models.add("far", "https://sfx.example.com", model="m", api="sound")
    with pytest.raises(models.MediaNotAllowed):
        sfx.foley(nl.example("clip"), endpoint="far")
    models.add("sa", server, model="stable-audio-2.5", api="stability")
    with pytest.raises(ValueError, match="text only"):
        sfx.foley(nl.example("clip"), endpoint="sa", seconds=2)


def test_endpoints_keep_text_and_sound_apart(server):
    models.add("chat", server, model="m")
    models.add("snd", server, model="m", api="sound")
    with pytest.raises(models.ModelError, match="text endpoint"):
        sfx.generate("x", endpoint="chat")
    with pytest.raises(models.ModelError, match="sound endpoint"):
        models.ask("hi", endpoint="snd")
    with pytest.raises(ValueError, match="api must be"):
        models.add("x", server, model="m", api="dalle")
    assert models._pick(None, sound=True).name == "snd"


def test_bad_replies_and_prompts_are_refused(server, monkeypatch):
    models.add("snd", server, model="m", api="sound")
    with pytest.raises(ValueError, match="say what the sound is"):
        sfx.generate("  ")

    def junk(*a, **k):
        return b"<html>not a sound at all, an error page from a proxy</html>" * 3, None
    monkeypatch.setattr(_soundgen, "_call", junk)
    with pytest.raises(models.ModelError, match="not a sound"):
        sfx.generate("a bell")
    assert not list((nl.cache.root() / "generated-sfx").glob("*.audio"))   # nothing half-kept


def test_job_ids_are_not_put_in_urls_unchecked(server, monkeypatch):
    models.add("sa3", server, model="stable-audio-3", api="stability-3")
    real = _soundgen._request

    def evil(ep, url, data, headers, method="POST"):
        if method == "POST":
            return 202, b'{"id": "../../admin?x=1"}', {}
        return real(ep, url, data, headers, method)
    monkeypatch.setattr(_soundgen, "_request", evil)
    with pytest.raises(models.ModelError, match="job id"):
        sfx.generate("x", seconds=5)


def test_a_playlist_is_never_kept_as_a_sound(server, monkeypatch):
    """Security review of 0.1.3: only plain sound files are kept, so a playlist that FFmpeg would follow to other
    local files is refused before it is written or probed."""
    models.add("snd", server, model="m", api="sound")

    def playlist(*a, **k):
        return b"#EXTM3U\n#EXTINF:1,\nfile:///etc/hosts\n" * 4, None
    monkeypatch.setattr(_soundgen, "_call", playlist)
    with pytest.raises(models.ModelError, match="not a sound file"):
        sfx.generate("a bell")
    assert not list((nl.cache.root() / "generated-sfx").glob("*"))
