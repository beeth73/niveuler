# niveuler

Personal films as data, for people and AI agents: a table of your media, a timeline cut on the beat, titles in any script, sound at a measured loudness, and a review of the result, all on your own machine.

![What niveuler does](overview.png)

*niveuler* is said "nee-vu-ler". It comes from the French *niveler*, "to level", with its middle e turned into "eu" (niv·eu·ler). It is written in code as `import niveuler as nl`.

## Make a cut

```python
import niveuler as nl

nl.set_theme("instagram")                       # 1080x1920, 30 fps, -14 LUFS, centred titles
lib = nl.scan("~/Movies/MyYear/media")          # one row per file: a pandas DataFrame
tl = lib.nl.timeline(song="song.mp3", song_start=31, seconds=2,
                     order="mix", pace=True, pick=12, best=True)
tl.title("My Year", shot=1)
print(tl.review())                              # what a careful editor would object to
tl.plan("cut.mp4").apply()                      # rendered once; the finished file is checked too
```

Or from a terminal:

```bash
niveuler cut ~/Movies/MyYear/media --song song.mp3 --from 31 --for instagram --mix --pace --pick 12 --best -o cut.mp4
```

## Try it without your own media

```python
clip, song, photo = nl.example("clip"), nl.example("song"), nl.example("photo")
```

The examples are generated on your machine and identical everywhere.

## Where to read next

- [The overview, box by box](OVERVIEW.md): the picture above, explained technically.
- [How it works](HOW_IT_WORKS.md): the design, with diagrams of the parts, the render, the write rules and the agent boundary.
- [Gallery](gallery.md): titles, contact sheets, scores and a review, made from the examples.
- [Moonlight](notebooks/moonlight.ipynb): a whole film from The Met's paintings and Beethoven, step by step ([as one page](notebooks/moonlight.html)).
- [Public API](API.md): which names are stable.
- [Decisions](DECISIONS.md): every behaviour, with the reason and the evidence.
- [Trials](TRIALS.md): what happened on real material.
- [Critique](CRITIQUE.md): known weaknesses, and how each was addressed.
- [Quality criteria](QA.md): the rules tests enforce, and the release checklist.
- [Roadmap](ROADMAP.md): what is done and what is next.
