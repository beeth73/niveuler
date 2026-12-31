# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was
# not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Runs the notebooks in docs/notebooks top to bottom, writes them back with their outputs, and writes each as
one HTML file with its film playable at the top: CSS and JS inline, nothing fetched, so it opens offline.

    python scripts/build_notebooks.py              # every notebook
    python scripts/build_notebooks.py moonlight    # one

Each notebook runs in docs/notebooks and keeps what it makes in a folder of its own name beside it
(moonlight/: media and films, ignored by git). Before each rebuild the last film is kept as a 720p baseline in
that folder's baselines/, to compare versions. The page carries a 720p copy of the film, so it plays anywhere,
offline. Outputs name no one's machine: the home folder prints as ~. The build fails if a cell fails, or if the
page would load anything from the network.
"""
from __future__ import annotations

import base64
import os
import re
import subprocess
import sys
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from nbconvert import HTMLExporter

HERE = Path(__file__).resolve().parent.parent
DOCS = HERE / "docs" / "notebooks"
# name: (page title, the film shown at the top, its caption)
NOTEBOOKS = {
    "moonlight": ("Moonlight: The Met and Beethoven, cut with niveuler", "moonlight.mp4",
                  "The film this notebook makes, from eleven paintings and Beethoven's Adagio sostenuto, titled in English, "
                  "Marathi and Japanese."),
    "indo-gothic": ("Indo-Gothic: Bombay, then and now, cut with niveuler", "indo-gothic.mp4",
                  "The film this notebook makes: Bombay's Indo-Gothic buildings in the 1860s to 1900s and today, to "
                  "Imdad Khan's sitar and Caruso's tenor, both recorded in 1904, titled in English and Marathi."),
    "belle-epoque": ("Belle Époque: Ma chandelle est morte, a tour of niveuler 0.1.5", "belle-epoque.mp4",
                     "The film this notebook makes: Paris answers the oldest recorded song, from 1860, with electric "
                     "light, moving pictures, flight, colour and dance, to Debussy, Satie and Offenbach."),
    "room": ("A room of sound: a 5.1 film with niveuler 0.1.3", "room.mp4",
             "The film this notebook makes: niveuler's own example media, a scope frame and a warm print look, three "
             "sounds placed round the room. The page plays its stereo fold-down."),
}


def tidy(text: str) -> str:
    text = text.replace(str(DOCS) + os.sep, "")                 # paths print as the notebook sees them
    return text.replace(str(Path.home()), "~")


def clean(nb, name: str) -> None:
    for c in nb.cells:
        for o in c.get("outputs", []):
            if "text" in o:
                o["text"] = tidy(o["text"])
            for key, val in o.get("data", {}).items():
                if key.startswith("text/") and isinstance(val, str):
                    o["data"][key] = tidy(val)
            if o.get("output_type") == "error":
                sys.exit(f"{name} cell failed: {o['ename']}: {o['evalue']}")
        c.get("metadata", {}).pop("execution", None)


def preview(film: Path) -> bytes:
    """A 720p copy for the page: the full film stays in the notebook's folder, the page stays small."""
    out = film.with_name(film.stem + "-720p.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(film), "-vf", "scale=1280:-2", "-c:v", "libx264",
                    "-crf", "23", "-preset", "slow", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                    "-movflags", "+faststart", str(out)], check=True)
    return out.read_bytes()


def poster(film: Path, at: float = 6.0) -> str:
    """A frame from inside the film for the player to show before play: films that fade up start on black."""
    jpg = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(at), "-i", str(film), "-frames:v", "1", "-vf",
                          "scale=1280:-2", "-q:v", "4", "-f", "image2", "-c:v", "mjpeg", "pipe:1"],
                         check=True, capture_output=True).stdout
    return "data:image/jpeg;base64," + base64.b64encode(jpg).decode()


def baseline(film: Path) -> None:
    """Before a rebuild, the last film is kept as a 720p baseline, named by when it was made, in a baselines folder
    beside it (ignored by git, like the films): every version can be watched against the one before."""
    if not film.exists():
        return
    from datetime import datetime
    stamp = datetime.fromtimestamp(film.stat().st_mtime).strftime("%Y-%m-%d-%H%M")
    out = film.parent / "baselines" / f"{stamp}-{film.stem}-720p.mp4"
    if any(out.parent.glob(f"{stamp}-{film.stem}*")):
        return                                                  # this version is kept already
    out.parent.mkdir(exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(film), "-vf", "scale=1280:-2", "-c:v", "libx264",
                    "-crf", "23", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                    "-movflags", "+faststart", str(out)], check=True)
    print(f"kept the last film as {out.relative_to(HERE)}")


def build(name: str) -> None:
    title, film_name, caption = NOTEBOOKS[name]
    path = DOCS / f"{name}.ipynb"
    baseline(DOCS / name / film_name)
    nb = nbformat.read(path, as_version=4)
    nb.metadata["title"] = title
    os.environ.pop("NIVEULER_NOTEBOOK_OUT", None)
    NotebookClient(nb, timeout=None, kernel_name="python3", resources={"metadata": {"path": str(DOCS)}}).execute()
    film = DOCS / name / film_name
    clip = preview(film) if film.stat().st_size > 8e6 else film.read_bytes()
    clean(nb, name)
    nbformat.write(nb, path)
    exporter = HTMLExporter(template_name="lab", embed_images=True)
    exporter.mathjax_url = ""
    html, _ = exporter.from_notebook_node(nb)
    player = ('<div style="max-width:960px;margin:24px auto 8px;padding:0 16px">'
              '<video id="film" controls playsinline style="width:100%;border-radius:8px;background:#000" '
              f'poster="{poster(film)}" src="data:video/mp4;base64,{base64.b64encode(clip).decode()}"></video>'
              f'<p style="font:14px system-ui;color:#666;margin:6px 0 0">{caption} Press play (it has sound).</p></div>')
    body = html.index(">", html.index("<body")) + 1
    html = html[:body] + player + html[body:]
    # the notebook's own player names the full film in its folder, which a page on its own does not have:
    # it plays the copy above instead, so the film is in the page once
    html = re.sub(rf'<video([^>]*) src="{name}/[^"]+\.mp4"', r'<video\1 data-film', html)
    html = html.replace("</head>", "<style>video{max-width:100%;height:auto}</style></head>", 1)
    html = html.replace("</body>", "<script>for (const v of document.querySelectorAll('video[data-film]'))"
                        " { v.src = document.getElementById('film').src; v.poster = document.getElementById('film').poster; }</script></body>")
    html = re.sub(r'<script[^>]+src="https?://[^"]+"[^>]*>\s*</script>', "", html)
    remote = re.findall(r'(?:src|href)="(https?://[^"]+)"', html)
    loads = [u for u in remote if not re.search(
        r"\.(html?|io/?)(#.*)?$|github\.(com|io)|pypi\.org|ncs\.io|metmuseum|wikimedia|musopen", u)]
    if loads:
        sys.exit(f"{name}.html would load from the network: {loads[:3]}")
    if str(Path.home()) in html:
        sys.exit(f"{name}.html names this machine's home folder")
    out = path.with_suffix(".html")
    out.write_text(html, encoding="utf-8")
    print(f"{path.relative_to(HERE)} and {out.relative_to(HERE)} ({out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    os.environ.setdefault("PYDEVD_DISABLE_FILE_VALIDATION", "1")
    for n in sys.argv[1:] or list(NOTEBOOKS):
        build(n)
