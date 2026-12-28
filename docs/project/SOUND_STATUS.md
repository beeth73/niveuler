# Sound in 0.1.3: where it stands

Status of the sound part of 0.1.3, as of 2026-12-28 (updated the same day, after effects, AC-3 and the surround critic). The full list, with the rest of 0.1.3, is in the
[roadmap](ROADMAP.md); each finished item has a decision entry in [DECISIONS](DECISIONS.md).

**7 of 9 items done.** Work is on the `dev` branch; `main` stays at the released 0.1.2 until 0.1.3 ships.

## Done

| Item | What it gives | Decision |
|---|---|---|
| Channel layouts | mono, stereo, quad, 5.1 and 7.1 through reading, mixing, metering, limiting and writing; theme `channels`; the `cinema` preset (5.1, -24 LUFS); voices in the centre speaker | D63 |
| 5.1 delivery | six AAC channels in .mp4; multichannel WAV and FLAC tagged with their speakers | D63 |
| Surround critic | silent speakers, phase, cancelling in the fold-down, the LFE (above 120 Hz, bass only there), the fold-down's loudness and peak; `review().channels`; the mixer holds the fold-down under the ceiling | D70 |
| AC-3 and fold-down | AC-3 and E-AC-3 (theme `audio_codec`) with dialogue and downmix levels set to the mix; `max_channels` folds a wider mix down for stereo-only places such as Instagram, before loudness | D69 |
| Tracks, buses and stems | `place(track=)`, `Mix.track()` with volume, mute, solo and volume automation; each bus as a stem; `Timeline.stems_plan()` | D64 |
| Panning and moving sounds | `place(pan=)` by angle or name ("rear left"), or keyframes for a sound that moves; equal-power, LFE untouched | D64 |
| Effects | EQ, high and low cuts, shelves, compressor, gate, de-esser, reverb (five rooms), delay; named settings; on tracks, buses and a cut's tracks (`tl.effects`) | D66 |

All measured, none yet listened to on a surround system.

## Left

1. **AI-made sound effects** through `nl.models`: text to sound and Foley from the video; never bundled, licences
   recorded.
2. **Spatial sound** (stretch goal): Ambisonics for 360-degree video and a binaural render for headphones.
3. **A showcase notebook:** a short film with sound placed round the room in 5.1, as Moonlight was for 0.1.2.

Out of scope for 0.1.3: Dolby Atmos and a visual mixer.
