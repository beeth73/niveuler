<p align="center"><img src="https://raw.githubusercontent.com/beeth73/niveuler/main/docs/logo.png" alt="niveuler: the name in the frame of a strip of film" width="470"></p>

# niveuler

**Personal films as data, for people and AI agents.** Your media folder becomes a pandas table. A cut becomes a timeline you can print, diff and hand to an editor as OpenTimelineIO. Titles work in any language and script, the sound is mixed in stereo or 5.1 at a measured loudness, and one edit is delivered to every screen it is going to: a television, a phone, headphones. A critic reviews the result. Everything runs on your own machine.

<table>
<tr><td>Testing</td><td>
<a href="https://github.com/beeth73/niveuler/actions/workflows/ci.yml"><img alt="CI on Linux, macOS and Windows" src="https://github.com/beeth73/niveuler/actions/workflows/ci.yml/badge.svg"></a>
</td></tr>
<tr><td>Docs</td><td>
<a href="https://niveuler.bhushanladgaonkar.me/"><img alt="Documentation" src="https://img.shields.io/badge/docs-niveuler.bhushanladgaonkar.me-9a5b00"></a>
</td></tr>
<tr><td>Package</td><td>
<a href="https://pypi.org/project/niveuler/"><img alt="PyPI version" src="https://img.shields.io/pypi/v/niveuler"></a>
<a href="https://pypi.org/project/niveuler/"><img alt="Python versions" src="https://img.shields.io/pypi/pyversions/niveuler"></a>
<a href="https://pepy.tech/projects/niveuler"><img alt="PyPI downloads per month" src="https://static.pepy.tech/badge/niveuler/month"></a>
</td></tr>
<tr><td>Meta</td><td>
<a href="https://github.com/beeth73/niveuler/blob/main/LICENSE"><img alt="Licence: MPL-2.0" src="https://img.shields.io/badge/licence-MPL--2.0-blue"></a>
<a href="https://github.com/beeth73/niveuler/discussions"><img alt="GitHub Discussions" src="https://img.shields.io/github/discussions/beeth73/niveuler?label=discussions"></a>
</td></tr>
</table>

<picture>
<source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/beeth73/niveuler/main/docs/overview-dark.png">
<img alt="What niveuler does: a folder becomes a media table, then a timeline you make, edit and judge, then one planned encode for every screen" src="https://raw.githubusercontent.com/beeth73/niveuler/main/docs/overview.png">
</picture>

*niveuler* is said "nee-vu-ler". It comes from the French *niveler*, "to level", with its middle e turned into "eu" (niv·eu·ler). It is written in code as `import niveuler as nl`.

Status: alpha (0.1.5.1, *Holmes*). Names marked stable in the [public API](https://niveuler.bhushanladgaonkar.me/project/API.html) are meant to last; models and connectors are experimental; everything else may still change.

> [!WARNING]
> **Windows: a known issue, being worked on.** On Linux and macOS the same cut rendered twice gives the same file, byte for byte, and CI checks it on every change. On some Windows machines a second render can differ from the first by a few shades in a few frames: the same film to the eye and to `nl.critique.same`, but not the same bytes. See [issue #34](https://github.com/beeth73/niveuler/issues/34).

## Install

```bash
pip install niveuler                 # the library and the `niveuler` command
pip install "niveuler[all]"          # plus progress bars, camera RAW, SOFA files and OpenCV for face scoring
```

Or, once the conda-forge package is accepted, with conda, which brings FFmpeg along:

```bash
conda install -c conda-forge niveuler
```

conda-forge's Pillow is built without text layout, so under conda, titles in Indic, Arabic and similar scripts are refused (`niveuler doctor` says so); the pip install has it.

Video and sound need **FFmpeg** 6.0 at least; HEIC photos need 7.1 and HDR or wide-gamut clips need 8 ([minimum version of each feature](https://niveuler.bhushanladgaonkar.me/using/install.html#minimum-versions)):

| System | FFmpeg | For Indic, Arabic and Hebrew titles |
|---|---|---|
| macOS | `brew install ffmpeg` | `brew install fribidi` |
| Ubuntu, Debian | `sudo apt install ffmpeg` | `sudo apt install libfribidi0` |
| Windows | `winget install Gyan.FFmpeg` | the FriBiDi library on the PATH (see Pillow's installation notes) |

Without FriBiDi, titles in those scripts are refused rather than drawn wrongly. `niveuler doctor` lists what this machine has and what each missing piece would add. Optional extras: `progress` (tqdm bars), `raw` (camera RAW via LibRaw), `sofa` (measured head responses from `.sofa` files, with h5py), `faces` (face-aware shot scoring with OpenCV; it also needs OpenCV's small YuNet face model, downloaded once by hand: `niveuler doctor` says where from and where to put it). Transcripts use [whisper.cpp](https://github.com/ggml-org/whisper.cpp), and light effects use Blender, both found automatically if installed.

## A first look

```python
import niveuler as nl

lib = nl.scan("~/Movies/MyYear/media")            # one row per file, a pandas DataFrame
nl.look(lib[lib.kind == "photo"].head(24))        # a numbered contact sheet (shown in a notebook; .save() it in a script)
nl.picture.drift("fort.jpg", "fort_graded.png")   # did the grade go too far?
print(nl.critique.review("film.mp4"))             # what a careful viewer would object to
```

Results print in words for people (`str()`) and turn into JSON for code (`to_dict()`); measurements such as `nl.picture.measure` are plain dictionaries. These four lines are for your own files; the rest of this page and the tutorial need none: `nl.example("clip" | "song" | "photo" | "portrait" | "folder")` makes sample media on your machine. Lost? `nl.help()` maps what niveuler can do, `nl.help("cut")` opens one topic, and `niveuler help cut` does the same in a terminal.

## Make a cut

Try it now, on sample media niveuler makes for you:

```python
import niveuler as nl

nl.set_theme("youtube")                                  # where it is going: 1920x1080, other shapes over a soft fill
lib = nl.scan(nl.example("folder"))                      # two photos, a clip and a song, made on your machine
tl = lib.nl.timeline(song=nl.example("song"), seconds=2) # cut on the song's beat
tl.title("My Year", shot=1)                              # kept on the first shot
print(tl.review())                                       # an editor's notes before rendering: nothing to look at
tl.plan("cut.mp4").apply()                               # one encode
print(tl.check("cut.mp4"))                               # the finished file, measured
tl.export("reel.mp4", "instagram reel").apply()          # the same edit for a phone, 9:16, clear of the app's buttons
```

`nl.exports()` lists every destination: presets such as `"cinema"`, named sizes such as `"instagram reel"` and `"4:5"`, and the export choices. An output ending in `.gif` makes a GIF for a README.

On your own folder, the same with your house style and pandas filters:

```python
import niveuler as nl

nl.set_theme("instagram", title_color="#fff3dc")         # where it is going, plus your house style
lib = nl.scan("~/Movies/MyYear/media")                   # the media table
july = lib[lib.taken_at.dt.month == 7]                   # filter with pandas...
tl = july.nl.timeline(song="song.mp3", song_start=31, seconds=2,
                      order="mix", pace=True)            # ...then cut on the beat
tl.title("माझं वर्ष ✨", at=0.5)                           # any language and script, emoji too
print(tl)                                                # shots, times, notes, in words
print(tl.review())                                       # an editor's notes before rendering
tl.save("cut.json"); tl.to_otio("cut.otio")              # diffable; OpenTimelineIO, for an editor
tl.plan("cut.mp4").apply()                               # one encode, aiming at -14 LUFS, true peaks under -1 dB
```

The same from a terminal:

```bash
niveuler cut ~/Movies/MyYear/media --song song.mp3 --from 31 --for instagram --mix --pace --title "My Year" -o cut.mp4
```

One call for the common jobs on your own files, each returning a plan you read before `apply()` (try them on `nl.example("clip")`):

```python
nl.title("clip.mp4", "सह्याद्री, पावसात").apply()          # a title over a clip
nl.subtitle("talk.mp4", burn=True).apply()               # transcribed on this machine, drawn in
nl.light("IMG_0412.RW2", "glint").apply()                # real light from Blender, laid on top
```

## Edit like an editor

A cut can be changed the way an editor changes one, and every change is a note you can read back:

```python
tl.remove(4); tl.move(2, 6); tl.trim(3, head=0.5); tl.nudge(5, frames=2)   # each edit is in tl.edits
tl.song("thumri.wav", at=62.0, crossfade=6, on="harmony")   # a second song, crossfaded on the first one's harmony
tl.snap("phrase", follow="voice")                           # cuts on the music's phrases, never inside a sung line
tl.end(on="cadence")                                        # the picture ends where the music resolves
tl.layer("logo.png", 1.0, 5.0, x=([0, 4], [0.2, 0.8]))      # pictures over the cut, with keyframes
tl.disclose()                                               # an end card saying what in the film was made
tl.accept("review.black", "the film opens on black")        # a note that is meant, kept with its reason
```

Titles can be 3D letters or words carved in stone, photographs can be drawn in ink, and whole flat illustrated
scenes can be built shape by shape (experimental, `nl.scene.stage`), all rendered in
[Blender](https://niveuler.bhushanladgaonkar.me/howto/scenes.html). Old records are
[cleaned](https://niveuler.bhushanladgaonkar.me/howto/old-records.html), with everything taken off
kept to listen to. Hindustani music cuts on its [tala](https://niveuler.bhushanladgaonkar.me/howto/tala.html).
A cut [goes out as OpenTimelineIO and comes back](https://niveuler.bhushanladgaonkar.me/howto/resolve.html),
for DaVinci Resolve and other editors (tested by writing the file and reading it back, not inside Resolve), or
leaves as a CMX3600 EDL. [Editing a cut](https://niveuler.bhushanladgaonkar.me/howto/editing.html)
has the rest.

## Sound for every room

The same timeline can be mixed in 5.1 for a television, with an AC-3 track, a room round the audience in the rear speakers, and a fold-down that stays clear in stereo. `nl.spatial.binaural` turns that mix into one for headphones, and narration, sound effects and J and L cuts go on their own tracks:

```python
nl.set_theme("cinema", audio_codec="ac3")                # 5.1, for a television (the cut keeps its frame size and rate)
tl.room(-16, room="hall")                                # the room, in the rear speakers
tl.plan("film-5.1.mp4").apply()
print(nl.critique.review("film-5.1.mp4"))                # surround checks too: rears out of phase, a silent centre to look at
```

The `cinema` theme is 24 fps, but a cut keeps the rate it was made at. To deliver at 24, render `tl.copy(fps=24)` in its
place; clips shot at another rate then repeat or drop frames.

The [surround guide](https://niveuler.bhushanladgaonkar.me/howto/surround.html), [narration](https://niveuler.bhushanladgaonkar.me/howto/narration.html) and [exporting for any screen](https://niveuler.bhushanladgaonkar.me/howto/export.html) go further.

## A whole film, step by step: Holmes

<a href="https://github.com/beeth73/niveuler/blob/main/docs/notebooks/holmes.ipynb"><img alt="A frame from the film: Sherlock Holmes in a flat illustrated style, built in Python and rendered in Blender" src="https://raw.githubusercontent.com/beeth73/niveuler/main/docs/notebooks/holmes.png" width="640"></a>

*Holmes* is the name of 0.1.5, and its notebook is a tour of what 0.1.5 can do, with a 30-second film as its
thread: *My Friend, Sherlock Holmes*. Watson tells Holmes's career, from the first deduction at 221B to the
Reichenbach Falls and the return, one shot to a bar of Sarasate's *Zigeunerweisen*, each cut an object turning into
the next scene. The lines are adapted from Arthur Conan Doyle and spoken by synthetic voices.

The pictures are made with the new, experimental stage, `nl.scene.stage`: flat shapes, glows, haze and type set at
depths in plain Python, a camera travelling through them with shakes and motion blur, rendered by Blender as flat
colour or as a lit paper diorama in which lamps cast soft shadows. [The notebook](https://github.com/beeth73/niveuler/blob/main/docs/notebooks/holmes.ipynb)
shows each 0.1.5 feature with its output on the way. [Watch the film on YouTube](https://www.youtube.com/watch?v=9iA6ya8zYHs) (and [as a Short](https://www.youtube.com/shorts/dn1Ch2NdYok)). [holmes.html](https://raw.githubusercontent.com/beeth73/niveuler/main/docs/notebooks/holmes.html) is the same notebook as one offline page, with the film at the top.

Unlike the earlier films, which fetch everything they use, this notebook runs against the film's own working
folder (its shot code, its voices and its sounds), which is not in the repository; read it here with its
outputs. To run a whole film yourself, the [Indo-Gothic notebook](https://github.com/beeth73/niveuler/blob/main/docs/notebooks/indo-gothic.ipynb)
below fetches everything it needs.

## The 0.1.4 film: Indo-Gothic

<a href="https://github.com/beeth73/niveuler/blob/main/docs/notebooks/indo-gothic.ipynb"><img alt="Indo-Gothic Bombay, with इंडो-गॉथिक मुंबई beneath it, cut into sandstone in Blender" src="https://raw.githubusercontent.com/beeth73/niveuler/main/docs/notebooks/indo-gothic.png" width="640"></a>

*Indo-Gothic* is the name of 0.1.4, and its film: the Gothic Revival buildings of Bombay, then and now, among
them Victoria Terminus, Crawford Market, the Town Hall, the Royal Opera House and the Grand Hotel. As the
buildings blend Gothic with Indian craft, the soundtrack blends Hindustani with European music: Imdad Khan's
sitar (1904), Gauhar Jaan's thumri (1905) and Caruso's *Celeste Aida* (1902). Each record is cleaned, its first
seconds left as found.

[The notebook](https://github.com/beeth73/niveuler/blob/main/docs/notebooks/indo-gothic.ipynb) carves the title
into stone in Blender, in English and Marathi. It draws photographs in ink before the photographs come through,
cuts the first part on the sitar's phrases and the rest on each singer's lines, and lays in street sounds, a mill
whistle and a train. Caruso's start is chosen so that his last note ends the film on a cadence. The end card says
what was made. The critic checks the film before it is delivered. [Watch the film on YouTube](https://www.youtube.com/watch?v=SgxHjizCSng). [indo-gothic.html](https://raw.githubusercontent.com/beeth73/niveuler/main/docs/notebooks/indo-gothic.html)
is the same notebook as one offline page, with the film at the top.

```bash
pip install niveuler jupyterlab
curl -LO https://raw.githubusercontent.com/beeth73/niveuler/main/docs/notebooks/indo-gothic.ipynb
jupyter lab indo-gothic.ipynb
```

Every release has a name and a film on its theme. [*Moonlight*](https://github.com/beeth73/niveuler/blob/main/docs/notebooks/moonlight.ipynb)
(0.1.3) cuts eleven moonlit paintings from The Met to Beethoven's *Adagio sostenuto*, on the harmony, with a title
page in three scripts, and delivers it to every screen. [Watch it on YouTube](https://www.youtube.com/watch?v=0TvBTRYNVfU).

## How it works

1. **`nl.scan(folder)`** reads the media folder into a table (pandas), one row per file. The folder is only read.
2. **Filter, score, pick** with pandas, then **`lib.nl.timeline(...)`** builds a timeline: shots, a song, titles.
3. **`tl.review()`** gives an editor's notes before anything is rendered.
4. **`tl.plan(path)`** says what will be written; **`apply()`** renders it with one encode.
5. **`tl.check(path)`** measures the finished file (loudness, flashes, black, freezes); **`tl.to_otio()`** writes the cut as OpenTimelineIO for an editor.

Pictures are joined in FFmpeg and sound is mixed in numpy, so loudness is measured, not guessed. Long cuts render in lossless pieces, and the picture is encoded lossily once (the sound may be encoded again, always from its lossless mix, to hold its peaks). Colour is managed: ICC profiles are read, HDR and wide-gamut clips are converted to Rec.709 with FFmpeg 8 or later and refused on older FFmpeg rather than mislabelled, and output is tagged BT.709. When the result falls short of a target (a quiet song that cannot reach -14 LUFS without clipping, say), a note says so. [How it works](https://niveuler.bhushanladgaonkar.me/project/HOW_IT_WORKS.html) has the parts, the render, the write rules and the agent safety boundary, with diagrams; [Why niveuler, if FFmpeg exists](https://niveuler.bhushanladgaonkar.me/project/WHY_NOT_FFMPEG.html) says what it adds to FFmpeg, layer by layer.

## Use it from an AI agent

niveuler is an MCP server, and the same tools are plain Python calls:

```bash
claude mcp add niveuler -- niveuler mcp      # Claude Code; any MCP client can run `niveuler mcp`
```

```python
from niveuler import tools
tools.describe()                                   # tool names, descriptions, JSON schemas
tools.call("find", {"folder": "~/Movies/MyYear/media", "kind": "photo", "limit": 5})
```

The eleven tools find, look, measure, compare a grade with its original (drift), review, verify a film against its manifest, transcribe, map songs, propose cuts, edit them and render a small draft. They take JSON and return JSON, and mistakes come back as explained errors, never exceptions. An agent reads only your media folders (Movies, Videos, Pictures, Music, or the ones you set with `nl.config.set_media_roots`). It never writes your files: a proposed cut is JSON that you choose to render.

**Using an AI assistant?** [Ask your AI to use niveuler](https://niveuler.bhushanladgaonkar.me/using/ai-prompt.html) has a prompt to paste into any
assistant or coding agent, with every link it needs, and [llms.txt](https://niveuler.bhushanladgaonkar.me/llms.txt) is a map of the documentation
made for AI tools.

## Models and connectors (experimental)

> **Experimental.** Asking models about your media, and connecting to outside MCP servers such as Canva, work against test servers, and asking models has worked against a real local vision model (llama.cpp); neither has been tried against cloud models or the real Canva service yet. They may change in any release. Nothing else in niveuler depends on them. [What is and isn't tested](https://niveuler.bhushanladgaonkar.me/project/API.html#what-experimental-means-for-models-and-connectors).

```python
nl.models.add("local", "http://localhost:11434/v1", model="qwen2.5vl")   # Ollama, LM Studio, vLLM...
print(nl.models.describe("photo.heic"))
nl.mcp.add_connector("canva", preset="canva")                           # sign-in happens in your browser
```

## What niveuler promises

Tests enforce the first four and review holds the fifth; [QA.md](https://niveuler.bhushanladgaonkar.me/project/QA.html) lists the rules and what holds each.

1. **Your originals are never written.** Anything that writes is planned first and refused inside a folder you have scanned, however its name is spelled.
2. **One lossy generation.** Intermediates are lossless and the picture is encoded lossily once. The sound may be encoded again, to hold its peaks, always from the lossless mix. The finished file is checked against its plan.
3. **Nothing leaves your machine unless you ask.** There is no telemetry, and by default no uploads or cloud calls. A cloud model gets pictures only if you add it with `allow_media=True`, and the optional Canva connector runs only when you set it up.
4. **Looks stay natural.** `nl.picture.drift` measures a grade against its original and says when it has gone far enough to look edited. The light effects (`nl.light`) only add light; other layers may multiply or darken.
5. **Every automatic choice says why**, in a note on the result.

## Documentation

**The documentation is at [niveuler.bhushanladgaonkar.me](https://niveuler.bhushanladgaonkar.me/)**, laid out as Python's own is, with a search and
an index of every function. It is built from `docs/` with Sphinx, so `python -m sphinx -b html docs docs/_build/html`
(after `pip install "niveuler[docs]"`) makes the same site on your machine.

| Part | What it holds |
|---|---|
| [Tutorial](https://niveuler.bhushanladgaonkar.me/tutorial/index.html) | Start here: niveuler step by step, on sample media; every example runs as written |
| [How-to guides](https://niveuler.bhushanladgaonkar.me/howto/index.html) | One job each: your own media, destinations, exporting for any screen, narration, cinematic looks, 5.1 sound, mixing, sound effects, subtitles, fonts, Resolve, models |
| [Setup and usage](https://niveuler.bhushanladgaonkar.me/using/index.html) | Installing, the `niveuler` command, configuration, troubleshooting |
| [Library reference](https://niveuler.bhushanladgaonkar.me/library/index.html) | Every module, class and function, made from the docstrings (`nl.help` and `help()` in Python too) |
| [Glossary](https://niveuler.bhushanladgaonkar.me/glossary.html) | The editing and sound terms used here |
| [What's new](https://niveuler.bhushanladgaonkar.me/whatsnew.html) | Every notable change |
| [Holmes notebook](https://github.com/beeth73/niveuler/blob/main/docs/notebooks/holmes.ipynb) | A tour of 0.1.5 as a film: *My Friend, Sherlock Holmes*, 30 seconds told by Watson, drawn as flat illustration with the stage in Blender ([film](https://www.youtube.com/watch?v=9iA6ya8zYHs)) |
| [Indo-Gothic notebook](https://github.com/beeth73/niveuler/blob/main/docs/notebooks/indo-gothic.ipynb) | A whole film of Bombay's Gothic buildings, with Blender and three cleaned records from 1902 to 1905 ([film](https://www.youtube.com/watch?v=SgxHjizCSng)) |
| [Moonlight notebook](https://github.com/beeth73/niveuler/blob/main/docs/notebooks/moonlight.ipynb) | A whole film from The Met's paintings and Beethoven, step by step ([film](https://www.youtube.com/watch?v=0TvBTRYNVfU)) |
| [About the project](https://niveuler.bhushanladgaonkar.me/project/index.html) | The design, [public API](https://niveuler.bhushanladgaonkar.me/project/API.html), [decisions](https://niveuler.bhushanladgaonkar.me/project/DECISIONS.html), [quality criteria](https://niveuler.bhushanladgaonkar.me/project/QA.html), trials, critique and [roadmap](https://niveuler.bhushanladgaonkar.me/project/ROADMAP.html) |

## Development

```bash
git clone https://github.com/beeth73/niveuler && cd niveuler
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest -m "not slow" -n 4                # about a minute; `pytest -n 4 && ruff check src tests && mypy` before a commit
```

Read [CONTRIBUTING.md](https://github.com/beeth73/niveuler/blob/main/CONTRIBUTING.md) before sending a change. Security problems go through [SECURITY.md](https://github.com/beeth73/niveuler/blob/main/SECURITY.md), not public issues.

## Licence

niveuler is licensed under the [Mozilla Public License 2.0](https://github.com/beeth73/niveuler/blob/main/LICENSE). You can use it in any project, open or closed. If you share changed versions of niveuler's own files, those files stay under MPL-2.0. Third-party credits are in [NOTICE](https://github.com/beeth73/niveuler/blob/main/NOTICE).
