# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Rendering a Timeline: sound mixed in numpy, pictures fitted and joined in FFmpeg, encoded once
(decisions D30, D33, D35, D45). Timeline.plan() and Timeline._mix() call into here."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from . import _codec, _color, _ff, _shotcache, audio, grade, text
from .notes import Note, of, without
from .plan import Plan, Step
from .theme import get


def _border_box(im: Image.Image) -> tuple[int, int, int, int] | None:
    """The picture inside a plain mount: rows and columns at the edges that are flat (little variation) and near
    black or white, as a scan or a museum photograph often has round a painting. None when there is none to cut.
    A mount is a thin edge: nothing is cut when more than 15% would go from a side or 40% of the area, so a title
    card on black, or a dark sky, is never taken for one (the credits card in the moonlight notebook was)."""
    g = np.asarray(im.convert("L").resize((max(1, im.width * 400 // max(im.size)), max(1, im.height * 400 // max(im.size)))),
                   np.float32)
    h, w = g.shape

    def plain(line):
        return line.std() < 10 and (line.mean() < 45 or line.mean() > 215)

    top = next((y for y in range(h // 4) if not plain(g[y])), h // 4)
    bottom = next((y for y in range(h // 4) if not plain(g[h - 1 - y])), h // 4)
    left = next((x for x in range(w // 4) if not plain(g[:, x])), w // 4)
    right = next((x for x in range(w // 4) if not plain(g[:, w - 1 - x])), w // 4)
    if sum(side >= 2 for side in (top, bottom, left, right)) < 3:
        return None                                  # a mount goes round the picture; a dark sky and ground do not
    if max(top, bottom) > 0.15 * h or max(left, right) > 0.15 * w or \
            (h - top - bottom) * (w - left - right) < 0.6 * h * w:
        return None
    sx, sy = im.width / w, im.height / h
    pad = 2                                          # a hair more, so no dark line survives at the edge
    return (round((left + (pad if left else 0)) * sx), round((top + (pad if top else 0)) * sy),
            round(im.width - (right + (pad if right else 0)) * sx), round(im.height - (bottom + (pad if bottom else 0)) * sy))


def _fitted_still(source, W: int, H: int, fit: str, trim: bool = False) -> Path:
    """The still, colour-corrected and shrunk to just cover (or fit inside) the W x H frame, cached. A 12 MP
    photo held at full size in a filter graph costs hundreds of MB; at frame size it costs a few (T11).
    Never enlarged here: FFmpeg's scale does that, so small pictures are not resampled twice."""
    import hashlib

    from . import _decode, cache
    src = _decode.as_png(source)
    st = Path(src).stat()
    h = hashlib.sha256(f"{Path(src).resolve()}|{st.st_size}|{st.st_mtime_ns}|{W}x{H}|{fit}|{trim}".encode()).hexdigest()[:24]
    out = cache.root() / "fitted" / f"{h}.png"
    if out.exists():
        return out
    try:
        with Image.open(src) as f:
            from PIL import ImageOps
            upright = f.getexif().get(274, 1) in (0, 1)   # no EXIF turn to make
            im: Image.Image = _color.to_srgb(ImageOps.exif_transpose(f))
            box = _border_box(im) if trim else None
            if box:
                im = im.crop(box)
            w, h_ = im.size
            r = (max if fit == "cover" else min)(W / w, H / h_)
            if r >= 1 and not box and upright:
                return Path(src)                   # already no bigger than the frame, and the right way up
            r = min(r, 1.0)
            im = im.convert("RGBA" if "A" in im.getbands() else "RGB").resize(
                (max(1, round(w * r)), max(1, round(h_ * r))), Image.Resampling.LANCZOS)
    except Exception:
        return Path(src)                           # Pillow cannot read it: let FFmpeg scale the original
    # a name of its own (two renders shrinking one photo shared ".part.png"), and a failed rename no longer means
    # the original: that changed the film on a busy Windows machine (0.1.5.1)
    from .config import settle, temp_beside
    tmp = temp_beside(out)
    im.save(tmp, "PNG")
    return settle(tmp, out)


def _exact(graph: list[str]) -> str:
    """The filter graph, with every scaler in it (those it names and those FFmpeg adds between formats) told to
    round exactly. Its fast paths may round a pixel one way or the other from run to run, so the same cut rendered
    twice could differ by a shade in one shot now and then (seen on Windows runners, 0.1.5.1); the exact ones give
    the same pixels every time, on every machine."""
    return os.environ.get("NIVEULER_DIAG_SWS", "sws_flags=accurate_rnd+full_chroma_int+bitexact;") + ";".join(graph)


def rate(fps: float):
    """The frame rate as an exact fraction: the NTSC rates (23.976, 29.97, 59.94 ...) as n*1000/1001, others
    as the nearest simple fraction."""
    from fractions import Fraction
    for n in (24, 30, 48, 60, 120):
        if abs(fps - n * 1000 / 1001) < 0.005:
            return Fraction(n * 1000, 1001)
    return Fraction(fps).limit_denominator(1001)


def time_limit(seconds: float) -> float:
    """How long FFmpeg may take for a cut this long before niveuler stops it: 5 minutes plus 30 seconds per
    second of film, so a broken input fails in minutes, not after a flat hour (review finding 7).
    NIVEULER_FFMPEG_TIMEOUT overrides it."""
    env = os.environ.get("NIVEULER_FFMPEG_TIMEOUT")
    return float(env) if env else 300.0 + 30.0 * max(0.0, seconds)


PIECE = 12        # shots per rendered piece of a long cut
ONE_GRAPH = 24    # up to this many shots render in one graph (about 90 MB per open input, T11); more go in pieces


def speaking(x: np.ndarray, sr: int, *, gap: float = 0.5) -> list[tuple[float, float]]:
    """Where a voice recording speaks, in seconds: 50 ms windows within 35 dB of its loudest stretch (and above
    -55 dBFS), joined across pauses shorter than `gap`. The song is ducked only there, so it comes back up in
    the narration's pauses (0.1.3)."""
    m = x.mean(1) if x.ndim == 2 else x
    w = max(1, int(0.05 * sr))
    k = len(m) // w
    if k == 0:
        return []
    rms = 20 * np.log10(np.sqrt((m[:k * w].reshape(k, w).astype(np.float64) ** 2).mean(1)) + 1e-9)
    on = rms > max(float(np.percentile(rms, 95)) - 35.0, -55.0)
    spans: list[tuple[float, float]] = []
    for i in np.flatnonzero(on):
        a, b = i * w / sr, (i + 1) * w / sr
        if spans and a - spans[-1][1] < gap:
            spans[-1] = (spans[-1][0], b)
        else:
            spans.append((a, b))
    return [(a, b) for a, b in spans if b - a >= 0.15]


def mix(tl, path: Path, ceiling_db: float | None = None, codec: str | None = None):
    """Mix the cut's sound into `path`; returns the bus, every clip read and placed, so a peak correction can
    limit it again without reading anything twice (`render_bus`)."""
    bus = build_bus(tl)
    render_bus(tl, bus, path, ceiling_db, codec)
    return bus


def build_bus(tl):
    """Every sound of the cut read and placed on one bus, its tracks' effects, levels and room set: everything
    before the loudness and the limiter."""
    from . import sound
    mix = sound.Mix(tl.duration)
    th = get()
    t = 0.0
    spans = []
    for i, s in enumerate(tl.shots):
        if s.sound and not s.still and not s.freeze and s.keep_pitch and s.speed != 1.0 and not s.reverse:
            try:                                     # the clip's sound stretched to its speed, pitch kept (0.1.5)
                x = audio.read(s.source, start=s.start, dur=s.seconds * s.speed, tempo=s.speed)
            except Exception:
                x = None
            if x is not None and len(x):
                mix.place(x[: int(s.seconds * mix.sr)], t, gain_db=0.0 if (tl.music is None or s.voice)
                          else th.clip_sound_db, fade_in=0.01, fade_out=0.01, label=Path(s.source).name,
                          track="dialogue" if s.voice else "clips")
            tl.notes.append(f"shot {i + 1} plays at {s.speed:g}x speed with its sound stretched to match, pitch kept")
        elif s.sound and not s.still and not s.freeze and (s.speed != 1.0 or s.reverse or s.speed_to):
            tl.notes.append(f"shot {i + 1} plays at {s.speed:g}x speed{' backwards' if s.reverse else ''}: its own sound is "
                            f"muted rather than shifted in pitch")
        elif s.sound and not s.still and not s.freeze and (tl.music is None or th.clip_sound_db is not None or s.voice):
            # a J cut starts the sound before the picture, an L cut runs it on: only as far as the clip and the
            # cut allow (0.1.3)
            lead = min(s.lead, s.start, t)
            tail = min(s.tail, max(0.0, tl._room(s)), tl.duration - t - s.seconds)
            if lead < s.lead - 0.01 or tail < s.tail - 0.01:
                tl.notes.append(f"shot {i + 1}'s sound leads by {lead:.2f} s and trails by {tail:.2f} s (asked "
                                f"{s.lead:g} and {s.tail:g}): the clip or the cut has no more")
            try:
                # a voice in a layout with a centre speaker goes there, as dialogue does in film (0.1.3)
                centre = s.voice and mix.layout.index("FC") is not None
                x = audio.read(s.source, start=s.start - lead, dur=s.seconds + lead + tail, channels=1 if centre else 2)
            except Exception:
                x = None
            if x is not None and len(x):
                gain = 0.0 if (tl.music is None or s.voice) else th.clip_sound_db
                mix.place(x, t - lead, gain_db=gain, fade_in=0.25 if lead else 0.01, fade_out=0.25 if tail else 0.01,
                          label=Path(s.source).name, track="dialogue" if s.voice else "clips")
                if s.voice:
                    spans.append((t - lead, t + s.seconds + tail))
        t += s.seconds
    for v in tl.voices:                                      # narration over the shots (0.1.3)
        if v.at >= tl.duration:
            tl.notes.append(f"the narration {Path(v.source).name} starts at {v.at:.2f} s, after the cut ends; left out")
            continue
        centre = mix.layout.index("FC") is not None
        most = tl.duration - v.at
        x = audio.read(v.source, sr=mix.sr, start=v.start, dur=most if v.seconds is None else min(v.seconds, most),
                       channels=1 if centre else 2)
        if not len(x):
            continue
        full = audio.duration(v.source) or 0.0
        asked = (full - v.start) if v.seconds is None else v.seconds
        if asked > most + 0.05:
            tl.notes.append(f"the narration {Path(v.source).name} runs {asked - most:.1f} s past the end of the cut "
                            f"and is cut off; lengthen the cut or start it earlier")
        mix.place(x, v.at, gain_db=v.gain_db, fade_in=0.01, fade_out=0.05, label=Path(v.source).name,
                  source=v.source, track="dialogue")
        spans += [(v.at + a, v.at + b) for a, b in speaking(x, mix.sr)]
    if tl.music:
        curve = None
        if spans:   # the song eases down under each voice and back up after it
            merged: list = []
            for a, b in sorted(spans):
                if merged and a - merged[-1][1] < 2 * th.duck_ramp:
                    merged[-1] = (merged[-1][0], max(merged[-1][1], b))   # a span inside another
                else:
                    merged.append((a, b))
            ts, dbs = [0.0], [0.0]
            for a, b in merged:
                r = th.duck_ramp
                ts += [max(ts[-1], a - r), max(ts[-1], a), b, b + r]
                dbs += [0.0, th.duck_db, th.duck_db, 0.0]
            curve = (ts, dbs)
        # the main song, then each further song (0.1.4): each plays until the next has crossfaded in
        songs = [tl.music, *[s for s in tl.songs if s.at < tl.duration]]
        for s in tl.songs:
            if s.at >= tl.duration:
                tl.notes.append(f"the song {Path(s.source).name} comes in at {s.at:.2f} s, after the cut ends; left out")
        first_lufs = None
        for i, s in enumerate(songs):
            nxt = songs[i + 1] if i + 1 < len(songs) else None
            begin = 0.0 if i == 0 else s.at
            end = min(tl.duration, nxt.at + nxt.fade) if nxt else tl.duration
            x = audio.read(s.source, start=s.start, dur=max(0.01, end - begin))
            if len(x) / audio.SR < end - begin - 0.05:
                tl.notes.append(f"the song {Path(s.source).name} runs out {end - begin - len(x) / audio.SR:.1f} s "
                                f"before {'the next song' if nxt else 'the end of the cut'}")
            gain = s.gain_db
            if len(x) > audio.SR:                   # each further song at the first one's loudness (Gene, 0.1.4)
                lufs = audio.loudness(x)["integrated_lufs"]
                if i == 0:
                    first_lufs = lufs
                elif getattr(s, "match", True) and lufs is not None and first_lufs is not None:
                    lift = max(-12.0, min(12.0, first_lufs - lufs))
                    gain += lift
                    if abs(lift) >= 0.5:
                        tl.notes.append(f"the song {Path(s.source).name} {'brought up' if lift > 0 else 'taken down'} "
                                        f"{abs(lift):.1f} dB to the first song's loudness ({first_lufs:.1f} LUFS); "
                                        f"song(..., match=False) leaves it as recorded")
            out = nxt.fade if nxt else min(th.song_fade, tl.duration / 4)
            own = None if curve is None else ([c - begin for c in curve[0]], curve[1])
            mix.place(x, begin, gain_db=gain, fade_in=s.fade if i else 0.0, fade_out=out, curve=own,
                      label=Path(s.source).name, track="music")
    for c in tl.cues:                                        # sound effects on the cut (0.1.3)
        pan = c.pan if c.pan is not None else tl.tracks.get(c.track, {}).get("pan")   # the track's place (0.1.4)
        pan = pan if pan is None or isinstance(pan, (int, float, str)) else (pan[0], pan[1])
        from ._probe import av_fields
        own = av_fields(Path(c.source)).get("channels") or 2
        x = audio.read(c.source, sr=mix.sr, dur=None if c.seconds is None else c.offset + c.seconds,
                       **({"channels": min(int(own), 8)} if pan is not None else {"layout": mix.layout.name}))
        # read in its own channels: a mono effect panned stays at its level, a 5.1 one unpanned keeps its speakers
        end = c.at - c.offset + len(x) / mix.sr
        if end > tl.duration + 0.05:
            tl.notes.append(f"the sound {Path(c.source).name} at {c.at:.2f} s runs {end - tl.duration:.1f} s past the "
                            f"end of the cut and is cut off; move it earlier, shorten it (seconds=) or lengthen the cut")
        try:
            mix.place(x, c.at - c.offset, gain_db=c.gain_db, fade_out=0.05, label=Path(c.source).stem,
                      source=c.credit or c.source, licence=c.licence, track=c.track, pan=pan)
        except ValueError:
            tl.notes.append(f"the sound {Path(c.source).name} at {c.at:.2f} s falls outside the cut; left out")
    fx = {k: list(v) for k, v in (("dialogue", get().dialogue_effects), ("music", get().music_effects)) if v}
    fx.update(tl.sound_effects)                              # the timeline's own choice wins over the theme's
    for track, names in fx.items():                          # named nl.dsp settings on the cut's tracks (0.1.3)
        if names and track in mix.tracks:
            mix.track(track, effects=names)
    for track, (ts, gs) in tl.levels.items():                # volume automation on the cut's tracks (0.1.3)
        if track in mix.tracks:
            mix.track(track, automation=(ts, gs))
    for track, s in tl.tracks.items():                       # each track's volume, mute, solo and bus (0.1.4)
        mix.track(track, gain_db=s.get("gain_db"), mute=s.get("mute"), solo=s.get("solo"), bus=s.get("bus"))
    if tl.ambience:                                          # a room in the rear speakers (0.1.3)
        a = tl.ambience
        if not mix.room(a["level_db"], room=a["room"], tracks=a["tracks"]):
            tl.notes.append(f"the room was left out: a {mix.layout.name} mix has no rear speakers to put it in")
    return mix


def render_bus(tl, mix, path: Path, ceiling_db: float | None = None, codec: str | None = None) -> None:
    """Set the bus's loudness and limit its peaks under `ceiling_db`, and write it to `path`."""
    th = get()
    why = ""
    if ceiling_db is not None and ceiling_db < th.ceiling_db:   # the lossy margin, explained (newcomer test 13)
        name = _codec.name(codec)
        why = f" ({th.ceiling_db:.0f} dB, less 1 dB because {name} can push peaks up that much)"
    done = mix.render(ceiling_db=ceiling_db, codec=codec, ceiling_why=why)
    tl.mixed = done                                   # kept for tl.stems_plan(): the parts of what was just heard
    tl.notes += list(done.notes)
    written = done.write_plan(path, overwrite=True)
    written.apply()
    tl.notes += [n for n in written.notes if n not in tl.notes]


def plan(tl, output, *, overwrite: bool = False, draft: bool = False) -> Plan:
    """Plan rendering the cut: every shot fitted to the frame (theme.fit), titles faded in and out,
    sound mixed at the theme loudness, all encoded once into .mov (ProRes), .mp4, .mkv, .webm, .gif or .webp,
    or the sound alone into a sound file. `draft=True` renders small and fast to look at, unchecked (0.1.3)."""
    if not tl.shots:
        raise ValueError("the timeline has no shots: add() some first")
    from .effects import ANIMATED, _encoder, video_codec
    out = Path(output).expanduser().resolve()
    if out.suffix.lower() in audio.OUT_FORMATS:          # the cut's sound alone: a mix to hand on (0.1.3)
        return _sound_only(tl, out, overwrite)
    if out.suffix.lower() in (".otio", ".edl"):          # an editor's timeline, not a film (found making the Indo-Gothic film)
        raise ValueError(f"an editor's timeline is written by tl.to_{out.suffix[1:].lower()}({out.name!r}), "
                         "pointing at the original files; plan() and export() write films")
    if out.suffix.lower() not in (".mov", ".mp4", ".m4v", ".mkv", ".webm", ".gif", ".webp"):   # refused when planning (0.1.1)
        raise ValueError(f"a cut is written to .mp4, .mov (ProRes master), .mkv (lossless), .webm, .gif or .webp, or "
                         f"its sound alone to {', '.join(audio.OUT_FORMATS)}; not "
                         f"{out.suffix or 'a name without an extension'!r}")
    if draft and out.suffix.lower() not in (".mp4", ".m4v", ".mov", ".mkv"):
        raise ValueError("a draft is written to .mp4, .mov or .mkv")
    _color.check_convertible([s.source for s in tl.shots if not s.still and not s.lut]   # HDR that this FFmpeg
                             + [x.source for x in tl.layers if not x.still])         # cannot convert (0.1.5)
    animated = out.suffix.lower() in ANIMATED
    if not draft:
        video_codec(out)                              # refused now if the file cannot carry it (0.1.3)
    codec = audio_codec(out) if not animated else "none"   # refused now if the file cannot carry it (0.1.3)
    W, H = tl.size
    scale = 1.0
    if draft:                                         # a third of the pixels on each side, at most 640 wide or tall
        scale = min(1.0, 640 / max(W, H))
        W, H = max(16, int(W * scale) // 2 * 2), max(16, int(H * scale) // 2 * 2)
    F = tl.fps
    if animated and F > 15:                           # GIF and WebP grow with every frame: 15 a second is plenty
        F = 15.0
    fit = get().fit
    focus = {i: _focus(s) for i, s in enumerate(tl.shots)} if fit == "smart" else {}
    n = len(tl.shots)
    cuts = tl.cuts()
    starts = [0.0] + cuts
    fr = rate(F)
    R = f"{fr.numerator}/{fr.denominator}"          # the exact rate, e.g. 24000/1001 for 23.976 (review finding 12)
    tb = f"settb={fr.denominator}/{fr.numerator}"   # one clock for every stream: xfade insists on it

    def picture(lo: int, hi: int):
        """FFmpeg inputs and graph joining shots lo..hi-1 into [base], timed from shot lo's start."""
        ins, g, t0 = [], [], starts[lo]
        for j, i in enumerate(range(lo, hi)):
            s = tl.shots[i]
            pre = tl.dissolves.get(i, 0.0) / 2 if i > lo else 0.0          # dissolve into this shot
            post = tl.dissolves.get(i + 1, 0.0) / 2 if i + 1 < hi else 0.0  # dissolve out of it
            if post:
                # one spare frame past the dissolve, which xfade drops: had this shot ended exactly as the dissolve
                # does, xfade would learn the transition is over from the shot's end, and FFmpeg's threads deliver
                # that end before or after the last frames, so the same cut rendered twice could differ in a byte
                # now and then (seen on Windows, 1 render in about 15)
                post += 1 / float(fr)
            length = s.seconds + pre + post
            pad_head = pad_tail = 0.0
            if s.still:
                ins += ["-loop", "1", "-framerate", R, "-t", f"{length:.4f}", "-i",
                        str(_fitted_still(s.source, W, H, "cover" if fit == "smart" else fit, get().trim_borders))]
            elif s.freeze:                                  # one frame, held: a clone of it for the whole length
                ins += ["-ss", f"{s.start:.4f}", "-t", f"{2 / float(fr):.4f}", "-i", s.source]
                pad_tail = length
            elif s.speed != 1.0 or s.reverse or s.speed_to:
                # source time runs `speed` times as fast; dissolve handles are taken from the clip too, scaled the
                # same way, and held frames make up what it lacks (0.1.5). A ramp takes no handles: held frames only
                k = (s.speed + s.speed_to) / 2 if s.speed_to else s.speed
                head = 0.0 if s.speed_to else min(pre * k, s.start)
                pad_head = pre - head / k
                post_src = 0.0 if s.speed_to else min(post * k, tl._room(s, scaled=False))
                pad_tail = post - post_src / k
                ins += ["-ss", f"{s.start - head:.4f}", "-t", f"{(s.seconds * k) + head + post_src:.4f}", "-i", s.source]
            else:
                head = min(pre, s.start)
                pad_head = pre - head                       # not enough clip before: hold the first frame
                pad_tail = max(0.0, post - tl._room(s))   # not enough after: hold the last frame
                ins += ["-ss", f"{s.start - head:.4f}", "-t", f"{s.seconds + head + post - pad_tail:.4f}", "-i", s.source]
            if fit == "cover":
                shape = f"scale={W}:{H}:force_original_aspect_ratio=increase:{_color.to709()},crop={W}:{H}"
            elif fit == "smart":
                # cover, but the crop keeps the picture's subject (a face, text, the busiest detail) in frame
                # instead of its middle: reframing a 16:9 shot for 9:16 (0.1.3)
                fx, fy = focus[i]
                shape = (f"scale={W}:{H}:force_original_aspect_ratio=increase:{_color.to709()},"
                         f"crop={W}:{H}:'max(0,min(iw-ow,{fx:.4f}*iw-ow/2))':'max(0,min(ih-oh,{fy:.4f}*ih-oh/2))'")
            elif fit == "blur":
                # the whole picture, sharp, over a darker blurred copy of itself filling the frame; the copy is
                # blurred at a quarter of the size, which looks the same and costs a sixteenth (0.1.2)
                qw, qh = max(2, W // 4 // 2 * 2), max(2, H // 4 // 2 * 2)
                shape = (f"split=2[f{j}][b{j}];[b{j}]scale={qw}:{qh}:force_original_aspect_ratio=increase:{_color.to709()},"
                         f"crop={qw}:{qh},gblur=sigma={max(8, qw // 12)},scale={W}:{H},eq=brightness=-0.12:saturation=0.85[g{j}];"
                         f"[f{j}]scale={W}:{H}:force_original_aspect_ratio=decrease:{_color.to709()}[h{j}];"
                         f"[g{j}][h{j}]overlay=(W-w)/2:(H-h)/2")
            else:
                shape = f"scale={W}:{H}:force_original_aspect_ratio=decrease:{_color.to709()},pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black"
            if s.still and get().still_motion == "push":
                # a slow push-in: the frame grows 6% over the shot, resampled every frame from a corner-to-corner
                # map, so it moves by fractions of a pixel. Scaled to whole even sizes and cropped, it stepped 2
                # pixels every few frames: a judder on fine engraving, and a step beside a cut read as a flash
                # (Indo-Gothic film, 0.1.4)
                e = f"(1-1/(1+0.06*in/{max(1.0, length * float(fr)):.4f}))/2"
                shape += (f",perspective=x0='W*{e}':y0='H*{e}':x1='W-W*{e}':y1='H*{e}':x2='W*{e}':y2='H-H*{e}':"
                          f"x3='W-W*{e}':y3='H-H*{e}':interpolation=cubic:eval=frame")
            if s.lut and s.lut_fade > 0:                # a look going in over a count, from the one before (0.1.5)
                into = grade.lut_filter(grade.shot_lut(s.lut))
                out_of = grade.lut_filter(grade.shot_lut(s.lut_from)) if s.lut_from else "format=gbrp16le"
                k = f"min(1,T/{s.lut_fade:.4f})"
                shape = (f"setpts=PTS-STARTPTS,split=2[la{j}][lb{j}];[la{j}]{out_of}[lc{j}];[lb{j}]{into}[ld{j}];"
                         f"[lc{j}][ld{j}]blend=all_expr='A*(1-{k})+B*{k}',{_color.TAG_FRAMES},{shape}")
            elif s.lut:                                 # the shot's own LUT first, on the source as it is (0.1.3)
                shape = f"{grade.lut_filter(grade.shot_lut(s.lut))},{shape}"
            if not s.still and not s.freeze and s.speed_to and not s.reverse:
                # a ramp from speed a to b over the shot's L seconds: the clip time u = a t + (b - a) t^2 / 2L, so the
                # film time of clip time u is t = (sqrt(a^2 + 2 (b - a) u / L) - a) / ((b - a) / L) (0.1.5)
                a, b, L = s.speed, s.speed_to, s.seconds
                if abs(b - a) < 1e-6:
                    shape = f"setpts=(PTS-STARTPTS)/{a:.6g},{shape}"
                else:
                    c = (b - a) / L
                    shape = (f"setpts='(sqrt({a * a:.6g}+2*{c:.6g}*(PTS-STARTPTS)*TB)-{a:.6g})/{c:.6g}/TB',"
                             f"{shape}")
            elif not s.still and not s.freeze and (s.speed != 1.0 or s.reverse):
                shape = ("reverse," if s.reverse else "") + f"setpts=(PTS-STARTPTS)/{s.speed:.6g},{shape}"
            if s.freeze:
                shape = f"trim=end_frame=1,{shape}"
            hold = ""
            if pad_head > 0 or pad_tail > 0:
                hold = f",tpad=start_duration={pad_head:.4f}:start_mode=clone:stop_duration={pad_tail:.4f}:stop_mode=clone"
            g.append(f"[{j}:v]{shape},setsar=1,fps={R},format=yuv444p,{_color.TAG_FRAMES}{hold},trim=duration={length:.4f},"
                     f"setpts=PTS-STARTPTS,{tb}[v{j}]")
        m = hi - lo
        acc = "v0"
        for j in range(1, m):
            i = lo + j
            d = tl.dissolves.get(i)
            nxt = f"j{j}" if j < m - 1 else "base"
            if d:
                g.append(f"[{acc}][v{j}]xfade=transition=fade:duration={d:.4f}:offset={cuts[i - 1] - t0 - d / 2:.4f},{tb}[{nxt}]")
            else:
                g.append(f"[{acc}][v{j}]concat=n=2:v=1:a=0,{tb}[{nxt}]")
            acc = nxt
        if m == 1:
            g.append("[v0]null[base]")
        return ins, g

    # long cuts are rendered in pieces (split only at hard cuts) so only a few inputs are open at once:
    # 40 shots in one graph peaked at 3.6 GB, in the kept pieces of 12 at 1.7 GB (T11). Pieces are lossless: still one lossy encode.
    # A piece ends where a shot of its own says it may (after at least a third of PIECE shots, at most PIECE), so an
    # inserted or removed shot moves only the pieces round it and the rest come from the shot cache (0.1.4)
    pieces, lo = [], 0
    least = max(1, PIECE // 3)
    may_end = [_shotcache.boundary(Path(s.source).name, s.start, s.seconds, s.still, least) for s in tl.shots] \
        if n > ONE_GRAPH else []
    while lo < n:
        if n <= ONE_GRAPH:
            hi = n
        else:
            hi = lo + 1
            while hi < n and hi - lo < PIECE and not (hi - lo >= least and may_end[hi - 1] and not tl.dissolves.get(hi)):
                hi += 1
        while hi < n and hi > lo + 1 and tl.dissolves.get(hi):    # never split inside a dissolve
            hi -= 1
        pieces.append((lo, hi))
        lo = hi
    use_cache = len(pieces) > 1 and get().shot_cache and not draft
    if len(pieces) == 1:
        inputs, graph = picture(0, n)
    else:
        inputs = ["-f", "concat", "-safe", "0", "-i", "@PIECES@"]
        graph = [f"[0:v]setpts=PTS-STARTPTS,{tb}[base]"]
    last, k = "base", (n if len(pieces) == 1 else 1)
    from . import _layers
    for j, lay in enumerate(tl.layers):               # picture layers, bottom first, graded with the picture (0.1.4)
        if lay.at >= tl.duration:
            continue
        lins, lg, last = _layers.graph(lay, j, k, last, (W, H), R, float(fr), tl.duration)
        inputs += lins
        graph += lg
        k += 1
    look, shape_bars = tl._grading()
    bar_notes = []
    if shape_bars:
        bt, bs = grade.bars((W, H), shape_bars)
        covered = 1 - (H - 2 * bt) * (W - 2 * bs) / (W * H)
        if covered > 0.4 and tl.bars is None:      # the theme's or a recipe's bars, in a frame they don't suit
            bar_notes.append(f"the theme's {shape_bars} letterbox would cover {covered:.0%} of this {W}x{H} frame, so "
                             f'it was left off; tl.letterbox("{shape_bars}") puts it back')
            shape_bars = None
        elif covered > 0.4:                        # e.g. scope bars in a vertical frame, asked for by name (0.1.3)
            bar_notes.append(f"the {shape_bars} letterbox covers {covered:.0%} of this {W}x{H} frame; "
                             f'tl.letterbox("none") drops it')
    if look is not None or shape_bars:                  # the grade and bars on the picture, under the titles (0.1.3)
        steps = []
        if look is not None:
            steps += [grade.lut_filter(look.cube_file()), "scale=out_color_matrix=bt709:out_range=tv,format=yuv444p"]
        if shape_bars:
            steps.append(grade.letterbox_filter((W, H), shape_bars))
        graph.append(f"[{last}]{','.join(steps)},{_color.TAG_FRAMES}[graded]")
        last = "graded"
    cards = []
    titles, title_notes = tl._fitted_titles()
    for j, ti in enumerate(titles):
        opts = dict(ti.options)
        if scale != 1.0 and opts.get("size"):
            opts["size"] = max(8, int(opts["size"] * scale))
        img = text.card(ti.words, frame=(W, H), **opts)
        png = text.save_card(img)
        cards.append(png)
        inputs += ["-loop", "1", "-framerate", R, "-t", f"{tl.duration:.4f}", "-i", str(png)]
        fade = min(get().fade, ti.seconds / 3)
        end = ti.at + ti.seconds
        graph.append(f"[{k}:v]format=rgba,fade=t=in:st={ti.at}:d={fade}:alpha=1,"
                     f"fade=t=out:st={end - fade}:d={fade}:alpha=1[t{j}]")
        graph.append(f"[{last}][t{j}]overlay=0:0:enable='between(t,{ti.at},{end})':format=auto[o{j}]")
        last, k = f"o{j}", k + 1
    caption_list = None
    if tl.captions:                                   # the narration's captions, one stream of cards (0.1.3)
        caption_list = _captions(tl, (W, H))
        inputs += ["-f", "concat", "-safe", "0", "-i", "@CAPTIONS@"]
        graph.append(f"[{k}:v]format=rgba[caps]")
        graph.append(f"[{last}][caps]overlay=0:0:format=auto:eof_action=pass:shortest=0[capd]")
        last, k = "capd", k + 1
    pf = min(get().picture_fade, tl.duration / 4)
    if pf > 0:   # up from black and down to black, titles with it, as a film opens and closes (0.1.2)
        graph.append(f"[{last}]fade=t=in:st=0:d={pf:.3f},fade=t=out:st={tl.duration - pf:.3f}:d={pf:.3f}[ends]")
        last = "ends"
    if animated:                                      # one palette for the whole film: GIF has 256 colours
        if out.suffix.lower() == ".gif":
            graph.append(f"[{last}]split[gp][gu];[gp]palettegen=stats_mode=diff[pal];[gu][pal]paletteuse=dither=sierra2_4a[anim]")
        else:
            graph.append(f"[{last}]format=yuva420p[anim]")
        last = "anim"
    has_sound = (tl.music is not None or any(s.sound for s in tl.shots) or bool(tl.cues) or bool(tl.voices)) \
        and not animated
    ends = tl._song_runs_out()
    tl.notes = list(getattr(tl, "_kept", [])) + ([ends[1]] if ends else []) + [f"shot {j} shows the same picture as shot {i} ({Path(tl.shots[j - 1].source).name} and "
                  f"{Path(tl.shots[i - 1].source).name})" for i, j in tl.repeats()] + title_notes
    tl.notes += bar_notes
    tl.notes += _layers.notes(tl.layers, tl.size, tl.duration) + _layers.placement_notes(tl, tl.size)
    if tl.disclosure is not None and not any(s.id == "disclosure" for s in tl.shots):
        # the card itself taken out (remove, or an agent's cut without it) while its lines still matched (review)
        tl.notes.append(Note("the end card from tl.disclose() is no longer in the cut, though this cut has made "
                             "material to declare: call tl.disclose() again", "disclose.missing"))
    elif tl.disclosure is not None and tl._not_filmed(tl.disclosure["extra"]) != tl.disclosure["lines"]:
        tl.notes.append(Note("the cut has changed since tl.disclose(): its end card no longer lists everything "
                             "made; call tl.disclose() again", "disclose.stale"))
    elif tl.disclosure is None and tl._not_filmed():
        tl.notes.append(Note("this cut has made sounds or picture layers and no end card saying so: "
                             "tl.disclose() adds one", "disclose.missing"))
    tl.notes[:] = list(dict.fromkeys(tl.notes))   # a note kept while building and found again here is said once;
    # in place, so what tl.accept held back a line above stays in tl.silenced (audit, 0.1.4: it had vanished)
    plan = Plan(f"render a {tl.duration:.1f} s cut of {n} shots to {out.name}", overwrite=overwrite)

    def run():
        with tempfile.TemporaryDirectory(prefix="niveuler-cut-") as tmp:
            ins = list(inputs)
            if len(pieces) > 1:
                files, reused = [], []
                for q, (a, b) in enumerate(pieces):
                    pin, pg = picture(a, b)
                    dur = starts[b] - starts[a] if b < n else tl.duration - starts[a]
                    settings = ["-map", "[base]", "-c:v", "ffv1", "-level", "3", "-slices", "24", "-threads", "0",
                                "-pix_fmt", "yuv444p", "-r", R, "-t", f"{dur:.4f}", "-an"]
                    key = _shotcache.fingerprint(pin, pg, settings) if use_cache else ""
                    kept = _shotcache.find(key) if use_cache else None
                    if kept is not None:                 # rendered before from the very same command (0.1.4)
                        files.append(kept)
                        reused.append((a, b))
                        continue
                    if use_cache:
                        seg, final = _shotcache.slot(key)
                    else:
                        seg = Path(tmp) / f"piece{q:03d}.mkv"
                    try:
                        r = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *pin, "-filter_complex", _exact(pg),
                                     *settings, str(seg)], capture_output=True, text=True, timeout=time_limit(dur))
                        if r.returncode != 0:
                            raise RuntimeError(_ff.explain(f"FFmpeg could not render shots {a + 1} to {b}", r.stderr, tail=400))
                        if use_cache:
                            seg = _shotcache.keep(seg, final)
                    except BaseException:
                        if use_cache:
                            seg.unlink(missing_ok=True)
                        raise
                    files.append(seg)
                if reused:
                    shots = sum(b - a for a, b in reused)
                    tl.notes.append(Note(f"{shots} of {n} shots came from the shot cache ({len(reused)} of "
                                         f"{len(pieces)} pieces); nl.set_theme(shot_cache=False) renders every one "
                                         f"again", "render.shot_cache", shots=shots, of=n, pieces=len(reused)))
                lst = Path(tmp) / "pieces.txt"
                lst.write_text(_ff.concat_list(files), encoding="utf-8")
                ins[ins.index("@PIECES@")] = str(lst)
            if caption_list is not None:
                cl = Path(tmp) / "captions.txt"
                cl.write_text(caption_list, encoding="utf-8")
                ins[ins.index("@CAPTIONS@")] = str(cl)
            cmd = ["ffmpeg", "-v", "error", "-nostdin", "-y", *ins]
            maps = ["-map", f"[{last}]"]
            if has_sound:
                wav = Path(tmp) / "mix.wav"
                lossy = codec != "pcm"
                # AAC and AC-3 overshoot peaks, often by about 1 dB, so lossy files get that much more headroom;
                # transient-heavy music can overshoot further, which _hold_aac_peaks measures and corrects after the
                # encode (0.1.2). The mix comes back in the layout delivered (folded down when it must be, 0.1.3).
                bus = mix(tl, wav, get().ceiling_db - 1.0 if lossy else None, codec=codec)
                cmd += ["-i", str(wav)]
                maps += ["-map", f"{k}:a"]
                acodec = audio_args(codec, tl.mixed.layout)
            else:
                acodec = ["-an"]
            venc = _encoder(out, draft=draft)              # before the temporary file exists (newcomer test 6)
            from .config import new_temp  # a name no other render or file uses (review finding 16)
            part = new_temp(out.parent, f".{out.stem}.", ".part" + out.suffix)
            cmd += ["-filter_complex", _exact(graph), *maps, *venc, *acodec, "-r", R,
                    "-t", f"{tl.duration:.4f}", str(part)]
            try:
                r = _ff.run(cmd, capture_output=True, text=True, timeout=time_limit(tl.duration))
            except BaseException:
                part.unlink(missing_ok=True)
                raise
            if r.returncode != 0:
                part.unlink(missing_ok=True)
                raise RuntimeError(_ff.explain("FFmpeg could not render the cut", r.stderr, tail=500))
            if has_sound and codec != "pcm" and not draft:
                try:
                    # a correction limits the same bus again, lower: nothing is read or placed twice (0.1.4)
                    _hold_aac_peaks(tl, part, wav, venc_copy=["-c:v", "copy"], acodec=acodec,
                                    remix=lambda c: render_bus(tl, bus, wav, c, codec=codec),
                                    mixed_at=get().ceiling_db - 1.0)
                except BaseException:
                    part.unlink(missing_ok=True)
                    raise
            from . import _cues
            marks = _cues.chapters(tl) if out.suffix.lower() in _cues.CHAPTER_SUFFIXES else []
            if marks:                                # chapter cues as markers in the file, stream-copied (0.1.5)
                _cues.write_chapters(part, marks, tl.duration)
                tl.notes.append(f"{len(marks)} chapter cues written into the file as chapter markers")
            part.replace(out)
            if use_cache and len(pieces) > 1:
                _shotcache.trim(keep=files)          # only now: the film no longer reads its pieces
        if draft:
            tl.notes.append(f"a draft at {W}x{H}, encoded fast and not checked: render without draft=True for the "
                            f"film itself")
            return
        plan.check = tl.check(out)   # the finished file, judged like any film
        said = bool(of(tl.notes, "mix.quiet", "mix.dynamics"))  # the mixer already explained a quiet film
        for r in plan.check.problems.itertuples():
            if r.kind == "loudness" and said:
                continue
            whole = r.start_s <= 0.05 and r.end_s >= tl.duration - 0.1
            tl.notes.append(f"the finished file: {r.kind}{'' if whole else f' at {r.start_s:.2f} s'}: {r.detail}")

    how = f"in {len(pieces)} lossless pieces, " if len(pieces) > 1 else ""
    what = f"a {W}x{H} draft" if draft else f"{out.suffix}"
    plan.steps.append(Step(f"mix sound at {get().loudness} LUFS, fit {n} shots ({fit}) {how}{len(titles)} titles, "
                           f"encode once to {what}", [str(out)], est_seconds=tl.duration * (0.3 if draft else 1.2),
                           run=run))
    plan.notes = tl.notes            # the same list: notes the check adds after apply() show too
    return plan


def _sound_only(tl, out: Path, overwrite: bool) -> Plan:
    """The cut's sound as one file (.wav, .flac, .aif, .m4a, .aac, .mp3, .opus, .ac3, .eac3), mixed as the film's
    would be: the song, clips, voices and sound effects at the theme's loudness, in the theme's layout (folded down
    when the format carries fewer channels), a lossy file's peaks measured after encoding (0.1.3)."""
    has_sound = tl.music is not None or any(s.sound for s in tl.shots) or bool(tl.cues) or bool(tl.voices)
    if not has_sound:
        raise ValueError("this cut has no sound to write: add a song, a voice, clips with sound or sound effects")
    c = audio.format_codec(out)
    lossy = out.suffix.lower() in audio.LOSSY
    plan = Plan(f"write the {tl.duration:.1f} s cut's sound to {out.name}", overwrite=overwrite)

    def run():
        tl.notes[:] = list(getattr(tl, "_kept", []))       # in place: plan.notes is this same list
        tl._mix(out, get().ceiling_db - 1.0 if lossy else None, codec=c)
        from . import critique
        plan.check = critique.review(out)

    plan.steps.append(Step(f"mix sound at {get().loudness} LUFS into {audio.OUT_FORMATS[out.suffix.lower()]}",
                           [str(out)], est_seconds=tl.duration * 0.2, run=run))
    plan.notes = tl.notes
    return plan


def _captions(tl, frame: tuple[int, int]) -> str:
    """The narration's captions as one concat list of full-frame cards and transparent gaps, each for its exact
    length (as text.burn_plan does), drawn above the safe area's foot."""
    from PIL import Image
    W, H = frame
    size = max(16, int(min(W, H) * 0.05))
    x0, _, x1, y1 = text.safe_box(frame)
    blank = text.save_card(Image.new("RGBA", (W, H), (0, 0, 0, 0)))
    entries: list = []
    t = 0.0
    cues = sorted(c for c in tl.captions if c[0] < tl.duration)
    for k, (a, b, words) in enumerate(cues):
        b = min(b, cues[k + 1][0], tl.duration) if k + 1 < len(cues) else min(b, tl.duration)
        if b - max(a, t) <= 0.0005:
            continue
        img = text.render(words, size=size, color=get().title_color, width=int((x1 - x0) * 0.9),
                          outline=max(2, size // 14), shadow=0.5)
        card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        card.alpha_composite(img, (x0 + (x1 - x0 - img.width) // 2, max(0, y1 - int(H * 0.06) - img.height)))
        if a - t > 0.0005:
            entries.append((blank, a - t))
        entries.append((text.save_card(card), b - max(a, t)))
        t = b
    entries += [(blank, max(1.0, tl.duration - t + 1.0)), blank]
    return _ff.concat_list(entries)


def _focus(s) -> tuple[float, float]:
    """Where a shot's subject is, as fractions of its width and height: picture.focus on the still, or on three
    frames of the clip's stretch averaged (0.1.3)."""
    from . import picture
    if s.still:
        return picture.focus(s.source)
    pts = [picture.focus(s.source, at=s.start + s.seconds * f) for f in (0.2, 0.5, 0.8)]
    return (sum(p[0] for p in pts) / 3, sum(p[1] for p in pts) / 3)


def aac_rate(layout: str | None = None) -> str:
    """AAC bit rate for a layout (the theme's unless given), from the codec table."""
    from . import layouts
    return _codec.rate("aac", layouts.get(layout or get().channels).n)


# Read from the one codec table (0.1.4).
AC3_RATES = {c: _codec.SOUND[c].rates for c in ("ac3", "eac3")}
CODEC_CONTAINERS = {c: k.films for c, k in _codec.SOUND.items() if k.films}


def audio_codec(out: Path) -> str:
    """The theme's audio codec for a file: "auto" is AAC in .mp4 and PCM (24-bit) in .mov and .mkv, as before
    0.1.3. A codec the file cannot carry (PCM in .mp4) is refused when planning, not mid-encode."""
    c = get().audio_codec
    suffix = out.suffix.lower()
    if c == "auto":
        return "aac" if suffix in (".mp4", ".m4v") else "opus" if suffix == ".webm" else "pcm"
    if suffix not in CODEC_CONTAINERS[c]:
        raise ValueError(f"a {suffix} file cannot carry {c} sound; use {', '.join(CODEC_CONTAINERS[c])}, or "
                         f"another audio_codec")
    return c


def audio_args(codec: str, layout: str) -> list[str]:
    """FFmpeg's audio options for a film's sound: the codec table's (`_codec.sound_args`), with the theme's
    loudness as AC-3's dialogue level."""
    return _codec.sound_args(codec, layout, film=True, loudness=get().loudness)


def _aac_true_peak(path: Path) -> float | None:
    """The finished file's true peak in dBTP, measured on its decoded sound as the critic measures it."""
    r = _ff.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0", "-af", "ebur128=peak=true",
                 "-f", "null", "-"], capture_output=True, text=True)
    return _ff.ebur128(r.stderr, silence_as_none=False)["Peak"]


def _hold_aac_peaks(tl, part: Path, wav: Path, *, venc_copy: list[str], remix=None, mixed_at: float | None = None,
                    tries: int = 4, acodec: list[str] | None = None) -> None:
    """Measure after encoding, then correct: AAC can push peaks of transient-heavy music 1.5 dB or more past the
    mix (the explainer's song went to -0.3 dBTP from a -2 dBTP mix). When the encoded file is over the theme's
    ceiling, the limiter runs again that much lower (`remix`), so only the peaks come down and the loudness holds,
    and only the sound is encoded again; the picture is copied untouched, so the video is still encoded once.
    Without `remix` the whole sound is lowered instead. Every correction is measured again: AAC encoders differ
    (Linux's FFmpeg overshot more than macOS's), so one pass is not assumed to be enough."""
    ceiling = get().ceiling_db
    lowered = 0.0
    acodec = acodec or ["-c:a", "aac", "-b:a", aac_rate()]
    name = _codec.name(acodec[1])
    tp = _aac_true_peak(part)
    for _ in range(tries):
        if tp is None or tp <= ceiling:
            break
        lowered += tp - ceiling + 0.2
        if remix is not None and mixed_at is not None:
            tl.notes[:] = without(tl.notes, "mix.limited", "mix.held", "mix.fold_down", "mix.quiet")  # the new mix's
            remix(mixed_at - lowered)                       # the limiter, that much lower: peaks only
            af = []
        else:
            af = ["-af", f"volume=-{lowered:.2f}dB"]
        fixed = part.with_name(part.name + ".peaks" + part.suffix)
        r = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(part), "-i", str(wav),
                     "-map", "0:v:0", "-map", "1:a:0", *venc_copy, *af,
                     *acodec, *(["-movflags", "+faststart"] if part.suffix.lower() in (".mp4", ".m4v", ".mov")
                                else []), str(fixed)],
                    capture_output=True, text=True)
        if r.returncode != 0:
            fixed.unlink(missing_ok=True)
            raise RuntimeError(_ff.explain("FFmpeg could not lower the sound's peaks", r.stderr, tail=300))
        fixed.replace(part)
        tp = _aac_true_peak(part)
        tl.notes[:] = list(dict.fromkeys(tl.notes))      # a remix says its lead, narration and room notes again
    if tp is not None and tp > ceiling:
        tl.notes.append(f"{name} still peaks at {tp:.1f} dBTP after {tries} corrections, over the {ceiling:.0f} dBTP "
                        f"ceiling: lower the theme's ceiling_db or loudness for this song")
    if lowered:
        how = "its peaks limited" if remix is not None else "the sound lowered"
        tl.notes.append(f"{name} pushed the peaks over {ceiling:.0f} dBTP, so {how} {lowered:.1f} dB more and the "
                        f"sound encoded again (the picture was copied, not encoded again)")
