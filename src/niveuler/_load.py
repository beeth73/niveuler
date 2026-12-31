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
        _check_song_start,
        _num,
        _title_options,
        check_cue,
        check_voice,
    )
    if isinstance(path_or_dict, dict):
        d = path_or_dict
    elif isinstance(path_or_dict, str) and path_or_dict.lstrip().startswith("{"):
        d = json.loads(path_or_dict)                  # the JSON itself, as propose_cut hands it back
    else:
        d = json.loads(Path(path_or_dict).expanduser().read_text(encoding="utf-8"))
    if not isinstance(d, dict):
        raise ValueError("a timeline must be a JSON object")
    if from_agent:                  # every path first, in one pass, before any file is opened (0.1.4)
        from . import config
        config.agent_gate(_agent_paths(d))

    def fields(cls_, raw, what):
        import dataclasses
        if not isinstance(raw, dict):
            raise ValueError(f"each {what} must be an object")
        known = dataclasses.fields(cls_)
        unknown = sorted(set(raw) - {f.name for f in known})
        if unknown:
            raise ValueError(f"{what} has unknown field(s) {unknown}: remove them, or load with the niveuler that saved the file")
        missing = [f.name for f in known if f.name not in raw and f.default is dataclasses.MISSING
                   and f.default_factory is dataclasses.MISSING]
        if missing:
            raise ValueError(f"{what} is missing {missing}: add the field, or save the timeline again")   # found by fuzzing (0.1.1)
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
        s.speed = _num(f"shot {i} speed", s.speed, 0.1, 8.0)
        s.reverse, s.freeze = bool(s.reverse), bool(s.freeze)
        if not isinstance(s.hold, str) or len(s.hold) > 500:
            raise ValueError(f"shot {i}: hold is the reason for a hold, text of at most 500 characters")
        if s.lut is not None:
            from . import grade
            if not isinstance(s.lut, str):
                raise ValueError(f"shot {i}: lut must be a path to a .cube file")
            grade.read_cube(s.lut)
        s.lut_fade = _num(f"shot {i} lut_fade", s.lut_fade, 0.0, 600.0)
        s.speed_to = _num(f"shot {i} speed_to", s.speed_to, 0.0, 8.0)
        s.keep_pitch = bool(s.keep_pitch)
        if s.lut_from is not None:
            from . import grade
            if not isinstance(s.lut_from, str) or not s.lut:
                raise ValueError(f"shot {i}: lut_from is a path to a .cube file, and needs a lut to fade into")
            grade.read_cube(s.lut_from)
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
            raise ValueError(f"title {i}: there is no shot {t.shot}: give a shot number from 1 to the last")
        t.within = bool(t.within) and t.shot is not None
    music = fields(Song, d["song"], "song") if d.get("song") else None
    if music is not None:
        music.start = _num("song start", music.start, 0.0, MAX_AT)
        music.gain_db = _num("song gain_db", music.gain_db, -60.0, 24.0)
    raw_songs = d.get("songs", [])
    if not isinstance(raw_songs, list) or len(raw_songs) > 100:
        raise ValueError("songs must be a list of at most 100")
    if raw_songs and music is None:
        raise ValueError("further songs need a first song: add song first, or move these under it")
    more = []
    for i, raw in enumerate(raw_songs, 1):
        s = fields(Song, raw, "song")
        if not isinstance(s.source, str):
            raise ValueError(f"song {i + 1}: source must be a path")
        s.start = _num(f"song {i + 1} start", s.start, 0.0, MAX_AT)
        s.gain_db = _num(f"song {i + 1} gain_db", s.gain_db, -60.0, 24.0)
        s.at = _num(f"song {i + 1} at", s.at, 0.0, MAX_AT, lo_open=True)
        s.fade = _num(f"song {i + 1} fade", s.fade, 0.0, 30.0)
        if not isinstance(s.match, bool):
            raise ValueError(f"song {i + 1}: match must be true or false")
        more.append(s)
    if music is not None:
        music.at, music.fade = 0.0, 0.0
    tl.songs = sorted(more, key=lambda s: s.at)
    if music is not None and Path(music.source).is_file():
        _check_song_start(music)
    tl.shots, tl.titles, tl.music = shots, titles, music
    tl.snapped = d.get("snapped") if isinstance(d.get("snapped"), str) else None
    notes = d.get("notes", [])
    if not isinstance(notes, list):
        raise ValueError("notes must be a list")   # found by fuzzing (0.1.1)
    dis = d.get("disclosure")
    if dis is not None:
        if not isinstance(dis, dict) or set(dis) != {"lines", "extra", "seconds"} or \
                not all(isinstance(v, list) and all(isinstance(s, str) and len(s) <= 200 for s in v) and len(v) <= 20
                        for v in (dis["lines"], dis["extra"])):
            raise ValueError("disclosure is {\"lines\", \"extra\", \"seconds\"} as tl.disclose() wrote it: remove it and call tl.disclose() again")
        tl.disclosure = {"lines": list(dis["lines"]), "extra": list(dis["extra"]),
                         "seconds": _num("disclosure seconds", dis["seconds"], 1.0, 30.0)}
    end = d.get("ending")
    if end is not None:
        if not isinstance(end, dict) or set(end) != {"on", "at", "tail", "score"} or end["on"] not in ("cadence", "tonic"):
            raise ValueError("ending is {\"on\", \"at\", \"tail\", \"score\"} as tl.end() wrote it: remove it and call tl.end() again")
        tl.ending = {"on": end["on"], "at": _num("ending at", end["at"], 0.0, 1e6),
                     "tail": _num("ending tail", end["tail"], 0.0, 30.0), "score": _num("ending score", end["score"], -10, 10)}
    acc = d.get("accepted", [])
    if not isinstance(acc, list) or len(acc) > 500:
        raise ValueError("accepted must be a list of at most 500")
    for r in acc:
        if not isinstance(r, dict) or set(r) - {"match", "by", "why"} or r.get("by") not in ("kind", "words") or \
                not isinstance(r.get("match"), str) or not isinstance(r.get("why"), str) or not r["why"].strip():
            raise ValueError("each accepted note is {\"match\", \"by\": \"kind\" or \"words\", \"why\"}")
        if from_agent and _silences_disclosure(r):
            raise ValueError("an agent cannot accept the notes about disclosure: whether a film says what in it was "
                             "made is the person's choice, made with tl.accept in their own code")
    tl.accepted = [{"match": r["match"][:2000], "by": r["by"], "why": r["why"][:500]} for r in acc]
    tl.notes = [notes_mod.load(n) for n in notes[:100]]
    tl._kept = list(tl.notes)
    edits = d.get("edits", [])
    if not isinstance(edits, list):
        raise ValueError("edits must be a list")
    tl.edits = [notes_mod.load(n) for n in edits[:1000]]
    lin = d.get("lineage")
    if lin is not None:
        if not isinstance(lin, dict) or set(lin) - {"name", "version", "file", "parent", "saved"}:
            raise ValueError("lineage must be an object of name, version, file, parent and saved")
        for k, v in lin.items():
            if v is not None and not (isinstance(v, str) and len(v) <= 200 or k == "version" and isinstance(v, int)
                                      and not isinstance(v, bool)):
                raise ValueError(f"lineage {k} must be text (version a whole number)")
        tl.lineage = dict(lin)
    if d.get("conform") not in (None, "resample"):
        raise ValueError("conform is \"resample\" or left out")
    tl.conform = d.get("conform")
    dis = d.get("dissolves", {})
    if not isinstance(dis, dict):
        raise ValueError("dissolves must be an object")
    tl.dissolves = {int(k): _num(f"dissolve {k}", v, 0.0, 10.0, lo_open=True) for k, v in dis.items()}
    from . import _layers
    raw_layers = d.get("layers", [])
    if not isinstance(raw_layers, list) or len(raw_layers) > _layers.MAX_LAYERS:
        raise ValueError(f"layers must be a list of at most {_layers.MAX_LAYERS}")
    tl.layers = [_layers.check(fields(_layers.Layer, raw, "layer"), f"layer {i}") for i, raw in enumerate(raw_layers, 1)]
    trk = d.get("tracks", {})
    if not isinstance(trk, dict) or len(trk) > 64 or not all(isinstance(v, dict) for v in trk.values()):
        raise ValueError("tracks must be an object of track names to their settings")
    for name, s in trk.items():
        if set(s) - {"gain_db", "mute", "solo", "pan", "bus"}:
            raise ValueError(f"track {name!r} has unknown setting(s) {sorted(set(s) - {'gain_db', 'mute', 'solo', 'pan', 'bus'})}: remove the setting")
        tl.track(name, **s)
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
        c = check_cue(fields(Cue, raw, "sound"), f"sound {i}")
        tl._sound_track(c.track)
        tl.cues.append(c)
    voices = d.get("narration", [])
    if not isinstance(voices, list) or len(voices) > 100:
        raise ValueError("narration must be a list of at most 100")
    for i, raw in enumerate(voices, 1):
        v = check_voice(fields(Voice, raw, "narration"), f"narration {i}")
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
    cues = d.get("cues", [])
    if not isinstance(cues, list) or len(cues) > 5000:
        raise ValueError("cues must be a list of at most 5000")
    for i, c in enumerate(cues, 1):
        if not isinstance(c, dict) or set(c) - {"name", "on", "frames", "kind"}:
            raise ValueError(f"cue {i} must be an object of name, on, frames and kind")
        tl.cue(c.get("name"), on=c.get("on", ""), frames=c.get("frames", 0), kind=c.get("kind", "cue"))
    if d.get("client_notes"):
        from . import _pipeline
        tl.client_notes = _pipeline.check_client_notes(d["client_notes"])
    if d.get("vow") is not None:
        v = d["vow"]
        if not isinstance(v, dict) or not isinstance(v.get("rules"), list) or not isinstance(v.get("reasons", {}), dict):
            raise ValueError("vow must be an object of rules (a list) and reasons (an object)")
        from ._vow import vow
        tl.vow = vow(*v["rules"])
        tl.vow_reasons = {str(k)[:200]: str(x)[:500] for k, x in v.get("reasons", {}).items()}
    if d.get("consent") is not None:
        from .consent import Register
        tl.consent = Register.from_people(d["consent"])
    amb = d.get("room")
    if amb is not None:
        if not isinstance(amb, dict) or set(amb) - {"level_db", "room", "tracks"}:
            raise ValueError("room must be an object of level_db, room and tracks")
        tl.room(amb.get("level_db", -18.0), room=amb.get("room", "hall"),
                tracks=tuple(amb.get("tracks", ("music", "effects"))))
    if from_agent:                  # the LUTs as the grade resolved them (a look's name to its file), once more
        from . import config
        config.agent_gate([("a LUT", s.lut) for s in shots if s.lut] +
                          [("a LUT", s.lut_from) for s in shots if s.lut_from] +
                          ([("the grade's LUT", tl.grading.lut)] if tl.grading is not None and tl.grading.lut else []))
    return tl


def _agent_paths(d: dict) -> list[tuple[str, str]]:
    """Every path in a timeline's JSON, named for the error: shots and their LUTs, the song, the grade's LUT,
    sound effects and narration. Anything that is not text is left to the field checks, which refuse it."""
    out: list[tuple[str, object]] = []

    def rows(key):
        v = d.get(key)
        return [r for r in v if isinstance(r, dict)] if isinstance(v, list) else []

    for i, s in enumerate(rows("shots"), 1):
        out += [(f"shot {i}", s.get("source")), (f"shot {i}'s LUT", s.get("lut")),
                (f"shot {i}'s LUT to fade from", s.get("lut_from"))]
    song, grade = d.get("song"), d.get("grade")
    if isinstance(song, dict):
        out.append(("the song", song.get("source")))
    if isinstance(grade, dict):
        out.append(("the grade's LUT", grade.get("lut")))
    out += [(f"song {i}", s.get("source")) for i, s in enumerate(rows("songs"), 2)]
    out += [(f"layer {i}", x.get("source")) for i, x in enumerate(rows("layers"), 1)]
    out += [(f"sound {i}", c.get("source")) for i, c in enumerate(rows("sounds"), 1)]
    out += [(f"narration {i}", v.get("source")) for i, v in enumerate(rows("narration"), 1)]
    return [(what, str(p)) for what, p in out if isinstance(p, str)]


def _silences_disclosure(rule: dict) -> bool:
    """Whether an acceptance would hold back a note about disclosure (audit, 0.1.4: an agent's JSON could)."""
    m = rule["match"]
    if rule["by"] == "kind":
        return m.startswith("disclose") or (m.endswith(".") and "disclose.".startswith(m))
    low = m.lower()
    return "disclos" in low or "not filmed" in low or "made, not" in low
