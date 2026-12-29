# Working with AI agents

niveuler's main jobs are also *tools*: functions with strict JSON schemas, which an AI agent such as Claude can
call. The same tools are plain Python calls, and an MCP server.

## The tools from Python

```python
from niveuler import tools
import niveuler as nl

for t in tools.describe():
    print(t["name"])
answer = tools.call("find", {"folder": str(nl.example("folder")), "kind": "photo"})
print(sorted(answer))
```

Each tool takes JSON and returns JSON. A mistake (a missing file, a wrong argument) comes back as an explained error
in the answer, never as an exception, so an agent can read it and try again.

## The MCP server

`niveuler mcp` serves the tools over the Model Context Protocol on stdin and stdout. An agent starts it; for
Claude Code:

```bash
claude mcp add niveuler -- niveuler mcp
```

Any MCP client can run `niveuler mcp` the same way.

## What an agent may do

An agent reads only your media folders: Movies, Videos, Pictures and Music in your home folder, or the folders set
with `nl.config.set_media_roots`. It never writes your files. A proposed cut (`propose_cut`) comes back as timeline
JSON; you choose whether to render it:

```{code-block} python
tl = nl.Timeline.load(proposal, from_agent=True)   # checked again: paths must be inside your media folders
tl.plan("agent-cut.mp4").apply()
```

An agent can also revise a cut and look at it (0.1.4):
- `edit_cut` takes a timeline and a list of changes (remove, move, swap, trim, split, replace, insert). It returns
  the new timeline, what changed, and a fresh review.
- `render_draft` renders a small draft into niveuler's own drafts folder, never beside your files, and reviews the
  film itself.

So an agent can propose, look, critique and revise before handing you a cut.

## Asking models

`nl.models` asks a language or vision model about your media, local models first (Ollama, LM Studio, llama.cpp
and others that speak the OpenAI or Anthropic formats). It is *experimental*: see
[Using a vision model](../howto/models.md).
