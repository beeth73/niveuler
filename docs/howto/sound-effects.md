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

## On every cut

`nl.sfx.on_times(mix, sfx, sound, times)` places the same effect on many moments, such as every cut of a timeline:

```python
lib = nl.scan(nl.example("folder"))
tl = lib.nl.timeline(song=nl.example("song"), seconds=2)
cuts = nl.sound.Mix(tl.duration)
nl.sfx.on_times(cuts, sfx, shutter, tl.cuts(), gain_db=-12)
print(len(cuts.events), "clicks")
```

## Licences

Each placement carries its sound's licence into the mix's events, and printing a rendered mix counts any sound
without one, so a finished film can list what it used and under what terms.
