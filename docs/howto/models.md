# Using a vision model

:::{warning}
**Experimental.** `nl.models` has been tested against fake servers and one real local vision model
(Qwen2.5-VL-3B on llama.cpp), not yet against a cloud model. It may change in any release, and nothing else in
niveuler depends on it.
:::

`nl.models` asks a language or vision model about your media: which photo is the sharpest group shot, what is in a
clip, a caption for a still. Local models come first.

## A local model

Any server that speaks OpenAI's chat format works: Ollama, LM Studio, vLLM, llama.cpp's server and others.

```{code-block} python
import niveuler as nl

nl.models.add("local", "http://localhost:11434/v1", model="qwen2.5vl")   # Ollama's address
print(nl.models.describe("photo.heic"))                                  # a description, and where it was sent
a = nl.models.ask("Which of these is the sharpest group shot?", images=["a.jpg", "b.jpg", "c.jpg"])
print(a)
```

Pictures are shrunk to 1024 pixels before they are sent, and answers are cached, so the same question about the
same files is not asked twice.

## A cloud model

```{code-block} python
nl.models.add("claude", "https://api.anthropic.com", model="claude-sonnet-5-6", api="anthropic",
              key_env="ANTHROPIC_API_KEY", allow_media=True)
```

Keys are read from the environment variable you name, never stored, and never sent over plain http or to another
host. A model that is not on this machine is sent your pictures only when added with `allow_media=True`; without it,
asking about media is refused with a message saying why. Every answer records whether media left the machine.
