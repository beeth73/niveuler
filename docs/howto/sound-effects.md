# Adding sound effects

A sound effect feels right when its *hit* lands on the moment: the click of a shutter on a cut, the top of a whoosh
on a title. niveuler measures every effect's hit points once and places effects by them.

## A sound pack

Point `nl.sfx.register` at a folder of effects. It reads every sound, measures two hit points (`attack_s`, the
steepest rise, and `peak_s`, the loudest moment) and reads a `LICENCES.txt` if the pack has one. The folder is only
read, and becomes protected like any scanned folder.

Here a small pack is made on the spot, so the example runs anywhere:

```python
import numpy as np
import niveuler as nl
from pathlib import Path

pack = Path("pack"); pack.mkdir(exist_ok=True)
sr = 48000
t = np.arange(int(0.6 * sr)) / sr
click = np.zeros_like(t); click[int(0.2 * sr):int(0.2 * sr) + 200] = 0.8       # silence, then a click at 0.2 s
whoosh = np.sin(2 * np.pi * 300 * t) * np.sin(np.pi * t / 0.6) * 0.5            # swells to its top at 0.3 s
for name, x in [("shutter_click", click), ("whoosh_soft", whoosh)]:
    nl.audio.write_plan(np.stack([x, x], 1).astype(np.float32), pack / f"{name}.wav", overwrite=True).apply()
(pack / "LICENCES.txt").write_text("shutter_click.wav: CC0, made in the docs\nwhoosh_soft.wav: CC0, made in the docs\n")

sfx = nl.sfx.register(pack)
print(sfx)
```

## Placing an effect

`nl.sfx.place(mix, sfx, sound, at_s)` puts a sound so its hit lands at `at_s`: `align="attack"` for clicks and
impacts, `"peak"` for whooshes and risers, `"start"` for the file's start. Effects go on the `effects` track, and
`pan=` places them in the room:

```python
mix = nl.sound.Mix(4.0)
shutter = sfx.find("shutter").iloc[0]
nl.sfx.place(mix, sfx, shutter, at_s=1.0)                          # the click itself at 1.0 s
nl.sfx.place(mix, sfx, sfx.find("whoosh").iloc[0], at_s=2.5, align="peak", pan="right")
for e in mix.events:                                               # one record per placement
    print(e["label"], e["at_s"], e["track"], e["licence"])
```

`at_s` is where the *hit* goes: the file itself starts earlier by however much silence or swell it begins with.

## On many moments

`nl.sfx.on_times(mix, sfx, sound, times)` places the same effect on many moments. Choose moments the picture gives
a reason for: a click on every cut is the cliché editors avoid, but a soft whoosh that peaks as each title arrives
carries the eye to the words:

```python
lib = nl.scan(nl.example("folder"))
tl = lib.nl.timeline(song=nl.example("song"), seconds=2)
tl.title("Summer", shot=1).title("The lake", shot=3)
arrivals = nl.sound.Mix(tl.duration)
whoosh = sfx.find("whoosh").iloc[0]
nl.sfx.on_times(arrivals, sfx, whoosh, [t.at for t in tl.titles], align="peak", gain_db=-14)
print(len(arrivals.events), "whooshes")
```

## On the cut itself

`Timeline.sound` puts an effect on a cut, so it renders with the film, saves with the timeline, and comes out as
the `effects` stem. It takes a sound file, a pack row with `pack=`, or a made sound:

```python
tl = nl.Timeline(size=(640, 360)).add(nl.example("photo"), seconds=3).add(nl.example("clip"), seconds=3)
tl.sound(shutter, 3.0, pack=sfx)                                  # the click on the cut, with its licence
tl.sound(sfx.find("whoosh").iloc[0], 2.4, pack=sfx, align="peak", gain_db=-10)
tl.effects("effects", "small room")                               # the effects track, in a room
print(tl)
```

In a surround cut, `pan=` places each one in the room, as in [surround](surround.md).

## Licences

Each placement carries its sound's licence into the mix's events, and printing a rendered mix counts any sound
without one, so a finished film can list what it used and under what terms.

`nl.sfx.credits(pd.DataFrame(mix.events), lib)` gives one line per sound used, with its credit and licence, ready
for a film's description.

## Sounds made by models

*Experimental, as `nl.models` is.* When no library has the sound you need, a model can make one from a sentence.
niveuler doesn't include a model. You add an endpoint once, then ask for sounds by name:

```{code-block} python
# Stability's Stable Audio 2.5 (a hosted service; your key is read from the environment, never stored)
nl.models.add("sfx", "https://api.stability.ai", model="stable-audio-2.5", api="stability",
              key_env="STABILITY_API_KEY")
door = nl.sfx.generate("a heavy wooden door slams in a stone hall", seconds=3)
print(door)                                     # its length, hit point, model and licence
door.place(mix, 12.0, pan="rear left")          # the slam itself lands at 12.0 s
print(nl.sfx.credits(pd.DataFrame(mix.events)))
```

Four kinds of endpoint can make sound:

| `api=` | Service | Lengths |
|---|---|---|
| `"elevenlabs"` | ElevenLabs sound effects (`model="eleven_text_to_sound_v2"`), key in `xi-api-key` | 0.5 to 30 s, `loop=True` for a seamless loop |
| `"stability"` | Stable Audio 2.5 or 2.0 (`model="stable-audio-2.5"`) | 1 to 190 s, `seed=` repeats a sound |
| `"stability-3"` | Stable Audio 3.0 (`model="stable-audio-3"`), which works in the background | 1 to 380 s |
| `"sound"` | a server on your own machine (see below) | any |

**What is sent and kept**

- Only your words go to the endpoint, with the length, seed and model. Nothing else is sent.
- Each sound is cached under niveuler's cache by what was asked, so running a notebook again doesn't pay again.
  `refresh=True` asks for a new one.
- A note is kept beside each sound with its prompt, model, seed, date and licence.
- Each sound is placed by its hit, as a library sound is. Its model, prompt and licence go into the mix's events,
  so `credits` lists it.

**Licences.** Stability's terms allow commercial use when the output infringes no one's copyright. ElevenLabs'
terms depend on your plan. For your own server, say the model's licence with `nl.models.add(..., licence="...")`.
A non-commercial licence, such as MMAudio's CC BY-NC weights, is warned about before anything is made.

### Your own model, on your own machine

A model run on your machine, such as Stable Audio Open, MMAudio or ThinkSound, needs a small server that speaks
this protocol:

- `POST /generate` takes JSON: `{"prompt", "seconds", "seed", "loop", "model"}`.
- `POST /foley` takes the same, plus `"video"`: a base64 MP4 of the shot, with no sound and at most 640 px wide.
- Either one answers with the audio, in any format FFmpeg reads. An `x-seed` header may say which seed it used.

```{code-block} python
nl.models.add("local", "http://localhost:8000", model="stable-audio-open-1.0", api="sound",
              licence="Stability AI Community License")
steps = nl.sfx.foley("walk.mp4", "footsteps on gravel", start=4, seconds=3)   # sound made for the shot itself
steps.place(mix, 4.0, align="start")
```

`nl.sfx.foley` sends the shot's picture, so it's refused for an endpoint off your machine unless that endpoint
was added with `allow_media=True`.

These calls have been tested against a server that imitates each service, not yet against the real ones.
