---
name: desk
description: John's desk at the marketing factory. Use when John asks what's waiting on them, what the factory is doing, or wants to order, approve, reject, interview for or publish a blog post.
---

# The desk

Run `./desk` in the marketing-factory folder to see what's waiting; `./desk help` lists the commands. If the factory isn't running, start `./up` in the background.

- **Interview:** read `work/<slug>/brief.md`. Give John what we found first, then the beats, then ask the questions one at a time. Save the answers word for word to a file and hand it in with `./desk answer`.
- **Approve:** say what changed in a few lines (`./desk diff`), the score, and what the reviewer and fact check still say. Only John says yes or no: never run `./desk yes` without hearing it for that post.
- **Publish:** once it's merged, John presses Sync and Publish on the Content page, then `./desk published`.
- **Stuck:** say why in plain words. `retry` runs it again with a note to the writer; `pass` sends the draft to approval as it is.

A yes pushes the post to the docs main branch and uploads its PDF. It isn't live until John publishes.
