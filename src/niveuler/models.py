# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Ask a language or vision model about your media, through any endpoint (decision D26).

EXPERIMENTAL (D55): tested against fake servers and one real local model (Qwen2.5-VL-3B on llama.cpp,
D60), not yet against a cloud model; it may change in any release. Nothing else in niveuler imports this module.

    >>> nl.models.add("local", "http://localhost:11434/v1", model="qwen2.5vl")       # Ollama, LM Studio, vLLM, llama.cpp ...
    >>> nl.models.add("claude", "https://api.anthropic.com", model="claude-sonnet-5-6",
    ...               api="anthropic", key_env="ANTHROPIC_API_KEY", allow_media=True)
    >>> a = nl.models.ask("Which photo is the sharpest group shot?", images=paths, endpoint="local")
    >>> print(a)                         # the answer, the endpoint, whether media left this machine

Two wire formats cover nearly every provider: "openai" (the /v1/chat/completions shape that OpenAI,
Ollama, LM Studio, vLLM, llama.cpp, OpenRouter, Together, Groq and others accept) and "anthropic"
(the Messages API). API keys are read from environment variables named in the config, never stored.

Privacy (D26): an endpoint on this machine (localhost, 127.0.0.1, ::1) may be sent anything. Any
other endpoint is refused pictures and video frames unless its config says allow_media=True, and every
answer records whether media left the machine. The prompt itself is text you write and is sent as it is:
niveuler never puts a transcript or other file content into a prompt on its own, and does not inspect
yours, so do not paste a transcript into a prompt for an endpoint you would not send the audio to (D49). Images are sent downsized (1024 px long
side), never the original file. Answers are cached by the files' content, prompt and model.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path

from PIL import Image

from . import _ff, _net, cache, config
from ._experimental import ExperimentalWarning as ExperimentalWarning
from ._experimental import warn_once as _warn_once
from .result import Result

SEND_SIDE = 1024
FORMAT = 1
TEXT_APIS = ("openai", "anthropic")
# Endpoints that make sound (0.1.3, D71): ElevenLabs' sound effects, Stability's Stable Audio 2.5 / 2.0 (answers at
# once) and 3.0 (a job polled until done), and "sound", a small protocol any local server can speak (see
# niveuler._soundgen), for Stable Audio Open, MMAudio and other models run on this machine.
SOUND_APIS = ("elevenlabs", "stability", "stability-3", "sound")


class ModelError(RuntimeError):
    """The endpoint failed, refused, or is not configured. The message says which and why."""


class MediaNotAllowed(PermissionError):
    """Media would leave this machine for an endpoint not marked allow_media=True."""


def _warn_if_untested(ep: Endpoint) -> None:
    """Say, once a session per endpoint, that a service off this machine is untested (0.1.5). Endpoints on this
    machine were tried against a real local model (D60) and stay quiet."""
    if not ep.local:
        _warn_once(f"endpoint:{ep.name}", f"endpoint {ep.name!r} ({ep.base_url}) is experimental: niveuler has not "
                   f"yet been tested against this service, only against fake servers; results and requests may "
                   f"change in any release (docs/project/API.md)")


@dataclass
class Endpoint:
    name: str
    base_url: str
    model: str
    api: str = "openai"            # "openai" or "anthropic"; for sound: see SOUND_APIS (0.1.3)
    key_env: str | None = None     # the environment variable holding the API key, if one is needed
    allow_media: bool = False      # may pictures and video frames be sent (only matters off this machine)
    timeout: float = 300.0
    licence: str | None = None     # sound endpoints: the terms the made sounds come under, written into credits

    @property
    def local(self) -> bool:
        return _net.is_local(self.base_url)

    @property
    def makes_sound(self) -> bool:
        return self.api in SOUND_APIS


# ---------------------------------------------------------------- configuration

def _file() -> Path:
    return config.root() / "models.json"


def endpoints() -> dict[str, Endpoint]:
    """Configured endpoints, from models.json in niveuler's config folder."""
    return config.load_entries(_file(), Endpoint, "model endpoints")


def add(name: str, base_url: str, *, model: str, api: str = "openai", key_env: str | None = None,
        allow_media: bool = False, timeout: float = 300.0, licence: str | None = None) -> Endpoint:
    """Add or replace an endpoint in the config. Keys are never stored: name the variable that holds one.

    api is "openai" or "anthropic" for language and vision models, or one that makes sound for nl.sfx.generate
    (0.1.3): "elevenlabs", "stability" (Stable Audio 2.5 and 2.0), "stability-3" (Stable Audio 3.0) or "sound" (a
    server on this machine speaking niveuler's small protocol). `licence` is the terms its sounds come under; it is
    written into every placement and the credits, and a non-commercial one is said before anything is made."""
    if api not in TEXT_APIS + SOUND_APIS:
        raise ValueError(f"api must be one of {', '.join(TEXT_APIS + SOUND_APIS)}: 'openai' (the /v1/chat/completions "
                         f"shape) or 'anthropic' for text, the others for sound")
    if key_env and (key_env.startswith("sk-") or len(key_env) > 64):
        raise ValueError("key_env is the NAME of an environment variable (e.g. ANTHROPIC_API_KEY), not the key itself")
    _net.check(base_url, sends_secret=bool(key_env or allow_media))   # refuse plain http off this machine now, not later
    ep = Endpoint(name, base_url.rstrip("/"), model, api, key_env, allow_media, timeout, licence)
    all_ = {k: asdict(v) for k, v in endpoints().items()}
    all_[name] = asdict(ep)
    config.write_json(_file(), all_)
    return ep


def remove(name: str) -> None:
    """Forget endpoint `name`. Removing one that does not exist does nothing."""
    all_ = {k: asdict(v) for k, v in endpoints().items() if k != name}
    config.write_json(_file(), all_)


def _pick(endpoint: str | Endpoint | None, sound: bool = False) -> Endpoint:
    if isinstance(endpoint, Endpoint):
        return endpoint
    eps = {k: v for k, v in endpoints().items() if v.makes_sound == sound}
    if endpoint is not None and endpoint in endpoints() and endpoint not in eps:
        raise ModelError(f"'{endpoint}' is a {'text' if sound else 'sound'} endpoint; "
                         f"{'nl.sfx.generate' if not sound else 'nl.models.ask'} needs a {'sound' if not sound else 'text'} one")
    if endpoint is None:
        if not eps:
            what = "sound endpoint" if sound else "model endpoint"
            raise ModelError(f"no {what} configured; add one with nl.models.add(name, base_url, model=...{', api=...' if sound else ''})")
        local = [e for e in eps.values() if e.local]
        return (local or list(eps.values()))[0]  # a local endpoint first, when there is one
    if endpoint not in eps:
        raise ModelError(f"no endpoint named '{endpoint}'; configured: {', '.join(eps) or 'none'}: use one of those, or add it to the config")
    return eps[endpoint]


# ---------------------------------------------------------------- asking

def _image_b64(path) -> str:
    from . import _decode
    a = _decode.image(path)
    im = Image.fromarray((a * 255 + 0.5).astype("uint8"))
    im.thumbnail((SEND_SIDE, SEND_SIDE), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()


def _post(ep: Endpoint, path: str, body: dict, headers: dict, secret: bool = True) -> dict:
    req = urllib.request.Request(ep.base_url + path, data=json.dumps(body).encode(), method="POST",  # noqa: S310 - _net.open checks it
                                 headers={"content-type": "application/json", **headers})
    try:
        with _net.open(req, ep.timeout, sends_secret=secret) as r:  # scheme checked in _net.check
            data = json.loads(_net.read(r))
    except _net.ReplyTooLarge as e:
        raise ModelError(f"{ep.name}: {e}. Check the endpoint") from e
    except (json.JSONDecodeError, RecursionError) as e:
        raise ModelError(f"{ep.name} sent a reply that is not JSON: {e}: check the endpoint address") from e
    except urllib.error.HTTPError as e:
        detail = e.read(2000).decode(errors="replace")[:400]
        raise ModelError(f"{ep.name} answered {e.code}: {detail}. Check the model name and the key") from e
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise ModelError(f"could not reach {ep.name} at {ep.base_url}: {e}. Check the address and the network") from e
    if not isinstance(data, dict):
        raise ModelError(f"{ep.name} sent a reply that is not a JSON object: check the endpoint address")
    return data


def _key(ep: Endpoint) -> str | None:
    if not ep.key_env:
        return None
    k = os.environ.get(ep.key_env)
    if not k:
        raise ModelError(f"{ep.name} needs an API key in the environment variable {ep.key_env}, which is not set")
    return k


def _call(ep: Endpoint, prompt: str, images: list[str], system: str | None, max_tokens: int) -> str:
    _warn_if_untested(ep)
    key = _key(ep)
    if ep.api == "anthropic":
        content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b}} for b in images]
        content.append({"type": "text", "text": prompt})
        body = {"model": ep.model, "max_tokens": max_tokens, "messages": [{"role": "user", "content": content}]}
        if system:
            body["system"] = system
        h = {"anthropic-version": "2023-06-01"} | ({"x-api-key": key} if key else {})
        path = "/v1/messages" if not ep.base_url.endswith("/v1") else "/messages"
        d = _post(ep, path, body, h, secret=bool(key or images))
        return "".join(c.get("text", "") for c in d.get("content", []) if c.get("type") == "text")
    content = [{"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b}"}} for b in images]
    content.append({"type": "text", "text": prompt})
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": content}]
    body = {"model": ep.model, "messages": msgs, "max_tokens": max_tokens}
    h = {"authorization": f"Bearer {key}"} if key else {}
    path = "/chat/completions" if ep.base_url.rstrip("/").endswith("/v1") else "/v1/chat/completions"
    d = _post(ep, path, body, h, secret=bool(key or images))
    try:
        return d["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError) as e:
        raise ModelError(f"{ep.name} returned an answer niveuler could not read: {str(d)[:300]}: try another model") from e


class Answer(Result):
    """A model's answer, with where it came from and whether media left this machine."""

    kind = "model_answer"

    def __init__(self, text, endpoint, model, sent_media, media_left_machine, cached):
        self.text, self.endpoint, self.model = text, endpoint, model
        self.sent_media, self.media_left_machine, self.cached = sent_media, media_left_machine, cached

    def _fields(self) -> dict:
        return {"text": self.text, "endpoint": self.endpoint, "model": self.model, "sent_media": self.sent_media,
                "media_left_machine": self.media_left_machine, "cached": self.cached}

    def __str__(self) -> str:
        where = "sent off this machine" if self.media_left_machine else "stayed on this machine"
        media = f"{self.sent_media} picture(s) {where}" if self.sent_media else "no media sent"
        return f"{self.text}\n  ({self.model} via {self.endpoint}; {media}{'; from the cache' if self.cached else ''})"


def ask(prompt: str, *, images=(), endpoint: str | Endpoint | None = None, system: str | None = None,
        max_tokens: int = 1024, use_cache: bool = True) -> Answer:
    """Ask a model, optionally showing it pictures (any still niveuler reads, RAW included)."""
    ep = _pick(endpoint)
    images = [Path(p).expanduser() for p in images]
    if images and not ep.local and not ep.allow_media:
        raise MediaNotAllowed(f"{ep.name} is not on this machine ({ep.base_url}) and is not allowed media. "
                              f"To send pictures there, add it again with allow_media=True.")
    from .catalog import sha256
    h = hashlib.sha256(json.dumps([FORMAT, ep.api, ep.base_url, ep.model, system, prompt, max_tokens,
                                   [sha256(p) for p in images]]).encode()).hexdigest()[:32]
    cfile = cache.root() / "answers" / f"{h}.json"
    if use_cache and cfile.exists():
        return Answer(json.loads(cfile.read_text(encoding="utf-8"))["text"], ep.name, ep.model, len(images),
                      bool(images) and not ep.local, True)
    text = _call(ep, prompt, [_image_b64(p) for p in images], system, max_tokens)
    cfile.parent.mkdir(parents=True, exist_ok=True)
    cfile.write_text(json.dumps({"text": text}), encoding="utf-8")
    return Answer(text, ep.name, ep.model, len(images), bool(images) and not ep.local, False)


def describe(path, *, endpoint: str | Endpoint | None = None) -> Answer:
    """One plain sentence on what a photo shows (or a video's middle frame), for search and captions."""
    p = Path(path).expanduser()
    from . import _probe
    if _probe.kind_of(p, probe=True) == "video":
        info = _probe.av_fields(p)
        import hashlib
        tag = hashlib.sha256(str(p.resolve()).encode()).hexdigest()[:16]
        frame = cache.root() / "tmp" / f"{tag}-mid.jpg"   # no "%" or clash between same-named files (finding 8)
        frame.parent.mkdir(parents=True, exist_ok=True)
        _ff.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{(info['dur_s'] or 0) / 2:.2f}", "-i", str(p),
                        "-frames:v", "1", "-vf", f"scale='min({SEND_SIDE},iw)':-2", str(frame)], check=True)
        p = frame
    return ask("Describe what this picture shows in one plain sentence: who or what, where, and what is "
               "happening. No guessing names.", images=[p], endpoint=endpoint, max_tokens=120)
