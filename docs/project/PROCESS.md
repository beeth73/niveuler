# How a release is made

Every change to niveuler, and every release, goes through the same steps, in the same order. None is skipped
because a change looks small or a date is near. From 0.1.5 on this is a rule, not a habit: a release that has
not been through every step is not released.

## The whole path

```mermaid
flowchart TD
    A[A feature or a fix] --> B[A test that fails without it]
    B --> C[The change, until that test passes]
    C --> D["scripts/check.sh: ruff, mypy, every test,<br/>coverage of 84% or more, the docs built strictly"]
    D -->|fails| C
    D --> E[A commit on dev, signed off,<br/>after the privacy check]
    E --> F{Every item on the<br/>release's list in?}
    F -->|no| A
    F -->|yes| G[An independent audit:<br/>code, QA and security]
    G -->|findings| A
    G --> H[The release's film, made with<br/>the release's own code]
    H --> I[Two reviewers watch the film<br/>and read the code that made it]
    I -->|not approved| J[Each fault: a fix in the library<br/>with a test, or a fix in the film]
    J --> K[The critic grows: a check<br/>for each kind of fault found]
    K --> D
    I -->|both approve| L[The owner watches the film<br/>and tries the release on their Mac]
    L -->|not yet| A
    L -->|approved| M[dev pushed: CI on every<br/>supported system and Python]
    M -->|red| A
    M -->|green| N[A pull request from dev to main,<br/>reviewed and merged, never pushed to directly]
    N --> O[The version and its notes,<br/>on the owner's go]
    O --> P[Built and published to PyPI by CI,<br/>the environment approved by the owner]
    P --> Q[The release and its film shown<br/>in the gallery and the notebooks]
```

## Each step, and why it is there

**A test that fails first.** A test written after the fix can pass for the wrong reason. Each fix is checked
against the old code: the new test must fail there and pass on the new.

**`scripts/check.sh`.** The same checks CI runs, run on the machine first, so CI is never the first to find a
fault. It lints, checks types, runs every test in parallel, fails below 84% coverage, and builds these docs with
warnings as errors. It also checks the project's own rules: every file has its licence notice, every module its
page, every result can be read by people and by code, and every text file is opened with its encoding named.

**The Mac pre-ship run** (from 0.1.5, the owner's rule). `check.sh` runs in the one environment the work was
done in, and that is not enough: on the night of 0.1.4, CI on GitHub found five faults that environment could not,
one push at a time. Before the release is pushed, the same checks run on the Mac in the environments CI uses:

- the oldest supported Python (3.10) and the newest (3.13), each in a fresh environment with the newest
  dependencies pip picks there (0.1.4's typing failed on a numpy release the working environment did not have);
- without FriBiDi and without CJK fonts, as on CI's machines, so a test that needs them says so instead of failing;
- Windows' path and file-name rules, as tests that run on every system;
- the tests CI skips: Blender's scenes, effects and golden images, Whisper, and every format FFmpeg can write here.

Then the release is pushed once, and CI confirms it rather than finding faults in it.

**The privacy check.** Before every commit, the staged change is searched for the owner's private words and for
paths on their machine. Both counts must be zero. Nobody's own media is ever committed.

**The independent audit.** A reviewer who did not write the code reads all of the release's new code, runs what
it doubts, and reports what is wrong with a scenario for each finding. Every finding is fixed with a test, or
written down as a known limit with the reason.

**The release's film.** Each release is named, and has a film made with its own code on a theme the owner
chooses (*Moonlight* for 0.1.3, *Indo-Gothic* for 0.1.4). The film is the integration test: a real cut, with
real media, through every new feature. Making *Indo-Gothic* found more than a dozen faults the tests had not.

**Two reviewers.** Pompo and Gene, a producer and an editor, watch the film and read the code. They are
fictional personas, written for inspiration, not real people or organisations. Each fault they find is fixed in
the library with a test when it is the library's, and the critic gains a check for that kind of fault, so the
next film is checked for it before anyone watches. They review again until both approve.

**The owner's look.** Nothing leaves the machine before the owner has watched the film and tried the release.

**CI, then a pull request.** Work happens on `dev`. It is pushed once, when the release is whole, so CI runs on
the finished change. When it is green, `dev` is merged into `main` through a pull request; nothing is pushed
to `main` directly, and no check is bypassed.

**The release.** The version and its notes are written on the owner's go. CI builds the package and publishes it
to PyPI, through an environment only the owner can approve.

## Small changes

A small change goes through the same first steps: a failing test, the fix, `scripts/check.sh`, the privacy check,
a commit on `dev`. It waits there for the next release, which goes through all of the rest. Releases are not made
for small changes.

## Contributors

A pull request from outside follows the first half: a test that fails without the change, `scripts/check.sh`
clean, and the template filled in. See [CONTRIBUTING](https://github.com/beeth73/niveuler/blob/main/CONTRIBUTING.md).
The maintainers take it through the rest.
