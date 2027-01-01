# Exporting for any screen

One edit goes to many places: a 16:9 film for YouTube, a 9:16 reel, a 4:5 post, a GIF for a README. Each place
has its own frame, frame rate and file type, and its app covers part of the picture with buttons and captions.
`Timeline.export` makes the cut for one place, with every choice set to that place's default. You change only the
choices you care about.

## A cut to export

The examples below use one short cut made from niveuler's sample media:

```python
import niveuler as nl

lib = nl.scan(nl.example("folder"))
tl = lib.nl.timeline(song=nl.example("song"), seconds=2)
tl.title("My Year", shot=1)
```

## Where it is going

`nl.exports()` lists every destination: the presets (where a film is going) and the named sizes (a frame shape,
with its frame rate, how other shapes fill it, and the margins its app leaves clear):

```python
print(nl.exports())
```

A destination's name is all an export needs:

```python
tl.export("reel.mp4", "instagram reel").apply()
tl.export("post.mp4", "4:5").apply()
```

The theme in force stays as it was: an export changes nothing for the next cut.

## Any size

A size is a name from the list, `"WIDTHxHEIGHT"`, or a pair of numbers. The same sizes work for a new
timeline and in the theme:

```python
print(nl.size("youtube shorts"), nl.size("1080x1350"))
tl.export("banner.mp4", size="1600x900").apply()
wide = nl.Timeline(size="21:9")
```

From a terminal: `niveuler cut FOLDER --size "instagram reel" -o reel.mp4`, or `--size 1080x1350`.

## Titles clear of the app

Instagram, Shorts and TikTok draw buttons down the right side and the caption and account name at the foot.
Each named size carries a safe area: the margins (top, right, bottom, left, as fractions of the frame) that
titles and captions keep clear of. Your own margins go in the theme:

```python
with nl.theme(safe_area=(0.10, 0.12, 0.25, 0.06)):
    tl.plan("mine.mp4").apply()
```

These margins are niveuler's own reading of where each app draws its controls, as of 2026. Apps change their
layouts, so look at a draft on a phone before posting.

## Keeping the subject in frame

A 16:9 shot cut into a 9:16 frame loses two thirds of its width. `fit="smart"` crops round the subject instead
of the middle: the largest face when face scoring is set up, otherwise the busiest detail, such as text or a
figure against the sky. `nl.picture.focus` shows where it found the subject:

```python
print(nl.picture.focus(nl.example("photo")))          # (x, y) as fractions of the width and height
with nl.theme(fit="smart"):
    tl.export("tall.mp4", "9:16").apply()
```

## File types and codecs

The file's extension picks the format, and the theme's `video_codec` picks the codec inside it:

| File | Video | Sound |
|---|---|---|
| `.mp4` | H.264, or `hevc` or `av1` | AAC, or AC-3 / E-AC-3 |
| `.mov` | ProRes 422 HQ, or `dnxhr`, `h264`, `hevc` | 24-bit PCM, or AAC |
| `.mkv` | FFV1 (lossless), or `h264`, `hevc`, `av1`, `vp9` | 24-bit PCM |
| `.webm` | VP9, or `av1` | Opus |
| `.gif`, `.webp` | moving pictures, 15 frames a second at most | none |

`quality` (`high`, `standard` or `small`) says how much a lossy encoder keeps. On export these are plain words:

```python
tl.export("small.mp4", "youtube", video="hevc", quality="small").apply()
tl.export("web.webm", "youtube").apply()
tl.export("loop.gif", size="640x360").apply()
```

An animated WebP needs an FFmpeg built with libwebp; without one, niveuler names the missing encoder instead of
failing mid-render.

## The sound alone

A sound file's name renders the cut's mix alone, at the theme's loudness. Lossy files are measured after encoding
and their peaks held under the ceiling:

```python
for name in ("mix.wav", "mix.flac", "mix.mp3", "mix.m4a", "mix.opus", "mix.aif"):
    tl.plan(name).apply()
```

`.m4a` is AAC; `nl.audio.write_plan(x, "a.m4a", codec="alac")` writes Apple Lossless instead. An MP3 carries at
most stereo, so a 5.1 mix is folded down for it, and a note says so.

## A draft first

A full render of a long film takes a while. `draft=True` renders at 640 pixels on the long side, encoded fast,
to see the cut before the real render. A draft is not checked:

```python
p = tl.plan("look.mp4", draft=True)
p.apply()
print(p.notes[-1])
```

From a terminal: `niveuler cut FOLDER --draft -o look.mp4`.

## Rendering again after an edit

A cut of more than 24 shots is rendered in lossless pieces of a few shots each, which are joined, and the picture is encoded once.
niveuler keeps those pieces in its cache (`$NIVEULER_CACHE/shots`), each named by a fingerprint of the FFmpeg
command that made it, with every file in it known by path, size and modification time. Render the cut again after
replacing, trimming, inserting or removing a shot, and only the pieces round the change are made again; the notes
say how many shots came from the cache. The pieces are lossless, so the film is byte for byte the one a render
without the cache makes.
On Windows that is not yet certain; see the warning in [the same film, every time](editing.md) and [issue #34](https://github.com/beeth73/niveuler/issues/34).

On a 16 GB laptop, a 30-shot cut at 1280x720 spent 3 to 3.5 s making its pieces and 11 to 12 s rendering in all.
Rendered again unchanged it made no pieces and took about 7.5 s; with one shot replaced it made 1.2 to 1.6 s of
pieces and took about 9 s. The encode of the finished film and its check are the film itself, so they are never
cached, and at small sizes they are most of the time.

The cache holds at most 8 GB (`NIVEULER_SHOT_CACHE_GB` changes that) and forgets the pieces used least recently
first. `nl.set_theme(shot_cache=False)` renders every piece afresh and keeps none. Drafts and cuts short enough
for one graph never use it.

## For agents

The `propose_cut` tool takes `size`, `video`, `audio` and `quality` too, and hands back the export line that
renders the cut with them.
