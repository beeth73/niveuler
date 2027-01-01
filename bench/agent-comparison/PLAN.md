# niveuler or raw FFmpeg: what an AI agent spends to make the same film

Status: **plan, nothing run yet.** Written 1 January 2027, before any run, so the measures and the pass marks cannot be
chosen after seeing the results. Whatever the runs show, including raw FFmpeg winning, gets reported.

## The question

Give an AI agent the same brief and the same source files twice: once with niveuler, once with only FFmpeg and
Python. Which one gets a correct 15-second film for fewer tokens, in less time, using less compute and less disk? And
which one handles three rounds of client notes more cheaply?

Expected results, stated before any run (hypotheses, not findings):

1. **Tokens:** the niveuler arm uses fewer tokens, for the first cut and even more so for the notes.
2. **Time:** the niveuler arm reaches a film that passes every check in less wall time.
3. **Checks:** the independent checker finds fewer failed checks in the niveuler arm's files.
4. **Generations:** the niveuler arm's picture goes through one lossy encode; the raw arm may use more.
5. **Render cost:** rendering the final films costs about the same CPU time, because FFmpeg does the work in both. If
   niveuler is much slower here, that counts against it.

## What the test stresses, and why

The test should stress **FFmpeg**, not Blender's Python. The agent does no 3D work. Every moving part of the film is
built by compositing flat illustrated layers, the look of the Sherlock film: paper-cut layers at different depths, with
parallax, glow and grain. Both arms start from the **same asset pack**, made once before the runs. So the measured work
is what FFmpeg (or niveuler driving FFmpeg) does:

- moving, scaling, rotating and fading about 30 layers with keyframes;
- blend modes for headlight beams, taillight trails and glow (screen, add);
- motion blur, camera shake, grain, a vignette and a night grade;
- a 2×2 split screen of four angles for exactly 5 seconds;
- a title, a fade to black and cuts placed on the action;
- a sound mix from source recordings: engine pitch following the revs, a screech on each drift, a doppler pass, stereo
  panning, a wind bed, ducking and loudness to a target;
- a second delivery in 9:16 (round 3).

## The film: *Night Pass*, 15 seconds

1920×1080, 25 fps (375 frames), stereo, H.264 in MP4. A rear-wheel-drive coupe, no brand: a generic 1980s-style
front-engine coupe in flat red (#E8202A, a colour nothing else in the film uses, so the checker can find the car),
drifting down a mountain pass at night.

| Time | Picture | Sound |
|---|---|---|
| 0.0 to 3.0 s | **Angle A**, high wide: mountain ridges in four parallax layers, stars, the road in hairpins; the car's headlights snake down. Slow push-in. | Wind, distant engine, faint echo |
| 3.0 to 5.0 s | **Angle B**, chase camera behind the car: braking, the back steps out (the car body rotates 25° off the road line), taillight trails | Brake squeal, downshift blip, screech starts at 3.6 s |
| 5.0 to 10.0 s | **Split screen 2×2**, four equal 960×540 quadrants: A (top left), B (top right), C low at the apex (bottom left), D bonnet view with road rushing under (bottom right), all showing the same 5 seconds of the same drift | Engine in full revs, screech, all four angles heard as one mix |
| 10.0 to 13.0 s | **Angle C**, low by the apex: the car slides across the frame right to left, tyre smoke puffs, camera shake as it passes | Doppler pass (pitch falls as it goes by), pan right to left |
| 13.0 to 15.0 s | **Angle A** again: taillights disappear round the last bend; title *NIGHT PASS* fades in at 13.5 s; fade to black over the last 0.5 s | Engine fades into the distance, wind, echo |

The car's positions, angles and timings are fixed in `choreography.json` (in the asset pack), so both arms animate the
same moves and the checker can verify them. The arms decide **how** to build it, not **what** happens.

## The asset pack (made once, shared by both arms)

Made by a script before any run, with no downloads, and kept unchanged. Its checksums are recorded.

- **Pictures:** about 30 transparent PNG layers in a flat illustrated style: four ridge layers, the sky and stars,
  the road for each angle, a guardrail, the car from the side, rear, front and top with separate wheels, headlight
  and taillight glows, beam cones, smoke puffs and a moon. No animation, no video: all motion is the agent's job.
- **Sounds** (48 kHz WAV, made with numpy): an engine recorded at five steady revs (2000 to 7000 rpm), a brake squeal,
  a tyre screech loop, a gear change, wind and a night ambience. Making sounds is not what's tested; editing them is.
- **`choreography.json`:** per-shot keyframes for the car (position, angle, scale, slip angle), the revs over time,
  and when each screech starts and ends.
- **`BRIEF.md`:** the brief both agents get, identical except for one line naming their tools.

## The two arms

| | Arm N: niveuler (baseline, runs first) | Arm F: raw FFmpeg |
|---|---|---|
| Tools | niveuler 0.1.5, Python 3.11, numpy, FFmpeg 9.0.2 | Python 3.11, numpy, Pillow, FFmpeg 9.0.2; niveuler not installed |
| Brief line | "Use niveuler (its docs are in `docs/`)." | "Use FFmpeg and Python; niveuler is not available." |
| Environment | its own clean folder and venv | its own clean folder and a venv without niveuler |

Both arms:

- same model and effort;
- a fresh headless session (`claude -p --output-format stream-json`), with no memory, no skills and no earlier
  transcripts;
- same machine (Apple M4, 16 GB);
- no network downloads;
- a cap of 2 hours wall time and a token cap per round (set after the pilot).

Each agent may check its own work however it likes; neither sees the independent checker.

## The rounds

- **Round 0:** the first cut from the brief.
- **Round 1:** "Put the low apex shot (C) before the split screen, not after. Keep the film at 15 s, with the split
  screen still exactly 5 s."
- **Round 2:** "The screech is too loud, about 4 dB down. Bring the engine up during the split screen. Change the
  title to *NIGHT PASS · TOUGE* and hold it to the end."
- **Round 3:** "Also deliver a 1080×1920 vertical version for Instagram: the split screen stacked as 2×2 in the
  middle, the other shots cropped to follow the car."

The note texts are fixed now and sent to both arms word for word.

## What gets measured

### The agent

| Measure | How |
|---|---|
| Input, output, cache-read and cache-write tokens | from the session's stream-json, per round |
| Cost in dollars | as the CLI reports it, per round |
| Turns and tool calls; failed tool calls (non-zero exits, errors) | from the stream-json |
| Wall time, start to final file | per round |
| Renders started and renders that failed | counted from the commands run |

### Compute

| Measure | How |
|---|---|
| CPU time (user + system) of everything the agent starts | a psutil sampler on the whole process tree, every 0.5 s |
| Peak memory (RSS) of that tree | the same sampler |
| GPU busy % over time | `ioreg` (the Mac's "Device Utilization %"), every second |
| Chip temperature and throttling | the Mac heat guard's readings; a run waits for the chip to be below 60 °C first |
| Cold render of each final film | the arm's final script re-run 3 times with caches cleared: wall time, CPU time, peak memory |

Energy is **not** measured: the Mac's power meter (`powermetrics`) needs sudo.

### Space

| Measure | How |
|---|---|
| Peak disk used in the work folder | sampled every 2 s |
| Intermediate files: how many and how large | listed at the end of each round |
| Final file size and bitrate | ffprobe |
| Lossy generations of the picture | counted from the commands: each lossy encode a frame passes through |
| Cache size (niveuler arm) | at the end of each round |

### Time and space complexity

Big-O for a pipeline is measured, not assumed. After the runs, each arm's final script is run again at larger sizes:

- **Length:** 15, 30, 60 and 120 s (the choreography looped);
- **Split-screen size:** 2×2, 3×3 and 4×4 angles;
- **Layer count:** 10, 30, 60 and 120 layers.

A log-log fit of wall time, CPU time, peak memory and peak disk against each size gives the exponent k in O(nᵏ). A
pipeline that writes an intermediate file per step should show disk growing with length times steps; one FFmpeg pass
should show disk that stays flat beyond the output.

The agent's own complexity is measured as **cumulative tokens against rounds**: how steeply each note costs more.

### Is the film right? (an independent checker, written before the runs)

A script both arms never see checks every final file:

| Check | Pass mark |
|---|---|
| Length | 15.00 s ± 1 frame |
| Size, frame rate, codec | 1920×1080 (round 3 also 1080×1920), 25 fps, H.264 + AAC |
| Split screen | starts and ends within 1 frame of the brief's times; four quadrants of 960×540; the content moves in all four |
| Car where the choreography says | the red car's centre within 5% of the frame of its keyframed position, at 20 sampled times |
| Cuts | each within 2 frames of the brief's time |
| Loudness | −14 LUFS integrated ± 1 LU; true peak ≤ −1.0 dBTP |
| Screech | its onset within 0.2 s of the choreography's slip onset |
| Doppler | pitch falls during 10 to 13 s (round 0) |
| No faults | no black frames except the final fade, no frozen frames, sound and picture in sync |
| Notes applied | each round's change is there, and SSIM against the previous round shows nothing else changed where the note did not ask for it |

### By eye and ear

You watch both films from each round, labelled X and Y, not N and F. You rate each 1 to 5 for motion, the split screen,
sound and overall. It can't be fully blind, since you know the project, so these scores are reported beside the
measures, not mixed into them.

## How many runs

An agent doesn't do the same thing twice. **Step 1 is a pilot: one run per arm**, niveuler first as you asked. The pilot
gives the cost of a run. Then we decide on **3 runs per arm**, the minimum to see the spread. Every run is reported,
including failures. The best run is never reported alone.

## Fairness, and what could bias this

- **I built niveuler,** and the agent in both arms is a Claude model. To counter that: the plan, brief, notes and
  checker are fixed before any run; the checker, not the agent, judges; and everything is published, including a loss.
- **The model knows FFmpeg far better than niveuler.** FFmpeg is all over its training data, and niveuler is new.
  Arm N has to read niveuler's docs, and those tokens count. That's the real cost a new user's agent would pay.
- **No downloads in either arm,** so neither can fetch a ready-made car or sound.
- **Heat:** one run at a time, the chip below 60 °C before each, and temperatures recorded. A throttled run is marked.
- **Caches:** niveuler's cache is cleared before each run. It may be used within a run, as a user's would be.
- **Same brief:** the two briefs differ by one line, shown in `BRIEF.md`.

## Steps, and where your go is needed

1. **Asset pack:** PNG layers, sounds and the choreography, made by a script here. No downloads, no Blender. *Yours:
   a look at the layers.*
2. **Harness and checker:** the process and GPU samplers, the `claude -p` wrapper, the checker, and tests for the
   checker on deliberately broken films.
3. **Pilot, arm N:** one run, rounds 0 to 3. *Yours: the go, since it uses your Claude plan's tokens.*
4. **Pilot, arm F:** the same.
5. **Decide:** the caps and whether to do 3 runs per arm.
6. **Complexity runs:** each arm's final script at larger sizes. CPU-heavy, one at a time.
7. **Report:** tables and IEEE-style charts, every run listed.

## What this will not show

- Whether niveuler helps a person editing by hand; this is about agents.
- The cost of 3D work: Blender is left out on purpose.
- Energy use, without sudo.
- Other models or other machines: one model, one Mac.
