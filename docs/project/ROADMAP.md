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

## 0.1.4 (planned, scope agreed 2026-12-29): one large release

Its name and demo notebook are still to be chosen, and the theme is kept from the planning on purpose, so nothing
is tuned to flatter one demo. Once it is known, the notebook may lead only to fixes logged as found by it. As with
0.1.3, one release with no versions in between, and nothing released without the maintainer's go.

The plan was revised after an outside review (2026-12-29) found the largest gap: a cut cannot be changed once made,
and an agent can propose a cut but never revise one. Editing comes first now; layers, masks and Blender build on it.

### How 0.1.4 is judged

- [ ] A fixed test set that knows nothing about the theme: 40 to 60 public-domain or openly licensed clips, photos
      and sounds chosen for difficulty (backlit faces, hair against sky, crowds, animals, water, night, shaky
      portrait phone video, text in frame, wind on a voice), with sources and licences recorded
- [ ] Pass criteria for each feature written before it is built, measured on the whole set before and after
- [ ] Reference frames for each visual feature at fixed times, compared by SSIM within a stated tolerance, so
      "looks right" is never the test (QA's "visual regression tests" gap closes)
- [ ] Reviewers who have not seen the theme check each feature on the test set before the notebook exists
- [ ] Must, should and could: a slip drops "could" items, never quality

### Must: trust (from a creative's review, 2026-12-29)

What would make an editor stop trusting niveuler, turned into rules every feature keeps:

- [ ] Nothing changes that was not asked for: no automatic grade, stabilisation, sky or depth move; every change
      is in a plan, and the manifest marks edits that alter what was filmed
- [ ] Frame-accurate: every time can be given and nudged in frames (`frames=`, `tl.nudge(cut, frames=-2)`), and a
      cut lands on the frame asked for
- [ ] The critic objects and never forbids: any note can be silenced with a reason (`tl.accept(note, "why")`),
      which is kept in the timeline and the manifest
- [ ] Notes ranked, the one that matters most first, short enough to read in thirty seconds
- [ ] Recipes leave room: the same material never comes out the same just because the recipe is; defaults differ
      from film to film where taste decides, and every choice can be overridden

### Must: editing

- [ ] Edit verbs on a timeline: `remove`, `move`, `trim`, `split`, `replace`, `swap`, `insert`; each leaves a note,
      and the cut stays valid (song timing, titles, cues and dissolves follow or are reported)
- [ ] `tl.diff(other)`: what changed between two cuts, shot by shot, as a table and in words
- [ ] An `edit_cut` agent tool: a saved timeline and a list of changes give a new timeline, the diff and a fresh
      `review()`, so an agent can propose, critique and revise; and a tool that renders a draft into its output
      folder through a plan, so an agent can look at what it made
- [ ] A shot cache with fingerprints: measure a render first, then re-render only what changed (a changed shot in
      seconds, not the whole film in minutes)

### Must: foundations

The deeper fixes the 0.1.3 code review left (listed under "Engineering left by the 0.1.3 code review" below):

- [ ] `Timeline.load` goes through the builders; every path an agent gives is checked in one pass, one exception
- [ ] A plan carries the theme it was made under
- [ ] One codec table for films and sound files alike
- [ ] Notes as data (a kind and its words), not strings matched by wording
- [ ] The critic's dissolve thresholds in `Rules`, or the critic told where the cut's own dissolves are
- [ ] Fewer decodes in `review`, one probe per source, a peak correction that re-limits, the small shared helpers

### Must: layers

- [ ] Any number of named sound tracks (`tl.track("ambience", gain_db=..., pan=...)`), each with volume, pan,
      effects, mute, solo and automation; `tl.sound(..., track=)`; stems, 5.1/7.1 and binaural follow them
- [ ] More than one song, in sequence or overlapping, with a crossfade (the crossfade helper from Later)
- [ ] Picture layers above the main row (`tl.layer(source, at=, seconds=)`), ordered, each with position, scale,
      crop, rotation, opacity and keyframes: picture-in-picture, split screens, a logo, a photo over video
- [ ] Blend modes normal, screen and multiply, in 16-bit colour, so blends neither band nor shift colour
- [ ] The critic notes a layer outside the frame and a layer over a title or the safe area; OTIO export carries
      layers as tracks

### Should: speed, cleanup and motion

- [ ] Speed: `tl.add(clip, speed=0.5)`, ramps by keyframe, `freeze=`, `reverse=`; sound kept in pitch or muted,
      with a note
- [ ] Sound cleanup with no model: denoise and wind settings in `nl.dsp` (FFmpeg's `afftdn`, and `arnndn` if its
      model files' licences allow), and the critic notes hiss or rumble it hears
- [ ] Cut by transcript words (from Later): `tl.cut_words(transcript, keep=...)`, built on the word table
      `speech.transcribe` already gives, so an agent edits words, not times
- [ ] Still motion: `pan`, `pull` (out) and a focus point from `nl.picture.focus`, beside `push` and `none`

### Should: the craft of a cut (from a creative's review, 2026-12-29)

Built on what niveuler already measures (beats, harmony changes, loudness, focus); no model needed:

- [ ] Breath: the critic notes a cut that leaves while the picture is still moving or the feeling has not landed
      ("cut 6 leaves while the light is still moving; hold 1.2 s"); `tl.breathe(shot, after=)` and `tl.rhythm()`,
      shot lengths drawn against the music's energy, to see where a film rushes and where it sags
- [ ] Sound that leads: proposed J and L cuts ("the sea in shot 5 could come in 14 frames early"), `tl.prelap()`;
      chosen silence as room tone, not digital black (`tl.silence(at=, seconds=)`), and the critic telling a
      chosen silence from a dropout
- [ ] Endings: `tl.end(on="cadence", hold_black=3)`: the last picture lands on the final resolving chord and the
      reverb plays out over black; the critic notes a picture that ends before the music resolves
- [ ] Motivated transitions: `transition="motivated"` picks each cut and says why (a dissolve where time passes, a
      hard cut on a chord change, a cut on action where motion continues), any of them overridden
- [ ] Titles with restraint: a title arrives on a held note, not on a cut, sits in the empty part of the frame
      (the reverse of `picture.focus`) and leaves before the film's peak, which the critic notes if covered

### Should: foreground and background

- [ ] Masks without a model: luma and colour keys (a green screen), shapes with soft edges, keyframed, a mask from
      a still image
- [ ] Subject masks from a model, run through ONNX Runtime with the best engine on each machine (its own CPU
      engine everywhere, OpenVINO on Intel, Core ML on a Mac, CUDA on NVIDIA, MIGraphX on AMD GPUs), at low
      resolution with edges refined at full size, threads per physical core, INT8 only where it passes the
      test set. Automatic matting candidates: BiRefNet (MIT), MODNet (Apache-2.0); SAM 2.1 (Apache-2.0) when the
      person points at the subject. Downloaded only with the person's go; each export's licence checked against
      its source weights
- [ ] A benchmark before choosing: three models on each engine, on the test set: edge quality, flicker between
      frames, seconds per frame
- [ ] Engines measured against each other: one mask fixture on CPU, Core ML and CUDA, with the per-pixel
      difference held within a tolerance in the tests, as the compute rule asks
- [ ] What masks are for: a title behind the subject, a background blurred, replaced or graded apart, a selective
      grade
- [ ] Masks cached and recorded in the manifest: model, version, engine, precision and the model's licence, which
      also goes in the credits

### Should: Blender

- [ ] A shared scene base: `nl.scene(recipe)` returns a plan with the camera path, lights, objects, the Blender
      version and a cache key; recorded in the manifest; Eevee, one render at a time, heat watched
- [ ] The gallery walk on it (`tl.gallery(...)`): photos hung as framed objects under spotlights and a camera
      walking past, from a folder or a list of shots
- [ ] Blender tested: a minimum version pinned, the recipe JSON tested without Blender in CI, and a manual or
      nightly job that renders the recipes
- [ ] The 0.1.4 demo notebook uses Blender, which Moonlight did not

### Could

- [ ] OTIO import (from Later), so a cut can go to Resolve and back; the base for "Bridges to other editors"
- [ ] Compute step 1: `niveuler doctor` reports Apple Silicon, NVIDIA, AMD or Intel GPUs, cores and memory; drafts
      encode on the hardware (VideoToolbox, NVENC); masters keep the software encoder

### Every example runs for a newcomer

- [ ] An example clip with speech, so `nl.subtitle` can be seen working
- [ ] An example graded pair and a short finished film, so the README's `drift` and `review` lines run as written
- [ ] A missing input file is a clear `FileNotFoundError`, not FFmpeg's bare message
- [ ] The "Sound for every room" example says how to deliver at the cinema theme's 24 fps
- [ ] `niveuler doctor` says, feature by feature, which 0.1.4 features this machine can run and what is missing
- [ ] The documentation site published (GitHub Pages) before 0.1.4 adds more, so the README can get shorter

### Open to others

- [ ] Good-first issues opened for layers, blend modes and Blender recipes, so contributors can join

### Name and notebook

- [ ] 0.1.4's name and a demo notebook on its theme; Moonlight rebuilt with 0.1.4

### Moved to 0.1.5 by the reviews

From the creative's review: a colour story across the film (`tl.grade(arc=[...])`, the critic naming the shot that
breaks the palette), match cuts (`lib.nl.rhymes(shot)`), named sound moves (a drop-out before the swell, a
rising drone) and speed timed to the music; and its dream, drawing the film's intensity as a curve that
niveuler follows, saying where the footage cannot reach it (the headline idea for 0.1.5). Photos with depth
(2.5D: a model, masks and Blender at once, the riskiest mix), 3D titles (on the scene base),
double exposure (needs masks and blends both working), the overlay, soft light, difference, lighten and darken
blends, the critic's crush and clip check for layers, and plans that state time and memory (once profiling has
real numbers). Not planned before 0.1.5 either: models on MLX and CUDA beyond masks, following objects,
stabilisation, reframing, and text to speech (`niveuler[voice]`, under Later).

## Later

- [ ] Follow a changing tempo: beats per section, not one tempo per song (D50 notes the change; it does not yet follow it)
- [ ] FCPXML export (OTIO import moved to 0.1.4)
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
