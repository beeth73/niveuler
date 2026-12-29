# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Draw the README's picture of what niveuler does, in a light and a dark version.

    python scripts/overview.py            # writes docs/overview.svg, docs/overview-dark.svg and their PNGs

The words live here, so the picture is changed with the library: edit a box, run this, commit all four files.
PNGs are made with rsvg-convert (librsvg), at twice the drawing's size.
"""
from __future__ import annotations

import shutil
import subprocess
from html import escape
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"
W = 760

LIGHT = dict(bg="#FAFAF7", ink="#2C2C2C", soft="#5E5E5E", line="#8A8A8A", dash="#C9C9C2",
             grey=("#EFEFEF", "#878787", "#2C2C2C", "#5E5E5E"), teal=("#E1F5EE", "#0F6E56", "#085041", "#0F6E56"),
             violet=("#EEEDFE", "#534AB7", "#3C3489", "#534AB7"), amber=("#FDF0DF", "#B26A12", "#7A4507", "#9A5A0C"),
             rose=("#FCEBEB", "#A33A3A", "#7A2424", "#933131"))
DARK = dict(bg="#0D1117", ink="#E6EDF3", soft="#9DA7B3", line="#7D8590", dash="#30363D",
            grey=("#161B22", "#484F58", "#E6EDF3", "#9DA7B3"), teal=("#0B2620", "#2EA584", "#7EE2C4", "#5CC9A7"),
            violet=("#1B1840", "#7B72E0", "#C3BEFF", "#A49CF5"), amber=("#2B1D0A", "#C98426", "#F5C77E", "#E2A85A"),
            rose=("#2D1214", "#C25555", "#F4A9A9", "#E08787"))

FLOW = [("Your folder", "Video, photo, RAW, audio", "grey"),
        ("Media table", "Read only, pandas", "teal"),
        ("Timeline", "A cut you can read", "teal"),
        ("Plan, then apply", "One encode, safe", "grey"),
        ("Every screen", "Phone, TV, 5.1, cinema", "grey")]

GROUPS = [
    ("Make", "violet", [("Titles", "Any language and script"), ("Blender scenes", "3D titles, carved stone, ink"),
                        ("Layers", "Pictures over the cut, keyframed"), ("Sound", "Mix, effects, narration"),
                        ("Old records", "Cleaned, what came off kept"), ("Looks", "Grades, LUTs, real light")]),
    ("Edit", "amber", [("Cut on the music", "Beat, phrase, tala, a sung line"), ("Edit like an editor", "Move, trim, nudge"),
                       ("Two songs", "Crossfaded on the harmony"), ("Resolve and back", "OpenTimelineIO, EDL out"),
                       ("Endings", "On a cadence, never mid-phrase")]),
    ("Judge", "rose", [("The critic", "Black, freezes, loudness steps"), ("Notes with reasons", "Accepted, never hidden"),
                       ("Says what was made", "An end card, a manifest"), ("The same film?", "Two renders compared"),
                       ("Film strips", "The whole cut at a glance")]),
]

WHO = [("You", "Python, a terminal"), ("AI agents", "The MCP server"), ("Models", "Local first"),
       ("Connectors", "Any MCP")]

FOOT = ["Out: H.264, ProRes, WebM, lossless MKV · 5.1 and binaural · .otio and CMX3600 EDL · SRT and VTT",
        "Linux, Windows, macOS · every common video and image format, camera RAW via LibRaw",
        "Uses what it finds: FFmpeg, Blender, Whisper, DaVinci Resolve; nothing leaves your machine unasked"]


def _box(x, y, w, h, title, sub, kind, c, small=10.5) -> str:
    fill, stroke, t1, t2 = c[kind]
    cx = x + w / 2
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="0.8"/>'
            f'<text x="{cx}" y="{y + h / 2 - 3}" font-weight="600" fill="{t1}">{escape(title)}</text>'
            f'<text x="{cx}" y="{y + h / 2 + 14}" font-size="{small}" fill="{t2}">{escape(sub)}</text>')


def draw(c: dict) -> str:
    out = []
    y = 20
    out.append(f'<text x="24" y="{y + 10}" font-size="16" font-weight="600" fill="{c["ink"]}" text-anchor="start">'
               "niveuler: from a folder to a finished film</text>")
    y = 48
    n, gap = len(FLOW), 22
    bw = (W - 48 - gap * (n - 1)) / n
    for i, (t, s, k) in enumerate(FLOW):
        x = 24 + i * (bw + gap)
        out.append(_box(x, y, bw, 54, t, s, k, c, small=10))
        if i:
            out.append(f'<line x1="{x - gap + 3}" y1="{y + 27}" x2="{x - 4}" y2="{y + 27}" stroke="{c["line"]}" '
                       'stroke-width="1.2" marker-end="url(#a)"/>')
    tx = 24 + 2 * (bw + gap) + bw / 2                     # the timeline, where making, editing and judging happen
    out.append(f'<line x1="{tx}" y1="{y + 56}" x2="{tx}" y2="{y + 86}" stroke="{c["line"]}" stroke-width="1.2" '
               'marker-start="url(#a)" marker-end="url(#a)"/>')
    y += 92
    gw, ggap = (W - 48 - 2 * 16) / 3, 16
    rows = max(len(g[2]) for g in GROUPS)
    gh = 34 + rows * 52
    for j, (name, kind, boxes) in enumerate(GROUPS):
        gx = 24 + j * (gw + ggap)
        out.append(f'<rect x="{gx}" y="{y}" width="{gw}" height="{gh}" rx="10" fill="none" stroke="{c["dash"]}" '
                   'stroke-dasharray="5 4"/>')
        out.append(f'<text x="{gx + 14}" y="{y + 21}" font-size="12.5" font-weight="600" fill="{c[kind][2]}" '
                   f'text-anchor="start">{name}</text>')
        for r, (t, s) in enumerate(boxes):
            out.append(_box(gx + 12, y + 32 + r * 52, gw - 24, 44, t, s, kind, c))
    y += gh + 16
    out.append(f'<text x="24" y="{y + 12}" font-size="12" fill="{c["soft"]}" text-anchor="start">'
               "Who and what works through it</text>")
    y += 20
    n = len(WHO)
    bw = (W - 48 - 16 * (n - 1)) / n
    for i, (t, s) in enumerate(WHO):
        out.append(_box(24 + i * (bw + 16), y, bw, 44, t, s, "teal", c))
    y += 64
    for k, line in enumerate(FOOT):
        out.append(f'<text x="24" y="{y + k * 17}" font-size="10.5" fill="{c["soft"]}" text-anchor="start">'
                   f"{escape(line)}</text>")
    h = y + len(FOOT) * 17 + 6
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h}" width="{W * 2}" height="{h * 2}" '
            'font-family="-apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif">'
            "<title>What niveuler does</title>"
            f'<rect width="{W}" height="{h}" fill="{c["bg"]}"/>'
            '<defs><marker id="a" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" '
            f'orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" fill="none" stroke="{c["line"]}" '
            'stroke-width="1.5"/></marker></defs><g font-size="12.5" text-anchor="middle">')
    return head + "\n".join(out) + "</g></svg>\n"


def main() -> None:
    for name, palette in (("overview", LIGHT), ("overview-dark", DARK)):
        svg = DOCS / f"{name}.svg"
        svg.write_text(draw(palette), encoding="utf-8")
        if shutil.which("rsvg-convert"):
            subprocess.run(["rsvg-convert", "-o", str(DOCS / f"{name}.png"), str(svg)], check=True)


if __name__ == "__main__":
    main()
