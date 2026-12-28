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

