# The overview picture, box by box

![What niveuler does today](../overview.png)

The picture was drawn for 0.1.2. 0.1.3 adds delivery to every screen, 5.1 and headphones, narration, looks and fonts; they are in the boxes below.

A technical reading of the overview picture, top to bottom. For the parts and their diagrams, see [How it works](HOW_IT_WORKS.md); for which names are meant to last, see [API.md](API.md). Decisions are cited as Dnn ([DECISIONS.md](DECISIONS.md)).

## Top row: folder → table → plan

| Box | What it is | Detail |
|---|---|---|
| **Your folder** | Any folder of video, photo, camera RAW and audio | Only ever read (D2). Hidden files and symlinks are skipped. |
| **Media table** | `nl.scan(folder)` → a pandas DataFrame, one row per file | Columns: `id` (SHA-256), `path`, `kind`, `ext`, `bytes`, `mtime`, `taken_at`, `w`, `h`, `orientation`, `fps`, `dur_s`, `vcodec`, `acodec`, `sample_rate`, `channels`, `error`. Cached as JSON; a rescan rehashes only files whose size or mtime changed (D3, D4). The `lib.nl` accessor drives every call from the table (`lib.nl.photos`, `lib.nl.look`, `lib.nl.timeline`), as seaborn's `data=` does (D31). |
| **Plan, then apply** | Anything that writes returns a `Plan` first | A plan lists its steps, outputs, estimated size and time, and any reason it would be refused. `apply()` writes through a temporary file and an atomic rename. Plans refuse to write inside a scanned (protected) folder or over a file that is not niveuler's own without `overwrite=True` (D13). A cut is encoded once (D30). |

## Make and judge

The nine boxes in the middle. Each was tried on a real year-end film's media during development (results in [TRIALS.md](TRIALS.md); the media is not in the repository).

### Picture (`nl.picture`)
- `measure(still)` returns `sharpness` (variance of the Laplacian), `luma_median`, `saturation` (mean chroma), `crushed` (share with luma < 0.02), `clipped` (luma > 0.98) and `cast`.
- `drift(original, graded)` compares a graded copy with its original against `Limits`: saturation +15% relative, crushed +2 points, clipped +1 point, luma shift 0.12, cast 0.04. These come from the film: the grade that was kept stayed within +4 to 10% saturation; the one that was rejected added 20 to 37%.
- Everything is measured in one working space: sRGB for stills, Rec.709 for video. Embedded ICC profiles (Display P3, Adobe RGB) are converted on the way in, and BT.709 tags are written on the way out (D43).

### Critique (`nl.critique.review(film)`)
- One decode finds cuts (FFmpeg scene score 0.3), flash shots (< 0.6 s), black runs (luma < 0.10 for ≥ 0.08 s), freezes (> 8 s) and loudness (EBU R128 integrated LUFS and true peak).
- Slow dissolves count as cuts too: a gradual change between two different pictures, told apart from a title or a fade that only brightens or darkens the same picture (D77).
- In a 5.1 file it also checks each speaker: one that never sounds, a rear pair out of phase, an LFE carrying more than bass, and a stereo fold-down that clips or where channels cancel.
- Defaults: −14 LUFS ±1 LU, true peak ≤ −1 dBTP. Returns `issues` (start_s, end_s, severity, kind, detail) and a written verdict, with problems apart from items to look at that may be intended.

### Speech (`nl.speech.transcribe`)
- Runs whisper.cpp on this machine, any language (D18). Gives one row per segment, or per word with `words=True` for cutting on words.
- Subtitles are read and written as SRT/VTT, or burned in as an overlay of shaped text images.

### Sound (`nl.sound`)
- `analyze(song)` → `SongMap`: tempo (70 to 180 BPM, folded toward 115), beats refined to transients, bars, phrase changes (spectral novelty), drops and a loudness curve.
- A pulse check refuses beats for audio with no steady pulse, such as speech, hiss or random hits (D49, T12). Tempo is also measured in 8 s windows, and a song whose tempo changes says so (`tempo_range`, D50).
- `Mix` sums in float numpy at 48 kHz, normalises to the target LUFS, and limits to the ceiling using 4× oversampled, 16-tap true peaks (D20, D31). A song too quiet to reach the target under the ceiling stays under it, with a note.
- Mixes have tracks, buses and stems, in any layout from mono and stereo to quad, 5.1 and 7.1 (`nl.layouts`). Each track can carry EQ, compression and reverb, and music is ducked only while a voice speaks.
- A room (`tl.room`) puts the music's reverb in the rear speakers, half shared between them so they never cancel. The 5.1 mix folds down to stereo by the ITU coefficients, and the fold-down is measured too.
- `nl.spatial` turns a mix into binaural sound for headphones (a spherical head model, or your own measured head responses from a SOFA file) and into AmbiX for 360-degree players.

### SFX (`nl.sfx`)
- `register(folder)` indexes a sound-effects pack, reading licences from `LICENCES.txt`. Each sound gets two hit points: `attack` (the steepest rise) and `peak` (the loudest 20 ms).
- `place` and `on_times` line those points up with cuts. `credits()` lists the attributions owed (D22).

### Effects (`nl.effects`)
- Blender renders headless, cached by recipe. Three effects: `leak`, `glint` and `rings`, each emitted light on black (D23, D25).
- They are added with a screen blend, which can only add light. A check after `apply()` measures a few frames, scaled down: outside the effect they should be unchanged, inside it not darker (both within 0.02 on average).

### Text (`nl.text`, `nl.fonts`)
- Any script: shaping by HarfBuzz and FriBiDi through Pillow's Raqm layout, so Devanagari conjuncts, Arabic joining and right-to-left order come out right, including colour emoji (D28).
- `nl.fonts` indexes the installed fonts and picks, for each stretch of text, a face that covers its characters. Chinese, Japanese and Korean faces are chosen by `language`.
- Where Raqm or FriBiDi is missing, complex scripts are refused, not drawn wrongly.
- Titles are measured before drawing and refused if they cannot fit the frame (D52).
- Fonts by role (`"serif"`, `"sans"`, `"display"`, `"mono"`), your own font files, and Google Fonts fetched by name with their licences (`nl.fonts.google`). Titles keep inside each destination's safe area, clear of the app's buttons and captions.

### Timeline (`nl.Timeline`)
- The edit as data: shots (clip stretches or held stills), a song, titles.
  - `snap` puts cuts on beats, bars or phrases.
  - `dissolve` softens chosen cuts, or those on phrases, drops or bars; with neither it is refused.
  - `pace` sets shot lengths from the song's loudness.
  - `narrate` adds a voice with captions from its transcript; J and L cuts let sound lead or trail the picture.
  - `grade` and `letterbox`, or a recipe such as `"film"` or `"noir"` (`nl.recipes()`), give a look; your own LUTs work too.
  - `repeats` finds the same picture used twice; `review` reports it.
- `plan(out)` renders in one encode, by size:
  - up to 24 shots in one FFmpeg graph;
  - longer cuts in lossless FFV1 pieces of 12 shots, then one final pass adds titles and sound (D45, T11).
- After rendering, `check` reviews the result against the cuts it planned.
- `save`/`load` use JSON; `load(..., from_agent=True)` re-checks every value and file.
- `export(out, to)` makes the same edit for another destination: a name from `nl.exports()` sets frame, frame rate, fit, codecs and safe area, and the theme in force is left as it was.
- `to_otio` writes OpenTimelineIO for DaVinci Resolve (D31), voices, captions and ambience included. `notes` says what the render had to compromise on.

### Theme (`nl.set_theme`, `nl.theme`)
- House style set once, like seaborn's `set_theme` (D29): title colour, position and font; shadow; fade (0.4 s); loudness (−14 LUFS); ceiling (−1 dBFS); song fade (1.5 s); channels and audio codec. Explicit arguments always win.
- Destination presets:

| Preset | Frame | fps | Master | Loudness | Sound |
|---|---|---|---|---|---|
| `instagram` | 1080×1920 | 30 | .mp4 | −14 | stereo |
| `youtube` | 1920×1080 | 25 | .mp4 | −14 | stereo |
| `broadcast` | 1920×1080 | 25 | .mov | −23 | stereo |
| `master` | 1920×1080 | 25 | .mov | left as is | stereo |
| `cinema` | 1920×1080 | 24 | .mov | −24 | 5.1 |

- Named sizes for the places a film goes (`nl.sizes()`): Instagram reel, story and post, YouTube and Shorts, TikTok, LinkedIn, X, Facebook, and plain shapes from 9:16 to 21:9 and 4K, each with the margins its app leaves clear.

## Who and what works through it

| Box | Entry point | Boundary |
|---|---|---|
| **You** | Python (`import niveuler as nl`) and the terminal: `niveuler cut`, `tools`, `mcp`, `doctor`, `protected` | Every write is a plan; nothing touches the originals. |
| **AI agents** | `niveuler mcp` (MCP over stdio) or `nl.tools.call` (JSON in, JSON out) | Nine tools: find, look, measure, drift, review, verify, transcribe, song and propose_cut. They read only the media roots (Movies, Videos, Pictures, Music, or `set_media_roots`). Arguments are checked against a schema; file text in results is marked as data, not instructions. Agents propose cuts as JSON and write nothing (D15, D27). |
| **Models** *(experimental)* | `nl.models.add/ask/describe` | OpenAI- or Anthropic-shaped endpoints. Local endpoints may be sent anything; remote ones get pictures only with `allow_media=True`. Pictures are sent shrunk to a 1024 px long side. Keys come only from environment variables, never over plain http or across a redirect. Tested against fake servers and one real local model, not yet against a cloud model (D26, D55, D60). |
| **Connectors** *(experimental)* | `nl.mcp.add_connector`, `nl.mcp.connect` | Outside MCP servers, such as Canva through `mcp-remote`. Sign-in happens in your browser, and niveuler stores no secret. Tested against fake servers and niveuler's own server, not yet against Canva itself (D27, D55). |

## The footer

- **Out:**
  - Video: H.264, HEVC, AV1, VP9, ProRes, DNxHR and lossless FFV1, in `.mp4`, `.mov`, `.mkv` and `.webm`; `.gif` and `.webp` for moving pictures without sound.
  - Sound: AAC, AC-3, E-AC-3, Opus or PCM with the picture; `.wav`, `.mp3`, `.m4a` and others alone; AmbiX for 360-degree players.
  - Edits: `.otio` (OpenTimelineIO) for editors such as DaVinci Resolve; not yet tried inside one.
  - Subtitles: SRT/VTT, or burned in.
- **Reads:** stills through Pillow, then LibRaw for camera RAW (`niveuler[raw]`), then FFmpeg for HEIC, EXR and the rest (D24). Video and audio through FFmpeg. Runs on Linux, Windows and macOS; CI tests all three.
- **Uses what it finds:**
  - `nl.integrations.available()` (or `niveuler doctor`) detects FFmpeg, whisper.cpp, Blender, DaVinci Resolve's scripting module and yt-dlp. niveuler never installs any of them (D17).
  - Each tool is marked if it uses the network.
  - yt-dlp stays off until named in `NIVEULER_ENABLE`.
  - Every FFmpeg call goes through one runner that reads local files only, writes absolute outputs and has a time limit.
