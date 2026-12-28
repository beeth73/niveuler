# Troubleshooting

Start with `niveuler doctor`: it lists what this machine has and what each missing piece would add.

## A title is refused

niveuler refuses a title it cannot draw correctly rather than draw it wrong. In Indic, Arabic or Hebrew script it
needs text shaping (FriBiDi; see [Installing](install.md)) and a font with the script; a missing font is named in
the message, with where to get a free one (Noto). `nl.fonts.add(folder)` adds your own fonts, and `nl.fonts.google("Noto Sans Devanagari")` fetches a free one (see [Fonts](../howto/fonts.md)).

## A plan is refused

`print(plan)` says why. The usual reasons: the output already exists (pass `overwrite=True`), or it is inside a
folder you scanned (write somewhere else; `niveuler protected` lists those folders).

## The film is quieter than the target

A note on the result says so. A song with sharp peaks cannot reach -14 LUFS without clipping or heavy limiting;
niveuler limits a few dB at most, then holds the whole mix lower rather than squash it.

## A file is missing from the table

It is not missing: look at the `error` column. A file that cannot be read stays in the table with the reason.

## Something hangs

A stuck FFmpeg run is stopped after a while; set `NIVEULER_FFMPEG_TIMEOUT` to change how long. A long render
prints progress with `niveuler[progress]` installed.

## Reporting a problem

Open an issue at <https://github.com/beeth73/niveuler/issues> with what you ran, what happened, and the output of
`niveuler doctor`. Please do not attach personal photos or films; the sample media (`nl.example`) is usually enough
to show a problem.
