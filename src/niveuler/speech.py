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

import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from . import _ff, cache, integrations
from .catalog import sha256
from .result import Result

FORMAT = 2   # 2: segments checked for speech, notes kept (0.1.1)

# Whisper writes these over silence, music or hum: caption credits from its training data, not speech
# (the newcomer test got "\u00a9 transcript" and a stranger's name over a steady tone). Matched case-blind.
HALLUCINATIONS = re.compile(
    r"\u00a9|\(c\) ?transcript|^\W*transcript(ion)? by|subtitles? (by|made by|created by)|captions? by|"
    r"amara\.org|thanks? (you )?for watching|please subscribe|like and subscribe|www\.\w+\.(com|org)",
    re.IGNORECASE)


class Transcript(Result):
    """Timed text of a file's speech: `segments` (start_s, end_s, text), the language and the model used."""

    kind = "transcript"

    def __init__(self, path: str, file_id: str, language: str | None, model: str, words: bool,
                 segments: pd.DataFrame, cached: bool = False, notes: list[str] | None = None):
        self.path, self.file_id, self.language, self.model = path, file_id, language, model
        self.words, self.segments, self.cached = words, segments, cached
        self.notes = list(notes or [])

    @property
    def text(self) -> str:
        return " ".join(s.strip() for s in self.segments.text if s.strip())

    def pauses(self, min_s: float = 0.25) -> pd.DataFrame:
        """The silences between words (or segments) of at least `min_s` seconds: start_s, end_s, seconds, and the
        word before (`after`, its row number) and its text (0.1.4). Breaths and hesitations are where an editor
        cuts speech, and the pauses an edit removes are what makes it sound rushed."""
        s = self.segments.reset_index(drop=True)
        rows = []
        for i in range(len(s) - 1):
            gap = float(s.start_s[i + 1]) - float(s.end_s[i])
            if gap >= min_s:
                rows.append({"start_s": float(s.end_s[i]), "end_s": float(s.start_s[i + 1]), "seconds": round(gap, 3),
                             "after": i, "word": str(s.text[i]).strip()})
        return pd.DataFrame(rows, columns=["start_s", "end_s", "seconds", "after", "word"])

    def _fields(self) -> dict:
        return {"path": self.path, "file_id": self.file_id, "language": self.language, "model": self.model,
                "words": self.words, "cached": self.cached, "segments": self.segments, "notes": self.notes}

    def __str__(self) -> str:
        n = len(self.segments)
        end = float(self.segments.end_s.max()) if n else 0.0
        unit = "words" if self.words else "segments"
        head = f"{Path(self.path).name}: {n} {unit}, {end:.1f} s of speech," if n else \
            f"{Path(self.path).name}: no speech found,"
        head += f" language {self.language or 'unknown'}, " \
            f"model {self.model}{' (from cache)' if self.cached else ''}"
        preview = [f"  {r.start_s:7.2f}  {r.text.strip()}" for r in self.segments.head(3).itertuples()]
        more = [f"  ... {n - 3} more"] if n > 3 else []
        return "\n".join([head, *preview, *more, *(f"  note: {x}" for x in self.notes)])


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


def _has_speech(x: np.ndarray, sr: int) -> tuple[bool, str]:
    """Whether a stretch of mono audio could hold speech: loud enough, and rising and falling with syllables.
    A steady tone, hum or silence stays flat, and Whisper invents captions over it (newcomer test, 0.1.1).
    Music passes; it may hold sung words."""
    if len(x) < sr // 10:
        return False, "shorter than 0.1 s"
    rms = float(np.sqrt(np.mean(x.astype(np.float64) ** 2)))
    if 20 * np.log10(max(rms, 1e-9)) < -55:
        return False, "silent"
    hop = sr // 50                                         # 20 ms frames
    n = len(x) // hop
    env = np.sqrt(np.mean(x[: n * hop].astype(np.float64).reshape(n, hop) ** 2, axis=1))
    loud = env[env > env.max() * 0.01]
    cv = float(loud.std() / max(loud.mean(), 1e-12)) if len(loud) > 4 else 0.0
    if cv < 0.15:                                          # speech is far above this; a held tone is near 0
        return False, "a steady sound with no syllables"
    return True, ""


def _check_segments(segs: pd.DataFrame, wav: Path) -> tuple[pd.DataFrame, list[str]]:
    """Drop segments with no speech under them or that are Whisper's caption credits, saying why."""
    from . import audio
    if segs.empty:
        return segs, []
    sr = 16000
    x = audio.read(wav, sr=sr, channels=1)
    x = x.mean(axis=1) if x.ndim == 2 else x
    keep, notes = [], []
    for r in segs.itertuples():
        a, b = int(r.start_s * sr), max(int(r.end_s * sr), int(r.start_s * sr) + 1)
        ok, why = _has_speech(x[a:b], sr)
        if ok and HALLUCINATIONS.search(r.text):
            ok, why = False, "a caption credit Whisper writes over non-speech"
        if ok:
            keep.append(r.Index)
        else:
            notes.append(f"dropped {r.start_s:.2f}-{r.end_s:.2f} s \"{r.text.strip()[:60]}\": {why}")
    if len(notes) > 10:
        notes = notes[:10] + [f"... and {len(notes) - 10} more dropped"]
    return segs.loc[keep].reset_index(drop=True), notes


def transcribe(path: str | os.PathLike, *, language: str = "auto", words: bool = False,
               model: str | os.PathLike | None = None, threads: int | None = None) -> Transcript:
    """Transcribe a video or audio file locally.

    language: an ISO code such as "en" or "hi", or "auto" to detect it.
    words:    one row per word (for cutting on words) instead of sentence-like segments.
    model:    a ggml model file; default is the largest one whisper.cpp has downloaded.
    """
    src = Path(path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"{src}: no such file: check the path")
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
                              columns=["start_s", "end_s", "text"]), cached=True, notes=d.get("notes", []))

    with tempfile.TemporaryDirectory(dir=out_dir) as tmp:
        wav = Path(tmp) / "audio.wav"
        conv = _ff.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000",
                               "-c:a", "pcm_s16le", str(wav)], capture_output=True, text=True)
        if conv.returncode != 0 or not wav.exists():
            raise RuntimeError(f"could not read audio from {src.name}: {conv.stderr.strip()[:200] or 'no audio stream?'}. Check that the file plays")
        base = Path(tmp) / "out"
        cmd = [cli, "-m", str(mdl), "-f", str(wav), "-oj", "-of", str(base), "-np", "-l", language]
        if words:
            cmd += ["-ml", "1", "-sow"]
        if threads:
            cmd += ["-t", str(threads)]
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=float(os.environ.get("NIVEULER_WHISPER_TIMEOUT", 7200)), encoding="utf-8", errors="replace")
        js = base.with_suffix(".json")
        if run.returncode != 0 or not js.exists():
            raise RuntimeError(f"whisper.cpp failed: {(run.stderr or run.stdout).strip()[-300:]}. Check the model file and the language")
        segs, lang = parse_whisper_json(json.loads(js.read_text(encoding="utf-8", errors="replace")))
        segs, notes = _check_segments(segs, wav)
    lang = lang or (None if language == "auto" else language)
    from . import config
    config.write_text_atomic(key, json.dumps({"format": FORMAT, "file_id": fid, "language": lang, "model": mname,
                                              "segments": segs.to_dict(orient="records"), "notes": notes},
                                             ensure_ascii=False))
    return Transcript(str(src), fid, lang, mname, words, segs, notes=notes)


def _pieces(x: np.ndarray, sr: int, min_pause_s: float, max_piece_s: float) -> list[tuple[int, int]]:
    """(first, past-last) samples of the stretches of sound between pauses; a long one is cut at its quietest
    20 ms in the second half of `max_piece_s`."""
    hop = max(1, sr // 50)
    n = len(x) // hop
    if not n:
        return []
    env = np.sqrt(np.mean(x[: n * hop].astype(np.float64).reshape(n, hop) ** 2, axis=1))
    loud = env > max(float(env.max()) * 0.03, 10 ** (-55 / 20))
    gap, most = max(1, round(min_pause_s * 50)), max(2, round(max_piece_s * 50))
    spans: list[list[int]] = []
    for i in np.flatnonzero(loud):
        if spans and i - spans[-1][1] < gap:
            spans[-1][1] = int(i) + 1
        else:
            spans.append([int(i), int(i) + 1])
    out = []
    for a, b in spans:
        while b - a > most:
            cut = a + most // 2 + int(np.argmin(env[a + most // 2: a + most]))
            out.append((a, cut))
            a = cut
        out.append((a, b))
    pad = 5                                                  # 0.1 s of air each side, so no consonant is clipped
    return [(max(0, a - pad) * hop, min(n, b + pad) * hop) for a, b in out]


def transcribe_mixed(path: str | os.PathLike, *, languages: tuple[str, ...] = ("mr", "en"), words: bool = False,
                     model: str | os.PathLike | None = None, threads: int | None = None,
                     min_pause_s: float = 0.35, max_piece_s: float = 30.0) -> pd.DataFrame:
    """Transcribe speech that changes language, each stretch in its own (0.1.5, #15). The sound is cut at its
    pauses and whisper.cpp detects the language of each piece; a piece heard as a language not in `languages` is
    heard again as the first of them. Returns start_s, end_s, text, language.

    A change of language inside a sentence with no pause is not followed: that piece comes out in one language.
    Detection on short pieces is weak, so read the result against the sound before you use it.

        >>> transcribe_mixed("talk.mp4", languages=("mr", "en"))"""
    import wave

    from . import audio
    if not languages or any(not isinstance(k, str) or not k.isalpha() or not k.islower() for k in languages):
        raise ValueError(f"languages is codes such as (\"mr\", \"en\"), not {languages!r}")
    if not 0.05 <= min_pause_s <= 5 or not 2 <= max_piece_s <= 30:
        raise ValueError("min_pause_s is from 0.05 to 5 and max_piece_s from 2 to 30: whisper hears 30 s at a time")
    src = Path(path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"{src}: no such file: check the path")
    sr = 16000
    x = audio.read(src, sr=sr, channels=1)
    x = x.mean(axis=1) if x.ndim == 2 else x
    folder = cache.root() / "transcripts" / "pieces"
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    for a, b in _pieces(x, sr, min_pause_s, max_piece_s):
        data = (np.clip(x[a:b], -1, 1) * 32767).astype("<i2").tobytes()
        piece = folder / f"{hashlib.sha256(data).hexdigest()[:32]}.wav"
        if not piece.is_file():
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                part = Path(tmp) / "piece.wav"
                with wave.open(str(part), "wb") as out:
                    out.setnchannels(1)
                    out.setsampwidth(2)
                    out.setframerate(sr)
                    out.writeframes(data)
                os.replace(part, piece)
        t = transcribe(piece, language="auto", words=words, model=model, threads=threads)
        if t.language not in languages:
            t = transcribe(piece, language=languages[0], words=words, model=model, threads=threads)
        for r in t.segments.itertuples():
            rows.append({"start_s": round(a / sr + float(r.start_s), 3), "end_s": round(a / sr + float(r.end_s), 3),
                         "text": r.text, "language": t.language})
    return pd.DataFrame(rows, columns=["start_s", "end_s", "text", "language"])


def by_script(transcript, *, devanagari: str = "mr", latin: str = "en") -> pd.DataFrame:
    """Mark each segment (or word, from transcribe(words=True)) of mixed speech with the script it was written in,
    and the language you say that script stands for (0.1.5, #15). Returns the segments with `script` and `language`
    columns; a segment holding both scripts is "mixed", one with neither (numbers, another script) is left empty.

    This labels what the transcript says; it does not improve recognition. whisper.cpp takes one language per run, so
    words of the other may come out translated or in the wrong script: read them before you use them. Devanagari
    does not tell Marathi from Hindi, which is why you name the language.

        >>> t = transcribe("talk.mp4", language="mr", words=True)
        >>> by_script(t)[["text", "script", "language"]]"""
    from . import fonts
    segs = transcript.segments if hasattr(transcript, "segments") else transcript
    out = segs.copy()
    known = {"DEVANAGARI": devanagari, "LATIN": latin}
    scripts, languages = [], []
    for words in out.text:
        found = [s for s in fonts.scripts(str(words)) if s != "EMOJI"]
        both = len(found) > 1
        scripts.append("mixed" if both else found[0].lower() if found else "")
        languages.append("mixed" if both else known.get(found[0], "") if found else "")
    out["script"], out["language"] = scripts, languages
    return out
