# What others do well, and what niveuler takes (2026-12-26)

The user asked to go through what other tools do and the approach that made seaborn great, and take the best of each into every phase. This is from what each project documents about itself; nothing here was benchmarked.

## seaborn: why it worked

| seaborn | What it means | niveuler |
|---|---|---|
| A tidy table in (`data=`, column names) | One shape of input that every function understands | The media table: one row per file, SHA-256 id, the same columns for photos, clips and sound (D2) |
| Good-looking defaults | Nobody should have to tune a plot to make it presentable | Titles readable over any picture, mixes at -14 LUFS, light that never clips, encode once (D23, D28, D29) |
| `set_theme` once | Style is set in one place, not repeated in every call | `nl.set_theme(...)` and `with nl.theme(...)` (D29) |
| Figure-level calls on top of axes-level ones | One line for the common job; the layer underneath stays reachable | `nl.title`, `nl.subtitle`, `nl.light` return plans built from `text`, `speech`, `effects` (D29) |
| `load_dataset` | Every example runs on anyone's machine | `nl.example("clip" / "song" / "photo" / "portrait" / "folder")`, made locally, no download (D29) |
| Returns objects you can keep working with | Axes, FacetGrid | Results with `str()` and `to_dict()`; plans you can read before `apply()` (D4, D6) |

## Other tools

| Tool | Best idea | Weak spot for personal films | niveuler |
|---|---|---|---|
| MoviePy | Clips as Python objects you compose | Re-encodes at every step, holds frames in memory, slow on long 4K | Compose as plans; FFmpeg encodes once (D23) |
| ffmpeg-python | Filter graphs from Python | Still FFmpeg's vocabulary; no judgement about the result | Used underneath, never the user's vocabulary |
| Remotion | A video as declarative, reviewable code | JavaScript and a browser renderer; graphics first, footage second | The edit as a timeline you can print, save as JSON and diff (D30) |
| OpenTimelineIO | One timeline format every editor reads | A format, not an editor | `Timeline.to_otio`, so Resolve opens the cut (D31) |
| Descript | Edit speech by editing its text | Closed, cloud | Local transcripts already timed by word; cutting by words is on the roadmap |
| CapCut templates | Cuts snapped to the beat | Templates look like templates | Beats, bars, phrases and drops from the song itself (D21) |
| auto-editor | Cut silences automatically | Only silence | Shots chosen by sharpness, exposure, steadiness and faces (D44); cutting silences is not built |

## What changed because of this

- D29: theme, examples, one-line calls.
- The example song found that a synthetic kick with no attack misleads beat tracking; the example now has a realistic attack, and its known tempo and drop are a test.

## Sound and SFX (2026-12-27, for the 0.1.3 sound release)

Surveyed from each project's own pages and model cards, plus a few third-party guides where marked; nothing was
benchmarked yet. niveuler is MPL-2.0, so GPL code is something to learn from, never something to bundle, and a
model's weights licence matters more than its code licence.

| Tool | Licence | Best idea | niveuler |
|---|---|---|---|
| FFmpeg's own filters (equalizer, firequalizer, acompressor, agate, aecho, afir, dialoguenhance, adynamicequalizer, speechnorm, afftdn, arnndn, surround, virtualbass, stereowiden, headphone) | LGPL, already a dependency | Every effect a mixer needs, no new install | The 0.1.3 effects are built on these. `sofalizer` (binaural from SOFA files) is missing from Homebrew's build, `headphone` (binaural from HRIR files) is present |
| FFmpeg ebur128 | LGPL | BS.1770 loudness | Measured 2026-12-27: surrounds weighted +1.5 dB, LFE left out, exactly per BS.1770, so it stays the meter for every layout |
| pyloudnorm | MIT | BS.1770 in Python | A cross-check in tests, not a dependency |
| Spotify pedalboard | GPL-3.0 (JUCE, VST3 SDK, Rubber Band) | Effects as objects in a chain: `Pedalboard([Compressor(), Reverb()])` | Learn the API shape only; not used |
| spaudiopy | MIT | Ambisonics, VBAP panning, binaural decoding in Python | Learned from, not used: 0.1.3's `nl.spatial` (ambisonics, binaural from a spherical head or a SOFA file) is niveuler's own numpy, so no extra is needed |
| EBU ADM Renderer (EAR, Python) and libear (C++) | EAR BSD-style (to confirm), libear Apache-2.0 | Open object-based audio (ITU-R BS.2127), the standards route to "Atmos-like" mixes | Learn from now; ADM export is a later possibility |
| IAMF (AOMedia), muxer and demuxer in FFmpeg | open spec; FFmpeg LGPL | Open immersive audio format | Watch; which platforms play it was not checked |
| Steam Audio | Apache-2.0 | HRTF binaural, SOFA support, ambisonics, room acoustics | Learn from; a C SDK built for games, too heavy to embed |
| pyroomacoustics | permissive (licence file to confirm) | Room impulse responses from geometry | Not used: 0.1.3 makes its rooms from synthetic impulse responses (decaying, darkening noise in `nl.dsp`), with no geometry |
| Demucs | code MIT; weights licence unclear; no longer actively maintained | Split a song into stems | Not shipped; at most an optional user-installed step, with the weights question stated |
| Soundtrap, Audacity, Ardour | closed; GPL; GPL | Track controls: volume, pan, mute, solo, effects, automation lanes | The control set copied as an API, no code taken |

### New since 2025: SFX made by models

The real news in SFX is generation, not new effect libraries: sound from a text prompt, and Foley generated from
the video itself. Licences are the catch (third-party guides; check each model card before use):

| Model | Does | Licence (as reported) |
|---|---|---|
| Stable Audio Open 1.0, Stable Audio 3.0 Small-SFX (May 2026) | Text to SFX, local, about 2 GB of GPU memory for the small model | Stability AI Community License: commercial use under a revenue threshold |
| MMAudio | Video (and text) to synchronised audio | Code MIT, weights CC BY-NC 4.0 (non-commercial) |
| ThinkSound, PrismAudio | Video to audio with reasoning | Apache-2.0 reported, but the bundled Stable Audio VAE has its own licence |
| HunyuanVideo-Foley (Tencent) | Video to Foley | Tencent Hunyuan Community License; excludes the EU, UK and South Korea |

How these fit niveuler: through `nl.models` (opt-in, never bundled), with every generated sound placed in the mix
like any SFX and its model and licence written into the mix's events, so the credits and licence log stay honest.

### SFX collections

- Sonniss GameAudioGDC bundles, 2015 to 2026 (the 2026 one is about 7.5 GB of WAV), royalty-free; earlier
  bundles need no attribution. Read each year's licence file. A good library for `nl.sfx.register`.
- Freesound: sounds are CC0, CC BY or non-commercial per sound; the API is free for non-commercial use only and
  needs a licence for commercial apps. A connector would use the person's own key and record each sound's licence.
