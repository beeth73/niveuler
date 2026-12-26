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
- [ ] Try `nl.models` against one cloud model; move it out of Experimental when it holds (D55)
- [ ] Try the Canva connector against the real service
- [x] Fuzz the MCP server and timeline loader with generated input: three loader crashes found and fixed (D59)

## Later

- [ ] Follow a changing tempo: beats per section, not one tempo per song (D50 notes the change; it does not yet follow it)
- [ ] Cut by transcript words (Descript's idea, local)
- [ ] OpenTimelineIO import, and FCPXML export
- [ ] Resolve adapter: conform, render and read back through Resolve's scripting (today it is only detected)
- [ ] Source plugins, off by default: yt-dlp and others into `incoming/` only, with source and licence recorded (today yt-dlp is only detected)
- [ ] Dates from file names, for screenshots and chat images
- [ ] A crossfade helper in the mix bus
- [ ] VFX recipes: named, versioned effects recorded in the manifest, so every effect can be rebuilt
- [ ] Bridges to other editors (`video-use` and similar): import their edit, then verify, critique and protect
- [ ] Reframing for vertical; stabilisation (needs an FFmpeg with vidstab); grouping by place
- [ ] Perceptual duplicate finder; labels that survive rescans
- [ ] Title safe areas per platform; visual regression tests; a performance budget in CI (see QA.md, "Not covered yet")
