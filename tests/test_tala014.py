# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Cycles, nyas and tihais (0.1.4): every signal is made here with numpy, so the true sam, held notes and tihai
landings are known exactly."""
import json

import numpy as np
import pytest

import niveuler as nl
from niveuler import _tala, audio, sound
from niveuler import notes as notes_mod

from .conftest import needs_ffmpeg

SR = sound.ASR
BASS = {name: t.bass for name, t in _tala.TALAS.items()}


def _stroke(kind: str, amp: float, rng) -> np.ndarray:
    """A tabla-like stroke: the bayan's low thump that glides down, the dayan's ringing tone, or a dry closed one."""
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    x = np.zeros(n)
    if kind == "dha":
        f = 95 * (1 + 0.4 * np.exp(-t / 0.03))
        x += np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.18)
    if kind in ("dha", "na"):
        x += 0.6 * (np.sin(2 * np.pi * 1100 * t) + 0.4 * np.sin(2 * np.pi * 2200 * t)) * np.exp(-t / 0.06)
    if kind == "ti":
        x += 0.5 * np.sin(2 * np.pi * 1700 * t) * np.exp(-t / 0.02)
    x[:int(0.004 * SR)] += 0.3 * rng.standard_normal(int(0.004 * SR))
    return amp * x


def theka(tala: str, bpm: float, cycles: int, *, bpm_end: float | None = None, tihai_in: int | None = None,
          empty_khali: bool = False, noise: float = 0.0, seed: int = 0):
    """A theka: "dha" (bass and treble) on the bhari matras, a quieter "na" on the khali ones, a louder dha on sam.
    The laya may speed up (bpm to bpm_end). With tihai_in=c the end of avartan c is a tihai: three strokes and a
    rest, three times, the third ending on the next sam. Returns the audio and the true sam times."""
    rng = np.random.default_rng(seed)
    pat = BASS[tala]
    L = len(pat)
    total = L * cycles + 1
    times, t = [], 1.0
    for i in range(total):
        times.append(t)
        t += 60 / (bpm * ((bpm_end or bpm) / bpm) ** (i / total))
    y = np.zeros(int((t + 2) * SR))
    tihai: dict[int, int] = {}
    rests: set[int] = set()
    if tihai_in is not None:
        s = (tihai_in + 1) * L
        for r in range(3):
            e = s - (2 - r) * 4
            tihai.update({e - 2 + q: q for q in range(3)})
        rests = {s - 7, s - 3}
    for i, ti in enumerate(times):
        m = i % L
        if i in rests:
            continue
        if i in tihai:
            kind, amp = [("ti", 1.6), ("na", 0.7), ("dha", 1.8)][tihai[i]]
        else:
            if empty_khali and tala == "teentaal" and 8 <= m <= 11:
                continue
            kind = "dha" if pat[m] else "na"
            amp = (1.8 if m == 0 else 0.8) * (0.9 + 0.2 * rng.random()) * (1.0 if pat[m] else 0.7)
        x = _stroke(kind, amp, rng)
        a = int(ti * SR)
        y[a:a + len(x)] += x[:len(y) - a]
    y += noise * rng.standard_normal(len(y))
    return (0.8 * y / np.abs(y).max()).astype(np.float32), np.array([times[c * L] for c in range(cycles + 1)])


def alaap(seed: int = 0, tonic: float = 146.8):
    """A drone (Sa and Pa with harmonics) and a sung-like line: a descent onto a held Sa at 6.2 s, a rise to a held
    Pa at 13 s (held, but not a resolution) and a descent onto a held Ga at 19.6 s."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(24 * SR)) / SR
    drone = sum(a / h * np.sin(2 * np.pi * f * h * t + rng.random() * 6)
                for f, a in ((tonic / 2, .3), (tonic * 0.75, .2), (tonic, .25)) for h in range(1, 8))
    segs = [(2, 4, 1.5, 1.68), (4, 5.5, 1.68, 1.25), (5.5, 6.2, 1.25, 1.12), (6.2, 9.2, 1, 1),
            (11, 13, 1.33, 1.5), (13, 15, 1.5, 1.5), (17, 19, 1.68, 1.4), (19, 19.6, 1.4, 1.25), (19.6, 22, 1.25, 1.25)]
    f = np.zeros_like(t)
    amp = np.zeros_like(t)
    for a, b, f0, f1 in segs:
        i = (t >= a) & (t < b)
        f[i] = tonic * f0 * (f1 / f0) ** ((t[i] - a) / (b - a))
        amp[i] = 1
    amp = np.convolve(amp, np.ones(800) / 800, mode="same")
    ph = 2 * np.pi * np.cumsum(np.where(f > 0, f * (1 + 0.004 * np.sin(2 * np.pi * 5.5 * t)), tonic)) / SR
    voice = sum(0.5 / h * np.sin(h * ph) for h in range(1, 7)) * amp
    y = 0.4 * drone / np.abs(drone).max() + 0.5 * voice
    return (0.8 * y / np.abs(y).max()).astype(np.float32)


def _err(got, truth) -> float:
    return max(float(np.min(np.abs(np.asarray(got) - s))) for s in truth)


# ---------------------------------------------------------------- cycles

@pytest.mark.parametrize("bpm", [40, 100, 200])
def test_teentaal_rows_have_sam_khali_and_laya(bpm):
    y, sams = theka("teentaal", bpm, max(3, int(36 / (16 * 60 / bpm))))
    cm = _tala.cycles(y)
    assert cm.tala == "teentaal" and cm.confidence >= _tala.SURE and cm.question is None
    assert len(cm.sams) == len(sams) and _err(cm.sams, sams) < 0.01          # sam within 10 ms
    r = cm.rows
    assert list(r["avartan"]) == list(range(1, len(sams))) and set(r["matras"]) == {16}
    spm = 60 / bpm
    assert np.allclose(r["khali_s"] - r["sam_s"], 8 * spm, atol=0.01)          # khali on matra 9
    assert np.allclose(r["laya"], bpm, rtol=0.02)
    assert set(r["laya_name"]) == {_tala.laya_name(bpm)}
    d = cm.to_dict()
    json.dumps(d)
    assert d["kind"] == "cycle_map" and d["tala"] == "teentaal" and len(d["rows"]) == len(r)
    assert "teentaal" in str(cm) and "avartans" in str(cm)


def test_a_laya_that_speeds_up_is_followed():
    y, sams = theka("teentaal", 60, 6, bpm_end=95)
    cm = _tala.cycles(y)
    assert cm.tala == "teentaal" and _err(cm.sams, sams) < 0.01
    laya = list(cm.rows["laya"])
    assert laya == sorted(laya) and laya[0] < 66 and laya[-1] > 85
    assert "-" in str(cm).split("laya ")[1].split(" ")[0]                     # a range, not one number


def test_an_empty_khali_still_reads_as_teentaal():
    y, sams = theka("teentaal", 100, 5, empty_khali=True)
    cm = _tala.cycles(y)
    assert cm.tala == "teentaal" and _err(cm.sams, sams) < 0.01


@pytest.mark.parametrize("tala,bpm", [("jhaptaal", 110), ("jhaptaal", 45), ("rupak", 100), ("rupak", 200),
                                      ("ektaal", 150), ("ektaal", 50)])
def test_jhaptaal_rupak_and_ektaal(tala, bpm):
    T = _tala.TALAS[tala]
    y, sams = theka(tala, bpm, max(3, int(36 / (T.matras * 60 / bpm))), seed=1)
    cm = _tala.cycles(y)
    assert cm.tala == tala and cm.matras == T.matras and _err(cm.sams, sams) < 0.01
    off = (T.khali[0] - 1) * 60 / bpm
    assert np.allclose(cm.rows["khali_s"] - cm.rows["sam_s"], off, atol=0.01)   # rupak: khali is the sam itself


def test_a_given_tala_is_used_and_a_wrong_one_is_questioned():
    y, sams = theka("teentaal", 120, 5)
    given = _tala.cycles(y, tala="teentaal")
    assert given.given and given.tala == "teentaal" and _err(given.sams, sams) < 0.01
    wrong = _tala.cycles(y, tala="jhaptaal")
    assert wrong.tala is None and wrong.sams == [] and wrong.grid("sam") == []
    assert "teentaal" in wrong.question and "?" in wrong.question
    assert notes_mod.of(wrong.notes, "tala.ask")
    with pytest.raises(ValueError, match="teentaal"):
        _tala.cycles(y, tala="dadra")


def _metronome():
    y = np.zeros(SR * 40)
    rng = np.random.default_rng(0)
    for i in range(70):
        x = _stroke("dha", 1.0, rng)
        a = int((1 + i * 0.5) * SR)
        y[a:a + len(x)] += x
    return y.astype(np.float32)


@pytest.mark.parametrize("what", ["noise", "equal strokes", "random strokes", "silence"])
def test_unclear_input_gives_low_confidence_and_a_question(what):
    rng = np.random.default_rng(3)
    if what == "noise":
        y = 0.3 * rng.standard_normal(SR * 40)
    elif what == "equal strokes":
        y = _metronome()
    elif what == "random strokes":
        y = np.zeros(SR * 40)
        for t in np.sort(rng.uniform(0, 38, 80)):
            x = _stroke(str(rng.choice(["dha", "na", "ti"])), 1.0, rng)
            y[int(t * SR):int(t * SR) + len(x)] += x
    else:
        y = np.zeros(SR * 30)
    cm = _tala.cycles(np.asarray(y, np.float32))
    assert cm.confidence < _tala.SURE and cm.tala is None and not cm.sure
    assert cm.sams == [] and cm.grid("sam") == [] and cm.grid("khali") == [] and cm.tihais == []
    assert cm.question and "?" in cm.question and notes_mod.of(cm.notes, "tala.ask")
    assert cm.question in str(cm)


# ---------------------------------------------------------------- nyas

def test_held_notes_after_a_resolution_are_found_and_preferred():
    cm = _tala.cycles(alaap())
    assert cm.tala is None and cm.question                                    # alaap has no tala, and says so
    got = {round(n["time_s"]): n for n in cm.nyas}
    assert len(cm.nyas) == 3, cm.nyas
    near = [min(cm.nyas, key=lambda n: abs(n["time_s"] - t)) for t in (6.2, 13.0, 19.6)]
    assert [abs(n["time_s"] - t) < 0.25 for n, t in zip(near, (6.2, 13.0, 19.6))] == [True] * 3, got
    assert [n["resolved"] for n in near] == [True, False, True]
    assert near[0]["on_sa"] and near[0]["descent"] and near[0]["held_s"] > 2.5
    assert cm.tonic_hz and abs(1200 * np.log2(cm.tonic_hz / 146.8)) < 30
    pref, reach = cm.preferred("nyas")
    assert len(pref) == 2 and reach == 3.0
    assert cm.grid("nyas") == sorted(n["time_s"] for n in cm.nyas)
    assert "held notes" in str(cm) and notes_mod.of(cm.notes, "tala.nyas")


def test_noise_and_tabla_have_no_held_notes():
    rng = np.random.default_rng(0)
    assert _tala.cycles((0.3 * rng.standard_normal(SR * 20)).astype(np.float32)).nyas == []
    assert _tala.cycles(theka("teentaal", 100, 4)[0]).nyas == []


# ---------------------------------------------------------------- tihais

@pytest.mark.parametrize("tala,bpm,cycles,at,end", [("teentaal", 100, 6, 3, None), ("teentaal", 45, 5, 2, None),
                                                    ("teentaal", 70, 8, 4, 95), ("jhaptaal", 120, 8, 4, None),
                                                    ("ektaal", 120, 8, 4, None)])
def test_a_tihai_is_found_with_its_third_landing_on_sam(tala, bpm, cycles, at, end):
    y, sams = theka(tala, bpm, cycles, tihai_in=at, bpm_end=end)
    cm = _tala.cycles(y)
    assert cm.tala == tala and len(cm.tihais) == 1, cm.tihais
    x = cm.tihais[0]
    assert abs(x["landings_s"][2] - sams[at + 1]) < 0.01                      # the third lands on sam
    gaps = np.diff(x["landings_s"])
    assert abs(gaps[0] - gaps[1]) < 0.05 * gaps[0] + 0.02                     # three equal steps
    assert x["start_s"] < x["landings_s"][0] and x["confidence"] > 0.5
    assert cm.grid("tihai") == [x["landings_s"][2]]
    assert "tihai" in str(cm)


def test_a_plain_theka_has_no_tihai():
    for tala, bpm in (("teentaal", 80), ("jhaptaal", 140), ("rupak", 100), ("ektaal", 220)):
        T = _tala.TALAS[tala]
        assert _tala.cycles(theka(tala, bpm, max(4, int(40 / (T.matras * 60 / bpm))), seed=3)[0]).tihais == []


# ---------------------------------------------------------------- analyze and the timeline

def _wav(tmp_path, name, y):
    p = tmp_path / name
    audio.write_plan(np.stack([y, y], 1), p, sr=SR).apply()
    return p


@needs_ffmpeg
def test_analyze_keeps_its_map_and_adds_cycles_only_when_asked(tmp_path):
    y, sams = theka("teentaal", 100, 5)
    p = _wav(tmp_path, "teentaal.wav", y)
    plain = sound.analyze(p)
    assert not hasattr(plain, "cycles")
    before = sorted(x.name for x in (nl.cache.root() / "songs").iterdir())
    song = sound.analyze(p, system="hindustani")
    assert song.beats == plain.beats and song.bars == plain.bars and song.to_dict() == {**plain.to_dict(),
                                                                                       "cached": True,
                                                                                       "summary": song.to_dict()["summary"]}
    assert song.cycles.tala == "teentaal" and _err(song.cycles.sams, sams) < 0.01
    after = sorted(x.name for x in (nl.cache.root() / "songs").iterdir())
    assert set(before) < set(after)                                          # its own cache file, the map's untouched
    again = sound.analyze(p, tala="teentaal")
    assert again.cycles.given and _err(again.cycles.sams, sams) < 0.01
    cached = sound.analyze(p, system="hindustani")
    assert cached.cycles.to_dict() == song.cycles.to_dict()
    with pytest.raises(ValueError, match="hindustani"):
        sound.analyze(p, system="carnatic")


@needs_ffmpeg
def test_snapping_to_sam_prefers_the_tihai_and_notes_what_crosses_it(tmp_path):
    y, sams = theka("teentaal", 100, 6, tihai_in=3)                 # sams 1.0, 10.6, ... 39.4 (the tihai), 49.0
    p = _wav(tmp_path, "tihai.wav", y)
    photo = nl.example("photo")
    tl = nl.Timeline(size=(320, 180)).add(photo, seconds=10).add(photo, seconds=23).add(photo, seconds=8).song(p)
    tl.snap("sam")
    cuts = tl.cuts()
    assert abs(cuts[0] - sams[1]) < 0.01                            # plain sam: nearest
    assert abs(cuts[1] - sams[4]) < 0.01                            # 33.6 s: the tihai's landing (39.4), not 29.8
    assert tl.snapped == "sam"
    tl.title("Raag", at=35.0, seconds=2.0)
    tl.dissolve([2])
    crossed = notes_mod.of(tl.notes, "tala.tihai_crossed")
    assert {n.data["what"] for n in crossed} == {"title", "dissolve"} and 2 in tl.dissolves
    assert "kept because it was asked for" in str([n for n in crossed if n.data["what"] == "dissolve"][0])
    assert _tala.tihai_spans(tl, cuts=[2], asked=set()) == set()   # one already placed stays
    del tl.dissolves[2]
    assert _tala.tihai_spans(tl, cuts=[2], asked=set()) == {2}      # picked automatically: left hard


@needs_ffmpeg
def test_snapping_khali_and_an_unsure_tala_leaves_cuts_with_its_question(tmp_path):
    y, sams = theka("teentaal", 100, 4)
    p = _wav(tmp_path, "t.wav", y)
    photo = nl.example("photo")
    tl = nl.Timeline(size=(320, 180)).add(photo, seconds=6).add(photo, seconds=6).song(p)
    tl.snap("khali")
    assert abs(tl.cuts()[0] - (sams[0] + 8 * 0.6)) < 0.01           # khali of the first avartan, 5.8 s
    q = _wav(tmp_path, "metronome.wav", _metronome())
    tl2 = nl.Timeline(size=(320, 180)).add(photo, seconds=6).add(photo, seconds=6).song(q)
    tl2.snap("sam")
    assert [s.seconds for s in tl2.shots] == [6, 6] and tl2.snapped is None
    assert any("cuts left where they were" in n and "?" in n for n in tl2.notes)
    tl3 = nl.Timeline(size=(320, 180)).add(photo, seconds=6).add(photo, seconds=6).song(q)
    tl3.snap("nyas")
    assert any("no held note" in n or "no sung" in n for n in tl3.notes) and [s.seconds for s in tl3.shots] == [6, 6]


@needs_ffmpeg
def test_alaap_cuts_on_a_resolved_held_note(tmp_path):
    p = _wav(tmp_path, "alaap.wav", alaap())
    photo = nl.example("photo")
    tl = nl.Timeline(size=(320, 180)).add(photo, seconds=8).add(photo, seconds=11).add(photo, seconds=4).song(p)
    tl.snap("nyas")
    cuts = tl.cuts()
    cm = sound.analyze(p, system="hindustani").cycles
    resolved = [n["time_s"] for n in cm.nyas if n["resolved"]]
    assert min(abs(cuts[0] - r) for r in resolved) < 0.01           # 8 s: the held Sa at 6.2, not even time
    assert min(abs(cuts[1] - r) for r in resolved) < 0.01           # about 17 s: the resolved Ga at 19.6
    assert tl.snapped == "nyas"


def test_a_window_heard_at_three_times_the_beat_is_folded_back():
    # found in review: a window at 3x the period was halved to 1.5x (the factor 2 was tried first) and kept there
    import niveuler._tala as T
    fps, n = 100.0, 6000
    periods = iter([0.5, 0.5, 1.5, 1.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5] * 10)
    real = T._period_of
    T._period_of = lambda oe, fps: (next(periods), 0.9)
    try:
        per, _ = T._local_periods(np.zeros(n), fps)
    finally:
        T._period_of = real
    assert np.allclose(per, 0.5), sorted(set(np.round(per, 3)))
