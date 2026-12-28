# After 0.1.3: how to grow from here

Written on 2026-12-28, while 0.1.3 was being finished, to read again once it has shipped. 0.1.3 is the release
that turns niveuler from something that can cut a film into something that delivers one, finished, anywhere. This
page records what that release taught about building the library, and the order for what comes next. The plans
themselves are in the [roadmap](ROADMAP.md).

## What 0.1.3 taught

- **Doing it in one go was right.** The pieces depended on each other: export needed safe areas, safe areas
  needed titles that respect them, the 5.1 version needed a critic that understands surround. Released one by
  one, each would have been half useful.
- **But pieces that only stack together also fall together.** A release this large hides bugs in its seams. A
  code review of its last part found nine bugs; making Moonlight with it found four more in the critic that no
  unit test had caught.
- **Real films find what tests miss.** Moonlight showed the critic counting title fades and the opening fade as
  cuts, the rear room cancelling in the fold-down, and the headphones mix clipping. Each became a fix and a test.
- **Some of it has not met the world yet:** sounds made by models against real services, cloud vision models,
  measured head responses from a real .sofa file, and listening on a real 5.1 system and headphones. The docs
  say so, and should until it is tried.

## First make it work, then make it right, then fast

Kent Beck's order holds. While the ideas are still coming, pour them in; restructuring early means guessing at
seams that have not shown themselves yet. Three habits keep "improve it later" cheap:

1. **Grow the tests and Moonlight with every idea.** They are what lets the code be reshaped later without fear.
2. **Note seams as they appear.** When a piece clearly stands apart, add a line to the roadmap's Later section.
   That list becomes the split when its time comes.
3. **Keep the plan pattern for everything new.** Every action that writes is a plan first, inspected before it
   runs. It is the one boundary already in place, and keeping it costs nothing.

## From monolith to modules

The opposite of a monolith is a modular design: loosely coupled pieces that can change, break and ship apart.
Splitting alone does not give that. It moves the dependence into the interfaces, and two modules joined by a vague
or changing contract are still a monolith, only harder to see. What makes pieces independent is a small, stable
boundary between them.

Don't split early: the right seams are learned by living in the monolith first. By the end of 0.1.3 it is clear
which parts move together (timeline, render, mix, critic) and which only sit beside them (terminal clips, fonts,
spatial sound, sounds made by models, model integrations). When the time comes:

- **One core, optional extras.** The core is the timeline, render and critic. The rest become extras
  (`pip install niveuler[spatial]`), so a broken extra never stops the core from shipping.
- **The plan is the boundary.** Each feature only has to produce a plan.
- **Each piece tested alone and in Moonlight.** Unit tests catch the piece; the notebook catches the seams.
- **Release by piece when the boundary allows it.** A new export size should not wait for the 5.1 mixer.

After 0.1.3, releases should be smaller, each with one clear theme (compute, then visual effects), and Moonlight
rebuilt at every release. The build keeps the last film as a baseline, so each version can be watched against the
one before.

## Performance: where the time goes, and when to go native

### Today

Most of the heavy work already runs in native code. FFmpeg (C, hand-tuned assembly) decodes, scales and encodes,
and threads itself across cores; a render is mostly x264 at work. NumPy (C, with SIMD) does the mixing, loudness
and DSP. Python orchestrates: plans, loops, glue. Python is slow only where it loops itself, for example the
dissolve finder's search over windows, drawing terminal frames one by one, and sample-by-sample code.

### Cores and the GIL

CPython's global interpreter lock lets one thread run Python at a time, so pure-Python work uses one core.
NumPy, FFmpeg and PIL release the lock during their heavy calls, so those can use many. To spread Python work over
cores today, use processes (`concurrent.futures.ProcessPoolExecutor`); copying data between them is the cost.
Python 3.13's optional free-threaded build removes the lock and is worth watching. For niveuler the natural unit
of parallel work is the file or the shot: probing a folder, scoring photos, rendering several exports at once,
memory permitting.

### x86, ARM and Apple Silicon

| | x86 (Intel, AMD) | ARM (servers, phones) | Apple Silicon |
|---|---|---|---|
| Vector instructions | AVX2, AVX-512 | NEON, SVE | NEON, and matrix units through Accelerate |
| Cores | alike, often two threads each (SMT) | mostly alike | performance and efficiency cores |
| Memory | CPU and GPU apart | apart | unified: CPU, GPU and Neural Engine share it |
| Media hardware | Quick Sync (Intel), AMF (AMD) | varies | VideoToolbox |

The same Python runs everywhere; NumPy picks each chip's best kernels at runtime, so chip-specific code is rarely
needed. On a Mac, long renders are often limited by heat, and background work may land on efficiency cores.
Unified memory means handing a frame to the GPU costs no copy. The largest single gain is the hardware encoder
(`h264_videotoolbox`, `h264_nvenc`, Quick Sync): often five to ten times faster than x264, at somewhat lower
quality per bit.

### When C, C++ or Rust are worth it

1. **Measure first.** `cProfile` or `py-spy` show where the time goes. By Amdahl's law, speeding up a part that
   takes 10% of the run saves at most 10%.
2. **Vectorize.** Whole-array NumPy instead of a loop often gives ten to a hundred times.
3. **A loop that can't be vectorized** (each step needs the last, as a limiter's envelope does): try Numba, one
   decorator that compiles it.
4. **Only then go native.** Rust through PyO3 and maturin (memory-safe, easy wheels for every platform), or C++
   through pybind11, where PyTorch, OpenCV and most media code live.

Going native has a real cost: wheels for macOS on both chips, Linux and Windows, a harder conda recipe, and fewer
people able to change that code. It pays only for a tight loop that runs on every frame or sample and survives the
first three steps.

### GPUs: CUDA, Metal and MLX

A GPU wins when one small operation runs on millions of independent items: every pixel of every frame (grades,
LUTs, blurs, masks), large FFTs and convolutions (reverb), neural models. It loses on small data (launch overhead
dominates), on sequential work, and when data travels back and forth over PCIe: keep it on the GPU across steps.
A path to learn it: CuPy or PyTorch tensors; then CUDA's model (threads, blocks, warps, shared memory, coalesced
memory access, occupancy); then custom kernels in CUDA C++ or Triton; then NVENC and NVDEC, with frames that never
leave the GPU between decode and encode. On a Mac the same ideas are Metal and MLX, without the copies.

### Order for niveuler

1. Hardware encoders, detected per machine: the largest gain for the least code.
2. Parallel work per file: probing, scoring, several exports.
3. Vectorize the Python loops a profile finds.
4. Colour, LUTs and masks on the GPU through MLX and CUDA, frames kept on the device.
5. Rust only for a measured hot loop that survives all of the above.

## How to choose the next question

- **One depth at a time.** Learning ahead of need feels productive but doesn't stick; let a real problem in
  niveuler pull the next subject in. Let the profiler decide when to learn CUDA.
- **Ship before deepening.** People using 0.1.3 will show which direction matters better than any plan can.
- **Learn to measure before learning to optimise.** Profiling makes every later question about speed answerable.
- **Keep making real films with it.** Moonlight, the room notebook and the explainer each found problems no test
  had. That is how the library got better, and how it will keep getting better.

Every question takes you further.
