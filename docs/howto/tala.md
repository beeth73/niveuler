# Cutting to Hindustani music: sam, khali, nyas and tihais

A beat tracker hears a pulse. Someone editing Indian classical music cuts on the cycle instead. **Sam**, the first
matra of each avartan, is where the cycle resolves, and it is the strongest place to cut. **Khali**, the "empty"
vibhag where the bayan goes quiet, is a softer one. In alaap, where there is no pulse at all, the cut belongs on a
**nyas**, a held note after the line resolves. A **tihai**, a phrase played three times that lands on sam, builds to
its third landing, and that landing is the strongest cut of all.

## The cycle table

`nl.sound.analyze(..., system="hindustani")` reads the cycle as well as the beat. The song map gains `cycles`, with
one row per avartan: its sam, khali, end, matra count, laya (matras a minute) and how well that avartan fits the
theka. If you know the tala, say so with `tala="teentaal"`. niveuler knows teentaal (16 matras, khali on 9),
jhaptaal (10), rupak (7, which starts on khali) and ektaal (12).

The example makes a teentaal theka on the spot, so it runs anywhere: "dha" (bayan and dayan) on the bhari matras, a
softer "na" on the khali ones, and a louder dha on sam.

```python
import numpy as np
import niveuler as nl

sr = 22050
def stroke(bass, amp):
    t = np.arange(int(0.35 * sr)) / sr
    x = 0.6 * np.sin(2 * np.pi * 1100 * t) * np.exp(-t / 0.06)                    # the dayan
    if bass:
        x += np.sin(2 * np.pi * np.cumsum(95 * (1 + 0.4 * np.exp(-t / 0.03))) / sr) * np.exp(-t / 0.18)
    return amp * x

theka = (1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 1, 1, 1)       # where teentaal's theka strikes the bayan
y = np.zeros(int(42 * sr))
for i in range(16 * 4 + 1):                                     # four avartans at 100 matras a minute
    a = int((1.0 + i * 0.6) * sr)
    x = stroke(theka[i % 16], 1.8 if i % 16 == 0 else 0.8 if theka[i % 16] else 0.55)
    y[a:a + len(x)] += x
y = (0.8 * y / np.abs(y).max()).astype(np.float32)
nl.audio.write_plan(np.stack([y, y], 1), "teentaal.wav", sr=sr, overwrite=True).apply()

song = nl.sound.analyze("teentaal.wav", system="hindustani")
print(song.cycles)                    # teentaal (16 matras, heard at ...), 4 avartans, laya 100 matras a minute
print(song.cycles.rows)               # avartan, sam_s, khali_s, end_s, matras, laya, laya_name, confidence
```

The song map without `system=` is exactly what it was before. The cycle table is cached separately, so asking for
it costs nothing extra the second time.

## When it is not sure, it asks

The tala is named only when the fit is clear (confidence 0.8 or more). Below that, `cycles.tala` is `None` and the
map asks a question instead of guessing: "16 matras at 0.62: teentaal? Pass tala="teentaal" if so". While a tala is
unsure, no cut snaps to its sam. If you give a tala and the music fits another one clearly better, it asks which you
meant. Every question is also a note of kind `"tala.ask"` in `cycles.notes`.

```python
drums = np.zeros(int(30 * sr))
for i in range(50):                                             # equal strokes: a pulse, but no theka
    a = int((1.0 + i * 0.5) * sr)
    drums[a:a + int(0.35 * sr)] += stroke(True, 1.0)
drums = (0.8 * drums / np.abs(drums).max()).astype(np.float32)
nl.audio.write_plan(np.stack([drums, drums], 1), "pulse.wav", sr=sr, overwrite=True).apply()

unsure = nl.sound.analyze("pulse.wav", system="hindustani").cycles
print(unsure.tala, unsure.question)                             # None, and the question
```

## Cutting on the cycle

`tl.snap("sam")` moves every cut to the nearest sam. A tihai's third landing wins over a nearer plain sam if it is
within one avartan. `snap("khali")` cuts on the khali and `snap("tihai")` on third landings only. Pass
`tala="..."` to `snap` when you know the tala.

```python
photo = nl.example("photo")
tl = nl.Timeline(size=(320, 180)).add(photo, seconds=9).add(photo, seconds=9).add(photo, seconds=9)
tl.song("teentaal.wav")
tl.snap("sam")
print(tl.cuts())                      # on the sams: 10.6 and 20.2 s
```

Once a cut is snapped to the cycle, a title or dissolve that runs across a tihai gets a note (kind
`"tala.tihai_crossed"`), because it blurs the landing. A dissolve you asked for by number is kept. One picked
automatically with `dissolve(on=...)` is left as a hard cut.

## Alaap: held notes, never even intervals

Music with no pulse cuts on held notes: `tl.snap("nyas")`. A held note is one where the line keeps a single pitch,
within about a third of a semitone, for 0.8 s or longer over the drone. If it comes after a resolution (the line
falls onto it, or it lands on the drone's Sa), it is preferred to any other held note within 3 s. If no held note is
found, the cuts stay where they were and a note says why. They are never spaced out evenly just because no beat was
found. `cycles.nyas` lists each held note with its pitch, how long it is held, and whether it resolves.

## What it can and cannot hear

It hears a tabla or pakhawaj playing the theka: bayan strokes on the bhari matras, none on the khali ones, and an
accent on sam. It follows a laya that drifts or speeds up gradually, and a khali that is left empty. It hears a sung
or played line over a steady drone. It finds a tihai played on the matras.

It cannot hear a tala whose theka nobody plays (a voice in tala with no drum, or a lehra alone), dense layakari that
hides the theka, or a laya that changes in a sudden jump. It misses a nyas ornamented wider than about a third of a
semitone, and a tihai played on subdivisions finer than the matra grid. It never names a raga. Where an avartan's
matras are uneven, or its sam is not struck, that sam is left out and a note says so. On synthetic thekas at 35 to
260 matras a minute, every sam it named was within 20 ms of the true one, and when it was unsure it asked. It has not
yet been measured on recordings.
