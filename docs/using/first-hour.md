# Your first hour

Install, check what your machine can do, and make a cut from sample media. Nothing of yours is read or written
until you point niveuler at a folder.

## 1. Install

```bash
pip install niveuler
```

Video and sound also need FFmpeg; [Installing](install.md) has the command for each system, and the
[minimum version](install.md#minimum-versions) of each feature.

## 2. Ask what works here

```bash
niveuler doctor
```

The first part lists the outside programs niveuler found. The last part, "features on this machine", says `yes` or
`no` for each feature, and what each `no` needs. Missing programs only switch off the features that use them.

## 3. Make a cut

`nl.example` makes a small folder of pictures, a clip and a song on your machine. Run this in an empty folder:

```python
import niveuler as nl

lib = nl.scan(nl.example("folder"))                        # the media table: one row per file
tl = lib.nl.timeline(song=nl.example("song"), seconds=2)   # shots cut on the song's beat
print(tl)                                                  # the cut, in words
print(tl.review())                                         # an editor's notes, before anything is rendered
plan = tl.plan("first.mp4")                                # what would be written
print(plan)
plan.apply()                                               # now it is written
print(tl.check("first.mp4"))                               # the finished file, measured
```

Open `first.mp4`. That is the whole loop: a table, a timeline, a review, a plan, a file.

## 4. Your own media

Point `nl.scan` at a folder of yours. niveuler only reads it, and refuses to write anything inside it.

```{code-block} python
lib = nl.scan("~/Movies/MyYear/media")
nl.look(lib[lib.kind == "photo"].head(24))       # a numbered contact sheet
```

Then: the [tutorial](../tutorial/index.md) goes through this step by step, the [how-to guides](../howto/index.md)
take one job each, and `nl.help()` maps what niveuler can do.
