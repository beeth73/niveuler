# Critique of niveuler (2026-12-26, before 0.1.0)

A critic's pass over the code at commit 9b570a8: 29 modules, about 5,700 lines, 150 test functions. Findings are ranked by how much harm they can do. "Confirmed" means it was reproduced; the rest come from reading the code. The sections below describe the code as it was then; the status table says what became of each finding.

What is already sound: no `shell=True`, `eval`, `exec` or `pickle` anywhere; every external program gets an argument list, not a shell string; plans refuse to write inside scanned folders, and that protection persists across processes through the catalog cache; caches are written to a `.part` file and renamed, so a crash never leaves half a cache; API keys are read from environment variables and never written to config; media goes to a non-local model only with `allow_media=True`.

## Status on 2026-12-26 (after the fixes)

| Item | Status | What was done |
|---|---|---|
| S1 | Fixed | `_net`: redirects to another host refused, so keys stay put (test reproduces the leak first). |
| S2 | Fixed | Plain http off this machine refused when a key or media is sent, at `models.add` and on every request. |
| S3, S8 | Fixed | `_ff.run`: inputs and outputs as absolute `file:` paths behind `-protocol_whitelist file,pipe`; URLs and `concat:` cannot be fetched. |
| S4 | Fixed (again, D49) | Agent tools read only media roots (`nl.config.set_media_roots`, `NIVEULER_MEDIA_ROOTS`); hidden folders and `~/Library` always refused. The second review found the defaults still included the folder the server started in, and the checks were case-sensitive; both fixed, and `verify` now obeys the same folders. |
| S5 | Fixed (again, D49) | Tool results say file text is data; strings, lists and whole results are capped, control and direction-override characters removed (D47). Error results now get the same treatment, and arguments are checked against the schema. |
| S6 | Partly | Canva's `mcp-remote` pinned; `pip-audit` in CI; CI installs pinned versions (`constraints/ci.txt`); setuptools 84.1 or later. Signed releases wait for the first release (D47). |
| S7 | Fixed (again, D49) | 400 MP pixel limit, which the FFmpeg fallback can no longer bypass (it did; found by the test); doctor warns about FFmpeg before 6. The second review found Pillow only refuses at twice its setting, so the real limit had been 800 MP; now exact. Fake photos and `%` in names are handled. |
| R2 | Fixed | Second review (D49): 16 findings with repro scripts, covering the MCP server, connector environment, timeline validation, protected saves, beats on silence, loudness notes, frame rates and config races. All fixed with tests first. |
| R3 | Fixed | QA round 2 of 3 (D50): 17 findings, including protection bypassed by letter case, `%` in folder names, private terms in git history (so publish only through the snapshot), unbounded title sizes, beats lost when tempo wanders, and Windows encoding and command-length limits. All fixed, tests first. |
| R4 | Fixed | QA round 3 of 3 (D52): no blockers; 12 findings, including a title that fit every option check but needed 10 GB to draw, an MCP client that froze on a chatty server and left servers running after a failed start, a temporary folder left by every planned burn, child-process output read in the system encoding on Windows, and font names used as paths. All fixed, tests first; the reviewer's own scripts re-run clean. |
| R5 | Fixed | Final check after the rename (D54): ready to publish; 7 small findings (bold font faces, thread-safe MCP sessions, CLI usage errors, tall titles kept in frame, font file names, two wordings). All fixed, tests first. |
| P1 | Partly | A private GitHub copy exists (2026-12-26) and CI runs there; `scripts/public_snapshot.sh` prepares a clean public history. A second maintainer needs the author. |
| P2 | Fixed | Doctor lists missing encoders and filters; .mp4 falls back from libx264 to VideoToolbox, OpenH264 or MPEG-4. |
| P3 | Fixed | Every FFmpeg/ffprobe call has a time limit (60 s probe; renders 5 min plus 30 s per second of film, other FFmpeg work 1 h; `NIVEULER_FFMPEG_TIMEOUT`); Whisper 2 h (D49). |
| P4 | Fixed | CI runs on Linux, macOS and Windows; its first run found four real problems (D46), the second passed every job. |
| P5, P6 | Fixed | Protection saved in config; `nl.plan.unprotect`, `niveuler protected --release`. |
| P7 | Fixed | Doctor shows every tool's path; `NIVEULER_WHISPER_CLI`, `NIVEULER_WHISPER_MODEL`, `NIVEULER_BLENDER` pin them. |
| Q1 | Fixed | ruff and mypy in CI (each found a real bug: a 2 px baseline offset, a crash on a silent connector); `timeline.py` split. |
| Q2 | Fixed | `NIVEULER_REQUIRE_FFMPEG=1` in CI fails the run when FFmpeg is missing. |
| Q3, Q4 | Fixed | `nl.scoring` (D44); pacing hears busyness; opt-in faces with YuNet, model checked by SHA-256 (D47). |
| Q5 | Fixed | Measured (T11): 4.6 GB for 40 shots; now 1.7 GB in lossless pieces (D45). |
| Q6 | Fixed | `docs/project/API.md`: stability levels and the deprecation rule. |
| Q7 | Fixed | `CONTRIBUTING.md` (DCO sign-off), `SECURITY.md`, issue and pull request templates. |
| Q8 | Fixed | MkDocs site builds strictly in CI, with a gallery drawn from the examples (D47). |
| Q9 | Fixed | MPL-2.0, chosen by the author on 2026-12-26: LICENSE (Mozilla's text, checked against SPDX's), a notice in every source file, NOTICE, package metadata (D48). |
| C1 to C5 | Fixed | D43; older FFmpeg converts the matrix only and still tags BT.709 (tested). Titles blend in gamma space by choice. |
| Privacy | Fixed | Trials, decisions, code comments and the diagram describe the author's material generically. |
| Web, CORS | Not needed yet | No server; the six rules apply when one is added. |

## Security

| # | Severity | Finding | Fix |
|---|---|---|---|
| S1 | High, confirmed | **API keys follow redirects.** `models._post` and the MCP HTTP client use `urllib`, whose redirect handler copies every header, including `x-api-key` and `Authorization`, to whatever host a 301/302/303 points at. A compromised or misconfigured endpoint can redirect and collect the key. | A redirect handler that refuses cross-host redirects (or drops auth headers), for both clients. |
| S2 | High | **Keys may travel over plain HTTP.** Nothing stops `base_url="http://api.example.com"` with `key_env` set; the key then crosses the network readable. | Refuse `http://` for non-local endpoints when a key or media is involved. |
| S3 | Medium | **FFmpeg is given whatever path or URL arrives.** Agent tools accept strings (`song=`, `film=`, `original=`); `https://...`, `concat:...` or `subfile,...` would make FFmpeg fetch or splice. FFmpeg 9 refuses playlists hidden behind a media extension (checked), but older builds (Ubuntu 22.04 ships 4.4) are weaker. | Pass inputs as `file:/abs/path` and add `-protocol_whitelist file,pipe` to every FFmpeg/ffprobe call, through one helper. |
| S4 | Medium | **The MCP server trusts any folder an agent names.** An agent (or a prompt injection inside a file it read) can scan, look at, and transcribe anything the user can read, such as `~/Documents`. | An allow-list of media roots in config; tools refuse paths outside it. |
| S5 | Medium | **Prompt injection rides back in media.** Transcripts, EXIF captions, file names and song tags reach the agent as plain text. | Return them as labelled data fields, mark them untrusted in tool descriptions, cap lengths. |
| S6 | Medium | **Supply chain.** The Canva preset runs `npx -y mcp-remote@latest`: whatever version is newest that day runs with the user's rights. Python dependencies have lower bounds only. | Pin `mcp-remote` to a reviewed version; lock files for CI; `pip-audit` in CI; signed releases (PyPI trusted publishing). |
| S7 | Low | **Parsers of untrusted files.** FFmpeg, LibRaw (rawpy) and Pillow have a history of memory-safety CVEs; Pillow's pixel limit is left at its default. | Document minimum safe versions; `doctor` warns about old FFmpeg; set `Image.MAX_IMAGE_PIXELS` deliberately. |
| S8 | Low | **Output names are not checked for a leading `-`.** FFmpeg would read such a name as an option. | Always pass resolved absolute output paths (one helper with S3). |

## Privacy of the author's own media

Checked on 2026-12-26 across every tracked file and the whole git history:

- No photo, clip, song or RAW file of the author's is in the repository. `tests/data` holds three FFmpeg colour-bar patterns (HEIC, AVIF, EXR); `docs/overview.png` is the architecture diagram. Tests use only `nl.example`, which generates its media on the machine. Demo renders were made in a temporary folder outside the repo.
- Commits carry a GitHub no-reply address, not a personal email.
- Fixed: the `sfx` docstring named the author's real folder; it now uses the same placeholder as the rest (`~/Movies/MyYear`).
- Done before release: `docs/project/TRIALS.md` described trials on the author's media with personal details (a song title, shot file names); it was reworded to describe the material generically, and the public snapshot checks every file against a private word list (D50).
- Rule kept from here on: tests and docs use generated media only; the author's files are used for trials on this machine and never committed.

## Web access and CORS

niveuler runs no web server today: its MCP server speaks over stdio, and its HTTP code is client-only (model endpoints, remote MCP servers). CORS is a rule browsers apply to servers' answers, so there is nothing to configure yet. It becomes essential the moment niveuler listens on a port, which two roadmap items do (MCP over Streamable HTTP, and the timeline viewer). For that server:

1. Listen on `127.0.0.1` only, never `0.0.0.0`, unless the user asks.
2. Check the `Origin` header of every request against an allow-list (by default none, plus the viewer's own origin), and answer 403 otherwise. The MCP specification requires this for HTTP servers, because a malicious web page could otherwise reach a local server through DNS rebinding.
3. Never answer `Access-Control-Allow-Origin: *`; echo only an allowed origin, with `Vary: Origin`.
4. Answer `OPTIONS` preflights with only the methods and headers used (`POST`, `GET`, `DELETE`; `content-type`, `mcp-session-id`, `mcp-protocol-version`), and expose `Mcp-Session-Id`.
5. Require a random per-session token for anything that writes, so an allowed page still cannot render or overwrite on its own.
6. Tests that a request from a foreign origin, a missing origin on a write, and a rebinding host name are all refused.

## Colour (at the time: no colour management; fixed in D43)

niveuler should work in one colour space, sRGB / Rec.709 (the same primaries and white point, the standard for web, phones and Instagram), and convert everything into it on the way in. Today it does not:

| # | Finding | Fix |
|---|---|---|
| C1 | Photos' ICC profiles are ignored. A Display P3 iPhone photo or an Adobe RGB camera JPEG is read as if it were sRGB, so colours come out duller or shifted. | Convert each still from its embedded profile to sRGB on decode (Pillow's ImageCms); RAW already develops to sRGB. |
| C2 | Video colour tags are not read. iPhone HDR clips (HLG or Dolby Vision, Rec.2020) mixed with sRGB photos look washed out or too bright. | Read `color_primaries`, `color_trc` and `colorspace` from ffprobe; tone-map HDR to SDR Rec.709 (`zscale` plus `tonemap`, or `libplacebo`) before the graph. |
| C3 | Renders are not tagged. Players then guess the colour space, and Rec.601 versus 709 guesses change skin tones. | Tag every output as BT.709 (`-color_primaries bt709 -color_trc bt709 -colorspace bt709`) and stills with an sRGB ICC profile. |
| C4 | Title colours, the scrim and the light effects assume sRGB but blend in gamma space. | Blend in linear light, then encode back to sRGB. |
| C5 | Nothing checks it. | A test that a P3 photo and an HLG clip both land inside sRGB with known colours, and `check()` warns when an output is untagged. |

## Single points of failure

| # | Finding | Effect | Fix |
|---|---|---|---|
| P1 | **One person.** One author, one machine, no remote, no backups of the repo. | A lost laptop loses the project; nobody else can review or release. | Push to a remote (with a go-ahead), add a second maintainer before 1.0. |
| P2 | **FFmpeg is everything.** Probe, decode, render, check: all of it. Builds differ (this one lacks `drawtext`; some lack `libx264`). | A missing encoder fails late, mid-render. | `doctor` lists required encoders and filters; `plan()` checks them before `apply()`; fall back (`libx264` → `libopenh264` → `mpeg4`). |
| P3 | **No timeouts on most subprocesses.** Only Blender, `integrations` and HTTP have one. | One corrupt file can hang `scan()` or a render forever, which matters most for unattended agent use. | A timeout on every call, scaled by duration. |
| P4 | **macOS is the only tested system.** Windows paths, fonts and `APPDATA` handling are written but have never run. | The "Linux, Windows, macOS" promise is unverified. | CI on all three (with FFmpeg installed) before any release. |
| P5 | **The catalog cache is the protection list.** Clearing `NIVEULER_CACHE` removes the memory of which folders hold originals. | After a cache wipe, a plan could write next to originals. | Keep the protected list in config (not cache), and never write into any folder containing media unless asked. |
| P6 | **Protection only grows.** There is no `unprotect`; scanning `~` once protects the whole home folder forever. | Outputs anywhere under home get refused. | `nl.plan.unprotect(folder)` and a `niveuler protected` listing. |
| P7 | **Whisper and Blender are found by path guessing.** | Upgrades move binaries; transcription or effects silently vanish. | `doctor` shows what was found and where; config can pin paths. |

## Quality and design

| # | Finding | Fix |
|---|---|---|
| Q1 | No linter, type checker or coverage. `timeline.py` (592 lines) and `text.py` (408) do too much. | `ruff`, `mypy --strict` on public modules, coverage target; split `timeline.py` into model, operations and render. |
| Q2 | Eleven test files skip when FFmpeg is missing, so a machine without it "passes" with most of the media logic untested. | CI must have FFmpeg and fail on skips there. |
| Q3 | Shot choice is naive: any clip over 4 s, starting at 1.0 s. | Score sharpness, exposure, faces and motion; choose the best in-point (see Additions). |
| Q4 | Pacing only listens to loudness; even songs give near-uniform shots (T10: 1.62 to 2.28 s). | Add onset density and section labels from the song map. |
| Q5 | Rendering is one big FFmpeg graph held in memory; long cuts on 16 GB machines will strain. | Render in chunks at phrase boundaries, joined losslessly; measure memory in a trial. |
| Q6 | The public API is not frozen; names were renamed during development (`nl.theme` is a function, the module is `_theme_module`). | An API review and a deprecation policy before 0.1.0. |
| Q7 | No contributing guide, code of conduct, security policy or issue templates. | `CONTRIBUTING.md` (with DCO sign-off), `SECURITY.md` (how to report privately), templates. |
| Q8 | No user documentation site; docstrings are good but only reachable in code. | A docs site (MkDocs) with a gallery built from `nl.example`, as seaborn's is. |
| Q9 | No licence yet (MPL-2.0 is the leading choice). | LICENSE, SPDX headers, NOTICE crediting FFmpeg, Pillow, HarfBuzz and others. |

## What more can be added

Ordered by value to the person making a film.

1. **Shot scoring and best moments.** Rank clips by sharpness, exposure, faces, smiles and motion; choose each clip's best in-point instead of 1.0 s. The largest jump in cut quality available.
2. **Cut by words.** Edit a talking clip by deleting words from its transcript (Descript's idea); the word timings already exist.
3. **Story structure.** Group by place (GPS) and day; open with an establishing shot, close on a strong still; keep one person's clips together.
4. **Reframing for vertical.** Track the subject (face or saliency) so a 16:9 clip cropped to 9:16 keeps the person in frame, instead of a fixed centre crop.
5. **Stabilisation and colour match.** FFmpeg's `vidstab` for handheld clips; match shots shot on different cameras to one look.
6. **FCPXML export,** next to OTIO, for Final Cut users.
7. **Preview proxies.** Low-resolution fast renders for review, full quality only at the end.
8. **A small web or notebook viewer** for a timeline: shots as thumbnails on the song's waveform, drag to reorder, saved back to JSON.
9. **Undo history** for timelines (every operation recorded, like the manifest).
10. **Packaging:** PyPI release, conda-forge (which can bring FFmpeg along), and a `doctor --fix` that tells you exactly what to install on each system.
