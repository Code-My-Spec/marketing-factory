Cut the video `{{key}}`. What whoever ordered it said: {{note}}

What to change since the last cut, from John and the checks:

{{told}}

Read `plan.md`, `research.md` and `pieces.txt`. `pieces.txt` is everything John said on camera, one piece a line: its id, its length, the words (a machine wrote them down, so expect mishearings). The `youtube` plugin's skills on hooks, Shorts and titles may help. If `cut.json` exists, edit it.

Write `cut.json`, and nothing else:

```json
{
 "scenes": [
  {"beat": "The hook", "look": "paper", "color": "yellow", "say": ["t1.4", "t1.5"],
   "words": [{"text": "CHANGE THE CAR", "on": "t1.4"}],
   "art": [{"name": "red-car", "what": "a red car seen from the side", "on": "t1.5"}]}
 ],
 "shorts": [{"name": "s-car", "title": "...", "description": "...", "scenes": [...]}],
 "titles": ["best", "second", "third"],
 "description": "...", "tags": ["..."],
 "thumbnail": {"words": "...", "scene": 1},
 "tweet": "..."
}
```

**The video**
- Use only pieces from `pieces.txt`, in whatever order tells it best. Keep John's thought whole: don't cut mid-sentence or join pieces so they say something John didn't.
- Where John said something twice, keep the better take. Drop false starts, ums standing alone, talk to the interviewer, and the interviewer.
- Open on the strongest ten seconds. Follow the plan's beats unless what John said is better. As long as it's good and no longer, 15 minutes at most.
- A scene is one idea, 4 to 25 seconds. `beat` names the chapter it's in; scenes in a row share one.
- `look`: `paper` is John as a newspaper cutout on loud colour with paper words and art. `plain` is the recording as filmed: for stories and feeling, and for anything filmed outside or by a window. (Green screen is cut away for you.) `words` hides John behind words and art: for voice-only recordings, lists and explanations. Mix them; never the same look and colour three times running.
- `words`: at most three a scene, 24 characters each, in capitals, landing on the piece where John says it. They're John's own words or a label for them. Something, words or art, lands on a scene's first or second piece, so the screen never sits empty.
- `art`: at most one a scene, one simple object that makes the point or the joke. Reuse a name to bring the same picture back. A plain scene rarely wants any.

**Three Shorts**: 15 to 59 seconds each, one idea that stands alone, opening mid-thought.

**The writing**: titles say what the viewer gets, without clickbait. The description's first line is the point; link https://codemyspec.com at the end. `words` on the thumbnail add to the title, at most 28 characters, and its `scene` is a paper one where John looks alive. `tweet` is one stretch of John's own words, up to 280 characters, or leave it out.

No em dashes, no hype, no LinkedIn. Nothing from CodeMySpec's own evals or benchmarks.
