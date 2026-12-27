# Cutting a year of your own media

The tutorial uses sample media. This guide is the same work on a real folder: a few hundred photos and clips from
a phone and a camera, and a song you own.

## 1. Scan, and look before choosing

```{code-block} python
import niveuler as nl

nl.set_theme("instagram")                          # or "youtube", or your own (see Destinations)
lib = nl.scan("~/Movies/MyYear/media")             # read only; the folder is protected from now on
print(lib.kind.value_counts())
print(lib[lib.error.notna()][["path", "error"]])   # files that could not be read, and why
nl.look(lib[lib.kind == "photo"].head(60)).save("photos.png")
```

## 2. Choose with pandas

```{code-block} python
lib = lib.nl.unique()                                   # one of each burst or near-copy
summer = lib[lib.taken_at.dt.month.isin([6, 7, 8])]
summer = summer[~summer.path.str.contains("screenshot", case=False)]
```

## 3. Cut, read, change

```{code-block} python
tl = summer.nl.timeline(song="~/Music/song.mp3", song_start=31, seconds=2,
                        order="mix", pace=True, best=True, pick=40)
tl.title("Summer", shot=1)
tl.dissolve(on="phrase")
print(tl)                  # every shot, its time and its source
print(tl.review())         # fix what it lists, then review again
```

Keep the timeline as you go: `tl.save("summer.json")` is a small text file that diffs cleanly, so changes can be
kept in git and undone.

## 4. Render and check

```{code-block} python
p = tl.plan("~/Movies/MyYear/out/summer.mp4")
print(p)                   # where, how big, how long, anything refused
p.apply()
print(tl.check("~/Movies/MyYear/out/summer.mp4"))
tl.manifest("~/Movies/MyYear/out/summer.mp4").save("summer.manifest.json")
```

Write films outside the media folder: plans refuse to write inside a scanned folder.

## From a terminal

The same, in one command:

```bash
niveuler cut ~/Movies/MyYear/media --song ~/Music/song.mp3 --from 31 --for instagram \
    --mix --pace --best --pick 40 --title "Summer" -o ~/Movies/MyYear/out/summer.mp4
```

`--dry-run` prints the timeline and the plan without writing; `--otio` also writes the cut for DaVinci Resolve,
and `--manifest` the record of what it used.
