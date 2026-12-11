import json
import step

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

steps = {s["name"] for w in json.load(open("factory.json"))["workflows"] for s in w["steps"]}
assert steps == set(step.STEPS) | step.JOHN, steps ^ (set(step.STEPS) | step.JOHN)
print("ok")
