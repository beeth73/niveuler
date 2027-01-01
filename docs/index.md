# niveuler: make films from your photos, clips and music in Python

Personal films as data, for people and AI agents: a table of your media, a timeline cut on the beat, titles in any
script, sound at a measured loudness in stereo, 5.1 or for headphones, the same edit delivered to every screen, and
a review of the result, all on your own machine.

![What niveuler does](overview.png)

*niveuler* is said "nee-vu-ler". It comes from the French *niveler*, "to level", with its middle e turned into
"eu" (niv·eu·ler). It is written in code as `import niveuler as nl`.

```python
import niveuler as nl

lib = nl.scan(nl.example("folder"))                       # a folder, as a pandas table
tl = lib.nl.timeline(song=nl.example("song"), seconds=2)  # cut on the song's beat
tl.title("My Year", shot=1)
tl.plan("cut.mp4").apply()                                # one encode
print(tl.check("cut.mp4"))                                # the finished film, measured
```

## Parts of the documentation

[What's new](whatsnew.md)
: every change, release by release

[Tutorial](tutorial/index.md)
: start here: niveuler step by step, on sample media

[How-to guides](howto/index.md)
: one job each, start to finish: your own media, destinations, exporting for any screen, narration, looks,
  5.1 and headphones, mixing, sound effects, subtitles, fonts

[Library reference](library/index.md)
: every module, class and function

[Setup and usage](using/index.md)
: installing, the `niveuler` command, configuration, troubleshooting

[Glossary](glossary.md)
: the terms of editing and sound used here

[About the project](project/index.md)
: the design, the decisions and their evidence, the tests, the roadmap

## Indices

- {ref}`genindex`: every function, class and term
- {ref}`modindex`: every module
- {ref}`search`

```{toctree}
:hidden:
:maxdepth: 2

whatsnew
tutorial/index
howto/index
library/index
using/index
glossary
project/index
```
