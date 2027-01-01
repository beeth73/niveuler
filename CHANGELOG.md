# Changelog

All notable changes are recorded here. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions follow semantic versioning from 0.1.0; see docs/project/API.md for what each level of stability promises.

## [Unreleased]

## [0.1.5.1] *Holmes* - 2027-01-01

The first fix release of 0.1.5 *Holmes*: no new features, and nothing that worked in 0.1.5 changes.

### Fixed
- A shot dissolving into the next now carries one spare frame past the dissolve, so FFmpeg's xfade no longer learns
  that the transition is over from the shot's end, which its threads delivered before or after the last frames. On
  Windows this made about 1 render in 15 of the same cut differ; it is not the whole cause (see Known issue).
- Renders running at once no longer share one temporary file for a shrunk photo or a decoded picture: each writes
  its own and moves it into place, retrying for half a second when Windows holds the file, and uses the copy another
  render already put there. A picture that failed to move was silently used at full size instead.
- A slow answer from FFmpeg no longer switches colour conversion to the older path: the check of whether `scale`
  converts colour is asked up to three times, and a timeout is no longer read as "no".
- A relative `NIVEULER_CACHE` is made a full path: cached pieces are joined from a list in a temporary folder, where
  a relative path named files that were not there, and the render failed.
- CI's Blender download falls back to two of Blender's mirrors when download.blender.org refuses GitHub's runners,
  and is checked against a SHA-256 pinned in the workflow instead of a checksum file from the same server.
- The README's logo shows on PyPI too: it was linked by a path inside the repository, which only GitHub can follow.

### Changed
- The README links each release film on YouTube: *Moonlight*, *Indo-Gothic* and *My Friend, Sherlock Holmes*.
- The README opens with the niveuler logo, a film strip drawn with niveuler's stage and rendered by Blender.
- The documentation is published as a website, built from `docs/` with the strict Sphinx build on every change to
  main; the README's documentation links are unchanged.
- CI runs on pull requests and on pushes to main, no longer on every push to the development branch.
- The roadmap plans two items for 0.1.6: a benchmark of how strong this computer is for each kind of work, with
  time estimates built on it, and a published comparison of niveuler and raw FFmpeg in the hands of an AI agent.

### Known issue
- **Windows:** on some Windows machines the same cut rendered twice can still differ by a few shades (at most 16 of
  255) in a few frames of one shot. The sound, the frame count and what you see are the same, and
  `nl.critique.same` passes, but the bytes differ. Linux and macOS give the same bytes every time, and CI requires
  it. On Windows the byte-for-byte tests check `nl.critique.same` instead until this is fixed. Being worked on:
  [issue #34](https://github.com/beeth73/niveuler/issues/34).

### Checked before release
- `scripts/check.sh` on the Mac (Python 3.11): ruff, mypy, the strict docs build and the whole suite, 1309 passed,
  9 skipped, coverage 87%.
- The whole suite as a machine without text shaping (`NIVEULER_NO_SHAPING=1`) on the Mac: 1289 passed, 23 skipped.
- Blender 5.3.1 on the Mac: the scene, stage and golden tests, 136 passed, none skipped.
- The dissolve fix: 45 of 45 and 45 of 45 renders of the same cut byte for byte the same on Windows, rendering that
  cut alone in a loop (it had been about 1 in 15 different). In the whole suite some Windows machines still differ:
  the known issue above.
- GitHub CI on this code: Linux on Python 3.10 and 3.13, macOS and Windows on 3.13, Blender, the wheel installed
  alone, and the audit. Python 3.10 and 3.13 were not run on the Mac, which has neither installed.

## [0.1.5] *Holmes* - 2027-01-01

**Name:** *Holmes*, after Arthur Conan Doyle's Sherlock Holmes. Its notebook, `docs/notebooks/holmes.ipynb`, is a tour
of 0.1.5 with a 30-second film as its thread, *My Friend, Sherlock Holmes*: Watson remembers his friend, one shot to
each bar of Sarasate's *Zigeunerweisen*, every picture drawn in Python as an experimental `nl.scene.stage` and the
voices, 39 sounds, 7.1 mix and checks made with niveuler. Making it found the stage's missing parts and
`tl.song(licence=)`, below.

### Added

- `NIVEULER_BLENDER_GPU` chooses Blender's GPU backend (`vulkan`, `opengl` or `metal`; unset, Blender chooses). On Intel Iris Xe graphics under Linux a long carving ran at about the same speed on Vulkan and OpenGL.
- Blender renders show a bar of frames and the time left; progress bars now also show in Jupyter, not only on a terminal.
- `niveuler doctor` says that Blender renders on the graphics chip, so integrated graphics are slower, and how to choose its backend.
- A stage, experimental: `nl.scene.stage(seconds=, look=)` builds a flat illustrated scene in plain Python, and Blender renders it. Shapes (`poly`, `rect`, `disc`, `ring`, `glow`, and `haze`, a band of mist clear at its top), type, lamps and groups are flat planes at a depth, so a moving camera gives the parallax of layered paper; any of them can be moved with `key`, faded with `fade`, set at rest with `place`, given a new colour with `recolour` and hung from a group with `attach`, and `shake` kicks the camera on an impact. Whatever moves blurs as a camera shutter would (`motion_blur=`); `grain=` and `vignette=` are added once, when the clip is encoded. `look="flat"` is flat colour in Eevee; `look="lit"` ray-traces it in Cycles, so the lamps and a raking key light cast soft shadows on the layers behind, and `look="lit-fast"` does the same on Eevee's ray tracing, far quicker. Shapes and the camera can be parents too (an overlay that rides the lens). The recipe is plain data, checked in Python, and prints before it renders; `render()` gives an opaque ProRes 422 HQ clip, cached by recipe. Experimental because the pictures are checked only on a machine with Blender.
- `tl.song(licence=)`: a song's licence goes on the music cue sheet, which read one but had no way to be given it.

- OTIO: a shot's speed, reverse, ramp and freeze leave as OTIO's own LinearTimeWarp and FreezeFrame effects, so other editors play them as niveuler does, and another editor's time warps and freezes are read back (a ramp as its mean speed outside niveuler).

- `tl.grade_arc("rise")` warms or cools each shot along an arc (#12); `tl.intensity_report(mix=)` gives the cut's
  intensity second by second from cutting, colour and sound (#11); `tl.gallery_walk(photos)` hangs photographs whole
  on a wall and slides past them, resting on each, with an optional spotlight (#18).
- Speed ramps and pitch-kept speed (#10): `tl.speed(n, a, to=b)` eases the clip's speed from a to b over the shot;
  `sound="pitch kept"` keeps a steady-speed clip's own sound, stretched with its pitch unchanged.
- `nl.turnover(tl, "color" | "sound", folder, handles=12, previous=)` (#17): each shot's picture or sound with handles,
  a list of the pieces, an EDL or a guide track, and the changes since an earlier turnover.
- `nl.delivery.check(film, spec)` and `nl.delivery.deliver(tl, folder, spec)` (#17): render to a spec you type (size,
  frame rate, codecs, loudness, true peak, length, leader) and check the finished file. No broadcaster's spec is
  built in.
- `nl.speech.transcribe_mixed(file, languages=("mr", "en"))` (#15): each stretch between pauses is heard in its own
  language. A change inside a sentence is not followed.
- On stills (#18): `nl.masks.behind` (a title behind the subject), `blur_background`, `grade_apart`,
  `double_exposure`, and `cut_cached`, which makes a cut once.
- A face in a picture or clip that nobody recorded as agreeing lists is noted when a cut with `tl.consent` is
  planned (#9). Faces are found, not recognised.
- `tl.deliver(leader=True)` (#17): colour bars with a 1 kHz line-up tone (-18 dBFS unless told), a slate, black, the
  film and black, joined by a stream copy so the film is encoded once; the tone is measured in the file and kept in
  the QC sheet. Every value is a setting; no broadcaster's spec is claimed. The review notes an empty opening
  (nothing happens in the first 3 s, measured), and `tl.manifest()` records the masks behind each cut-out (#18).
- `nl.answer` takes more than two performers (#16) and says who answers whom.
- `nl.captions.tap(lines, audio=)` (#15): time verses by pressing Enter in a terminal, with the recording playing.
- Burned-in captions and verses go to the top where `position` says so (#15), as `nl.captions.place` decides.
- FFmpeg failures say what went wrong and how to fix it (a full disk, a missing or damaged source, a missing
  encoder or filter, no memory), then FFmpeg's own words; anything unknown points to `doctor` and the issue tracker.
- Compositing passes (#18): `nl.masks.passes(plate, cutout, folder)` writes beauty, matte, shadow and composite PNGs.
- Masks in the manifest (#18): `nl.masks.record` and `nl.masks.save` keep what made a cut-out, and `Manifest.masks`
  holds it.
- Moving masks and a cut from a still (#18): `nl.masks.moving_shape(...)` takes keyframes for position, size and
  feather; `nl.masks.cut(photo, background="#00ff00")` keys a still and cleans the edge.
- Empty opening (#17): a check for three still, silent, untitled seconds at the start.
- A vow binds agents (#9): `propose_cut` takes `vow=`, and it, `edit_cut` and `render_draft` refuse a cut that breaks
  the cut's vow without a reason.
- `nl.captions.place(table, faces)` or `(table, film=...)` (#15): each verse or caption at the bottom, or at the top
  when a face is there.
- Lines never break inside a letter with its marks or a Devanagari conjunct, and `nl.captions.weight_match(a, b)`
  checks that two fonts look about as heavy (#8).
- Grade arc (#12): per-shot warmth and strength along "rise", "fall", "peak", "valley" or your own levels (not yet
  applied by the grade).
- Intensity curve over cuts, sound, silences and colour (#11), with its peak and flattest stretch (not yet in the
  timeline).
- `nl.archive.pitch(recording, "out.wav", expected=50, measured=51.2)` (#19): a plan that corrects a transfer's speed
  and pitch from a reference of known frequency (found by itself when not given), recorded as a restoration.
- Match cuts by movement (#12): `tl.rhymes` also ranks shots that start moving the way the named shot is moving as
  it ends (optical flow with OpenCV, frame differences without).
- Multicam by content (#7): `nl.multicam(..., by="sound")` gives the picture to the angle that is sounding, so an
  accompanist's solo gets their angle; "interval" (in turn) stays the default and the fallback.
- Two nights of one piece (#16): `nl.align_nights(a, b)` lines them up by their sound, and `nl.weave(...)` picks for
  each section the night whose level holds steadier. `nl.selftape(file, max_seconds=90)` reports length, picture,
  sound level, slate and framing.
- Wired into the timeline (#14, #11, #17): `tl.acts(boundaries, interval_after=, bows=)` places chapter cues, the
  interval card and curtain-call cards; `tl.act_rhythm()` gives rhythm act by act from the chapter cues;
  `tl.show_report(tl.check(film))` reads the finished film as a show report; `nl.dailies(files, folder)` renders one
  draft per shooting day and scene.
- Rhythm per act (#11): shot-length figures for each act from the shot lengths and act starts (not yet in the
  review).
- CI: the Blender tests also run weekly, in their own workflow with the same pinned version and checksum check (#22).
- Konte columns for your own thumbnail, camera and action (#17): `tl.konte().annotate(camera={1: "pan left"})`, or
  `annotate(sheet="konte.csv")` to take up what you typed; `from_konte` leaves them out of the cut.
- `niveuler doctor` starts with what the computer is: processor, cores, memory and graphics names (#6); a how-to page
  drafts settings by class of machine.
- Consent in the media table (#9): `people.mark(nl.scan("shoot"))` adds a `consent` column, "yes", "no" or empty.
- `nl.archive.table(photos, order="year"|"name"|"added", captions=said)` (#19): a row for each museum label.
- Show report (#14): `nl.showreport.report(review, tl.cue_sheet())` numbers the cues and says which went, were held,
  late, early or missed, with the review's notes and their basis; `nl.showreport.acts(...)` gives chapter cues, an
  interval card and the curtain call as data.
- SCC captions (#8): `nl.captions.scc(subtitles, "talk.scc")` writes CEA-608 pop-on captions in 29.97 drop-frame,
  and refuses characters 608 cannot show. Not yet checked against a broadcast decoder.
- CI fails on a rising skip count (#22): `NIVEULER_MAX_SKIPS` makes a run with more skipped tests than the limit fail,
  naming it; the fast Linux job sets 15 until the first dev-ci run measures what Linux skips.
- Turnovers and delivery, part of #17: `tl.textless()` (the cut with no titles or captions), `tl.stems_plan(folder,
  mne=True)` (music and effects, everything but dialogue, in one file), and `tl.deliver(folder)`, one plan writing the
  film, its textless version and `qc.json`, the review of the finished film with each issue's basis. Not yet: slate,
  bars and tone, black at head and tail, a named broadcaster's spec, picture turnovers with handles.
- Items from #21 that needed the timeline: `tl.vow = nl.vow(...)` binds a vow to the cut, so the review notes each
  broken rule (a problem, or "look" once `tl.vow_reasons` gives why), the cut saves it and `tl.manifest()` records
  the check, with the consent records when `tl.consent` is set (#9); `tl.drop_out(before=n)`,
  everything out for a second before a shot, and `tl.drop_bar(n)` / `tl.repeat_bar(n)`, the music cut to the picture
  by one bar at a bar line, and `tl.postlap()`, L cuts proposed with a reason as `prelap()` proposes J cuts , `tl.drone(n)`, a rising drone made
  here that stops dead on shot n, and `tl.solo(track, at, seconds)`, every other track ducked (#13); `nl.answer(voice, instrument)`, call and answer with the picture
  on whoever is sounding (#16); `tl.snap("against")` cuts between beats, and the review notes "illustration" when
  nine cuts in ten land on a beat (#12); `tl.pada()`, the song only between the spoken parts, and
  `tl.look_state(cube, (first, last), fade=)`, one look held across a run of shots, going in over a count from the
  look before it, and chapter cues written into an .mp4, .mov or .mkv as chapter markers by a stream copy (#14). Not yet: more than two performers in `answer`.
- Critic tiers: each review issue rests on a basis, measured (a number from the file against a limit), rule (an
  editorial rule of thumb a film may break on purpose) or model (a model's opinion): `review.by_basis`, shown in the
  printed review and in its JSON; the issues table keeps its columns.
- `kuleshov` (#12): copies of a cut with one shot beside each of the neighbours you name, to compare.
- `niveuler doctor` lists the hardware video encoders FFmpeg offers here and which of them niveuler uses (#6).
- How-to guides for sync and multicam, sound that leads, holds, speed and freeze, title spots, cues, consent and
  the pop-up book.
- A vow (`nl.vow`), the minimum viable first half of #9: rules such as "no dissolves" or "no shot under 4 s", saved
  and shared, and each reported kept or broken with your reason. Not yet: binding builders and agents, or the manifest.
- `nl.archive.by_year` (#19): photographs in order of the year in your captions, else the camera date.
- Openers (#17): copies of a cut that each open on another shot, to compare.
- The README says how to deliver the cinema theme's 24 fps (#6).
- Masks without a model (`nl.masks`), the minimum viable #18: soft shapes, luma and colour keys, cut-outs to use
  as layers, and the positions of a multiplane parallax move. Not yet: moving masks on video, selective grade,
  depth and subject models.
  `tl.book(shot, [(png, depth), ...], shift=, on=)` lays the levels as layers over a shot for a parallax move,
  all or none, with a note when a cut-out slides over the photo it was cut from.
- Performance, the minimum viable #16: takes side by side, each script line beside what every take said, with no best
  take chosen; a report of lines cut inside, pauses shortened, lines left out and takes joined mid-line; repeats of a
  voice found as renditions (`nl.takes`, `tl.integrity`, `tl.renditions`); the review no longer flags a rendition, or
  a frame held by `tl.freeze`, as a repeat or a jump cut. Not yet: aligning two nights' sound, jugalbandi, self-tapes.
- The pipeline, the minimum viable #17: selects with ratings and tags kept in a CSV or JSON file you name, and a
  stringout of them; client notes imported from a CSV, each addressed or declined with a reason; the konte, the cut
  as a sheet with seconds+koma, and a cut built from such a sheet. Not yet: turnovers, delivery spec, dailies, A/B
  openers.
- How a release is judged (#5): pass criteria per feature in docs/project/RELEASE_JUDGING.md, and
  scripts/reference_frames.py, which compares frames of a film with stored ones by SSIM.
- Proposals, the minimum viable #12: transitions proposed with a reason for each cut and applied only when accepted;
  shots that rhyme with one you name (colour mass or edge layout); a colour story strip that names the shot breaking
  the palette. Not yet: collisions and kuleshov, movement matches, grading along an arc.
- Consent (`nl.consent`): record yes or no per person, with their files; `Register.plan` refuses a cut that uses a file
  marked no, and `Register.manifest` writes the records into the manifest. Only listed files are checked.
  `tl.consent = register` keeps it with the cut (saved in its JSON), and then `tl.plan` itself refuses.
- Anchored cues and the prompt book, the minimum viable #14: `tl.cue(name, on="shot 4" | "shot 4 end" | "bar 9" |
  "beat 12" | "word forgive" | "t 12.5", frames=-3, kind="cue" | "chapter")` follows what it is anchored to when the
  edit moves it; `tl.cue_sheet()` numbers the cues with standbys a second before and says when an anchor has gone;
  `tl.cue_sheet(kind="music")` lists each song's in, out, length and licence. Saved with the cut. Not yet: light
  states over a count, a pada, acts and curtain calls, chapter markers in the delivered file, the show report.
- The archive (`nl.archive`): `restoration` records what was done to an old file and `Manifest.add_restoration` writes it
  into the manifest; `label` shows a photograph whole with a museum label under it, nothing written over it.
- `nl.speech.by_script` labels each segment of a mixed transcript by the script it is written in, as the language you
  name for it (Marathi and English by default). It labels; it does not improve recognition.
- Captions (`nl.captions`): `check` reads a subtitle file against the film (outside it, too fast, lines too long,
  overlaps, across a cut); `two_script` writes two languages as one file, one line each; `verses` times your lines
  from taps.
- Holds and rhythm, the minimum viable #11: `tl.hold(shot, koma=48 | seconds= | until="spent", why=)` declares a
  hold (ma) the critic leaves alone, kept on the shot (`Shot.hold`) and saved; `until="spent"` holds a clip until
  its movement and sound die down; `tl.breathe()` does that for every clip; `tl.reveal(shot)` quickens the shots
  before a reveal and holds it, keeping the film's length; `tl.rhythm()` gives shot lengths beside the song's
  energy as a table; `tl.intensity([times, values])` lengthens and quickens shots along a drawn curve and says
  where the footage cannot reach it. Not yet: the curve moving music level, silences and colour; rhythm per act.
- Sound that leads, the minimum viable #13: `tl.prelap()` proposes J cuts (which clips' sound can start before
  their picture, and why) without changing anything, and `tl.prelap(shot, seconds=)` applies one;
  `tl.cut_sound(at=, seconds=, to="silence" | "room tone")` is chosen silence, and `tl.cut_sound(before=n,
  frames=3)` silences the frames before an impact, both as volume automation kept with what is there; the
  timeline review notes a "wall of music" when one song plays under the whole film at one level. Not yet:
  proposed L cuts, cutting the music to the picture, named sound moves.
- Sync by waveform and multicam, the minimum viable #7: `nl.sync(video_folder, audio_folder)` matches each video
  to the recording it shares sound with (offset and confidence, from loudness envelopes cross-correlated) and lists
  what did not match instead of guessing; `nl.multicam([wide, mid, close], sound=)` syncs the angles by sound and
  cuts between them in turn over one continuous, unedited sound, the angles' own sound unused. Not yet: choosing
  angles by what is in them; keeping accompanists in frame by detection (render with fit="contain" for now).
- Sound cleanup with no model, part of #10: `nl.dsp.denoise(amount_db=12)` and `nl.dsp.wind(hz=120)`, and the
  named settings "denoise" and "wind". The denoiser measures the sound's own noise floor first (FFmpeg's spectral
  denoiser removes nothing when told the wrong floor); `nl.dsp.removed` shows what each took away.
- Speed, reverse and freeze, part of #10: `tl.speed(shot, 2.0, reverse=)` plays a shot faster, slower or backwards in
  the same length (its own sound muted, with a note, rather than shifted in pitch; a voice shot is a performance and
  needs `performance=True`); `tl.freeze(shot, at=, seconds=)` holds a frame and lets the shot run on, and the critic
  leaves the held frame alone. Saved with the timeline (`Shot.speed`, `Shot.reverse`, `Shot.freeze`). Not yet: ramps,
  timing the change to the music, sound kept in pitch.
- Titles with restraint, part of #10: `tl.title_spot(seconds)` proposes where a title goes (on a held note, off the
  film's loudest tenth, in the emptiest third of the frame) with a reason, and places it only given `words=`.

### Fixed

- `nl.archive.by_year` (and `table`) date a scan by a year in its file name before its camera date, which on a scan is the day it was scanned; a camera's counter (`IMG_1987`) is not taken for a year.

- The review (jump cuts, repeats), `colour_story`, `propose_transitions` and `rhymes` judge each shot as a viewer sees it: a picture in a layer that covers at least half the frame stands for the shot under it. A film of moving paintings over a black base was judged by the black. A layer that lets the shot show through (a title with transparency) does not stand for it; a still is judged by its pixels, so an opaque picture saved with an alpha channel, as Blender saves them, still covers the shot.
- A frame asked for after the start of a clip's last frame (a 10 fps clip played backwards) is that last frame; `rhymes` stopped with "could not read a frame".

- `text.card(like=photo)` keeps the photo's exact size; it was rounded to even numbers as for video, so `masks.behind` refused a title made for an odd-sized photograph.

- Blender scenes and effects have no total time limit any more. The old limit was guessed from a fast GPU and stopped a healthy carved-stone render on a laptop with integrated graphics (about 18 s a frame). A watchdog now stops Blender only when it writes no new frame for 10 minutes (or ten times its slowest frame), and says it looks stuck; `render(timeout=)` remains as an opt-in cap.

- Denoise no longer dulls a held tone (#19): with no quiet stretch (a drone, an organ) the noise floor was measured
  as the tone itself, and up to 3.5 dB came off the upper partials; the floor is now also read between the spectral
  peaks. The rumble filter is eight-pole, so a 55 Hz note keeps its level (0.9 dB, not 2.3) and rumble below it falls
  further. Found by the Lenovo's new tests.
- A timed-out or interrupted FFmpeg run now ends what FFmpeg started too: each run is its own process group and the
  group is killed (`taskkill /T` on Windows); before, only FFmpeg itself was killed. Found by the new MCP boundary
  tests (`tests/test_mcp_boundary015.py`: paths, symlinks, timeline paths, process trees, prompt injection in file
  names, speech and metadata).
- The OTIO docstrings and the agent tool `propose_cut` no longer say a cut "opens in DaVinci Resolve": the files are
  tested by writing and reading back, not inside an editor.
- The documentation claims only what is tested: no editor import has been tried, `.otio` needs no extra package, the
  effect check samples frames, and the agent has eleven tools.
- `niveuler doctor` lists tiled HEIC, as phones write it, on its own (FFmpeg 8.1), no longer reports stabilising or
  zscale/tonemap, which niveuler does not use, and says HDR clips are refused where FFmpeg cannot convert them. The
  docs now say exactly what is encoded once: the picture; lossy sound may be encoded again from the lossless mix.
- Security: saving a contact sheet or a grade preview with `overwrite=True` over a hard link to an original wrote
  through the link and changed the original in its protected folder. Every save now writes a new file and renames
  it into place, which replaces the link (found by the 0.1.5 path tests on the second machine).
- A picture in a folder such as `50% off` was not read on FFmpeg 9 ("Option pattern_type not found"): the option
  that stops a `%d` in a path being read as a frame pattern is now given only where FFmpeg would read one.
- An HDR or wide-gamut clip on FFmpeg older than 8 is now refused when planning (`nl.grade.CannotConvertColour`,
  naming the clip, what it is and the FFmpeg needed) instead of being converted by its matrix only and tagged
  Rec.709, which labelled HDR pixels as SDR. Untagged and Rec.709 clips render on any FFmpeg; a shot with its own
  camera LUT is the person's conversion and is not refused (third-party audit).
- A `with nl.theme(...)` block now belongs to the thread or asyncio task that opened it. Before, the theme was
  one process global, so a block in one thread changed the frame, frame rate and loudness of a render in another.
  `set_theme` outside a block still sets the style for the whole session (third-party audit).
- What an agent sends is now bounded before any work starts: `limit` at most 500 (`find`) or 200 (`look`), lists
  at most 2,000 entries, strings at most 8,192 characters, 12 levels of nesting and 4 MB of arguments in all
  (`tools.MAX_IDS`, `MAX_ARG_TEXT`, `MAX_DEPTH`, `MAX_ARGS_BYTES`, `MAX_SHEET`). The MCP server reads at most 8 MB
  of one request and 50 requests in a batch (`mcp.MAX_REQUEST`, `MAX_BATCH`), answers the rest with an error and
  keeps serving. Before, results were capped but arguments were not (review input).
- Experimental parts now say so when used: a cloud endpoint for `nl.models` or sound generation, and
  `nl.mcp.connect`, each give one `nl.models.ExperimentalWarning` a session. Endpoints on this machine stay quiet.
  Models and connectors are frozen (no new features) until tested against a real service (second outside review).
- CI runs on pushes to main and on pull requests, not on every push to a development branch; `dev-ci`, where
  the development branches are merged before a pull request to main, gets CI back when the work is stable.

### Added

- CI builds the wheel, installs it alone and makes a film with the stable API only (scripts/consumer_test.py).
- `niveuler doctor` ends with a line for each feature: whether it works on this machine, and what it needs if not
  (`integrations.available().features`).
- A first-hour page for newcomers: docs/using/first-hour.md.
- CI runs tests it used to skip: CJK fonts in the fast job, FriBiDi on Windows, h5py, OpenCV and brotli in the `dev`
  extra, and an optional Blender 4.5 job. `NIVEULER_REQUIRE` fails a run whose installs no longer give what it names.
- A table of the minimum version each feature needs, in docs/using/install.md.
- A `sofa` extra: `pip install "niveuler[sofa]"` brings h5py, needed to read `.sofa` head responses. It is part
  of `all`.

### Changed

- README: claims narrowed to what is tested: one lossy generation (the sound may be encoded again from the lossless
  mix); only the light effects are promised to add light only; the OpenTimelineIO exchange is tested by writing and
  reading it back, not inside DaVinci Resolve.
- README: the picture is encoded lossily once; the sound may be encoded again, always from its lossless mix, when
  AAC pushes its peaks over the ceiling. The colour sentence now says which FFmpeg converts HDR.

## [0.1.4] *Indo-Gothic* - 2026-12-30

**Name:** *Indo-Gothic*, after its theme, the Gothic architecture of Bombay. Its notebook,
`docs/notebooks/indo-gothic.ipynb`, cuts the city's Indo-Gothic buildings, then and now, to Imdad Khan's sitar
(1904), Gauhar Jaan's thumri (1905) and Caruso's *Celeste Aida* (1902), with titles carved in Blender; making it
found the fixes marked as such below. Every Must item of the plan is in; the rest of the plan moved to the next
version (docs/project/ROADMAP.md).

### Added

- Scenes in 3D with Blender: `nl.scene.title(words, stone=, light=, ...)` describes a title as solid letters with
  depth and a bevel, in sandstone, basalt, marble or gilt, lit by a sun that can sweep across the bevels, seen by
  a camera that eases in and looks up; the recipe prints (camera, light, objects, the Blender it needs) and is
  checked without Blender. `.render()` gives a transparent ProRes 4444 clip, cached by recipe, one render at a
  time, for `tl.layer`. Scripts Blender cannot shape (Devanagari, Arabic, ...) are refused with the way to set
  them, `tl.title`. Made for the titles of the Indo-Gothic film.
- Words carved in stone: `nl.scene.carved(["Indo-Gothic Bombay", "इंडो-गॉथिक मुंबई"])` cuts one to four lines
  into a slab, as on a building's foundation stone: niveuler sets the words (every script shaped, Devanagari too,
  which Blender cannot do) as a height map with each stroke cut to a V, and Blender cuts the slab to it as real
  geometry, so a low sun raking across throws real shadows into the letters while the camera eases in. The stone
  is mottled, weathered and dressed, its cut edges worn, the same on every render; the face stays as bright while
  the sun sinks into a rake, so the words stand out of the stone more as the shot goes on. An opaque clip, a
  whole shot.
- The critic hears a step in loudness at a cut: `review()` and `tl.check()` compare the three seconds before each
  cut with the three after, and a step of more than 6 LU (`Rules(max_jump_lu=)`) is a "jump", to match or accept.
  A record that came in 9 LU louder than the one before had passed every check.
- Old records cleaned: `nl.audio.clean(x, amount=0.5)` mends clicks and crackle, takes the hiss down and the
  rumble off, with FFmpeg's own filters: nothing is generated, every step subtracts. A record that never goes
  quiet has nowhere to measure its hiss, so the strength is found on the sound itself: the strongest that leaves
  the music's band (200 Hz to 3 kHz) within a fraction of a decibel. It keeps `.removed`, what came off, to listen
  to, and says how much of the music's energy went with the noise (by the coherence of the two) and when that is
  too much. On the Indo-Gothic records at 0.5: the hiss 10 to 13 dB down, the sitar's 1,615 crackles in 30 s mended,
  1 to 4% of the music's energy taken.
- Drawings that become photographs: `nl.scene.drawing(photo, style=)` traces a photograph with no model (edges
  thinned to strokes, or the skyline where the sky stops) and has Blender draw it in ink on paper, then brings the
  photograph up through the drawing. `"lines"` draws the outlines, longest first; `"one line"` one line that never
  lifts; `"silhouette"` the skyline, the city filled with ink below it, the buildings turned real, then the sky.
  Each line becomes the part of the picture it traced, so drawing and photograph line up; a portrait picture is
  set whole on the sheet. The clip is a whole shot, opaque, cached by recipe. A picture with no sky along its top
  is refused for a silhouette, with the styles that work.

- Notes as data: `nl.notes.Note` is still a string, so printing, comparing and searching notes work as before, and
  it carries a `kind` ("mix.limited", "mix.quiet", ...) and the numbers behind its words. `nl.notes.of` and
  `nl.notes.without` match kinds, a saved cut keeps them, and cuts saved by 0.1.3 load as plain notes. The mixer's
  notes have kinds, and niveuler's own code matches kinds, not wording (the 0.1.3 code review).
- `Mix.render(ceiling_why=...)`: the reason for a lower ceiling goes into the limiter's note when it is written.
- Every plan keeps the theme in force when it was made, and `apply()` runs under it: a plan made for broadcast and
  applied after the theme changed to YouTube still renders at broadcast's -23 LUFS. `export` no longer needs its own
  wrapper for this (the 0.1.3 code review).
- A cut can be changed once it is made: `tl.remove`, `move`, `swap`, `trim` (head, tail or length; a clip never runs
  past its own picture), `split`, `replace` and `insert`. Titles pinned to a shot follow it. Sound effects,
  narration, captions, volume keyframes and loose titles stay on the picture they sat on, and dissolves stay between
  the same two shots. Whatever sat on removed picture is dropped with a note, and a snapped cut that is no longer on
  the beat says so. `tl.diff(other)` says what changed, shot by shot, as lines an editor can paste and as a table.
  Shots keep an `id` through every edit, so a moved shot reads as moved. `tl.edits` keeps the history, and saved
  timelines keep both. A how-to guide, "Change a cut".
- Versions with lineage: `tl.save_version(folder, "trip")` writes `trip_v001_<date>.json`, then `v002` and on,
  each recording the version it came from; nothing earlier is overwritten. `Timeline.versions(folder)` lists them
  and `Timeline.version(folder, name, n)` loads one, so `diff` compares any two.
- Two agent tools: `edit_cut` (a timeline and a list of changes give the new timeline, what changed and a fresh
  review) and `render_draft` (a small draft in niveuler's own drafts folder, and the review of the film itself).
  An agent can now propose, look, critique and revise.
- Cut speech by its words: `tl.cut_words(transcript, keep=[(first, last), ...])` makes each kept run of a word
  transcript a shot, its sound the voice. With `protect_pauses` (the default) each cut falls inside the pause around
  the words, up to `max_pause`, so speech keeps its breath. A removed pause over `long_pause` is named in a note.
  `Transcript.pauses()` lists the silences between words.
- Timecode and frame rates: `nl.timecode` converts timecode and frames at exact rates (23.976, 24, 25, 29.97
  drop-frame and not, 30, 48, 50, 59.94, 60), checked against the published drop-frame values. `nl.scan` reads each
  clip's `timecode`, `reel` and `camera`. `tl.add(clip, src_in=..., src_out=...)` places a clip by its own
  timecode. A clip at another frame rate is named in a note once, unless `tl.conform = "resample"`.
- OpenTimelineIO import: `nl.Timeline.from_otio(path)` reads a cut from Resolve, Premiere, Avid or niveuler's own
  export. V1's clips become shots, with its dissolves, the song and niveuler's title tracks. An unchanged round
  trip loads whole from the record niveuler wrote into it. Gaps, other transitions, clip effects, markers, offline
  clips and other tracks are each named in a note (`otio.*`). `from_agent=True` gates every path first; web URLs
  are never fetched.
- CMX3600 EDL export: `tl.to_edl(path)` writes each shot as an event with its reel and its source timecode, the
  programme from 01:00:00:00, dissolves as CMX dissolves and the song as an audio event. What an EDL cannot hold is
  named in a note.
- Any number of sound tracks: `tl.track("ambience", gain_db=-8, pan="rear", bus="effects")` adds a track or sets
  one (volume, mute, solo, pan, bus, effects), and `tl.sound(..., track=...)` places a sound on it. `volume` and
  `effects` take any track. A built-in `audience` track holds applause and a hall's sound (the sangeet natak
  persona review).
- Several songs: `tl.song(path, at=42, crossfade=3, on="harmony")` brings a further song in with an
  equal-power crossfade; `on` centres the crossfade on the outgoing song's harmony change, phrase, bar or beat and
  says so in a note. Songs save, load, move with edits, and pass the agent gate.
- Picture layers: `tl.layer(source, at, seconds, x=, y=, scale=, rotation=, opacity=, crop=, blend=)` puts a
  picture or clip over the cut. Any of x, y, scale, rotation and opacity can be keyframes, with easing and
  `steps=2` (on twos). Nine blend modes (normal, screen, add, multiply, lighten, darken, overlay, soft light,
  difference), each composited in 16-bit RGB and tested against its formula. Every layer goes into the manifest,
  saves, loads, moves with edits, and passes the agent gate (D81).
- The critic names a layer that hides most of the picture, never comes into frame, is enlarged past its own pixels,
  sits behind a title or past the action-safe area, and `tl.check` measures a blend that clips or crushes.
- OTIO export carries layers and further songs on tracks of their own; the manifest lists further songs.
- `tl.accept(note, why)`: the critic objects and never forbids. A note (by its words), a kind, a family of kinds
  or a review issue (`"review.flash"`) is accepted with a reason; it moves to `tl.silenced`, and the acceptances
  are saved and written into the manifest.
- `tl.nudge(cut, frames=-2)` or `koma="0+6"` moves a cut by whole frames as a roll edit, on exact frames of the
  film's rate; `tl.cut_frames()` gives every cut as a frame number. A render cuts on exactly those frames, at
  23.976 too (tested).
- `tl.disclose("the narration is a synthesised voice", ...)` ends the film with a "Made, not filmed" card listing
  every made sound (its model and prompt), the picture layers and your own lines; calling it again replaces the
  card, the manifest carries the same lines, and a render notes a card that is out of date or missing.
- Dynamics kept: the theme's new `dynamics` ("auto", "keep", "platform"). Under "auto", a film of 20 s or more
  with a loudness range of 15 LU or more, or one with an audience track, is raised only as far as its own peaks
  allow and never limited to reach the platform level; a "mix.dynamics" note says what the target would have done
  to its soft passages and attacks, and the critic reads the lower loudness as a choice. `dynamics="platform"`
  pushes as before.
- Same inputs, same film: the same cut rendered twice is byte for byte equal (tested with a dissolve, a title,
  a moving layer and a song). `nl.critique.same(a, b)` says whether two renders are the same film, byte for byte or
  within stated tolerances for another machine (every frame at 40 dB PSNR or closer, loudness within 0.2 LU, true
  peak within 0.5 dB).
- Nothing changes unasked: `tl.altered()` lists every way a cut changes what was filmed (grade, LUTs, letterbox,
  crops, push-ins, trimmed borders, sound effects, speech cut by its words, layers, made sounds), and the manifest
  carries it. A plain cut lists nothing.
- Notes ranked and traced: `nl.notes.rank(note)` (1 lost or wrong unless meant, 2 worth a look, 3 for the
  record), `nl.notes.tradition(note)` (the practice its rule comes from: EBU R128 and R95, ITU-R BS.775, editing,
  animation timesheets, or a persona review, named as one) and `nl.notes.ranked(notes)`; a note's `to_dict()`
  carries both. Saved timelines stay lean.
- The critic is told the cut's own dissolves: `critique.review(film, dissolves={middle: seconds})`, which
  `tl.check` passes, so nothing is guessed, a scene change inside a dissolve is part of it, and the slow grey decode
  is skipped.
- Cleanups show what they took away: `nl.dsp.removed(audio, effects)` and `tl.removed("dialogue")` give the
  sound before minus after (level changes taken out first and reported apart), the share of energy that went and
  the spans where more than half of it went, written with `.plan("removed.wav")` as 32-bit float. Tested on a
  drone, harmonium, breaths, consonants and applause: the noise gate leaves held music alone, while "voice
  clarity" reshapes a drone all through, and now says so.
- Endings: `tl.end(on="cadence")` cuts to black on the song's strongest cadence near the end (the harmony
  arriving home, best from the dominant; over a drone, the return to the tonic; the key from Krumhansl-Kessler
  profiles), moving the last shot by at most `reach` seconds, and lets the music ring on over `tail` seconds of
  black. A disclosure card stays last; the ending is saved; a note gives the key and the cadence's strength.
- A changing tempo is followed: when the 8 s windows disagree by more than 6%, the beat tracker takes each
  frame's own beat period from them, so sections at two tempi, a laya speeding up from 80 to 140 BPM and rubato of
  plus or minus 12% all find every beat (synthetic clicks; before, 71% and 83%). A steady song is unchanged. The
  song cache format is 10, so maps are measured again.
- Shared helpers: one parser for FFmpeg's loudness summary (where there were four), one keyframe check for pan,
  layers and volume automation, title positions drawn once and remembered for the critic, binaural sound with one
  forward FFT per block for both ears (about twice as fast), and stems scaled only when read or written. The
  `repeats` frames that smart fit could share are left for 0.1.5: they are measured at different times.
- A tempo map that follows the voice: `analyze(song, follow="voice")` finds each sung line or taan (pitched sound
  in the voice's band standing above its own slow floor, joined across breaths) and clears beats, bars and phrases
  inside them, adding each line's landing; `tl.snap("bar", follow="voice")` then never cuts a line. Found within
  0.2 s on synthetic singing over tabla strokes and over a drone (less sure there, and it says so).
- CI has a fast tier: lint, types and the tests not marked slow on one runner; the full matrix waits for it, so a
  red run shows within minutes.
- `scripts/check.sh` runs what CI runs (lint, types, the suite with coverage, the strict docs build) before a
  push; `--fast` runs the quick tier.
- The critic's dissolve finder reads its thresholds from `Rules`: `dissolve_min_s`, `dissolve_max_s`,
  `dissolve_change`, `dissolve_hold` and `title_area`. They were fixed numbers set on one film (Moonlight), and are
  now named, checked and changeable for films unlike it.
- J and L cuts in exports: `to_otio` puts the shots' own sound on audio tracks of its own, starting before or running
  past each picture as the cut's `lead` and `tail` say (overlapping sounds on further tracks, as the render plays
  them); `to_edl` writes it on A2 as split edits, cutting from one sound to the next where they would overlap, with
  a note. `from_otio` reads a sound clip in sync with its shot as that shot's sound, so a picture trimmed apart from
  its sound in Resolve comes back as a J or L cut.
- Markers in exports: sound effects and narration are OTIO timeline markers at their times, and titles, sound
  effects and narration are EDL locators (`* LOC:`). niveuler's own markers bring their sound back on reading; any
  other marker is named in a note. A niveuler cut has no speed changes, so there is nothing to write as a time
  warp or an M2 line.
- Handles: `tl.to_edl(path, handles=12)` widens each shot's source in and out by up to 12 frames, as far as the clip
  has them, record times unchanged, for pulling media; `tl.to_otio(path, handles=12)` writes them into each clip's
  metadata, since widening an OTIO clip would move the cut. A note names the shots whose clips run out first.
- Export notes are data: each part of a cut an OTIO or EDL file cannot hold is a note of kind `otio.left_out` or
  `edl.left_out`, with `what` naming the part.
- A shot cache: a long cut's lossless pieces are kept, each named by a fingerprint of the FFmpeg command that made
  it (files by path, size and modification time, the FFmpeg build, a format number), so a render after an edit makes
  only the pieces round the change. The film is byte for byte the one made without it. A piece now ends where a
  shot of its own allows (4 to 12 shots), so an inserted or removed shot does not move every later piece. A note says
  how many shots came from the cache; `nl.set_theme(shot_cache=False)` turns it off and `NIVEULER_SHOT_CACHE_GB`
  (8 by default) limits it. On a 16 GB laptop a 30-shot 720p cut made 3 to 3.5 s of pieces uncached, none when
  rendered again and 1.2 to 1.6 s with one shot replaced; the final encode and check are not cached.
- Cycles, not only beats: `nl.sound.analyze(path, system="hindustani")` (or `tala="teentaal"`) gives the song map a
  `cycles` table with one row per avartan: sam, khali, end, matras, laya (and vilambit, madhya or drut) and a
  confidence. It knows teentaal, jhaptaal, rupak and ektaal and reads them from the theka's bass pattern and the
  accent on sam. It follows a laya that speeds up. Below 0.8 it names no tala and asks instead ("16 matras at 0.62:
  teentaal?"), as a `"tala.ask"` note. A given tala that the music contradicts is questioned too. Asking for nothing
  leaves the song map and its cache as they were. A how-to guide, "Cutting to Hindustani music".
- `tl.snap("sam")`, `snap("khali")`, `snap("tihai")` and `snap("nyas")`. Alaap and other music with no pulse cut on
  held notes, preferring those after a resolution, and never at even intervals. While the tala is unsure, the cuts
  stay where they are and the question is noted.
- Tihais are found: a phrase played three times whose third ending lands on sam. The third landing is the strongest
  cut, and `snap("sam")` prefers it within an avartan. A title or dissolve across a tihai gets a
  `"tala.tihai_crossed"` note. A dissolve picked by `dissolve(on=...)` is left hard there, unless it is asked for
  by number.

### Changed

- `timeline.py` is split by job: loading, review, export and OTIO now live in their own modules. `Timeline`'s
  methods and their behaviour are unchanged.
- One table, `_codec.py`, holds every sound codec niveuler writes (name, lossy or not, rates, widest layout,
  the film containers that carry it), and both a film's sound and a sound file take their FFmpeg options from it.
  Before, the options were written twice and could drift. The old names (`audio.LOSSY`, `OUT_FORMATS` and others)
  are read from it.
- Fewer decodes. `review` reads a film's picture once: the black, freeze and cut checks and the dissolve finder
  share one decode, with the same findings (15 to 25% faster on the showcase films). Each source is probed once
  per change of the file, not once per question. A peak correction after encoding limits the mix it already built
  again, lower, instead of reading and placing every sound a second time.
- A cut an agent proposed (`Timeline.load(..., from_agent=True)`) has every path checked in one pass before any
  file is opened: shots, their LUTs, the song, the grade's LUT, sound effects and narration. One exception,
  `nl.config.Refused`, names each refused path. It is both a `PermissionError` and a `ValueError`, so handlers
  written for either still catch it. Sound effects and narration are checked by the same code whether built or
  loaded.

### Fixed

- A missing input file is a `FileNotFoundError` that names it from every entry point: `nl.title` and others
  that probe the file no longer pass on FFmpeg's "file:...: No such file" as a RuntimeError, and `nl.scan` of a
  folder that does not exist no longer calls it "not a folder".

- Found by an independent audit (code, QA and security) of 0.1.4, each with a test that fails on the old code:
  - An OpenTimelineIO file edited after export (a transition added, the song relinked, a title or layer moved)
    came back "unchanged" and the edits were dropped: the record niveuler embeds is trusted only while a
    fingerprint of everything it wrote still matches; otherwise the file is read as edited, with a note.
  - The OTIO and EDL exports played the first song to the end of the film; each now ends where the render ends
    it, and the EDL carries every song.
  - Imported dissolves follow `tl.dissolve`'s rule (at most 0.4 of the shorter shot, none past the last cut).
  - A file name could write an event into an EDL; names are cleaned in every comment line.
  - Relative paths in an OTIO file are its own folder's, not the working folder's.
  - A layer with 96 keyframes or more stopped FFmpeg's parser while 200 were allowed: the keyframes are now
    chosen by halving, about log2 of them deep.
  - Notes accepted with `tl.accept` vanished from `tl.silenced` during a plan; they are kept.
  - An agent's timeline could silence the notes about disclosure; only the person can, in their own code.
  - An agent could not reload a cut with an end card or a Blender scene (niveuler's own cache is hidden); what
    niveuler made itself is allowed.
  - `tl.end()` found a cadence in a held tone; a cadence now needs a key and an arrival, or nothing moves.
  - `nudge()` changed the film's length by rounding to frames; the two shots keep their sum.
  - A title's box ignored the theme's safe area after `set_theme`; `same()` called its worst frame the closest;
    the shot cache now knows a same-size, same-time edit by a hash of the file's ends, and never trims a piece
    used in the last 15 minutes.
  - A HEIC or AVIF photograph as a layer stopped the render ("Option loop not found"): a photo layer now takes the
    path a shot's still does (decoded, turned, converted to sRGB, shrunk to the largest size it is shown at).
  - On Windows, an OpenTimelineIO file's media paths are read as Windows paths (drive letters and `\\host\share`
    shares), and files written whole or not at all no longer double their line endings.
- A title printed across a 3D title's lettering is a problem in `tl.review()`: a Blender clip was judged by its
  whole frame, so every title seemed to sit under it and the note said only "check it still reads".
- The review said the song ran out before the film when a later song was carrying it.
- A still's push moves by fractions of a pixel, evenly every frame. It grew in whole 2-pixel steps, a judder on
  fine engraving; a step beside a cut was taken for a flash.
- `audio.clean`: the rumble filter no longer turns the bass's phase, so `.removed` holds the rumble and not a
  sixth of the music, and "took music" no longer fires on music with a low end. The last 25 ms are no longer cut
  to silence. A failed trial picks the gentlest noise setting, not the strongest.
- The beat tracker folds a window heard at three times the beat back to the beat (it was halved, to 1.5 times).
- `critique.same` passes two encodes of the same sound alone; with no picture it never could.
- The lettering check reads the clip's frame that is shown (`offset` was left out), follows a layer's crop, and
  no longer counts a layer with nothing drawn as drawn at its corner.
- A small photo with an EXIF turn is measured and drawn upright (a portrait was taken for a landscape and cropped).
- A 3D title in one face of a font collection (`bold=True` in a .ttc) renders in that face; Blender loads only the
  first.
- A carved title under a still light ("morning", "noon") keeps it still; the sweep's sinking sun had moved it.
- A silhouette's shape carries the paper's fibre before it is inked; it showed as a faint flat patch.
- `nudge` puts the cut on a frame after cuts that fell between frames.
- `end()` with no cadence near keeps the ending it had; it took the black tail away.
- Notes held back by `accept` are still held back after saving and loading; they were lost.
- `snap` leaves the ending's black, the disclosure card and the cadence cut where they are.
- A shot added after `end()` or `disclose()` goes before the black and the card, which stay last.
- Taking the disclosure card out of the cut is noticed ("disclose.missing").
- EDL dissolves are centred on their cut, as rendered; they started at it, half a dissolve late.
- A 29.97 or 59.94 clip with non-drop timecode is placed by its own count; every such clip was counted drop-frame.
- OTIO import: titles and niveuler's sound markers follow their picture when a gap is closed up or a clip left out.
- A review issue whose kind has a space in it ("song ends", "title over lettering", "silent channel") can be
  accepted: `tl.accept("review.song ends", why)` was read as a note's exact words and held nothing. Such kinds are
  `review.song_ends` and so on, and either spelling is taken.
- `snap` moves a cut at most half its shot's length (and at least 2 s). Music with few changes had a cut dragged
  as far as the next one: a sitar with no change for 12 s stretched a 6 s still to 18 s. A cut with no point near
  enough stays where it was, and a note says which.
- Marks that rise above a face's ascent are drawn whole: each stretch of text was cut at the ascent line, so
  Devanagari's i-matra loop, its chandra and the tops of some vowel signs were sliced flat (गॉथिक read almost
  as गॉथेक), on every title and on carved stone; stacked accents in any script were cut the same way.
- Found by the first review round of the Indo-Gothic film (two reviewers watching it, a code review):
  - A 3D title stands where `y` puts it; the camera aimed at the words, so it always sat in the middle. Both
    Blender scripts fit the lens to the frame's width, so a tall frame is no longer a zoomed crop.
  - Clips from Blender keep their tones in a cut: tagged with the sRGB curve, they were converted on the way in,
    about 14 levels lighter and 13% flatter.
  - Two titles in the same place at once are a problem in `tl.review()`; one had been printed over the other.
  - A further song comes in at the first one's loudness (by at most 12 dB, with a note); a record made 9 LU
    louder than the one before had jumped out of it. `song(..., match=False)` leaves it as recorded.
  - The disclosure card holds long enough to read (a second for every two and a half words, and a second and a
    half more), names each layer once in one line, and notes when a given `seconds=` is too short.
  - A sung line goes on through a held note that the surface noise of an old record makes less clearly pitched;
    it had been ended halfway, so cuts landed inside the note.
  - Drawings: a thicker pen, the one line's long joins drawn thin, a skyline traced at twice the detail; a flat
    picture has no outlines instead of a made-up one; a small photo is turned upright and converted to sRGB as a
    large one is; the cache key holds the encode and the font and photograph by their bytes, not their paths,
    and is shown; files in the cache are written whole or not at all; an FFmpeg failure is a sentence; Chinese,
    Japanese and Korean words and letters with separate accents are set in 3D; the camera's push ends on the
    last frame; every key is eased in Blender 5.
  - A layer with no `seconds=` on a cut with no shots yet is refused; it had lasted 0.04 s.
- `snap` that can move no cut (no beat, bar, phrase, sam or nyas within reach of any) says so, with where the
  song's points are, and leaves the cut unsnapped; it had changed nothing without a word.
- `tl.review()` before rendering honours `tl.accept("review.<kind>", why)`, as the film's check already did;
  the accepted issue is listed apart, with its reason.
- The disclosure card names each named layer on a line of its own ("laid over the picture: ...") instead of
  running them together in brackets, and the ending's note says "where it already ended" rather than "was" the
  same time.
- `plan("cut.otio")` and `export("cut.edl")` point at `tl.to_otio()` and `tl.to_edl()`, which write an editor's
  timeline, instead of listing video formats.
- A layer no longer draws thin horizontal lines across the picture: FFmpeg 9's threaded conversion from 16-bit
  RGB with alpha to 16-bit RGB broke at slice edges, so the colour and alpha are now taken straight from the 8-bit
  overlay. `dissolve(on=...)` also picks its cuts from whichever song is heard, like `snap`, and a cleanup that
  takes away almost nothing says so instead of pointing at the first tenth of a second.
- With several songs, `snap` follows whichever song is heard: each offers its points from the middle of its
  crossfade in to the middle of the next one's (cuts under the second song had followed the first).
- A key is said with honest confidence: the margin over the runner-up, not the best score, so a relative major and
  minor that are close read "D minor or F major (unsure, 0.41)" instead of "sure 0.96". A voice-following map no
  longer offers a cut twice where a line's landing sits beside a grid point.
- Beat times kept their clock: the refinement read its 22-sample blocks as whole milliseconds, so beats ran
  0.2% early (about 0.4 s by three minutes, where it could then miss or snap to the wrong hit). Now within 2 ms
  over three minutes of clicks. The song cache format is 11.

## [0.1.3] *Moonlight* - 2026-12-29

**Name:** *Moonlight*. From 0.1.3 each release has a name, chosen by the maintainer, and its demo
notebook is made on that theme.

**In short:** one edit, mixed in 5.1 and delivered to a television (AC-3), a phone (stereo), headphones and a
360-degree player; sound effects, EQ, compression and reverb in the mixer; colour looks, your own LUTs, letterbox bars
and recipes; your own fonts and Google Fonts; any size and any common format, with narration and captions. A notebook,
*A room of sound*, shows the sound in one short film, and *Moonlight* is remade with the rest.

### Added: every screen and format
- **Export with choices:** `tl.export("reel.mp4", "instagram reel")` makes the cut for one place. `size`, `fps`, `video`, `audio`, `quality` and `draft` change only what you give, and the theme in force stays as it was. The CLI (`--size`, `--video`, `--audio`, `--quality`, `--draft`) and the `propose_cut` agent tool take the same choices. `nl.exports()` lists them.
- **Any size:** `nl.size("4:5")`, `"1080x1350"`, or one of 18 named shapes: Reels, Stories, Shorts, TikTok, LinkedIn, X, Facebook, a YouTube thumbnail, 21:9 ... (`nl.sizes()`). A named size brings its frame rate, fit and safe area.
- **Safe areas:** titles, captions and burned subtitles stay clear of where an app draws its buttons and captions (`safe_area` in the theme, set by the named sizes and the instagram and youtube presets).
- **Smart reframing:** `fit="smart"` crops a wide shot round its subject (a face, text, the busiest detail) instead of its middle (`nl.picture.focus`).
- **Video formats:** HEVC and AV1 in .mp4, DNxHR in .mov, .webm (VP9 or AV1, with Opus), .gif and animated .webp, by the theme's `video_codec` and `quality`.
- **Sound formats:** a cut's sound alone, or any array, as .wav, .aif, .flac, .m4a (AAC or Apple Lossless), .aac, .mp3, .opus, .ac3 or .eac3. Lossy files are measured after encoding and their peaks held under the ceiling; an MP3 of a 5.1 mix is folded down, with a note.
- **Drafts:** `tl.plan("look.mp4", draft=True)` renders small and fast to see a cut first.
- **Terminals that type:** `nl.terminal(lines, "clip.mp4")` makes a clip of commands typed and output scrolling, to cut like any clip.
- `nl.picture.info(path)` says what a file's picture is (codec, frame, rate, length) without decoding it, as `nl.audio.info` does for sound. Unlike `nl.scan`, it doesn't mark the folder as originals, so a folder of renders can be listed and rendered into again.

### Added: narration
- **A voice over the cut:** `tl.narrate("voice.m4a", at=1.0)` places a recording on the dialogue track. The song dips under it only while it speaks. `subtitles=True` transcribes it on your machine and draws captions, and `tl.subtitles_plan("film.srt")` writes them as a file.
- **J and L cuts:** `tl.add(clip, lead=1.0)` starts a clip's sound before its picture; `tail=` runs it on under the next shot.

### Added: surround sound
- **5.1 and 7.1, start to finish.** `set_theme(channels="5.1")` carries a layout through reading, mixing, measuring, limiting and writing. A 5.1 .mp4 has six AAC channels, and WAV and FLAC files name each speaker. Moving between layouts invents nothing: stereo stays in the front pair, mono goes to the centre, and folding down to stereo uses the ITU gains (`nl.layouts`).
- **A `cinema` preset:** 5.1 at -24 LUFS and -2 dBTP, 24 fps, ProRes.
- **Voices in the centre:** a clip marked `voice=True` plays from the centre speaker, as dialogue does in film.
- **Sound placed in the room:** `pan=` puts a sound at an angle or a named place ("rear left", "behind"), or moves it along keyframes, with equal-power panning (`Mix.place`, `sfx.place`). A named place is that place in the room you mix for: "rear left" in 5.1 is the rear-left speaker itself.
- **Delivery to a television:** AC-3 and E-AC-3 through the theme's `audio_codec`, with the dialogue level set to the film's loudness and the downmix levels set to niveuler's fold-down. A television's stereo then matches the stereo you checked.
- **Delivery to stereo-only places:** the theme's `max_channels` folds a wider mix down before its loudness is set, so a 5.1 mix sent to Instagram arrives as stereo at -14 LUFS. A surround mix's stereo fold-down is held under the ceiling too (`protect_fold_down`).
- **Headphones and 360-degree video** (`nl.spatial`): `binaural` renders a mix for headphones through a model head, and `ambisonics` makes first-order AmbiX. `encode` places one sound at any direction and height.
- **The critic checks surround sound:** silent speakers, pairs out of phase, sound that cancels when folded to stereo, the LFE, and the fold-down's loudness and peak. `Review.channels` lists every speaker.

### Added: the mixer and sound effects
- **Tracks and buses:** `place(..., track=)`, and `Mix.track()` for volume, mute, solo, volume automation and the bus a track feeds. Each bus comes out as a stem (`stems_plan`); a rendered cut writes its music, dialogue, clips and effects stems (`Timeline.stems_plan`).
- **Effects** (`nl.dsp`): EQ, high and low cuts, shelves, compressor, gate, de-esser, delay, and reverb with five rooms. Twelve named settings ("voice clarity", "podcast", "telephone", "far away" ...) need no knowledge of the knobs. Effects go on tracks, buses, a cut's tracks (`Timeline.effects`) or every cut (the theme's `dialogue_effects` and `music_effects`).
- **Volume automation on a cut:** `Timeline.volume("music", times, gains_db)` rides a track's fader, for example to step the song back under a moment that should be heard. It saves with the timeline.
- **Sound effects on a cut:** `Timeline.sound` places a file, a pack sound or a made sound so its hit lands on the time given, still or moving in the room. It saves with the timeline and has its own stem.
- **Credits:** `nl.sfx.credits` names every sound used, with its licence: pack sounds, your own files and made sounds.
- `nl.audio.info(path)` says what a file's sound is (codec, channels, speaker layout) without reading it.
- **A room in the rear speakers:** `tl.room(-16, room="hall")` sends the reverb of the music and effects to the surrounds only, so a 5.1 film made from stereo sources surrounds the audience. It is its own stem.
- **Your own head responses:** `nl.spatial.binaural(mix, "5.1", hrir=folder_or_sofa)` uses measured HRTFs instead of the model head (`nl.spatial.hrirs`).
- **Sound effects the music hides** are named in the mix's notes, with their time.
- *Experimental:* **sounds made by models.** `nl.sfx.generate("a door slams", seconds=3)` asks ElevenLabs, Stable Audio, or a server on your own machine (`nl.models.add(..., api=)`). `nl.sfx.foley(clip, ...)` makes sound for a shot's picture. Sounds are cached and placed by their hit, and their model, prompt and licence are credited. A non-commercial licence is warned about first, and a shot's picture leaves your machine only for an endpoint with `allow_media=True`.

### Added: picture
- **Colour looks** (`nl.grade`): twelve by name, with exposure, contrast, saturation, warmth, tint and strength. `Grade.preview` shows before and after. Grade a cut with `Timeline.grade()`, or every cut with the theme's `look`.
- **Your own LUTs:** .cube files (3D and 1D) are checked, and refused with the reason when broken. A creative LUT goes on a cut (`tl.grade(lut=)`), and a camera's log LUT on its own shots (`tl.add(..., lut=)`). Any grade saves as a .cube, and `to_otio` writes it beside the .otio.
- **Letterbox bars** to any shape: `Timeline.letterbox("2.39")`, or the theme's `letterbox`. A recipe's bars are left off a frame they would mostly cover, such as a vertical reel; bars you set yourself stay.
- **Recipes:** `set_theme("youtube", recipe="film")` sets a look, bars, fades, still motion and voice effects on top of a destination. There are eight recipes, and `nl.recipes()` lists them. The `propose_cut` agent tool takes `recipe`, `look` and `letterbox`.
- **One edit, many frames:** `Timeline.copy(size=...)` makes the same cut, with its titles and sounds, at another size, such as a 9:16 reel of a 16:9 film.

### Added: fonts
- **Your own fonts:** `nl.fonts.add()` takes a font file or a folder (.ttf, .otf, .ttc, .woff, .woff2). `keep=True` remembers it, and `nl.fonts.forget()` undoes it. A variable font becomes a real Regular and Bold, so a bold title is bold.
- **Google Fonts:** `nl.fonts.google("Playfair Display")` fetches a family once, with its licence, and returns the name to use as `font=`. It is the only call that fetches fonts. Agents can use a fetched font but can't fetch one.
- `niveuler fonts` lists fonts by where they came from, and adds, forgets or fetches them. `nl.fonts.available()` shows the same.

### Added: documentation
- Documentation laid out as Python's own is, built with Sphinx:
  - a tutorial in eight chapters;
  - how-to guides: your own media, destinations, exporting for any screen, narration, 5.1, sound effects, mixing, cinematic looks, fonts, subtitles, DaVinci Resolve and vision models;
  - setup and usage;
  - a reference page for every module;
  - a glossary, and search.
- Every example runs in the tests.
- Two notebooks: *Moonlight* and *A room of sound*.

### Changed
- A sound effect's `attack` is its first hit (the first moment at 30% of its loudest), not its steepest rise: a knock of three thuds now lands by its first thud. Sound packs are measured again once.
- `set_theme` checks every setting when it is set: a wrong `title_position`, `title_color`, `master`, frame size, frame rate, loudness or time is refused with the allowed values named, instead of failing later in a render.
- The tests run in three tiers (CONTRIBUTING): a fast tier that leaves out the 20 slow tests and fails any
  other test over 10 s, everything in parallel before a commit (pytest-xdist; 2 minutes instead of 4 on a 16 GB
  laptop), and the notebooks before a release. CI runs everything with `-n auto`.

- The repeat check compares each clip at three moments and in more detail, so two different terminals, or a terminal and an empty card of its colour, are no longer taken for the same picture; a true copy still matches.
- The README's first cut is made for YouTube with its title kept on the first shot, so its review has nothing to look at.

### Fixed
- **Security review of 0.1.3** (QA 4.10, D80): `to_otio` no longer writes its grade over a `.cube` that is not
  niveuler's own; LUT paths are escaped for FFmpeg, so a folder named "O'Brien" renders; the terminal clip and the
  surround check stream FFmpeg under the same time limit as every other call; terminal clips are bounded;
  `subtitles_plan` returns a plan instead of writing at once; generated sounds must be WAV, FLAC, Ogg or MP3; SOFA
  head responses are checked before they are read; a failed sound write leaves no part file; a timeline an agent
  proposes is checked against its folders before any file in it is measured.
- Found by the code review that followed it: `picture.info` gives a phone clip filmed upright as upright, as
  every render sees it; Foley's shot is cut with whichever H.264 encoder FFmpeg has, not only libx264; a sound
  service's over-large reply is a clear `ModelError`; `nl.sound.Mix.place` checks pan keyframes with the timeline's
  limits; room reverbs are made once per room and reused, and long reverbs convolve in fewer, fuller blocks.
- The critic missed slow dissolves between dark pictures, so it counted too few shots (7 of 12 in the Moonlight trial); it now finds them, and a moving shot is not taken for one. A title fading in or out, a fade up from black and the first frames rising out of it are not taken for cuts either: Moonlight counts exactly 12 shots in all five of its versions.
- `Timeline.dissolve()` with neither cuts nor `on=` did nothing, without a word, so a film meant to dissolve cut hard (Moonlight did, since 0.1.2). It is refused now, with the calls that do what was meant.
- Ducking under two voices that overlap (a narration inside a clip's own speech) ended at the first voice's end, so the song came back up while someone was still speaking.
- `Timeline.export` gave a timeline the theme's frame or frame rate when only the other was asked for (a 9:16 timeline exported with `fps=` came out 16:9). After an export, `stems_plan` and the notes work as after `plan`.
- A room in the rear speakers could briefly cancel itself in the stereo fold-down (left and right reverbs were independent); the pair now shares half its reverb, so it stays wide and never opposite.
- `narrate(subtitles=True)` without whisper.cpp left the voice on the timeline after failing; it changes nothing now, and the CLI says what is missing instead of a traceback.
- A sound effect's loudness against the music is judged at its hit, so a riser that peaks late is no longer called "hard to hear" from its quiet start.
- Exporting to OTIO notes what OTIO cannot carry: narration, captions, J and L cuts and the room.
- A cut's notes repeated a quiet film's loudness, already explained by the mixer, as a problem "at 0.00 s"; a problem with the whole file is now named without a time, and an explained one is not repeated.
- A title placed on a shot with no time given filled the shot, as documented, but its note quoted a time that was never asked for.
- A sound pack's `LICENCES.txt` written as `door.wav: CC-BY 4.0, by A. Foley` was not read, so its sounds had no licence; that form is read now, as well as the spaced columns.
- Placing many sounds on a long mix grew slower with every one, because each placement summed the whole mix.
- A bold title in an installed variable font (macOS ships several, such as Playfair Display) was drawn in its Regular; the Bold is now made from the variable font once and used.
- `niveuler mcp --help` started the server and waited for input; it now prints help, as `niveuler doctor --help` does too.
- The critic judged every film against -14 LUFS and -1 dBTP, so a `broadcast` film at its own -23 LUFS was reported as a loudness problem; it now uses the theme's loudness and ceiling unless `Rules` says otherwise, and skips loudness when the theme leaves the level alone.
- The critic failed on a sound-only file (it always asked for a picture); a WAV or FLAC mix now gets the sound checks.

## [0.1.2] - 2026-12-27

### Added
- `nl.help()` and `niveuler help TOPIC`: eleven topics, each call's line read from its own docstring, so the help cannot drift from the code; a typo is answered with the nearest topic.
- Music with no beat (a slow piano piece, a choir, ambient) is cut on its harmony: `sound.analyze` finds where the chords move and offers those as phrases, each on the new chord's attack, so `snap("phrase")` works on Beethoven as it does on pop.
- Theme settings for stills and endings: `still_motion="push"` (a smooth 6% push-in), `fit="blur"` (a picture of another shape shown whole over a soft copy of itself; the instagram and youtube presets use it), `trim_borders=True` (the plain mount round a scan or museum photograph is cut away, and nothing else), and `picture_fade` (the film fades up from black and down to it).
- Generic font names for titles and cards: `font="serif"`, `"sans"`, `"display"` or `"mono"`, each the best such face the machine has, so one notebook looks right on macOS, Windows and Linux.
- `nl.strip(film)`: a finished film as a strip of timed frames, inline in Jupyter.
- A notebook, `docs/notebooks/moonlight.ipynb`, with an offline HTML page that plays its film: eleven paintings from The Met's Open Access collection cut to a public-domain recording of Beethoven's Adagio sostenuto, with every file linked and the commands to fetch them. It keeps its media and films in a `moonlight/` folder beside it.
- The example media are drawn landscapes (mountains at dusk, a lake at dawn, hills that pan at golden hour) instead of gradients; examples are cache version 6.

### Fixed
- FFmpeg's AAC encoder pushed transient peaks up to 1.7 dB over the ceiling; the film is now measured after encoding and its sound limited again where needed, with the picture copied, not encoded again.
- A title on a shot ignored the `at` and `seconds` it was given and always filled the shot; it now keeps them, inside the shot, and fills the shot only when given no timing.
- The repeat check took title cards on one background, and two moments of one clip, for repeated pictures.
- The critic called the last frame of a fade to black a flash shot.
- `print(lib)` showed a column of hashes: the table now leads with path, kind and date.
- Agents were refused niveuler's own example media; the critic now says plainly when a film is missing.
- Each test drew the example media again; they are drawn once per run and linked, so the suite takes under two minutes again.

## [0.1.1] - 2026-12-26

### Security
- Every GitHub Action is pinned to a full commit; Dependabot proposes updates. Checkouts keep no credentials, and each job has only the permissions it needs (D59).
- The released files are built with pinned build tools and setuptools 84.1 or later, and the release fails if the wheel was built with anything older (D59).

### Fixed
- The first example came out 5.5 dB too quiet, so its review opened with a problem: the example song was unrealistically spiky. It now lands on -14 LUFS (D59).
- `Timeline.load` crashed with `TypeError` on three kinds of malformed JSON (found by fuzzing); it now refuses them with a `ValueError` that says what is wrong (D59).
- A hands-on newcomer test found 14 problems no review had caught (D61). A song start past the song's end is refused at once, not at render time. Whisper's invented captions over silence or a steady sound (it wrote a stranger's name over a tone) are dropped with a note, and subtitles are refused when no speech is left. The CLI answers ordinary mistakes in one line with its own flags, not a traceback; adds `--version` and `--manifest`; refuses unknown output types when planning; and leaves no temporary file after a failed render. Outputs get normal file permissions (they were readable by their owner alone). Agents can propose a cut for a preset (an Instagram reel), keep a title on one shot, and get review hints in the tool's own terms. `pick`, `best`, dissolves that find nothing, and the ProRes master all say what they did, and notes from building a timeline now survive planning. The README opens with an example that runs on the built-in media. A re-test of the fixes found four more, also fixed: a song that runs out long before the cut ends is reported before rendering; a title on a shot says when it fills the shot instead of its own time; `dissolve("phrase")` explains itself; argument descriptions reach agents whole, and the schema allows titles with a shot number.
- `niveuler doctor` gives the right reason when text shaping is missing: a Pillow built without text layout, as conda-forge's is, rather than always blaming FriBiDi (D59).

### Added
- A conda-forge recipe (`packaging/conda-forge/`), built and tested; conda installs bring FFmpeg along (D59).
- The release workflow also creates the GitHub Release page, with the files and this changelog's section (D59).
- A badge table in the README; GitHub Discussions (D59).
- `Timeline.manifest(film)` and `niveuler cut --manifest`: a record of the files used and the film's checksum, for `verify` (D61).
- `nl.models` tried against a real local vision model (Qwen2.5-VL-3B on llama.cpp): it held, and stays experimental until a cloud model is tried (D60).

### Changed
- pyproject's build floor is setuptools 77, the lowest that builds correctly, so conda-forge and Python 3.10 can build from source (D59).
- The README's flow is a numbered list instead of a Mermaid diagram, which PyPI showed as raw code.
- Examples are cache version 5, so everyone gets the new song.

## [0.1.0] - 2026-12-26

The first release, an alpha. Models and outside connectors are experimental: tested against fake servers, not yet against real models or services (D55).

### Security
- QA round 3 (D52): titles are measured and refused before drawing if they cannot fit (a passing title could need 10 GB); the MCP client drains server logs, stops servers after a failed start and reads one answer queue; child processes are read as UTF-8; title fonts are family names, never paths.
- QA round 2, 17 findings fixed (D50). Protected folders hold however a name is spelled (letter case, accents written two ways). A `%` in a folder name no longer selects another file. Title option values and timeline sizes are bounded. The public-snapshot script catches words with a Windows-style list, in binary files and in file names. Empty tool `ids` are refused, and choices are checked.
- Second review, 16 findings fixed (D49). The MCP server survives malformed messages. Agent folders no longer include where the server started, Desktop or Downloads, and never a disk root. Tool arguments are checked against the schema. `verify` reads only agent folders and regular files. Connector programs no longer inherit API keys. The 400 MP pixel limit is now exact (it was 800 MP in practice). Saves and `.otio` exports respect protected folders, and `--dry-run` writes nothing. Fake photos are refused when added. A `%` in a file name no longer selects another file. Timeline values and agent-made JSON are validated.

### Added
- Package metadata for PyPI (URLs, classifiers, keywords), `py.typed`, and a source distribution with the full test suite (D50).
- Licensed under the Mozilla Public License 2.0: LICENSE, NOTICE, a notice in every source file, package metadata (D48).
- Opt-in face scoring with OpenCV YuNet (`faces=True`, `cut --faces`, `niveuler[faces]`); doctor reports it (D47).
- Tool results cap long text and lists and strip control and direction-override characters (D47).
- mypy in CI; CI installs pinned versions from `constraints/ci.txt`; docs gallery; `scripts/public_snapshot.sh` (D47).
- Long cuts render in lossless pieces; stills enter at frame size (D45). `Timeline.load` takes JSON text.
- Lint with ruff (config in pyproject); mixed scripts share one baseline (was up to 2 px off).
- `nl.scoring` (D44): shot scores and best moments; `pick=`, `best=`, `cut --pick --best`; pacing also follows the song's busyness.
- Colour management (D43): ICC profiles to sRGB, HDR and wide-gamut clips to Rec.709, outputs tagged BT.709; `color` column; reviews flag HDR films.
- Security (critique S1 to S8): keys never follow cross-host redirects or plain http; FFmpeg reads local files only, with time limits; agents read only allowed media folders (`nl.config.set_media_roots`); Canva bridge pinned; image-bomb limit.
- `niveuler protected [--release FOLDER]`, `nl.plan.unprotect`; protection saved in config. `doctor` checks encoders, filters, FFmpeg age and shows paths; H.264 encoder fallback.
- `day_breaks=True` / `niveuler cut --day-breaks`: dissolves where the date taken changes.
- `Timeline.pace()` and `order="mix"` (`niveuler cut --pace --mix`): shot lengths follow the song; stills and clips alternate.
- `Timeline.title(..., shot=n)` pins a title to a shot; the review flags titles that cross a cut.
- `Timeline.check(path)`: the after-render review knows the real cuts; fast motion inside a shot is a "look", not a flash.
- Destination presets: `nl.set_theme("instagram" | "youtube" | "broadcast" | "master")`, `niveuler cut --for instagram`.
- `lib.nl.copies()` / `lib.nl.unique()`: originals and their copies or transcodes found by picture or sound; cuts from a table leave copies out.
- Agent tool `propose_cut` (MCP, read-only): a timeline and its review as JSON, for a person to render or open in Resolve.
- `voice="auto"`: voice shots found from the local transcript's word timings, ignoring Whisper's stretched words.
- Voice shots: `Timeline.add(clip, voice=True)` plays the clip's sound at full level and ducks the song under it (theme `duck_db`, `duck_ramp`).
- `Timeline.review()`: flashes, jump cuts, repeats and small shots, before rendering; `plan.check` reviews the finished file; .mp4 mixes get 1 dB more peak headroom for AAC.
- `Timeline.dissolve(...)`: cross-dissolves centred on chosen cuts or on the song's phrase changes; exported to OTIO; `niveuler cut --dissolve phrase`.
- `docs/overview.png` redrawn with text, timeline, theme and outputs.
- `niveuler cut FOLDER --song ... -o OUT`: a beat cut from the terminal, with `--dry-run` and `--otio`.
- Titles are trimmed to the cut's end (or left out if they start after it), with a note.
- README: "Make a cut".
- Burned-in subtitles in any script (`text.burn_plan`, `nl.subtitle(burn=True)`), and `text.read_subtitles` for .srt/.vtt.
- `lib.nl` table accessor: `.photos/.videos/.sounds`, `.paths()`, `.look()`, `.timeline(...)`.
- `Timeline.to_otio()`: the cut as OpenTimelineIO, for DaVinci Resolve and other editors.
- True-peak limiting in every mix.
- `nl.Timeline`: shots, song and titles as data (JSON round-trip), cuts snapped to beats/bars/phrases, one-encode render with the sound mixed at the house loudness.
- `sound.limit` and a capped peak limiter in every mix (at most 6 dB, notes say what was done).
- House style set once: `nl.set_theme(...)`, `with nl.theme(...)`; mixes default to -14 LUFS.
- `nl.example(...)`: example clip, song, photos and folder made locally, for docs and tests.
- One-line calls `nl.title`, `nl.subtitle`, `nl.light`, returning plans.
- `docs/project/LANDSCAPE.md`: what other tools do well and what niveuler took.
- `niveuler.fonts` and `niveuler.text`: titles, captions and subtitles in any language and script (Indic conjuncts, Arabic and Hebrew right to left, CJK by language, colour emoji, mixed scripts on one line), using installed fonts on any system; readable title cards by default; SRT/WebVTT export and language-tagged subtitle tracks without re-encoding.
- `docs/overview.png`: a one-page picture of what niveuler does.
- `niveuler.models`: ask any model endpoint (OpenAI-compatible or Anthropic) about your media, local endpoints first; cloud endpoints get pictures only with `allow_media=True`; keys stay in environment variables; answers cached.
- `niveuler.mcp`: `niveuler mcp` serves the agent tools to Claude, Cursor, VS Code or any MCP client (read-only; contact sheets as images); connectors use other MCP servers over stdio or HTTP, with a Canva preset.
- `niveuler` command: `mcp`, `tools`, `doctor`. Settings live in a per-system config folder (`$NIVEULER_CONFIG` to override).
- `niveuler.effects`: Blender effects (leak, glint, rings) rendered headless from a recipe in the source's shape, cached; `overlay_plan` lays one over any video or still (camera RAW included) with a screen blend and one encode (.mov ProRes master, .mkv lossless, .mp4, or a still), then checks the picture is unchanged outside the effect and never darker inside it.
- Every common still and video format on Linux, Windows and macOS: one decoder for stills (Pillow, then LibRaw for camera RAW, then FFmpeg for HEIC, EXR and more), 30 RAW extensions, many more video containers, and ffprobe identification of unknown extensions during a scan. `pip install niveuler[raw]` adds RAW; `niveuler[all]` adds everything optional.
- Blender is found on all three systems (app bundles, Program Files, /opt, Snap, Flatpak, Steam).
- `niveuler.sfx`: register a sound-effects pack with its licence file, hit points (attack and peak) per sound, `find` by name, `place` so the hit lands on the time, `on_times` for cuts or beats, and `credits` for the film's description.
- Agent tool `song`: tempo, beats, bars, phrase changes and drops for a song in the folder.
- `niveuler.audio`: decode any audio to float32 (samples, channels) through FFmpeg, EBU R128 loudness (integrated, range, true peak) through FFmpeg's ebur128, and WAV writing through a plan. A memory cap (`NIVEULER_MAX_AUDIO_BYTES`, 2 GiB) is checked before anything is allocated.
- `sound.analyze(song)`: tempo, beat and bar times, phrase changes, drops and a loudness curve, cached by file content and algorithm version. `SongMap.snap(t, to="beat"|"bar"|"phrase")` for cuts.
- `sound.Mix`: a stereo bus with placements, equal-power fades and dB curves for rises and dips; `render(target_lufs=-14)` sets loudness by EBU R128 and keeps sample peaks under -1 dBFS, saying so when it had to hold back. Every placement is recorded with its source and licence, and unlicensed sources are called out.
- `integrations.available()`: detects FFmpeg, Whisper (whisper.cpp and a model), Blender, DaVinci Resolve's scripting module and yt-dlp, with versions, roles, network use and enabled state. Downloaders stay off until `NIVEULER_ENABLE` lists them.
- `speech.transcribe(file)`: local transcripts with timestamps (segments or one row per word) using whisper.cpp, cached by file content; nothing leaves the machine. Also an agent tool, `transcribe`.
- `docs/project/ROADMAP.md` and decision D17: niveuler as the safety and memory layer and the hub for FFmpeg, Whisper, Blender, Resolve, SFX, VFX and source plugins.
- Optional progress bars (tqdm, `pip install niveuler[progress]`) on `scan`, `picture.measure_all` and `look`, shown only when a terminal is attached; `NIVEULER_PROGRESS=1/0` forces them on or off.
- `niveuler.tools`: six agent tools (`find`, `look`, `measure`, `drift`, `review`, `verify`) with `describe()` (JSON schemas from the docstrings) and `call()` (JSON in, JSON out, explained errors instead of exceptions). Contact sheets made by tools are saved in the cache, never in the media folder.
- `nl.look(rows)`: a numbered contact sheet of any slice of the media table (photos, a frame from each video, placeholders for audio and unreadable files). Shows itself in Jupyter, lists `#n short-id path` as text, gives PNG bytes for agents, and saves through a plan.
- `niveuler.plan`: `Plan` and `Step`. Writing actions are planned first, shown in plain words, and run only on `apply()`. A plan is refused, writing nothing, if it would write inside a scanned folder, overwrite without `overwrite=True`, or exceed free disk. `scan()` now protects every folder it reads, and the protection survives new sessions.
- `niveuler.result.Result`: every result (`Drift`, `Review`, `Manifest`) now has `str()` for people and a JSON-safe `to_dict()` / `to_json()` for code and agents. A test enforces it for all result types.

### Changed
- Models (`nl.models`) and outside connectors (`nl.mcp.connect`, Canva) marked experimental, with what is and isn't tested written down; tests keep the rest of niveuler independent of them (D55). Version 0.1.0.
- Written `import niveuler as nl`, and the accessor is `lib.nl` (it was `nv`); the README says how to say the name and where it comes from (D53).
- Documentation sorted for going public (D51): a new README (install per system, a diagram, a docs table), `docs/project/HOW_IT_WORKS.md` with Mermaid diagrams of the design, the docs site draws them, and one changelog section per kind.
- `Drift` text starts with "looks natural:" or "went too far:".
- Saved manifests now include `"kind": "manifest"`.
- Critique issues carry a `severity`: "look" for things that may be intended (dips to black), "problem" for flash cuts, freezes, loudness and peak. `Review.problems` lists only the problems; `Review.ok` ignores "look" items.
- `docs/project/TRIALS.md`: the first run on real material (the year-end film, v38).
- `nl.Manifest`: a record of a cut. Shots point at files by content hash, with timeline position, source in and out points, track, recipe and note; outputs are recorded with SHA-256 and size. `save`/`load` as JSON, `verify()` re-hashes outputs, `resolve(lib)` finds each shot's file again after renames, and `manifest.diff(a, b)` lists shots added, removed, moved, re-timed or re-graded.
- `critique.review(film)`: one FFmpeg pass that reports black stretches mid-film, shots under 0.6 s, freezes over 8 s, integrated loudness against −14 LUFS and true peak over −1 dB. Returns a written verdict, an `issues` table and a `shots` table. All limits are in `critique.Rules`.
- `picture.measure(image)`: sharpness, median brightness, saturation, crushed shadows, clipped highlights and colour cast, all measured at a 1024 px long side.
- `picture.drift(original, graded)`: what a grade changed and which limits it broke, with limits taken from the year-end film (`picture.Limits`).
- `picture.measure_all(lib)`: adds the measurements as columns to the photo rows of a media table.
- `nl.scan(folder)`: the media table. One row per file with a SHA-256 `id`, relative `path`, `kind` (photo, video, audio, other), size, modification time, capture time, pixel size (after EXIF rotation), fps, duration, codecs, sample rate and channels. Unreadable files get an `error` instead of stopping the scan. Hidden files are skipped.
- Catalog cache in `~/.cache/niveuler` (or `$NIVEULER_CACHE`), stored as JSON; a rescan only rehashes files whose size or modification time changed.
- Safety check: a scan refuses to run if the cache would sit inside the scanned folder, before creating anything.
- Project skeleton: `pyproject.toml`, package `niveuler`, test setup, README, this changelog and `docs/project/DECISIONS.md`.

### Fixed
- Pictures between 200 and 400 MP, which niveuler allows, no longer print Pillow's "decompression bomb" warning; over 400 MP is still refused (D57).
- Every page checked against the code (D56): claims stronger than the code corrected (render check, loudness, drift, HDR), the yt-dlp entry no longer describes a download feature that does not exist, ROADMAP rewritten for 0.1.0; font files, pictures and connector pipes are closed after use.
- Final QA check (D54): bold titles use a font family's Bold; MCP sessions are safe across threads; CLI usage errors for invalid values; tall lower thirds stay in the frame; every font file name refused in saved titles.
- Planning a burn no longer leaves a folder in the cache; render plans carry and print their notes; agents see each tool's whole "Use when" text; MCP read-only hints match what tools write; CLI usage errors for a bad `--size` and for `--dissolve`/`--pace` without `--song`; one odd window no longer reports a tempo change in short songs; the snapshot script handles spaces in names (D52).
- Music whose tempo wanders keeps its beats; tempo changes are noted (D50, T13).
- All text files are UTF-8 whatever the system encoding (Windows); CI tests Windows' own encoding.
- Burned subtitles use one stream, so long talks work on Windows; WebVTT short times, tags, entities and cp1252 files are read.
- OTIO keeps overlapping titles on their own tracks; `copies()` handles unknown sizes; `write_subtitles` follows the write rules.
- `cut --otio` writes the .otio only after a successful render; no shared temporary names remain.
- Silence and hiss no longer get a beat grid; snapping to a beatless song keeps the cuts and adds a note (D49).
- Loudness notes report the level measured after the limiter, not a prediction (D49).
- Frame rates go to FFmpeg as exact fractions (24000/1001), not rounded decimals (D49).
- Config and protection writes are atomic and locked; renders use unique temporary names (D49).
- A connector that sends no reply raises ConnectorError instead of crashing (found by mypy).
- Text in scripts that need shaping is refused, not drawn wrongly, when FriBiDi is missing; doctor reports shaping (D46).
- Reviews run picture and loudness checks in separate FFmpeg passes, so no cut is lost to interleaved logs (D46).
- Short colours such as `#fff` work in titles.
