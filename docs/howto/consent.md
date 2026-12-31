# Consent

Write down who said yes and who said no, and which files they are in. A cut with that register refuses to be planned
while it holds a file of someone who said no.

```python
import niveuler as nl

people = nl.consent.Register()
people.record("A", True, sources=[nl.example("photo")], note="said yes")
people.record("B", False, sources=[nl.example("portrait")])

tl = nl.Timeline(size=(640, 360)).add(nl.example("photo"), seconds=2).add(nl.example("portrait"), seconds=2)
tl.consent = people
try:
    tl.plan("film.mp4")
except nl.consent.ConsentRefused as refused:
    print(refused)

tl.remove(2)
tl.plan("film.mp4").apply()
people.save("consent.json")                   # it names people: keep it private
```

niveuler knows only what you list. It does not recognise faces, and an edited or re-encoded copy of a file is a
different file to it. A saved timeline carries the register, so treat that file as private too.

When a cut that carries a register (`tl.consent = ...`) is planned, a note names each picture or clip with a face in
it that nobody recorded as "yes" lists. `register.faces_without_consent(tl)` gives the same notes. Faces are found,
not recognised: the check cannot tell who is in the frame, it looks at five frames of a clip, and it needs the face
detector (without it, a note says faces were not checked).
