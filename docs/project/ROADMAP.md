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

Its name and demo notebook are still to be chosen (see "Release names" below). As with 0.1.3, one release with no
versions in between, and nothing released without the maintainer's go.

### Foundations

The deeper fixes the 0.1.3 code review left (listed under "Engineering left by the 0.1.3 code review" below), first,
because the rest builds on them. Nothing a user sees changes:

- [ ] `Timeline.load` goes through the builders (`sound`, `narrate`, `grade`); every path an agent gives is checked
      in one pass, with one exception type
- [ ] A plan carries the theme it was made under, so a plan applied later renders as planned, and `export` needs
      no wrapper
- [ ] One codec table for films and sound files alike
- [ ] Notes as data (a kind and its words), not strings matched by wording
- [ ] The critic's dissolve thresholds in `Rules`, or the critic told where the cut's own dissolves are
- [ ] Fewer decodes in `review`, one probe per source, a peak correction that re-limits instead of remixing, and
      the small shared helpers

### Layers: sound and picture (asked for 2026-12-29)

Today a cut is one row of shots with titles over it, and four fixed sound tracks with one song (`nl.sound.Mix`
already takes any number of tracks underneath). 0.1.4 opens both up.

Sound:

- [ ] Any number of named sound tracks on a timeline (`tl.track("ambience", gain_db=..., pan=...)`), each with its
      volume, pan, effects, mute, solo and volume automation; `tl.sound(..., track=)`; sounds overlap freely
- [ ] More than one song: in sequence or overlapping, with a crossfade (the crossfade helper from Later moves here)
- [ ] Stems and the 5.1/7.1 and binaural deliveries follow the new tracks

Picture:

- [ ] Picture layers above the main row (`tl.layer(source, at=, seconds=)`), in an order, each with position,
      scale, crop, rotation, opacity and keyframes: picture-in-picture, split screens, a logo, a photo over video
- [ ] Blend modes for a layer: normal, screen, lighten, darken, multiply, overlay, soft light, difference; worked in
      16-bit colour, as the grade is, so blends neither band nor shift colour
- [ ] Double exposure as a recipe (`tl.double_exposure(a, b)`): two shots blended, with the second inside the
      first's subject when a foreground mask is given
- [ ] The critic checks layers: one left outside the frame, a blend that crushes or clips the picture, a layer
      over a title or the safe area; OTIO export carries layers as tracks

### Foreground and background (asked for 2026-12-29)

Part of VFX step 3 ("masks") moves into 0.1.4; following an object, stabilisation and reframing stay later.

- [ ] Masks without a model first: luma and colour keys (a green screen), shapes (rectangle, ellipse, a drawn
      outline) with soft edges, keyframed, and a mask from a still image
- [ ] Subject masks from a model: the person or object in front, cut out frame by frame, steady at the edges.
      Runs on the CPU, faster with compute (MLX, CUDA). Downloaded only with the person's go, as `nl.models` does.
      Only models that may be used commercially (candidates to check when building: SAM 2, Apache-2.0; BiRefNet,
      MIT; MODNet, Apache-2.0; not RMBG-2.0, which is non-commercial)
- [ ] What masks are for: a title behind the subject, a background blurred, replaced or graded apart from the
      subject, a double exposure inside a silhouette, a selective grade
- [ ] Masks are cached and recorded in the manifest (model, version, settings), so a rebuild gives the same film

### Blender in the film (asked for 2026-12-29)

niveuler already renders effects in Blender (`nl.light`, the effects layer: light added with a screen blend); 0.1.4
uses it to build scenes. Blender stays optional: without it these plans say so before anything runs. Renders use
Eevee, one at a time, with the heat watched; results are cached and recorded in the manifest (Blender version,
scene recipe), so a rebuild gives the same film.

- [ ] Photos with depth (2.5D): a depth map for a still, a gently displaced surface, and a slow camera move, so a
      flat photo or painting gains depth as the camera drifts; the move is kept small enough that nothing tears.
      The depth model is an optional download with the person's go, and only one that may be used commercially
      (to check when building: Depth Anything V2 Small is Apache-2.0, its larger sizes are not)
- [ ] A gallery walk: photos hung as framed objects on gallery walls, lit by spotlights, and a camera walking
      past them, made from a folder or a list of shots (`tl.gallery(...)`); real light and shadow, no zooms
- [ ] 3D titles: extruded words lit with the scene, placed in it; behind the subject when a foreground mask is
      given; the title rules (safe area, legibility, scripts and fonts) apply as to flat titles
- [ ] The 0.1.4 demo notebook uses Blender, which Moonlight did not

### Compute, step 1

Step 1 of "After 0.1.3: compute, then VFX" below:

- [ ] `niveuler doctor` reports Apple Silicon (Metal/MLX), NVIDIA (CUDA), AMD or Intel GPUs, the CPU cores and the
      memory
- [ ] Drafts encode on the hardware (VideoToolbox, NVENC); final masters keep the software encoder unless chosen
- [ ] Plans state the time and memory a job will take before it runs, and job sizes follow the memory there is

### Every example runs for a newcomer

Found by the 0.1.3 newcomer run (QA 4.8):

- [ ] An example clip with speech, so `nl.subtitle` can be seen working
- [ ] An example graded pair and a short finished film, so the README's `drift` and `review` lines run as written
- [ ] A missing input file is a clear `FileNotFoundError`, not FFmpeg's bare message
- [ ] The "Sound for every room" example says how to deliver at the cinema theme's 24 fps

### Name and notebook

- [ ] 0.1.4's name, chosen by the maintainer, and a demo notebook on its theme; Moonlight rebuilt with 0.1.4

Order of work: foundations first (layers and masks build on one codec table, themed plans and notes as data), then
layers, then masks, compute step 1 alongside.

Not in 0.1.4: models on MLX and CUDA beyond the subject masks (compute step 2), following objects, stabilisation,
reframing, Blender scenes beyond depth, the gallery and 3D titles, and text to speech (`niveuler[voice]`, specified under Later; it can be moved in).

## Later

- [ ] Follow a changing tempo: beats per section, not one tempo per song (D50 notes the change; it does not yet follow it)
- [ ] Cut by transcript words (Descript's idea, local)
- [ ] OpenTimelineIO import, and FCPXML export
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
