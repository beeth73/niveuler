# Why niveuler, if FFmpeg exists

FFmpeg is the engine. It decodes, filters and encodes almost anything, and niveuler uses it for all the heavy
work on pixels and samples. But FFmpeg is stateless: it does exactly what one command says, and has no idea
whether the result is any good. niveuler is everything above that layer.

| Layer | FFmpeg alone | What niveuler adds |
|---|---|---|
| **Your media** | Reads one file at a time | A whole folder as a table: dates, sizes, lengths and a score for how sharp and usable each shot is. Originals are never modified |
| **The music** | Measures loudness | Beats, bars and drops; where the harmony changes when there is no beat (as in *Moonlight*), offered as places to cut |
| **The edit** | Makes exactly the cuts you type | Picks and orders shots, snaps cuts to the music, paces stills, dissolves, J and L cuts |
| **Titles** | `drawtext`, missing from many builds, and shaping scripts only when built with HarfBuzz | Full shaping for scripts such as Devanagari and Japanese, safe areas for each platform, fonts by role (`"serif"`, `"display"`), Google Fonts fetched with their licences |
| **Sound** | Filters and loudness measurement | A mixer with tracks, buses and stems; music ducked only while a voice speaks; loudness set exactly; peaks checked again after encoding; 5.1 placement and fold-down, a room in the rear speakers, binaural for headphones, AmbiX |
| **Delivery** | Any codec, if you know the flags | One word per destination (`"instagram reel"`, `"4:5"`, `"cinema"`): frame, frame rate, fit, codec, loudness and safe area, checked against what each container can carry |
| **Checking** | `blackdetect` and scene scores | A critic that counts shots (slow dissolves included) and finds flashes, freezes, repeats, loudness and peak problems, and surround faults; plus a review of the timeline before anything renders |
| **Safety** | Overwrites whatever it is pointed at | Every action that writes is a plan first; folders of originals are protected; nothing is overwritten unless asked; manifests prove what was made |
| **Memory** | None | Timelines saved and loaded, OpenTimelineIO for other editors, every decision recorded |
| **Agents** | None | An MCP server and tools such as `propose_cut`, with limits on what an agent may read and write |

## In one picture

FFmpeg is the camera, the lens and the film lab. niveuler is the editor, the sound mixer, the typographer, and
the person who checks the print before it goes out.

FFmpeg does most of the computing; niveuler does nearly all of the deciding. Rendering *Moonlight* is a single
FFmpeg run, but thousands of lines of niveuler decide what that run should be, and then check what came out.

## When plain FFmpeg is the better choice

If you know exactly the one conversion you want (a format change, a trim, a resize) and the flags for it, call
FFmpeg directly: niveuler would only add steps. niveuler is for the work between "a folder of media" and "a
finished film, checked and delivered", which is many decisions, not one command.
