# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""A Timeline as an OpenTimelineIO file that DaVinci Resolve and other editors open (decision D31)."""
from __future__ import annotations

import json
from pathlib import Path


from . import text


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
    a1 = []
    if tl.music:
        a1.append(clip(Path(tl.music.source).name, tl.music.source, round(tl.music.start * F), total))
    tracks = [track("V1", "Video", v1)] + [track(f"V{k + 2} titles", "Video", lane) for k, lane in enumerate(lanes)] + \
             ([track("A1 song", "Audio", a1)] if a1 else [])
    doc = {"OTIO_SCHEMA": "Timeline.1", "name": name, "global_start_time": None,
           "metadata": {"niveuler": tl.to_dict()},
           "tracks": {**item("Stack.1", "tracks", None), "children": tracks}}
    out = Path(path).expanduser()
    from . import config
    config.write_text_atomic(out, json.dumps(doc, indent=2, ensure_ascii=False, default=str))
    return out

# ------------------------------------------------------------ rendering
