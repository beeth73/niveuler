# Decisions

Each decision gets a number, a date, what was decided, and why. Later decisions can replace earlier ones; the old entry stays and points to the new one.

## D1. Version one covers catalog, picture checks, critique and manifests (2026-12-26)

**Decided:** 0.1 ships `catalog` (folder to media table), `picture` (measure a still, check drift against its original), `critique` (black, frozen and too-short shots, loudness) and `manifest` (a record of a cut with checksums). Editing, sound analysis and render backends come later.

**Why:** these four are useful on any folder without a full editing model, and they are the parts of the year-end film pipeline that saved the most versions. The user asked to "have a go"; this is the smallest piece that stands on its own.

## D2. The source folder is read-only; the cache lives outside it (2026-12-26)

**Decided:** niveuler never creates or changes files inside a scanned folder. Its cache lives in `~/.cache/niveuler/<folder key>/` (or `$NIVEULER_CACHE`).

**Why:** the year-end film's first principle. Keeping even a hidden `.niveuler/` folder out of the user's media means a scan can never surprise anyone, and a read-only folder or drive still works.

## D3. File identity is a SHA-256 of the bytes, reused while size and mtime are unchanged (2026-12-26)

**Decided:** `id` is the SHA-256 of the file's contents. A rescan reuses the stored hash when path, size and modification time all match, and rehashes otherwise.

**Why:** a content hash survives renames and moves, so manifests keep pointing at the right file. Rehashing gigabytes on every scan would be slow; size plus mtime is the same shortcut `rsync` and `make` rely on.

## D4. The catalog cache is JSON, not pickle or Parquet (2026-12-26)

**Decided:** the media table is stored as JSON records.

**Why:** an AI agent or a person can read it without niveuler; pickle can run code when loaded; Parquet would add a large dependency (pyarrow) for tables that are a few thousand rows. Revisit if folders reach hundreds of thousands of files.

## D5. Manifests are niveuler JSON for now; OpenTimelineIO export comes later (2026-12-26)

**Decided:** 0.1 writes its own small JSON manifest. An OpenTimelineIO export is planned once `edit` exists.

**Why:** OTIO describes timelines, and 0.1 has no timeline model yet. Writing OTIO now would mean inventing one. The manifest's fields are chosen so they map onto OTIO clips later (source file, in point, out point).

## D6. `taken_at` is naive wall-clock time (2026-12-26)

**Decided:** `taken_at` has no time zone. Photos keep EXIF DateTimeOriginal as written (the camera's local time). Video and audio `creation_time`, which phones store in UTC, is converted to this machine's local time and the zone dropped.

**Why:** EXIF has no zone, so photos cannot be made zone-aware honestly. Converting videos to local time puts photos and clips from the same day in the right order in one column. Wrong for footage shot in another time zone than the machine's; a `tz` option can fix that later.

## D7. Drift limits start from the year-end film's accepted and rejected looks (2026-12-26)

**Decided:** `picture.Limits` defaults: saturation within ±15 % relative, at most 2 percentage points more crushed shadows, 1 point more clipped highlights, median brightness within ±0.12, colour cast within 0.04.

**Why:** the look the user accepted (v36 onward) added 4 to 10 % saturation; the one they rejected (v35) added 20 to 37 % and crushed 3 to 7 % of shadows. 15 % sits between them. These come from one film and one viewer, so they are a starting point, overridable per call, and should be re-checked against more films.

## D8. Measurements are taken at a fixed 1024 px long side (2026-12-26)

**Decided:** `measure` resizes every image to a 1024 px long side before measuring.

**Why:** an original and its upscaled or recompressed copy must compare fairly, and sharpness (variance of the Laplacian) changes with resolution. A fixed size makes the numbers comparable across a folder and keeps measuring fast.

## D9. Critique decodes once, with FFmpeg's own detectors (2026-12-26)

**Decided:** `critique.review` runs one FFmpeg pass with `blackdetect`, `freezedetect`, the `scene` score and `ebur128`, and parses the log. The edges of every black run also count as cuts.

**Why:** one decode keeps a review of a 4-minute film fast, and FFmpeg's detectors are well tested. The scene score alone missed a cut from black to a dark shot in testing, because the brightness barely changes; black runs are shots of their own, so their edges are cuts.

## D10. Freezes are judged against stills, not motion (2026-12-26)

**Decided:** a frozen picture is only reported past `max_freeze_s`, 8 s by default.

**Why:** personal films hold on photos for seconds at a time, and every hold is a "frozen" picture to FFmpeg. In the year-end film the longest intentional hold was under 8 s; anything longer is more likely a stalled render.

## D11. Critique issues have a severity: "look" or "problem" (2026-12-26)

**Decided:** every issue is "look" (may be intended, check by eye) or "problem" (wrong whatever the intent). Black mid-film is "look"; flash cuts, long freezes, loudness and peak are "problem". `Review.ok` means no problems.

**Why:** on the real year-end film (trial T1), all five reported issues were intentional dips to black. A critic that cries wolf gets ignored. A tool cannot know intent, so it names what deserves a look and keeps "problem" for what no intent excuses.

## D12. Every result answers two readers: `str()` for people, `to_dict()` for code (2026-12-26)

**Decided:** results inherit `niveuler.result.Result`. `str(r)` is a short plain verdict; `r.to_dict()` is everything, JSON-safe (no pandas, numpy or NaN), with `kind` and a `summary` line. A test walks every `Result` subclass and fails if one is missing either reader, its own `kind`, or a docstring. Saved manifests are the exception to `summary`: their `to_dict()` is the file format, so save and load round-trip exactly.

**Why:** people and AI agents should use the same calls (one API) and still each get the form they read best. Enforcing it with a test means new result types cannot forget one reader.

## D13. Plan, then apply; scanned folders are protected in code (2026-12-26)

**Decided:** anything that writes files builds a `Plan` (steps, outputs, estimated size and time). Nothing runs until `apply()`, which first refuses, writing nothing, if an output is inside a protected folder, would overwrite a file without `overwrite=True`, or needs more than 90 % of the free disk. Every folder `scan()` has read is protected, and the list is rebuilt from the catalog cache, so protection holds in a new session or for a different agent.

**Why:** people get to see what will happen before it does. Agents get a guardrail no prompt can talk them past. The disk check exists because the year-end film ran the Mac down to 697 MB free once, and a mix bug grew to 31 GB.

## D14. Contact sheets print a number and a short id on every thumbnail (2026-12-26)

**Decided:** `look()` labels each thumbnail with its position (`#7`) and the first six characters of its file id, and returns an `items` table mapping both to the full id and path. Saving goes through a plan (D13).

**Why:** a person looking at the picture and an agent reading the table need a shared name for the same file. "#7 is soft" and "id 508b99" then both resolve to one row, in chat, in comments and in later calls. Videos show the frame a third of the way in, which is past most fades.

## D15. Agent tools are built from instruction-style docstrings, take no code, and never raise (2026-12-26)

**Decided:** `niveuler.tools` registers six tools (`find`, `look`, `measure`, `drift`, `review`, `verify`). Each docstring is the instruction: one sentence on what it does, a "Use when:" line, and an "Args:" line per argument. `describe()` turns these into names, descriptions and JSON schemas; `call()` runs a tool with JSON arguments and returns mistakes as `{"kind": "error", "message", "hint"}` instead of raising. Tools take filters, not query or code strings (no `DataFrame.query`, which evaluates expressions). A test fails if a tool's docstring misses a part or explains different arguments than it takes.

**Why:** one text serves both readers, so the human docs and the agent descriptions cannot drift apart. Explained errors let an agent correct itself in the next call. Refusing code strings closes an injection path: a prompt-injected agent cannot run code through a filter. An MCP server can wrap `describe()` and `call()` directly when that layer is built.

## D16. Progress bars are optional and only for people watching (2026-12-26)

**Decided:** `scan`, `picture.measure_all` and `look` show tqdm progress bars when tqdm is installed (`niveuler[progress]`) and stderr is a terminal. `NIVEULER_PROGRESS=1` forces them on, `0` off. Timing uses only the standard library (`time`), so it needs nothing extra.

**Why:** the user asked for progress feedback on slow steps. Keeping tqdm optional keeps the core small, and switching bars off when no terminal is attached means agents and log files never fill with progress lines.

## D17. niveuler is the safety and memory layer, and the hub that ties tools together (2026-12-26)

**Decided:** niveuler does not race agent editors such as `video-use` or research systems such as CutClaw at automatic cutting. It is the layer they lack (a record of media and cuts by content, checks on looks and renders, originals and privacy protected in code) and the hub that connects the tools a personal film needs: FFmpeg, local Whisper, Blender, DaVinci Resolve, SFX and VFX libraries, and source plugins such as yt-dlp. Each tool is an adapter that is detected, not assumed; whatever writes goes through a plan.

**Why:** the landscape check (design doc, 26 Dec 2026) found agent-driven personal editing already exists and is popular, but none of it claims content-addressed memory, drift checks, intent-aware critique or code-level protection of originals. The user confirmed this niche and asked to add value on top: VFX, SFX, yt-dlp, Blender, Resolve, Whisper.

**Rules for adapters:** local first (a tool that sends media off the machine says so in its `network` field and is off until enabled); yt-dlp and any downloader is a source plugin, off by default, writing only to an `incoming/` folder, with the user responsible for what they download; Resolve external scripting needs the Studio edition according to the community MCP project, so the adapter must report what it can reach rather than fail late.

## D18. Transcription is local whisper.cpp, cached by content (2026-12-26)

**Decided:** `speech.transcribe` converts audio with FFmpeg into niveuler's cache, runs a local whisper.cpp model, and caches the result by file hash, model, language and word mode. It never calls a cloud service. The model defaults to the largest ggml file whisper.cpp has downloaded; `NIVEULER_WHISPER_MODEL` and `NIVEULER_WHISPER_CLI` override.

**Why:** transcripts are how agent editors read footage (`video-use` sends audio to ElevenLabs for this). Doing it locally is niveuler's privacy rule made concrete, and the cache means a 30 s clip costs about 18 s once and 0.03 s after that (trial T3). whisper.cpp runs on Apple silicon with no Python ML stack.

## D19. Integrations are detected and reported, never installed or assumed (2026-12-26)

**Decided:** `integrations.available()` reports FFmpeg, Whisper, Blender, DaVinci Resolve's scripting module and yt-dlp: found or missing, version, role, whether it uses the network, whether it is enabled, and a note on what is missing. Network tools (yt-dlp) are off until `NIVEULER_ENABLE` lists them.

**Why:** a person or agent should know what is possible before trying, and a missing tool should be explained up front rather than failing mid-render.

## D20. Audio arrays are (samples, channels) float32, with a memory cap checked before allocating (2026-12-26)

**Decided:** `audio.read` decodes through FFmpeg into float32 (samples, channels). Before decoding or creating a mix, the size is estimated and refused past `NIVEULER_MAX_AUDIO_BYTES` (2 GiB default) with `TooBig`. `as_stereo` turns mono into stereo and rejects any other shape instead of letting numpy broadcast, and `Mix.place` asserts its gain envelope is (n, 1). Loudness is measured with FFmpeg's ebur128 filter (EBU R128), not a home-made meter. WAV files are written through a plan.

**Why:** on the year-end film one extra `[:, None]` broadcast a mix to n by n by 2 and grew the process to 31 GB until it was killed, filling swap. Checking shapes and sizes in code makes that impossible. Using FFmpeg's meter keeps loudness numbers identical to what `critique` reports and to the broadcast standard.

## D21. Beats are timed at the hit, and cached analyses carry an algorithm version (2026-12-26)

**Decided:** analysis frames are centred on their time stamps, and each beat is then moved to the steepest rise of a 1 ms envelope within 50 ms. Drops are the beat with the biggest rise inside each run of loud jumps. The song cache key includes a `FORMAT` number that is bumped whenever the analysis changes.

**Why:** testing on a click track with known beats found three faults inherited from the film's analyser or made while porting it: beats came out about 70 ms early (frames timed from the start of their window), still 36 ms early after centring (onsets react as the hit enters the window), and drops reported one bar early (first qualifying beat, not the biggest rise). After the fixes the median beat error is 1 to 3 ms. A fourth fault: a re-check read the old analysis from the cache, because the key named the file but not the algorithm, so improved code silently returned old answers.

## D22. Sound effects are placed by their hit, and carry their licence (2026-12-26)

**Decided:** `sfx.register(folder)` reads a pack (and its LICENCES.txt or similar: `file  credit  licence` per line), measures each sound's attack (steepest rise) and peak (loudest 20 ms) once, cached by content, and protects the folder. `sfx.place(mix, lib, sound, at_s, align="attack"|"peak"|"start")` puts the hit, not the file start, at the given time. The licence travels into the mix's events; `sfx.credits` lists what a film used; sounds with no licence are named in every summary.

**Why:** an effect placed by its file start is late by however much lead-in the file has (the film's page turn hits 2.16 s in). Licences: the film's pack was chosen as CC0 and public domain by hand and written down in a text file; niveuler makes that record part of the mix, so a film can always say what it used.

## D24. Every still and video format, on every operating system (2026-12-26)

**Decided:** niveuler is open source and must behave the same on Linux, Windows and macOS, so it uses no tool that exists on only one of them (no `sips`, no Core Image). Stills open through one decoder (`_decode`): Pillow first, LibRaw for camera RAW (the optional `raw` extra, `rawpy`, MIT), then FFmpeg (HEIC, EXR and the rest). Recognised extensions now cover common stills, 30 RAW types, and broadcast, camera and web video; an unknown extension is asked of ffprobe during a scan, so anything FFmpeg reads is recognised. A file nothing can open raises `CannotDecode` naming every decoder tried and what to install. Blender is looked for in each system's usual places (macOS app, Windows Program Files, Linux /opt, Snap, Flatpak, Steam) after `$NIVEULER_BLENDER` and PATH.

**Why:** the user asked for every format of video and image, and for niveuler to be universal open source. A test on a real Panasonic RW2 file showed that macOS's RAW engine, FFmpeg and Pillow all fail on it while LibRaw develops it (4336x3258, 16-bit, 0.3 s), so LibRaw is the RAW route everywhere. Formats are proven by tests that make samples with the local FFmpeg (skipped, not failed, when a build cannot write one) plus small synthetic HEIC, AVIF and EXR files stored in the repo.

## D23. An effect is light added on top, never a repaint (2026-12-26)

**Decided:** every Blender effect renders as emitted light on pure black (Standard view transform) and is laid over the picture with a screen blend, which can only brighten. After each overlay, `plan.check` compares output with source: outside the effect's time the picture must be unchanged, inside it nothing may get darker.

**Why:** the year-end film's rule ("the leak is light on top, never a repaint") kept photos true to themselves. The check turns the rule into something measured on every render rather than trusted.

## D25. Effects are rendered headless from a recipe, in the source's shape, and judged by eye (2026-12-26)

**Decided:** `effects.render(effect, seconds, like=source, **params)` writes a JSON recipe and runs Blender with `-b --factory-startup`, watched for a stall (0.1.5: no total time limit unless `timeout=` is given, see the scenes entry); frames go to a temporary folder in the cache and are renamed into place only when complete. The cache key is the recipe, the effect script's bytes and the Blender version. `like=` gives the layer the source's shape and frame rate; an overlay refuses a layer of a different shape instead of stretching it. Three effects ship: leak, glint, rings.

**Why:** looking at frames, not numbers, found that the first versions looked like graphics: the leak clipped to a white band and, over real footage, hazed the whole frame; the glint was a hard sticker-like star; the rings were even cream circles. Defaults were lowered until nothing clipped, the leak got gaps and an edge fringe, the glint a bloom and a brief swell, the rings uneven noise. A 16:9 glint was stretched onto a 4:3 photo in the first trial, hence the shape rule.

## D26. Model endpoints: any provider, local first, media off the machine only by consent (2026-12-26)

**Decided:** `models.add(name, base_url, model=..., api="openai"|"anthropic", key_env=..., allow_media=...)` stores endpoints in niveuler's config folder (`config.root()`, per system). The "openai" shape covers OpenAI, Ollama, LM Studio, vLLM, llama.cpp, OpenRouter and most others; "anthropic" is the Messages API. Keys are read from the named environment variable and never written; passing a key where a variable name belongs is refused. An endpoint on this machine may receive anything; any other is refused pictures unless `allow_media=True`, and every `Answer` records whether media left the machine. Pictures are sent as 1024 px JPEGs, never the original. Answers are cached by file content, prompt and model. Without a named endpoint, a local one is preferred.

**Why:** the user asked niveuler to accept model endpoints and make itself more useful through other tools. Personal media is private by default (D17); consent has to be explicit per endpoint and visible per answer. Standard library HTTP keeps it dependency-free on every system.

## D27. MCP both ways, implemented on the standard library (2026-12-26)

**Decided:** `niveuler mcp` serves the agent tools over MCP stdio (protocol 2024-11-05 to 2025-06-18), all marked read-only, with contact sheets returned as images so an agent can see them. `mcp.add_connector` registers other MCP servers (stdio command or Streamable HTTP URL, JSON or event-stream answers, session ids) and `mcp.connect(name)` lists and calls their tools. A Canva preset uses Canva's documented AI Connector URL through the `mcp-remote` bridge, which runs Canva's sign-in in the browser and keeps the token, so niveuler never holds Canva credentials. Header secrets come from environment variables.

**Why:** the user asked for MCP support with connectors, Canva included. The official Python SDK moved to 2.x during this work and renamed its main APIs; the protocol itself is small, so implementing it directly avoids breaking on SDK changes and works with every client. Tests connect niveuler's client to its own server over stdio and to a stand-in HTTP server in both answer styles.

## D28. Every language and script, drawn by niveuler itself (2026-12-26)

**Decided:** `fonts` finds font files in each system's usual places (and `$NIVEULER_FONTS`), reads which characters each face has with fontTools (cached by path and date), and picks a face per script from a ranked list of good typefaces on macOS, Windows and Linux (Noto everywhere), avoiding code fonts. Chinese, Japanese and Korean, which share characters but draw them differently, are told apart by kana and hangul, or by the `language` given (Whisper reports one). `text.render` draws each stretch of a line in its script's face with HarfBuzz and FriBiDi shaping through Pillow's Raqm layout, right-to-left lines placed from the right, colour emoji at their bitmap size then scaled, wrapping at spaces or between characters for spaceless scripts. A script with no installed font raises `MissingFont` naming it and a free font to install. Titles are full-frame cards overlaid with alpha fades in one encode; subtitles are written as UTF-8 SRT or WebVTT and added as a language-tagged track without re-encoding.

**Why:** the user asked for fonts, languages and scripts. Their own material needs it: Marathi speech, Devanagari banners, a French caption. FFmpeg's text filters are missing from many builds (including this one), so text is drawn in Python, the same on every system. Looking at the first trial found the first fonts chosen were wrong (a Korean face for English and Japanese, a code font for French, Urdu calligraphy for Arabic) and the first lower-third illegible over a white shirt; hence ranked typefaces per script, sizing by the frame's short side, a stronger shadow and a feathered dark band behind lower thirds by default.

## D29. seaborn's recipe: a house style, examples anyone can run, one-line calls (2026-12-26)

**Decided:** every default that is a matter of taste (title colour, weight, position, shadow, band, fade, title length, subtitle line length, mix loudness and ceiling, master container) lives in one `Theme`, changed with `nl.set_theme(...)` or for a block with `with nl.theme(...)`; explicit arguments always win. Finished mixes now default to the theme's -14 LUFS (pass `target_lufs=None` to leave the level). `nl.example(...)` makes example media on the machine (FFmpeg pictures, numpy sound), versioned in the cache, so docs and tests run without anyone's footage. `nl.title`, `nl.subtitle` and `nl.light` do the common jobs in one call and return plans built from the lower modules.

**Why:** the user asked to take what made seaborn great and what other tools do best into every phase (survey in docs/project/LANDSCAPE.md). seaborn's lasting ideas are a tidy table in, good defaults, style set once, high-level calls over a reachable lower layer, and built-in data. niveuler had the table and the results already; it lacked the other three. The example song immediately paid for itself: it showed that a kick with no attack confuses the beat tracker, which is how many real lo-fi kicks sound; the example was fixed and its known 120 BPM and 8 s drop became a test.

## D30. The timeline: an edit as data, cut on the beat, one encode (2026-12-26)

**Decided:** `nl.Timeline` holds shots (a stretch of a clip, or a still), an optional song and titles, with a frame size and rate (`like=` a clip). `snap("beat" | "bar" | "phrase")` moves every cut, and the end, to the song's nearest grid point, never making a shot shorter than `theme.shortest_shot` or longer than its clip allows. It saves and loads as JSON, so an edit can be read, diffed and changed by people, scripts or agents. `plan(output)` fits each shot to the frame (`theme.fit`: contain with black bars by default, or cover), lays the titles with alpha fades, mixes the clips' own sound under the song with `sound.Mix` at the theme loudness, and encodes once (ProRes .mov master, .mp4 or lossless .mkv). Anything the render had to compromise on is kept as `notes` on the timeline, and so is any shot that shows the same picture as an earlier one (the same file over overlapping time, or two files alike at mid-shot, such as an original and its copy).

Mixes gained a transparent peak limiter (20 ms look-ahead and release, a centred max-then-average gain curve that always covers the peak's need), allowed at most `theme.max_limit_db` (6 dB); beyond that the whole mix is held lower and the note says by how much.

**Why:** the user wants "a super edit lib … something we wish we had", and asked to take the best of other tools into each phase (docs/project/LANDSCAPE.md): Remotion's edit-as-reviewable-data, CapCut's beat cuts without the template look, MoviePy's composition without its re-encoding. The first render of the example cut measured -23.8 LUFS instead of -14: the clicky example song's peaks held the whole mix 10 dB down and the timeline dropped the note that said so. Hence the limiter, the cap (a mix squashed flat is worse than a quieter one), and notes kept on the timeline. The trial on the user's media then cut the same footage twice (the folder holds .MTS originals and .mov copies), hence the repeat check. Known gap: the ceiling is on sample peaks; on click-heavy material the true peak can still sit up to about 1 dB higher (measured +0.2 dBTP on the example). Oversampled peak detection is on the roadmap.

## D31. The table drives the calls; the cut opens in other editors; true peaks (2026-12-26)

**Decided:** a pandas accessor `lib.nl` on any scanned table or slice of one: `.photos`, `.videos`, `.sounds`, `.paths()`, `.look()`, and `.timeline(song=..., seconds=..., snap="beat")`, which builds a cut from the rows in table order. `Timeline.to_otio(path)` writes OpenTimelineIO JSON (V1 shots, V2 title cards as transparent PNGs over gaps, A1 the song, the niveuler timeline in metadata), with cuts on whole frames; niveuler writes it itself, and the official `opentimelineio` package (Apache-2.0, a dev dependency only) checks it in the tests. The mix limiter now judges true peaks (4x oversampled, 16-tap Hann-windowed sinc), so a mix that meets the ceiling does not clip after lossy encoding.

**Why:** seaborn's `data=` is what made it feel natural: filter the table, then call. An edit niveuler cannot hand to a real editor is a dead end; Resolve, which the user already uses, imports OTIO, so the cut can be finished there by hand. The sample-peak limiter left the example at +0.2 dBTP (D30's known gap); with 8 taps it reached -0.7, with 16 taps exactly -1.0 by FFmpeg's own meter at the same speed (a full 5:40 song limits in 3.2 s).

## D32. Subtitles burned into the picture, in any script (2026-12-26)

**Decided:** `text.burn_plan(video, subtitles, output)` draws each cue as a shaped, outlined text image (every script and emoji, as titles are) low in the frame and overlays it for its time only, encoded once; `subtitles` may be a transcript, a table or an .srt/.vtt file (`text.read_subtitles`). `nl.subtitle(..., burn=True)` does it from speech in one call. Line breaks a person chose in a subtitle are kept; only unbroken long lines are split.

**Why:** Instagram and most phone players ignore subtitle tracks, and the user's films go to Instagram; this FFmpeg build has no subtitles filter, and many others lack libass, so cues are drawn in Python like titles. On the film's Marathi clip: 2 cues burned into 32 s of 720p50 in 22 s, including the local transcription (text not reproduced).

## D33. Dissolves where an editor would use them, centred on the cut (2026-12-26)

**Decided:** `Timeline.dissolve(cuts, on=..., seconds=0.6)` turns chosen cuts into cross-dissolves centred on the cut: the outgoing shot runs half the dissolve past the cut and the incoming one starts half before it (holding a frame if a clip has no more), so cut points stay on the beat and the film keeps its length. `on="phrase"` (or `"drop"`, `"bar"`) picks the cuts within 0.15 s of the song's phrase changes; every other cut stays hard. A dissolve is never longer than 40% of either shot. They are saved with the timeline, exported to OTIO as SMPTE dissolve transitions, and offered as `niveuler cut --dissolve phrase`. Every stream in the render graph is set to the frame rate's own timebase, because FFmpeg's `xfade` refuses inputs that come out of `concat` on its microsecond clock.

**Why:** the user asked for the best of each phase; a cut that is all dissolves looks like a slideshow and one with none can feel abrupt at a change in the music. The convention in film editing is hard cuts on the beat and soft transitions at changes of section, so niveuler makes the song decide. Measured: the mid-dissolve frame is within 5 of an even blend of its neighbours (31 from each), the hard cut's frame equals the next shot, and the length is unchanged.

## D34. The cut is judged before and after it is made (2026-12-26)

**Decided:** `Timeline.review()` reports, without rendering, what an editor would point out: flash shots (under `critique.Rules.min_shot_s`, a problem), jump cuts (the same clip twice in a row within 3 s, or the same still), repeated pictures, and shots that would fill under 60% of the frame with `fit="contain"` (all "look": possibly intended). It returns the same `critique.Review` a rendered film gets. After a render, `plan.check` holds `critique.review` of the finished file, and its problems join the timeline's notes. Lossy outputs (.mp4/.m4v) mix to a ceiling 1 dB lower than the theme's.

**Why:** "measure, then judge by eye" is how the year-end film was made; niveuler should hold its own output to the same review it gives any film. The first after-render check found a real fault: an .mp4 whose mix left at -1.0 dBTP measured -0.7 dBTP after AAC encoding, because lossy encoders overshoot peaks (streaming guidelines ask for -2 dBTP before lossy encoding for this reason). With the lower ceiling, a real song stretch delivered at -14.1 LUFS and -3.0 dBTP with no problems.

## D35. The song gives way to a voice (2026-12-26)

**Decided:** `Timeline.add(clip, voice=True)` marks a shot whose own sound is the point. It plays at full level (other clips' sound sits at `theme.clip_sound_db` under the song), and the song dips by `theme.duck_db` (-12 dB) under it, starting `theme.duck_ramp` (0.35 s) before the shot and coming back over the same time after; voices closer than two ramps apart share one dip. Marking is explicit for now; a clip with no sound cannot carry a voice.

**Why:** the user's films mix songs with people talking (the Marathi clip); a song at full level over speech is the commonest fault in personal edits, and riding the fader by hand on every cut is the chore people wish a tool did. Easing down before the line starts is how sound editors do it, so the first word is not stepped on. Measured on a silent voice shot: the song drops by 10 to 14 dB during it and returns within 2 dB of its level after.

`voice="auto"` decides from the clip's local transcript with word timings (cached after the first run): a voice if at least 0.5 s of words fall in the shot. Word timings, not segments, because segments run across pauses; and words longer than 1.5 s are ignored, because on the film's Marathi clip Whisper stretched one word from 2.0 s to 30.0 s across music and crowd noise, which marked every stretch of the clip as speech. With the guard, only the opening stretch, where the words are, counts as voice.

## D36. Agents propose cuts; people apply them (2026-12-26)

**Decided:** a ninth agent tool, `propose_cut(folder, ids, song, song_start, seconds, snap, dissolve, titles)`, builds a Timeline from the given shots in order, snaps it to the song, softens chosen cuts, adds titles, and returns the timeline as JSON with a readable summary and `Timeline.review()`. It writes nothing (served over MCP with `readOnlyHint`); a person renders it with `nl.Timeline.load(json).plan(path).apply()` or opens it in Resolve via `to_otio`.

**Why:** the user wants niveuler useful to AI agents as well as people. Plan-then-apply is the safety rule (D6); for agents the natural form of it is propose-then-apply, with the editor's review attached so the agent and the person see the same objections before anything is rendered.

## D37. Copies are found, and the original is kept (2026-12-26)

**Decided:** `lib.nl.copies()` groups files that are the same picture: photos by a 32x18 grey thumbnail within 0.006; clips of the same length (within 0.25 s) by the middle frame or, when both have sound, by a loudness envelope (every 0.1 s) correlating above 0.98. Each group is ordered best first by information (pixels, then frame rate, then camera RAW, then file size). `lib.nl.unique()` keeps the best of each group, and `lib.nl.timeline(...)` (so `niveuler cut`) uses it unless `unique=False`. Fingerprints are cached by file id.

**Why:** the timeline trial cut an original and its conversion twice, because the film's folder holds `.MTS` originals and `.mov` conversions side by side. The first version, with a looser threshold (0.035) and "largest file wins", grouped burst shots, two blog pages and two different camera frames as copies, and would have kept the 146 MB 25 fps conversion over the 20 MB 50 fps original. Measured on the film's 184 files: true copies differ by at most 0.001 and look-alikes by 0.016 or more, hence 0.006; a fast pan made one pair's frames differ by up to 0.13 at 25 versus 50 fps, hence the sound envelope. The final pass finds exactly the 3 photo copies and 5 `.MTS`/`.mov` pairs, originals first, in 7.6 s (0.3 s from the cache).

## D38. Presets for where the film is going (2026-12-26)

**Decided:** `nl.set_theme("instagram" | "youtube" | "broadcast" | "master", **changes)` (and `with nl.theme("...")`) start from the defaults, apply what that destination needs, then any changes. Instagram: 1080x1920, 30 fps, pictures cropped to fill, .mp4, -14 LUFS. YouTube: 1920x1080 .mp4, -14 LUFS. Broadcast: ProRes .mov at EBU R128's -23 LUFS. Master: ProRes with the level left alone. The theme now holds the default frame and rate a timeline uses; `niveuler cut --for instagram` applies a preset.

**Why:** seaborn's `set_context("paper" | "talk" | "poster")` scales one look to its venue; a film has venues too, and the user posts to Instagram, where an upright crop and a phone-sized title matter more than anything else. On the example folder the Instagram preset gave a 1080x1920, 30 fps cut with every picture filling the frame and the Marathi title centred and readable; nothing else had to be set. Also found: inside the package, `from . import theme` returns the `nl.theme` function, not the module; code imports from `.theme` directly.

## D39. A rendered cut is judged knowing its own cuts (2026-12-26)

**Decided:** `Timeline.check(path)` runs `critique.review` on the rendered file and replaces the detector's cut list with the cuts niveuler made. A "flash" counts as a problem only when both its ends are real cuts (or the start or end), allowing each cut its own dissolve width; any other short "shot" the scene detector finds is fast movement inside a shot and is reported as "motion" to look at. `plan.check` after a timeline render uses it.

**Why:** the first automatic Instagram cut of the film's media reported five flash problems that were not there: two handheld running selfies moved so fast that FFmpeg's scene score read the motion as cuts. A review that cries wolf gets ignored. The first fix still miscounted one (a global tolerance of a dissolve's width at every cut); with per-cut tolerance, the cut reads "no problems, 5 items to look at", which is what a person sees when watching it.

## D40. Titles stay on their shot (2026-12-26)

**Decided:** `Timeline.title(words, shot=n)` pins a title to shot n: it comes in a little after the shot starts and goes before it ends (10% of the shot, at most 0.25 s each side), and follows the shot when snapping or edits move the cuts; the pin is saved with the timeline. `Timeline.review()` flags any title that runs across a cut ("look"), naming the cut and the fix.

**Why:** watching the first automatic Instagram cut (T9) as a critic: its title started on a sunlit hilltop photo and carried on over an indoor card game. A title running across a cut reads as a mistake unless it is meant, and times in seconds go stale as soon as cuts are snapped to the beat; pinning to a shot keeps the intent. Two other findings from that viewing are left for later, recorded in the roadmap: uniform shot lengths (about 1.67 s each) feel mechanical, and date order grouped all the stills first and all the selfie clips last.

## D41. Pacing that follows the song, and stills mixed with clips (2026-12-26)

**Decided:** `Timeline.pace(base)` sets each shot's length from the song's loudness where it falls: longer where the song is quieter than its middle, shorter where louder, between base/1.8 and base*1.8 (exponential in the loudness relative to the song's interquartile range), never past a clip's end; snapping comes after. `lib.nl.timeline(order="mix")` spreads stills and clips evenly through the cut (each kind keeps its table order); `pace=True` paces before snapping. The cut command has `--pace` and `--mix`.

**Why:** the two findings left over from watching T9's cut: uniform ~1.67 s shots felt mechanical, and date order bunched every still at the start and every selfie clip at the end. Editors let the music set the rhythm, holding through quiet passages and cutting faster in loud ones. On the example song (quiet first half, loud second) paced shots run longer than base in the quiet half and shorter in the loud one; on T9's material, mixed order alternates clip and still, and the paced lengths vary from 1.62 to 2.28 s because that stretch of a pop song is even in loudness.

## D42. A new day is a new scene (2026-12-26)

**Decided:** `lib.nl.timeline(..., day_breaks=True)` (and `niveuler cut --day-breaks`) turns the cuts where the date taken changes into dissolves; cuts within one day stay hard.

**Why:** grouping by place and day was left open after T9; the date is already in the media table, and a soft change between days is the editor's convention for a change of scene. On six dated photos from the film's media spanning five days, the four day changes dissolved and the one same-day cut stayed hard.

## D43. One colour space: sRGB / Rec.709 in, tagged out (2026-12-26)

**Decided:** niveuler works in sRGB for stills and Rec.709 for video (same primaries and white point). On the way in, a still's ICC profile (Display P3, Adobe RGB) is converted to sRGB with LittleCMS through Pillow, and stills FFmpeg would read without their profile get an sRGB copy in the cache; every video frame goes through FFmpeg's `scale` with Rec.709 output primaries, transfer and matrix, which also brings HLG and PQ (HDR) clips to SDR; untagged pictures pass unchanged. On the way out every video is tagged BT.709. The media table records each clip's colour (`HDR (HLG)`, `wide gamut (bt2020)`, `Rec.709`, `untagged`), and a review flags HDR or wide-gamut films, which look wrong on ordinary screens. Titles, scrims and lower thirds blend in gamma (sRGB) space, as Photoshop, browsers and editors do, so their look matches what designers expect; the Blender light effects already blend in linear light.

**Why:** the critique (C1 to C5) found no colour management: P3 iPhone photos read as sRGB, HDR clips washed out next to photos, renders untagged so players guessed. This FFmpeg build lacks `zscale`, but FFmpeg 9's `scale` converts HLG to Rec.709 (tested); untagged input is left byte-identical (tested).

## D44. Shot scores, best moments, and pacing that hears busyness (2026-12-26)

**Decided:** `nl.scoring` judges each half second of a clip (and each still) on sharpness (Laplacian variance), exposure (median near mid-grey, few clipped pixels) and steadiness (little change from the last frame): score = 0.45 sharp + 0.30 exposure + 0.25 steady. `best_moment(path, seconds)` finds the best stretch, clear of the first and last 0.3 s. `lib.nl.scores()`, `timeline(pick=N, best=True)`, `Timeline.best_moments()` and `niveuler cut --pick --best` use them. Song maps gain a `busy` curve (onset strength per half second), and `pace()` mixes it equally with loudness. Faces and smiles are not judged: that needs a face model niveuler does not ship.

**Why:** critique Q3 and Q4. Every clip started at 1.0 s, often on a blurred or blown-out frame; on eight of the film's clips the best 2 s started anywhere from 0.3 s to 44.3 s, and on one the chosen moment was a sharp finish arch where the worst half-second was a blur under a white sky (checked on frames). Loudness alone barely varies in steady songs; busyness separates a strummed verse from a drum-heavy chorus at the same level.

## D45. Long cuts render in lossless pieces; stills enter at frame size (2026-12-26)

**Decided:** stills are colour-corrected and shrunk to just cover (or fit) the frame before rendering, cached, never enlarged there. Up to 24 shots render in one FFmpeg graph; longer cuts render in pieces of 12 shots, split only at hard cuts (never inside a dissolve), each written as lossless FFV1, then joined in one final pass that adds titles and sound and encodes once. `Timeline.load` also accepts the JSON text itself.

**Why:** critique Q5, measured in T11: 40 shots peaked at 4.6 GB; shrinking stills brought it to 3.6 GB, pieces to 1.7 GB, at about 60% more render time, so pieces are used only where memory, not speed, is the limit. Lossless pieces keep the "encode once" rule (D30).

## D46. What the first CI run found (2026-12-26)

The first run on Linux, macOS and Windows failed 5 of 6 test jobs and the audit, for four reasons, each fixed or recorded:

- **Text shaping.** Pillow on the macOS and Windows runners could not find FriBiDi, so Raqm was off and Devanagari was drawn letter by letter, unjoined (the ink reached 23 px lower than when shaped). A machine like that would make wrong titles without a word. Now `CAN_SHAPE` is checked before drawing: text in a script that needs shaping (Indic, Arabic, Hebrew, Thai and similar) raises `NeedsShaping` with how to install FriBiDi, and `niveuler doctor` shows a "shaping" line. Latin, CJK and emoji still draw. CI installs FriBiDi on Linux and macOS; Windows has no package for it, so those tests skip there. `NIVEULER_NO_SHAPING=1` simulates such a machine (the whole suite passes that way too).
- **Cut detection.** One Linux run (Python 3.13) found 3 shots instead of 5. Picture checks and loudness ran in one FFmpeg process, whose filter threads can interleave their log lines; a cut line broken by a loudness line is lost. They now run as two processes, so every line is whole. Sound decodes fast; the review takes about 10% longer.
- **Windows paths.** A test compared shot paths by splitting on "/". It now uses `Path.name`.
- **Pillow CVE-2026-137940.** pip-audit reports it in Pillow 13.0.0 with no fixed release. The audit ignores that one id, by name and with this entry, until a fix ships; any other finding still fails the build. niveuler's own exposure is limited by the 400 MP limit and local-only decoding, but that is not a fix.

Found while checking: `#fff`-style short colours crashed text rendering; `#rgb`, `#rgba`, `#rrggbb` and `#rrggbbaa` all work now, and anything else is refused with a clear message.

CI minutes: a private repository's free allowance counts macOS at 10x and Windows at 2x. Linux runs Python 3.10 and 3.13; macOS and Windows run 3.13 only.

## D47. The rest of the critique: faces, capped tool text, types, pinned CI, gallery, a public snapshot (2026-12-26)

- **Faces in scoring (Q3).** Opt-in `faces=True` (in `nl.scoring`, `lib.nl.scores`, `lib.nl.timeline`, `Timeline.best_moments`, `cut --faces`) adds the biggest face's share of the frame (3% or more counts fully), and score becomes 0.8 x the old score + 0.2 x faces. The detector is OpenCV's YuNet (OpenCV is Apache-2.0, the model MIT, 230 KB). OpenCV 5 no longer ships Haar cascades, so a model file is needed; niveuler never downloads it, checks its SHA-256 before loading it, and says exactly what is missing (`niveuler doctor` has a "faces" line). Default off, so nothing changes for anyone who does not ask. Checked locally on 24 random personal photos (not committed): faces found in 15; the two highest were clear close faces and two zeros had none visible (a person from behind, a scooter). Smiles, closed eyes and identity are not judged.
- **Untrusted text capped (S5).** Every tool result is cut to 2,000 characters per string, 500 items per list and 200,000 characters overall (an error that says to ask for less), with a `cut` note when anything was shortened. Control characters and the bidirectional overrides that can disguise file names (`evil\u202egnp.exe`) are removed.
- **Type checking (Q1).** mypy on all 37 modules with no errors; it runs in CI. With pandas' own stubs it reported 746 errors, 650 of them cells typed as "one of twenty types", so pandas is treated loosely. It found one real bug: a connector that sent no reply crashed with a TypeError instead of a ConnectorError (fixed, tested). Pillow's constants moved to `Image.Resampling`.
- **Pinned CI (S6).** `constraints/ci.txt`, resolved by uv for Python 3.10 to 3.13, is what CI installs; users still get the ranges in pyproject. The build needs setuptools 84.1 or later (older ones carry six known vulnerabilities). Pillow's CVE-2026-137940 is in `ImageMath` integer division, which niveuler never calls; a test keeps it that way.
- **Gallery (Q8).** `scripts/gallery.py` draws the docs gallery from `nl.example` only: a contact sheet, titles in four scripts, a score chart and a review.
- **A public history (P1 prep).** Old commits name the author's material in 15 commits. `scripts/public_snapshot.sh` makes a separate copy with one fresh commit, after checking it against a list of personal words kept outside the repository; the private repository and its history stay as they are. Run it when the repository goes public.

## D48. Licence: MPL-2.0 (2026-12-26)

**Decided by the author.** niveuler is under the Mozilla Public License 2.0.

- `LICENSE` is Mozilla's text (mozilla.org/media/MPL/2.0/index.txt), identical word for word to SPDX's copy.
- Every Python and shell file starts with `SPDX-License-Identifier: MPL-2.0` and the Exhibit A notice; a test fails on any file without it.
- `NOTICE` names the copyright holder (the niveuler contributors), says the name "niveuler" is not licensed, states that the repository bundles no third-party code, fonts, models or media, and lists the licences of the libraries niveuler uses and the programs it runs. Those were read from installed metadata, PyPI, npm and GitHub on the day, not from memory.
- `pyproject.toml` declares `license = "MPL-2.0"` and `license-files`; a built wheel carries `License-Expression: MPL-2.0` and both files.
- Not marked "Incompatible With Secondary Licenses", so GPL projects can use niveuler.

**Why:** the author wanted improvements to niveuler itself to stay open, without limiting what people build on it. MPL's copyleft is per file. Changed niveuler files must stay MPL when shared, while code around them can be under any licence, closed included. Every dependency is permissive (BSD, MIT, ISC, Apache-2.0), so all are compatible. FFmpeg and Blender (GPL) are run as separate programs, never linked or bundled, so their licences do not reach niveuler's. The alternative considered was Apache-2.0, for the widest corporate adoption. Every similar media library checked (MoviePy, PyAV, PySceneDetect, librosa, VidGear, imageio) is permissive. MPL-2.0 is already familiar in Python through certifi, tqdm and pathspec.

## D49. Second review: 16 findings fixed (2026-12-26)

A reviewer subagent read the code, ran attacks against it and reported 16 findings, each with a script that reproduced it. Every fix below began with a test that failed on the old code. Afterwards the reviewer's scripts were run again; each one is now refused or handled.

**Agents and the MCP server**
1. Malformed JSON-RPC (a list for params, a bool id, an empty batch, deep nesting) crashed or hung the server. It now answers -32600, -32602 or -32603 and keeps serving. The stdio client skips lines that are too long or not objects, and HTTP replies are capped at 32 MB.
2. The default agent folders included the folder the server was started in, plus Desktop and Downloads. Started from `/`, that meant the whole disk. Defaults are now Movies, Videos, Pictures and Music. A filesystem root is never an agent folder. `~/Library` and hidden folders are matched without regard to letter case (macOS and Windows file names ignore case).
3. Tool arguments are checked against the schema: types, finite numbers, `limit` of 1 or more, dates as YYYY-MM-DD, ids of at least 6 characters, `[words, seconds]` title pairs, shot lengths up to 600 s, and a song that must be audio. Errors are cleaned and capped like results and carry the same data note. `find` is marked as writing (it updates the catalog cache).
4. `verify` hashed whatever paths a manifest listed, including files outside the agent folders, which revealed whether they existed and matched. It also hashed `/dev/zero` forever. It now refuses paths outside the folders, refuses anything that is not a regular file, and compares the size before hashing.
5. Connector programs inherited the whole environment, API keys included. They now get an allow-list (PATH, HOME, locale, temp, proxy settings, NIVEULER_*) plus their own declared variables.

**Files**
6. Pillow only refuses an image over twice `MAX_IMAGE_PIXELS` (between 1x and 2x it just warns), so the real limit was 800 MP, not the 400 MP stated. Pillow's setting is now half of `NIVEULER_MAX_PIXELS`, which makes every `Image.open` refuse at exactly 400 MP.
7. `Timeline.save`, `to_otio` and `Manifest.save` wrote anywhere, even over an original in a protected folder, and `cut --dry-run --otio` wrote an .otio file. They now go through `plan.check_write`, which applies the plan's rules: nothing inside a protected folder, and no replacing an existing file unless it is the same kind of niveuler file or `overwrite=True` is passed. `--dry-run` writes nothing.
8. A file with a photo extension that was not a picture made FFmpeg loop on it for the full hour. `add()` now checks that a still really decodes. The render time limit follows the cut's length: 5 minutes plus 30 seconds per second of film.
9. A `%` in a still's name (`a%d.jpg`) made FFmpeg read a different file (`a1.jpg`), or write `frame1.jpg` instead of `frame%d.jpg`. For the formats FFmpeg reads as numbered sequences (taken from `ffmpeg -h muxer=image2`), inputs now get `-pattern_type none` and outputs `-update 1`, unless the caller names a pattern type itself (effect layers are real sequences). `describe` names its temporary frame by a hash.
10. ffprobe left an input named like an option (`-show_data.mp4`) without its `file:` prefix. Every input now gets one.

**Timelines**
11. `Timeline` accepted negative, zero, NaN, infinite or huge lengths, 0 fps and 100000-pixel frames, any of which could crash a render or allocate tens of GB. Values are now checked in the constructor, `add`, `song` and `title`, and again on `load`: frames 16 to 8192 px, 1 to 240 fps, shots and titles over 0 and up to 3600 s, and only known fields. Title options are limited to an allow-list, so `like` cannot be used and `font` cannot be a path. `Timeline.load(..., from_agent=True)` also requires every source to be inside the agent folders, and `propose_cut` says to load its answers that way.

**Sound**
12. Silence and hiss came back as 120 BPM with a full beat grid. A pulse test now requires the onset curve's autocorrelation at the chosen period to be at least 0.2 of its energy. Measured: the click track 0.73, the example song 0.74, silence 0, hiss 0.03, random hits 0.06. Without a pulse there are no beats. The summary says so, instead of the old "phrase changes at none found s". `snap` keeps the cuts where they were and adds a note.
13. The note on a held mix predicted the loudness before the limiter, which takes loudness away with the peaks. Loudness is now measured after the limiter, and when the result falls short by more than 0.5 LU the note gives the real level and the real gap (QA 3.1).
14. Frame rates went to FFmpeg as rounded decimals (`23.976`). They are now exact fractions, such as `24000/1001`.

**Smaller**
15. Changes to `protected.json` read and rewrote the file without a lock, through one shared `.part` name. Two processes could lose each other's change or collide on that temporary file. Config writes now use a unique temporary file and a rename, under a lock file; a lock older than 30 s is treated as left behind by a crash. Renders write to a unique temporary name.
16. The `models` docs said `allow_media` also stopped transcripts from being sent. It covers pictures and video frames only. The prompt is the caller's own text, and niveuler never puts a transcript into a prompt by itself. The docs now say this.

**Why:** an earlier critique had marked S4, S5 and S7 fixed. This review showed each was only partly fixed (S4: the default folders and case-blind matching; S5: error results; S7: the 2x rule). The status table in CRITIQUE.md now records them as fixed a second time, citing this entry. Five new rules were added to QA section 2.

## D50. QA round 2: 17 findings fixed (2026-12-26)

The second of three QA rounds before going public. A fresh reviewer subagent checked the library as a release gate: packaging, privacy and git history, modules round 1 barely touched, ways around D49's fixes, cross-platform behaviour, the docs and the tests. Every fix began with a failing test, collected in `tests/test_review2.py`. Afterwards the reviewer's scripts were run again; each one is now refused or gives the right answer.

**High**
1. Protected folders could be bypassed by spelling. On macOS and Windows, `TRIP` and `Trip` are the same folder, as are an accent written two ways (NFC and NFD), but `cache.inside` compared strings exactly. It now compares by identity: any existing ancestor with the same device and inode counts, and paths not created yet are compared by Unicode-normalised spelling, ignoring case on macOS and Windows.
2. The private repository's git history holds personal terms that later commits removed; the current files are clean. So the repository must not simply be switched to public. The public copy comes from `scripts/public_snapshot.sh` (one fresh commit). That script had three holes, now closed: a word list with Windows line endings matched nothing, binary files were skipped, and file names were never checked.

**Medium**
3. A `%` in a folder name (`trip%d/c.jpg`) still made FFmpeg use a different file, because D49 checked only the file name. The whole path is now checked, for ffprobe too.
4. Text files were read and written in the system's encoding, so non-Latin transcripts failed on Windows (cp1252). Every `read_text` and `write_text` now names UTF-8; a test reads the source code and fails on any that does not. CI on Windows no longer sets `PYTHONUTF8`, so its own encoding is exercised.
5. Title option names were checked but not their values. A `size` of 2500 built an 808 MB image, and memory grows with its square. Now: size from 8 px to the frame's short side; margin 0 to 0.45; shadow and scrim 0 to 1; position one of center, lower-third or top; colours that parse; bold true or false. A timeline holds at most 2000 shots and 2000 titles, and a title at most 500 characters.
6. The D49 pulse gate dropped beats in music whose tempo wanders (rubato, a live band drifting 8 to 10%). The pulse is now also judged in 8 s windows, with its own threshold of 0.25 (T13), and each window's tempo is folded by octaves towards the song's (or towards 115 BPM when the song has no steady tempo). Silence, hiss and random hits still get no beats. When the local tempo varies by more than 15%, the song map says so (`tempo_range`). Beats still follow one tempo, which the note says.
7. Burned subtitles gave FFmpeg one input per cue. At about 170 cues (a 10-minute talk) that passes Windows' 32,767-character command limit, and memory grew with every cue. The cards now play as a single stream through FFmpeg's concat demuxer, each for its exact length; overlapping cues are cut at the next cue's start.

**Lower**
8. `read_subtitles` now accepts WebVTT's short mm:ss.mmm times, strips voice and style tags, unescapes HTML entities, and falls back to cp1252 (recorded in `attrs["encoding"]`).
9. The tool schema now describes `titles` as [words, seconds] pairs, `ids` as strings of 6 or more characters (at least one), `snap` and `dissolve` as fixed choices, and `language` by a pattern.
10. Empty `ids` no longer means the whole folder; unknown `snap` or `dissolve` values and odd `language` values are refused. `speech.transcribe` checks `language` itself, since it names a cache file.
11. OTIO export puts overlapping titles on extra video tracks, so each keeps its time.
12. `lib.nl.copies()` no longer crashes on a missing width or height (`pd.NA`).
13. `write_subtitles` follows the write rules: never among originals, and an existing file only with `overwrite=True`. A hand-edited .srt cannot be told from niveuler's own, so none is replaced unasked.
14. Packaging: `[project.urls]`, classifiers, authors ("The niveuler contributors", no personal name) and keywords; `py.typed`; absolute README links, so they work on PyPI; and a `MANIFEST.in`, so the source distribution carries the whole test suite, with its private-cache fixture.
15. README claims now match the code. Nothing leaves the machine *unless you ask* (a cloud model with `allow_media=True`, the Canva connector). The agent tools also write the protected-folder list. Protection holds however a name is spelled.
16. The last shared `.part` names (catalog, embeddings, font index, song maps, transcripts, titles, subtitles, effects, examples) now use `config.write_text_atomic` or `config.temp_beside`. `niveuler cut --otio` writes the .otio only after the render succeeds.
17. Two tests that could not fail now check real outcomes, and the config lock's stale and timeout branches are tested.

**Why:** the user set the release gate: three clean QA rounds, house-cleaning and documentation after the second, and going public only after the third.

## D51. Documentation for going public (2026-12-26)

**Decided by the author:** after QA round 2, clean the house and sort the documentation, with Mermaid diagrams where they help.

- README rewritten as the front page on GitHub and PyPI: what niveuler is, installing it on each system (FFmpeg, FriBiDi), a first look, making a cut, how it works (one Mermaid diagram), agents, models, its promises, and a table of every page. Links are absolute, so they work on PyPI. PyPI shows Mermaid as text, so the overview picture stays at the top.
- `docs/project/HOW_IT_WORKS.md`: a one-minute explanation, then the parts, a render step by step, the write rules, the agent boundary, models and the network, and how a song becomes a grid. Each has a diagram, and each claim cites its decision. Every diagram was rendered and checked: the first drawing of the parts was too dense to read and was redrawn as layers.
- The MkDocs site draws Mermaid with mermaid.js (major version 11, from jsDelivr) through `docs/js/mermaid-init.mjs`, with no new Python dependency. Without the script the diagrams stay readable as text.
- CHANGELOG: one section per kind under Unreleased (it had two Added and two Fixed). Build leftovers removed (`build/`, `site/`, `egg-info`, all ignored by git).

## D52. QA round 3 of 3: 12 findings fixed (2026-12-26)

**Decided by the author:** three QA rounds by a separate reviewer before going public; fix every finding.

The reviewer found nothing that blocks publishing: the snapshot (94 files, one commit, no private terms, no paths, no picture metadata), the packages, the links and the README's claims all checked out. Each finding below got a failing test first (`tests/test_review3.py`), and the reviewer's own scripts were re-run after the fixes.

1. **A title could pass every check and still need 10 GB.** Size was limited to the frame's short side, but a long title at that size wraps to hundreds of lines and is drawn whole before fitting. `text.check_fits` now measures the wrapped lines (glyph widths only, nothing large allocated) and refuses a title taller than the frame, in `card`, `Timeline.title` and `Timeline.load`.
2. **The MCP stdio client could freeze and leak servers.** Its stderr pipe was never read, so a server that logs (as `mcp-remote` does) froze at about 64 KB. A failed `initialize` left the server running, and each call started its own reader, so stale readers competed for answers. Now one reader per session feeds a queue, stderr is drained into the last 50 lines (shown in errors), and a failed start stops the server.
3. **Planning a burn left a folder in the cache.** The cue list is now written when the plan runs, inside a temporary folder removed afterwards.
4. **Child-process output was decoded in the system encoding.** On Windows a file name such as one with Ý or ॐ could raise in ffprobe's JSON. `_ff.run` reads text as UTF-8 by default, and every other text-mode child names it; a source check keeps it so.
5. **`font` was checked as a name but used as a path.** A name now means an installed family ("Noto Sans", "Helvetica"), looked up in the font index; `~`, drive letters, paths and font file names are refused in titles. Python code may still pass a font file.
6. **The description agents read** for `propose_cut` now says `from_agent=True`. Fixing it showed a wider bug: only the first line of each tool's "Use when" paragraph reached agents. The whole paragraph does now.
7. **MCP hints are honest:** every tool that scans a folder or keeps a cache says it writes. Only `drift`, `review` and `verify` are read-only.
8. **Notes travel with the plan:** a render plan carries the timeline's notes and prints them, including those added by the check after `apply()` (promise 5).
9. **CLI:** a malformed `--size`, or `--dissolve`/`--pace` without `--song`, is a clear usage error, not a traceback or silence. A dry run says so, and the help lists every option.
10. **`tempo_range`** trims one window from each end once there are five, so one misheard window in a short song no longer reports a tempo change.
11. **The snapshot script** keeps file names with spaces whole.
12. **Docs dated tomorrow** corrected; a stale memory figure in a comment now matches T11.

## D53. Written `nl` in code; the name explained (2026-12-26)

**Decided by the author:** keep the name niveuler and write it `import niveuler as nl` (it was `nv`); the pandas accessor follows, so `lib.nl.timeline(...)`. Every doc, docstring, error message, test and the overview picture now use `nl`, including past decisions, so no page shows two spellings. This was done before the first release, so nothing published breaks.

- The name is said "nee-vu-ler". It comes from the French *niveler*, "to level": split in half, with "eu" set in the middle. The README and the docs front page say so, because a name heard once is otherwise hard to spell.
- `"nl"` is also the language code for Dutch, but only as a string (`language="nl"`), so the two never meet.

## D54. Final QA check: 7 small findings fixed (2026-12-26)

**Decided by the author:** one more check by a fresh reviewer after the rename, before going public.

The verdict was "ready to publish, nothing blocks it": the rename is complete, every README example runs, the snapshot and packages are clean, and the full suite passes. Seven small findings were fixed, each with a failing test first (`tests/test_review3.py`), and the reviewer's own scripts re-run:

1. A title with a font family is drawn in the family's Bold when titles are bold (the house default). D52's family lookup always picked Regular.
2. An MCP session is safe to share between threads: one request and its answer at a time, and the stdin writes are locked. 16 threads × 30 calls went from 455 timeouts to none.
3. The CLI turns invalid values, such as a 99999-pixel frame or a title too long to fit, into usage errors instead of tracebacks.
4. A tall lower-third or top title moves up to stay inside the frame, instead of losing its last lines.
5. Saved and agent-made titles refuse every font file name (`.woff`, `.woff2`, `.otc` too), using one shared list.
6. `propose_cut` says it "writes no media" (it keeps a cache, so it is not read-only).
7. The name line says what happened to *niveler*: its middle e became "eu" (niv·eu·ler).

The reviewer also advised setting the version to 0.1.0 before the first upload, because a PyPI version number can never be reused. That is the author's decision.

## D55. First release 0.1.0; models and connectors experimental (2026-12-26)

**Decided by the author:** ship the model feature as experimental rather than delay for a real-model test; set the version to 0.1.0; say plainly what has not been tested.

- Version 0.1.0 (was 0.1.0.dev0), classifier "3 - Alpha". A PyPI version can never be reused, and `.dev` marks unreleased work.
- A new stability level, **Experimental**, in docs/project/API.md: new, not yet tried against the real services it talks to, may change in any release. `nl.models` and the outside-connector client (`nl.mcp.connect`, `add_connector`, the Canva preset) carry it. The MCP server, which serves niveuler's own tools, is tested end to end and stays Provisional.
- What was not tested is written in API.md, the README and the module docstrings: no real model (local or cloud) and no real outside MCP server, including Canva. What fake-server tests do prove is listed beside it.
- The rest of niveuler cannot be affected: no module but the package entry point imports `models`, and a broken `models.json` leaves scanning and cutting working. Two tests check both (`tests/test_review3.py`).
- A real-model check (a small local vision model through llama.cpp) is the first job for 0.1.1.

## D56. Every page checked against the code; files closed (2026-12-26)

**Decided by the author:** clean the house and make every Markdown page state correct information.

Every page that describes niveuler as it is now (README, the docs front page, OVERVIEW, HOW_IT_WORKS, API, QA, ROADMAP, LANDSCAPE, gallery, CONTRIBUTING, SECURITY, the templates) was checked against the code, and each example was run. Dated records (DECISIONS, TRIALS, CHANGELOG, CRITIQUE's findings) keep what was true when they were written; only plain errors were corrected there. Found and fixed:

- **Claims stronger than the code.**
  - "Loudness, flashes, colour checked": `check()` does not check colour; it checks loudness, flashes, black and freezes.
  - "One encode, -14 LUFS": a quiet song can fall short. The limiter keeps it under the peak ceiling and a note says so, as QA found on the README's own example.
  - "A grade never drifts": `drift` measures the grade and reports; it does not prevent.
  - HDR to SDR happens only where FFmpeg can; older builds convert the matrix only.
  - The media table has no colour column.
- **A feature that does not exist.** `niveuler doctor` described yt-dlp as "download media into incoming/". niveuler only detects yt-dlp; the text now says so, and downloading is on the roadmap.
- **Stale pages.**
  - ROADMAP still showed 0.1 "in progress", with finished work unticked; it is rewritten as what 0.1.0 holds, what is next and what comes later.
  - LANDSCAPE called the timeline and the OTIO export future work.
  - CRITIQUE's colour heading said "no colour management yet", and its privacy to-do was already done.
  - QA's coverage figure was out of date, and its rule 2.10 sat out of order; a new rule 2.22 covers the wall around experimental parts.
  - API's names table was split in two by the experimental section.
- **Contributor steps.** CONTRIBUTING and the PR template now include `mypy` (CI runs it) and the docs build, and point to OVERVIEW and API.
- **One citation.** True-peak limiting is D31, not D21.
- **Files left open.** Running the suite with every warning showed about 600 hidden "unclosed file" warnings. Font index reads left each font file open, three places opened pictures without closing them, and the MCP client never closed a server's output pipes. On Windows an open file cannot be deleted. All are closed now, and the tests' own leftovers too; the suite now runs with no hidden warnings except one deliberate pixel-limit test.

## D57. Large pictures niveuler allows open without a false alarm (2026-12-26)

**Decided by the author:** fix the warning before going public.

niveuler refuses pictures over 400 MP (`NIVEULER_MAX_PIXELS`). To make every `Image.open` enforce that, Pillow's own setting is half of it, because Pillow refuses only above twice its setting. Between the two, Pillow warned "could be decompression bomb DOS attack" about pictures niveuler allows on purpose, such as a 250 MP panorama.

That one warning, at exactly niveuler's setting, is now silenced. Anything over the limit is still refused, with niveuler's message naming the limit and the variable that changes it. A lower limit someone sets in their own code still warns and refuses as Pillow intends. A test runs this as a separate program, because pytest replaces warning filters inside tests.

## D58. Public repository and release workflow (2026-12-26)

**Decided by the author:** go public by renaming the private repository and starting a new public one from the snapshot; publish to PyPI.

- `beeth73/niveuler-private` keeps the full development history, private. Its history named personal material, so it was never made public (D50).
- `beeth73/niveuler` is public. It began as one commit made by `scripts/public_snapshot.sh` from the final private commit, after the privacy check passed (96 files). Its CI passed on all systems before anything else happened. Private vulnerability reporting is on, as SECURITY.md promises.
- Releases go through `.github/workflows/release.yml` with PyPI trusted publishing, so no token or password exists anywhere.
  - A `v*` tag builds the sdist and wheel, runs `twine check --strict`, checks that the tag matches the version, installs the wheel in a clean environment, and waits for the maintainer to approve the `pypi` environment.
  - That environment accepts only `v*` tags.
  - Running the workflow by hand publishes to TestPyPI instead.

## D59. 0.1.1: supply-chain hardening, conda, badges and a clean first example (2026-12-26)

**Decided by the author:** follow industry practice and the highest security standard; add a badge table like pandas'; allow conda; batch the work into one push.

- **Every GitHub Action is pinned to a full commit**, with the version in a comment (`actions/checkout@fbc6f39… # v5.1.0`). A tag can be moved by whoever controls the action's repository; a commit cannot. Dependabot (`.github/dependabot.yml`) proposes updates monthly, grouped, as pull requests that run CI first.
- **Checkouts keep no credentials** (`persist-credentials: false`) in every job, and each job's permissions stay at the least it needs: `contents: read` for CI, `id-token: write` only in the publish jobs, `contents: write` only in the new release-page job.
- **Build tools are pinned where shipped files are built.** `constraints/build.txt` pins `build`, `twine` and setuptools 84.1 or later, and CI and `release.yml` set `PIP_CONSTRAINT` to it, so the isolated build uses the patched setuptools. The release workflow reads the wheel's `Generator` line and fails if it was built with anything older. pyproject's own floor is now setuptools 77, the first that understands the PEP 639 licence fields: a build floor is the lowest version that builds correctly, and a higher one blocked conda-forge (newest for Python 3.10: 81) and source builds on Python 3.10.
- **Release page.** After the PyPI upload, `release.yml` creates the GitHub Release with the same two files and that version's CHANGELOG section; it fails if the section is missing.
- **conda.** `packaging/conda-forge/recipe.yaml` (rattler-build, recipe format v1) is the recipe for conda-forge's staged-recipes. It depends on FFmpeg, so a conda install needs no system packages, which pip cannot offer. Built and tested on macOS against conda-forge: import, `pip check`, `doctor`, `tools` and a full example render with review. One limit, found by that test: conda-forge's Pillow (12.3) is built without its text-layout module (no raqm, HarfBuzz or FriBiDi linked), and adding FriBiDi or libraqm does not change that. Under conda, titles in Indic, Arabic and similar scripts are therefore refused, as on any machine without shaping; the README and `doctor` say so. Asking conda-forge's Pillow maintainers to enable raqm is the fix, outside this project. Once accepted, the niveuler-feedstock repository holds the live recipe.
- **Badges.** A Testing, Package and Meta table like pandas': CI status, PyPI version, Python versions, monthly downloads (pepy), licence, Discussions. Codecov, Zenodo and a health score were offered and not chosen; each needs an outside account. GitHub Discussions is enabled.
- **The first example came out too quiet.** The example song was sparse kicks with sharp clicks: its peaks sat 24 dB above its loudness, so the mix rule (D30: never more than 6 dB of limiting) held the README's first cut 5.5 dB under -14 LUFS, and the review's first line was a problem. The rule is right for real music; the example was not realistic. The song now has a bass note under each beat and a fuller pad (peak-to-loudness 17 dB): the first cut lands at -14.0 LUFS with 1.4 dB of limiting, still at 120 BPM with its drop. Examples moved to cache version 5, so everyone gets the new song. `tests/test_release011.py` keeps it so.
- The README's Mermaid flow became a numbered list: PyPI shows Mermaid as raw code.
- **Fuzzing.** A seeded generator threw 10,500 malformed timelines and 10,500 malformed MCP messages (junk values, wrong types, huge numbers, NaN, control and direction characters, path tricks) at `Timeline.load` and `mcp.handle`. The MCP server answered every message. The loader crashed with `TypeError` instead of refusing with `ValueError` in three places: `notes` not a list, a title's `options` not an object, a shot missing `source`. All three now refuse with a message, and four more seeds of 3,000 each found nothing. A short seeded version runs in the suite (`tests/test_release011.py`); it fails on the old loader.

## D60. Models tried against a real local model (2026-12-26)

**Decided by the author:** include the real-model test in 0.1.1 (a download of about 2.8 GB).

- **Model.** Qwen2.5-VL-3B-Instruct, Q4_K_M, with its Q8_0 vision projector, from ggml-org (llama.cpp's own organisation on Hugging Face). Both files' SHA-256 matched the hashes Hugging Face publishes. Served by `llama-server` bound to 127.0.0.1, so nothing left the machine; niveuler's config and cache for the test were throwaway folders.
- **What held.** A text question answered in 0.3 s. Describing the example photo and the example video's middle frame took about 6 s each, and the descriptions were right in substance (the clip's dark blue to orange gradient was called a sunrise). Two pictures in one question were accepted. A repeated question came from the cache in no time. Every answer said `media_left_machine: false`. With the server stopped, `ModelError` named the endpoint and the refused connection at once, and cached answers still worked.
- **What niveuler sends was checked, not assumed.** The model misjudged which of two pictures was taller, and called even the portrait "wider". The pictures niveuler sent were 1024 × 683 and 683 × 1024, aspect kept and long side 1024 as documented, so that is the small model's limit, not a niveuler fault.
- **Still experimental.** The roadmap's bar was a real local model and a real cloud model. The cloud path, including the Anthropic wire format, needs an API key and has not been tried, so `nl.models` keeps its Experimental label; API.md, the README and the module's docstring now say what is verified.

## D61. A newcomer's run before every release (2026-12-26)

**Decided by the author:** the QA agent should also test how niveuler works, not only read its code.

An agent with no knowledge of the work installed the built 0.1.1 wheel in an empty environment and followed the README, the docs, the CLI help and the MCP tool descriptions word for word, as a newcomer and as an AI agent would. Three code reviews and a final check had passed; this run found 14 problems, all fixed with a test first:

1. **A song start past the song's end** passed `review()` and `plan()`, then crashed in `apply()`; an agent's `propose_cut` returned it as fine. Now refused when the song is set or loaded, saying how long the song is.
2. **Invented subtitles.** Over a clip with only a steady tone, Whisper wrote a caption credit with a real person's name, confidently (mean token probability 0.78), and `subtitle(burn=True)` burned it in. A confidence threshold would not have caught it. Each segment is now checked against its audio: silence, or a steady sound with no syllable rhythm (envelope variation under 0.15), is dropped with a note, and so are Whisper's known caption-credit phrases. With no speech left, subtitles are refused. Real speech, including speech over a loud hum, comes through whole. Transcript cache format 2.
3. **CLI tracebacks** for a missing folder, a file given as the folder, a missing song, an existing output (in Python's words, `overwrite=True`), a protected output folder and an unknown output type. Each is now one line with the CLI's own flags; also `--version`, an unknown-command message, `tools --help`, and clearer `protected` output.
4. **Agent hints the tool could not follow**: review hints named `title(..., shot=n)` and `fit='cover'`; every proposal was 1920x1080. `propose_cut` now takes `preset` and `[words, at, shot]` titles, rewords the hints, and returns the exact `render_with` line.
5. **`verify` needed a manifest nothing made.** `Timeline.manifest(film)` and `niveuler cut --manifest` make one. Error results that cannot quote a file name no longer carry the untrusted-data note.
6. **A failed render left a temporary file**: the encoder was chosen after the temporary file was made. Unknown output types are now refused when planning.
7. **An .mp4 became a ProRes .mov silently** (35 MB for 6 s). By design, the house master keeps full quality; the plan now says so and how to get an .mp4.
8. **Automatic choices without notes**: `pick` and `best` now say what they left out or moved; planning no longer discards notes made while building the timeline.
9. **The README's first cut could not run on the examples**; the README now opens with one that does.
10. **`[all]` was said to give face scoring**; the YuNet model is a separate download, now said.
11. **Docs disagreed about models** after D60; aligned.
12. **"Every result ... `to_dict()`"** was not true for measurements (plain dicts); reworded.
13. **The peak note said -2 dBFS** where the docs say -1 dB: it now explains the 1 dB margin for AAC.
14. **Rough edges**: outputs were mode 0600 (temporary files are now created with 0666 and the umask applied by the system, race-free); `nl.example` lists its names; the root `/` in `NIVEULER_MEDIA_ROOTS` is reported as refused, not as "(none)"; a stray space in the light plan. Left as designed: scanning protects a folder even when the cut then fails, and the still-image size estimate is an upper bound for the disk-space check.

The same agent then re-tested the rebuilt wheel: 13 of the 14 were fixed, and the shot-number titles worked but the schema agents receive still allowed two items only. It found four more, all fixed with tests: a song start just before the end (0.1 s of song in a 6 s cut) passed every check and rendered near silent, so the review now reports "song ends" as a problem and the plan carries the same note; a title given a shot number filled its shot and ignored its own time without saying so, so the fitter notes it and `propose_cut` returns those notes; `dissolve("phrase")` gave a TypeError and now says to pass `on="phrase"`; and argparse printed its whole usage block before each CLI error, now one line and a pointer to `--help`. The schema allows `[words, at, shot]`, and argument descriptions that run over several lines reach agents whole (they were cut at the first line).

QA 4.8 makes such a run part of every release.

## D62. 0.1.2: what a real film asked of niveuler (2026-12-27)

**Decided:** the changes listed in CHANGELOG 0.1.2, each found by cutting the Moonlight film (T14) or by review:
harmony changes as phrases when music has no beat; theme `still_motion`, `fit="blur"`, `trim_borders` and
`picture_fade`; fonts by kind (`serif`, `sans`, `display`, `mono`); `nl.help` and `niveuler help`; `nl.strip`; drawn
example scenes; the AAC true-peak correction, measured after every pass; titles on a shot keeping their own `at=`
and `seconds=`.

**Why:** a no-beat recording left `snap("phrase")` with nothing to cut on; museum photographs kept their black
cards; gradients sold nothing; the AAC encoder pushed transient peaks past the ceiling, by more on Linux than on
macOS, which CI caught. The title change alters a stable call: a title given a time ignored it, so it is recorded
as a fix, not a change of meaning.

**Evidence:** T14; tests in `tests/test_release012.py`, including two that replay Linux's AAC numbers and fail on
the earlier loop.

## D63. Channel layouts, mono to 7.1 (2026-12-27)

**Decided:** `nl.layouts` names five layouts in FFmpeg's speaker order (the WAV and SMPTE order): mono (FC),
stereo (FL FR), quad (FL FR BL BR), 5.1 (FL FR FC LFE BL BR) and 7.1 (FL FR FC LFE BL BR SL SR), with each
speaker's angle (ITU-R BS.775 and BS.2051). Arrays of 1, 2, 4, 6 and 8 channels are those layouts. Theme `channels`
(stereo by default) sets the mix's layout; reading, mixing, metering, limiting and writing follow it. Moving sound
between layouts: a speaker both have keeps its sound; going down, a missing speaker goes to the nearest one by angle,
-3 dB at 60 degrees or more, and the LFE is dropped (so 5.1 and 7.1 to stereo are the ITU fold-down); going up,
nothing is invented (stereo stays in front, mono goes to the centre, surrounds and LFE stay silent), and a speaker
whose namesake stands more than 30 degrees away goes to the nearest angle instead (5.1 surrounds at 110 degrees go to
the 7.1 sides, not the 150-degree rears). Mono and stereo arrays are still measured and written as stereo, so
nothing a stereo user sees changes. A `voice=True` clip plays from the centre speaker when the layout has one.
The `cinema` preset is 5.1 at -24 LUFS and -2 dBTP (ATSC A/85 and the streaming services' 5.1 delivery level); a
theatre is calibrated by sound pressure, not LUFS, so this is the level for screens at home. The critic now takes
its loudness target and ceiling from the theme unless `Rules` sets them, and reviews sound-only files.

**Why:** 0.1.3 is the sound release (ROADMAP). Every later part (tracks, panning, effects, the multichannel critic,
spatial sound) needs the layout carried end to end first. Inventing surround from stereo would put sound where the
maker never put it; that belongs to an explicit upmix, not a default.

**Evidence:** measured 2026-12-27 with FFmpeg 9.0.2: the same noise reads -22.9 LUFS in FL or FC, -21.4 LUFS in a
surround (BL, SL), and nothing in the LFE, exactly BS.1770's weights, so FFmpeg's ebur128 stays the meter. A 5.1
WAV and FLAC round trip is exact to 24 bits and tagged "5.1"; FFmpeg's own 5.1-to-stereo downmix matches
`layouts.fold_down` within 1e-6. The README's example cut rendered as a 5.1 .mov (-24.0 LUFS) and a 5.1 .mp4
(six AAC channels, -14.0 LUFS, -2.2 dBTP, no problems). Writing it found two older faults, both fixed: the critic
called a -24 LUFS cinema film (and so any `broadcast` film) a loudness problem, and it could not review a WAV.
Tests: `tests/test_release013.py`. Not verified by listening on a surround system.

## D64. Panning, tracks, buses and stems (2026-12-27)

**Decided:** `Mix.place(..., pan=)` places a sound by angle (0 ahead, negative left) or by name, or moves it along
keyframes; the clip is summed to mono, then panned with equal power between the two speakers either side of the
angle (pairwise amplitude panning, VBAP in a plane), so its loudness holds as it moves; the LFE gets nothing. In
stereo, a sound behind folds to the front and a sound wider than the pair stays at the speaker. Keyframe angles are
joined as written, so the caller says which way round a sound turns. Clips go on named tracks with volume, mute,
solo, volume automation and a bus; buses come out as stems at the mix's loudness gain. The limiter acts on the
whole mix only, so stems are unlimited and add up to the mix before its limiter (32-bit float keeps their peaks). A
rendered cut puts its sound on `music`, `dialogue` (voice clips) and `clips` tracks, so `Timeline.stems_plan` can
write them. Pan is per clip, not per track: a track holds clips from different places, and a moving sound's path
belongs to the sound.

**Why:** the 0.1.3 sound part asks for the controls of a desk (Soundtrap, Audacity, Ardour) in code, and for SFX
placed in the room. Equal power is the standard pan law for moving sources; pairwise panning needs no speaker
model beyond the layout's angles, which D63 already records.

**Evidence:** `tests/test_release013.py`: power sums to 1 within 1e-5 at 73 angles in every layout; a sound
panned rear left sits five times louder behind; a left-to-right pass moves its energy tenfold from left to right;
mute, solo, volume and automation give exact sums; stems add up to the bus and, after render, to the bus at the
mix's gain; a rendered cut writes `music.wav` and `dialogue.wav`. Not verified by listening on a surround system.

## D65. Documentation as Python's is (2026-12-28)

**Decided:** the documentation is built with Sphinx, as docs.python.org is, from MyST Markdown, with Python's
parts: a tutorial, how-to guides, setup and usage, a library reference, a glossary, what's new, and a general index,
module index and search. The reference is made from the docstrings (autodoc), so it matches the installed code; each
module has a page with a short title, grouped as Python's library reference groups its modules. Prose lives in the
docstrings once, so `help()`, `nl.help` and the site say the same thing. Every ```python block in the tutorial and
guides is run by `tests/test_docs.py`; blocks that need your own media or a missing program use ```{code-block}
python and are only shown. CI builds the site with warnings as errors. The Furo theme is used rather than Python's
own theme, so niveuler does not look like a Python project page. MkDocs, which built the earlier pages, is replaced.

**Why:** the user asked for documentation as good as Python's (2026-12-28). The earlier docs were a README and a
set of design records: nothing taught niveuler step by step, and nothing listed every function.

**Evidence:** writing it found and fixed real faults, each now tested: `set_theme` accepted `fps=-3`,
`title_position="middle"` and other values that failed later in a render; `niveuler mcp --help` started the server;
28 public names had no docstring; two descriptions in the first drafts were wrong (titles in an .otio export, what
`day_breaks` does) and were caught by reading the code before publishing. 97 pages build with no warnings.

## D66. Effects for sound: FFmpeg's filters, a room of our own, names in files (2026-12-28)

**Decided:** `nl.dsp` gives EQ, cuts, shelves, compressor, gate, de-esser and delay as FFmpeg audio filters, run on
the mixer's arrays through a pipe (neighbouring filters in one pass), and a reverb made in numpy: decorrelated noise
decaying to -60 dB over the room's RT60, darkened as it decays, convolved by FFT in blocks. In surround each
speaker's room is fed half by its own channel and half by all of them, and the LFE gets none. Effects on a track
run before its volume (a desk's inserts); effects on a bus run after its tracks are summed. Results are cached per
track and bus until a placement or setting changes. A timeline stores effect names only (`nl.dsp.SETTINGS` and
`ROOMS`), never filter text; custom chains live in code on a `sound.Mix`.

**Why:** the 0.1.3 sound part asks for a desk's effects with named settings. FFmpeg's filters are tested and
already a dependency; its `aecho` is an echo, not a room, so the reverb is ours. Names only in files keeps a
timeline from someone else (or an agent) from running an FFmpeg filter of its choosing (amovie and similar read
files).

**Evidence:** `tests/test_cinema013.py`: "telephone" takes 100 Hz and 8 kHz more than 25 dB under 1 kHz; a +9 dB
band lifts its band over twice; the compressor halves the loud-to-quiet ratio; each room's measured decay (T30,
doubled) is within 20% of its RT60; a left-only sound's room reaches the surrounds, not the LFE; a timeline naming
`amovie=/etc/passwd` is refused on load. Not judged by listening tests.

## D67. Grading, LUTs, letterbox and recipes: one LUT for everything (2026-12-28)

**Decided:** `nl.grade` compiles a grade (an optional .cube LUT, a named look, controls, a strength) into one 3D
LUT of 33 points (a larger custom LUT keeps its size up to 65), baked into the cache by its content's hash and run by
FFmpeg's `lut3d` (tetrahedral) in 16-bit RGB. The preview, the render and a saved .cube are the same table. Looks are
written as small functions on Rec.709 values with curves that keep 0 and 1 in place, so no look clips or reverses
the greys. .cube files are parsed here (3D and 1D, sizes 2 to 129, domains, every row counted, finite values) and a
broken one is refused before a render. A shot's own LUT runs first, on the source as it is, and the frames are
retagged Rec.709 after it (a camera LUT's output is Rec.709); the cut's grade runs on the joined picture, under the
titles. Letterbox bars are drawn over the picture, never squeezing it. Recipes are theme changes (look, letterbox,
fps, fades, still motion, voice and music effects) applied on top of a destination preset. Agents can name looks,
recipes and bars in `propose_cut`; a LUT path in an agent's timeline must be inside the media roots.

**Why:** the user asked for "all cinematic stuff, recipes, custom LUTs" (2026-12-28). One LUT keeps the render to one
filter however many parts a grade has, and lets the same grade travel to Resolve as a .cube, since OTIO carries no
colour. Parsing .cube ourselves gives a reason in words instead of an FFmpeg error mid-render, and lets a 1D LUT
(which `lut3d` cannot take) be baked to 3D.

**Evidence:** `tests/test_cinema013.py`: every look keeps greys in order within 0 to 1; a near-identity grade on a
lossless render moves the average pixel by under 0.2 of a level with no channel shift (0.24% of pixels, colours
outside RGB in the source, clip by up to 20 levels, as any RGB LUT clips them); a saved .cube reads back within 0.02
of the grade; five kinds of broken .cube are refused with the reason; paths with spaces, colons and quotes render; a
shot's inverting 1D LUT gives a negative (correlation below -0.9); bars are black; an agent's LUT outside the media
roots is refused; a graded .otio export writes its .cube. The looks were judged by eye on the example media only:
a sheet of every look on a still and a clip found that the preview divided by 255 twice (every picture black; the
test now checks both halves are pictures), that "cool night" did not read as night (now a stop and a half darker,
bluer, with less colour) and that "noir" left a blue sky light (its red filter now weighs red 0.75, green 0.25).

## D68. Your own fonts and Google Fonts: names in files, files only from Python (2026-12-28)

**Decided:** `nl.fonts.add(path, keep=False)` takes a font file or folder; `keep=True` records the path in
`fonts.json` in the settings folder. Your fonts (added, kept, `$NIVEULER_FONTS`, fetched) are read before the
system's. A WOFF or WOFF2 file, or a variable font of yours, is converted once into the cache (`fonts/made/<hash of
path, date and size>/`): web fonts to plain TrueType or CFF, variable fonts to static instances at weight 400 and 700
(clamped to the axis), other axes at their defaults, named "<family>" + "Regular" / "Bold" (or the italics). An
installed variable font is left as it is, and its Bold is made only when a bold title asks for a family with no
static Bold. `nl.fonts.google(family, weights=(400, 700), italic=False)` uses Google's public CSS API (no key):
an unrecognised user agent is served TrueType. Each font URL must be https on fonts.gstatic.com; the licence comes
from Google's font repository (ofl, apache or ufl folder); files are checked with fontTools before they are moved
into `fonts/google/<family>/`, and `source.json` records family, weights, files, licence, source and date. The
family name must be letters, digits and spaces. Saved timelines and agents still name families only (QA round 3,
finding 5), so a file reaches niveuler only from the person's own Python or command line; agents get no fetch tool.

**Why:** the user asked for "fonts from Google Fonts and also other fonts that user can provide" (2026-12-28). Brand
fonts often arrive as web fonts and new families as variable fonts, which Pillow draws at their default weight: a
bold title in Playfair Display, installed on macOS as a variable font, was drawn in its Regular. Converting once
keeps drawing on the plain path FreeType reads everywhere. Fetching through the CSS API needs no key and gives the
same files fonts.google.com serves; the licence is kept beside them because the OFL asks that it travel with the
font. Names in files keep a shared timeline from pointing niveuler at a path or a download.

**Evidence:** `tests/test_fonts013.py` (17 tests; fonts built with fontTools, Google a fake server): a file and a
folder (including fonts dropped in later) are found by family and drawn; WOFF becomes TrueType and the original is
untouched; WOFF2 without brotli is refused with `pip install brotli`; a variable font gives a static Regular and Bold
(weight class 700, more than 1.5 times the ink); an installed variable font gets its Bold on demand; `keep` lasts
into a new session and `forget` undoes it; broken files, empty folders and non-fonts are refused with the reason;
Google: fetched once with licence and source then offline, italic, a missing weight warned, an unknown family and
odd names (paths, CSS syntax, empty, 80 letters) refused, a font URL off fonts.gstatic.com refused before any
request, http refused. By hand on macOS: a copy of the system's Google Sans Code (variable, weight 300 to 800) drew a
true Bold; Georgia saved as WOFF was added and drawn; Playfair Display's bold title now uses a made Bold. The real service, on the
person's go (2026-12-28): `google("Playfair Display")` made three CSS requests, fetched two TrueType files (123 KB
each) from fonts.gstatic.com and the OFL from Google's repository in 2.9 s; a second call made no request; the bold
title used the fetched Bold; a misspelled family was refused after one CSS request. Not yet tried: WOFF2 (brotli is
not installed here).

## D69. AC-3, E-AC-3 and the fold-down for stereo-only places (2026-12-28)

**Decided:** the theme gains `audio_codec` ("auto" keeps the old choice: AAC in .mp4, 24-bit PCM in .mov and .mkv;
"aac", "ac3", "eac3", "pcm" force one) and `max_channels` (the widest layout the destination plays; None for no
limit). The delivered layout is the narrowest of the mix's own, `max_channels` and the codec's limit (AC-3 and
E-AC-3: 5.1, as FFmpeg's encoders allow), and never wider than the mix. The fold-down happens in `Mix.render`
before the loudness gain and the limiter, so the loudness and true peak are set on what is delivered, and the
stems are folded with it. The `instagram` preset sets `max_channels="stereo"`. AC-3 and E-AC-3 are written at
640 kb/s for 5.1 (AC-3's most, what Blu-ray and streaming use), with `dialnorm` set to the theme's loudness (rounded,
held to -31..-1) and the downmix levels (`center_mixlev`, `surround_mixlev`, and the Lo/Ro levels with
`dmix_mode` Lo/Ro) at 0.707. Lossy AC-3 gets the same 1 dB margin and after-encode true-peak correction as AAC.
A codec the container cannot carry is refused when planning.

**Why:** the user chose this next item (2026-12-28). Televisions and authoring ask for AC-3; Instagram plays stereo
only, and a 5.1 file sent there is folded by the app, at a loudness nobody set. Folding before loudness means the
stereo lands on the destination's target. Without the metadata, a decoder folds with the encoder's defaults (centre
-4.5 dB, surrounds -6 dB) and plays at -31 dialnorm, so the film a viewer hears is not the one that was checked.

**Evidence:** `tests/test_delivery013.py` (10 tests): the delivered-layout rule (no spreading, the narrower cap
wins); theme checks; a 5.1 mix delivered in stereo lands within 0.6 dB of -14 LUFS with its stems folded too; the
metadata values; PCM in .mp4 refused; FFmpeg's decoder's own stereo of a niveuler .ac3 has the ITU shape (residual
more than 40 dB down after one overall gain; by hand it was 101 dB down, against 17 dB with the encoder's default
levels); a cinema film in AC-3 measures within 1 dB of -24 LUFS (by hand -24.0, true peak -9.5 dBTP) with no
problems found; an Instagram reel mixed in 5.1 is stereo AAC with the note; 7.1 in E-AC-3 comes out 5.1 with the
note. FFmpeg labels the AC-3 layout 5.1(side): AC-3 has one pair of surrounds, and the labels change, not the
channels. Not listened to on a surround system or a television.

## D70. The critic for surround sound, and a fold-down that stays under the ceiling (2026-12-28)

**Decided:** `critique.review` runs `niveuler._surround.check` on sound with more than two channels (quad, 5.1,
7.1). The sound is streamed from FFmpeg in one-second blocks at 12 kHz, read into niveuler's layout (an AC-3
file's side surrounds land in the back channels). It reports:
- each speaker's level, peak and seconds of sound (`Review.channels`);
- speakers that never sound, other than the LFE (a "look", below -70 dB);
- pairs (FL/FR, BL/BR, SL/SR) correlated below -0.5 for a second or more (a problem: out of phase);
- blocks where the stereo fold-down holds 4 dB less than its parts' summed power, for two seconds or more (a
  problem: cancelling);
- LFE energy above 120 Hz over -20 dB of the LFE's total, and LFE bass 6 dB over the mains' bass (both "look");
- the fold-down's loudness and true peak, measured at the file's own rate by FFmpeg with niveuler's fold matrix:
  over 0 dBTP is a problem, over the theme's ceiling a "look".

`Mix.render` also holds the fold-down under the ceiling when it delivers more than two channels
(`protect_fold_down`, on by default). The limiter's gain is worked out on the stereo fold and applied to every
channel, so the image does not shift. `sound.limiter_gain` is split out of `limit` for this.

**Why:** the user chose the critic next and asked for the work to be checked and improved (2026-12-28). Most
people hear a 5.1 film folded to stereo, so the fold is where a surround mix fails unseen. Building the critic
found such a failure in niveuler itself: five copies of the example song round the room at -14 LUFS met the -1 dB
ceiling in every speaker but folded to +1.3 dBTP. Thresholds are set to catch clear faults, not taste: an empty
surround pair or LFE can be meant.

**Evidence:** `tests/test_surround_critic.py` (9 tests), each file built with one fault: a clean 5.1 mix passes
and lists six speakers; front-only is a "look" naming BL, BR and not the LFE; FL against -FL is a phase problem;
a centre opposite the fronts cancels in the fold-down; a 1 kHz LFE and bass only in the LFE are both "look";
loud sound in every speaker clips the fold (over 0 dBTP); quad and 7.1 are checked; stereo files are untouched. The
render guard: the room mix folds to +1.3 dBTP without it and to -1.0 dBTP with it, losing 0.2 dB of loudness (by
hand). On niveuler's own 5.1 renders (AC-3, E-AC-3, YouTube 5.1) the critic found no problems and marked the empty
surrounds. Not listened to.

## D71. Sound made by models: four wire formats, one cache, the licence in every placement (2026-12-28)

**Decided:** sound endpoints are `nl.models` endpoints with a sound `api` and an optional `licence`. Text and sound
endpoints are kept apart: `ask` will not use a sound endpoint, and `generate` will not use a text one. The four
formats follow the services' own documentation, read on 2026-12-28:

- **ElevenLabs:** `POST /v1/sound-generation`, JSON, `xi-api-key`, 0.5 to 30 s. MP3 is asked for, because every
  plan may ask for it; no seed.
- **Stable Audio 2.5 / 2.0:** `POST /v2beta/audio/stable-audio-2/text-to-audio`, a multipart form, Bearer key, 1 to
  190 s, WAV, seed.
- **Stable Audio 3.0:** the same at `stable-audio`, which answers 202 and a job id, polled every 5 s at
  `/v2beta/audio/results/{id}`. The id must be letters, digits, `_` or `-` before it goes in a URL.
- **`sound`:** niveuler's own protocol, for local servers: `POST /generate` and `POST /foley`, JSON, any audio
  reply.

Only the prompt, length, seed, loop setting and model are sent. Foley adds a silent MP4 of the shot, at most 640
px wide, and is refused off the machine without `allow_media=True`.

Each reply must be at least 64 bytes and readable by FFmpeg before it is kept. It is cached under `generated-sfx/`
by a hash of what was asked, with a JSON note of the prompt, model, seed, licence and date. A `GeneratedSound`
measures its hit points as library sounds are measured. When it is placed, its source in the events reads
`generated: made by <model> (<endpoint>, seed N) from "<prompt>"`, with its licence, and `sfx.credits` lists those
lines (`lib` is now optional). A licence that reads as non-commercial or research-only is warned about before the
request. A local endpoint with no licence given records "NO LICENCE RECORDED".

**Why:** the 0.1.3 plan (survey in LANDSCAPE.md) and the user's go to finish the sound list (2026-12-28). Nothing is
bundled or downloaded: the person chooses the service or runs the model. A cache keyed on the request keeps a
re-run notebook from paying again, and the licence travelling with each placement keeps the credits honest, as for
library sounds. A small protocol of our own, rather than one server's, lets any local model be wrapped in a few
lines.

**Evidence:** `tests/test_soundgen.py` (7 tests) against a real HTTP server on this machine imitating all four:
- the exact JSON and form bodies sent, and the key headers;
- the seed read back, and the 3.0 job polled to completion;
- the hit placed on time;
- the credits line;
- a second call served from the cache, and `refresh` asking again;
- Foley's MP4 sent to a local server, refused for a remote one and for a text-only API;
- the non-commercial warning;
- text and sound endpoints kept apart;
- an empty prompt, a reply that is not a sound, and a hostile job id all refused, with nothing half-kept.

Not tried against the real services (they need the person's keys and paid credits) or a real local model (it
needs a download).

## D72. Spatial sound: first-order AmbiX, and a spherical head for headphones (2026-12-28)

**Decided:** `nl.spatial` gives first-order Ambisonics in the AmbiX convention, the one YouTube and Facebook take:
ACN order (W, Y, Z, X), SN3D weights, azimuth anticlockwise, so niveuler's -90 (left) is AmbiX +90.
- A speaker mix is encoded speaker by speaker at its layout's angles, with the LFE left out.
- `decode` is a basic projection decoder, for listening back and for tests.
- AmbiX is written by Python's `wave` as plain 24-bit PCM, with no channel mask, so no player reads it as quad.

Binaural is rendered with Brown and Duda's (1998) spherical-head model, with a radius of 8.75 cm, using:
- Woodworth's arrival time;
- the one-pole, one-zero head shadow, with alpha_min 0.1 and theta_min 150 degrees;
- a 512-tap response per ear and speaker, convolved with `dsp._convolve`.

Each speaker is a virtual source, and the LFE is left out. The level is scaled so a sound in front has the stereo
fold-down's power over 20 Hz to 20 kHz.

**Why:** the stretch goal of the sound list, which the user asked to finish (2026-12-28). Both need no download.
The spherical head needs no data at all, and it is honest about what it is: it places sound left and right well,
front against back and height poorly. Measured HRTFs would do better but would mean shipping or downloading data,
and this FFmpeg has no `sofalizer` to load them. FFmpeg also writes no spatial-audio mark into MP4, so the guide
names Google's metadata tool rather than claiming a file YouTube treats as 360 sound.

**Evidence:** `tests/test_spatial.py` (5 tests):
- A source ahead is all in X, hard left all in +Y, overhead all in Z.
- A quad back-left source decodes loudest in back left, and an LFE puts nothing into the field.
- At 90 degrees the far ear hears it 0.6 to 0.75 ms late (measured 0.667 ms; Woodworth gives about 0.66) and more
  than 8 dB darker from 3 to 8 kHz, with under 2 dB of difference below 300 Hz. A source ahead is the same in
  both ears, and 30 degrees to the right mirrors the left.
- A 5.1 rear-left source is brighter in the left ear. A centre source is within 1 dB of the fold-down's level;
  before the calibration it was 2.3 dB quieter, which the test found.
- The AmbiX file is 4 channels, 24 bits, 48 kHz, plain PCM, and reads back sample for sample.

Not listened to on headphones, and not tried in a 360-degree player.

## D73. Sound effects on a cut, and recipe bars that suit the frame (2026-12-28)

**Decided:**
- `Timeline.sound(source, at, ...)` places a sound effect on a cut, as `nl.sfx.place` does on a Mix. The source is
  a file, a pack row (`pack=`) or a made sound. The hit lands at `at`; `align`'s offset is measured once when the
  sound is added and saved.
- Each cue goes on the `effects` track with its pan (an angle, a name, or keyframes whose times count from the
  file's start), its gain, and its licence and credit. `tl.effects("effects", ...)` treats that track.
- Cues save and load with the timeline, checked as shots are. An agent's timeline may place only sounds inside
  the folders agents may read.
- Bars from the theme or a recipe that would cover more than 40% of the frame are left off, with a note.
  Bars set on the timeline (`tl.letterbox(...)`) stay, with the note they had.

**Why:**
- The showcase notebook needed sound effects on a cut, which only a hand-built Mix could hold before, so they never
  saved with a timeline or reached its stems.
- Building the notebook showed the `film` recipe's 2.39 bars on a 9:16 reel: a thin strip of picture with a tall
  photo cropped to a band. A recipe says how a film should feel. Its bars aren't the person's own choice, and on a
  vertical frame they ruin it.

**Evidence:**
- `tests/test_cues.py` (4 tests):
  - A knock lands within 20 ms of its time, in the rear-left speaker, more than 10 times louder there than in FR.
  - Cues round-trip through save and load, and eight bad values are refused.
  - An agent is refused a sound outside its folders.
  - A cut with only effects renders with sound, and a hall on the effects track rings on after the knock.
- `test_cinema013`: a recipe's bars are left off a 270x480 frame (picture at the top), and named bars stay
  (black at the top).
- The notebook builds from scratch: 3.6 MB page, critic "no problems found", files probed as AAC 5.1, AC-3 5.1,
  AAC stereo, 24-bit binaural and 4-channel AmbiX.

## D74. The first review round of 0.1.3: what a code review and Pompo and Gene found (2026-12-28)

**Decided** (each with a test in `tests/test_review013.py`, or as listed):

- **Effect timing and placement**
  - A sound effect's attack is its first hit (the first millisecond at 30% of its loudest), not its steepest rise.
    The sfx cache format goes to 2, so packs are measured again.
  - A named place snaps to the layout's own speaker when one is within 30 degrees (`layouts.place`): "rear left"
    in 5.1 is the rear-left speaker, at -110. Angles given as numbers stay exact.
- **Credits and licences**
  - `sfx.credits` no longer crashes on a mix of pack and made sounds. It credits pack sounds placed by full path,
    and your own files with their licence.
  - A `LICENCES.txt` line `file: licence, credit` is read (the sound-effects guide's own example wasn't).
  - A cached made sound takes the endpoint's current licence.
- **Mixer**
  - `Mix.place` no longer sums the whole mix to find its length.
  - Track automation is stored as tuples, so bus effects can cache on it.
  - The fold-down's note survives when a mix lands below target.
- **Timeline**
  - A cue's credit is cut to 500 characters, so a long prompt still loads.
  - Cues may sit anywhere in a long film.
  - Numpy angles are accepted, and bad pan or grade values in JSON are ValueErrors.
  - An agent's LUT is refused before it is opened.
  - `to_otio` says that effects aren't carried.
  - A cue is read in its own channels, so a panned mono effect keeps its level.
  - A cue that runs past the end of the cut is cut off with a note.
  - `Timeline.copy(size=, fps=)` re-delivers one edit to another frame.
- **Fonts**
  - `fonts.google` remembers the weights it was asked for, so a family without a Bold is offline the second time.
  - A variable-font conversion counts only once it is marked complete.
  - A conversion error is a FontError, so one bad font can't break every title.
  - After a change, the fonts are re-read without throwing away the on-disk index.
- **Other**
  - A mono AmbiX decode is the omni part.
  - `nl.audio.info` reports a file's codec, channels and layout.

**Why:**
- A code review of all 0.1.3 modules found four serious and five important faults.
- Pompo and Gene measured the showcase film and found the knock 0.3 s early, a whoosh never heard from front left,
  steps cut off by the end, a rear-left knock leaking 10 dB into the rear right, a reel that lost its title, and a
  portrait sitting as a postage stamp in a scope frame.
- A "tame peaks" effect setting was tried for the reel's loudness and dropped: the song's own peaks set the limit,
  and it changed nothing. The notebook's effects were 6 LU louder than its song, a mixing fault, now corrected.

**Evidence:**
- The rebuilt notebook measures every placement: the knock's first thud at 3.003 s, loudest in BL; the whoosh FL
  then BR; the steps BL then BR.
- The reel is at -14.7 LUFS (within QA 3.1's 1 dB), with its title.
- The film uses wide pictures only, with `fit="cover"`.
- 455 tests passed before the notebook and guide changes.

## D75. Pompo and Gene, round 2: footsteps that can be heard (2026-12-28)

**Decided:**
- `Timeline.volume(track, times, gains_db)` is volume automation on a cut's music, dialogue, clips or effects
  track. It is checked like the rest of a timeline, saved and loaded, and rendered through `Mix.track(automation=)`.
  It multiplies with the automatic ducking under voices; it doesn't replace it.
- After a render, a problem the critic finds with the whole file is named without a time. A loudness shortfall the
  mixer has already explained isn't repeated.
- A title that fills its shot because no time was given says so plainly, without quoting the defaults as "asked".

**Why:**
- Pompo approved round 2. Gene measured the footsteps more than 20 dB under a jump in the song at 8 s, so they
  would be lost in the stereo fold-down.
- Pompo's nits were a confusing title note and a duplicated loudness line.

**Evidence:**
- `test_volume_automation_dips_the_song_and_saves`: a -12 dB dip measures -12 ± 0.5 dB, and outside the dip the
  level is unchanged.
- In the notebook, the steps were raised to 0 dB and the song ducked by 10 dB from 8.4 to 10.3 s. Over 8.5 to
  10.3 s the rear pair is 3.8 dB under the front (Gene asked for within 12). In the stereo fold-down each step's
  10 ms peak stands 7.3 to 10.2 dB over the song just before it (he asked for at least 6).
- The reel lands at -15.4 LUFS, 1.4 dB under -14, with the mixer's note. Reaching -14 would mean limiting the hits
  by more than `max_limit_db`, and niveuler keeps the hits. The notebook says so.


## D76. The rest of 0.1.3: every screen and format, narration, and what the explainer showed (2026-12-28)

**Decided:**
- **Export is one call with choices.** `Timeline.export(path, to, size=, fps=, video=, audio=, quality=, draft=)`
  takes a preset or a named size and changes only what is given. It renders under those settings whenever the
  plan is applied, and leaves the theme in force as it was. The same choices are in the CLI (`--size`, `--video`,
  `--audio`, `--quality`, `--draft`) and in `propose_cut`.
- **Sizes have names.** `nl.size()` and `nl.sizes()`: 18 shapes, from 16:9 and 4:5 to Reels, Shorts, TikTok and a
  YouTube thumbnail, each with its frame and, where a platform has them, its frame rate, fit and safe area.
  "WIDTHxHEIGHT" works everywhere a size does.
- **Safe areas** are the theme's `safe_area` (top, right, bottom, left). Titles, captions and burned subtitles
  stay inside it. The margins are niveuler's own reading of where each app draws its controls; the guide says to
  check a draft on a phone.
- **Formats follow the file name.** Video: .mp4 (H.264, HEVC, AV1), .mov (ProRes, DNxHR), .mkv, .webm (VP9, AV1
  with Opus), .gif and .webp (at most 15 frames a second, no sound). Sound alone: .wav, .aif, .flac, .m4a (AAC or
  Apple Lossless), .aac, .mp3, .opus, .ac3, .eac3. Lossy sound is measured after encoding and its peaks held under
  the ceiling. A codec a container can't carry is refused when planning.
- **Drafts** render at 640 pixels on the long side with a fast encoder, and are not checked.
- **`fit="smart"`** crops round the subject: the largest face when face scoring is set up, otherwise the centre
  of the busiest edges, pulled gently toward the middle (`picture.focus`).
- **Narration** is its own list on the timeline (`narrate`), on the dialogue track. The song is ducked where the
  voice speaks (50 ms windows within 35 dB of its loudest, pauses under half a second joined), not over the whole
  file. Captions come from whisper.cpp and are drawn as one stream of cards, as burned subtitles are.
- **J and L cuts** are `lead` and `tail` on a shot, clamped to what the clip and the cut allow, with a note.
- **The critic finds slow dissolves.** Frames are read small, grey and at 8 a second, each scaled to its own
  contrast; a dissolve is where the picture before and after each hold still while the two differ. Movement
  inside a shot never holds still, so it is not taken for one.
- **The example song** takes `seconds=` (8 to 600). The pad changes note every 8 bars, so a longer song has phrases
  to cut on; the first 16 s, and so the 16 s song, are unchanged.
- **Terminals that type** (`nl.terminal`): prompts typed a character at a time, output a line at a time, scrolling.
  With `seconds=` a clip fills a scene exactly, typing faster or slower so it neither overruns nor sits still.
- **A room in the rear speakers** (`Timeline.room`, `Mix.room`): the reverb of the music and effects, sent only to
  the surrounds, as its own stem. Nothing is added to a mix with no rear speakers.
- **Measured head responses** (`spatial.hrirs`, `binaural(hrir=)`): a folder of WAVs named by angle, or a .sofa
  file with h5py. Level-matched as the model is.
- **Sound effects the music hides** are noted by name and time (more than 6 dB under it, or 20 dB over).
- **The offline guide**: `nl.help(open=True)` writes every topic and call, from the docstrings, into one HTML page
  with its CSS and search inline, and opens it.
- **The repeat check** prints each clip at three moments, at 128x72, and two different files must match at all
  three, with edges matching for their amount.

**Why:**
- These were the open items of the 0.1.3 list. The explainer, cut with niveuler itself, showed two more: a terminal
  scene that typed quickly then held still for 8.7 s (the critic called it a freeze), and two dark terminals with
  little typed taken for the same picture as each other and as an empty card.

**Evidence:**
- `tests/test_finish013.py`, 18 tests: each format's codec and loudness (every sound file within 1 LU of -14 and
  under the ceiling), the README's first cut with nothing to look at, the ducking dip 6 dB or more while the voice
  speaks and lifting in its pause, a J cut heard before its picture, dissolves found within 0.35 s, a white square
  kept in a smart crop, the room 12 to 18 dB under the music and silent in front, measured responses matching the
  model to -141 dB when fed the model's own, a buried knock named, and the guide fetching nothing from the network.
- The explainer (`promo/explainer/build.py`, not in the repository) renders in 16:9 and 9:16 from one timeline at
  -14.4 LUFS, with no problems and nothing to look at in either shape.
- Not tried: an animated WebP (this machine's FFmpeg has no libwebp encoder; niveuler names the missing encoder),
  a .sofa file (no h5py here; the WAV-folder path is tested), and whisper.cpp captions on a real recording.

## D77. The review round of the last part of 0.1.3, and what Moonlight showed (2026-12-28)

**Decided:**
- The fixes from a code review (ducking under overlapping voices, export keeping a timeline's own frame and rate,
  terminal clips that keep every line and their cursor, no part files left, `narrate` changing nothing when it
  fails, effects judged at their hit, OTIO notes) are in; see the changelog.
- **The critic's cuts.** A candidate dissolve is dropped when both sides are the same picture: under 30% of the
  frame changes by more than a quarter of its own contrast (a title), or one side is the other scaled by more than
  10% (a fade). Nothing before the opening fade has finished counts, nor the inner edge of a black run that opens
  or closes the film, nor a scene-score cut within half a second of one.
- **The room is half shared** between the rear speakers, so it is never out of phase.
- **`picture.info`** reads a file's picture without marking its folder. Moonlight's table of deliveries first used
  `nl.scan` on its own output folder, which protected it, and the next render was refused. Scanning protects by
  design (D13), so the notebook now uses `info`.
- **Moonlight's title page holds three scripts**: Moonlight, चंद्रप्रकाश and 月光, one under the other, in Playfair
  Display, Tiro Devanagari Marathi and Shippori Mincho, fetched with `nl.fonts.google`. The maintainer approved the
  download (about 17 MB), chose चंद्रप्रकाश over चांदणे, and asked for one page rather than three titles in turn.
  Labels name painters as they are known (Gene caught "Caspar Friedrich" and "Joseph Wright" from a first-and-last
  rule) and break into even lines. Pompo and Gene's second round: Pompo approved, Gene's one MUST was the names;
  the maintainer watched the film and approved it.
- **Notebook builds keep a baseline**: the last film as a dated 720p copy in its folder's `baselines/`.
- **`dissolve()` with neither cuts nor `on=` is refused.** It did nothing, silently. Pompo found that Moonlight,
  whose notebook said "every cut a slow dissolve", had cut hard in every build since 0.1.2: the luma changed in a
  single frame at each cut. The notebook now asks for `on="phrase"`. The first measurements of the critic's rule
  in this round were taken on those hard cuts; the figures here are from the film with real dissolves.

**Evidence:**
- In Moonlight, titles changed 3% to 23% of the frame, and its 1.6 s dissolves 74% to 96% (correlation across
  0.14 to 0.65). The film with real dissolves counts 12 shots, each cut found within 0.55 s of its middle. `test_critic_finds_slow_dissolves_between_dark_pictures`
  now also renders a title fading in and out, and expects no cut.
- The rear pair of the room over Moonlight's music correlated 0.13 at least in every second (0.61 on average),
  where the critic flags -0.5; before, it went below that at 72 and 81 s.
- `test_review_round_fixes`, `test_terminal_fills_an_exact_length`, `test_picture_info_reads_without_protecting`.

## D78. Release names, and tests in three tiers (2026-12-29)

**Decided:**
- **Each release has a name**, chosen by the maintainer, and its demo notebook is made on that theme. 0.1.3 is
  *Moonlight*. The name goes in the CHANGELOG heading and the roadmap; the notebook carries it.
- **The tests run in three tiers.** While working: `pytest -m "not slow" -n 4 --budget 10`. Before a commit:
  everything with `-n 4`, ruff, mypy and the strict docs build. Before a release: the notebooks and the critic's
  review. CI runs everything with `-n auto`. The slow tests are one list, `SLOW` in `tests/conftest.py`, because
  four are pages of the docs (one parametrised test); collection refuses a name in it that no longer exists.
  `--budget` fails any unmarked test over its limit.

**Why:** the maintainer wants every release to have a face, and Moonlight showed that a themed film finds what
unit tests don't (the hard cuts). The suite had grown to 4 minutes, run several times a round; NumPy and SciPy mark
slow tests the same way, and SciPy's per-test limit catches a test that quietly grows slow. The budget is niveuler's
own hook rather than pytest-timeout, to avoid another dependency. Four workers, not `auto`, on a 16 GB laptop: more
tests rendering at once fill memory and heat the machine.

**Evidence:** on a 16 GB laptop, the whole suite took 4 min 13 s on one worker and 1 min 57 s
on four; the fast tier, 468 of 488 tests, 64 s, of which about 13 s is each worker drawing the example media once.
The 20 slow tests were those over about 4.5 s; the export guide alone took 47 s. A 6 s budget failed a 6.1 s test
on jitter, so the fast tier uses 10 s, about twice the line for slow.

## D79. Two docutils CVEs, fixed only where Sphinx allows it (2026-12-29)

**Decided:** CI keeps auditing and building the docs on Python 3.13, where the pins already hold docutils 0.23.2,
which fixes CVE-2026-144963 and CVE-2026-144966. On Python 3.10 to 3.12, development environments keep the docutils
Sphinx accepts (0.21.2 or 0.22.4), and `pip-audit` on a development machine ignores those two ids by name, as D46
does for Pillow. The ignore goes when a Sphinx release for those Pythons accepts docutils 0.23.

**Why:** both need an attacker to supply reStructuredText: one injects TeX through image addresses in the LaTeX
writer, the other HTML through image alt text in the HTML writers. niveuler never runs docutils on anyone's text
but its own documentation, and it is not installed with niveuler, only with the `dev` and `docs` extras. No fix
exists on the 0.22 line, and every Sphinx for Python 3.10 to 3.12 refuses docutils 0.23 (Sphinx 9.1.1 asks for
under 0.23; 9.2.0, the first to allow it, needs Python 3.13).

**Evidence:** the QA security pass (QA 4.10) of 2026-12-29 found them with `pip-audit` on the Mac (Python 3.11).
Installing 0.23.2 there broke Sphinx 9.0.4's declared requirement, so it was put back; with the three listed ids
ignored, `pip-audit` finds nothing else.

## D80. The security review of 0.1.3 (2026-12-29)

**Decided:** a security review of everything new joins every release (QA 4.10), by a reviewer who did not write
the code. The first one read all of 0.1.3's code; its confirmed findings are fixed, each with a test.

1. **`to_otio` replaced any `.cube` of the same name** (medium: data loss). It now writes only over a cube whose
   title says it is niveuler's grade, otherwise only with `overwrite=True`.
2. **LUT paths were quoted the wrong way** for FFmpeg's filter graph: a `'` in the cache path ended the quoting,
   and what followed was read as filters. Every grade failed for a home folder such as "O'Brien". Paths are now
   escaped for both of FFmpeg's parsing levels (`_ff.filter_path`), tested with `'`, `,`, `[`, `;` and `:`.
3. **Two FFmpeg runs had no time limit**: the terminal clip and the surround check (reachable by an agent through
   `review`). Both now go through `_ff.popen`, which kills a run at the same limit as `_ff.run`. Terminal clips
   take at most 200,000 characters and an hour, `font_size` is range-checked, and their size counts toward the
   disk-space check.
4. **`Timeline.subtitles_plan` wrote at once** and returned a path. It now returns a plan, as its name says.

Closed with them, from the reviewer's plausible list: a generated sound is kept only as WAV, FLAC, Ogg or MP3, so
a playlist cannot make FFmpeg read other files; a SOFA file's dataset shape, storage and sampling rate are checked
before reading, and at most a second of each response is read; a failed sound write removes its part file.

Also fixed, though it predates 0.1.3: `Timeline.load(from_agent=True)` measured a song before the media-folder
check, so its error could tell an agent whether a file outside its folders existed, and how long it was. The
folder check now comes first.

**Evidence:** `tests/test_security013.py`, and `test_a_playlist_is_never_kept_as_a_sound`. The reviewer's probes
showed the `.cube` overwritten (a 2-point LUT replaced by the 33-point grade) and `No such filter` from a cache
folder named `a'b,c`; both pass now.


## D81. Layers may change what was filmed, but never without a manifest entry (2026-12-29)

**Decided:** D23 stays for light effects: a Blender effect is light laid on with a screen blend, and its check
still proves it only added light. Picture layers (`tl.layer`, 0.1.4) go further: they may darken, multiply,
cover or replace what was filmed, in any of nine blend modes. The rule that keeps them honest is no longer "only add
light" but "nothing changes what was filmed without a manifest entry": every layer is written into the cut's
manifest with its source fingerprint and every setting (place, size, turn, opacity, blend, keyframes), on a track
of its own. The critic names a layer that hides most of the picture, never comes into frame, is enlarged past its
own pixels, sits behind a title, reaches past the action-safe area, or (measured on the film) clips or crushes most
of its own area. These are objections, never refusals.

**Why:** the anime persona review asked for compositing passes that take light away (a shadow level, a multiply),
which D23 forbade. A rule that forbids them would push people to another tool with no record at all; a rule that
records them keeps the film traceable, which was the point of D23 in the first place.

**How it is composited:** every layer, normal included, is mixed in 16-bit RGB (the cut converted with the Rec.709
matrix named, never guessed), with the layer's alpha times its opacity as the mask. The blend formulas were measured
on FFmpeg 9 before use: its overlay mode decides on its first input and its softlight is the Pegtop formula, so the
cut is always the first input. Tests check each mode against its formula on flat colours.


## Blender renders: a stall watchdog, not a time limit (0.1.5)

**Decided:** scenes and effects run Blender with no total time limit unless the caller passes `timeout=`. `_blender_run`
watches the frames arrive and stops Blender only when no new frame has come for 10 minutes, or ten times the slowest
frame so far, whichever is longer, with an error that says it looks stuck and what to check.
**Why:** the old limit (8 s a frame for carvings, 3 s for titles, 2 s for effects, scaled by size) was a budget guessed
from the 16 GB laptop's GPU. On the Lenovo's Iris Xe the opening stone of the Indo-Gothic notebook ran at about 18 s a
frame and was stopped at 2400 s while still making steady progress. The limit existed to catch a hung Blender holding
the render lock; a stall watchdog catches exactly that and nothing else.
