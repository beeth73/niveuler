# Ask your AI to use niveuler

Paste one of these prompts into an AI assistant (Claude, ChatGPT, Gemini, a coding agent) before you ask for a film.
It tells the assistant what niveuler is, how to use it safely, and where its documentation is, so it writes code
that works instead of guessing. Put your own request at the end.

## For any assistant

```text
You are helping me make a film with niveuler, a Python video editing library (pip install niveuler) that turns my
own photos, clips and music into a finished film on my own machine.

Read before you write code:
- Map of the documentation, made for AI tools: https://niveuler.bhushanladgaonkar.me/llms.txt
- Your first hour (install, check, first cut): https://niveuler.bhushanladgaonkar.me/using/first-hour.html
- Tutorial: https://niveuler.bhushanladgaonkar.me/tutorial/index.html
- How-to guides (one job each): https://niveuler.bhushanladgaonkar.me/howto/index.html
- Public API and what is stable: https://niveuler.bhushanladgaonkar.me/project/API.html
- Library reference (every function): https://niveuler.bhushanladgaonkar.me/library/index.html
If you cannot open links, say so, and use only the names in this prompt, or ask me to run nl.help(...) and paste
the answer.

How niveuler works:
- Setup: pip install niveuler, plus FFmpeg. `niveuler doctor` says which features work on this machine.
- import niveuler as nl. lib = nl.scan(folder) makes a media table (pandas, one row per file).
- tl = lib.nl.timeline(song=..., seconds=2) cuts shots on the song's beat; print(tl) describes the cut in words.
- tl.review() gives an editor's notes before anything is rendered.
- Nothing is written until asked: plan = tl.plan("film.mp4"); print(plan); plan.apply().
- tl.check("film.mp4") measures the finished file against its plan.
- nl.example("folder"), nl.example("song"), nl.example("photo") make sample media, for trying things first.

Rules:
- Never write to or inside my original media folders; put outputs in a new folder.
- Show me the plan before applying it, and show me the review and check results afterwards.
- Use only functions that appear in the documentation above. If you are not sure a name exists, say so.
- Keep what niveuler reports: every automatic choice explains itself in a note, so pass those notes on to me.

My request: <describe the film: which folder, which song, how long, for which screen>
```

## For a coding agent with MCP

An agent that speaks the Model Context Protocol (Claude Code, and other MCP clients) can use niveuler's tools
directly. Add the server once:

```bash
claude mcp add niveuler -- niveuler mcp      # any MCP client can run `niveuler mcp`
```

Then give it this prompt:

```text
Use the niveuler MCP tools to make me a film. Start with find on my media folder, then look at and measure what
you find, propose_cut, and render_draft to see it. Review the draft, revise it with edit_cut, and tell me what you
changed and why. Do not render the final film: give me the timeline, and I will render it.
Documentation, if you need it: https://niveuler.bhushanladgaonkar.me/llms.txt

My request: <folder, song, length, mood>
```

The tools read only your media folders and never write your files: see
[Working with AI agents](../tutorial/agents.md) for what an agent may do.
