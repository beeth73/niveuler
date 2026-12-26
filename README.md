# niveuler

**Personal films as data, for people and AI agents.** Your media folder becomes a pandas table. A cut becomes a timeline you can print, diff and open in DaVinci Resolve. Titles work in any language and script, the sound lands at a measured loudness, and a critic reviews the result. Everything runs on your own machine.

[![CI](https://github.com/beeth73/niveuler/actions/workflows/ci.yml/badge.svg)](https://github.com/beeth73/niveuler/actions/workflows/ci.yml)
[![Licence: MPL-2.0](https://img.shields.io/badge/licence-MPL--2.0-blue.svg)](https://github.com/beeth73/niveuler/blob/main/LICENSE)
![Python 3.10 to 3.13](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue.svg)

![What niveuler does: a media folder becomes a table, then a timeline cut on the beat, then a finished film](https://raw.githubusercontent.com/beeth73/niveuler/main/docs/overview.png)

*niveuler* is said "nee-vu-ler". It comes from the French *niveler*, "to level", with its middle e turned into "eu" (niv·eu·ler). It is written in code as `import niveuler as nl`.

Status: alpha (0.1.0, the first release). Names marked stable in the [public API](https://github.com/beeth73/niveuler/blob/main/docs/API.md) are meant to last; models and connectors are experimental; everything else may still change.

## Install

```bash
pip install niveuler                 # the library and the `niveuler` command
pip install "niveuler[all]"          # plus progress bars, camera RAW and face scoring
```

niveuler needs **FFmpeg** (version 6 or later) for video and sound:

| System | FFmpeg | For Indic, Arabic and Hebrew titles |
|---|---|---|
| macOS | `brew install ffmpeg` | `brew install fribidi` |
| Ubuntu, Debian | `sudo apt install ffmpeg` | `sudo apt install libfribidi0` |
| Windows | `winget install Gyan.FFmpeg` | the FriBiDi library on the PATH (see Pillow's installation notes) |

Without FriBiDi, titles in those scripts are refused rather than drawn wrongly. `niveuler doctor` lists what this machine has and what each missing piece would add. Optional extras: `progress` (tqdm bars), `raw` (camera RAW via LibRaw), `faces` (face-aware shot scoring with OpenCV). Transcripts use [whisper.cpp](https://github.com/ggml-org/whisper.cpp), and light effects use Blender, both found automatically if installed.

## A first look

```python
import niveuler as nl

lib = nl.scan("~/Movies/MyYear/media")            # one row per file, a pandas DataFrame
nl.look(lib[lib.kind == "photo"].head(24))        # a numbered contact sheet
nl.picture.drift("fort.jpg", "fort_graded.png")   # did the grade go too far?
print(nl.critique.review("film.mp4"))             # what a careful viewer would object to
```

Every result prints in words for people (`str()`) and turns into JSON for code (`to_dict()`). No examples need your own footage: `nl.example("clip" | "song" | "photo" | "portrait" | "folder")` makes sample media on your machine.

## Make a cut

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
tl.save("cut.json"); tl.to_otio("cut.otio")              # diffable; opens in DaVinci Resolve
tl.plan("cut.mp4").apply()                               # one encode, aiming at -14 LUFS, peaks under -1 dB
```

The same from a terminal:

```bash
niveuler cut ~/Movies/MyYear/media --song song.mp3 --from 31 --for instagram --mix --pace --title "My Year" -o cut.mp4
```

One call for the common jobs, each returning a plan you read before `apply()`:

```python
nl.title("clip.mp4", "सह्याद्री, पावसात").apply()          # a title over a clip
nl.subtitle("talk.mp4", burn=True).apply()               # transcribed on this machine, drawn in
nl.light("IMG_0412.RW2", "glint").apply()                # real light from Blender, laid on top
```

## How it works

```mermaid
flowchart LR
    A["Media folder"] -->|"nl.scan"| B["Media table<br/>(pandas)"]
    B -->|"filter, score, pick"| C["Timeline<br/>shots, song, titles"]
    C -->|"review()"| R["Editor's notes"]
    C -->|"plan(path)"| P["Plan: what will be written"]
    P -->|"apply()"| F["Film, encoded once"]
    F -->|"check()"| K["Loudness, flashes, black, freezes checked"]
    C -->|"to_otio"| J["DaVinci Resolve"]
```

Pictures are joined in FFmpeg and sound is mixed in numpy, so loudness is measured, not guessed. Long cuts render in lossless pieces, and the film is encoded lossily once. Colour is managed: ICC profiles are read, HDR is brought to SDR where FFmpeg can, and output is tagged BT.709. When the result falls short of a target (a quiet song that cannot reach -14 LUFS without clipping, say), a note says so. [How it works](https://github.com/beeth73/niveuler/blob/main/docs/HOW_IT_WORKS.md) has the parts, the render, the write rules and the agent safety boundary, with diagrams.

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

The tools find, look, measure, review, transcribe, map songs and propose cuts. They take JSON and return JSON, and mistakes come back as explained errors, never exceptions. An agent reads only your media folders (Movies, Videos, Pictures, Music, or the ones you set with `nl.config.set_media_roots`). It never writes your files: a proposed cut is JSON that you choose to render.

## Models and connectors (experimental)

> **Experimental.** Asking models about your media, and connecting to outside MCP servers such as Canva, work against test servers but have not yet been tried against real models or services. They may change in any release. Nothing else in niveuler depends on them. [What is and isn't tested](https://github.com/beeth73/niveuler/blob/main/docs/API.md#what-experimental-means-for-models-and-connectors).

```python
nl.models.add("local", "http://localhost:11434/v1", model="qwen2.5vl")   # Ollama, LM Studio, vLLM...
print(nl.models.describe("photo.heic"))
nl.mcp.add_connector("canva", preset="canva")                           # sign-in happens in your browser
```

## What niveuler promises

Tests enforce each of these; [QA.md](https://github.com/beeth73/niveuler/blob/main/docs/QA.md) lists them all.

1. **Your originals are never written.** Anything that writes is planned first and refused inside a folder you have scanned, however its name is spelled.
2. **One lossy encode.** Intermediates are lossless; the finished file is checked against its plan.
3. **Nothing leaves your machine unless you ask.** There is no telemetry, and by default no uploads or cloud calls. A cloud model gets pictures only if you add it with `allow_media=True`, and the optional Canva connector runs only when you set it up.
4. **Looks stay natural.** `nl.picture.drift` measures a grade against its original and says when it has gone far enough to look edited; effects only ever add light.
5. **Every automatic choice says why**, in a note on the result.

## Documentation

| Page | What it holds |
|---|---|
| [The overview, box by box](https://github.com/beeth73/niveuler/blob/main/docs/OVERVIEW.md) | The picture above, explained technically |
| [How it works](https://github.com/beeth73/niveuler/blob/main/docs/HOW_IT_WORKS.md) | The design, with diagrams |
| [Gallery](https://github.com/beeth73/niveuler/blob/main/docs/gallery.md) | Titles, contact sheets, scores and a review, made from the examples |
| [Public API](https://github.com/beeth73/niveuler/blob/main/docs/API.md) | Which names are stable, and how they change |
| [Quality criteria](https://github.com/beeth73/niveuler/blob/main/docs/QA.md) | Rules the code may never break, output targets, the release checklist |
| [Decisions](https://github.com/beeth73/niveuler/blob/main/docs/DECISIONS.md) | Every behaviour, with the reason and the evidence |
| [Trials](https://github.com/beeth73/niveuler/blob/main/docs/TRIALS.md) | Measurements on real and generated material |
| [Critique](https://github.com/beeth73/niveuler/blob/main/docs/CRITIQUE.md) | Weaknesses found by reviews, and what became of each |
| [Roadmap](https://github.com/beeth73/niveuler/blob/main/docs/ROADMAP.md) | What is done and what is next |
| [Other tools](https://github.com/beeth73/niveuler/blob/main/docs/LANDSCAPE.md) | What niveuler learned from MoviePy, Remotion, seaborn and others |
| [Changelog](https://github.com/beeth73/niveuler/blob/main/CHANGELOG.md) | Every notable change |

## Development

```bash
git clone https://github.com/beeth73/niveuler && cd niveuler
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest -q && ruff check src tests && mypy
```

Read [CONTRIBUTING.md](https://github.com/beeth73/niveuler/blob/main/CONTRIBUTING.md) before sending a change. Security problems go through [SECURITY.md](https://github.com/beeth73/niveuler/blob/main/SECURITY.md), not public issues.

## Licence

niveuler is licensed under the [Mozilla Public License 2.0](https://github.com/beeth73/niveuler/blob/main/LICENSE). You can use it in any project, open or closed. If you share changed versions of niveuler's own files, those files stay under MPL-2.0. Third-party credits are in [NOTICE](https://github.com/beeth73/niveuler/blob/main/NOTICE).
