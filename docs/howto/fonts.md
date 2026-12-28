# Fonts: your own, and Google Fonts

Titles and subtitles can use any font on your machine, a font file or folder you give niveuler, or a family from
[Google Fonts](https://fonts.google.com). Once a font is known, you name it by its family, such as
`font="Playfair Display"`. That works in a title, in the house style and in a saved timeline.

Only `nl.fonts.google` uses the network, and only the first time for each family. Everything else on this page
works offline.

## What is here already

```python
import niveuler as nl

print(nl.fonts.available())                 # every family, its scripts, and where it came from
nl.set_theme(font="serif")                  # or "sans", "display", "mono": the best face of that kind here
nl.set_theme()
```

`nl.fonts.available().table` is a pandas table with a `source` column: `system` for your computer's fonts,
`yours` for fonts you added, and `google` for fonts fetched from Google Fonts.

## Your own font files

```{code-block} python
nl.fonts.add("~/Downloads/Brand Sans.otf")               # one file: returns ["Brand Sans"]
nl.fonts.add("~/Design/type", keep=True)                 # a folder, remembered for later sessions
tl.title("Launch day", font="Brand Sans", bold=True)
```

niveuler reads `.ttf`, `.otf`, `.ttc` and `.otc` files, and the web fonts `.woff` and `.woff2`.

- **Web fonts** are converted once into ordinary font files in niveuler's cache. Your file is never changed.
- **WOFF2** files also need the `brotli` package (`pip install brotli`). Without it, niveuler says so.
- **Variable fonts** (one file for every weight, often named like `Inter[wght].ttf`) are made into a static Regular
  and a static Bold. A bold title then gets the real Bold, not the thin default.
- **`keep=True`** writes the path to `fonts.json` in niveuler's settings folder, so later sessions find the font
  too. Without it, the font lasts until Python exits.
- **A folder** is searched again on each scan, so fonts you drop into it later are found too.
- **`nl.fonts.forget(path)`** stops using a file or folder you added.

You can still pass a font file from Python, as in `nl.title("clip.mp4", "Day one", font="~/fonts/Brand.otf")`. A
saved timeline and an agent's titles may only name a family, never a file, so a timeline from someone else can't
make niveuler open a path of its choosing. Add the file first, then name its family.

The `NIVEULER_FONTS` setting (folders, separated as `PATH` is) works as it always has, now with web fonts and
variable fonts too.

## Google Fonts

```{code-block} python
nl.fonts.google("Playfair Display")                       # Regular and Bold, fetched once
nl.fonts.google("Inter", weights=(300, 400, 700), italic=True)
tl.title("Our year", font="Playfair Display", bold=True)
```

Use the family name as fonts.google.com shows it, with its spaces. `nl.fonts.google` does four things:

- It asks Google's public font service for the weights you asked for. Regular (400) and Bold (700) are the
  default.
- It downloads each file into niveuler's cache under `fonts/google/<family>/`.
- It saves the family's licence beside the files, from Google's own font repository, and writes `source.json`
  with where they came from and when.
- It returns the family name to pass as `font=`.

**After the first fetch**

- The second call doesn't go to the network.
- A weight the family doesn't have is skipped with a warning. A name Google doesn't have is refused, with the
  reason.
- `refresh=True` fetches the files again.

**What goes to the network.** This is the only niveuler call that fetches fonts, and it runs only when you call it.
It contacts `fonts.googleapis.com`, `fonts.gstatic.com` and `raw.githubusercontent.com`, over https. It sends the
family name and nothing else. Agents can name a font that's already fetched, but they can't fetch one.

**Licences.** Every family on Google Fonts is free to use in films, including paid work, under the SIL Open Font
License, the Apache License or the Ubuntu Font Licence. Which one applies is in `source.json` and `LICENCE.txt`.

From the command line:

```{code-block} bash
niveuler fonts                              # families found, by source
niveuler fonts google "Playfair Display"    # fetch, with --italic for the italics
niveuler fonts add ~/Design/type            # add and remember a file or folder
niveuler fonts forget ~/Design/type
```

## Scripts other than Latin

Each part of a title is drawn in a font that has its letters, so one line can mix English, Marathi and emoji. A
font you name is used wherever it has the letters, and niveuler falls back to an installed font for the rest.
Google's Noto families cover nearly every script, so `nl.fonts.google("Noto Sans Devanagari")` gives you a
Devanagari font on a machine that has none.
