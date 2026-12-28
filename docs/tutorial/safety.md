# Plans and safety

niveuler makes three promises about your files, and enforces them in code, not by convention.

## Every write is a plan first

Anything that writes returns a `Plan`: what it will write, where, roughly how big and how long, and anything it
refuses. Nothing happens until `apply()`.

```python
import niveuler as nl

lib = nl.scan(nl.example("folder"))
tl = lib.nl.timeline(song=nl.example("song"), seconds=2)
p = tl.plan("safe.mp4")
print(p)
print(p.outputs)
p.apply()
```

## Existing files are not written over

A plan refuses an output that already exists, unless asked with `overwrite=True`. Finished files are written under
a temporary name and moved into place at the end, so a failed render never leaves half a file behind.

```python
try:
    tl.plan("safe.mp4").apply()
except nl.plan.PlanRefused as e:
    print("refused:", e)
```

## Originals are protected

Scanning a folder marks it as holding originals. From then on, no plan writes inside it, however the path is
spelled (a symlink, `..`, a different case on macOS). The plan says so as soon as it is made, and `apply()`
refuses to write. `nl.plan.protected()` lists the folders; `nl.plan.unprotect(folder)` releases one, and in a
terminal `niveuler protected` does the same.

```python
folder = nl.example("folder")
print(folder in nl.plan.protected())                 # True: it was scanned
p = tl.plan(folder / "oops.mp4")
print(p.problems())                                  # the refusal, before anything is tried
try:
    p.apply()
except nl.plan.PlanRefused as e:
    print("refused:", e)
```

## Records

`tl.manifest(film)` records which files a film was made from, by content fingerprint, and the film's own checksum.
Saved, it can later tell whether the film was changed or re-exported:

```python
m = tl.manifest("safe.mp4")
m.save("safe.manifest.json")
print(nl.Manifest.load("safe.manifest.json").verify())    # [] when nothing has changed
```

## Nothing leaves your machine unless you ask

niveuler has no telemetry and makes no network calls of its own. The optional parts that talk to other programs
(models, MCP connectors) are off until you set them up, and a cloud model is sent pictures only when added with
`allow_media=True`.
