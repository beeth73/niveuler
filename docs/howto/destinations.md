# Making a film for a destination

Where a film is going decides its frame, frame rate, how pictures fill the frame, the file type and how loud the
sound is. A preset sets all of these in one word; your own house style goes on top.

## Using a preset

```python
import niveuler as nl

t = nl.set_theme("youtube")
print(t.frame, t.fps, t.fit, t.master, t.loudness)
```

| Preset | For | Frame | Sound |
|---|---|---|---|
| `instagram` | Reels and Stories | 1080x1920, 30 fps, blurred fill | -14 LUFS |
| `youtube` | YouTube and most streaming | 1920x1080, 25 fps, blurred fill | -14 LUFS |
| `broadcast` | television (EBU R128) | 1920x1080, 25 fps, ProRes .mov | -23 LUFS, peaks under -1 dBTP |
| `master` | a master to grade or deliver from | 1920x1080, 25 fps, ProRes .mov | level left alone |
| `cinema` | home cinema and streaming in 5.1 | 1920x1080, 24 fps, ProRes .mov | 5.1, -24 LUFS, peaks under -2 dBTP |

## Your own house style

Any theme field can be changed, alone or on top of a preset. Changes are checked when they are made:

```python
mine = nl.set_theme("youtube", title_color="#fff3dc", title_position="lower-third", fade=0.6,
                    photo_seconds=2.5, fit="cover")
print(mine.title_position, mine.fit)
try:
    nl.set_theme(fit="stretch")
except ValueError as e:
    print(e)                                   # names the allowed values
nl.set_theme()
```

## One film, two shapes

A timeline keeps its shots, not its frame, so the same cut renders for several destinations:

```python
lib = nl.scan(nl.example("folder"))
tl = lib.nl.timeline(song=nl.example("song"), seconds=2)
for preset, name in [("youtube", "wide.mp4"), ("instagram", "reel.mp4")]:
    with nl.theme(preset):
        tl.plan(name, overwrite=True).apply()
```

## Which loudness

Streaming services and social apps turn every film to about -14 LUFS, so a film mixed louder is turned down and a
quieter one up. Television in Europe uses -23 LUFS (EBU R128), in the US -24 LKFS (ATSC A/85). A theatre is set by
sound pressure in the room, not LUFS, so `cinema` uses the home and streaming 5.1 level. `nl.critique.review`
judges each film by its own theme's target.
