# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""The media table drives every call (decision D31, after seaborn's `data=`).

    >>> lib = nl.scan("~/Movies/MyYear/media")
    >>> lib.nl.photos.nl.look()                                   # filter with pandas, then show
    >>> tl = lib[lib.taken_at.dt.month == 7].nl.timeline(song="song.mp3", seconds=2)
    >>> lib.nl.paths()                                            # absolute paths, in table order

Registered on import of niveuler; any slice of a scanned table keeps its folder in `attrs`, so the
accessor works on whatever pandas gives back.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd


@pd.api.extensions.register_dataframe_accessor("nl")
class MediaAccessor:
    """niveuler's `.nl` accessor on a media table from `nl.scan`: `lib.nl.timeline(...)`, `lib.nl.copies()`,
    `lib.nl.scores()` and the rest. It works on any table with `path` and `kind` columns, filtered or not.
    """
    def __init__(self, df: pd.DataFrame):
        if "path" not in df.columns or "kind" not in df.columns:
            raise AttributeError("lib.nl works on a table from nl.scan (it needs 'path' and 'kind' columns)")
        self._df = df

    def _root(self) -> Path:
        root = self._df.attrs.get("root")
        if not root:
            raise ValueError("this table has lost its folder (attrs['root']); slice the scanned table instead "
                             "of building a new one, or set df.attrs['root']")
        return Path(root)

    def paths(self) -> list[Path]:
        """The rows' files as absolute paths, in table order."""
        root = self._root()
        return [root / p for p in self._df["path"]]

    def _kind(self, k: str) -> pd.DataFrame:
        out = self._df[self._df["kind"] == k]
        out.attrs = dict(self._df.attrs)
        return out

    @property
    def photos(self) -> pd.DataFrame:
        return self._kind("photo")

    @property
    def videos(self) -> pd.DataFrame:
        return self._kind("video")

    @property
    def sounds(self) -> pd.DataFrame:
        return self._kind("audio")

    def _prints(self) -> dict:
        """A 32x18 grey thumbnail of each photo and clip (the middle frame), cached by file id."""
        import json

        import numpy as np

        from . import _decode, cache
        from .effects import _frame_at
        store = cache.root() / "prints.json"
        known = json.loads(store.read_text(encoding="utf-8")) if store.exists() else {}
        out, changed = {}, False
        root = self._root()
        for r in self._df.itertuples():
            if r.kind not in ("photo", "video"):
                continue
            if r.id not in known:
                p = root / r.path
                try:
                    if r.kind == "photo":
                        from PIL import Image
                        with Image.open(_decode.as_png(p)) as _im:
                            img = _im.convert("L").resize((32, 18), Image.Resampling.BOX)
                        a = np.asarray(img, np.float32) / 255.0
                    else:
                        mid = (r.dur_s or 0) / 2 if r.dur_s == r.dur_s else 0.0
                        a = _frame_at(p, mid, 32, 18).mean(2)
                    known[r.id] = [round(float(v), 4) for v in a.ravel()]
                    if r.kind == "video" and isinstance(getattr(r, "acodec", None), str):
                        from . import audio
                        x = audio.read(p, sr=8000, channels=1)[:, 0]
                        n = len(x) // 800
                        if n >= 10:  # loudness every 0.1 s: identical in any copy, whatever the frames
                            env = np.sqrt((x[:n * 800].reshape(n, 800) ** 2).mean(1))
                            known["a:" + r.id] = [round(float(v), 5) for v in env]
                    changed = True
                except Exception:
                    continue
            out[r.id] = np.array(known[r.id], np.float32)
            if "a:" + r.id in known:
                out["a:" + r.id] = np.array(known["a:" + r.id], np.float32)
        if changed:
            store.parent.mkdir(parents=True, exist_ok=True)
            from . import config
            config.write_text_atomic(store, json.dumps(known))
        return out

    def copies(self, threshold: float = 0.006) -> list[list[str]]:
        """Groups of file ids that are the same picture: an original and its copies or transcodes. Photos:
        a near-identical 32x18 thumbnail (copies differ by 0.001 or less; burst shots and look-alikes by
        0.016 or more on the year-end film's media). Clips: the same length (within 0.25 s) and either the same
        middle frame or, when both have sound, the same loudness envelope (a copy at another frame rate
        never lands on the same frames). Best version first: the most picture (pixels, then frame rate,
        camera RAW before processed), then the larger file."""
        import numpy as np
        prints = self._prints()
        df = self._df.set_index("id")
        ids = [i for i in df.index if i in prints]
        groups, seen = [], set()
        for k, a in enumerate(ids):
            if a in seen:
                continue
            g = [a]
            for b in ids[k + 1:]:
                if b in seen or df.at[a, "kind"] != df.at[b, "kind"]:
                    continue
                if df.at[a, "kind"] == "video":
                    da, db = df.at[a, "dur_s"], df.at[b, "dur_s"]
                    if not (pd.notna(da) and pd.notna(db) and abs(da - db) < 0.25):
                        continue
                same = float(np.abs(prints[a] - prints[b]).mean()) < threshold
                ea, eb = prints.get("a:" + a), prints.get("a:" + b)
                if not same and ea is not None and eb is not None:
                    m = min(len(ea), len(eb))
                    if m >= 10 and ea[:m].std() > 1e-4 and eb[:m].std() > 1e-4:
                        same = float(np.corrcoef(ea[:m], eb[:m])[0, 1]) > 0.98
                if same:
                    g.append(b)
            if len(g) > 1:
                from ._probe import is_raw

                def worth(i):
                    fps = df.at[i, "fps"]
                    return (MediaAccessor._px(df.at[i, "w"], df.at[i, "h"]), float(fps) if pd.notna(fps) else 0.0,
                            is_raw(Path(df.at[i, "path"])), int(df.at[i, "bytes"]))
                g.sort(key=worth, reverse=True)
                groups.append(g)
                seen.update(g)
        return groups

    @staticmethod
    def _px(w, h) -> int:
        """Pixels in a w x h picture, 0 when either is unknown (NaN or pd.NA; QA round 2, finding 12)."""
        return int(w) * int(h) if pd.notna(w) and pd.notna(h) else 0

    def unique(self) -> pd.DataFrame:
        """The table without copies: of each group from copies(), only the best version stays."""
        drop = {i for g in self.copies() for i in g[1:]}
        out = self._df[~self._df["id"].isin(drop)]
        out.attrs = dict(self._df.attrs)
        return out

    def scores(self, rows: pd.DataFrame | None = None, *, faces: bool = False) -> pd.Series:
        """A usability score from 0 to 1 per photo and clip (nl.scoring: sharpness, exposure, steadiness,
        and faces with faces=True; for a clip, the mean of its best half), indexed like the table; other
        kinds are left out."""
        from . import scoring
        if faces:
            scoring._detector()         # a missing model is said once, not hidden as zero scores
        df = self._df if rows is None else rows
        root, out = self._root(), {}
        for idx, r in df[df["kind"].isin(["photo", "video"])].iterrows():
            try:
                if r["kind"] == "photo":
                    out[idx] = scoring.photo(root / r["path"], faces=faces)["score"]
                else:
                    sc = scoring.clip(root / r["path"], faces=faces).score
                    out[idx] = float(sc.nlargest(max(1, len(sc) // 2)).mean()) if len(sc) else 0.0
            except Exception:
                out[idx] = 0.0          # unreadable: last in line, never a crash
        return pd.Series(out, name="score", dtype=float)

    def look(self, **kw):
        """A numbered contact sheet of these rows; the same as `nl.look(rows, **kw)`."""
        from .look import look
        return look(self._df, **kw)

    def timeline(self, *, song=None, song_start: float = 0.0, seconds: float | None = None, start: float = 0.0,
                 snap: str | None = "beat", like=None, size=None, fps: float | None = None, titles=(),
                 unique: bool = True, order: str = "table", pace: bool = False, day_breaks: bool = False,
                 best: bool = False, pick: int | None = None, faces: bool = False):
        """A Timeline of these rows in table order: clips from `start` for `seconds` (whole clip if None),
        stills for the theme's photo time; with a song, cuts snapped to its `snap` grid. Copies of the
        same picture are left out (the best version stays) unless unique=False. `order="mix"` alternates
        stills and clips (each kept in table order) so neither bunches up; `pace=True` lets shot lengths
        follow the song's loudness around `seconds` before snapping. `day_breaks=True` softens the cuts
        where the date taken changes into dissolves: a new day reads as a new scene. `pick=N` keeps the N
        best-scoring photos and clips (sharp, well exposed, steady; table order kept), and `best=True`
        starts each clip at its best stretch instead of at `start` (see nl.scoring). `faces=True` adds faces in view to
        those scores (nl.scoring; needs the optional face model)."""
        from .theme import get
        from .timeline import Timeline
        df = self.unique() if unique else self._df
        rows = df[df["kind"].isin(["photo", "video"])]
        notes = []
        if pick is not None and len(rows) > pick:
            keep = set(self.scores(rows, faces=faces).nlargest(pick).index)
            left = rows.loc[~rows.index.isin(keep), "path"].astype(str).tolist()
            rows = rows[rows.index.isin(keep)]           # the best N, still in table order
            notes.append(f"pick={pick} kept the {pick} best-scoring of {len(keep) + len(left)} and left out "
                         + ", ".join(Path(x).name for x in left[:5]) + (f" and {len(left) - 5} more" if len(left) > 5 else ""))
        elif pick is not None and len(rows) < pick:
            notes.append(f"pick={pick}, but there are only {len(rows)} photos and clips, so all are used")
        if order == "mix":
            ph, vi = rows[rows.kind == "photo"], rows[rows.kind == "video"]
            # spread each kind evenly over the cut: item i of n sits at (i + 0.5) / n, then sort by place
            placed = [((i + 0.5) / len(g), k, i, g) for k, g in enumerate((vi, ph)) if len(g) for i in range(len(g))]
            out = [g.iloc[i] for _, _, i, g in sorted(placed, key=lambda x: (x[0], x[1]))]
            rows = pd.DataFrame(out)
        elif order != "table":
            raise ValueError("order is 'table' (as given) or 'mix' (alternate stills and clips)")
        if rows.empty:
            raise ValueError("no photos or clips in these rows")
        tl = Timeline(like=like, size=size, fps=fps)
        root = self._root()
        for r in rows.itertuples():
            p = root / r.path
            if r.kind == "video":
                tl.add(p, start=start, seconds=seconds)
            else:
                tl.add(p, seconds=seconds)
        if song is not None:
            tl.song(song, start=song_start)
            if pace:
                tl.pace(seconds or get().photo_seconds)
            if snap:
                tl.snap(snap)
        for n in notes:
            tl._note(n)
        if best:
            tl.best_moments(faces=faces)
        if day_breaks and "taken_at" in rows.columns:
            days = [d.date() if hasattr(d, "date") and d == d else None for d in pd.to_datetime(rows["taken_at"], errors="coerce", utc=True)]
            cuts = [i for i in range(1, len(days)) if days[i] and days[i - 1] and days[i] != days[i - 1]]
            if cuts:
                tl.dissolve(cuts)
        for words, at in titles:
            tl.title(words, at=at)
        return tl
