# Acts, and the show report

`tl.acts` marks each act as a chapter and puts a title card where the interval falls. `tl.act_rhythm` compares the
cutting of the acts. After rendering, `tl.show_report` reads the review of the film against the cue sheet, as a
stage manager's report: each cue went, was held, was late or early, or was missed.

```python
import niveuler as nl

tl = nl.Timeline(size=(640, 360)).song(nl.example("song"))
for picture in ("photo", "portrait", "photo"):
    tl.add(nl.example(picture), seconds=4)

tl.acts([4.0, 8.0], names=["Elsinore", "The play", "The duel"], interval_after=2, interval_seconds=2.0)
tl.cue("lights down", on="shot 3 end")
print(tl.act_rhythm().to_string())
tl.plan("play.mp4").apply()
print(tl.show_report(tl.check("play.mp4")))
```

Limits:

- The interval is a title card over the picture; it adds no time to the film.
- `tl.acts(..., bows=[...])` does not yet put the curtain-call cards on the cut, because they fall after its end.
  `nl.showreport.acts(..., duration=...)` returns their words and times if you want to place them yourself.
- Without `called=` the report's evidence is the rendered film. It says nothing about what happened at a live
  performance unless you give it the times the cues were called.
