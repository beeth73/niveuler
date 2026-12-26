# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""One call for the common jobs, built on the modules underneath (decision D29, after seaborn's
figure-level functions). Each returns a Plan: look at it, then `.apply()`; the lower layer stays in reach.

    >>> nl.title("clip.mp4", "माझं वर्ष").apply()            # -> ./clip_title.mov
    >>> nl.subtitle("talk.mp4").apply()                      # transcribe locally, write .srt, add a tagged track
    >>> nl.light("photo.RW2", "glint").apply()               # a Blender light effect over a still or clip
"""
from __future__ import annotations

from typing import Any

from pathlib import Path

from . import text
from .plan import Plan, Step
from .theme import get, pick


def _out(source, tag: str, output, ext: str | None = None) -> Path:
    if output is not None:
        return Path(output).expanduser().resolve()
    src = Path(source)
    return (Path.cwd() / f"{src.stem}_{tag}{ext or get().master}").resolve()


def title(source, words: str, output=None, *, at_s: float = 0.5, seconds: float | None = None,
          language: str | None = None, overwrite: bool = False, **card) -> Plan:
    """A title over a clip, in any language, in the house style. Extra arguments go to text.card."""
    img = text.card(words, like=source, language=language, **card)
    plan = text.overlay_plan(source, img, _out(source, "title", output), at_s=at_s, seconds=seconds,
                             overwrite=overwrite)
    _say_master(plan, source, output)
    return plan


def _say_master(plan: Plan, source, output) -> None:
    """Name the house master when it differs from the source: an .mp4 in becomes a ProRes .mov, by design (no
    quality lost before further editing), and much larger (newcomer test 7)."""
    master = get().master
    if output is None and master == ".mov" and Path(source).suffix.lower() != ".mov":
        plan.notes.append("written as a ProRes .mov, the house master: no quality lost for further editing, but "
                          "several times larger; pass output='name.mp4' or set_theme('youtube') for a smaller .mp4")


def subtitle(source, output=None, *, language: str = "auto", model: str | None = None, burn: bool = False,
             overwrite: bool = False) -> Plan:
    """Subtitles for a clip's speech: transcribed on this machine (Whisper), written as an .srt beside
    the output, and added as a language-tagged track (picture and sound copied, not re-encoded), or with
    burn=True drawn into the picture, for Instagram and players that ignore subtitle tracks."""
    from . import speech
    kw: dict[str, Any] = {"language": language} | ({"model": model} if model else {})
    tr = speech.transcribe(source, **kw)
    src = Path(source)
    keep = src.suffix.lower() in (".mp4", ".mov", ".m4v", ".mkv")
    out = _out(source, "subs", output, ext=".mp4" if burn or not keep else src.suffix)
    srt = out.with_suffix(".srt")
    plan = Plan(f"subtitles for {src.name} ({tr.language or 'unknown language'}, {len(tr.segments)} lines)",
                overwrite=overwrite, notes=list(getattr(tr, "notes", [])))
    dropped = len(plan.notes)
    if tr.segments.empty:   # never burn or write invented words (newcomer test, 0.1.1)
        plan.refusals.append(f"no speech found in {src.name}, so there are no subtitles to write"
                             + (f" ({dropped} line(s) Whisper wrote were not speech; see notes)" if dropped else ""))
        return plan
    plan.steps.append(Step(f"write {srt.name}", [str(srt)], est_seconds=0.1,
                           run=lambda: text.write_subtitles(tr, srt, overwrite=overwrite)))   # the plan checked it
    if burn:
        plan.steps += text.burn_plan(source, tr, out, language=tr.language, overwrite=overwrite).steps
    else:
        plan.steps += text.mux_subtitles_plan(source, srt, out, language=tr.language, overwrite=overwrite).steps
    return plan


def light(source, effect: str = "leak", output=None, *, at_s: float = 0.0, seconds: float | None = None,
          overwrite: bool = False, **params) -> Plan:
    """A light effect (leak, glint, rings) rendered in Blender to the source's shape and laid on top."""
    from . import effects
    from ._probe import kind_of
    still = kind_of(Path(source)) == "photo"
    secs = 1.0 if still else pick(seconds, "title_seconds")
    layer = effects.render(effect, secs, like=source, **params)
    ext = Path(source).suffix if still and Path(source).suffix.lower() in (".png", ".tif", ".tiff") else None
    out = _out(source, effect, output, ext=(ext or ".png") if still else None)
    plan = effects.overlay_plan(source, layer, out, at_s=at_s, overwrite=overwrite)
    if not still:
        _say_master(plan, source, output)
    return plan
