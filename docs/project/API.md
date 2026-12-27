# Public API and stability

niveuler is at 0.1.2: an alpha. This page says which names are meant to last, so code and agents can rely on them, and how they will change.

## Levels

- **Stable**: will keep its name, arguments and meaning through 0.x. A change goes through a deprecation (below).
- **Provisional**: likely to stay, but arguments or results may still change in a minor release, with a CHANGELOG entry.
- **Experimental**: new, and not yet tried against the real services it talks to. It may change or go in any release. Nothing outside it depends on it, so a problem there cannot reach the rest; tests check this (D55).
- **Internal**: names starting with `_` (such as `_ff`, `_render`, `_color`). Use at your own risk; they change without notice.

## Names

| Area | Names | Level |
|---|---|---|
| Media table | `nl.scan`, `lib.nl.paths/photos/videos/sounds`, `lib.nl.copies`, `lib.nl.unique`, `lib.nl.look` | Stable |
| Making a cut | `nl.Timeline` (`add`, `song`, `title`, `snap`, `dissolve`, `cuts`, `duration`, `save`, `load`, `plan`, `review`, `check`, `to_otio`), `lib.nl.timeline` | Stable |
| Pacing and choice | `Timeline.pace`, `Timeline.best_moments`, `lib.nl.timeline(order=, pace=, pick=, best=, day_breaks=)`, `lib.nl.scores`, `nl.scoring` | Provisional |
| House style | `nl.Theme`, `nl.set_theme`, `nl.theme` (context manager), presets `instagram`, `youtube`, `broadcast`, `master` | Stable |
| One-liners | `nl.title`, `nl.subtitle`, `nl.light`, `nl.example` | Stable |
| Judging | `nl.critique.review`, `nl.picture.measure`, `nl.picture.drift`, `nl.look` | Stable |
| Text | `nl.text.card`, `render`, `write_subtitles`, `read_subtitles`, `burn_plan`, `mux_subtitles_plan`; `nl.fonts` | Provisional |
| Sound | `nl.sound.analyze`, `nl.sound.Mix`, `nl.sfx`, `nl.layouts` (`get`, `convert`, `matrix`, `fold_down`), theme `channels` and the `cinema` preset; `Mix.track`, `Mix.stems`, `place(pan=, track=)`, `layouts.pan_gains`, `MixResult.stems_plan`, `Timeline.stems_plan` | Provisional |
| Speech | `nl.speech.transcribe` | Provisional |
| Effects | `nl.effects` | Provisional |
| Safety | `nl.plan.Plan`, `plan.protect`, `plan.unprotect`, `plan.protected`, `nl.config.media_roots`, `set_media_roots` | Stable |
| Records | `nl.Manifest`, `nl.manifest.diff` | Stable |
| Agents | `nl.tools.describe`, `nl.tools.call`, the tool names and their arguments, `nl.mcp.serve` | Provisional |
| Models and connectors | `nl.models` (`add`, `ask`, `describe`), `nl.mcp.connect`, `nl.mcp.add_connector`, the Canva preset | Experimental |
| Command line | `niveuler cut`, `doctor`, `tools`, `mcp`, `protected` | Provisional |

### What "experimental" means for models and connectors

Tests run these against fake servers that niveuler starts for itself. Those tests prove what niveuler sends and refuses: both wire formats, pictures shrunk to 1024 px, keys read only from the environment and never sent over plain http or to another host, media refused to remote endpoints without `allow_media=True`, and clear errors. In 0.1.1 `nl.models` was also run against a real local vision model, Qwen2.5-VL-3B through llama.cpp's server (D60): text questions, describing a photo and a video's middle frame, two pictures at once, the answer cache, the privacy fields and the error when the server is down all worked, and colours reached the model faithfully. They have still **not** been run against:

- a cloud model (OpenAI, Anthropic and the rest), so the Anthropic wire format and each provider's quirks are untested against the real services;
- a real outside MCP server, including Canva through `mcp-remote`.

Answer quality is the model's: the 3B model described scenes well but misjudged which picture was taller, which niveuler had sent correctly.

Reports from people who try them are welcome (see CONTRIBUTING). The MCP *server*, which gives agents niveuler's own tools, is tested end to end and is not experimental.

A naming note: `nl.theme` is the context manager (`with nl.theme("instagram"): ...`); the module holding it is `niveuler.theme`, reached with `from niveuler.theme import ...` or `sys.modules["niveuler.theme"]` (`import niveuler.theme as T` gives the function too, since Python takes the attribute). The short name went to the call people use most, as `seaborn.axes_style` does.

## How names change

1. The old name keeps working for at least one minor release and emits a `DeprecationWarning` that names the replacement.
2. The CHANGELOG lists the change under "Deprecated", and a decision entry says why.
3. Removal happens in a later minor release, never in a patch release.

After 1.0, stable names change only in a major release.
