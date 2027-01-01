# Roadmap

Direction (D17): niveuler is the safety and memory layer for personal films, and the hub that ties the tools together. Each item names what it adds on top of the tool it wraps.

## 0.1.0 (released 2026-12-26, alpha)

Everything below is in the first release; DECISIONS.md has the reason and evidence for each.

- [x] Media table (`nl.scan`, the `lib.nl` accessor), picture measurements and drift, critique, manifests, contact sheets
- [x] Results for two readers (`str()` and `to_dict()`), plan-then-apply, protection of scanned folders
- [x] Integrations: detect installed tools and what each can do (`niveuler doctor`)
- [x] Local transcripts (whisper.cpp), timed by word, cached by file content
- [x] Sound: tempo, beats, bars, phrases, drops, a loudness-matched mix with true-peak limiting, song ducking under voice
- [x] SFX library with licences and credits; hits placed on cuts and beats
- [x] Timeline: shots, song, titles; cuts snapped to beats, bars or phrases; dissolves on phrase changes; pacing from the song; repeats and short shots flagged; one encode, long cuts in lossless pieces
- [x] Export to OpenTimelineIO, so DaVinci Resolve opens the cut
- [x] Blender light effects (leak, glint, rings), headless and checked to only add light
- [x] Text in any script, with font coverage and shaping; subtitles read, written and burned in
- [x] House style (`set_theme`) and destination presets; local examples; one-line calls
- [x] Colour management (sRGB / Rec.709 in, BT.709 out, HDR to SDR where FFmpeg can)
- [x] Shot scoring and best moments, with optional faces (YuNet)
- [x] Agent tools and an MCP server; agents read only media folders
- [x] Command line (`niveuler cut`, `doctor`, `tools`, `mcp`, `protected`), docs site, CI on Linux, macOS and Windows
- [x] Three QA rounds and a final check, every finding fixed with a test first (D49, D50, D52, D54)
- [x] Licence MPL-2.0 with SPDX headers and NOTICE
- [x] *Experimental:* models through any OpenAI- or Anthropic-shaped endpoint, and outside MCP connectors such as Canva (D55)
- [x] Public repository from `scripts/public_snapshot.sh` (D58)
- [x] On PyPI: `pip install niveuler` (0.1.0, published by `release.yml` with trusted publishing and a provenance attestation, D58)

## 0.1.1

- [x] Supply-chain hardening: actions pinned to commits, Dependabot, pinned build tools (D59)
- [x] conda-forge recipe, built and tested (D59)
- [x] A badge table, the GitHub Release page made by the release workflow, Discussions (D59)
- [x] The first example lands on -14 LUFS (D59)
- [x] A hands-on newcomer run before tagging: 14 findings fixed (D61)

- [x] Try `nl.models` against a real local vision model: Qwen2.5-VL-3B on llama.cpp, everything held (D60)
- Moved to 0.1.2: one cloud model, and the Canva connector against the real service
- [x] Fuzz the MCP server and timeline loader with generated input: three loader crashes found and fixed (D59)

## 0.1.2 (released 2026-12-27, alpha)

Made while cutting a real film with niveuler (the Moonlight notebook, T14), and every gap it showed fixed.

- [x] Fix: AAC can push transient-heavy music past the true-peak ceiling: measure the encoded file and correct it
- [x] Fixed: the agent tools refuse niveuler's own example folder (it lives in a hidden cache folder)
- [x] Fixed: the repeat check takes different text cards on the same background for the same picture
- [x] `nl.help()` and `niveuler help TOPIC`: eleven topics, each line read from the code's own docstrings
- [x] Stills that move: `theme still_motion="push"`, a smooth 6% push-in (opt-in; presets leave stills held)
- [x] `fit="blur"`: other shapes shown whole over a soft copy of themselves; the instagram and youtube presets use it
- [x] The scan table leads with path, kind and date (the hash first made `print(lib)` unreadable)
- [x] Agents may read niveuler's own example media; the critic says plainly when a film is missing
- [x] The repeat check no longer mistakes title cards, or two moments of one clip, for repeats
- [x] `nl.strip(film)`: a finished film as a strip of timed frames, shown inline in Jupyter (a notebook needs to
      show its film, not describe it)
- [x] A worked notebook: `docs/notebooks/moonlight.ipynb` (The Met and Beethoven), and `moonlight.html` with the film
      playable at the top, one offline file (`scripts/build_notebooks.py`)
- [x] Cuts on the harmony when music has no beat (slow or free time): `snap("phrase")` follows chord changes (T14)
- [x] `trim_borders`: a plain black or white mount cut from stills, never a title card or a dark sky (T14)
- [x] `picture_fade`: a film fades up from black and down to it; the critic allows for the fade at the very end
- [x] Fonts by kind: `font="serif" | "sans" | "display" | "mono"`, the best installed face of that kind
- [x] Fixed: a title placed on a shot kept the shot's whole length; with `at=` or `seconds=` it now keeps its own
- [x] Example media worth watching: today's gradients prove the pipeline but sell nothing; generated scenes with
      motion, faces-free figures and colour, still made on the machine and free of anyone's rights
- [x] Newcomer run before tagging (QA 4.8): the built wheel in an empty environment, README word for word, the CLI,
      the MCP server, and the Moonlight notebook fetched from GitHub and run from scratch (done by Claude, who knew
      the changes, so not fully fresh eyes)

## 0.1.3 *Moonlight* (released 2026-12-29): one large release

The user decided on 2026-12-27 to stop making versions for small changes: 0.1.3 batches a lot of work, and sound
is one part of it. No release until the whole list is in (or the user says what to drop).

### Sound

Decided on 2026-12-27. niveuler's sound has been stereo only, with no pan, effects or tracks.
0.1.3 makes it a mixer that people, scripts and agents drive in code, in any channel layout, and that checks its
own result.

- [x] Channel layouts end to end: mono, stereo, quad (4.0), 5.1 and 7.1, carried through reading, mixing, metering,
      limiting and writing; `set_theme(channels="5.1")` and a `"cinema"` preset
- [x] Surround delivery: AAC 5.1 in MP4, multichannel WAV and FLAC (D63); AC-3 and E-AC-3 with their dialogue
      and downmix levels set to the mix, and a stereo fold-down for destinations that play stereo only (D69)
- [x] Tracks with volume, pan, mute, solo and fades; automation (volume and pan keyframes over time); buses for
      dialogue, music, SFX and the master; each bus exported as a stem
- [x] Surround panning by angle round the listener, and sources that move; SFX placed in space ("a door, rear
      left, at 12.4 s")
- [x] Effects on any track or bus: EQ (high and low cuts, shelves, bands), compressor, gate, de-esser, reverb,
      delay, each with named settings for people who do not know the knobs ("voice clarity", "small room") (D66)
- [x] The critic for multichannel sound: loudness over every channel (ITU BS.1770 weights, LFE left out), the
      stereo fold-down (does a TV's downmix cancel anything), phase, silent channels, the LFE level (D70); and
      the mixer keeps the fold-down under the ceiling (`protect_fold_down`)
- [x] SFX made by models, opt-in through `nl.models`: `nl.sfx.generate` (ElevenLabs, Stable Audio 2.5 / 2.0 and 3.0,
      or a local server speaking niveuler's small protocol for Stable Audio Open and others) and `nl.sfx.foley`
      from a shot's own picture (MMAudio, ThinkSound ... on a local server); cached, placed by the hit, model and
      licence in the events and credits; non-commercial licences said first (D71)
- [ ] Try `nl.sfx.generate` against a real service and a real local model (tested so far against imitations)
- [x] Spatial (stretch): first-order Ambisonics (AmbiX, ACN/SN3D) from any speaker mix or one sound at any
      direction and height, written as an unlabelled 4-channel WAV; a binaural render for headphones from a
      spherical-head model (Brown and Duda); `nl.spatial` (D72)
- [x] A showcase notebook, as Moonlight was for 0.1.2: `docs/notebooks/room.ipynb` (*A room of sound*), a 5.1 film
      from niveuler's own examples with three made sounds placed and moving round the room, a scope frame and a
      warm print look, the critic's speaker table, and four deliveries (AC-3, a stereo reel, binaural, AmbiX); its
      build found the recipe's scope bars leaving a thin strip on a vertical reel, now fixed
- [x] Colour looks by name (warm film, teal and orange, bleach bypass, cool night, golden hour, faded, matte, vivid,
      black and white, noir, sepia) with exposure, contrast, saturation, warmth, tint and strength; a before and
      after preview
- [x] Custom .cube LUTs (3D and 1D, read and checked here): a creative LUT on the whole cut, a camera's log LUT on
      its own shots; any grade saved as a .cube for Resolve, Premiere or Final Cut, and beside an .otio export
- [x] Letterbox to any shape (2.39, 1.85, 2:1, 4:3 ...), under the titles
- [x] Recipes: film, trailer, documentary, noir, vintage, music video, night, golden; each sets a look, bars,
      fades, still motion and voice effects, on top of a destination
- Not in 0.1.3: HDR and wide-gamut delivery, film grain and halation, motion blur

### Fonts: your own and Google Fonts

Asked for on 2026-12-28 ("fonts from Google Fonts and other fonts the user can provide"). Decided in D68.

- [x] Your own fonts: `nl.fonts.add(file or folder, keep=)`, WOFF and WOFF2 web fonts, variable fonts as a real
      Regular and Bold (installed variable fonts get their Bold on demand); `nl.fonts.forget`; `niveuler fonts`
- [x] Google Fonts: `nl.fonts.google(family, weights=, italic=)`, fetched once with its licence and source, then used
      by name in titles, the theme and saved timelines; agents may name it but never fetch
- [x] Tried against the real service (2026-12-28): Playfair Display fetched, licensed, drawn bold (D68)

### Fixes and release work

- [x] The README's first cut prints two "look" items (its title crosses a cut; the portrait fills 38% of the
      frame): show a first cut that comes out with nothing to look at
- [x] Every common audio format, as output: WAV, FLAC, ALAC, AIFF, MP3, AAC / M4A and Opus, for mixes and
      sound-only exports (reading already covers about 35 audio formats)
- [x] Narration as a first-class track: a voice file over any shots, the song ducked under it, subtitles from it,
      and J/L cuts (sound leading or trailing the picture)
- [x] A longer example song (or `nl.example("song", seconds=...)`): the 16 s one cannot score a 60 s film
- [x] The critic counts shots by the cuts it can see: slow dissolves between dark pictures go uncounted (T14: 7 of 12)
- [ ] conda-forge accepted; the conda badges and recipe in the repo follow
- [ ] A newcomer run before tagging (QA 4.8)

### Made with itself, shapes and formats

A 60-second explainer cut with niveuler, and every gap it shows fixed in the library.

- [ ] *(The maintainer makes this one by hand, 2026-12-28.)* The explainer: 16:9 for GitHub and YouTube, 9:16 for Instagram and Shorts, from one timeline; built only from
      `nl.example` media and real commands with their real output, so anyone can rebuild it (`promo/explainer/`)
- [x] Terminals that type and scroll in a film (photos now push in: see below)
      (the critic flagged every held card in the explainer's first render)
- [x] A fast low-resolution draft render, to see a cut before the full render
- [x] Reframing for vertical: keep the important part of a 16:9 picture (a terminal, a face) when cutting to 9:16,
      instead of a centre crop
- [x] Title safe areas per platform (Instagram, Shorts and YouTube cover parts of the frame)
- [x] Any size, like a design tool: custom width x height in pixels from Python and the CLI (`--size 1080x1350`),
      plus named sizes: 1:1 and 4:5 posts, 9:16 stories and Shorts, 16:9, 21:9, 4:3, YouTube thumbnail, and the
      common LinkedIn, X, TikTok and Facebook shapes, each with its frame rate, safe area and fit
- [x] (D76; animated WebP needs an FFmpeg with libwebp) Every film format a platform accepts, as output: WebM (VP9 / AV1), HEVC and AV1 in MP4, ProRes and DNxHR in
      MOV, animated GIF and WebP, alongside today's .mov, .mp4, .m4v and .mkv; reading already covers all of
      YouTube's accepted formats and more
- [x] Export settings as a choice, so no one has to finish in another editor: shape (aspect ratio or exact
      pixels), frame rate, video format and codec, audio format and quality, each with the destination's
      recommended default so beginners answer nothing; the same choices in Python, the CLI and the agent tools
- [ ] Try `nl.models` against one cloud model; move it out of Experimental when it holds (D55)
- [ ] Try the Canva connector against the real service
- [x] Documentation laid out as Python's (D65): tutorial, how-to guides, setup and usage, library reference from the
      docstrings, glossary, what's new, index and search, built with Sphinx; every example runs in the tests
- [ ] Publish the docs as a site (GitHub Pages)
- [x] `nl.help(open=True)`: the guide shipped inside the package, one offline HTML file with inline CSS and JS,
      every feature with what it does, an example and its options, generated from the code (text help is done)

## 0.1.4 *Indo-Gothic* (released 2026-12-30): one large release

Where it stands: every Must item is built and tested, and a missing input file is now a clear
`FileNotFoundError`. Everything else that was planned moved to the next version on 2026-12-30, by the
maintainer's choice; it is listed there. 0.1.4 was judged by its tests, a three-reviewer code review and its film,
not by the theme-blind test set planned for it, which moved with the rest.

Its name is *Indo-Gothic*, after its theme, kept from the planning on purpose so nothing was tuned to flatter one
demo: the Indo-Gothic architecture of Bombay. The notebook led only
to fixes logged as found by it (CHANGELOG, Fixed). As with
0.1.3, one release with no versions in between, and nothing released without the maintainer's go.

The plan was read before building by AI personas: an outside engineering reviewer, a creative, and six voices for
craft traditions (anime and manga, European auteur cinema, NYFA and Los Angeles, Broadway, Marathi cinema, Marathi
sangeet natak). They are fictional, written for inspiration; none is a real person or speaks for a real
organisation, and no organisation named took part or endorses niveuler. What each asked for is in
[CRAFT_REVIEWS](CRAFT_REVIEWS.md). The maintainer chose to take all of it into 0.1.4. It is the
largest release so far, so the tiers matter: a slip drops "could" items, never quality, and nothing ships half done.

### How 0.1.4 is judged

- [x] Must, should and could

### Must: trust

- [x] Same inputs, same film: the same material and choices give the same film frame for frame, on any machine
      within stated tolerances; variety comes only from a seed the person sees, printed in the notes and manifest
- [x] Nothing changes that was not asked for: no automatic grade, stabilisation, sky, depth move, trim of "dead air"
      or time-stretch; every change is in a plan, and the manifest marks edits that alter what was filmed
- [x] What is not real is disclosed in the film: `tl.disclose()` adds an end card listing generated sound, altered
      pictures and restoration, as well as the manifest
- [x] Frame-accurate: times given and nudged in frames, or in seconds+koma at a sheet's rate (`tl.nudge(cut,
      frames=-2)`), stored as frames, never drifting a frame from float seconds
- [x] The critic objects and never forbids: any note silenced with a reason (`tl.accept(note, "why")`), kept in the
      timeline and manifest
- [x] Notes ranked, short, with measurable reasons ("camera motion is still 40% of its
      peak", never "the feeling has not landed"), each naming the tradition its rule comes from
- [x] Cleanups show what they took away (a "removed" stem to listen to) and are tested on drones, harmonium,
      breaths, consonants and applause
- [x] Dynamics kept: a quiet film or a live hall is not pushed to a platform loudness unless asked; the critic
      notes what a loudness target would do to attacks and soft passages

### Must: editing

- [x] Edit verbs: `remove`, `move`, `trim`, `split`, `replace`, `swap`, `insert`; each leaves a note, and song timing,
      titles, cues and dissolves follow or are reported
- [x] `tl.diff(other)` as a table and as notes an editor can paste into an email
- [x] Versions with lineage: `tl.save()` names versions (`trip_v013_2026-12-29`), records the parent, and gives the
      change list between any two
- [x] An `edit_cut` agent tool (a saved timeline and changes give a new timeline, the diff and a fresh review) and a
      tool that renders a draft through a plan, so an agent can propose, look, critique and revise
- [x] A shot cache with fingerprints, after measuring a render: a changed shot re-renders in seconds
      (done as: the lossless pieces of a cut over 24 shots are cached; a shorter cut is one graph and renders
      whole; the finished film's encode and check are never cached; numbers in docs/howto/export.md)
- [x] Cut by transcript words: `tl.cut_words(transcript, keep=..., protect_pauses=True)`; breaths and pauses in the
      word table; a removed pause over a threshold is named in a note
- [x] Timecode and frame rates: source timecode, reel and camera read by `nl.scan`; `src_in=`/`src_out=` in
      timecode; 23.976, 24, 25, 29.97 drop-frame and 30 kept apart, refused when mixed without a stated conform
      (done as: placing by timecode at another rate is refused; a clip added by seconds at another rate gets a
      note once, not a refusal, which would break every cut that mixes rates; `tl.conform = "resample"`)

### Must: round trips

- [x] OTIO import: a cut from Resolve, Premiere or Avid comes in as a timeline, and anything niveuler cannot carry
      is a loud, blocking note, never dropped silently
- [x] Export carries everything it can (layers, J and L cuts, speed, markers), and refuses or warns for the rest
      (a niveuler cut has no speed changes, so there is none to carry)
- [x] CMX3600 EDL (`tl.to_edl`)
- [x] Handles: extra frames either side of each shot for an online conform or media consolidation

### Must: foundations

The deeper fixes the 0.1.3 code review left (listed under "Engineering left by the 0.1.3 code review" below):

- [x] `Timeline.load` shares the builders' checks; every path an agent gives is checked in one pass, one exception
- [x] A plan carries the theme it was made under
- [x] One codec table for films and sound files alike (`_codec.py`; picture codecs keep theirs in `effects`)
- [x] `timeline.py` split by job: loading in `_load.py`, review in `_review.py`, export in `_export.py`, OTIO in
      `_otio.py`, the edit verbs in `_edit.py`; `Timeline` keeps every method as a thin, documented door
- [x] `scripts/check.sh` runs what CI runs before every push (`--fast` for the quick tier)
- [x] A fast tier in CI, so a red CI is never missed again
- [x] Notes as data (a kind and its words), not strings matched by wording
- [x] The critic's dissolve thresholds in `Rules`
- [x] The critic told where the cut's own dissolves are, so it need not guess them
- [x] Fewer decodes in `review`, one probe per source, a peak correction that re-limits
- [x] The small shared helpers (keyframe checks, the ebur128 parser, title positions); binaural with one forward
      FFT per block; shared frames for smart fit and `repeats`; stems scaled when written
      (done, except the shared frames for smart fit and `repeats`, which sample different times: moved to 0.1.5)

### Must: layers

- [x] Any number of named sound tracks (`tl.track("ambience", ...)`), each with volume, pan, effects, mute, solo
      and automation; an `audience` track kind that cleanup and ducking leave alone
- [x] More than one song, in sequence or overlapping, with a crossfade on a harmony change (on a cycle's end comes with cycles, below)
- [x] Picture layers (`tl.layer(...)`) with position, scale, crop, rotation, opacity and keyframes
- [x] Blend modes normal, screen, add, multiply, lighten, darken, overlay, soft light, difference, in 16-bit colour
- [x] The rule "effects only add light" becomes "nothing changes what was filmed without a manifest entry", so
      passes that take light away (a vignette, a shadow level) are allowed and recorded
- [x] The critic notes a layer outside the frame, over a title or the safe area, and a blend that crushes or clips;
      OTIO export carries layers as tracks

### Must: time that follows the music and the performer

- [x] A changing tempo followed (from Later): beats per section, laya that speeds up, rubato
- [x] A tempo map that follows the voice (`analyze(..., follow="voice")`), so a cut never lands inside a taan or a
      sung line, only on its landing
- [x] Cycles, not only beats: `analyze(..., system="hindustani")` gives one row per avartan with sam, khali, matra
      count and laya, with its confidence; below a threshold it asks ("16 matras at 0.92: teentaal?"), and it never
      names a raga or tala it is unsure of; `snap="sam"`, `snap="khali"`
- [x] Alaap and other music with no pulse cut on held notes after a resolution (`snap="nyas"`), never at even
      intervals because no beat was found
- [x] Tihais found, and the third landing treated as the strongest cut; no title or dissolve across one unless asked
- [x] Endings: `tl.end(on="cadence")` on a resolving chord, or on the sam and the return to the tonic, with the tail
      over black

### Should: pictures with depth and Blender

- [x] A shared Blender scene base: each recipe (`nl.scene.title`, `nl.scene.drawing`) prints camera, light,
      objects and the Blender it needs, with a cache key; Eevee, one render at a time; checked without Blender in
      CI, a minimum version pinned. (Still to come: a general `nl.scene(recipe)` and a nightly render job.)
- [x] 3D titles on the scene base, lit with the scene (behind the subject waits for masks)
- [x] Photographs drawn in ink, then turned real (`nl.scene.drawing`: outlines, one line, a silhouette), traced
      with no model
- [x] The 0.1.4 demo notebook uses Blender, which Moonlight did not: stone titles and three drawings

### Every example runs for a newcomer

- [x] A missing input file is a clear `FileNotFoundError`

### Name and notebook

- [x] 0.1.4's name and a demo notebook on its theme: *Indo-Gothic*, the Gothic Revival buildings of Bombay

Not planned for 0.1.4: following objects, stabilisation, reframing, models on MLX and CUDA beyond masks and depth,
and text to speech (`niveuler[voice]`, under Later).

## 0.1.5 *Holmes*: hardening and every open issue at minimum viable size

Planned 2026-12-30 from an outside review and the open issues #5 to #22. Done: the hardening list (agent limits,
hard links, process trees, HDR refusal, theme blocks per thread, strict typing of the new modules), each issue at
its smallest useful size (see the release notes and `docs/project/CLOSE_OUT_0.1.5.md` for what each still lacks),
CI on Linux, macOS and Windows with pinned FFmpeg 8.1 and Blender 5.3.1, OpenTimelineIO time effects, a stall
watchdog for Blender and its GPU backend, an experimental stage for flat illustrated scenes in Blender
(`nl.scene.stage`), and the release film, a Sherlock Holmes film, made with 0.1.5 itself. The items below were carried in from 0.1.4; what each issue
still lacks is listed in its row of the close-out page.

## 0.1.6: planned (decided 2027-01-01)

Two items are already decided. The rest of 0.1.6, its name and its theme come at its own planning.

### How strong is this computer: `niveuler bench`

A benchmark that says how well this machine handles each kind of work, and how long a job will take on it before it
starts. It builds on compute step 1 below ("plans state the time and memory a job will take") and gives it measured
numbers instead of guesses.

- [ ] Short fixed workloads, one per kind of work, each a few seconds to a minute:
      - picture: decode, scale, layers composited with blend modes, blur, a grade, at 1080p and 4K;
      - encode: H.264, HEVC and AV1 in software, and the hardware encoders this machine has (VideoToolbox, NVENC,
        Quick Sync);
      - sound: a multitrack mix, loudness and true peak, a binaural render, denoise;
      - Blender: one small scene, a frame in Eevee and a frame in Cycles, on the GPU backend Blender chooses (or
        `NIVEULER_BLENDER_GPU`), when Blender is installed;
      - models, when installed: transcription, in seconds per minute of speech.
- [ ] Each result as a figure a person can use (frames per second, seconds per frame, real time multiple) and as a
      score against a fixed reference machine, so two machines can be compared.
- [ ] Measured properly: a warm-up run first, then three runs, the median with its spread; the chip's temperature
      and any throttling recorded, since a hot laptop is slower.
- [ ] Used by plans: a plan estimates its render time and memory from this machine's figures ("about 4 minutes and
      9 GB here"), and says how it got the number. `niveuler doctor` shows the last benchmark's date and figures.
- [ ] Honest about its error: before it ships, its estimates are checked against real renders of the release film
      and the notebooks, and the release notes say how far off they were.
- [ ] Private: results are saved on this machine as JSON and never sent anywhere.
- [ ] A Python way to run it (`nl.bench()`), as well as the command, so it works in a notebook; and a Python
      `nl.doctor()` beside `niveuler doctor`, which people try in notebooks.

### Agent comparison: niveuler or raw FFmpeg

A pre-registered test of what an AI agent spends making the same 15-second film with niveuler and with only FFmpeg:
tokens, time, CPU, memory, GPU, disk and energy, the measured time and space complexity of each pipeline, and an
independent checker of the films. The plan is `bench/agent-comparison/PLAN.md` on the `agent-comparison` branch.

- [ ] Build the harness (the shared asset pack, the runner, the checker and the analysis notebook), then run it with
      0.1.6 and publish the results, whichever way they go.

## Moved from 0.1.4

These 62 items were planned for 0.1.4 and moved here on 2026-12-30, by the maintainer's choice, when 0.1.4 was
released with its Must items done. The next version's own plan decides which of them it keeps.

### How a release is judged

- [ ] A fixed test set that knows nothing about the theme: 40 to 60 public-domain or openly licensed clips, photos
      and sounds chosen for difficulty (backlit faces, hair against sky, crowds, animals, water, night, shaky
      portrait phone video, text in frame, wind on a voice), and from more than one tradition: a sung voice with
      harmonium and tabla, an unaccompanied alaap, a live hall with applause, an archival transfer, Devanagari in
      the frame, a stage performance, drawn animation; sources and licences recorded
- [ ] Pass criteria for each feature written before it is built, measured on the whole set before and after
- [ ] Reference frames for each visual feature at fixed times, compared by SSIM within a stated tolerance
- [ ] Reviewers who have not seen the theme, from the craft traditions above, check each feature on the test set

### Should: the craft of a cut

- [ ] Breath and duration: `tl.hold(shot, until="spent")` proposes a cut when movement, light and sound inside the
      shot die down; `tl.breathe()`; `tl.rhythm()` draws shot lengths against the music's energy, per act; long
      takes are never flagged as too long unless asked
- [ ] Ma: a declared hold (`tl.hold(shot, koma=48)`) the critic recognises and leaves alone
- [ ] Sound that leads: proposed J and L cuts, `tl.prelap()`; chosen silence as room tone; `tl.cut_sound(to=
      "silence")`; silence a few frames before an impact; a note when music covers the whole film
- [ ] Montage as collision: an "illustration" note when picture and music always agree, `snap="against"`, and
      `tl.kuleshov(shot, neighbours=[...])`
- [ ] Transitions proposed, never chosen: `transition="motivated"` gives a list with a reason for each cut, applied
      only when accepted
- [ ] Titles with restraint: on a held note, in the frame's empty part, off the film's peak
- [ ] Cutting the music to the picture: drop a bar, extend a phrase, crossfaded on the harmony or the cycle
- [ ] Named sound moves: a drop-out before the swell, a rising drone, all but one sound ducked
- [ ] Speed (`speed=`, ramps, `freeze=`, `reverse=`), timed to the music, sound kept in pitch or muted, with a
      note; never applied to a performance unasked
- [ ] Sound cleanup with no model (denoise, wind), showing what it removed
- [ ] A colour story: a strip of each shot's colour, `tl.grade(arc=[...])`, the shot that breaks the palette named
- [ ] Match cuts: `lib.nl.rhymes(shot)`, shots that share a shape, a movement or a colour mass
- [ ] Page turns: `tl.reveal(shot)` shortens the shots before a reveal and holds it
- [ ] The intensity curve: a drawn line of the film's intensity that niveuler follows in shots, pace, silences,
      music level and colour, saying where the footage cannot reach it

### Should: the performance

- [ ] Cues anchored to a word, a breath, a downbeat or the sam (`tl.cue("title out", on=tl.word("forgive"),
      frames=-3)`), which move when the edit moves them; `tl.cue_sheet()` prints the prompt book
- [ ] Light as a state across shots, faded over a count (`tl.look_state("night", from_=cue, fade="8 count")`)
- [ ] A pada inside spoken drama (`tl.pada()`): music between dialogue, treated as each
- [ ] Renditions: once-more repeats the critic knows were wanted; the same piece from two nights aligned
      (`nl.sound.align`) and woven line by line, the manifest saying which night each line came from
- [ ] Acts, intervals, curtain calls and chapters; never a cut into a bow; applause never flagged as noise;
      chapter markers in the delivered file; long nights rendered through the cache
- [ ] Multicam: `nl.multicam([wide, mid, close], sync="audio")`, angles changing over one continuous sound that is
      never edited; the accompanists never cropped out as background
- [ ] Takes side by side by transcript (`nl.takes(folder, script=...)`) for a person to choose; no "best take" by
      a score
- [ ] Jugalbandi: `tl.answer(voice_shots, instrument_shots)` cuts to whoever is sounding
- [ ] A performance-integrity report for each performer: lines cut inside, pauses shortened, takes joined mid-line
- [ ] Self-tapes: `nl.selftape()` and checks (reader louder than the actor, room echo, eye-line, length)
- [ ] Call the film like a show: every event a cue with a standby, and each review returned as a stage manager's
      show report

### Should: the pipeline

- [ ] Selects and stringouts: ranges inside clips with ratings and tags (`lib.nl.select(...)`), `stringout(by=)`
- [ ] Sync by waveform: `nl.sync(video_folder, audio_folder)`, with a report of what did not match
- [ ] Turnovers: `tl.turnover("color", handles=12)` and for sound (WAVs with handles, a guide track, a change list);
      stems with M&E (`mne=True`) and textless versions
- [ ] Client notes: `tl.notes_import("client_v3.csv")`, each note open, addressed or declined with a reason
- [ ] Delivery to a spec: `tl.deliver(spec=...)` with slate, bars and tone, black, textless, captions and a QC sheet
- [ ] A music cue sheet (`tl.cue_sheet(kind="music")`)
- [ ] Captions checked (reading rate, line length, minimum time, never across a cut), WebVTT and SCC
- [ ] A/B openers (`tl.variants(open=[...])`) and a note on an empty first three seconds
- [ ] `niveuler dailies ./day03 --to resolve`: synced clips, proxies, bins by scene and tag, transcripts and a selects
      stringout ready in the morning, with a log of what failed

### Should: the plan as a sheet, and the vow

- [ ] The konte and timesheet as source of truth: `tl.konte()` prints each cut as a row (number, thumbnail, camera,
      action, sound, seconds+koma); `nl.from_konte("konte.csv")` builds the film from a sheet a person or an agent
      wrote; one changed cell re-renders one cut
- [ ] The vow: `nl.vow("no generated sound", "no shot under 4 s", ...)` binds every builder, agent tool and recipe;
      the critic polices it; the manifest certifies the film kept it or lists each break with its reason; vows
      saved, named and shared

### Should: words and scripts

- [ ] Two-script subtitles (`langs=["mr","en"], stack=True`): Marathi above, English below, matched visual weight,
      line breaks that never split a conjunct or strand a matra, Marathi names never romanised unasked
- [ ] Mixed Marathi-English speech transcribed as spoken
- [ ] Verses timed by tapping (`tl.verses("text.txt", sync="tap")`), broken by verse line, held until the singer
      resolves, never over a face; sung text never presented from machine transcription as the text

### Should: the archive

- [ ] Restoration recorded as restoration: speed and tonic correction for transfers (`nl.archive.pitch`), gentle
      denoise that keeps drones and organ; nothing invented (no colourising, no made-up frequencies) unasked and
      undisclosed
- [ ] Photographs: captions and dates off the image like a museum label, provenance fields (date, transfer,
      holder), `order="year"` from captions when there is no EXIF, no glossy "cinematic" look on old prints
- [ ] Consent: a consent column in the media table; the critic notes a face without consent in an export

### Should: foreground and background

- [ ] Masks without a model: luma and colour keys, shapes with soft edges, keyframed, a mask from a still
- [ ] Subject masks from a model on ONNX Runtime with the best engine per machine (its own CPU engine, OpenVINO,
      Core ML, CUDA, MIGraphX), low resolution with edges refined at full size, INT8 only where it passes the test
      set; candidates BiRefNet (MIT), MODNet (Apache-2.0), SAM 2.1 (Apache-2.0) when the person points; downloaded
      only with the person's go; each export's licence checked against its source weights
- [ ] A benchmark first (three models, each engine, the test set: edges, flicker, seconds per frame), and engines
      measured against each other within a tolerance
- [ ] What masks are for: a title behind the subject, a background blurred, replaced or graded apart, a selective
      grade, a double exposure inside a silhouette (`tl.double_exposure(a, b)`)
- [ ] Masks cached and recorded in the manifest (model, version, engine, precision, licence; the licence also in
      the credits); smart crop never cuts off hands or accompanists

### Should: pictures with depth and Blender

- [ ] The multiplane (BOOK): foreground levels of a still cut with shape masks and slid faster than the
      background (`tl.book(shot, levels=[...], speeds=[...])`): parallax with no model
- [ ] Camera slides across a still in whole-pixel steps, on twos when asked, with named slow-in and slow-out
      (`tl.slide(shot, path=[...], koma=72, on=2, tame=(12, 8))`), so brushwork never shimmers; `pan`, `pull` and a
      focus point work the same way; artworks get no motion by default
- [ ] Compositing passes: diffusion on highlights, a para gradient, a shadow level; flare only when tied to a light
      in the picture and moving with the camera; never laid across a whole film by a recipe
- [ ] Photos with depth (2.5D) on the scene base, from a depth model (Depth Anything V2 Small, Apache-2.0, to
      check), small moves that never tear

### Could

- [ ] The gallery walk on the scene base, only where the pictures stay whole and unprojected (four of six craft
      reviews found it turns pictures into props; the multiplane goes into the picture instead)
- [ ] Compute step 1: `niveuler doctor` reports GPUs, cores and memory; drafts encode on the hardware; plans state
      time and memory once profiling has real numbers

### Every example runs for a newcomer

- [ ] Example clips with speech and with Hindustani music, a graded pair and a short finished film, so every
      README and tutorial line runs as written
- [ ] The "Sound for every room" example says how to deliver at the cinema theme's 24 fps
- [ ] `niveuler doctor` says, feature by feature, which features this machine can run and what is missing
- [ ] The documentation site published (GitHub Pages), so the README can get shorter

### Open to others

- [ ] Good-first issues for layers, blend modes, Blender recipes and test-set clips

## Later

- [ ] FCPXML export (OTIO import is in 0.1.4)
- [ ] Resolve adapter: conform, render and read back through Resolve's scripting (today it is only detected)
- [ ] Source plugins, off by default: yt-dlp and others into `incoming/` only, with source and licence recorded (today yt-dlp is only detected)
- [ ] Dates from file names, for screenshots and chat images
- [ ] VFX recipes: named, versioned effects recorded in the manifest, so every effect can be rebuilt
- [ ] Bridges to other editors (`video-use` and similar): import their edit, then verify, critique and protect
- [ ] Stabilisation (needs an FFmpeg with vidstab); grouping by place
- [ ] Perceptual duplicate finder; labels that survive rescans
- [ ] Visual regression tests; a performance budget in CI (see QA.md, "Not covered yet")
- [ ] Text to speech, for narration with a computer voice (asked for 2026-12-28; a first optional extra,
      `niveuler[voice]`):
      - `nl.speak(text, voice=...)` returns a plan for a recording, cached; `tl.narrate` places it as it places a
        recorded voice, and captions come from the text itself, with no transcription.
      - Open models by default, so a film sounds the same on any machine and may be used commercially: Kokoro
        (Apache-2.0), MeloTTS (MIT), Piper (MIT engine; each voice has its own licence), Parler-TTS (Apache-2.0).
        Models are downloaded only with the person's go, as `nl.models` does.
      - The system's own voices as an option (`voice="apple:Kyoko"` on a Mac, Windows voices likewise): many
        accents and languages, free, no download. Their licences allow personal, non-commercial use only (check
        the current terms when building), so a system voice is used only after an explicit warning saying so,
        which the person must accept each time, and the licence is written into the credits and the manifest.
      - Cloud voices with the person's own key, as sound effects work.
      - Every voice's model and licence in the credits; a non-commercial voice warned about first, as with sounds
        made by models.
      - No cloning of a real person's voice. At most one's own voice, behind an explicit flag stating consent.
      - A note in the manifest that the voice is synthetic, since YouTube and others ask for synthetic voices to
        be labelled.
      - Languages: English and Japanese are well covered. Marathi needs a proper search for a good voice that may
        be used commercially (AI4Bharat's Indic voices: check licences; Meta's MMS-TTS covers it but is
        non-commercial; espeak-ng covers it but sounds robotic).

### Engineering left by the 0.1.3 code review (2026-12-29)

Four reviewers read 0.1.3 for reuse, simplicity, efficiency and depth. The small fixes went into 0.1.3; these
change shared machinery, so they wait for a release of their own:

- `Timeline.load` re-checks cues, voices and the grade by hand; it should go through the builders (`sound`,
  `narrate`, `grade`), and gate every path an agent gives in one pass, with one exception type.
- A plan should carry the theme it was made under, so `export` needs no wrapper and a plan applied later renders
  as planned.
- One codec table (containers, rates, lossy, widest layout, arguments) for films and sound files alike;
  `audio.FORMAT_MAX`, `_render.audio_args` and `audio._codec_args` overlap today.
- Notes as data (a kind and its words), not strings matched by wording.
- The critic's dissolve thresholds into `Rules`, or told where the cut's own dissolves and fades are, as `check`
  is told its cuts.
- Fewer decodes in `review` (one picture pass, one sound pass with `asplit`); binaural with one forward FFT per
  block; a peak correction that re-limits instead of remixing; one probe per source; shared frames for smart fit
  and `repeats`; stems scaled when written, not copied.
- Small helpers: keyframe checks (pan, volume, automation), the ebur128 summary parser, title positions shared
  by the theme and the timeline.

### Release names (from 0.1.3, decided 2026-12-29)

Each release has a name, chosen by the maintainer, and its demo notebook is made on that theme. 0.1.3 is
*Moonlight*: Beethoven's sonata over moonlit paintings. 0.1.4's name and notebook are still to be chosen. Earlier
notebooks stay and are rebuilt with each release, so every name keeps showing what the library can do.

### After 0.1.3: compute, then VFX (agreed 2026-12-28, in this order)

The guard for both: *a film is waiting; niveuler finds it.* Compute makes the core faster before it enables heavy
features, and VFX serves finding the film (a subject cut out to put a title behind them), not turning niveuler into
a compositor. The rule for compute: the same result on any hardware, only faster; where a Mac and a CUDA machine
differ, the tests say exactly where.

1. [ ] Compute detection and hardware drafts:
       - `niveuler doctor` reports Apple Silicon (Metal/MLX), NVIDIA (CUDA), AMD or Intel GPUs, the CPU cores and
         the memory.
       - Drafts encode on the hardware (VideoToolbox, NVENC; often 3 to 10 times faster). Final masters keep the
         software encoder unless chosen, because hardware encoders look slightly worse at the same bitrate.
       - Plans state the time and memory a job will take before it runs ("about 4 minutes and 9 GB"), and job
         sizes follow the memory there is: one heavy job at a time, with heat watched.
2. [ ] Models on MLX and CUDA: transcription, Foley and sound-effect models, face and shot scoring.
3. [ ] Masks and tracking (subject masks, keys and shapes move into 0.1.4): cutting out a subject (a SAM-style model on MLX or CUDA) for titles behind people,
       selective grades and cut-out shots; stabilisation and reframing on the same footing.
4. [ ] CGI through Blender: text and objects composited into real footage, rendered on whatever GPU there is,
       built on the Blender light effects and on the VFX recipes above.

Faster renders (asked for 2026-12-29): rendering is the slowest step of every build, and of every review round.
Measure before changing anything; the order below is a guess until the profile says otherwise.

0. [ ] Measure a render: time each part of the filter graph (decoding stills, scaling, blur fill, push-in,
       titles, dissolves, encoding), shot by shot, so the slowest part is known, not guessed.
1. [ ] Shrink stills once before they move: a 4000-pixel painting scaled to about 1.5 times the frame before its
       push-in, instead of decoding and scaling the full image 25 times a second.
2. [ ] Compute static parts once: a still's blurred fill made once per shot, not blurred again on every frame.
3. [ ] Encoder presets that follow `quality` (high: x264 slow, standard: medium, small: fast), and hardware
       encoders (VideoToolbox, NVENC) for drafts, and for masters when chosen.
4. [ ] Reuse unchanged shots between builds: each shot's rendered piece kept under a fingerprint of its inputs
       (source, motion, titles, frame size); a changed label renders one shot again, and a dissolve only its
       overlap. This turns a review round from minutes into seconds.
5. [ ] Render pieces in parallel across cores, then join them, within memory and heat limits.
6. [ ] Share work between exports: one mix for the film, the reel, the post and the web film; only the pictures
       differ.
7. [ ] Proof renders (the editor's proxy workflow): the same aspect ratio at a lower resolution while a cut is
       taking shape (2K for a 4K or 8K film, a lower step for 1080p), then full settings once it is settled.
       Today's `draft=True` (640 pixels, fast) is the quickest tier; a proof sits between draft and master.
       - Everything that is placed (titles, safe areas, label sizes) is sized relative to the frame, so a proof
         looks like the master, only softer. The tests check that a proof and its master place every title in
         the same place.
       - The critic's picture checks (cuts, dissolves, black, freezes) give the same answers on a proof; fine
         detail (sharpness, text legibility at small sizes) is judged only on the master. Each review round runs
         on a proof; the final approval always runs on the full render.

Beside the compute steps (asked for 2026-12-29): local compute is the ideal, but few people can justify thousands
on a GPU, so heavy features must also be reachable without buying one.

- [ ] The notebooks run in Google Colab (and Kaggle): an "Open in Colab" badge on each, a first cell that installs
      niveuler and FFmpeg there, and the same outputs as on a laptop. Anyone can then try the heavy features on a
      free or rented GPU by the hour.
      - Colab's machines are shared and temporary: a notebook says where its files go, fetches only public media
        (as Moonlight does), and never asks for a person's own photos to be uploaded unless they choose to.
      - Colab's GPU (usually an NVIDIA T4) is the CUDA test bed for step 2, so the CUDA path is checked on real
        hardware, and the tests say where its results differ from a Mac's.
      - The CPU path still gives the same result on any laptop; Colab is a choice, never a requirement.
