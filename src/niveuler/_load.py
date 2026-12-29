# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Reading a saved timeline back, every field checked (Timeline.load; split from timeline.py in 0.1.4)."""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import notes as notes_mod


def load(cls, path_or_dict, *, from_agent: bool = False):
    from .timeline import (
        MAX_AT,
        MAX_SECONDS,
        MAX_SHOTS,
        MAX_WORDS,
        Cue,
        Shot,
        Song,
        Title,
        Voice,
        _check_pan,
        _check_song_start,
        _num,
        _pan_value,
        _title_options,
    )
    if isinstance(path_or_dict, dict):
        d = path_or_dict
    elif isinstance(path_or_dict, str) and path_or_dict.lstrip().startswith("{"):
        d = json.loads(path_or_dict)                  # the JSON itself, as propose_cut hands it back
    else:
        d = json.loads(Path(path_or_dict).expanduser().read_text(encoding="utf-8"))
    if not isinstance(d, dict):
        raise ValueError("a timeline must be a JSON object")

    def fields(cls_, raw, what):
        import dataclasses
        if not isinstance(raw, dict):
            raise ValueError(f"each {what} must be an object")
        known = dataclasses.fields(cls_)
        unknown = sorted(set(raw) - {f.name for f in known})
        if unknown:
            raise ValueError(f"{what} has unknown field(s) {unknown}")
        missing = [f.name for f in known if f.name not in raw and f.default is dataclasses.MISSING
                   and f.default_factory is dataclasses.MISSING]
        if missing:
            raise ValueError(f"{what} is missing {missing}")   # found by fuzzing (0.1.1)
        return cls_(**raw)

    size = d.get("size")
    if not (isinstance(size, list | tuple) and len(size) == 2):
        raise ValueError("size must be [width, height]")
    tl = cls(size=tuple(size), fps=d.get("fps"))
    for what in ("shots", "titles"):
        if not isinstance(d.get(what, []), list) or len(d.get(what, [])) > MAX_SHOTS:
            raise ValueError(f"{what} must be a list of at most {MAX_SHOTS}")
    shots = [fields(Shot, s, "shot") for s in d.get("shots", [])]
    for i, s in enumerate(shots, 1):
        if not isinstance(s.source, str):
            raise ValueError(f"shot {i}: source must be a path")
        s.start = _num(f"shot {i} start", s.start, 0.0, MAX_AT)
        s.seconds = _num(f"shot {i} seconds", s.seconds, 0.0, MAX_SECONDS, lo_open=True)
        s.still, s.sound, s.voice = bool(s.still), bool(s.sound), bool(s.voice)
        s.lead = _num(f"shot {i} lead", s.lead, 0.0, 30.0)
        s.tail = _num(f"shot {i} tail", s.tail, 0.0, 30.0)
        if not isinstance(s.id, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", s.id):
            raise ValueError(f"shot {i}: id must be 1 to 64 letters, digits, dots, dashes or underscores")
        if s.lut is not None:
            from . import grade
            if not isinstance(s.lut, str):
                raise ValueError(f"shot {i}: lut must be a path to a .cube file")
            if from_agent:                              # refused before the file is opened at all
                from . import config
                ok, why = config.allowed_for_agents(s.lut)
                if not ok:
                    raise PermissionError(f"an agent may not use the LUT {s.lut}: {why}")
            grade.read_cube(s.lut)
    if len({s.id for s in shots}) < len(shots):
        raise ValueError("two shots share an id; each shot's id must be its own")
    titles = [fields(Title, t, "title") for t in d.get("titles", [])]
    for i, t in enumerate(titles, 1):
        if not isinstance(t.words, str) or len(t.words) > MAX_WORDS:
            raise ValueError(f"title {i}: words must be text of at most {MAX_WORDS} characters")
        t.at = _num(f"title {i} at", t.at, 0.0, MAX_AT)
        t.seconds = _num(f"title {i} seconds", t.seconds, 0.0, MAX_SECONDS, lo_open=True)
        if t.options is not None and not isinstance(t.options, dict):
            raise ValueError(f"title {i}: options must be an object")   # found by fuzzing (0.1.1)
        t.options = _title_options(dict(t.options or {}), tl.size)
        from .text import check_fits
        check_fits(t.words, frame=tl.size, **t.options)
        if t.shot is not None and not (isinstance(t.shot, int) and 1 <= t.shot <= len(shots)):
            raise ValueError(f"title {i}: there is no shot {t.shot}")
        t.within = bool(t.within) and t.shot is not None
    music = fields(Song, d["song"], "song") if d.get("song") else None
    if music is not None:
        music.start = _num("song start", music.start, 0.0, MAX_AT)
        music.gain_db = _num("song gain_db", music.gain_db, -60.0, 24.0)
    if from_agent:                                      # before any file is looked at, so an error never
        from . import config  # tells an agent what exists outside its folders
        for src in [s.source for s in shots] + ([music.source] if music else []):
            ok, why = config.allowed_for_agents(src)
            if not ok:
                raise ValueError(f"refused: {why}")
    if music is not None and Path(music.source).is_file():
        _check_song_start(music)
    tl.shots, tl.titles, tl.music = shots, titles, music
    tl.snapped = d.get("snapped") if isinstance(d.get("snapped"), str) else None
    notes = d.get("notes", [])
    if not isinstance(notes, list):
        raise ValueError("notes must be a list")   # found by fuzzing (0.1.1)
    tl.notes = [notes_mod.load(n) for n in notes[:100]]
    tl._kept = list(tl.notes)
    edits = d.get("edits", [])
    if not isinstance(edits, list):
        raise ValueError("edits must be a list")
    tl.edits = [notes_mod.load(n) for n in edits[:1000]]
    dis = d.get("dissolves", {})
    if not isinstance(dis, dict):
        raise ValueError("dissolves must be an object")
    tl.dissolves = {int(k): _num(f"dissolve {k}", v, 0.0, 10.0, lo_open=True) for k, v in dis.items()}
    fx = d.get("sound_effects", {})
    if not isinstance(fx, dict) or not all(isinstance(v, list) for v in fx.values()):
        raise ValueError("sound_effects must be an object of track names to lists of setting names")
    for track, names in fx.items():
        tl.effects(str(track), *names)                          # names only, each checked (D66)
    g = d.get("grade")
    if g is not None:
        if not isinstance(g, dict) or set(g) - {"look", "lut", "strength", "exposure", "contrast", "saturation",
                                                 "warmth", "tint"}:
            raise ValueError("grade must be an object of look, lut, strength, exposure, contrast, saturation, "
                             "warmth and tint")
        for k in ("look", "lut"):
            if g.get(k) is not None and not isinstance(g[k], str):
                raise ValueError(f"grade {k} must be text")
        for k in ("strength", "exposure", "contrast", "saturation", "warmth", "tint"):
            if g.get(k) is not None and (isinstance(g[k], bool) or not isinstance(g[k], (int, float))):
                raise ValueError(f"grade {k} must be a number")
        if from_agent and isinstance(g.get("lut"), str):
            from . import config
            ok, why = config.allowed_for_agents(g["lut"])
            if not ok:
                raise PermissionError(f"an agent may not use the LUT {g['lut']}: {why}")
        tl.grade(**g)
    if d.get("letterbox") is not None:
        tl.letterbox(d["letterbox"])
    vol = d.get("volume", {})
    if not isinstance(vol, dict) or not all(isinstance(v, list) and len(v) == 2 and all(isinstance(x, list) for x in v)
                                            for v in vol.values()):
        raise ValueError("volume must be an object of track names to [times, gains in dB]")
    for track, (ts, gs) in vol.items():
        tl.volume(str(track), ts, gs)
    cues = d.get("sounds", [])
    if not isinstance(cues, list) or len(cues) > MAX_SHOTS:
        raise ValueError(f"sounds must be a list of at most {MAX_SHOTS}")
    for i, raw in enumerate(cues, 1):
        c = fields(Cue, raw, "sound")
        if not isinstance(c.source, str):
            raise ValueError(f"sound {i}: source must be a path")
        c.at = _num(f"sound {i} at", c.at, 0.0, MAX_AT)
        c.gain_db = _num(f"sound {i} gain_db", c.gain_db, -60.0, 24.0)
        c.offset = _num(f"sound {i} offset", c.offset, 0.0, MAX_SECONDS)
        if c.seconds is not None:
            c.seconds = _num(f"sound {i} seconds", c.seconds, 0.0, MAX_SECONDS, lo_open=True)
        if c.align not in ("attack", "peak", "start"):
            raise ValueError(f"sound {i}: align must be attack, peak or start")
        _check_pan(c.pan)
        c.pan = _pan_value(c.pan)
        for k in ("licence", "credit"):
            v = getattr(c, k)
            if v is not None and (not isinstance(v, str) or len(v) > 500):
                raise ValueError(f"sound {i}: {k} must be text of at most 500 characters")
        if from_agent:
            from . import config
            ok, why = config.allowed_for_agents(c.source)
            if not ok:
                raise PermissionError(f"an agent may not use the sound {c.source}: {why}")
        tl.cues.append(c)
    voices = d.get("narration", [])
    if not isinstance(voices, list) or len(voices) > 100:
        raise ValueError("narration must be a list of at most 100")
    for i, raw in enumerate(voices, 1):
        v = fields(Voice, raw, "narration")
        if not isinstance(v.source, str):
            raise ValueError(f"narration {i}: source must be a path")
        v.at = _num(f"narration {i} at", v.at, 0.0, MAX_AT)
        v.start = _num(f"narration {i} start", v.start, 0.0, MAX_AT)
        v.gain_db = _num(f"narration {i} gain_db", v.gain_db, -60.0, 24.0)
        if v.seconds is not None:
            v.seconds = _num(f"narration {i} seconds", v.seconds, 0.0, MAX_SECONDS * 6, lo_open=True)
        if from_agent:
            from . import config
            ok, why = config.allowed_for_agents(v.source)
            if not ok:
                raise PermissionError(f"an agent may not use the voice {v.source}: {why}")
        tl.voices.append(v)
    caps = d.get("captions", [])
    if not isinstance(caps, list) or len(caps) > 5000:
        raise ValueError("captions must be a list of at most 5000 [start, end, words]")
    for i, c in enumerate(caps, 1):
        if not (isinstance(c, list) and len(c) == 3 and isinstance(c[2], str) and len(c[2]) <= MAX_WORDS):
            raise ValueError(f"caption {i} must be [start, end, words]")
        a = _num(f"caption {i} start", c[0], 0.0, MAX_AT)
        b = _num(f"caption {i} end", c[1], a, MAX_AT, lo_open=True)
        tl.captions.append((a, b, c[2]))
    amb = d.get("room")
    if amb is not None:
        if not isinstance(amb, dict) or set(amb) - {"level_db", "room", "tracks"}:
            raise ValueError("room must be an object of level_db, room and tracks")
        tl.room(amb.get("level_db", -18.0), room=amb.get("room", "hall"),
                tracks=tuple(amb.get("tracks", ("music", "effects"))))
    if from_agent:
        from . import config
        luts = [s.lut for s in shots if s.lut] + ([tl.grading.lut] if tl.grading is not None and tl.grading.lut else [])
        for lut in luts:
            ok, why = config.allowed_for_agents(lut)
            if not ok:
                raise PermissionError(f"an agent may not use the LUT {lut}: {why}")
    return tl
