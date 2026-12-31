# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Sound made by models, for nl.sfx.generate and nl.sfx.foley (0.1.3, decision D71). EXPERIMENTAL, as nl.models is.

Four wire formats, set by the endpoint's `api` (nl.models.add):

- "elevenlabs": POST {base}/v1/sound-generation, JSON {text, duration_seconds (0.5 to 30), loop, prompt_influence,
  model_id}, header xi-api-key; the reply is the audio (MP3 here, which every ElevenLabs plan may ask for).
- "stability": POST {base}/v2beta/audio/stable-audio-2/text-to-audio, a multipart form {prompt, model, duration (1 to
  190), seed, output_format=wav}, header Authorization: Bearer; the reply is the audio. Models stable-audio-2.5, -2.
- "stability-3": POST {base}/v2beta/audio/stable-audio/text-to-audio (duration up to 380), which answers 202 and an
  id; GET {base}/v2beta/audio/results/{id} until it answers 200 with the audio.
- "sound", for a server on this machine (Stable Audio Open, MMAudio, ThinkSound ...): POST {base}/generate with JSON
  {"prompt", "seconds", "seed", "loop", "model"}, and POST {base}/foley with the same and "video" (a base64 MP4 of
  the shot, no sound, at most 640 px wide). Either answers with the audio in any format FFmpeg reads (WAV, FLAC,
  MP3, Ogg). A seed the server chose may come back in an `x-seed` header.

Every made sound is cached under the cache's generated-sfx/ folder by what was asked (endpoint, model, prompt,
seconds, seed, loop, video), with a note beside it of where it came from and its licence, so a notebook run twice
does not pay twice. refresh=True asks again.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import time
import urllib.error
import urllib.request
import uuid
import warnings
from pathlib import Path

from . import _net, cache, config

MAX_AUDIO = 256 * 1024 * 1024
NC = re.compile(r"non[- ]?commercial|\bNC\b|CC[- ]BY[- ]NC|research only|research use", re.IGNORECASE)
DEFAULT_LICENCE = {
    "elevenlabs": "ElevenLabs terms of service, as your plan sets them (free plans need attribution; check yours)",
    "stability": "Stability AI terms of service: commercial use where the output infringes no one's copyright",
    "stability-3": "Stability AI terms of service: commercial use where the output infringes no one's copyright",
}
LIMITS = {"elevenlabs": (0.5, 30.0), "stability": (1.0, 190.0), "stability-3": (1.0, 380.0), "sound": (0.1, 600.0)}


def licence_of(ep) -> str:
    """The licence recorded for an endpoint's sounds: the one given to nl.models.add, else the service's terms."""
    return ep.licence or DEFAULT_LICENCE.get(ep.api) or "NO LICENCE RECORDED (set licence= in nl.models.add)"


def _request(ep, url: str, data: bytes | None, headers: dict, method: str = "POST") -> tuple[int, bytes, dict]:
    from . import models
    models._warn_if_untested(ep)
    req = urllib.request.Request(url, data=data, method=method, headers=headers)  # noqa: S310 - _net.open checks it
    try:
        with _net.open(req, ep.timeout, sends_secret=True) as r:
            return r.status, _net.read(r, MAX_AUDIO), {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        from .models import ModelError
        detail = e.read(2000).decode(errors="replace")[:400]
        raise ModelError(f"{ep.name} answered {e.code}: {detail}. Check the key and the request") from e
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        from .models import ModelError
        raise ModelError(f"could not reach {ep.name} at {ep.base_url}: {e}. Check the address and the network") from e
    except _net.ReplyTooLarge as e:                       # as models._post does (simplify review)
        from .models import ModelError
        raise ModelError(f"{ep.name}: {e}. Try again, or check the endpoint") from e


def _multipart(fields: dict) -> tuple[bytes, str]:
    b = uuid.uuid4().hex
    out = b"".join(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
                   for k, v in fields.items() if v is not None)
    return out + f"--{b}--\r\n".encode(), f"multipart/form-data; boundary={b}"


def _call(ep, prompt: str, seconds: float, seed: int | None, loop: bool, video: bytes | None) -> tuple[bytes, int | None]:
    from .models import ModelError, _key
    key = _key(ep)
    if ep.api == "elevenlabs":
        if seed is not None:
            raise ValueError("ElevenLabs takes no seed; leave seed=None (each call is a new sound, cached by prompt)")
        body = {"text": prompt, "duration_seconds": seconds, "loop": loop, "model_id": ep.model}
        h = {"content-type": "application/json", "accept": "audio/*"} | ({"xi-api-key": key} if key else {})
        _, audio, _ = _request(ep, f"{ep.base_url}/v1/sound-generation?output_format=mp3_44100_128",
                               json.dumps(body).encode(), h)
        return audio, None
    if ep.api in ("stability", "stability-3"):
        if loop:
            raise ValueError("Stable Audio has no loop setting; leave loop=False")
        path = "stable-audio-2" if ep.api == "stability" else "stable-audio"
        data, ctype = _multipart({"prompt": prompt, "model": ep.model, "duration": f"{seconds:g}",
                                  "seed": None if seed is None else str(seed), "output_format": "wav"})
        h = {"content-type": ctype, "accept": "audio/*"} | ({"authorization": f"Bearer {key}"} if key else {})
        status, audio, head = _request(ep, f"{ep.base_url}/v2beta/audio/{path}/text-to-audio", data, h)
        if status == 202:                                    # Stable Audio 3.0: a job, fetched when it is done
            try:
                job = json.loads(audio)["id"]
            except (ValueError, KeyError, TypeError):
                raise ModelError(f"{ep.name} accepted the request but sent no job id: {audio[:200]!r}: check the endpoint address") from None
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", str(job)):
                raise ModelError(f"{ep.name} sent a job id niveuler will not put in a URL: {str(job)[:80]!r}")
            end = time.monotonic() + ep.timeout
            while status == 202:
                if time.monotonic() > end:
                    raise ModelError(f"{ep.name} had not finished after {ep.timeout:.0f} s (job {job}): try again later, or ask for a shorter sound")
                time.sleep(POLL_S)
                status, audio, head = _request(ep, f"{ep.base_url}/v2beta/audio/results/{job}", None,
                                               {"accept": "audio/*"} | ({"authorization": f"Bearer {key}"} if key else {}),
                                               method="GET")
        got = head.get("seed")
        return audio, int(got) if got and got.isdigit() else seed
    # "sound": niveuler's protocol for a local server
    req: dict = {"prompt": prompt, "seconds": seconds, "seed": seed, "loop": loop, "model": ep.model}
    if video is not None:
        req["video"] = base64.b64encode(video).decode()
    h = {"content-type": "application/json", "accept": "audio/*"} | ({"authorization": f"Bearer {key}"} if key else {})
    _, audio, head = _request(ep, f"{ep.base_url}/{'foley' if video is not None else 'generate'}",
                              json.dumps(req).encode(), h)
    got = head.get("x-seed")
    return audio, int(got) if got and got.isdigit() else seed


POLL_S = 5.0


def _suffix(data: bytes) -> str:
    if data[:4] == b"RIFF":
        return ".wav"
    if data[:4] == b"fLaC":
        return ".flac"
    if data[:4] == b"OggS":
        return ".ogg"
    if data[:3] == b"ID3" or (len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0):
        return ".mp3"
    return ".audio"


def make(ep, prompt: str, seconds: float, *, seed: int | None, loop: bool, video: bytes | None,
         refresh: bool) -> tuple[Path, dict, bool]:
    """The made sound's file, its note, and whether it came from the cache."""
    lo, hi = LIMITS[ep.api]
    if not lo <= seconds <= hi:
        raise ValueError(f"{ep.name} ({ep.api}) makes sounds of {lo:g} to {hi:g} s, not {seconds:g}: change seconds")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("say what the sound is: a prompt such as \"a heavy wooden door slams in a stone hall\"")
    if video is not None and ep.api != "sound":
        raise ValueError(f"{ep.name} ({ep.api}) makes sound from text only; Foley from a shot needs a 'sound' "
                         f"endpoint on this machine (MMAudio, ThinkSound ...)")
    lic = licence_of(ep)
    if NC.search(lic):
        warnings.warn(f"{ep.name}'s licence is non-commercial ({lic}): sounds it makes may not be used in paid work",
                      stacklevel=3)
    key = hashlib.sha256(json.dumps([1, ep.api, ep.base_url, ep.model, prompt, round(seconds, 3), seed, loop,
                                     hashlib.sha256(video).hexdigest() if video is not None else None]).encode()
                         ).hexdigest()[:32]
    folder = cache.root() / "generated-sfx"
    note_file = folder / f"{key}.json"
    if note_file.is_file() and not refresh:
        try:
            note = json.loads(note_file.read_text(encoding="utf-8"))
            f = folder / note["file"]
            if f.is_file():
                if note.get("licence") != lic:              # the endpoint's licence was set or changed since
                    note["licence"] = lic
                    config.write_json(note_file, note)
                return f, note, True
        except (ValueError, KeyError, TypeError):
            pass
    data, used_seed = _call(ep, prompt, seconds, seed, loop, video)
    if len(data) < 64:
        from .models import ModelError
        raise ModelError(f"{ep.name} sent {len(data)} bytes, not a sound: try again, or use another endpoint")
    if _suffix(data) == ".audio":                  # only plain sound files: a playlist or other container could make
        from .models import ModelError  # FFmpeg read other files (security review of 0.1.3)
        raise ModelError(f"{ep.name} sent something that is not a sound file niveuler keeps (WAV, FLAC, Ogg or MP3): "
                         f"{data[:16]!r} ...")
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / f"{key}{_suffix(data)}"
    tmp = config.new_temp(folder, ".tmp-", f.suffix)
    try:
        tmp.write_bytes(data)
        from . import audio
        from .models import ModelError
        try:
            ok = (audio.duration(tmp) or 0) > 0     # FFmpeg can read it as sound, or it is not kept
        except Exception:
            ok = False
        if not ok:
            raise ModelError(f"{ep.name} sent something that is not a sound FFmpeg can read ({data[:16]!r} ...): try again, or use another endpoint")
        tmp.replace(f)
    finally:
        tmp.unlink(missing_ok=True)
    import datetime
    note = {"file": f.name, "prompt": prompt, "seconds": seconds, "seed": used_seed, "loop": loop,
            "endpoint": ep.name, "api": ep.api, "model": ep.model, "licence": lic, "foley": video is not None,
            "made": datetime.date.today().isoformat()}
    config.write_json(note_file, note)
    return f, note, False


def generate(prompt: str, seconds: float, *, endpoint, seed, loop, refresh) -> tuple[Path, dict, bool]:
    """nl.sfx.generate's work: pick a sound endpoint and make (or find) the sound."""
    from . import models
    ep = models._pick(endpoint, sound=True)
    return make(ep, prompt, seconds, seed=seed, loop=loop, video=None, refresh=refresh)


def foley(src: Path, prompt: str, *, start: float, seconds: float | None, endpoint, seed,
          refresh) -> tuple[Path, dict, bool]:
    """nl.sfx.foley's work: the shot's span as a small silent MP4, sent only where media may go."""
    from . import _ff, audio, models
    ep = models._pick(endpoint, sound=True)
    if not ep.local and not ep.allow_media:
        raise models.MediaNotAllowed(f"{ep.name} is not on this machine ({ep.base_url}) and is not allowed media; "
                                     f"Foley sends the shot's picture. Add it with allow_media=True to allow that.")
    if seconds is None:
        seconds = max(0.1, (audio.duration(src) or 0.0) - start)
    folder = cache.root() / "tmp"
    folder.mkdir(parents=True, exist_ok=True)
    tmp = config.new_temp(folder, ".foley-", ".mp4")
    try:
        r = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-ss", f"{start:.3f}", "-i", str(src), "-t",
                     f"{seconds:.3f}", "-an", "-vf", "scale='min(640,iw)':-2", *_ff.h264(), "-pix_fmt", "yuv420p",
                     str(tmp)], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"could not cut the shot for Foley: {r.stderr.strip()[-200:]}")
        video = tmp.read_bytes()
    finally:
        tmp.unlink(missing_ok=True)
    return make(ep, prompt or "sound for this shot", float(seconds), seed=seed, loop=False, video=video,
                refresh=refresh)
