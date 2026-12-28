# EQ, compression and reverb

niveuler's mixer has a desk's effects: EQ, a compressor, a gate, a de-esser, reverb and delay. You can use them
by name ("voice clarity", "small room") without knowing the knobs, or build your own chain. This guide puts effects
on sound, on a mixer's tracks and buses, and on a cut.

## Named settings

```python
import niveuler as nl

print(nl.dsp.describe())
```

Each setting is a short chain of effects. "voice clarity", for example, cuts rumble, lifts the presence band, evens
out loud and quiet words and softens sharp "s" sounds. The rooms are reverbs: "small room", "room", "hall",
"cathedral" and "plate".

## Effects on sound in code

`nl.dsp.apply` takes sound as numbers (samples by channels, any layout from mono to 7.1) and gives back the same
shape. It never changes a file.

```python
voice = nl.audio.read(nl.example("clip"))
phone = nl.dsp.apply(voice, "telephone")
mine = nl.dsp.apply(voice, [nl.dsp.highpass(100), nl.dsp.eq(3000, +4), nl.dsp.compressor(-20, ratio=4),
                            nl.dsp.reverb("hall", mix=0.15)])
print(phone.shape, mine.shape)
```

Every effect checks its settings when you make it: `nl.dsp.eq(3000, 40)` is refused with the allowed range, not
later in a render.

## On a mixer's tracks and buses

An effect on a track runs before the track's volume, as a desk's inserts do. An effect on a bus runs after its
tracks are summed, so one reverb can serve every sound effect.

```python
mix = nl.sound.Mix(6.0)
mix.place(voice, 0.5, track="dialogue")
mix.place(nl.audio.read(nl.example("song"), dur=6), 0, track="music", gain_db=-8)
mix.track("dialogue", effects=["voice clarity"])
mix.track("music", effects=["music under dialogue"])
mix.track("door", bus="effects")
mix.place(voice[:48000], 3.0, track="door", pan="rear left")
mix.bus_effects("effects", ["hall"])
print(mix.render())
```

`mix.track("dialogue", effects=[])` takes them off again. Effects are worked out once and reused until something
on the track changes, so rendering again is quick.

## On a cut

A timeline holds effects by name on its three tracks: "music", "dialogue" (clips marked `voice=True`) and "clips".

```python
tl = nl.Timeline(size=(640, 360)).song(nl.example("song"))
tl.add(nl.example("clip"), seconds=3, voice=True)
tl.effects("dialogue", "voice clarity", "small room").effects("music", "music under dialogue")
tl.plan("cut.mp4", overwrite=True).apply()
```

A timeline keeps names only, never FFmpeg filter text. So a timeline file written by someone else, or proposed by
an agent, cannot run a filter of its choosing: every name is checked against the list when the file is loaded. To
use your own chain of effects, mix in code with `nl.sound.Mix`.

The theme can set effects for every cut: `nl.set_theme(dialogue_effects=["voice clarity"])`. The recipes in
[A cinematic film](cinematic.md) do this for you.

## How the reverb works

FFmpeg's `aecho` filter is an echo, not a room, so niveuler makes its own: noise that decays to -60 dB over the
room's time (its RT60), different in every channel so the space sounds wide, growing darker as it fades, and
convolved with the sound by FFT. In surround, each speaker's room is fed half by its own channel and half by all of
them, so a sound on the left still rings mostly on the left. The LFE gets no room. The tests measure each room's
decay time and check it is within 20% of what the room promises.
