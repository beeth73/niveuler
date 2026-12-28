# Sound in 0.1.3: where it stands

Status of the sound part of 0.1.3, as of 2026-12-28 (updated the same day, after effects). The full list, with the rest of 0.1.3, is in the
[roadmap](ROADMAP.md); each finished item has a decision entry in [DECISIONS](DECISIONS.md).

**5 of 9 items done.** Work is on the `dev` branch; `main` stays at the released 0.1.2 until 0.1.3 ships.

## Done

| Item | What it gives | Decision |
|---|---|---|
| Channel layouts | mono, stereo, quad, 5.1 and 7.1 through reading, mixing, metering, limiting and writing; theme `channels`; the `cinema` preset (5.1, -24 LUFS); voices in the centre speaker | D63 |
| 5.1 delivery (in part) | six AAC channels in .mp4; multichannel WAV and FLAC tagged with their speakers | D63 |
| Tracks, buses and stems | `place(track=)`, `Mix.track()` with volume, mute, solo and volume automation; each bus as a stem; `Timeline.stems_plan()` | D64 |
| Panning and moving sounds | `place(pan=)` by angle or name ("rear left"), or keyframes for a sound that moves; equal-power, LFE untouched | D64 |
| Effects | EQ, high and low cuts, shelves, compressor, gate, de-esser, reverb (five rooms), delay; named settings; on tracks, buses and a cut's tracks (`tl.effects`) | D66 |

All measured, none yet listened to on a surround system.

## Left

1. **The rest of 5.1 delivery:** AC-3 output, and an automatic stereo fold-down (with a note) for destinations that
   take only stereo, such as Instagram and phones.
2. **A critic for surround mixes:** loudness over every channel, the stereo fold-down checked, phase, silent channels,
   the LFE.
3. **AI-made sound effects** through `nl.models`: text to sound and Foley from the video; never bundled, licences
   recorded.
4. **Spatial sound** (stretch goal): Ambisonics for 360-degree video and a binaural render for headphones.
5. **A showcase notebook:** a short film with sound placed round the room in 5.1, as Moonlight was for 0.1.2.

Out of scope for 0.1.3: Dolby Atmos and a visual mixer.
