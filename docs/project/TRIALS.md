# Trials on real material

Runs of niveuler on real films, with what they found. File names of personal media are left out.

## T1. The year-end film, finished cut (2026-12-26, niveuler 0.1.0.dev0)

Machine: MacBook Air M4, 16 GB. Folder: the film's `media/`, 184 files, 2.77 GB.

| Step | Result | Time |
| --- | --- | --- |
| `scan` | 164 photos, 17 videos, 1 audio, 2 other; 0 errors, 0 duplicate files | 2.2 s first, 0.00 s rescan |
| `picture.measure_all` | 164 photos measured; median sharpness 7.4, median brightness 0.40 | 16.9 s |
| `critique.review` (16:9 and 9:16 Instagram files) | 220.56 s, 67 shots, −14.0 LUFS, LRA 5.4 LU, true peak −2.6 dB; no flash cuts, no freezes | 11 s each |
| `Manifest.add_output` + `verify` | checksums match the ones recorded when the film was finished | |

What it taught us:

1. **Dips to black are not problems.** The first review called the finished film's five intentional dips to black (the longest, 1.52 s, is the silence before the second song starts) problems. Fixed: issues now carry a severity, and black is "look" (check by eye), not "problem" (D11).
2. **The three softest photos are the firelight shots**, which the film kept warm and soft on purpose. Sharpness ranks are useful for finding candidates, not for rejecting them automatically.
3. **34 of 164 photos have no capture time.** They are screenshots and messaging-app images, whose dates are only in their file names (such as `IMG-YYYYMMDD-WAnnnn`). A file-name date fallback is a good next step for `scan`.
4. Loudness and peak readings match what the film's own pipeline measured with FFmpeg, so the parser reads the right numbers.

## T2. Agent tools on the year-end film (2026-12-26, niveuler 0.1.0.dev0)

The six tools, called through `tools.call()` with JSON as an agent would, on the same folder and film as T1.

| Call | Result |
| --- | --- |
| `describe()` | 6 tools, 3,687 characters of descriptions and schemas in all (small enough for any agent's context) |
| `find` kind=video | 17 of 184 files, with ids and durations |
| `measure` two photos by 8-character id | sharpness 22.6 and 13.6 |
| `look` six photos by id | contact sheet saved in `~/.cache/niveuler/sheets/`, not in the media folder |
| `find` with a `query` argument | refused: "unknown argument(s) ['query'] for 'find'" (no code strings) |
| `review` of the finished Instagram file | ok, "no problems found" (the five dips to black are "look" items) |

## T3. Local transcription of a reel clip (2026-12-26)

One 32.3 s clip from the film's videos, whisper.cpp large-v3 on the M4: 2 segments, language detected as Marathi, 18.3 s for the first run, 0.03 s from the cache. Text not reproduced here. Tool detection on the same Mac found FFmpeg 9.0.2, Whisper large-v3, Blender 5.3.1, Resolve's scripting module, and yt-dlp (found, off).

## T4. Beat timing on a known click track (2026-12-26)

A synthetic 40 s, 120 BPM track (accented first beat of each bar, a loud section from 20 s) where every answer is known. Before fixes: beats about 70 ms early, then 36 ms early, drop one bar early. After fixes: tempo 119.8 BPM, 81 beats, 21 bars, median beat error 3 ms before the loud section and 1 ms after it (worst single beat 73 ms), phrase change and drop both at 20.0 s. A first version of the test signal had noise swelling at the beat rate, which put a competing onset 125 ms before every click; the test, not the analyser, was changed.

## T5. Sound on the year-end film's own material (2026-12-26)

- The film's SFX pack (4 sounds) registered in 0.3 s with all four licences read from its LICENCES.txt; hit points: projector 1.03 s, shutter 0.38 s, page turn 2.16 s, Super 8 projector 1.85 s.
- The finished mix measured -14.0 LUFS, range 5.4 LU, true peak -2.6 dBTP, matching trial T1's critique and the checksums recorded when it was finished.
- One of the user's own songs (340 s): 107.8 BPM, 608 beats, 152 bars, phrase changes and drops listed, in 1.0 s; 0.00 s from the cache.
- A 20 s test mix (a bar-aligned excerpt with a rise, four shutter clicks on bar starts) rendered at -14.0 LUFS, peak -1.4 dBFS, with the shutter's credit listed. Nothing was written to disk.

## T6. Effects over the film's footage and a RAW photo (2026-12-26)

- Headless Blender 5.3 on the M4: a 2 s leak at 1920x1080 in 44 s (21 s at the clip's own 1280x720); a 1 s glint at 1920x1442 in 18 s; cached re-renders are instant.
- Leak over a 12 s, 1280x720 trek clip at 1.0 s, ProRes master: outside the effect the mean change was 0.002 (encoder noise); inside, +0.02 to +0.03 light on average after tuning (first version +0.06 to +0.09, which looked like haze), never darker.
- Glint on the user's Lumix FZ40 RW2 (developed by LibRaw) to a JPEG still and an H.264 clip: check ok; the H.264 delivery showed 0.01 change outside the effect (8-bit 4:2:0 encode), the ProRes and still outputs under 0.003.
- Found and fixed: FFmpeg 9 returns no frame when seeking inside a single image; a 16:9 layer stretched onto a 4:3 photo.

## T7. Scripts, titles and subtitles (2026-12-26)

- 680 font faces indexed in 5.4 s, 0.16 s from the cache. Seven lines (English, Marathi with emoji, French, Arabic with digits, Japanese, Tamil, Gurmukhi) drawn with correct conjuncts, joining, right-to-left order and colour emoji.
- A Marathi lower-third and an English centre title over the 720p trek clip: illegible at first (too small, lost against a white shirt), readable after the default changes; 2.9 s per title render.
- The film's Marathi clip: subtitles from the local transcript written as SRT and added as a `mov_text` track tagged `mar`, picture and sound copied. Text not reproduced here.

## T8. The timeline on the film's media (2026-12-26)

- Example cut (2 clips, 2 stills, the example song, a title): cuts landed within 0.02 s of the song's beats, rendered in 1.5 s. First mix measured -23.8 LUFS against a -14 target because the clicky example song's peaks held it down silently; after the limiter and notes, the shortfall is limited to 6 dB and said in words.
- Six of the film's shots cut to a pop song from 12.9 s, with a Marathi lower third: 13.15 s, 1280x720, rendered in 5.4 s. That stretch of the song is its quiet opening plus one hit (-26.4 LUFS, range 14.3 LU), so the mix was held at -22 LUFS with the reason in the notes; peak -1.0 dBFS.
- The trial picked an original and its copy twice (00001.MTS / 00001.mov, 00013.MTS / 00013.mov). The new repeat check flags both pairs and does not flag two different stretches of one clip.
- The example clip and stills came out different on each generation (FFmpeg's gradients source picks random colours and positions for anything not given), which made one test fail now and then. Every value is now given; four files are identical across fresh caches (checked by MD5 of the decoded frames and samples).

## T9. An Instagram cut made by niveuler alone (2026-12-26)

- `set_theme("instagram")`, the film's media with copies removed (176 of 184 files), 5 clips and 4 photos in date order, a pop song from its third phrase change (81.1 s), shots of 1.9 s snapped to the beat, a dissolve on the phrase change, a Marathi title. No other settings.
- 9 shots, 15.05 s, 1080x1920 at 30 fps, rendered in 18.3 s. Sound -14.0 LUFS, range 1.8 LU, true peak -3.5 dBTP. The pre-render review found nothing.
- The after-render check reported five flashes inside two handheld running clips (fast motion read as cuts); fixed by D39. Final check: no problems, five motion items to look at.

## T10. The same Instagram cut after the critique (2026-12-26)

- T9's material again with `order="mix"`, `pace=True`, the title pinned to the hilltop still (`shot=2`) and a dissolve on the phrase change. 9 shots, 18.9 s, 1080x1920 at 30 fps, rendered in 18.4 s.
- Clip and still alternate; shot lengths 1.62 to 2.28 s; the title appears on its shot only (checked on frames before, during and after). Sound -14.1 LUFS, true peak -3.3 dBTP. Review and after-render check: no problems; three motion items in the handheld clips.
- The printout showed the title's raw time instead of where the pin puts it; fixed to show the placed time and the shot.

## T11. Memory of a long cut (2026-12-26)

- 40 stills, 80 s, 1080x1920 at 30 fps, rendered on the 16 GB M4; peak memory from `/usr/bin/time -l`. Every version wrote the same 2,400 frames, tagged BT.709.

| Render | Peak memory | Time |
|---|---|---|
| One graph, stills at camera size (before) | 4.6 GB | 40 s |
| One graph, stills shrunk to the frame first | 3.6 GB | 42 s |
| Pieces of 10, shrunk stills | 1.6 GB | 70 s |
| Pieces of 12, shrunk stills, FFV1 in 24 slices (kept) | 1.7 GB | 67 s |

- Memory grows with the inputs open at once (about 90 MB each at this size). Cuts of up to 24 shots render in one graph (about 2.2 GB, faster); longer cuts render in lossless FFV1 pieces of 12 shots, split only at hard cuts, and one final pass adds titles and sound and encodes once. Pieces cost about 60% more time; slices barely helped, so the time is in decoding and fitting, not in FFV1.
- One run was started while the heat guard was holding (chip 95 C after the full suite); it finished at 89 C. Heavy steps now wait for the guard.

## T12. Is there a beat? (2026-12-26)

- To set D49's pulse threshold, the onset curve's autocorrelation at the chosen period was measured as a share of its energy. The signals were 20 s each at 48 kHz, read back through files the way `analyze` reads songs.

| Signal | Pulse | Tempo the old code reported |
|---|---|---|
| Click track, 120 BPM (test fixture) | 0.733 | 119.8 |
| Example song | 0.740 | 119.8 |
| Silence | 0 | 172.3 |
| Hiss at 1% | 0.032 | 80.2 |
| Hiss at 30% | 0.029 | 108.1 |
| 40 random noise bursts | 0.059 | 99.3 |

- The threshold is 0.2: more than three times the highest non-music value, and well under half of the music values. Real recordings with rubato or a weak pulse may fall between. Those get no grid and a note, which is safer than cuts on beats that are not there. Only two pieces of music were measured, and both are steady, so the threshold should be checked on more varied music before 0.1.

## T13. Beats when the tempo wanders (2026-12-26)

- QA round 2 found that T12's song-wide pulse test misses music whose tempo drifts. Measured again with D50's 8 s windows. The music was the reviewer's synthetic band (kick and snare, swung hats, a pad, timing jitter), plus T12's signals.

| Signal | Whole song | Windows (median) | Result |
|---|---|---|---|
| Click track, 120 BPM | 0.733 | 0.585 | 119.8 BPM |
| Silence | 0 | 0 | no beats |
| Hiss at 1% and 30% | 0.027, 0.026 | 0.067, 0.052 | no beats |
| 40 random hits in 20 s | 0.042 | 0.099 | no beats |
| 120 random hits in 40 s | 0.067 | 0.114 | no beats |
| Swung band, 90 BPM | 0.651 | 0.625 | 89.6 BPM |
| Same, tempo drifting 6% | 0.267 | 0.474 | 91.8 BPM |
| Same, drifting 8% | 0.195 | 0.365 | 89.4 BPM (D49 gave no beats) |
| Same, drifting 10% | 0.185 | 0.341 | 83.4 BPM, tempo change noted (D49 gave no beats) |
| 90 BPM, then 120 BPM | 0.335 | 0.564 | 88.9 BPM, change from 89 to 121 noted |

- The window threshold is 0.25: more than twice the highest non-music value (0.114) and well under the lowest music value (0.341). Before folding tempos towards 115 BPM, drift of 8% and 10% was tracked at double speed (185 and 167 BPM); folding fixed it.
- Still synthetic only. Beats follow one tempo even when it changes, and the song map says so. Following a changing tempo is on the roadmap.

## T14. Moonlight: museum paintings and Beethoven (2026-12-27, niveuler 0.1.2 before release)

- Eleven public-domain paintings from The Met's Open Access collection, and Paul Pitman's public-domain recording of
  the *Adagio sostenuto* from Beethoven's Piano Sonata No. 14, cut by `docs/notebooks/moonlight.ipynb`. All of the
  material can be fetched again, so anyone can repeat this.
- The first attempt found no beat (correctly), which left nothing to cut on. Harmony changes from chroma novelty were
  added. On a synthetic chord sequence every change was found within 30 ms. In the movement, 58 changes were found,
  a median of 4.81 s apart, about once a bar.
- `trim_borders` found the black mount on all 5 photographs that had one, and on none of the other 6 paintings.
  It also left alone the black credits card, the dusk example and the portrait example. The first version trimmed
  the credits card down to its text and cut into a dark sky, so a side may now lose at most 15%, at least 60% of
  the picture must stay, and at least three sides must show a border.
- The film: 12 shots, 116 s, -14.2 LUFS, loudness range 8.4 LU, true peak -2.0 dB. Before rendering, `review()`
  found no problems, and the critic found none in the finished file. The 9:16 reel came from the same function
  inside `nl.theme("instagram")`.
- Found by this trial: the critic counted 7 shots where there are 12, because slow 1.6 s dissolves between dark
  paintings show no cut. Loudness and peak checks are unaffected. This is on the roadmap.
- The whole notebook, including the 1080p film and the reel, rebuilds in about 3.5 minutes on a 16 GB M4 Mac
  once the media is downloaded.

## T15. Moonlight delivered everywhere (2026-12-28 and 29, niveuler 0.1.3 before release)

- The same paintings and recording as T14, remade with 0.1.3 by `docs/notebooks/moonlight.ipynb`, and reviewed in
  rounds by two reviewers (a producer and a director) until both and the maintainer approved it. Each build's
  film was kept as a dated 720p baseline, so the rounds can be compared.
- Found by this trial: `dissolve(seconds=1.6)` with no cuts named had done nothing since 0.1.2, so every build of
  Moonlight had cut hard. `dissolve()` now refuses that, and the film uses `dissolve(on="phrase")`: all 11 cuts
  rise from one picture to the next over 1.6 s; the largest single-frame change fell from 19 to 50 at the hard
  cuts to 1.9.
- The critic now counts 12 shots, each cut found within 0.55 s of its middle (T14 counted 7). In Moonlight,
  titles changed 3 to 23% of the frame and its dissolves 74 to 96%, which is how the two are told apart (D77).
- A title page in three scripts (Playfair Display, Tiro Devanagari Marathi, Shippori Mincho, fetched with
  `nl.fonts.google`): the three lines centred within a pixel, clear of the painting's moon; Devanagari conjuncts
  (द्र, प्र) and the Marathi श shaped correctly.
- Deliveries from one timeline, measured on the files: YouTube 1920x1080 at -14.2 LUFS, true peak -2.0 dB; the
  reel 1080x1920 and the 4:5 post 1080x1350 with 48 px labels clear of each app's safe area; WebM VP9 1280x720;
  5.1 at -24.0 LUFS (folded to stereo, -24.2) with a hall in the rear speakers, whose pair stayed above 0.13
  correlation in every second (it went out of phase at 72 and 81 s before the room was half shared); and
  binaural for headphones at -14.0 LUFS, true peak -1.0 dB.
- The whole notebook, every delivery included, rebuilds in about 12 minutes on the same 16 GB M4 Mac.


## T16. Indo-Gothic: Bombay's Gothic buildings and three records (2026-12-29 and 30, niveuler 0.1.4 before release)

- `docs/notebooks/indo-gothic.ipynb` cuts the Gothic Revival buildings of Bombay, then and now, to three records
  from 1902 to 1905: Imdad Khan's sitar (1904), Gauhar Jaan's thumri (1905) and Caruso's *Celeste Aida* (1902).
  The maintainer watched it and approved it.
- Blender made the title, carved into sandstone in English and Marathi (the Devanagari shaped by niveuler and cut
  by Blender), and the photographs drawn in ink, outline and silhouette before each photograph comes through.
- The film: 176.9 s, 21 shots, -14.3 LUFS, true peak -2.0 dB. The critic found no problems; the loudness steps
  it heard were accepted with their reason (Caruso's own phrasing, and the music ringing out over the
  closing black).
- Each record was cleaned with `nl.audio.clean`, its first seconds left as found. The share of the music's energy
  in what was taken off ended at 2.9% for the sitar, 0.0% for the thumri and 0.9% for Caruso.
- Found by this trial, each fixed with a test: the push on a still moved in whole-pixel steps (it now moves a
  little every frame); `snap` could move a cut far from where it was (now at most 2 s, or half the shot if that is longer);
  the cleaner took music with the hiss (its rumble filter is now zero-phase and its result lined up again with
  the original); a review kind with a space could not be accepted.
