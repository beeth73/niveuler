# Sound and music

## Reading a song

`nl.sound.analyze(path)` maps a song for cutting: its tempo, beats, bars, the points where phrases change and where
it drops. Maps are cached, so a song is analysed once.

```python
import niveuler as nl

song = nl.sound.analyze(nl.example("song"))
print(song)
print(round(song.bpm), len(song.beats), song.phrases)
print(song.snap(3.1, "bar"))           # the bar line nearest 3.1 s
```

Music without a beat, such as a slow piano movement, has no beats to cut on; there `snap("phrase")` cuts on the
changes in harmony instead.

## Audio as arrays

`nl.audio.read` decodes any sound FFmpeg can read into a numpy array shaped (samples, channels), float32 at 48 kHz.
`nl.audio.loudness` measures it the broadcast way (EBU R128: integrated loudness in LUFS, loudness range, true
peak).

```python
x = nl.audio.read(nl.example("song"), start=2, dur=4)
print(x.shape)
print(nl.audio.loudness(x))
```

## The mixer

`nl.sound.Mix` is a mix bus of fixed length. Place clips on it, and `render()` sets the level so the mix lands at
the theme's loudness (-14 LUFS unless changed) with true peaks under the ceiling. A gentle limiter catches stray
peaks; if more than a few dB of limiting would be needed, the whole mix is held lower instead and a note says so.

```python
mix = nl.sound.Mix(8.0)
mix.place(nl.audio.read(nl.example("song")), 0.0, fade_out=2.0, track="music")
mix.place(nl.audio.read(nl.example("clip")), 3.0, gain_db=-6, track="clips")
done = mix.render()
print(done)
done.write_plan("mix.wav", overwrite=True).apply()
```

Clips go on *tracks*. `mix.track(name, ...)` sets a track's volume, mute and solo, volume changes over time
(`automation=(times, gains_db)`), and the bus it feeds; each bus comes out as a stem:

```python
mix.track("music", automation=([3, 3.5], [0, -8]))    # the song dips when the clip comes in
done = mix.render()
print(sorted(done.stems))                              # ['clips', 'music']
```

## Surround

Theme `channels` sets the layout: `"mono"`, `"stereo"` (the default), `"quad"`, `"5.1"` or `"7.1"`. The mixer, the
loudness meter and the files follow it. `pan=` places a sound in the room by angle (0 ahead, -90 left, 180 behind)
or by name, or moves it along keyframes:

```python
with nl.theme(channels="5.1"):
    room = nl.sound.Mix(4.0)
room.place(nl.audio.read(nl.example("clip"), dur=3), 0.0, pan="rear left", track="effects")
room.place(nl.audio.read(nl.example("clip"), dur=3), 1.0, pan=([0, 3], [-90, 90]), track="effects")
print(room.layout)
```

[Delivering 5.1 sound](../howto/surround.md) goes further: the `cinema` preset, stems and checking a surround mix.
