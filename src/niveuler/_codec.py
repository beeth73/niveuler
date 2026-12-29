# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Every sound codec niveuler writes, in one table (0.1.4), for a film's sound and a sound file alike.

Before 0.1.4 the encoder options lived twice, once for films in _render and once for sound files in audio,
with the names in a third place. Those copies could drift: an Opus film got 48 kHz while an Opus file did not
say so. The old names (audio.LOSSY, audio.OUT_FORMATS, audio.FORMAT_MAX, audio.OPUS_RATES, _render.AC3_RATES,
_render.CODEC_CONTAINERS, sound.CODEC_NAMES) are now read from this table. Picture codecs have their own tables,
effects.VIDEO_ENCODERS and effects.CONTAINER_CODECS.
"""
from __future__ import annotations

from dataclasses import dataclass, field

FILM = (".mp4", ".m4v", ".mov", ".mkv")


@dataclass(frozen=True)
class Codec:
    name: str                                   # what people read: "AC-3"
    lossy: bool
    rates: dict[int, str] = field(default_factory=dict)  # channels -> bit rate, for a lossy codec
    widest: str | None = None                   # the widest layout it carries; None = 7.1
    films: tuple[str, ...] = ()                 # the film containers that carry it


SOUND: dict[str, Codec] = {
    "pcm": Codec("PCM", False, films=(".mov", ".mkv")),
    "flac": Codec("FLAC", False),
    "alac": Codec("Apple Lossless", False),
    # AAC: 320k for stereo (as before 0.1.3), about 96k for each further channel
    "aac": Codec("AAC", True, {1: "192k", 2: "320k", 4: "448k", 6: "512k", 8: "640k"}, films=FILM),
    "mp3": Codec("MP3", True, {1: "320k", 2: "320k"}, widest="stereo"),
    "opus": Codec("Opus", True, {1: "96k", 2: "160k", 4: "256k", 6: "384k", 8: "512k"},
                  films=(".webm", ".mkv", ".mp4")),
    # 640k is the most AC-3 allows and what Blu-ray and streaming use for 5.1
    "ac3": Codec("AC-3", True, {1: "192k", 2: "256k", 4: "448k", 6: "640k"}, widest="5.1", films=FILM),
    "eac3": Codec("E-AC-3", True, {1: "128k", 2: "224k", 4: "384k", 6: "640k"}, widest="5.1", films=FILM),
}

# Sound files: the suffix picks the codec (.m4a is AAC unless codec="alac"), and the name a person reads.
FILES: dict[str, tuple[str, str]] = {
    ".wav": ("pcm", "WAV"), ".flac": ("flac", "FLAC"), ".aif": ("pcm", "AIFF"), ".aiff": ("pcm", "AIFF"),
    ".m4a": ("aac", "AAC in M4A"), ".aac": ("aac", "AAC (ADTS)"), ".mp3": ("mp3", "MP3"), ".opus": ("opus", "Opus"),
    ".ac3": ("ac3", "AC-3"), ".eac3": ("eac3", "E-AC-3"),
}


def name(codec: str | None, default: str = "AAC") -> str:
    """The name people read for a codec ("libopus" and "opus" alike)."""
    c = SOUND.get((codec or "").removeprefix("lib"))
    return c.name if c else default


def rate(codec: str, channels: int) -> str:
    return SOUND[codec].rates[channels]


def sound_args(codec: str, layout: str, *, bits: int = 24, suffix: str = "", film: bool = False,
               loudness: float | None = None) -> list[str]:
    """FFmpeg's audio options for `codec` delivering `layout`: in a film (`film=True`; PCM is 24-bit and Opus runs
    at 48 kHz, as players of films expect) or in a sound file of `suffix` with `bits` for the lossless codecs.

    AC-3 and E-AC-3 carry metadata a decoder acts on, so it is set to match the mix: the dialogue level (dialnorm)
    is `loudness` (the theme's), rounded and held to AC-3's -31 to -1, so a TV plays it at the level it was mixed
    for; and the downmix levels a decoder uses to make stereo of 5.1 are -3 dB for the centre and the surrounds
    (0.707), the ITU fold-down niveuler itself uses, instead of the encoder's -4.5 and -6 dB."""
    from . import layouts
    n = layouts.get(layout).n
    c = SOUND[codec]
    if c.rates and n not in c.rates:
        raise ValueError(f"{codec} carries at most {c.widest or '7.1'}, not {layout}")
    if codec == "pcm":
        if film:
            return ["-c:a", "pcm_s24le"]
        big = suffix in (".aif", ".aiff")
        return ["-c:a", {16: "pcm_s16", 24: "pcm_s24", 32: "pcm_f32"}[bits] + ("be" if big else "le")]
    if codec == "flac":
        if bits == 32:
            raise ValueError("FLAC holds whole numbers only: write 16 or 24 bits, or a .wav for 32-bit float")
        return ["-c:a", "flac", "-sample_fmt", "s16" if bits == 16 else "s32"] + \
            (["-bits_per_raw_sample", "24"] if bits == 24 else [])
    if codec == "alac":
        if bits == 32:
            raise ValueError("Apple Lossless holds whole numbers only: write 16 or 24 bits")
        return ["-c:a", "alac", "-sample_fmt", "s16p" if bits == 16 else "s32p"]
    if codec == "aac":
        return ["-c:a", "aac", "-b:a", rate(codec, n)]
    if codec == "mp3":
        return ["-c:a", "libmp3lame", "-b:a", rate(codec, n)]
    if codec == "opus":       # 5.1 and 7.1 need Opus's surround channel mapping (family 1)
        return ["-c:a", "libopus", "-b:a", rate(codec, n), *(["-mapping_family", "1"] if n > 2 else []),
                *(["-ar", "48000"] if film else [])]
    args = ["-c:a", codec, "-b:a", rate(codec, n)]
    if loudness is not None:
        args += ["-dialnorm", str(int(min(-1, max(-31, round(loudness)))))]
    if n > 2:
        args += ["-center_mixlev", "0.707", "-surround_mixlev", "0.707", "-dmix_mode", "2",
                 "-loro_cmixlev", "0.707", "-loro_surmixlev", "0.707"]
    return args
