# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Transcripts with timestamps, made on this machine with whisper.cpp (decision D18).

    >>> t = transcribe("talk.mp4")            # segments: start_s, end_s, text
    >>> t = transcribe("talk.mp4", words=True)  # one row per word, for cutting on words
    >>> print(t)                              # language, length, first lines

Nothing is sent anywhere: audio is converted with FFmpeg into niveuler's cache and read by a local
whisper.cpp model. Results are cached by the file's content hash, the model and the options, so the
same file is never transcribed twice. The source file is only read.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

import pandas as pd

from . import _ff
from . import cache, integrations
from .catalog import sha256
from .result import Result

FORMAT = 1


class Transcript(Result):
    """Timed text of a file's speech: `segments` (start_s, end_s, text), the language and the model used."""

    kind = "transcript"

    def __init__(self, path: str, file_id: str, language: str | None, model: str, words: bool,
                 segments: pd.DataFrame, cached: bool = False):
        self.path, self.file_id, self.language, self.model = path, file_id, language, model
        self.words, self.segments, self.cached = words, segments, cached

    @property
    def text(self) -> str:
        return " ".join(s.strip() for s in self.segments.text if s.strip())

    def _fields(self) -> dict:
        return {"path": self.path, "file_id": self.file_id, "language": self.language, "model": self.model,
                "words": self.words, "cached": self.cached, "segments": self.segments}

    def __str__(self) -> str:
        n = len(self.segments)
        end = float(self.segments.end_s.max()) if n else 0.0
        unit = "words" if self.words else "segments"
        head = f"{Path(self.path).name}: {n} {unit}, {end:.1f} s of speech, language {self.language or 'unknown'}, " \
               f"model {self.model}{' (from cache)' if self.cached else ''}"
        preview = [f"  {r.start_s:7.2f}  {r.text.strip()}" for r in self.segments.head(3).itertuples()]
        more = [f"  ... {n - 3} more"] if n > 3 else []
        return "\n".join([head, *preview, *more])


def parse_whisper_json(data: dict) -> tuple[pd.DataFrame, str | None]:
    """Segments and language from whisper.cpp's --output-json file."""
    rows = []
    for seg in data.get("transcription", []):
        off = seg.get("offsets", {})
        text = seg.get("text", "")
        if "from" in off and "to" in off and text.strip():
            rows.append({"start_s": off["from"] / 1000.0, "end_s": off["to"] / 1000.0, "text": text})
    lang = (data.get("result") or {}).get("language")
    return pd.DataFrame(rows, columns=["start_s", "end_s", "text"]), lang


def transcribe(path: str | os.PathLike, *, language: str = "auto", words: bool = False,
               model: str | os.PathLike | None = None, threads: int | None = None) -> Transcript:
    """Transcribe a video or audio file locally.

    language: an ISO code such as "en" or "hi", or "auto" to detect it.
    words:    one row per word (for cutting on words) instead of sentence-like segments.
    model:    a ggml model file; default is the largest one whisper.cpp has downloaded.
    """
    src = Path(path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(src)
    cli = integrations.whisper_cli()
    mdl = Path(model).expanduser() if model else integrations.whisper_model()
    if not cli:
        raise RuntimeError("whisper.cpp (whisper-cli) not found. Install whisper.cpp, or set NIVEULER_WHISPER_CLI.")
    if not mdl or not mdl.is_file():
        raise RuntimeError("no whisper.cpp model found. Download a ggml model into ~/.cache/whisper-cpp, "
                           "or set NIVEULER_WHISPER_MODEL.")
    import re
    if not re.match(r"^(auto|[a-z]{2,3}(-[A-Za-z0-9]{2,8})?)$", str(language)):   # it names a cache file
        raise ValueError(f"language must be \"auto\" or a code such as \"en\" or \"hi\", not {language!r}")
    fid = sha256(src)
    mname = mdl.stem.removeprefix("ggml-")
    out_dir = cache.root() / "transcripts"
    out_dir.mkdir(parents=True, exist_ok=True)
    key = out_dir / f"{fid[:32]}-{mname}-{language}-{'w' if words else 's'}.json"
    if key.exists():
        d = json.loads(key.read_text(encoding="utf-8"))
        if d.get("format") == FORMAT:
            return Transcript(str(src), fid, d["language"], mname, words, pd.DataFrame(d["segments"],
                              columns=["start_s", "end_s", "text"]), cached=True)

    with tempfile.TemporaryDirectory(dir=out_dir) as tmp:
        wav = Path(tmp) / "audio.wav"
        conv = _ff.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000",
                               "-c:a", "pcm_s16le", str(wav)], capture_output=True, text=True)
        if conv.returncode != 0 or not wav.exists():
            raise RuntimeError(f"could not read audio from {src.name}: {conv.stderr.strip()[:200] or 'no audio stream?'}")
        base = Path(tmp) / "out"
        cmd = [cli, "-m", str(mdl), "-f", str(wav), "-oj", "-of", str(base), "-np", "-l", language]
        if words:
            cmd += ["-ml", "1", "-sow"]
        if threads:
            cmd += ["-t", str(threads)]
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=float(os.environ.get("NIVEULER_WHISPER_TIMEOUT", 7200)), encoding="utf-8", errors="replace")
        js = base.with_suffix(".json")
        if run.returncode != 0 or not js.exists():
            raise RuntimeError(f"whisper.cpp failed: {(run.stderr or run.stdout).strip()[-300:]}")
        segs, lang = parse_whisper_json(json.loads(js.read_text(encoding="utf-8", errors="replace")))
    lang = lang or (None if language == "auto" else language)
    from . import config
    config.write_text_atomic(key, json.dumps({"format": FORMAT, "file_id": fid, "language": lang, "model": mname,
                                              "segments": segs.to_dict(orient="records")}, ensure_ascii=False))
    return Transcript(str(src), fid, lang, mname, words, segs)
