# Subtitles from speech

niveuler transcribes speech on your own machine with [whisper.cpp](https://github.com/ggml-org/whisper.cpp), then
writes subtitles, burns them into the picture or carries them as a track. Nothing is uploaded.

## Setting up

Install whisper.cpp (`brew install whisper-cpp` on macOS, or build it from its repository) and download one of its
models. `niveuler doctor` says whether niveuler finds both.

## One call

```{code-block} python
import niveuler as nl

nl.subtitle("talk.mp4").apply()                 # talk.srt beside a copy of the film, carried as a track
nl.subtitle("talk.mp4", burn=True).apply()      # drawn into the picture
nl.subtitle("talk.mp4", language="mr").apply()  # say the language when it is known
```

## Step by step

```{code-block} python
t = nl.speech.transcribe("talk.mp4", words=True)     # text with times, word by word
print(t)
nl.text.write_subtitles(t, "talk.srt", max_chars=42)  # lines split for reading
nl.text.burn_plan("talk.mp4", "talk.srt", "talk-subtitled.mp4").apply()
nl.text.mux_subtitles_plan("talk.mp4", "talk.srt", "talk-track.mp4", language="mr").apply()
```

Subtitles in any script are drawn with the right font and shaping, or refused when the machine cannot draw them
correctly; `niveuler doctor` says what is missing.
