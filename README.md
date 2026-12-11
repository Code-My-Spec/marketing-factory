# Marketing factory

Takes a blog post from an idea to a live page, on the `factory` engine (`../factory`), using the whole `claude-blog` plugin (`vendor/claude-blog`, pinned and never edited) and our own (`plugin/`).

- **post**: research, interview, write and check, approve, publish, measure
- **refresh**: the same for a post that exists, without the interview
- **video**: research, a plan you agree to, filming, the edit (a rough cut for you, then graphics, Shorts and captions), approve, schedule, measure

`./up` runs it. `./desk` is how you talk to it. `factory.json` is the routes, `step.py` is what each step does, `plugin/` is our own Claude plugin: our agents, the desk skill and what each step is told.

Write's checks, cheapest first: Vale and house rules, claude-blog's file, layout and link gates, its score on the page as the site will show it (70), its reviewer (80, nothing critical), and a fact check. A failure goes back to the writer. The third at the same check stops the order at hold.

A merge happens only after you approve, and going live only when you press Sync and Publish. Publishing needs `aws login`. `search_numbers` and `video_numbers` aren't recorded by anything yet.

A video's steps are in `video.py`; `studio/` draws its scenes (Remotion) and cuts John out of the background (`matte.swift`, Apple's own models). You film by answering an interviewer, anywhere; the factory takes every recording OBS makes between the plan and `./desk filmed`, unless you name them. It also uses the `claude-youtube` plugin (`vendor/claude-youtube`, pinned and never edited). A video is posted through Postiz once you say yes; after it's out, `./desk aired` sets its YouTube category and captions. Posting hasn't been tried for real yet.

Set up: `git submodule update --init`, a `.venv` with `playwright markdown pillow requests beautifulsoup4`, `.venv/bin/playwright install --only-shell chromium` (into its usual folder on the internal disk: run by the factory, Chrome crashed from the external one), `npm install` in `studio`, `ffmpeg`, `whisper-cpp` and `postiz` installed, and `cargo build --release` in `../factory`. Test: `.venv/bin/python test.py`.
