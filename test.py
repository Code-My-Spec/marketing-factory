import json
import step
import video

POST = '---\nslug: a\ntype: blog\ntitle: "T"\nmeta_title: "T"\nmeta_description: "D"\npublish_at: 2026-01-01\n---\n# T\n\n## One\n\n[x](/blog/b) {{some_cta a="b"}}\n'

p = step.prepared("a", POST)
assert "https://codemyspec.com/blog/b" in p and "{{" not in p and 'date: "2026-01-01"' in p, p
assert step.lint_problems(POST, POST) == []
assert "skips" in step.lint_problems(POST.replace("## One", "### One"))[0]
assert "call-to-action" in step.lint_problems(POST.replace('{{some_cta a="b"}}', ""), POST)[0]
assert "slug" in step.lint_problems(POST.replace("slug: a", "slug: b"), POST)[0]
assert step.lint_problems(POST + "```\n#### not a heading\n```\n") == []
assert "160" in step.lint_problems(POST.replace('"D"', '"' + "D" * 161 + '"'))[0]

assert step.verdict_of('x <!-- review-verdict:v1\n{"overall_score": 71, "p0_open": ["bad"]}\n-->') == (71, ["bad"])

assert step.wrong_in('ok\n```json\n{"wrong": ["a {b}"]}\n```') == ["a {b}"]

e = lambda n, v, note="": {"name": n, "verdict": v, "note": note}
fail = e("lint", "failed", "dash")
assert not step.stuck({"evidence": [e("arrived", ""), fail]}, "lint")
assert step.stuck({"evidence": [e("arrived", ""), fail, fail]}, "lint")
assert not step.stuck({"evidence": [fail, fail, e("arrived", "")]}, "lint"), "a new visit starts again"
assert step.told({"evidence": [e("write", "done"), fail]}) == "lint: dash"
assert step.told({"evidence": [fail, e("write", "done")]}) == ""
assert "too long" in step.told({"evidence": [e("write", "done"), e("approve", "rejected", "too long"), e("arrived", "rejected", "too long")]})

broke, sent = e("gates", "broken", "x"), e("resolve", "done")
assert step.blameless({"evidence": [e("write", "done"), broke, e("arrived", "broken", "x"), sent, e("arrived", "done")]})
assert not step.blameless({"evidence": [e("write", "done"), broke, e("resolve", "done", "also cut it down")]})
assert not step.blameless({"evidence": [e("write", "broken"), sent]})

assert video.spans(10, [2, 5], [3, 6]) == [(0, 2.12), (2.88, 5.12), (5.88, 10)]
assert video.spans(10, [0, 8], [1]) == [(0.88, 8.12)], "silence to the end"
P = {f"t1.{i}": {"id": f"t1.{i}", "take": "t1", "start": i * 5.0, "end": i * 5.0 + 5, "text": "some words John said"} for i in range(6)}
assert video.runs(["t1.0", "t1.1", "t1.3"], P) == [["t1", 0.0, 10.0], ["t1", 15.0, 20.0]]
S = {"beat": "B", "look": "paper", "color": "red", "say": ["t1.0", "t1.1", "t1.2", "t1.3"], "words": [{"text": "X", "on": "t1.1"}]}
C = {"scenes": [S], "shorts": [{"name": f"s{i}", "title": "T", "scenes": [S]} for i in range(3)], "titles": ["a", "b", "c"], "description": "D", "thumbnail": {"words": "W", "scene": 1}, "tweet": "words John said"}
assert video.cut_problems(C, P) == []
assert "no piece" in video.cut_problems({**C, "scenes": [{**S, "say": ["t9.1"], "words": []}]}, P)[0]
assert "own words" in video.cut_problems({**C, "tweet": "never said"}, P)[0]
assert [c["text"] for c in video.captions(["t1.0"], P, 2)] == ["some words", "John said"]
assert video.srt([{"from": 1.5, "to": 2, "text": "x"}]).startswith("1\n00:00:01,500 --> 00:00:02,000\nx")
assert video.chapters({"scenes": [{**S, "beat": b} for b in "abc"]}, P) == "0:00 a\n0:20 b\n0:40 c"
assert video.chapters({"scenes": [S]}, P) == ""
assert video.person_box("x1:100 x2:900 y1:50 y2:1079 \nx1:80 x2:700 y1:60 y2:1079") == "880:1060:50:20", video.person_box("x1:100 x2:900 y1:50 y2:1079 \nx1:80 x2:700 y1:60 y2:1079")
assert video.person_box("") is None
import datetime
assert video.slots(datetime.datetime(2026, 12, 11, 9), {datetime.date(2026, 12, 14)}, 2) == ["2026-12-15T16:00:00Z", "2026-12-16T17:00:00Z", "2026-12-17T17:00:00Z"]
assert {p[1] for p in video.posts(C, ["a"] * 4, {"youtube": 1, "x": 1, "linkedin": 1})} == {"youtube", "x"}
assert video.filmed({"evidence": [{"name": "arrived", "station": "film", "at": 5}, {"name": "film", "verdict": "done", "at": 9, "note": "2026-12-11 10-00-00"}]}) == (5, 9, ["2026-12-11 10-00-00"])

steps = {s["name"] for w in json.load(open("factory.json"))["workflows"] for s in w["steps"]}
assert steps == set(step.STEPS) | step.JOHN, steps ^ (set(step.STEPS) | step.JOHN)
print("ok")
