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

from . import _color, _ff, audio, grade, text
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
            im: Image.Image = _color.to_srgb(ImageOps.exif_transpose(f))
            box = _border_box(im) if trim else None
            if box:
                im = im.crop(box)
            w, h_ = im.size
            r = (max if fit == "cover" else min)(W / w, H / h_)
            if r >= 1 and not box:
                return Path(src)                   # already no bigger than the frame
            r = min(r, 1.0)
            im = im.convert("RGBA" if "A" in im.getbands() else "RGB").resize(
                (max(1, round(w * r)), max(1, round(h_ * r))), Image.Resampling.LANCZOS)
            out.parent.mkdir(parents=True, exist_ok=True)
            tmp = out.with_suffix(".part.png")
            im.save(tmp)
            tmp.replace(out)
            return out
    except Exception:
        return Path(src)                           # Pillow cannot read it: let FFmpeg scale the original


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


def mix(tl, path: Path, ceiling_db: float | None = None, codec: str | None = None) -> None:
    from . import sound
    mix = sound.Mix(tl.duration)
    th = get()
    t = 0.0
    spans = []
    for s in tl.shots:
        if s.sound and not s.still and (tl.music is None or th.clip_sound_db is not None or s.voice):
            try:
                # a voice in a layout with a centre speaker goes there, as dialogue does in film (0.1.3)
                centre = s.voice and mix.layout.index("FC") is not None
                x = audio.read(s.source, start=s.start, dur=s.seconds, channels=1 if centre else 2)
            except Exception:
                x = None
            if x is not None and len(x):
                gain = 0.0 if (tl.music is None or s.voice) else th.clip_sound_db
                mix.place(x, t, gain_db=gain, fade_in=0.01, fade_out=0.01, label=Path(s.source).name,
                          track="dialogue" if s.voice else "clips")
                if s.voice:
                    spans.append((t, t + s.seconds))
        t += s.seconds
    if tl.music:
        x = audio.read(tl.music.source, start=tl.music.start, dur=tl.duration)
        curve = None
        if spans:   # the song eases down under each voice and back up after it
            merged: list = []
            for a, b in sorted(spans):
                if merged and a - merged[-1][1] < 2 * th.duck_ramp:
                    merged[-1] = (merged[-1][0], b)
                else:
                    merged.append((a, b))
            ts, dbs = [0.0], [0.0]
            for a, b in merged:
                r = th.duck_ramp
                ts += [max(ts[-1], a - r), max(ts[-1], a), b, b + r]
                dbs += [0.0, th.duck_db, th.duck_db, 0.0]
            curve = (ts, dbs)
        mix.place(x, 0.0, gain_db=tl.music.gain_db, fade_out=min(th.song_fade, tl.duration / 4), curve=curve,
                  label=Path(tl.music.source).name, track="music")
    for c in tl.cues:                                        # sound effects on the cut (0.1.3)
        pan = c.pan if c.pan is None or isinstance(c.pan, (int, float, str)) else (c.pan[0], c.pan[1])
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
                      source=c.credit or c.source, licence=c.licence, track="effects", pan=pan)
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
    done = mix.render(ceiling_db=ceiling_db, codec=codec)
    tl.mixed = done                                   # kept for tl.stems_plan(): the parts of what was just heard
    if ceiling_db is not None and ceiling_db < th.ceiling_db:   # the lossy margin, explained (newcomer test 13)
        name = {"ac3": "AC-3", "eac3": "E-AC-3"}.get(codec or "", "AAC")
        why = f" ({th.ceiling_db:.0f} dB, less 1 dB because {name} can push peaks up that much)"
        tl.notes += [n.replace(f"to stay under {ceiling_db:.0f} dBFS", f"to stay under {ceiling_db:.0f} dBFS{why}")
                     for n in done.notes]
    else:
        tl.notes += list(done.notes)
    done.write_plan(path, overwrite=True).apply()


def plan(tl, output, *, overwrite: bool = False) -> Plan:
    """Plan rendering the cut: every shot fitted to the frame (theme.fit), titles faded in and out,
    sound mixed at the theme loudness, all encoded once into .mov (ProRes), .mp4 or .mkv."""
    if not tl.shots:
        raise ValueError("the timeline has no shots: add() some first")
    from .effects import _encoder
    out = Path(output).expanduser().resolve()
    if out.suffix.lower() not in (".mov", ".mp4", ".m4v", ".mkv"):   # refused when planning, not mid-encode (0.1.1)
        raise ValueError(f"a cut is written to .mp4, .mov (ProRes master) or .mkv (lossless), not {out.suffix or 'a name without an extension'!r}")
    codec = audio_codec(out)                          # refused now if the file cannot carry it (0.1.3)
    W, H = tl.size
    F = tl.fps
    fit = get().fit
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
            length = s.seconds + pre + post
            pad_head = pad_tail = 0.0
            if s.still:
                ins += ["-loop", "1", "-framerate", R, "-t", f"{length:.4f}", "-i", str(_fitted_still(s.source, W, H, fit, get().trim_borders))]
            else:
                head = min(pre, s.start)
                pad_head = pre - head                       # not enough clip before: hold the first frame
                pad_tail = max(0.0, post - tl._room(s))   # not enough after: hold the last frame
                ins += ["-ss", f"{s.start - head:.4f}", "-t", f"{s.seconds + head + post - pad_tail:.4f}", "-i", s.source]
            if fit == "cover":
                shape = f"scale={W}:{H}:force_original_aspect_ratio=increase:{_color.to709()},crop={W}:{H}"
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
                # a slow push-in: the fitted frame grows 6% over the shot and is cropped back to W x H. The whole
                # picture is resampled every frame, so it moves smoothly, without zoompan's whole-pixel steps
                z = f"(1+0.06*t/{length:.4f})"
                shape += (f",scale=w='trunc({W}*{z}/2)*2':h='trunc({H}*{z}/2)*2':eval=frame,crop={W}:{H}")
            if s.lut:                                   # the shot's own LUT first, on the source as it is (0.1.3)
                shape = f"{grade.lut_filter(grade.shot_lut(s.lut))},{shape}"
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
    pieces, lo = [], 0
    size = n if n <= ONE_GRAPH else PIECE
    while lo < n:
        hi = min(n, lo + size)
        while hi < n and hi > lo + 1 and tl.dissolves.get(hi):    # never split inside a dissolve
            hi -= 1
        pieces.append((lo, hi))
        lo = hi
    if len(pieces) == 1:
        inputs, graph = picture(0, n)
    else:
        inputs = ["-f", "concat", "-safe", "0", "-i", "@PIECES@"]
        graph = [f"[0:v]setpts=PTS-STARTPTS,{tb}[base]"]
    last, k = "base", (n if len(pieces) == 1 else 1)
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
        graph.append(f"[base]{','.join(steps)},{_color.TAG_FRAMES}[graded]")
        last = "graded"
    cards = []
    titles, title_notes = tl._fitted_titles()
    for j, ti in enumerate(titles):
        img = text.card(ti.words, frame=(W, H), **ti.options)
        png = text.save_card(img)
        cards.append(png)
        inputs += ["-loop", "1", "-framerate", R, "-t", f"{tl.duration:.4f}", "-i", str(png)]
        fade = min(get().fade, ti.seconds / 3)
        end = ti.at + ti.seconds
        graph.append(f"[{k}:v]format=rgba,fade=t=in:st={ti.at}:d={fade}:alpha=1,"
                     f"fade=t=out:st={end - fade}:d={fade}:alpha=1[t{j}]")
        graph.append(f"[{last}][t{j}]overlay=0:0:enable='between(t,{ti.at},{end})':format=auto[o{j}]")
        last, k = f"o{j}", k + 1
    pf = min(get().picture_fade, tl.duration / 4)
    if pf > 0:   # up from black and down to black, titles with it, as a film opens and closes (0.1.2)
        graph.append(f"[{last}]fade=t=in:st=0:d={pf:.3f},fade=t=out:st={tl.duration - pf:.3f}:d={pf:.3f}[ends]")
        last = "ends"
    has_sound = tl.music is not None or any(s.sound for s in tl.shots) or bool(tl.cues)
    ends = tl._song_runs_out()
    tl.notes = list(getattr(tl, "_kept", [])) + ([ends[1]] if ends else []) + [f"shot {j} shows the same picture as shot {i} ({Path(tl.shots[j - 1].source).name} and "
                  f"{Path(tl.shots[i - 1].source).name})" for i, j in tl.repeats()] + title_notes
    tl.notes += bar_notes
    tl.notes = list(dict.fromkeys(tl.notes))   # a note kept while building and found again here is said once
    plan = Plan(f"render a {tl.duration:.1f} s cut of {n} shots to {out.name}", overwrite=overwrite)

    def run():
        with tempfile.TemporaryDirectory(prefix="niveuler-cut-") as tmp:
            ins = list(inputs)
            if len(pieces) > 1:
                files = []
                for q, (a, b) in enumerate(pieces):
                    pin, pg = picture(a, b)
                    seg = Path(tmp) / f"piece{q:03d}.mkv"
                    dur = starts[b] - starts[a] if b < n else tl.duration - starts[a]
                    r = _ff.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *pin, "-filter_complex", ";".join(pg),
                                 "-map", "[base]", "-c:v", "ffv1", "-level", "3", "-slices", "24", "-threads", "0", "-pix_fmt", "yuv444p",
                                 "-r", R, "-t", f"{dur:.4f}", "-an", str(seg)], capture_output=True, text=True,
                                timeout=time_limit(dur))
                    if r.returncode != 0:
                        raise RuntimeError(f"FFmpeg could not render shots {a + 1} to {b}: {r.stderr.strip()[-400:]}")
                    files.append(seg)
                lst = Path(tmp) / "pieces.txt"
                lst.write_text(_ff.concat_list(files), encoding="utf-8")
                ins[ins.index("@PIECES@")] = str(lst)
            cmd = ["ffmpeg", "-v", "error", "-nostdin", "-y", *ins]
            maps = ["-map", f"[{last}]"]
            if has_sound:
                wav = Path(tmp) / "mix.wav"
                lossy = codec != "pcm"
                # AAC and AC-3 overshoot peaks, often by about 1 dB, so lossy files get that much more headroom;
                # transient-heavy music can overshoot further, which _hold_aac_peaks measures and corrects after the
                # encode (0.1.2). The mix comes back in the layout delivered (folded down when it must be, 0.1.3).
                tl._mix(wav, get().ceiling_db - 1.0 if lossy else None, codec=codec)
                cmd += ["-i", str(wav)]
                maps += ["-map", f"{k}:a"]
                acodec = audio_args(codec, tl.mixed.layout)
            else:
                acodec = ["-an"]
            venc = _encoder(out)                           # before the temporary file exists (newcomer test 6)
            from .config import new_temp                   # a name no other render or file uses (review finding 16)
            part = new_temp(out.parent, f".{out.stem}.", ".part" + out.suffix)
            cmd += ["-filter_complex", ";".join(graph), *maps, *venc, *acodec, "-r", R,
                    "-t", f"{tl.duration:.4f}", str(part)]
            try:
                r = _ff.run(cmd, capture_output=True, text=True, timeout=time_limit(tl.duration))
            except BaseException:
                part.unlink(missing_ok=True)
                raise
            if r.returncode != 0:
                part.unlink(missing_ok=True)
                raise RuntimeError(f"FFmpeg could not render the cut: {r.stderr.strip()[-500:]}")
            if has_sound and codec != "pcm":
                try:
                    _hold_aac_peaks(tl, part, wav, venc_copy=["-c:v", "copy"], acodec=acodec,
                                    remix=lambda c: tl._mix(wav, c, codec=codec), mixed_at=get().ceiling_db - 1.0)
                except BaseException:
                    part.unlink(missing_ok=True)
                    raise
            part.replace(out)
        plan.check = tl.check(out)   # the finished file, judged like any film
        said = any("below the target" in n for n in tl.notes)   # the mixer already explained a quiet film
        for r in plan.check.problems.itertuples():
            if r.kind == "loudness" and said:
                continue
            whole = r.start_s <= 0.05 and r.end_s >= tl.duration - 0.1
            tl.notes.append(f"the finished file: {r.kind}{'' if whole else f' at {r.start_s:.2f} s'}: {r.detail}")

    how = f"in {len(pieces)} lossless pieces, " if len(pieces) > 1 else ""
    plan.steps.append(Step(f"mix sound at {get().loudness} LUFS, fit {n} shots ({fit}) {how}{len(titles)} titles, "
                           f"encode once to {out.suffix}", [str(out)], est_seconds=tl.duration * 1.2, run=run))
    plan.notes = tl.notes            # the same list: notes the check adds after apply() show too
    return plan


def aac_rate(layout: str | None = None) -> str:
    """AAC bit rate for a layout (the theme's unless given): 320k for stereo (as before), about 96k for each further
    channel."""
    from . import layouts
    n = layouts.get(layout or get().channels).n
    return {1: "192k", 2: "320k", 4: "448k", 6: "512k", 8: "640k"}[n]


# AC-3 and E-AC-3 rates (0.1.3): 640k is the most AC-3 allows and what Blu-ray and streaming use for 5.1.
AC3_RATES = {"ac3": {1: "192k", 2: "256k", 4: "448k", 6: "640k"}, "eac3": {1: "128k", 2: "224k", 4: "384k", 6: "640k"}}
CODEC_CONTAINERS = {"aac": (".mp4", ".m4v", ".mov", ".mkv"), "ac3": (".mp4", ".m4v", ".mov", ".mkv"),
                    "eac3": (".mp4", ".m4v", ".mov", ".mkv"), "pcm": (".mov", ".mkv")}


def audio_codec(out: Path) -> str:
    """The theme's audio codec for a file: "auto" is AAC in .mp4 and PCM (24-bit) in .mov and .mkv, as before
    0.1.3. A codec the file cannot carry (PCM in .mp4) is refused when planning, not mid-encode."""
    c = get().audio_codec
    suffix = out.suffix.lower()
    if c == "auto":
        return "aac" if suffix in (".mp4", ".m4v") else "pcm"
    if suffix not in CODEC_CONTAINERS[c]:
        raise ValueError(f"a {suffix} file cannot carry {c} sound; use {', '.join(CODEC_CONTAINERS[c])}, or "
                         f"another audio_codec")
    return c


def audio_args(codec: str, layout: str) -> list[str]:
    """FFmpeg's audio options for a codec and the layout delivered.

    AC-3 and E-AC-3 carry metadata a decoder acts on, so niveuler sets it to match the mix: the dialogue level
    (dialnorm) is the theme's loudness, rounded and held to AC-3's -31 to -1, so a TV plays it at the level it
    was mixed for; and the downmix levels a decoder uses to make stereo of 5.1 are -3 dB for the centre and the
    surrounds (0.707), the ITU fold-down niveuler itself uses, instead of the encoder's -4.5 and -6 dB."""
    from . import layouts
    n = layouts.get(layout).n
    if codec == "pcm":
        return ["-c:a", "pcm_s24le"]
    if codec == "aac":
        return ["-c:a", "aac", "-b:a", aac_rate(layout)]
    if n not in AC3_RATES[codec]:
        raise ValueError(f"{codec} carries at most 5.1, not {layout}")
    args = ["-c:a", codec, "-b:a", AC3_RATES[codec][n]]
    loud = get().loudness
    if loud is not None:
        args += ["-dialnorm", str(int(min(-1, max(-31, round(loud)))))]
    if n > 2:
        args += ["-center_mixlev", "0.707", "-surround_mixlev", "0.707", "-dmix_mode", "2",
                 "-loro_cmixlev", "0.707", "-loro_surmixlev", "0.707"]
    return args


def _aac_true_peak(path: Path) -> float | None:
    """The finished file's true peak in dBTP, measured on its decoded sound as the critic measures it."""
    r = _ff.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0", "-af", "ebur128=peak=true",
                 "-f", "null", "-"], capture_output=True, text=True)
    import re
    m = re.findall(r"Peak:\s+(-?[\d.]+|-inf)", r.stderr[r.stderr.rfind("Summary:"):])
    return None if not m or m[-1] == "-inf" else float(m[-1])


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
    name = {"ac3": "AC-3", "eac3": "E-AC-3"}.get(acodec[1], "AAC")      # the same check for AC-3 (0.1.3)
    tp = _aac_true_peak(part)
    for _ in range(tries):
        if tp is None or tp <= ceiling:
            break
        lowered += tp - ceiling + 0.2
        if remix is not None and mixed_at is not None:
            mixed = ("limited peaks", "held ", "-")            # the earlier mix's notes, replaced by the new mix's
            tl.notes[:] = [n for n in tl.notes if not (n.startswith(mixed) and ("dBFS" in n or "LUFS" in n))]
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
            raise RuntimeError(f"FFmpeg could not lower the sound's peaks: {r.stderr.strip()[-300:]}")
        fixed.replace(part)
        tp = _aac_true_peak(part)
    if tp is not None and tp > ceiling:
        tl.notes.append(f"{name} still peaks at {tp:.1f} dBTP after {tries} corrections, over the {ceiling:.0f} dBTP "
                        f"ceiling: lower the theme's ceiling_db or loudness for this song")
    if lowered:
        how = "its peaks limited" if remix is not None else "the sound lowered"
        tl.notes.append(f"{name} pushed the peaks over {ceiling:.0f} dBTP, so {how} {lowered:.1f} dB more and the "
                        f"sound encoded again (the picture was copied, not encoded again)")
