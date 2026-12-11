"""Does one step of an order, as the factory engine's `perform` hook.

In, on stdin:  {"step": {"name", ...}, "traveler": {"kind", "key", "note", "evidence", ...}}
Out, on stdout: {"verdict", "note"}; an empty object means John has to answer first.
Everything an order makes is kept in work/<key>/.
"""
import html, json, os, pathlib, re, secrets, shutil, subprocess, sys, time, urllib.error, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
GITHUB = ROOT.parent
DOCS = GITHUB / "code_my_spec_docs"
APP = GITHUB / "code_my_spec"
MARKETING = GITHUB / "marketing"
PLUGIN = ROOT / "vendor/claude-blog"  # someone else's, never edited
OURS = ROOT / "plugin"  # everything we add
PY = ROOT / ".venv/bin/python"
SITE, IMAGES = "https://codemyspec.com", "https://images.codemyspec.com"
REVIEW_PASS, SCORE_PASS, TRIES = 80, 70, 3
# Free to run twice: a browser or a connection drops now and then.
AGAIN = {"lint", "images", "gates", "score", "check-live"}
JOHN = {"interview", "approve", "press-publish", "resolve"}

DONE = {"verdict": "done"}


def failed(note):
    return {"verdict": "failed", "note": note}


class Broken(Exception):
    """Something the writer can't fix. The order goes to hold with this as the reason."""


def sh(*args, cwd=None, ok=(0,), **kw):
    out = subprocess.run([str(a) for a in args], cwd=cwd, capture_output=True, text=True, **kw)
    if ok is not None and out.returncode not in ok:
        raise Broken(f"{args[0]} {args[1] if len(args) > 1 else ''} failed: {(out.stderr or out.stdout).strip()[-1500:]}")
    return out


def get(url):
    """The page at url as (status, bytes)."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (marketing-factory)"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


# ---- posts

def split(text):
    m = re.match(r"---\s*\n(.*?)\n---\s*\n(.*)", text, re.S)
    if not m:
        raise Broken("the post has no front matter")
    return m.groups()


def field(front, name):
    m = re.search(rf"^{name}:[ \t]*(.*)$", front, re.M)
    value = re.sub(r"\s+#.*$", "", m.group(1)).strip() if m else ""
    return "" if value in ("null", "~") else value.strip("\"'")


def shortcodes(text):
    return sorted(re.findall(r"\{\{\s*([a-z0-9_]+)", text))


def prepared(key, text):
    """The post as claude-blog's scripts read one: their header, whole links, no site shortcodes."""
    front, body = split(text)
    body = re.sub(r"\{\{\s*[a-z0-9_]+[^{}]*\}\}", "", body)
    body = re.sub(r"\A\s*# .*\n", "", body)
    body = re.sub(r"(?<=\]\()/(?!/)", f"{SITE}/", body)
    body = re.sub(r"\[?!\[[^\]]*\]\(https://img\.shields\.io[^)]*\)(\]\([^)]*\))?", "", body)
    today = time.strftime("%Y-%m-%d")
    head = {"title": field(front, "title"), "description": field(front, "meta_description"),
            "date": (field(front, "publish_at") or today)[:10], "lastUpdated": today, "author": "John Davenport",
            "canonical": f"{SITE}/blog/{key}", "site_name": "CodeMySpec"}
    return "---\n" + "".join(f"{k}: {json.dumps(v, ensure_ascii=False)}\n" for k, v in head.items()) + "---\n" + body


def lint_problems(text, base=None):
    """What the site or the house rules would refuse, besides Vale."""
    front, body = split(text)
    out = []
    for name, most in (("meta_title", 60), ("meta_description", 160)):
        value = field(front, name)
        if not value or len(value) > most:
            out.append(f"{name} must be 1 to {most} characters; it is {len(value)}")
    prose = re.sub(r"^```.*?^```", "", body, flags=re.S | re.M)
    level = 1
    for hashes, title in re.findall(r"^(#{1,6}) +(.+)$", prose, re.M):
        if len(hashes) > level + 1:
            out.append(f"heading skips a level: {hashes} {title}")
        level = len(hashes)
    if base:
        was_front, was_body = split(base)
        for name in ("slug", "type", "publish_at", "expires_at", "protected"):
            if field(front, name) != field(was_front, name):
                out.append(f"front matter {name} may not change; it was {field(was_front, name)!r}")
        if shortcodes(was_body) != shortcodes(body):
            out.append(f"the {{{{...}}}} call-to-action blocks must all stay: {', '.join(shortcodes(was_body))}")
    return out


def verdict_of(review):
    """claude-blog's machine-readable verdict: its score and its critical problems."""
    m = re.findall(r"<!--\s*review-verdict:v1\s*(\{.*?\})\s*-->", review, re.S)
    if not m:
        raise Broken("the reviewer gave no readable verdict")
    said = json.loads(m[-1])
    return said["overall_score"], said.get("p0_open") or []


def stuck(traveler, name):
    """Whether one more failure at this step is the last one allowed since the order came to its station."""
    visit = []
    for e in traveler.get("evidence", []):
        visit = [] if e["name"] == "arrived" else visit + [e]
    return sum(e["name"] == name and e["verdict"] == "failed" for e in visit) >= TRIES - 1


def told(traveler):
    """What the writer should hear: what failed since it last wrote, and what John said."""
    ev = traveler.get("evidence", [])
    last = max((i for i, e in enumerate(ev) if e["name"] == "write"), default=-1)
    new = [f"{e['name']}: {e['note']}" for e in ev[last + 1:] if e.get("note") and e["name"] != "arrived" and e["verdict"] not in ("done", "broken")]
    john = [f"John said ({e['name']}): {e['note']}" for e in ev if e["name"] in ("approve", "resolve") and e.get("note")]
    return "\n\n".join(dict.fromkeys(john + new))


def blameless(traveler):
    """Whether the order is back from hold only because a later step broke: there's nothing new for the writer."""
    ev = [e for e in traveler.get("evidence", []) if e["name"] != "arrived"]
    if not ev or ev[-1]["name"] != "resolve" or ev[-1].get("note"):
        return False
    before = [e for e in ev if e["name"] != "resolve"]
    return bool(before) and before[-1]["verdict"] == "broken" and before[-1]["name"] not in ("write", "research", "brief")


# ---- the order's folder

class Order:
    def __init__(self, traveler):
        self.t, self.key, self.kind = traveler, traveler["key"], traveler["kind"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", self.key):
            raise Broken(f"an order is named by its post's slug, and {self.key!r} is not one")
        self.dir = ROOT / "work" / self.key
        self.dir.mkdir(parents=True, exist_ok=True)

    def read(self, name, default=None):
        p = self.dir / name
        if p.exists():
            return p.read_text()
        if default is None:
            raise Broken(f"{name} is missing from work/{self.key}")
        return default

    def save(self, name, text):
        (self.dir / name).write_text(text)

    def base(self):
        return self.read("base.md", "") or None

    def agent(self, prompt, tools, agent=None, schema=None, see=()):
        """One Claude run with both plugins loaded, in the order's folder."""
        cmd = ["claude", "-p", "--plugin-dir", PLUGIN, "--plugin-dir", OURS, "--setting-sources", "project", "--strict-mcp-config",
               "--tools", ",".join(tools), "--allowedTools", ",".join(tools), "--permission-mode", "acceptEdits",
               "--max-budget-usd", "15", "--output-format", "json"]
        if agent:
            cmd += ["--agent", agent]
        if schema:
            cmd += ["--json-schema", json.dumps(schema)]
        for folder in see:
            cmd += ["--add-dir", str(folder)]
        began = time.time()
        out = sh(*cmd, cwd=self.dir, ok=None, input=prompt, timeout=3600)
        try:
            said = json.loads(out.stdout)
        except ValueError:
            raise Broken(f"the agent did not answer: {(out.stderr or out.stdout).strip()[-800:]}")
        with open(self.dir / "runs.log", "a") as log:
            log.write(f"{time.strftime('%F %T')} {agent or tools} {time.time() - began:.0f}s ${said.get('total_cost_usd') or 0:.2f}\n")
        if said.get("is_error"):
            raise Broken(f"the agent failed: {str(said.get('result') or said.get('subtype'))[-800:]}")
        if schema:
            if not said.get("structured_output"):
                raise Broken("the agent gave no structured answer")
            return said["structured_output"]
        return said["result"]

    def prompt(self, name, **parts):
        text = (OURS / "prompts" / f"{name}.md").read_text()
        parts = {"key": self.key, "kind": self.kind, "note": self.t.get("note") or "(none)", "today": time.strftime("%Y-%m-%d"), **parts}
        return re.sub(r"\{\{(\w+)\}\}", lambda m: str(parts[m.group(1)]), text)


# ---- steps

def research(o):
    sh("git", "fetch", "-q", "origin", cwd=DOCS)
    tree = [p for p in sh("git", "ls-tree", "-r", "--name-only", "origin/main", "content", cwd=DOCS).stdout.split("\n") if p.endswith(".md")]
    site, mine = [], None
    for path in tree:
        text = sh("git", "show", f"origin/main:{path}", cwd=DOCS).stdout
        if not text.startswith("---"):
            continue
        front, _ = split(text)
        slug = field(front, "slug") or pathlib.Path(path).stem
        if field(front, "type") != "blog":
            continue
        site.append(f"- /blog/{slug}: {field(front, 'title')}")
        if slug == o.key:
            mine = (path, text)
    if o.kind == "refresh" and not mine:
        raise Broken(f"there is no post {o.key} to refresh")
    if o.kind == "post" and mine:
        raise Broken(f"a post {o.key} already exists; order a refresh instead")
    if mine:
        o.save("path", mine[0])
        o.save("base.md", mine[1])
        o.save("post.md", mine[1])
    o.save("site.md", "\n".join(site))
    o.save("research.md", o.agent(o.prompt("research", post=mine[1] if mine else "(a new post: nothing yet)", site="\n".join(site)),
                                  ["WebSearch", "WebFetch"], agent="claude-blog:blog-researcher"))
    return DONE


def brief(o):
    o.agent(o.prompt("brief"), ["Read", "Write", "Skill"])
    o.read("brief.md")
    return {**DONE, "note": f"work/{o.key}/brief.md"}


def write(o):
    if blameless(o.t):
        return {**DONE, "note": "unchanged: a later step broke, not the post"}
    voice = o.dir / "voice"
    voice.mkdir(exist_ok=True)
    for name in ("tone-guide.md", "voice-profile.md", "blog-format.md"):
        shutil.copy(MARKETING / name, voice / name)
    o.agent(o.prompt("write", told=told(o.t) or "(first draft)", has_dictation="yes" if (o.dir / "dictation.md").exists() else "no"),
            ["Read", "Edit", "Write", "Grep", "Glob", "Skill"], agent="codemyspec-marketing:post-writer")
    if split(o.read("post.md")) and o.base() and o.read("post.md") == o.base():
        raise Broken("the writer changed nothing")
    return DONE


def lint(o):
    out = lint_problems(o.read("post.md"), o.base())
    vale = sh("vale", f"--config={MARKETING}/vale/blog.vale.ini", "--output=JSON", "--no-exit", "post.md", cwd=o.dir)
    for alerts in json.loads(vale.stdout or "{}").values():
        out += [f"line {a['Line']}: {a['Message']}" for a in alerts if a["Severity"] != "suggestion"]
    return failed("\n".join(out)) if out else DONE


def images(o):
    d = o.dir / "check"
    d.mkdir(exist_ok=True)
    status, data = get(f"{IMAGES}/hero-{o.key}.webp")
    if status == 200 and data[:4] == b"RIFF":
        (d / "hero.webp").write_bytes(data)
        return DONE
    local = APP / f"priv/static/images/hero-{o.key}.webp"
    if not local.exists():
        sh("bin/gen-hero-image", o.key, o.read("hero.txt").strip(), cwd=APP)
        sh("bin/gen-og-image", field(split(o.read("post.md"))[0], "title"), f"priv/static/images/og-blog-{o.key}.png", cwd=APP)
        sh("bin/generate-hero-variants", f"hero-{o.key}.webp", cwd=APP)
    shutil.copy(local, d / "hero.webp")
    return {**DONE, "note": "made a new hero and social image"}


def scripts_env():
    return {**os.environ, "PLAYWRIGHT_BROWSERS_PATH": str(ROOT / ".browsers")}


def gates(o):
    d = o.dir / "check"
    (d / f"{o.key}.md").write_text(prepared(o.key, o.read("post.md")))
    sh(PY, PLUGIN / "scripts/blog_render.py", "--md", d / f"{o.key}.md", "--out-dir", d, "--json", env=scripts_env(), cwd=o.dir)
    out = []
    for gate in (2, 3, 5):  # 1 asks what tools there are; 4 is the review step, with our own pass mark
        ran = sh(PY, PLUGIN / "scripts/blog_preflight.py", "--draft", d, "--gate", gate, "--json", env=scripts_env(), cwd=o.dir, ok=(0, 1))
        for g in json.loads(ran.stdout)["gates"]:
            out += [f"gate {g['gate']} ({g['name']}): {v}" for v in g["violations"]]
    return failed("\n".join(out)) if out else DONE


def preview(o):
    """The post as the site will show it: the live page (or, for a new post, another's) with this text in it."""
    text = o.read("post.md")
    front, body = split(text)
    status, page = get(f"{SITE}/blog/{o.key}")
    was = split(o.base())[0] if o.base() else None
    if status != 200:
        _, page = get(f"{SITE}/blog/openspec-vs-spec-kit")
        was = split(sh("git", "show", "origin/main:content/openspec-vs-spec-kit.md", cwd=DOCS).stdout)[0]
    page = page.decode()
    for name in ("title", "meta_title", "meta_description"):
        old, new = field(was, name), field(front, name)
        if old:
            page = page.replace(html.escape(old), html.escape(new)).replace(old, new)
    clean = re.sub(r"\{\{\s*[a-z0-9_]+[^{}]*\}\}", "", body)
    clean = re.sub(r"\A\s*# .*\n", "", clean)
    inner = sh("pandoc", "-f", "gfm", "-t", "html5", "--no-highlight", input=clean).stdout
    out, n = re.subn(r'(<div class="ui-article[^"]*">).*?(</div>\s*<aside[^>]*data-test="about-author")', lambda m: m[1] + inner + m[2], page, count=1, flags=re.S)
    if not n:
        raise Broken("the site's page has changed shape, so no preview could be made")
    if status != 200:
        out = out.replace("openspec-vs-spec-kit", o.key)
    o.save("preview.html", out)
    return o.dir / "preview.html"


def score(o):
    ran = sh(PY, PLUGIN / "scripts/analyze_blog.py", preview(o), "--format", "json", cwd=o.dir)
    said = json.loads(ran.stdout)
    o.save("score.json", ran.stdout)
    total = said["score"]["total"]
    if total < SCORE_PASS:
        return failed(f"the page scores {total}, and {SCORE_PASS} passes:\n" + "\n".join(i["issue"] for i in said.get("issues", [])[:8]))
    return {**DONE, "note": str(total)}


def review(o):
    refs = PLUGIN / "skills/blog"
    d = o.dir / "check"
    said = o.agent(o.prompt("review", draft=d / f"{o.key}.md", preview=o.dir / "preview.html", references=refs / "references",
                            templates=refs / "templates", nonce=secrets.token_hex(16)),
                   ["Read", "Grep", "Glob"], agent="claude-blog:blog-reviewer", see=[refs])
    o.save("review.md", said)
    total, critical = verdict_of(said)
    if critical or total < REVIEW_PASS:
        o.save(f"review-{int(time.time())}-{total}.md", said)
        return failed(f"the reviewer gave it {total} ({REVIEW_PASS} passes), with {len(critical)} critical problems. Its report is review.md.\n" + "\n".join(critical))
    return {**DONE, "note": str(total)}


FACTS = {"type": "object", "required": ["report", "wrong"], "properties": {
    "report": {"type": "string"}, "wrong": {"type": "array", "items": {"type": "string"}}}}


def facts(o):
    o_prev = o.read("facts.md", "") or "(not checked before: check every claim)"
    said = o.agent(o.prompt("facts", post=o.read("post.md"), before=o_prev), ["WebSearch", "WebFetch"], agent="codemyspec-marketing:fact-checker", schema=FACTS)
    o.save("facts.md", said["report"] + ("\n\n## Wrong or unsupported\n" + "\n".join(f"- {w}" for w in said["wrong"]) if said["wrong"] else ""))
    return failed("\n".join(said["wrong"])) if said["wrong"] else DONE


def land(o):
    """Puts the post on the docs main branch, keeping anything that landed there meanwhile."""
    sh("git", "fetch", "-q", "origin", cwd=DOCS)
    tree = o.dir / "docs"
    if tree.exists():
        sh("git", "worktree", "remove", "--force", tree, cwd=DOCS)
    sh("git", "worktree", "add", "-q", "--detach", tree, "origin/main", cwd=DOCS)
    path = tree / (o.read("path", "").strip() or f"content/{o.key}.md")
    text = o.read("post.md")
    if o.base():
        text = re.sub(r'^(\s+updated:).*$', rf'\1 "{time.strftime("%Y-%m-%d")}T00:00:00Z"', text, count=1, flags=re.M)
        o.save("landing.md", text)
        merged = sh("git", "merge-file", "-p", o.dir / "landing.md", o.dir / "base.md", path, ok=None)
        if merged.returncode != 0:
            raise Broken(f"{path.name} changed on main while this was written, and the two don't merge")
        text = merged.stdout
    path.write_text(text)
    sh("git", "add", path, cwd=tree)
    sh("git", "commit", "-q", "-m", f"{'Refresh' if o.base() else 'Add'} {o.key}\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>", cwd=tree)
    sh("git", "push", "-q", "origin", "HEAD:main", cwd=tree)
    return DONE


def upload(o):
    tree = o.dir / "docs"
    if get(f"{IMAGES}/hero-{o.key}.webp")[0] != 200:
        sh("bin/sync-images", "--exclude", "*", "--include", f"hero-{o.key}*", "--include", f"og-blog-{o.key}*", cwd=APP)
    sh("bin/publish-pdfs", o.key, cwd=tree)
    sh("git", "worktree", "remove", "--force", tree, cwd=DOCS)
    return DONE


def check_live(o):
    bad = [url for url in (f"/blog/{o.key}", f"/blog/{o.key}.md", f"/blog/{o.key}.pdf") if get(SITE + url)[0] != 200]
    if bad:
        raise Broken("not live: " + ", ".join(bad))
    live = get(f"{SITE}/blog/{o.key}.md")[1].decode()
    lines = sorted((l.strip() for l in split(o.read("post.md"))[1].splitlines() if "{{" not in l and "](" not in l), key=len)[-5:]
    if sum(l in live for l in lines) < 3:
        raise Broken("the live post is not the new text yet: Sync and Publish it on the Content page")
    return DONE


STEPS = {"research": research, "brief": brief, "write": write, "lint": lint, "images": images, "gates": gates, "score": score,
         "review": review, "facts": facts, "land": land, "upload": upload, "check-live": check_live}


def main():
    work = json.load(sys.stdin)
    name, traveler = work["step"]["name"], work["traveler"]
    if name in JOHN:
        return {}
    try:
        order = Order(traveler)
        try:
            said = STEPS[name](order)
        except Broken:
            if name not in AGAIN:
                raise
            time.sleep(5)
            said = STEPS[name](order)
    except Broken as why:
        return {"verdict": "broken", "note": str(why)}
    except Exception as why:
        return {"verdict": "broken", "note": f"{name}: {type(why).__name__}: {why}"}
    if said["verdict"] == "failed" and stuck(traveler, name):
        said["verdict"] = "stuck"
    return said


if __name__ == "__main__":
    print(json.dumps(main()))
