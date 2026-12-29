# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""A Timeline as an OpenTimelineIO file that DaVinci Resolve and other editors open (decision D31)."""
from __future__ import annotations

import json
from pathlib import Path

from . import text
from .notes import Note


def export(tl, path, *, name: str = "niveuler cut") -> Path:
    """Write the timeline as OpenTimelineIO (.otio), which DaVinci Resolve, Premiere (via plug-in),
    Avid and others import: V1 the shots, V2 the title cards (transparent PNGs), A1 the song.
    Written by niveuler itself (plain JSON in OTIO's published schema), so it needs no extra package.
    Cuts are rounded to whole frames, so the editor and niveuler agree to the frame."""
    from . import _decode
    F = tl.fps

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
            v1.append(clip(Path(s.source).name, s.source, round(s.start * F), dur))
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
    if tl.music:
        a1.append(clip(Path(tl.music.source).name, tl.music.source, round(tl.music.start * F), total))
    tracks = [track("V1", "Video", v1)] + layer_tracks + \
             [track(f"V{k + lanes_at} titles", "Video", lane) for k, lane in enumerate(lanes)] + \
             ([track("A1 song", "Audio", a1)] if a1 else []) + song_tracks
    doc = {"OTIO_SCHEMA": "Timeline.1", "name": name, "global_start_time": None,
           "metadata": {"niveuler": tl.to_dict()},
           "tracks": {**item("Stack.1", "tracks", None), "children": tracks}}
    out = Path(path).expanduser()
    from . import config
    config.write_text_atomic(out, json.dumps(doc, indent=2, ensure_ascii=False, default=str))
    return out

# ------------------------------------------------------------ rendering


def to_otio(tl, path, *, name: str = "niveuler cut", overwrite: bool = False) -> Path:
    from ._otio import export
    from .plan import check_write, json_with
    from .timeline import _our_cube
    p = check_write(path, overwrite=overwrite, ours=json_with("OTIO_SCHEMA"))
    out = export(tl, p, name=name)
    look, bars = tl._grading()
    if look is not None:
        cube = check_write(p.with_suffix(".cube"), overwrite=overwrite, ours=_our_cube)   # never someone's own LUT
        look.save_plan(cube, overwrite=True).apply()
        tl.notes.append(f"the grade ({look}) is in {cube.name}: apply it to the whole timeline in your editor")
    if bars:
        tl.notes.append(f"add a {bars} letterbox in your editor (OTIO has no frame lines)")
    luts = sorted({Path(s.lut).name for s in tl.shots if s.lut})
    if luts:
        tl.notes.append(f"shots use their own LUTs, which OTIO cannot carry: {', '.join(luts)}")
    if tl.layers:
        tl.notes.append(f"{len(tl.layers)} picture layer(s) are on tracks of their own in the OTIO file; their "
                        f"place, size, turn, opacity and blend are in each clip's metadata, which editors keep but do "
                        f"not apply, so set them again there (or render the layers into the picture)")
    if tl.songs:
        tl.notes.append(f"{len(tl.songs)} further song(s) are on audio tracks of their own; their crossfades are not "
                        f"in the OTIO file, so the songs overlap there by the crossfade, unfaded")
    if tl.cues:
        tl.notes.append(f"{len(tl.cues)} sound effect(s) placed with tl.sound are not in the OTIO file; "
                          f"render the cut and use its effects stem (tl.stems_plan)")
    if tl.voices:
        tl.notes.append(f"{len(tl.voices)} narration recording(s) are not in the OTIO file; render the cut and "
                          f"use its dialogue stem (tl.stems_plan)")
    if tl.captions:
        tl.notes.append("captions are not in the OTIO file; write them with tl.subtitles_plan and import them")
    if any(s.lead or s.tail for s in tl.shots):
        tl.notes.append("J and L cuts (lead, tail) are not in the OTIO file; extend those clips' sound there")
    if tl.ambience:
        tl.notes.append("the room (tl.room) is not in the OTIO file; it is in the rendered cut's room stem")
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


def _url(item) -> str | None:
    """The file a clip plays: its active media reference, or the older single `media_reference`."""
    from urllib.parse import unquote, urlparse
    refs = item.get("media_references")
    ref = refs.get(item.get("active_media_reference_key") or "DEFAULT_MEDIA") if isinstance(refs, dict) else None
    if not isinstance(ref, dict):
        ref = item.get("media_reference")
    if not isinstance(ref, dict) or not str(ref.get("OTIO_SCHEMA", "")).startswith("ExternalReference"):
        return None
    url = ref.get("target_url")
    if not isinstance(url, str) or not url:
        return None
    u = urlparse(url)
    if u.scheme in ("", "file"):
        return unquote(u.path if u.scheme else url)
    return None                                   # http and others: never fetched


def read(cls, path, *, size=None, fps=None, from_agent: bool = False):
    """A Timeline from an OpenTimelineIO file (Resolve, Premiere, Avid, or niveuler's own export)."""
    p = Path(path).expanduser()
    if p.stat().st_size > MAX_OTIO_BYTES:
        raise ValueError(f"{p.name} is over {MAX_OTIO_BYTES // 2**20} MB; that is not a timeline niveuler reads")
    doc = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or not str(doc.get("OTIO_SCHEMA", "")).startswith("Timeline."):
        raise ValueError(f"{p.name} is not an OpenTimelineIO timeline")
    stack: dict = doc["tracks"] if isinstance(doc.get("tracks"), dict) else {}
    tracks = [t for t in stack.get("children", []) if isinstance(t, dict)
              and str(t.get("OTIO_SCHEMA", "")).startswith("Track.")]
    video = [t for t in tracks if t.get("kind") == "Video"]
    sound = [t for t in tracks if t.get("kind") == "Audio"]
    if not video:
        raise ValueError(f"{p.name} has no video track")
    v1 = [it for it in video[0].get("children", []) if isinstance(it, dict)]
    if len(v1) > 4 * 2000:
        raise ValueError(f"{p.name} has more items than a cut holds")
    clips = [(it, _url(it), _range(it)) for it in v1 if str(it.get("OTIO_SCHEMA", "")).startswith("Clip.")]
    if from_agent:                                # every path first, before any file is opened
        from . import config
        others = [_url(it) for t in video[1:] + sound for it in t.get("children", []) if isinstance(it, dict)]
        config.agent_gate([(f"clip {i}", u) for i, (_, u, _) in enumerate(clips, 1) if u] +
                          [("a clip on another track", u) for u in others if u])
    rate = fps or _rate_of(v1) or None
    own = doc.get("metadata", {}).get("niveuler") if isinstance(doc.get("metadata"), dict) else None
    if isinstance(own, dict) and _unchanged(own, clips):
        tl = cls.load(own, from_agent=from_agent)
        tl._note(Note(f"{p.name} came back unchanged, so niveuler's own record of the cut was loaded whole "
                      "(titles, grade, sound and all)", "otio.unchanged"))
        return tl
    tl = cls(size=size, fps=rate)
    said: dict[str, list[str]] = {}

    def say(kind, words):
        said.setdefault(kind, []).append(words)

    t = 0.0
    for it in v1:
        schema = str(it.get("OTIO_SCHEMA", ""))
        rng = _range(it)
        if schema.startswith("Gap."):
            if rng and rng[1] > 0:
                say("gap", f"{rng[1]:.2f} s at {t:.2f} s")
            continue
        if schema.startswith("Transition."):
            secs = (_seconds(it.get("in_offset")) or 0.0) + (_seconds(it.get("out_offset")) or 0.0)
            kind = str(it.get("transition_type") or "")
            if tl.shots and secs > 0:
                tl.dissolves[len(tl.shots)] = round(min(secs, 10.0), 3)
                if kind not in DISSOLVES:
                    say("transition", f"a {kind or 'custom'} transition at {t:.2f} s became a dissolve")
            continue
        if not schema.startswith("Clip."):
            say("other", f"a {schema.split('.')[0] or 'nameless'} item at {t:.2f} s")
            continue
        name = str(it.get("name") or "")
        url = _url(it)
        if url is None or rng is None:
            say("offline", f"\"{name[:40]}\" at {t:.2f} s (no file niveuler can read)")
            continue
        for e in it.get("effects") or []:
            if isinstance(e, dict):
                say("effect", f"{str(e.get('OTIO_SCHEMA', 'effect')).split('.')[0]} on \"{name[:40]}\"")
        if it.get("markers"):
            say("marker", f"{len(it['markers'])} on \"{name[:40]}\"")
        start, secs = rng
        try:
            tl.add(url, start=start, seconds=secs)
        except (OSError, ValueError) as e:
            say("offline", f"\"{name[:40]}\" at {t:.2f} s ({e})")
            continue
        got = tl.shots[-1].seconds
        if got < secs - 0.02:
            say("short", f"\"{name[:40]}\" has {got:.2f} s of the {secs:.2f} s asked")
        t += got
    if not tl.shots:
        raise ValueError(f"{p.name}: none of its clips could be read" +
                         (f" ({'; '.join(said.get('offline', [])[:3])})" if said.get("offline") else ""))
    for k, track in enumerate(video[1:], 2):
        items = [it for it in track.get("children", []) if isinstance(it, dict)]
        at = 0.0
        titles = 0
        for it in items:
            rng = _range(it)
            name = str(it.get("name") or "")
            if rng and str(it.get("OTIO_SCHEMA", "")).startswith("Clip.") and name.startswith("title: "):
                try:
                    tl.title(name[7:], at=at, seconds=rng[1])
                    titles += 1
                except ValueError as e:
                    say("title", f"\"{name[7:47]}\" ({e})")
            at += rng[1] if rng else 0.0
        if len(items) > titles:
            say("track", f"V{k} ({len(items) - titles} item(s))")
    for k, track in enumerate(sound):
        items = [it for it in track.get("children", []) if isinstance(it, dict)]
        clips_a = [it for it in items if str(it.get("OTIO_SCHEMA", "")).startswith("Clip.")]
        if k == 0 and len(clips_a) == 1 and tl.music is None and str(items[0].get("OTIO_SCHEMA", "")).startswith("Clip."):
            url, rng = _url(clips_a[0]), _range(clips_a[0])
            if url and rng:
                try:
                    tl.song(url, start=rng[0])
                    continue
                except (OSError, ValueError) as e:
                    say("offline", f"the song \"{str(clips_a[0].get('name'))[:40]}\" ({e})")
                    continue
        if items:
            say("track", f"A{k + 1} ({len(clips_a)} sound clip(s))")
    words = {"gap": "gaps closed up (a niveuler cut runs shot to shot, so what follows moved earlier)",
             "transition": "transitions changed", "other": "items niveuler does not know, left out",
             "offline": "clips left out", "effect": "clip effects not carried (speed, freeze, colour)",
             "marker": "markers not carried", "short": "clips shorter than the edit asked",
             "title": "titles left out", "track": "tracks not carried"}
    for kind, what in said.items():
        tl._note(Note(f"from {p.name}: {len(what)} {words[kind]}: {'; '.join(what[:5])}"
                      f"{' and more' if len(what) > 5 else ''}", f"otio.{kind}", count=len(what)))
    tl.edits.append(Note(f"read {p.name}: {len(tl.shots)} shots, {tl.duration:.2f} s", "edit.otio_import"))
    return tl


def _unchanged(own: dict, clips) -> bool:
    """Whether V1's clips are still niveuler's own shots, in order, each within a frame."""
    shots = own.get("shots")
    fps = own.get("fps") or 25
    if not isinstance(shots, list) or len(shots) != len(clips):
        return False
    for s, (_, url, rng) in zip(shots, clips):
        if not isinstance(s, dict) or url is None or rng is None:
            return False
        if Path(url).name != Path(str(s.get("source", ""))).name:
            return False
        start = 0.0 if s.get("still") else float(s.get("start") or 0)
        if abs(rng[1] - float(s.get("seconds") or 0)) > 1.5 / fps or abs(rng[0] - start) > 1.5 / fps:
            return False
    return True
