# Public API and stability

niveuler is at 0.1.4 (*Indo-Gothic*): an alpha. This page says which names are meant to last, so code and agents can rely on them, and how they will change.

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
| Holds and rhythm *(new in 0.1.5)* | `Timeline.hold`, `breathe`, `reveal`, `rhythm`, `intensity`; `Shot.hold` | Provisional |
| Sound that leads *(new in 0.1.5)* | `Timeline.prelap`, `Timeline.postlap`, `Timeline.cut_sound` | Provisional |
| Sync and multicam *(new in 0.1.5)* | `nl.sync`, `nl.multicam` | Provisional |
| Speed and title spots *(new in 0.1.5)* | `Timeline.speed`, `Timeline.freeze`, `Timeline.title_spot`; `Shot.speed`, `Shot.reverse`, `Shot.freeze` | Provisional |
| Pacing and choice | `Timeline.pace`, `Timeline.best_moments`, `lib.nl.timeline(order=, pace=, pick=, best=, day_breaks=)`, `lib.nl.scores`, `nl.scoring` | Provisional |
| House style | `nl.Theme`, `nl.set_theme`, `nl.theme` (context manager), presets `instagram`, `youtube`, `broadcast`, `master` | Stable |
| One-liners | `nl.title`, `nl.subtitle`, `nl.light`, `nl.example` | Stable |
| Judging | `nl.critique.review`, `nl.picture.measure`, `nl.picture.drift`, `nl.look` | Stable |
| Text | `nl.text.card`, `render`, `write_subtitles`, `read_subtitles`, `burn_plan`, `mux_subtitles_plan`; `nl.fonts` | Provisional |
| Sound | `nl.sound.analyze`, `nl.sound.Mix`, `nl.sfx`, `nl.layouts` (`get`, `convert`, `matrix`, `fold_down`), theme `channels` and the `cinema` preset; `Mix.track`, `Mix.stems`, `place(pan=, track=)`, `layouts.pan_gains`, `MixResult.stems_plan`, `Timeline.stems_plan` | Provisional |
| Speech | `nl.speech.transcribe`, `nl.speech.by_script` (0.1.5) | Provisional |
| Effects | `nl.effects` | Provisional |
| Safety | `nl.plan.Plan`, `plan.protect`, `plan.unprotect`, `plan.protected`, `nl.config.media_roots`, `set_media_roots` | Stable |
| Records | `nl.Manifest`, `nl.manifest.diff` | Stable |
| Agents | `nl.tools.describe`, `nl.tools.call`, the tool names and their arguments, `nl.mcp.serve` | Provisional |
| Models and connectors | `nl.models` (`add`, `ask`, `describe`, `ExperimentalWarning` (0.1.5)), `nl.mcp.connect`, `nl.mcp.add_connector`, the Canva preset | Experimental |
| Delivery *(new in 0.1.3)* | `Timeline.export`, `Timeline.copy`, `nl.exports`, `nl.sizes`, `nl.size`, safe areas in titles; theme `audio_codec`, `video`, `quality` | Provisional |
| Looks *(new in 0.1.3)* | `nl.recipes`, theme `recipe=`, `Timeline.grade`, `Timeline.letterbox`, `nl.grade` (`make`, `describe`, `read_cube`, `bars`); `nl.grade.CannotConvertColour` (0.1.5) | Provisional |
| Voices and effects *(new in 0.1.3)* | `Timeline.narrate`, J and L cuts (`lead=`, `tail=`), `Timeline.sound`, `Timeline.effects`, `Timeline.volume`, `Timeline.room`, `Timeline.repeats`, `Timeline.subtitles_plan`; `nl.dsp` (EQ, compressor, gate, de-esser, delay, reverb, `chain`; `denoise`, `wind`, `noise_floor_db` in 0.1.5) | Provisional |
| Spatial sound *(new in 0.1.3)* | `nl.spatial` (`binaural`, `hrirs`, `head_response`, `ambisonics`, `encode`, `decode`, `write_ambix_plan`) | Provisional |
| Files *(new in 0.1.3)* | `nl.audio` (`read`, `info`, `loudness`, `peak_db`, `write_plan`), `nl.picture.info`, `nl.fonts.google`, `nl.terminal` | Provisional |
| Editing *(new in 0.1.4)* | `Timeline.split`, `trim`, `move`, `swap`, `insert`, `replace`, `remove`, `nudge`, `Timeline.edits`, `nl.timecode` | Provisional |
| Layers *(new in 0.1.4)* | `Timeline.layer` (keyframes, blends, `ease=`, `steps=`), the layer notes and the critic's layer checks | Provisional |
| Music *(new in 0.1.4)* | several songs (`Timeline.song(at=, crossfade=, match=)`, `Timeline.songs`), `Timeline.snap(follow="voice")`, `Timeline.end(on="cadence")`, tala cycle maps | Provisional |
| Trust *(new in 0.1.4)* | `nl.notes` (`Note`, `of`, `without`), `Timeline.accept`, `Timeline.silenced`, `Timeline.disclose`, `Timeline.altered`, `nl.config.Refused`, `from_agent=` | Provisional |
| Interchange *(new in 0.1.4)* | `Timeline.to_otio`, `Timeline.from_otio`, `Timeline.to_edl` | Provisional |
| Sound *(new in 0.1.4)* | `nl.audio.clean` and its `Cleaned` result | Provisional |
| Judging *(new in 0.1.4)* | `nl.critique.same`, the "jump" check (`Rules(max_jump_lu=)`) | Provisional |
| Scenes in Blender *(new in 0.1.4)* | `nl.scene.title`, `nl.scene.drawing`, `nl.scene.carved`, `Scene.render`, `Scene.key`. Experimental because the renders need Blender, which CI does not have: the recipes are tested there, the pictures only on a machine with Blender | Experimental |
| Captions *(new in 0.1.5)* | `nl.captions` (`check`, `two_script`, `verses`, `scc`, `weight_match`, `place`, `tap`) | Provisional |
| Archive *(new in 0.1.5)* | `nl.archive` (`restoration`, `label`, `pitch`, `find_tone`), `Manifest.add_restoration` | Provisional |
| Consent *(new in 0.1.5)* | `nl.consent` (`Register`, `ConsentRefused`); `Timeline.consent`, asked by `Timeline.plan` | Provisional |
| Anchored cues *(new in 0.1.5)* | `Timeline.cue`, `Timeline.cue_sheet`, `Timeline.calls` | Provisional |
| Proposals *(new in 0.1.5)* | `Timeline.propose_transitions`, `Timeline.accept_transitions`, `Timeline.rhymes`, `Timeline.colour_story`, `Timeline.kuleshov` | Provisional |
| Pipeline *(new in 0.1.5)* | `nl.select`, `nl.load_selects`, `nl.stringout`, `nl.dailies`; `Timeline.notes_import`, `Timeline.address`, `Timeline.decline`, `Timeline.notes_table`, `Timeline.konte`, `Timeline.from_konte`, `Timeline.client_notes` | Provisional |
| Performance *(new in 0.1.5)* | `nl.takes`; `Timeline.integrity`, `Timeline.renditions` (renditions are not flagged as repeats or jump cuts) | Provisional |
| From #21 *(new in 0.1.5)* | `Timeline.vow`, `Timeline.vow_reasons`, `Timeline.drop_out`, `Timeline.drop_bar`, `Timeline.grade_arc`, `Timeline.intensity_report`, `Timeline.gallery_walk`, `Timeline.acts`, `Timeline.act_rhythm`, `Timeline.show_report`, `Timeline.drone`, `Timeline.solo`, `Timeline.repeat_bar`, `Timeline.pada`, `Timeline.look_state`, `nl.answer`; `Timeline.snap("against")` | Provisional |
| Delivery *(new in 0.1.5)* | `Timeline.deliver`, `Timeline.textless`; `Timeline.stems_plan(mne=True)` | Provisional |
| Masks *(new in 0.1.5)* | `nl.masks` (also `moving_shape`, `cut`, `save`, `records_of`, `passes`, `composite`) (`shape`, `luma_key`, `colour_key`, `apply`, `multiplane`) | Provisional |
| Vow *(new in 0.1.5)* | `nl.vow` (`Vow`, `VowCheck`) | Provisional |
| Photographs by year, openers *(new in 0.1.5)* | `nl.archive.by_year`, `nl.archive.table`; `openers` (in `niveuler._pipeline` until the public names are added) | Provisional |
| Kuleshov, hardware encoders *(new in 0.1.5)* | `kuleshov` (in `niveuler._proposals` until the public name is added), `integrations.parse_hardware_encoders` | Provisional |
| Show report, acts *(new in 0.1.5)* | `nl.showreport` (`report`, `acts`, `ShowReport`) | Provisional |
| Two nights, self-tapes *(new in 0.1.5)* | `nl.align_nights`, `nl.weave`, `nl.selftape` | Provisional |
| Turnovers and specs *(new in 0.1.5)* | `nl.turnover`, `nl.delivery` (`load_spec`, `check`, `deliver`, `compare`, `SpecCheck`) | Provisional |
| Stills and masks, mixed speech *(new in 0.1.5)* | `nl.masks.behind`, `blur_background`, `grade_apart`, `double_exposure`, `cut_cached`; `nl.speech.transcribe_mixed`; `Register.faces_without_consent` | Provisional |
| Stages in Blender *(new in 0.1.5)* | `nl.scene.stage`, `Stage` (`poly`, `rect`, `disc`, `ring`, `glow`, `haze`, `text`, `lamp`, `group`, `camera`, `shake`, `frame_size`, `scene`, `render`, `describe`), `Node.key`, `Node.fade`, `Node.place`, `Node.recolour`, `Node.attach`, `StageError`. Experimental for the same reason as the 0.1.4 scenes: the recipe is tested in CI, the pictures only on a machine with Blender | Experimental |
| Command line | `niveuler cut`, `doctor`, `tools`, `mcp`, `protected`, `fonts`, `exports`, `help` | Provisional |

### What "experimental" means for models and connectors

Tests run these against fake servers that niveuler starts for itself. Those tests prove what niveuler sends and refuses: both wire formats, pictures shrunk to 1024 px, keys read only from the environment and never sent over plain http or to another host, media refused to remote endpoints without `allow_media=True`, and clear errors. In 0.1.1 `nl.models` was also run against a real local vision model, Qwen2.5-VL-3B through llama.cpp's server (D60): text questions, describing a photo and a video's middle frame, two pictures at once, the answer cache, the privacy fields and the error when the server is down all worked, and colours reached the model faithfully. They have still **not** been run against:

- a cloud model (OpenAI, Anthropic and the rest), so the Anthropic wire format and each provider's quirks are untested against the real services;
- a real outside MCP server, including Canva through `mcp-remote`.

Answer quality is the model's: the 3B model described scenes well but misjudged which picture was taller, which niveuler had sent correctly.

Since 0.1.5 they say so when used: a cloud endpoint (language, vision or sound) and an outside connector each give one
`nl.models.ExperimentalWarning` a session. They are also frozen: no new features until they have been tested against a
real service. Reports from people who try them are welcome (see CONTRIBUTING). The MCP *server*, which gives agents niveuler's own tools, is tested end to end and is not experimental.

A naming note: `nl.theme` is the context manager (`with nl.theme("instagram"): ...`); the module holding it is `niveuler.theme`, reached with `from niveuler.theme import ...` or `sys.modules["niveuler.theme"]` (`import niveuler.theme as T` gives the function too, since Python takes the attribute). The short name went to the call people use most, as `seaborn.axes_style` does.

Names new in 0.1.3 start as provisional: they have been used in whole films (*Moonlight* and *A room of sound*)
and are likely to stay, but a later minor release may still change their arguments, with a CHANGELOG entry.

## How names change

1. The old name keeps working for at least one minor release and emits a `DeprecationWarning` that names the replacement.
2. The CHANGELOG lists the change under "Deprecated", and a decision entry says why.
3. Removal happens in a later minor release, never in a patch release.

After 1.0, stable names change only in a major release.
