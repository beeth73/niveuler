# How niveuler works

Two explanations: a short one for anyone, then the parts, the render, the write rules, the safety boundary for agents and the song analysis, for people who will read or change the code. Each diagram is followed by the facts it stands for and the decision (D-number in [DECISIONS.md](DECISIONS.md)) that explains why.

## In one minute

A film is a list of choices: which shots, how long each lasts, where the cuts fall, what you hear, and what words appear. niveuler turns each of those choices into data you can read and change. Your media folder becomes a table, with one row per file. A cut becomes a timeline, with shots, a song and titles. Rendering is a plan you read before anything is written. Every result can be printed for a person and turned into JSON for a program, so the same calls serve you and an AI agent.

```mermaid
flowchart LR
    A["Media folder<br/>photos, clips, songs"] -->|"nl.scan"| B["Media table<br/>(pandas DataFrame)"]
    B -->|"filter, score, pick"| C["Timeline<br/>shots, song, titles"]
    C -->|"snap, pace, dissolve"| C
    C -->|"review()"| R["Editor's notes<br/>before rendering"]
    C -->|"plan(path)"| P["Plan<br/>what will be written"]
    P -->|"apply()"| F["Finished film<br/>picture encoded once"]
    F -->|"check()"| K["Checked result<br/>loudness, flashes, black, freezes"]
    C -->|"save / to_otio"| J["cut.json / cut.otio<br/>DaVinci Resolve"]
    C -->|"export(path, to)"| X["The same edit for each screen<br/>reel, post, web, 5.1 television"]
```

Your original files are only ever read. Everything niveuler makes goes to the place you name, or to its own cache, and a folder you have scanned is protected from writes.

## The parts

```mermaid
flowchart TB
    P["People<br/>Python: import niveuler as nl · terminal: niveuler cut, doctor"]
    A["AI agents<br/>MCP server · tools.call"]
    T["tools, mcp<br/>arguments checked · only your media folders · results marked as data"]
    API["Public API<br/>scan, lib.nl · Timeline · theme · title, subtitle, light<br/>export, sizes, recipes, grade · critique, picture, scoring, look<br/>sound, layouts, spatial, sfx, speech · text, fonts · effects, terminal · models (experimental)"]
    R["Rules every write keeps<br/>plan: Plan, check_write, protect · config: folders, endpoints"]
    H["Internal helpers<br/>_render, _otio · _decode, _color · _ff (every FFmpeg call) · _net (HTTP rules)"]
    X["Programs on your machine<br/>FFmpeg, ffprobe · whisper.cpp · Blender · LibRaw"]
    P --> API
    A --> T --> API
    API --> R --> H
    API --> H
    H --> X
```

- **catalog** reads a folder into a DataFrame (path, kind, bytes, date taken, duration, width and height, codecs, content hash), caches it by folder, and protects the folder. **accessor** adds `lib.nl`, so a filtered table can become a timeline, a contact sheet or a list of copies (D31, after seaborn's `data=`).
- **timeline** holds the edit. Shots, the song and titles are plain dataclasses, and `to_dict()` and `load()` round-trip them as JSON (D30).
- **theme** sets the house style once: frame size, frame rate, loudness, title look (D29). Presets: `instagram`, `youtube`, `broadcast`, `master` and `cinema` (5.1); named sizes for each app, with their safe areas; recipes for a look (`film`, `noir` and others). `Timeline.export` uses the same names for one more destination without changing the theme (D76).
- **sound**, **layouts** and **spatial** mix in any layout from mono to 7.1, fold 5.1 down to stereo, add a room in the rear speakers, and render binaural sound for headphones and AmbiX for 360-degree players.
- **_ff** is the only door to FFmpeg. Every input is a local `file:` path behind a protocol allow-list, every call has a time limit, and `%` in an image path can never pick a different file (S3, S8, D49, D50).

## A render, step by step

```mermaid
flowchart TD
    S["Timeline"] --> V{"more than 24 shots?"}
    V -->|"no"| G["one FFmpeg filter graph"]
    V -->|"yes"| PC["lossless FFV1 pieces of 12 shots<br/>split only at hard cuts"]
    PC --> G2["final pass joins the pieces"]
    ST["stills: decoded, ICC to sRGB,<br/>shrunk to frame size"] --> G
    ST --> PC
    G --> T["titles: drawn as transparent cards<br/>(any script, shaped text)"]
    G2 --> T
    M["sound: song, voices and effects mixed in numpy,<br/>in stereo or 5.1, ducked under voices,<br/>at the target loudness, true peaks under the ceiling"] --> E
    T --> E["encode picture once<br/>tagged BT.709"]
    E --> C["check(): cuts and dissolves, black, flashes, freezes,<br/>loudness and peaks measured on the file,<br/>speakers and fold-down in 5.1"]
```

- Pictures are joined in FFmpeg; sound is mixed in numpy, where loudness can be measured and limited exactly (D20, D31). If a song cannot reach the target without passing the peak ceiling, it stays under the ceiling and a note says so. The picture is encoded lossily once. Lossy sound is measured after encoding, and if its peaks are over the ceiling it is encoded again from the lossless mix, the picture copied untouched. Pieces in between are lossless, so long cuts do not lose quality (D45).
- Memory stays flat on long cuts: 40 shots peak at 1.7 GB instead of 4.6 GB (T11).
- Colour: stills are converted from their ICC profile to sRGB and clips from HDR or wide gamut to Rec.709 with FFmpeg 8 or later. Older FFmpeg converts the matrix only, so there an HDR or wide-gamut clip is refused when planning (`CannotConvertColour`, 0.1.5) instead of being tagged Rec.709 unconverted; untagged and Rec.709 clips render on any FFmpeg. The output is tagged BT.709, so players show it as made (D43).

## The write rules

Nothing writes a file without passing the same checks. A `Plan` lists what it will write. `apply()` refuses the whole plan if any one write breaks a rule.

```mermaid
flowchart TD
    W["a write: render, save, export,<br/>subtitles, manifest"] --> P{"inside a protected folder?<br/>(compared by identity, so<br/>TRIP = Trip, and accents match)"}
    P -->|"yes"| X["refused, nothing written"]
    P -->|"no"| O{"file already there?"}
    O -->|"yes, and not overwrite=True<br/>(or not niveuler's own kind of file)"| X
    O -->|"no, or allowed"| D{"enough disk space?<br/>(plans, which know their size)"}
    D -->|"no"| X
    D -->|"yes"| T["write to a unique temporary file<br/>beside the target"]
    T --> R["rename into place<br/>(never half a file)"]
```

- Scanning a folder protects it. Protection is kept in the config folder, so it survives a cleared cache. `niveuler protected --release FOLDER` lifts it (D13, P5, P6).
- `--dry-run` prints the plan and writes nothing, not even the `.otio` file.

## Agents: what crosses the boundary

An agent is treated as a careful but untrusted caller. It can look at media and propose a cut, but it cannot render, delete or read outside the folders you allow.

```mermaid
flowchart LR
    A["AI agent"] -->|"JSON-RPC over stdio"| M["MCP server<br/>malformed, oversized (8 MB) or huge<br/>batches (50+) get errors"]
    M --> C["tools.call<br/>arguments checked against the schema<br/>and sized: lists, strings, depth, 4 MB"]
    C --> F{"inside the agent folders?<br/>Movies, Videos, Pictures, Music<br/>(or nl.config.set_media_roots)"}
    F -->|"no"| E["error result, cleaned and capped"]
    F -->|"yes"| T["find, look, measure, drift, review,<br/>verify, transcribe, song, propose_cut"]
    T --> O["result: text capped, control characters removed,<br/>marked as data, not instructions"]
    T -->|"propose_cut"| J["timeline JSON, nothing written"]
    J -->|"you decide"| L["Timeline.load(json, from_agent=True)<br/>checks every value and file again"]
```

- File names, transcripts and tags come from media. An agent could be tricked by them (prompt injection), so every result says they are data, and long or invisible text is removed or cut short (S5, D47, D49).
- What an agent sends is bounded before any work starts: lists of at most 2,000 entries, strings of at most 8,192 characters, 12 levels of nesting, 4 MB in all, and `limit` at most 500 (`find`) or 200 (`look`). A request over a limit is an error the agent can correct, never a crash (0.1.5). There is no time limit on a call yet: a long transcription runs to the end.
- The agent folders never include where the server was started, a whole disk, `~/Library`, or hidden folders (S4, D49).
- Programs niveuler starts for MCP connectors get only the environment they need, never your API keys (D49).

## Models and the network (experimental)

Tested against fake servers and one real local vision model (Qwen2.5-VL-3B on llama.cpp, D60); not yet against a cloud model (D55).

```mermaid
flowchart LR
    N["nl.models.ask / describe"] --> L{"endpoint on this machine?"}
    L -->|"yes (localhost)"| OK["may be sent anything"]
    L -->|"no"| K{"allow_media=True?"}
    K -->|"no"| NO["pictures refused<br/>(text prompts only)"]
    K -->|"yes"| H{"https?"}
    H -->|"no"| NO2["refused: keys and media never over plain http"]
    H -->|"yes"| SEND["sent, downsized to 1024 px;<br/>redirects to another host refused"]
```

Keys are read only from environment variables named in the config, never stored (D26, S1, S2).

## How a song becomes a grid to cut on

```mermaid
flowchart LR
    S["song"] --> O["onset strength<br/>(when sounds start)"]
    O --> P{"a steady pulse?<br/>whole song, or in 8 s windows"}
    P -->|"no"| N["no beats, and a note:<br/>cuts stay where they are"]
    P -->|"yes"| T["tempo, beats<br/>(dynamic programming)"]
    T --> B["bars, phrase changes, drops,<br/>loudness and busyness curve"]
    B --> SN["Timeline.snap / pace / dissolve"]
```

- Silence, hiss and speech have no beat, and niveuler says so instead of inventing one (D49). Music whose tempo drifts keeps its beats. When the tempo changes, the song map reports it (D50, T13).
- Analysis is cached by the file's content, so the second call is instant.

## Where the evidence is

- [DECISIONS.md](DECISIONS.md): every behaviour, what was decided and why.
- [TRIALS.md](TRIALS.md): measurements on real and generated material.
- [QA.md](QA.md): the rules tests enforce, and the release checklist.
- [CRITIQUE.md](CRITIQUE.md): weaknesses found by reviews, and what became of each.
