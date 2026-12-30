# Sync and multicam

Two recordings of one moment share their sound, and `nl.sync` and `nl.multicam` line them up by it. The example makes
its own material: one sound with a few silences in it, and two "angles" of it, the second started two seconds late.

```python
from pathlib import Path
import niveuler as nl

for folder in ("videos", "audio"):
    Path(folder).mkdir(exist_ok=True)
room = nl.Timeline(size=(640, 360)).add(nl.example("photo"), seconds=10).song(nl.example("song"))
room.cut_sound(at=1.2, seconds=0.7).cut_sound(at=4.1, seconds=1.5).cut_sound(at=7.7, seconds=0.5)
room.plan("audio/room.wav").apply()

wide = nl.Timeline(size=(640, 360)).add(nl.example("photo"), seconds=10).song("audio/room.wav")
wide.plan("videos/wide.mp4").apply()
close = nl.Timeline(size=(640, 360)).add(nl.example("portrait"), seconds=8).song("audio/room.wav", start=2.0)
close.plan("videos/close.mp4").apply()

table = nl.sync("videos", "audio")            # which recording each video belongs to, and where it starts
print(table)
print(table.attrs["unmatched"])

cut = nl.multicam(["videos/wide.mp4", "videos/close.mp4"], every=2.0, size=(640, 360))
cut.plan("both.mp4").apply()                  # the angles take turns over one unbroken sound
```

A match that does not stand clear of the other candidates is reported as unmatched rather than guessed. Music that
repeats exactly, or a steady tone, can be that: a clap or a spoken word at the head of each take helps.
