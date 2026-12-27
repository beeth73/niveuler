# Delivering 5.1 sound

niveuler mixes in mono, stereo, quad, 5.1 and 7.1. This guide makes a 5.1 film, places sound round the room,
writes stems and checks the result.

## The layouts

```python
import niveuler as nl

for name in ("stereo", "quad", "5.1", "7.1"):
    print(nl.layouts.get(name))
```

Speaker names and order are FFmpeg's, which are the WAV and SMPTE orders: in 5.1, front left, front right, centre,
LFE (the subwoofer channel), back left and back right. Every file niveuler writes says which speaker each channel
is.

## A 5.1 film

The `cinema` preset is 5.1 at -24 LUFS; any other preset takes `channels="5.1"`. A clip marked `voice=True` plays
from the centre speaker, where dialogue sits in film, and the song stays in the front pair: nothing is spread into
speakers it was not mixed for.

```python
nl.set_theme("cinema")
tl = nl.Timeline(size=(640, 360)).song(nl.example("song"))
tl.add(nl.example("photo"), seconds=3).add(nl.example("clip"), seconds=3, voice=True)
tl.plan("film.mov", overwrite=True).apply()
print(tl.check("film.mov"))
nl.set_theme()
```

For an .mp4, `nl.set_theme("youtube", channels="5.1")` gives six AAC channels.

## Placing sounds in the room

`pan=` takes an angle in degrees (0 ahead, -90 left, 180 behind), a name (`"left"`, `"rear right"`, `"behind"`,
`"side left"` ...), or keyframes for a sound that moves. Panning is equal-power between the two nearest speakers,
so a moving sound keeps its loudness.

```python
mix = nl.sound.Mix(6.0, layout="5.1")
bang = nl.audio.read(nl.example("clip"), dur=1)
mix.place(bang, 0.5, pan="rear left", track="effects")
mix.place(nl.audio.read(nl.example("clip"), dur=4), 1.0, pan=([0, 4], [-90, 90]), track="effects")
mix.place(nl.audio.read(nl.example("song"), dur=6), 0.0, gain_db=-6, track="music")
done = mix.render(target_lufs=-24, ceiling_db=-2)
print(done)
```

Angles are joined as written: `[0, 270]` turns right round the back, `[0, -90]` turns left.

## Stems

Each track's bus comes out as a stem, at the mix's loudness gain:

```python
done.stems_plan("stems", bits=32, overwrite=True).apply()
print(sorted(p.name for p in __import__("pathlib").Path("stems").iterdir()))
```

Stems are not limited (only the whole mix is), so they add up to the mix before its limiter; 32-bit float keeps
their peaks. After a render, `tl.stems_plan(folder)` writes a film's `music`, `dialogue` and `clips` stems.

## What a stereo listener hears

Phones, laptops and most televisions play 5.1 as stereo. `nl.layouts.fold_down` gives that stereo (centre and
surrounds 3 dB down, LFE left out, as ITU-R BS.775 sets out), so it can be checked before delivery:

```python
tv = nl.layouts.fold_down(done.audio)
print(tv.shape, nl.audio.loudness(tv)["integrated_lufs"])
```

## Checking

Loudness is measured with ITU-R BS.1770 weights in the film's own layout: surrounds count 1.5 dB more, the LFE not
at all. These results have been measured, not listened to on a surround system; listen before delivering.
