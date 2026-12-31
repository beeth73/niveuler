# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""A Timeline as an OpenTimelineIO file for DaVinci Resolve and other editors (decision D31)."""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

from . import text
from .notes import Note

MAX_HANDLES = 1000      # frames either side of a shot; more is a whole other clip, not a handle


def check_handles(handles) -> int:
    """Handles as a whole number of frames, refused when it is not one (0.1.4)."""
    if isinstance(handles, bool) or not isinstance(handles, int) or not 0 <= handles <= MAX_HANDLES:
        raise ValueError(f"handles is a whole number of frames from 0 to {MAX_HANDLES}, not {handles!r}")
    return handles


def frame_starts(tl, F) -> list[int]:
    """Where each shot starts in the cut, in whole frames, and where the cut ends: each cut on a whole frame, as
    the render puts it."""
    starts, t = [], 0.0
    for s in tl.shots:
        starts.append(round(t * F))
        t += s.seconds
    starts.append(round(t * F))
    return starts


def handle_frames(tl, s, F, used: int, want: int) -> tuple[int, int]:
    """How many frames a clip has before and after the stretch a shot uses, up to `want` each side. Never past the
    clip's start or end; a still has none, since it has no frames either side to keep."""
    if not want or s.still:
        return 0, 0
    from .effects import _video_info
    first = round(s.start * F)
    total = int(_video_info(Path(s.source))["dur"] * F + 1e-6)
    return min(want, first), max(0, min(want, total - first - used))


def shot_sounds(tl, F) -> tuple[list[tuple[int, int, int, int]], list[int]]:
    """Each shot whose own sound the render plays, in frames: (shot index, record in, record out, source in), with
    its J or L cut (`lead`, `tail`) clamped as the render clamps it, never before the clip's start or the cut's,
    nor past either end. Also the shots (1-based) whose lead or tail had to be shortened, so the export can say so.

    The rule for which shots sound is the render's own (_render.build_bus): a clip with sound plays when there is
    no song, when the theme keeps clips' sound under the song, or when it is a voice."""
    from .theme import get
    th = get()
    starts = frame_starts(tl, F)
    D = tl.duration
    out, short = [], []
    t = 0.0
    for i, s in enumerate(tl.shots):
        if s.sound and not s.still and (tl.music is None or th.clip_sound_db is not None or s.voice):
            lead = min(s.lead, s.start, t)
            tail = min(s.tail, max(0.0, tl._room(s)), max(0.0, D - t - s.seconds)) if s.tail else 0.0
            if lead < s.lead - 0.01 or tail < s.tail - 0.01:
                short.append(i + 1)
            lf, tf = round(lead * F), round(tail * F)
            out.append((i, starts[i] - lf, starts[i + 1] + tf, max(0, round(s.start * F) - lf)))
        t += s.seconds
    return out, short


def markers(tl, *, titles: bool) -> list[dict]:
    """The moments of a cut that an export marks rather than carries (0.1.4): where each sound effect hits, where
    each narration starts, and with `titles` (for an EDL, which has no titles) where each title comes in.

    A niveuler cut has no markers of its own. These are the things an editor has to put back by hand, so a marker
    at the right frame, named for the file, saves finding the place by ear. Each keeps the record it came from, so
    niveuler's OTIO reader can put the sound back where the marker still is."""
    from dataclasses import asdict
    out: list[dict] = []
    if titles:
        for ti in tl._fitted_titles()[0]:
            out.append({"at": ti.at, "seconds": ti.seconds, "name": f"title: {ti.words}"[:200], "color": "YELLOW",
                        "kind": "title"})
    for c in tl.cues:
        if c.at < tl.duration:
            out.append({"at": c.at, "seconds": 0.0, "name": f"sound: {Path(c.source).name}"[:200], "color": "CYAN",
                        "kind": "sound", "record": asdict(c)})
    for v in tl.voices:
        if v.at < tl.duration:
            out.append({"at": v.at, "seconds": v.seconds or 0.0, "name": f"narration: {Path(v.source).name}"[:200],
                        "color": "GREEN", "kind": "narration", "record": asdict(v)})
    return sorted(out, key=lambda m: m["at"])


def export(tl, path, *, name: str = "niveuler cut", handles: int = 0) -> Path:
    """Write the timeline as OpenTimelineIO (.otio), the interchange format of DaVinci Resolve, Premiere (via
    plug-in), Avid and others (tested by reading it back, not inside those editors): V1 the shots, layers and title cards (transparent PNGs) on tracks above, A1 the song,
    and the shots' own sound on audio tracks of its own, starting before or running past each picture where the
    cut has J and L cuts (several tracks where those overlap, as they do in the render). Sound effects and
    narration are timeline markers at their times. Written by niveuler itself (plain JSON in OTIO's published
    schema), so it needs no extra package. Cuts are rounded to whole frames, so the editor and niveuler agree to the
    frame.

    A niveuler cut has no speed changes: every shot plays at its own speed (a clip at another frame rate plays in
    real time, its frames repeated or dropped), so there is no time warp to write.

    `handles` (frames) are written into each clip's metadata ("niveuler_handles": how many frames the clip has
    either side of the shot, and that wider range), not into its range: widening a clip's range in OTIO would
    move every shot after it, and the cut must stay where it is. A conform or consolidation script reads them
    from there; Resolve's own Media Management takes its handles as a setting."""
    from . import _decode
    F = tl.fps
    said: list[Note] = []

    def rt(frames):
        return {"OTIO_SCHEMA": "RationalTime.1", "rate": F, "value": float(frames)}

    def tr(start, dur):
        return {"OTIO_SCHEMA": "TimeRange.1", "start_time": rt(start), "duration": rt(dur)}

    def item(schema, name, rng, **more):
        return {"OTIO_SCHEMA": schema, "name": name, "source_range": rng, "effects": [], "markers": [],
                "enabled": True, "metadata": {}, **more}

    def clip(name, url, start, dur):
        ref = {"OTIO_SCHEMA": "ExternalReference.1", "name": name, "target_url": Path(url).resolve().as_uri(),
               "available_range": None, "available_image_bounds": None, "metadata": {}}
        return item("Clip.2", name, tr(start, dur), media_references={"DEFAULT_MEDIA": ref},
                    active_media_reference_key="DEFAULT_MEDIA")

    def track(name, kind, children):
        return item("Track.1", name, None, kind=kind, children=children)

    editable = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".exr", ".dpx", ".bmp"}
    v1, at = [], 0
    thin: list[str] = []
    for idx, s in enumerate(tl.shots):
        if idx in tl.dissolves:   # a dissolve centred on the cut before this shot
            half = round(tl.dissolves[idx] * F / 2)
            v1.append({"OTIO_SCHEMA": "Transition.1", "name": "dissolve", "transition_type": "SMPTE_Dissolve",
                       "in_offset": rt(half), "out_offset": rt(half), "metadata": {}})
        end = round((at / F + s.seconds) * F)
        dur = end - at
        if s.still:
            src = s.source if Path(s.source).suffix.lower() in editable else str(_decode.as_png(s.source))
            v1.append(clip(Path(s.source).name, src, 0, dur))
        else:
            c = clip(Path(s.source).name, s.source, round(s.start * F), dur)
            c["effects"] = _time_effects(s)          # speed and freeze as OTIO's own effects, for other editors (0.1.5)
            if handles:
                head, tail = handle_frames(tl, s, F, dur, handles)
                c["metadata"]["niveuler_handles"] = {"head": head, "tail": tail,
                                                     "range": tr(round(s.start * F) - head, dur + head + tail)}
                if head < handles or tail < handles:
                    thin.append(f"shot {idx + 1} ({head} before, {tail} after)")
            v1.append(c)
        at = end
    total = at
    # titles that overlap go on further tracks, so every one keeps its time (QA round 2, finding 11)
    lanes: list[list] = []
    ends: list[int] = []
    for ti in sorted(tl._fitted_titles()[0], key=lambda x: x.at):
        a, d = round(ti.at * F), round(ti.seconds * F)
        k = next((i for i, e in enumerate(ends) if e <= a), None)
        if k is None:
            lanes.append([])
            ends.append(0)
            k = len(lanes) - 1
        if a > ends[k]:
            lanes[k].append(item("Gap.1", "", tr(0, a - ends[k])))
        png = text.save_card(text.card(ti.words, frame=tl.size, **ti.options))
        lanes[k].append(clip(f"title: {ti.words}", png, 0, d))
        ends[k] = a + d
    from dataclasses import asdict
    layer_tracks = []           # each layer on a track of its own over V1, in the order they stack (0.1.4)
    for j, x in enumerate(tl.layers, 1):
        a, d = round(x.at * F), round(min(x.seconds, max(0.0, tl.duration - x.at)) * F)
        if d <= 0:
            continue
        kids = [item("Gap.1", "", tr(0, a))] if a > 0 else []
        src = x.source
        if x.still and Path(src).suffix.lower() not in editable:
            src = str(_decode.as_png(src))
        c = clip(x.name or Path(x.source).name, src, 0 if x.still else round(x.offset * F), d)
        c["metadata"] = {"niveuler_layer": asdict(x)}   # place, size, turn, opacity, blend and keyframes
        layer_tracks.append(track(f"V{j + 1} layer", "Video", kids + [c]))
    song_tracks = []
    for j, so in enumerate(tl.songs, 2):              # further songs, each on its own audio track (0.1.4)
        a = round(so.at * F)
        if a >= total:
            continue
        nxt = [s.at for s in tl.songs if s.at > so.at]
        end = min(total, round((min(nxt) + next(s.fade for s in tl.songs if s.at == min(nxt))) * F)) if nxt else total
        song_tracks.append(track(f"A{j} song", "Audio", [item("Gap.1", "", tr(0, a)),
                                                          clip(Path(so.source).name, so.source,
                                                               round(so.start * F), end - a)]))
    lanes_at = len(layer_tracks) + 2
    a1 = []
    if tl.music:   # ends where the render ends it: when the next song has crossfaded in (audit, 0.1.4)
        then = next((x for x in tl.songs if x.at < tl.duration), None)
        end = min(total, round((then.at + then.fade) * F)) if then else total
        a1.append(clip(Path(tl.music.source).name, tl.music.source, round(tl.music.start * F), end))
    # the shots' own sound, J and L cuts and all (0.1.4): sounds that overlap go on further tracks, like titles
    heard, short = shot_sounds(tl, F)
    s_lanes: list[list] = []
    s_ends: list[int] = []
    for i, a, b, src in heard:
        k = next((j for j, e in enumerate(s_ends) if e <= a), None)
        if k is None:
            s_lanes.append([])
            s_ends.append(0)
            k = len(s_lanes) - 1
        if a > s_ends[k]:
            s_lanes[k].append(item("Gap.1", "", tr(0, a - s_ends[k])))
        sh = tl.shots[i]
        c = clip(Path(sh.source).name, sh.source, src, b - a)
        c["metadata"] = {"niveuler_sound": {"shot": i + 1, "lead": sh.lead, "tail": sh.tail}}
        s_lanes[k].append(c)
        s_ends[k] = b
    first_sound = 1 + bool(a1) + len(song_tracks)
    sound_tracks = [track(f"A{k + first_sound} shot sound", "Audio", lane) for k, lane in enumerate(s_lanes)]
    if short:
        said.append(Note(f"shot(s) {', '.join(map(str, short))}: the J or L cut is shorter in the OTIO file than "
                         f"asked, as in the render: the clip or the cut has no more", "otio.jl_short", shots=short))
    if heard and (tl.music is not None or any(tl.shots[i].lead or tl.shots[i].tail for i, *_ in heard)):
        said.append(Note("the shots' own sound is on its tracks at full level, without the render's quarter-second "
                         "fades on J and L cuts or its level under the song; OTIO carries no levels, so set them in "
                         "your editor", "otio.left_out", what="sound levels"))
    if thin:
        said.append(Note(f"{len(thin)} shot(s) have fewer than the {handles} frames of handles asked, as their clips "
                         f"run out: {'; '.join(thin[:8])}{' and more' if len(thin) > 8 else ''}", "otio.handles_short",
                         count=len(thin)))
    marks = []
    for m in markers(tl, titles=False):
        a = round(m["at"] * F)
        marks.append({"OTIO_SCHEMA": "Marker.2", "name": m["name"], "color": m["color"], "comment": "",
                      "marked_range": tr(a, max(1, min(total - a, round(m["seconds"] * F)))),
                      "metadata": {"niveuler_marker": {"kind": m["kind"], **m["record"]}}})
    tracks = [track("V1", "Video", v1)] + layer_tracks + \
             [track(f"V{k + lanes_at} titles", "Video", lane) for k, lane in enumerate(lanes)] + \
             ([track("A1 song", "Audio", a1)] if a1 else []) + song_tracks + sound_tracks
    out = Path(path).expanduser()
    stack = json.loads(json.dumps({**item("Stack.1", "tracks", None), "children": tracks, "markers": marks},
                                  ensure_ascii=False, default=str))
    # the record is trusted on reading only while the file still matches what niveuler wrote (audit, 0.1.4)
    doc = {"OTIO_SCHEMA": "Timeline.1", "name": name, "global_start_time": None,
           "metadata": {"niveuler": tl.to_dict(), "niveuler_fingerprint": fingerprint(stack, out.resolve().parent)},
           "tracks": stack}
    from . import config
    config.write_text_atomic(out, json.dumps(doc, indent=2, ensure_ascii=False, default=str))
    for n in said:
        tl.notes.append(n)
    return out

# ------------------------------------------------------------ rendering


def to_otio(tl, path, *, name: str = "niveuler cut", overwrite: bool = False, handles: int = 0) -> Path:
    """Write the cut as OTIO (see export), its grade as a .cube beside it, and a note (kind "otio.left_out", with
    `what` naming the part) for each part of the cut the file cannot hold, so nothing is lost without a word."""
    from .plan import check_write, json_with
    from .timeline import _our_cube
    handles = check_handles(handles)
    p = check_write(path, overwrite=overwrite, ours=json_with("OTIO_SCHEMA"))
    out = export(tl, p, name=name, handles=handles)

    def left(words, what):
        tl.notes.append(Note(words, "otio.left_out", what=what))

    look, bars = tl._grading()
    if look is not None:
        cube = check_write(p.with_suffix(".cube"), overwrite=overwrite, ours=_our_cube)   # never someone's own LUT
        look.save_plan(cube, overwrite=True).apply()
        left(f"the grade ({look}) is in {cube.name}: apply it to the whole timeline in your editor", "grade")
    if bars:
        left(f"add a {bars} letterbox in your editor (OTIO has no frame lines)", "letterbox")
    luts = sorted({Path(s.lut).name for s in tl.shots if s.lut})
    if luts:
        left(f"shots use their own LUTs, which OTIO cannot carry: {', '.join(luts)}", "luts")
    if tl.layers:
        left(f"{len(tl.layers)} picture layer(s) are on tracks of their own in the OTIO file; their place, size, "
             f"turn, opacity and blend are in each clip's metadata, which editors keep but do not apply, so set "
             f"them again there (or render the layers into the picture)", "layer looks")
    if tl.songs:
        left(f"{len(tl.songs)} further song(s) are on audio tracks of their own; their crossfades are not in the OTIO "
             f"file, so the songs overlap there by the crossfade, unfaded", "crossfades")
    if tl.cues:
        left(f"{len(tl.cues)} sound effect(s) placed with tl.sound are marked at their times (timeline markers), "
             f"but their sound is not in the OTIO file; render the cut and use its effects stem (tl.stems_plan)",
             "sound effects")
    if tl.voices:
        left(f"{len(tl.voices)} narration recording(s) are marked where they start (timeline markers), but are not "
             f"in the OTIO file; render the cut and use its dialogue stem (tl.stems_plan)", "narration")
    if tl.captions:
        left("captions are not in the OTIO file; write them with tl.subtitles_plan and import them", "captions")
    if tl.ambience:
        left("the room (tl.room) is not in the OTIO file; it is in the rendered cut's room stem", "room")
    return out


# ------------------------------------------------------------ reading (0.1.4)

MAX_OTIO_BYTES = 50 * 1024 * 1024
DISSOLVES = {"SMPTE_Dissolve", "dissolve", "Cross Dissolve", "cross dissolve"}


def _seconds(rt) -> float | None:
    if not isinstance(rt, dict):
        return None
    try:
        rate, value = float(rt.get("rate") or 0), float(rt.get("value") or 0)
    except (TypeError, ValueError):
        return None
    return value / rate if rate > 0 else None


def _range(item) -> tuple[float, float] | None:
    r = item.get("source_range")
    if not isinstance(r, dict):
        return None
    a, d = _seconds(r.get("start_time")), _seconds(r.get("duration"))
    return None if a is None or d is None else (a, d)


def _rate_of(items) -> float | None:
    for it in items:
        r = it.get("source_range") if isinstance(it, dict) else None
        if isinstance(r, dict) and isinstance(r.get("duration"), dict):
            try:
                rate = float(r["duration"].get("rate") or 0)
            except (TypeError, ValueError):
                continue
            if rate > 0:
                return rate
    return None


def _media_path(url: str, base: Path | None = None, *, nt: bool = os.name == "nt", convert=url2pathname) -> str | None:
    """The path a `target_url` names (a file: URL or a bare path), by the platform's own rule: cutting the path out
    of the URL gave "\\C:\\..." on Windows, which was then joined onto the .otio file's folder (CI on Windows,
    0.1.4). None for what is not a file here: http and others are never fetched. `nt` and `convert` let any system
    check Windows' rule."""
    u = urlparse(url)
    if u.scheme == "file":
        host, path = ("" if u.netloc.lower() == "localhost" else u.netloc), u.path
        if nt:
            if re.fullmatch(r"[A-Za-z][:|]", host):      # file://C:/x, a slash short: the "host" is the drive
                host, path = "", f"/{host}{path}"
            path = re.sub(r"^/([A-Za-z])(?:%3[Aa]|\|)", r"/\1:", path)     # an escaped drive colon is still one
        elif host:
            return None                                  # another computer's share is no path on this system
        try:
            f = convert(f"//{host}{path}" if host else path)     # a host here is a Windows share (\\host\share)
        except OSError:                                  # Windows' rule refuses a second colon
            return None
        if nt and ":" in f[2:]:                          # Python 3.14 no longer refuses it: a colon past the
            return None                                  # drive is no Windows path (Lenovo, Python 3.14)
    elif u.scheme == "":
        f = unquote(url)
    else:
        return None
    f = os.path.expanduser(f)
    absolute = (PureWindowsPath if nt else PurePosixPath)(f).is_absolute()    # asked before Path changes slashes
    return str(Path(f) if absolute or base is None else base / f)


def _url(item, base: Path | None = None) -> str | None:
    """The file a clip plays: its active media reference, or the older single `media_reference`. A relative path
    is relative to the .otio file's own folder (`base`), as editors write them, never to the working folder."""
    refs = item.get("media_references")
    ref = refs.get(item.get("active_media_reference_key") or "DEFAULT_MEDIA") if isinstance(refs, dict) else None
    if not isinstance(ref, dict):
        ref = item.get("media_reference")
    if not isinstance(ref, dict) or not str(ref.get("OTIO_SCHEMA", "")).startswith("ExternalReference"):
        return None
    url = ref.get("target_url")
    if not isinstance(url, str) or not url:
        return None
    return _media_path(url, base)


def read(cls, path, *, size=None, fps=None, from_agent: bool = False):
    """A Timeline from an OpenTimelineIO file (Resolve, Premiere, Avid, or niveuler's own export)."""
    p = Path(path).expanduser()
    if p.stat().st_size > MAX_OTIO_BYTES:
        raise ValueError(f"{p.name} is over {MAX_OTIO_BYTES // 2**20} MB; that is not a timeline niveuler reads: export a smaller sequence")
    doc = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or not str(doc.get("OTIO_SCHEMA", "")).startswith("Timeline."):
        raise ValueError(f"{p.name} is not an OpenTimelineIO timeline: export it from your editor as .otio")
    stack: dict = doc["tracks"] if isinstance(doc.get("tracks"), dict) else {}
    tracks = [t for t in stack.get("children", []) if isinstance(t, dict)
              and str(t.get("OTIO_SCHEMA", "")).startswith("Track.")]
    video = [t for t in tracks if t.get("kind") == "Video"]
    sound = [t for t in tracks if t.get("kind") == "Audio"]
    if not video:
        raise ValueError(f"{p.name} has no video track: export a sequence with a video track")
    v1 = [it for it in video[0].get("children", []) if isinstance(it, dict)]
    if len(v1) > 4 * 2000:
        raise ValueError(f"{p.name} has more items than a cut holds")
    base = p.resolve().parent
    clips = [(it, _url(it, base), _range(it)) for it in v1 if str(it.get("OTIO_SCHEMA", "")).startswith("Clip.")]
    if from_agent:                                # every path first, before any file is opened, as resolved
        from . import config
        others = [_url(it, base) for t in video[1:] + sound for it in t.get("children", []) if isinstance(it, dict)]
        config.agent_gate([(f"clip {i}", u) for i, (_, u, _) in enumerate(clips, 1) if u] +
                          [("a clip on another track", u) for u in others if u] +
                          [("a marker's sound", u) for u in (_mark_source(m) for m in _markers_of(stack, tracks)) if u])
    rate = fps or _rate_of(v1) or None
    meta = doc["metadata"] if isinstance(doc.get("metadata"), dict) else {}
    own, mark = meta.get("niveuler"), meta.get("niveuler_fingerprint")
    if isinstance(own, dict) and isinstance(mark, str) and mark == fingerprint(stack, base):
        tl = cls.load(own, from_agent=from_agent)
        tl._note(Note(f"{p.name} came back unchanged, so niveuler's own record of the cut was loaded whole "
                      "(titles, grade, sound and all)", "otio.unchanged"))
        return tl
    tl = cls(size=size, fps=rate)
    if isinstance(own, dict):   # an editor kept the record but changed the cut: the cut wins (audit, 0.1.4)
        why = ("was changed after niveuler wrote it" if isinstance(mark, str) else
               "has niveuler's record of the cut but no fingerprint to check it against")
        tl._note(Note(f"{p.name} {why}, so it was read as an editor's file and the record was not used: the grade, "
                      f"the titles' looks and the sound levels are not carried; set them again", "otio.edited"))
    said: dict[str, list[str]] = {}

    def say(kind, words):
        said.setdefault(kind, []).append(words)

    t = 0.0
    asked: dict[int, float] = {}                  # each dissolve as the file has it, before the caps below
    rec = 0.0                                     # where each item sits in the file's own timeline, gaps and all
    placed: list[tuple[int, str, float]] = []     # (shot index, its file, where its picture started in the file)
    for it in v1:
        schema = str(it.get("OTIO_SCHEMA", ""))
        rng = _range(it)
        at_rec = rec
        if rng and not schema.startswith("Transition."):
            rec += rng[1]
        if schema.startswith("Gap."):
            if rng and rng[1] > 0:
                say("gap", f"{rng[1]:.2f} s at {t:.2f} s")
            continue
        if schema.startswith("Transition."):
            secs = (_seconds(it.get("in_offset")) or 0.0) + (_seconds(it.get("out_offset")) or 0.0)
            kind = str(it.get("transition_type") or "")
            if not tl.shots and secs > 0:
                say("dissolve", f"one of {secs:.2f} s before the first shot, left out")
            elif secs > 0:
                asked[len(tl.shots)] = secs
                tl.dissolves[len(tl.shots)] = round(min(secs, 10.0), 3)
                if kind not in DISSOLVES:
                    say("transition", f"a {kind or 'custom'} transition at {t:.2f} s became a dissolve")
            continue
        if not schema.startswith("Clip."):
            say("other", f"a {schema.split('.')[0] or 'nameless'} item at {t:.2f} s")
            continue
        name = str(it.get("name") or "")
        url = _url(it, base)
        if url is None or rng is None:
            say("offline", f"\"{name[:40]}\" at {t:.2f} s (no file niveuler can read)")
            continue
        if it.get("markers"):
            say("marker", f"{len(it['markers'])} on \"{name[:40]}\"")
        start, secs = rng
        try:
            tl.add(url, start=start, seconds=secs)
        except (OSError, ValueError) as e:
            say("offline", f"\"{name[:40]}\" at {t:.2f} s ({e})")
            continue
        for kind in _apply_time_effects(tl, len(tl.shots), it.get("effects")):
            say("effect", f"{kind} on \"{name[:40]}\"")
        got = tl.shots[-1].seconds
        placed.append((len(tl.shots) - 1, tl.shots[-1].source, at_rec))
        if got < secs - 0.02:
            say("short", f"\"{name[:40]}\" has {got:.2f} s of the {secs:.2f} s asked")
        t += got
    if not tl.shots:
        raise ValueError(f"{p.name}: none of its clips could be read" +
                         (f" ({'; '.join(said.get('offline', [])[:3])})" if said.get("offline") else "")
                         + ": check that the media are where the timeline says")
    for k in sorted(tl.dissolves):   # Timeline.dissolve's rule: between two shots, at most 0.4 of either (audit)
        if not 1 <= k < len(tl.shots):
            say("dissolve", f"one of {asked.get(k, tl.dissolves[k]):.2f} s after the last shot, left out")
            del tl.dissolves[k]
            continue
        cap = round(min(tl.dissolves[k], 0.4 * tl.shots[k - 1].seconds, 0.4 * tl.shots[k].seconds), 3)
        if cap < asked.get(k, cap) - 0.0005:
            say("dissolve", f"cut {k}'s {asked[k]:.2f} s made {cap:.2f} s")
        tl.dissolves[k] = cap
    starts = [0.0]
    for s in tl.shots:
        starts.append(starts[-1] + s.seconds)

    def to_cut(x: float) -> float:
        """A time in the file as a time in the cut: gaps closed up and clips left out moved what followed earlier,
        so a title or a sound keeps its place on its picture (they stayed at the file's times; found in review)."""
        last = None
        for i, _src, a in placed:
            if a <= x + 1e-9:
                last = (i, a)
        if last is None:
            return 0.0 if placed else x
        i, a = last
        return starts[i] + min(x - a, tl.shots[i].seconds)

    for k, track in enumerate(video[1:], 2):
        items = [it for it in track.get("children", []) if isinstance(it, dict)]
        at = 0.0
        titles = 0
        for it in items:
            rng = _range(it)
            name = str(it.get("name") or "")
            if rng and str(it.get("OTIO_SCHEMA", "")).startswith("Clip.") and name.startswith("title: "):
                try:
                    tl.title(name[7:], at=to_cut(at), seconds=rng[1])
                    titles += 1
                except ValueError as e:
                    say("title", f"\"{name[7:47]}\" ({e})")
            at += rng[1] if rng else 0.0
        if len(items) > titles:
            say("track", f"V{k} ({len(items) - titles} item(s))")
    half = 0.5 / (rate or 25.0)
    for k, track in enumerate(sound):
        items = [it for it in track.get("children", []) if isinstance(it, dict)]
        clips_a = [it for it in items if str(it.get("OTIO_SCHEMA", "")).startswith("Clip.")]
        rest, at = [], 0.0
        for it in items:
            rng = _range(it)
            schema = str(it.get("OTIO_SCHEMA", ""))
            if schema.startswith("Clip."):
                carried = rng is not None and _shot_sound(tl, placed, _url(it, base), rng, at, half)
            else:
                carried = schema.startswith("Gap.")
            if not carried:
                rest.append(it)
            at += rng[1] if rng else 0.0
        if k == 0 and len(rest) == 1 and len(clips_a) == 1 and tl.music is None and items[0] is rest[0]:
            url, rng = _url(clips_a[0], base), _range(clips_a[0])
            if url and rng:
                try:
                    tl.song(url, start=rng[0])
                    continue
                except (OSError, ValueError) as e:
                    say("offline", f"the song \"{str(clips_a[0].get('name'))[:40]}\" ({e})")
                    continue
        if rest:
            say("track", f"A{k + 1} ({len(rest)} sound clip(s))")
    back = 0
    for m in _markers_of(stack, tracks):
        r = m.get("marked_range")
        at_m = _seconds(r.get("start_time")) if isinstance(r, dict) else None
        name = str(m.get("name") or "")[:40]
        where = f" at {at_m:.2f} s" if at_m is not None else ""
        meta = m["metadata"].get("niveuler_marker") if isinstance(m.get("metadata"), dict) else None
        src = _mark_source(m)
        if src and at_m is not None and isinstance(meta, dict):
            at_m = to_cut(at_m)
            try:
                if meta.get("kind") == "sound":
                    keep = {k: meta[k] for k in ("gain_db", "pan", "align", "seconds", "licence", "track") if k in meta}
                    tl.sound(src, at_m, **keep)
                else:
                    keep = {k: meta[k] for k in ("start", "seconds", "gain_db") if k in meta}
                    tl.narrate(src, at=at_m, **keep)
                back += 1
            except (OSError, ValueError, TypeError) as e:
                say("marker", f"\"{name}\"{where} ({e})")
            continue
        say("marker", f"\"{name}\"{where}")
    if back:
        tl._note(Note(f"from {p.name}: {back} sound effect(s) or narration came back from niveuler's markers, at the "
                      f"markers' times; check they still land where the edit wants them", "otio.marker_back",
                      count=back))
    words = {"gap": "gaps closed up (a niveuler cut runs shot to shot, so what follows moved earlier)",
             "transition": "transitions changed", "other": "items niveuler does not know, left out",
             "offline": "clips left out", "effect": "clip effects not carried (colour and others; speed and freeze are)",
             "marker": "markers not carried (a niveuler cut has none of its own)", "short": "clips shorter than the edit asked",
             "title": "titles left out", "track": "tracks not carried",
             "dissolve": "dissolves shortened or left out (a dissolve sits between two shots, at most 0.4 of either)"}
    for kind, what in said.items():
        tl._note(Note(f"from {p.name}: {len(what)} {words[kind]}: {'; '.join(what[:5])}"
                      f"{' and more' if len(what) > 5 else ''}", f"otio.{kind}", count=len(what)))
    tl.edits.append(Note(f"read {p.name}: {len(tl.shots)} shots, {tl.duration:.2f} s", "edit.otio_import"))
    return tl


def fingerprint(stack: dict, base: Path) -> str:
    """A digest of everything niveuler writes into an OTIO file's tracks: every track's items in order, their
    ranges, transitions, files, effects and markers, and the timeline's markers. Any edit, relink or move changes
    it, so niveuler's own record is trusted only while the file is still what niveuler wrote (audit, 0.1.4)."""
    def sec(x):
        v = _seconds(x)
        return None if v is None else round(v, 4)

    def rng(r):
        return [sec(r.get("start_time")), sec(r.get("duration"))] if isinstance(r, dict) else None

    def marks(xs):
        out = []
        for m in xs or []:
            if isinstance(m, dict):
                meta = m.get("metadata") if isinstance(m.get("metadata"), dict) else {}
                out.append([rng(m.get("marked_range")), meta.get("niveuler_marker")])
        return out

    def one(it):
        schema = str(it.get("OTIO_SCHEMA", "")).split(".")[0]
        if schema == "Transition":
            return [schema, it.get("transition_type"), sec(it.get("in_offset")), sec(it.get("out_offset"))]
        return [schema, rng(it.get("source_range")), _url(it, base), it.get("enabled", True) is not False,
                [str(e.get("OTIO_SCHEMA")) for e in it.get("effects") or [] if isinstance(e, dict)],
                marks(it.get("markers"))]

    body = [[str(t.get("kind")), [one(it) for it in t.get("children") or [] if isinstance(it, dict)],
             marks(t.get("markers"))] for t in stack.get("children") or [] if isinstance(t, dict)]
    body.append(marks(stack.get("markers")))
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def _markers_of(stack: dict, tracks: list) -> list[dict]:
    """The timeline's own markers and its tracks' (a clip's markers are said with the clip)."""
    out = [m for m in stack.get("markers") or [] if isinstance(m, dict)]
    out += [m for t in tracks for m in t.get("markers") or [] if isinstance(m, dict)]
    return out[:2000]


def _mark_source(m: dict) -> str | None:
    """The sound file a niveuler marker stands for (a sound effect or narration), or None."""
    meta = m["metadata"].get("niveuler_marker") if isinstance(m.get("metadata"), dict) else None
    if not isinstance(meta, dict) or meta.get("kind") not in ("sound", "narration"):
        return None
    src = meta.get("source")
    return src if isinstance(src, str) and src else None


def _shot_sound(tl, placed, url, rng, at: float, half: float) -> bool:
    """Whether a sound clip is one of V1's shots' own sound, in sync with its picture; if so, where it starts
    before or runs past the picture becomes the shot's J or L cut (lead, tail), as an editor makes them by
    trimming the sound apart from the picture. A sound clip in sync with its shot is the shot's sound, not another
    track, so nothing is said about it."""
    if not url:
        return False
    try:
        f = str(Path(url).expanduser().resolve())
    except (OSError, ValueError):
        return False
    a, d = rng
    for i, src, v_at in placed:
        s = tl.shots[i]
        if src != f or not s.sound or abs((a - s.start) - (at - v_at)) > half:
            continue
        if at >= v_at + s.seconds or at + d <= v_at:
            continue
        lead, tail = v_at - at, at + d - (v_at + s.seconds)
        if lead > half:
            s.lead = max(s.lead, round(min(lead, 30.0), 3))
        if tail > half:
            s.tail = max(s.tail, round(min(tail, 30.0), 3))
        return True
    return False


def _time_effects(s) -> list[dict]:
    """A shot's speed, reverse and freeze as OTIO's standard effects, so another editor plays it as niveuler does
    (0.1.5): a FreezeFrame, or a LinearTimeWarp whose time_scalar is the speed (negative backwards). OTIO has no
    ramp: a ramp is written at its mean speed, with the two ends in the effect's metadata."""
    if s.still:
        return []
    if s.freeze:
        return [{"OTIO_SCHEMA": "FreezeFrame.1", "name": "freeze", "effect_name": "FreezeFrame", "time_scalar": 0.0,
                 "metadata": {}}]
    speed = (s.speed + s.speed_to) / 2 if s.speed_to else s.speed
    if speed == 1.0 and not s.reverse:
        return []
    meta = {"niveuler_ramp": {"from": s.speed, "to": s.speed_to}} if s.speed_to else {}
    return [{"OTIO_SCHEMA": "LinearTimeWarp.1", "name": "speed", "effect_name": "LinearTimeWarp",
             "time_scalar": round(-speed if s.reverse else speed, 6), "metadata": meta}]


def _apply_time_effects(tl, n: int, effects) -> list[str]:
    """Another editor's LinearTimeWarp or FreezeFrame on shot n (1-based), applied; returns the effects not carried."""
    left = []
    for e in effects or []:
        if not isinstance(e, dict):
            continue
        kind = str(e.get("OTIO_SCHEMA", "")).split(".")[0]
        try:
            if kind == "FreezeFrame":
                tl.shots[n - 1].freeze, tl.shots[n - 1].sound = True, False
                continue
            if kind == "LinearTimeWarp":
                k = float(e.get("time_scalar", 1.0))
                ramp = (e.get("metadata") or {}).get("niveuler_ramp") if isinstance(e.get("metadata"), dict) else None
                if isinstance(ramp, dict) and ramp.get("to"):
                    tl.speed(n, float(ramp["from"]), to=float(ramp["to"]), performance=True)
                elif k == 0:
                    tl.shots[n - 1].freeze, tl.shots[n - 1].sound = True, False
                elif abs(k) != 1.0 or k < 0:
                    tl.speed(n, abs(k), reverse=k < 0, performance=True)
                continue
        except (ValueError, OSError):
            pass
        left.append(kind or "effect")
    return left
