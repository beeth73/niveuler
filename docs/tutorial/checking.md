# Checking a film

niveuler judges its own work twice: once before rendering, from the timeline, and once after, from the finished
file.

## Before rendering

`tl.review()` reads the timeline the way an editor would and lists what to fix: shots too short to read, the same
picture twice, titles that cross a cut, a picture too small for the frame. Problems are things that are wrong
whatever the intent; *look* items may be meant, and say what would change them.

```python
import niveuler as nl

lib = nl.scan(nl.example("folder"))
tl = lib.nl.timeline(song=nl.example("song"), seconds=2)
print(tl.review())
```

## After rendering

`nl.critique.review(path)` decodes a finished film once and reports what a careful viewer would object to: black
stretches, flash cuts (shots under 0.6 s), frozen pictures, loudness off its target and true peaks over the ceiling.
The targets are the theme's, so a `broadcast` film is judged at -23 LUFS and a `cinema` film at -24.
`tl.check(path)` does the same, told where niveuler's own cuts are, so fast movement inside a shot is not mistaken
for a cut.

```python
tl.plan("checked.mp4", overwrite=True).apply()
r = tl.check("checked.mp4")
print(r)
print(r.ok, r.loudness["integrated_lufs"])
print(r.problems)                                   # a DataFrame: start_s, end_s, severity, kind, detail
```

It works on any film, not only niveuler's, and on sound files too, which get the sound checks alone.

## Changing the rules

`nl.critique.Rules` holds every threshold. Pass your own to judge by other standards:

```python
strict = nl.critique.Rules(min_shot_s=1.0, max_freeze_s=4.0)
print(nl.critique.review("checked.mp4", strict).ok)
```

## Loudness steps at a cut

The critic also listens across every cut: when the sound steps up or down by more than `Rules.max_jump_lu`
(6 LU) between the three seconds before a cut and the three after, it says so. A song coming in at another level
is the usual cause; `tl.song(..., match=True)` matches the two sides.

## Accepting what is meant

A *look* item may be exactly what you want: black at the start of a film, or a song that stops before the end
card. Accept it with a reason, and it leaves the list but is kept, with the reason, in `tl.silenced` and in the
film's manifest:

```python
tl.accept("review.black", "the film opens on black for the record as found")
tl.accept("review.song ends", "the end card holds in silence, on purpose")
tl.accept("layer.safe", "the logo sits at the edge on purpose")    # a note's kind, or a whole family: "layer."
```

A reason is required, acceptances are saved with the timeline, and an agent's cut can never accept the notes
about disclosure: whether a film says what in it was made is the person's choice.

## The same film twice

`nl.critique.same(a, b)` says whether two renders are the same film. On one machine the same cut renders byte
for byte. On two machines, with other FFmpeg builds, it must match frame for frame within a PSNR threshold, with
loudness and true peak within a fraction of a decibel. Sound files are compared by their sound alone.

```{code-block} python
print(nl.critique.same("cut-on-mac.mp4", "cut-on-linux.mp4"))
```

## A film strip

`nl.strip(film)` shows a film as a row of frames, to see its shape at a glance:

```python
nl.strip("checked.mp4", frames=4).save("strip.png")
```

## Delivering it

A checked film can go anywhere from the same timeline. `tl.export("reel.mp4", "instagram reel")` makes the cut
for a phone, and `nl.exports()` lists every place a film goes, each with its frame, frame rate, codecs and safe
area. The `cinema` preset mixes in 5.1 for a television, and `nl.spatial.binaural` makes a mix for headphones.
[Exporting for any screen](../howto/export.md), [5.1 and spatial sound](../howto/surround.md) and
[narration](../howto/narration.md) show each step.

