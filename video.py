"""The video order's steps: research a topic, plan it with John, gather what John films, cut it, and post it.

Everything a video makes is kept in work/<key>/. Recordings stay where OBS saves them.
"""
import datetime, hashlib, json, os, pathlib, re, shutil, subprocess, sys, time

import step
from step import Broken, DONE, failed, sh

ROOT, GITHUB, OURS = step.ROOT, step.GITHUB, step.OURS
NOTES = GITHUB / "code_my_spec_marketing/.code_my_spec/marketing_projects"
FOOTAGE = NOTES / "footage-library/footage.py"
MOVIES = [pathlib.Path("/Volumes/X10 Pro/Movies"), pathlib.Path.home() / "Movies"]
WHISPER = pathlib.Path.home() / "Library/Application Support/com.prakashjoshipax.VoiceInk/WhisperModels/ggml-large-v3-turbo-q5_0.bin"
STUDIO, YOUTUBE = ROOT / "studio", ROOT / "vendor/claude-youtube"
FPS, TOO_BLURRY, TOO_QUIET, LOUD = 30, 9.0, -50.0, -14.0
WORDS = re.compile(r"[a-z0-9']+")


def ffmpeg(*args):
    return sh("ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args)


def seconds(path):
    return float(sh("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path).stdout.strip() or 0)


# ---- research and plan

def note_files(key):
    """What's already known: an earlier research folder for this topic, the why clips, every transcript."""
    out = [p for p in (NOTES / key, NOTES / key.removesuffix("-video"), NOTES / f"{key}-video") if p.is_dir()]
    return out + [NOTES / "why-video", NOTES / "footage-library", MOVIES[0] / "transcripts"]


def video_research(o):
    see = [p for p in note_files(o.key) if p.exists()]
    said = o.agent(o.prompt("video-research", see="\n".join(f"- {p}" for p in see)), ["WebSearch", "WebFetch", "Read", "Grep", "Glob", "Skill"],
                   see=see, plugins=[YOUTUBE])
    o.save("research.md", said)
    return DONE


def plan(o):
    o.agent(o.prompt("video-plan", told=step.told(o.t, "plan") or "(first plan)"), ["Read", "Write", "Skill"], plugins=[YOUTUBE])
    o.read("plan.md")
    return {**DONE, "note": f"work/{o.key}/plan.md"}


# ---- filming

def filmed(traveler):
    """When filming began and last ended, and any recordings John named."""
    ev = traveler.get("evidence", [])
    began = next((e["at"] for e in ev if e["name"] == "arrived" and e.get("station") == "film"), None)
    films = [e for e in ev if e["name"] == "film" and e["verdict"] == "done"]
    if not films:
        raise Broken("nothing has been filmed yet")
    return began, films[-1]["at"], list(dict.fromkeys(n for e in films for n in re.findall(r"\d{4}-\d\d-\d\d \d\d-\d\d-\d\d", e.get("note") or "")))


def recordings(began, ended, named):
    """The recordings John named, or else every one OBS started while the order was at the film station."""
    out = {}
    for folder in MOVIES:
        for p in folder.glob("20??-??-?? ??-??-??.m??"):
            try:
                at = time.mktime(time.strptime(p.stem, "%Y-%m-%d %H-%M-%S"))
            except ValueError:
                continue
            if p.stem in named if named else began <= at <= ended:
                out.setdefault(p.stem, p)
    missing = set(named) - set(out)
    if missing:
        raise Broken("no such recording: " + ", ".join(sorted(missing)))
    return [out[k] for k in sorted(out)]


def others_takes(key):
    return {t["file"] for p in (ROOT / "work").glob("*/takes.json") if p.parent.name != key for t in json.loads(p.read_text())}


def take_problems(p):
    out = sh("ffmpeg", "-hide_banner", "-ss", 1, "-t", 6, "-i", p, "-vf", "fps=2,crop=iw/2:ih*0.7,blurdetect=block_width=32:block_height=32:block_pct=80",
             "-af", "volumedetect", "-f", "null", "-", ok=None).stderr
    blur, loud = re.search(r"blur mean: ([\d.]+)", out), re.search(r"mean_volume: (-?[\d.]+)", out)
    bad = []
    if blur and float(blur[1]) > TOO_BLURRY:
        bad.append("is out of focus")
    if not loud:
        bad.append("has no sound")
    elif float(loud[1]) < TOO_QUIET:
        bad.append("is too quiet")
    return bad


def speech(p):
    """The stretches of a recording where John is talking, between the pauses."""
    log = sh("ffmpeg", "-hide_banner", "-i", p, "-vn", "-af", "silencedetect=noise=-38dB:d=0.35", "-f", "null", "-", ok=None).stderr
    return spans(seconds(p), [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", log)], [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)])


def spans(total, starts, ends, pad=0.12):
    ends = ends + [total] * (len(starts) - len(ends))
    out, at = [], 0.0
    for s, e in [*zip(starts, ends), (total, total)]:
        if s - at > 0.15:
            a = max(at - pad, out[-1][1] if out else 0.0)
            out.append((round(a, 3), round(min(total, s + pad), 3)))
        at = e
    return out


def transcribe(p, name, folder):
    """The recording as pieces {id, take, start, end, text}."""
    folder.mkdir(parents=True, exist_ok=True)
    parts = speech(p)
    ffmpeg("-i", p, "-vn", "-ac", 1, "-ar", 16000, folder / "all.wav")
    wavs = []
    for i, (a, b) in enumerate(parts):
        wavs.append(folder / f"{i}.wav")
        ffmpeg("-ss", a, "-to", b, "-i", folder / "all.wav", wavs[-1])
    if wavs:
        sh("whisper-cli", "-m", WHISPER, "-np", "-otxt", *[x for w in wavs for x in ("-f", w)], timeout=3600)
    out = []
    for i, (a, b) in enumerate(parts):
        t = folder / f"{i}.wav.txt"
        text = " ".join(t.read_text().split()) if t.exists() else ""
        if text and not re.fullmatch(r"[\[(].*[\])]", text):
            out.append({"id": f"{name}.{i}", "take": name, "start": a, "end": b, "text": text})
    return out


def takes(o):
    began, ended, named = filmed(o.t)
    theirs = others_takes(o.key)
    recs = [p for p in recordings(began, ended, named) if named or str(p) not in theirs]
    if not recs:
        return failed("no recordings turned up since filming began: check that OBS saved them, or name them")
    told = set(json.loads(o.read("told.json", "[]")))
    bad = [f"{p.stem} {' and '.join(b)}" for p in recs if p.stem not in told and (b := take_problems(p))]
    if bad:  # said once: filming again, or saying so again, goes on without another word
        o.save("told.json", json.dumps(sorted(told | {p.stem for p in recs})))
        return failed("film again, or say filmed again to use them anyway: " + "; ".join(bad))
    had = {t["file"]: t for t in json.loads(o.read("takes.json", "[]"))}
    pieces = [x for x in json.loads(o.read("pieces.json", "[]")) if x["take"] in {t["take"] for f, t in had.items() if f in map(str, recs)}]
    names = iter(f"t{n}" for n in range(1, 10_000) if f"t{n}" not in {t["take"] for t in had.values()})
    for p in recs:
        if str(p) not in had:
            had[str(p)] = {"take": next(names), "file": str(p)}
            pieces += transcribe(p, had[str(p)]["take"], o.dir / "speech" / had[str(p)]["take"])
    if not pieces:
        return failed("nobody is talking in those recordings")
    kept = [had[str(p)] for p in recs]
    o.save("takes.json", json.dumps(kept, indent=1))
    o.save("pieces.json", json.dumps(pieces, indent=1))
    o.save("words.md", "\n\n".join(f"## {t['take']} ({pathlib.Path(t['file']).stem})\n\n" + " ".join(x["text"] for x in pieces if x["take"] == t["take"]) for t in kept))
    return {**DONE, "note": f"{len(kept)} recordings, {sum(x['end'] - x['start'] for x in pieces) / 60:.0f} minutes of talking"}


def keep(o):
    """Copies the recordings and their transcripts to S3. The video goes on without it: the originals are on the drive."""
    for what in ("transcribe", "save"):
        ran = sh(sys.executable, FOOTAGE, what, ok=None, timeout=3600)
        if ran.returncode:
            return {**DONE, "note": "NOT BACKED UP: " + (ran.stderr or ran.stdout).strip()[-300:]}
    return {**DONE, "note": "backed up"}


# ---- the edit

LOOKS, COLORS = {"paper", "plain", "words"}, {"yellow", "pink", "teal", "red", "blue"}


def cut_problems(cut, pieces):
    """What's wrong with the editor's cut list."""
    out = []

    def scenes(where, ss):
        if not ss:
            out.append(f"{where} has no scenes")
        for n, s in enumerate(ss, 1):
            at = f"{where} scene {n}"
            say = s.get("say") or []
            if not say:
                out.append(f"{at} says nothing")
            out.extend(f"{at}: there is no piece {x}" for x in say if x not in pieces)
            if s.get("look") not in LOOKS:
                out.append(f"{at}: look must be one of {', '.join(sorted(LOOKS))}")
            if s.get("color") not in COLORS:
                out.append(f"{at}: color must be one of {', '.join(sorted(COLORS))}")
            for w in s.get("words") or []:
                if w.get("on") not in say:
                    out.append(f"{at}: the words {w.get('text')!r} appear on a piece the scene doesn't say")
                if not 0 < len(w.get("text") or "") <= 24:
                    out.append(f"{at}: on-screen words must be 1 to 24 characters: {w.get('text')!r}")
            for a in s.get("art") or []:
                if a.get("on") not in say:
                    out.append(f"{at}: the art {a.get('name')!r} appears on a piece the scene doesn't say")
                if not re.fullmatch(r"[a-z0-9-]+", a.get("name") or "") or not a.get("what"):
                    out.append(f"{at}: art needs a name in lower case with dashes, and what it shows")

    scenes("the video", cut.get("scenes"))
    shorts = cut.get("shorts") or []
    if len(shorts) != 3:
        out.append("there must be three Shorts")
    for s in shorts:
        if not re.fullmatch(r"[a-z0-9-]+", s.get("name") or ""):
            out.append("a Short needs a name in lower case with dashes")
        if not 0 < len(s.get("title") or "") <= 100:
            out.append(f"Short {s.get('name')}: title must be 1 to 100 characters")
        scenes(f"Short {s.get('name')}", s.get("scenes"))
        long = sum(pieces[x]["end"] - pieces[x]["start"] for c in s.get("scenes") or [] for x in c.get("say") or [] if x in pieces)
        if not 15 <= long <= 59:
            out.append(f"Short {s.get('name')} is {long:.0f} seconds; it must be 15 to 59")
    if len(cut.get("titles") or []) != 3 or any(not 0 < len(t) <= 100 for t in cut.get("titles") or []):
        out.append("there must be three titles of 1 to 100 characters, the best first")
    if not cut.get("description"):
        out.append("there's no description")
    thumb = cut.get("thumbnail") or {}
    if not 0 < len(thumb.get("words") or "") <= 28 or not isinstance(thumb.get("scene"), int) or not 0 < thumb["scene"] <= len(cut.get("scenes") or []):
        out.append("the thumbnail needs 1 to 28 characters of words and the number of a scene")
    elif (cut["scenes"][thumb["scene"] - 1]).get("look") != "paper":
        out.append("the thumbnail's scene must have the paper look")
    if cut.get("tweet"):
        heard = " ".join(WORDS.findall(" ".join(p["text"] for p in pieces.values()).lower()))
        if len(cut["tweet"]) > 280 or " ".join(WORDS.findall(cut["tweet"].lower())) not in heard:
            out.append("the tweet must be John's own words from one stretch of the recording, at most 280 characters")
    return out


def ours(cut):
    """Every word of ours that will be read: not John's speech."""
    every = [*cut["scenes"], *(c for s in cut["shorts"] for c in s["scenes"])]
    return "\n\n".join([*cut["titles"], cut["description"], cut["thumbnail"]["words"], *(f"{s['title']}\n\n{s.get('description', '')}" for s in cut["shorts"]),
                        *(w["text"] for s in every for w in s.get("words") or [])])


def load_cut(o):
    return json.loads(o.read("cut.json"))


def load_pieces(o):
    return {p["id"]: p for p in json.loads(o.read("pieces.json"))}


def cut(o):
    if step.blameless(o.t) and (o.dir / "cut.json").exists():
        return {**DONE, "note": "unchanged: a later step broke, not the cut"}
    o.save("pieces.txt", "\n".join(f"{p['id']} ({p['end'] - p['start']:.1f}s) {p['text']}" for p in load_pieces(o).values()))
    o.agent(o.prompt("video-cut", told=step.told(o.t, "cut") or "(first cut)"), ["Read", "Edit", "Write", "Skill"], plugins=[YOUTUBE])
    try:
        made = load_cut(o)
    except ValueError as why:
        return failed(f"cut.json isn't JSON: {why}")
    try:
        bad = cut_problems(made, load_pieces(o))
    except (TypeError, AttributeError, KeyError) as why:
        return failed(f"cut.json isn't shaped as asked: {why}")
    if not bad:
        o.save("ours.md", ours(made))
        vale = sh("vale", f"--config={step.MARKETING}/vale/blog.vale.ini", "--output=JSON", "--no-exit", "ours.md", cwd=o.dir)
        bad = [f"{a['Match']!r}: {a['Message']}" for alerts in json.loads(vale.stdout or "{}").values() for a in alerts if a["Severity"] != "suggestion"]
    return failed("\n".join(bad)) if bad else DONE


def spoken(cut):
    return [x for s in cut["scenes"] for x in s["say"]]


def claims(o):
    pieces, made = load_pieces(o), load_cut(o)
    say = " ".join(pieces[x]["text"] for x in spoken(made)) + "\n\nOur own words on screen and on YouTube:\n\n" + ours(made)
    said = o.agent(o.prompt("video-facts", words=say, before=o.read("facts.md", "") or "(not checked before: check every claim)"), ["WebSearch", "WebFetch"],
                   agent="codemyspec-marketing:fact-checker")
    o.save("facts.md", said)
    wrong = step.wrong_in(said)
    return failed("Cut or fix these:\n" + "\n".join(wrong)) if wrong else DONE


def runs(say, pieces):
    """The pieces a scene says, joined where one follows straight on from another: [take, start, end]."""
    out = []
    for x in say:
        p = pieces[x]
        if out and out[-1][0] == p["take"] and 0 <= p["start"] - out[-1][2] < 0.02:
            out[-1][2] = p["end"]
        else:
            out.append([p["take"], p["start"], p["end"]])
    return out


def clip(o, say, out, height, audio_only=False):
    """One scene's pieces, end to end, at 30 pictures a second."""
    files = {t["take"]: t["file"] for t in json.loads(o.read("takes.json"))}
    args, graph, pads, n = [], "", "", 0
    for take, a, b in runs(say, load_pieces(o)):
        args += ["-ss", a, "-to", b, "-i", files[take]]
        if not audio_only:
            graph += f"[{n}:v]fps={FPS},scale={height * 16 // 9}:{height}:force_original_aspect_ratio=increase,crop={height * 16 // 9}:{height},setsar=1,format=yuv420p[v{n}];"
            pads += f"[v{n}]"
        graph += f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,afade=t=in:d=0.02,afade=t=out:st={max(0, b - a - 0.02):.3f}:d=0.02[a{n}];"
        pads += f"[a{n}]"
        n += 1
    graph += f"{pads}concat=n={n}:v={0 if audio_only else 1}:a=1" + ("[a]" if audio_only else "[v][a]")
    maps = ["-map", "[a]"] if audio_only else ["-map", "[v]", "-map", "[a]", "-c:v", "h264_videotoolbox", "-b:v", "3M" if height < 1000 else "12M", "-c:a", "aac", "-b:a", "192k"]
    ffmpeg(*args, "-filter_complex", graph, *maps, out)


def rough(o):
    made = load_cut(o)
    d = o.dir / "rough"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir()
    for n, s in enumerate(made["scenes"], 1):
        clip(o, s["say"], d / f"{n:03}.mp4", 540)
    (d / "list.txt").write_text("".join(f"file '{n:03}.mp4'\n" for n in range(1, len(made["scenes"]) + 1)))
    ffmpeg("-f", "concat", "-safe", 0, "-i", d / "list.txt", "-c", "copy", o.dir / "rough.mp4")
    for x in made["shorts"]:
        clip(o, [p for s in x["scenes"] for p in s["say"]], o.dir / f"rough-{x['name']}.mp4", 540)
    shutil.rmtree(d)
    return {**DONE, "note": f"{seconds(o.dir / 'rough.mp4') / 60:.1f} minutes: work/{o.key}/rough.mp4"}


def wanted_art(cut):
    return {a["name"]: a["what"] for s in [*cut["scenes"], *(c for x in cut["shorts"] for c in x["scenes"])] for a in s.get("art") or []}


def art(o):
    want = wanted_art(load_cut(o))
    d = o.dir / "art"
    d.mkdir(exist_ok=True)
    told = step.told(o.t, "art")
    if want and (told or any(not (d / f"{n}.svg").exists() for n in want)):
        o.agent(o.prompt("video-art", told=told or "(first time)", want="\n".join(f"- art/{n}.svg: {w}" for n, w in want.items())), ["Read", "Edit", "Write"])
    bad = []
    for n in want:
        p = d / f"{n}.svg"
        if not p.exists():
            bad.append(f"art/{n}.svg is missing")
        elif "<script" in (text := p.read_text()) or "viewBox" not in text or sh("xmllint", "--noout", p, ok=None).returncode:
            bad.append(f"art/{n}.svg must be valid SVG with a viewBox and no scripts")
    return failed("\n".join(bad)) if bad else DONE


def tool(name):
    """A small Swift tool of ours, built the first time it's wanted."""
    built = ROOT / "work/.bin" / name
    if not built.exists():
        built.parent.mkdir(parents=True, exist_ok=True)
        sh("swiftc", "-O", STUDIO / f"{name}.swift", "-o", built, timeout=600)
    return built


def is_green(p):
    """Whether a recording was made in front of the green screen: its top corners are both green."""
    for x in ("0", "iw*0.94"):
        c = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1", "-i", str(p), "-vf", f"crop=iw*0.06:ih*0.1:{x}:ih*0.02,scale=1:1", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        if len(c) < 3 or c[1] < 60 or c[1] < c[0] * 1.2 or c[1] < c[2] * 1.08:
            return False
    return True


def person_box(log):
    """Where John is in the whole clip, from ffmpeg's bbox of each matte frame, with room round it: crop's w:h:x:y."""
    seen = [tuple(map(int, m)) for m in re.findall(r"x1:(\d+) x2:(\d+) y1:(\d+) y2:\d+", log)]
    if not seen:
        return None
    x1, x2, y1 = max(0, min(s[0] for s in seen) - 30), min(1920, max(s[1] for s in seen) + 30), max(0, min(s[2] for s in seen) - 30)
    return f"{(x2 - x1) // 2 * 2}:{(1080 - y1) // 2 * 2}:{x1 // 2 * 2}:{y1 // 2 * 2}"


def cutout(src, out, newsprint):
    """John with a white paper edge and nothing behind, as a see-through video: in newsprint, or in colour."""
    matte = out.with_suffix(".matte.mp4")
    sh(tool("matte"), src, matte, "person", timeout=3600)
    box = person_box(sh("ffmpeg", "-hide_banner", "-i", matte, "-vf", "fps=4,bbox=min_val=110", "-f", "null", "-", ok=None).stderr)
    if not box:
        raise Broken(f"nobody was found in {src.name}: give that scene the words look")
    rate, edge = (12, 9) if newsprint else (FPS, 6)
    paint = ("format=gray,eq=contrast=1.35:brightness=0.06,geq=lum='clip((lum(X,Y)-128)+128+95*cos((X+Y)*0.62)*cos((X-Y)*0.62)-70+lum(X,Y)*0.35,0,255)',eq=contrast=2"
             if newsprint else "despill=type=green:mix=0.6:expand=0.1,eq=contrast=1.08:saturation=1.1:gamma=1.05")
    ffmpeg("-i", src, "-i", matte, "-filter_complex",
           f"[0:v]crop={box},fps={rate},{paint},format=yuv444p[c];"
           f"[1:v]crop={box},fps={rate},format=gray,split[a][b];[a]erosion,gblur=sigma=1,lutyuv=y='clip((val-110)*2.2,0,255)'[m];"
           f"[b]{'dilation,' * edge}gblur=sigma=4,lutyuv=y='clip((val-70)*6,0,255)',split[d1][d2];[d1]lutyuv=y=250,format=yuv444p[w];"
           "[c][m]alphamerge[p];[w][p]overlay=format=yuv444[o];[o][d2]alphamerge,format=yuva420p[v]",
           "-map", "[v]", "-an", "-r", FPS, "-c:v", "libvpx-vp9", "-crf", 24, "-b:v", 0, "-deadline", "realtime", "-cpu-used", 6, "-row-mt", 1, "-auto-alt-ref", 0, out)
    matte.unlink()


def starts(say, pieces):
    """When each piece starts and ends in its scene, in seconds."""
    out, at = {}, 0.0
    for x in say:
        long = pieces[x]["end"] - pieces[x]["start"]
        out.setdefault(x, (at, at + long))
        at += long
    return out, at


def captions(say, pieces, most=5):
    """Captions of a few words each, spread evenly over the piece they're in."""
    out, at = [], 0.0
    for x in say:
        long = pieces[x]["end"] - pieces[x]["start"]
        words = pieces[x]["text"].split()
        groups = [" ".join(words[i:i + most]) for i in range(0, len(words), most)]
        for i, g in enumerate(groups):
            out.append({"text": g, "from": at + long * i / len(groups), "to": at + long * (i + 1) / len(groups)})
        at += long
    return out


def srt(cues):
    def t(s):
        ms = round(s * 1000)
        return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"
    return "\n".join(f"{i}\n{t(c['from'])} --> {t(c['to'])}\n{c['text']}\n" for i, c in enumerate(cues, 1))


def digest(*things):
    h = hashlib.sha1()
    for x in things:
        h.update(x.read_bytes() if isinstance(x, pathlib.Path) else json.dumps(x, sort_keys=True).encode())
    return h.hexdigest()[:16]


def remotion(o, *args):
    tmp = o.dir / "tmp"
    tmp.mkdir(exist_ok=True)  # Chrome's and the renderer's scratch: the internal disk is nearly full
    return sh("npx", "remotion", *args, "--log=error", cwd=STUDIO, env={**os.environ, "TMPDIR": str(tmp)}, timeout=7200)


def scene_props(o, s, n, tall):
    """One scene's media, made if it's new, and what the studio needs to draw it."""
    pieces, media = load_pieces(o), o.dir / "media"
    media.mkdir(exist_ok=True)
    look = s["look"]
    files = {t["take"]: t["file"] for t in json.loads(o.read("takes.json"))}
    cut = look == "paper" or look == "plain" and any(is_green(files[t]) for t in {pieces[x]["take"] for x in s["say"]})
    cid = digest(runs(s["say"], pieces), files, look, cut)
    if look != "words":
        video = media / f"{cid}.mp4"
        if not video.exists():
            clip(o, s["say"], media / f"{cid}.part.mp4", 1080)
            (media / f"{cid}.part.mp4").rename(video)
        if cut and not (media / f"{cid}.webm").exists():
            cutout(video, media / f"{cid}.part.webm", look == "paper")
            (media / f"{cid}.part.webm").rename(media / f"{cid}.webm")
    for a in s.get("art") or []:
        shutil.copy(o.dir / "art" / f"{a['name']}.svg", media)
    when, long = starts(s["say"], pieces)
    frames = max(1, round(long * FPS))
    wav = media / f"{cid}.wav"
    clip(o, s["say"], media / f"{cid}.raw.wav", 0, audio_only=True)
    ffmpeg("-i", media / f"{cid}.raw.wav", "-af", f"apad,atrim=0:{frames / FPS:.6f}", wav)
    (media / f"{cid}.raw.wav").unlink()
    count = {}

    def at(thing):  # things on the same piece land one after another
        k = count[thing["on"]] = count.get(thing["on"], -1) + 1
        a, b = when[thing["on"]]
        total = sum(x["on"] == thing["on"] for x in s.get("words") or [])
        return round((a + (b - a) * k / max(1, total)) * FPS)

    words = [{"text": w["text"], "at": at(w)} for w in s.get("words") or []]
    drawn = [{"src": f"{a['name']}.svg", "at": round(when[a["on"]][0] * FPS)} for a in s.get("art") or []]
    return {"frames": frames, "tall": tall, "n": n, "look": look, "cut": cut, "color": s["color"], "media": cid, "words": words, "art": drawn,
            "captions": captions(s["say"], pieces) if tall else []}, wav


def movie(o, name, scenes, tall):
    """Draws each scene that changed, joins them, and levels the sound."""
    d = o.dir / "scenes" / name
    d.mkdir(parents=True, exist_ok=True)
    made, wavs = [], []
    for n, s in enumerate(scenes):
        props, wav = scene_props(o, s, n, tall)
        wavs.append(wav)
        arts = [o.dir / "art" / a["src"] for a in props["art"]]
        out = d / f"{digest(props, *arts, STUDIO / 'index.tsx')}.mp4"
        if not out.exists():
            p = d / "props.json"
            p.write_text(json.dumps(props))
            part = d / "part.mp4"
            remotion(o, "render", "index.tsx", "Scene", part, f"--props={p}", f"--public-dir={o.dir / 'media'}", "--muted", "--crf=18", "--gl=angle")
            part.rename(out)
        made.append(out)
    (d / "video.txt").write_text("".join(f"file '{p}'\n" for p in made))
    (d / "audio.txt").write_text("".join(f"file '{p}'\n" for p in wavs))
    ffmpeg("-f", "concat", "-safe", 0, "-i", d / "audio.txt", "-c:a", "pcm_s16le", d / "all.wav")
    heard = sh("ffmpeg", "-hide_banner", "-i", d / "all.wav", "-af", f"loudnorm=I={LOUD}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-").stderr
    m = json.loads(re.findall(r"\{[^{}]*\}", heard)[-1])
    level = (f"loudnorm=I={LOUD}:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
             f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true,aresample=48000")
    out = o.dir / f"{name}.mp4"
    ffmpeg("-f", "concat", "-safe", 0, "-i", d / "video.txt", "-i", d / "all.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", level, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out)
    keep = {p.name for p in made}
    for p in d.glob("*.mp4"):
        if p.name not in keep:
            p.unlink()
    want, got = sum(seconds(p) for p in made), seconds(out)
    if abs(want - got) > 0.5:
        raise Broken(f"{name} should be {want:.1f} seconds and is {got:.1f}")
    sheet(out, o.dir / f"{name}.jpg")
    return out


def sheet(video, out):
    """Twenty evenly spaced stills on one picture, for checking."""
    every = max(seconds(video) / 20, 0.5)
    ffmpeg("-i", video, "-vf", f"fps=1/{every:.3f},scale=480:480:force_original_aspect_ratio=decrease,tile=4x5", "-frames:v", 1, "-q:v", 4, out)


def stamp(s):
    s = int(s)
    return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"


def chapters(cut, pieces):
    """YouTube chapters, one a beat; none unless there are three of ten seconds or more, as YouTube asks."""
    out, at, last = [], 0.0, None
    for s in cut["scenes"]:
        if s.get("beat") and s["beat"] != last:
            out.append((at, s["beat"]))
            last = s["beat"]
        at += starts(s["say"], pieces)[1]
    ends = [t for t, _ in out[1:]] + [at]
    if len(out) < 3 or out[0][0] or any(b - a < 10 for (a, _), b in zip(out, ends)):
        return ""
    return "\n".join(f"{stamp(t)} {name}" for t, name in out)


def final(o):
    made, pieces = load_cut(o), load_pieces(o)
    movie(o, "video", made["scenes"], False)
    for s in made["shorts"]:
        movie(o, s["name"], s["scenes"], True)
    o.save("video.srt", srt(captions(spoken(made), pieces, most=8)))
    t = made["thumbnail"]
    props, _ = scene_props(o, made["scenes"][t["scene"] - 1], 0, False)
    (o.dir / "thumb.json").write_text(json.dumps({**props, "thumb": t["words"]}))
    remotion(o, "still", "index.tsx", "Scene", o.dir / "thumbnail.jpg", f"--props={o.dir / 'thumb.json'}", f"--public-dir={o.dir / 'media'}", "--image-format=jpeg", "--frame=0", "--gl=angle")
    marks = chapters(made, pieces)
    o.save("description.txt", made["description"] + (f"\n\n{marks}" if marks else ""))
    shutil.rmtree(o.dir / "tmp", ignore_errors=True)
    return {**DONE, "note": f"{stamp(seconds(o.dir / 'video.mp4'))}: work/{o.key}/video.mp4"}


def polish(o):
    """A look at the stills for what a machine check can't see."""
    made = load_cut(o)
    sheets = ["video.jpg", "thumbnail.jpg", *(f"{s['name']}.jpg" for s in made["shorts"])]
    said = o.agent(o.prompt("video-polish", sheets="\n".join(f"- {s}" for s in sheets), art=", ".join(wanted_art(made)) or "none"), ["Read"])
    o.save("polish.md", said)
    wrong = step.wrong_in(said)
    ev = [e["name"] for e in o.t.get("evidence", [])]
    again = "polish" in ev[max((i for i, n in enumerate(ev) if n == "look"), default=-1) + 1:]
    if wrong and again:  # redrawn once already; John can judge the rest
        return {**DONE, "note": "still: " + "; ".join(wrong)}
    return failed("\n".join(wrong)) if wrong else {**DONE, "note": f"what it noticed is in work/{o.key}/polish.md"}


# ---- posting

def postiz(*args):
    out = sh("postiz", *args, timeout=1800).stdout
    start = min((i for i in (out.find("{"), out.find("[")) if i >= 0), default=-1)
    if start < 0:
        raise Broken(f"Postiz gave no answer to {args[0]}: {out[-300:]}")
    return json.loads(out[start:])


def slots(now, taken, shorts):
    """When to post: the video at the first free 11 AM Eastern weekday from tomorrow, a Short at noon on each day after."""
    day, out = now.date(), []
    while len(out) < 1 + shorts:
        day += datetime.timedelta(days=1)
        if not out and (day.weekday() > 4 or day in taken):
            continue
        out.append(datetime.datetime.combine(day, datetime.time(16 if not out else 17)))
    return [t.strftime("%Y-%m-%dT%H:%M:%SZ") for t in out]


def posts(cut, when, ids):
    """Every post this video makes: [what, where, time, text, file, settings]."""
    tags = [{"value": t, "label": t} for t in cut.get("tags") or []]
    out = [["video", "youtube", when[0], "{description}", "video.mp4", {"title": cut["titles"][0], "type": "public", "selfDeclaredMadeForKids": "no", "tags": tags}]]
    for s, t in zip(cut["shorts"], when[1:]):
        text = s.get("description") or s["title"]
        out.append([s["name"], "youtube", t, text, f"{s['name']}.mp4", {"title": s["title"], "type": "public", "selfDeclaredMadeForKids": "no", "tags": tags}])
        out.append([s["name"], "instagram-standalone", t, text, f"{s['name']}.mp4", {"post_type": "post"}])
        out.append([s["name"], "facebook", t, text, f"{s['name']}.mp4", {"post_type": "post", "title": s["title"]}])
    if cut.get("tweet"):
        out.append(["tweet", "x", when[0], cut["tweet"], None, {"who_can_reply_post": "everyone", "post_type": "post"}])
    return [p for p in out if p[1] in ids]


def channels():
    return {c["identifier"]: c["id"] for c in postiz("integrations:list") if not c.get("disabled")}


def dates(o):
    """Proposes when everything posts, for John to see before saying yes."""
    ids = channels()
    if "youtube" not in ids:
        raise Broken("YouTube isn't connected in Postiz")
    now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
    listed = postiz("posts:list", "--startDate", now.strftime("%Y-%m-%dT00:00:00Z"), "--endDate", (now + datetime.timedelta(days=60)).strftime("%Y-%m-%dT00:00:00Z"))["posts"]
    taken = {datetime.date.fromisoformat(p["publishDate"][:10]) for p in listed if p["integration"]["providerIdentifier"] == "youtube"}
    made = load_cut(o)
    todo = posts(made, slots(now, taken, len(made["shorts"])), ids)
    o.save("posts.json", json.dumps(todo, indent=1))
    return {**DONE, "note": "; ".join(f"{w} on {c} {t[:10]}" for w, c, t, *_ in todo)}


def schedule(o):
    todo, done = json.loads(o.read("posts.json")), json.loads(o.read("posted.json", "{}"))
    ids = channels()
    soon = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    if any(t <= soon and f"{w} {c}" not in done for w, c, t, *_ in todo):
        raise Broken("a posting time John agreed to has passed: run ./desk dates to set new ones")
    up = json.loads(o.read("uploads.json", "{}"))

    def upload(name):
        stat = (o.dir / name).stat()
        k = f"{name} {stat.st_size} {int(stat.st_mtime)}"
        if k not in up:
            got = postiz("upload", o.dir / name)
            up[k] = {"id": got["id"], "path": got["path"]}
            o.save("uploads.json", json.dumps(up, indent=1))
        return up[k]

    for what, where, when, text, file, settings in todo:
        k = f"{what} {where}"
        if k in done:
            continue
        if done.get("trying") == k:  # it may have gone through; posting it twice would be worse than asking
            raise Broken(f"posting {k} broke off last time: check in Postiz whether it's there, then run ./desk posted {o.key} \"{k}\" yes or no")
        args = ["posts:create", "-c", text.replace("{description}", o.read("description.txt")), "-s", when, "-i", ids[where]]
        if file:
            args += ["-m", upload(file)["path"]]
        if what == "video":
            settings = {**settings, "thumbnail": upload("thumbnail.jpg")}
        o.save("posted.json", json.dumps({**done, "trying": k}, indent=1))
        got = postiz(*args, "--settings", json.dumps(settings))
        done[k] = got[0] if isinstance(got, list) else got
        o.save("posted.json", json.dumps(done, indent=1))
    return {**DONE, "note": f"{len(done)} posts scheduled"}


def youtube():
    """The YouTube Studio connection's own client and sign-in."""
    home = GITHUB / "youtube-studio-mcp"
    sys.path.insert(0, str(home / "scripts"))
    os.environ.setdefault("YOUTUBE_CLIENT_SECRETS", str(home / "secrets/client_secret.json"))
    os.environ.setdefault("YOUTUBE_TOKEN_FILE", str(home / "secrets/token.json"))
    import server
    return server, server.YouTubeClient(server.AuthConfig())


def on_youtube(yt, title):
    for v in yt.list_videos(50).get("items", []):
        if v["snippet"]["title"].strip() == title.strip():
            vid = v.get("contentDetails", {}).get("videoId") or v["snippet"].get("resourceId", {}).get("videoId") or v["id"]
            return vid if isinstance(vid, str) else vid.get("videoId")
    raise Broken(f"{title!r} isn't on YouTube yet")


def finish(o):
    """What Postiz can't do, once the video is out: its category and its captions."""
    server, yt = youtube()
    made = load_cut(o)
    vid = on_youtube(yt, made["titles"][0])
    api = server.YOUTUBE_API_BASE
    for title in [p[5]["title"] for p in json.loads(o.read("posts.json")) if p[1] == "youtube"]:
        one = on_youtube(yt, title)
        was = yt._request(api, "/videos", query={"part": "snippet", "id": one})["items"][0]["snippet"]
        if was["categoryId"] != "28":
            snippet = {k: was[k] for k in ("title", "description", "tags", "defaultLanguage", "defaultAudioLanguage") if k in was} | {"categoryId": "28"}
            yt._request(api, "/videos", method="PUT", query={"part": "snippet"}, body={"id": one, "snippet": snippet})
    have = yt._request(api, "/captions", query={"part": "snippet", "videoId": vid}).get("items", [])
    if not any(c["snippet"].get("trackKind") != "asr" for c in have):
        line = "factory-captions"
        head = json.dumps({"snippet": {"videoId": vid, "language": "en", "name": "English", "isDraft": False}})
        body = (f"--{line}\r\nContent-Type: application/json\r\n\r\n{head}\r\n--{line}\r\nContent-Type: application/octet-stream\r\n\r\n").encode() + (o.dir / "video.srt").read_bytes() + f"\r\n--{line}--".encode()
        yt._request("https://www.googleapis.com/upload/youtube/v3", "/captions", method="POST", query={"part": "snippet", "uploadType": "multipart"},
                    headers={"Content-Type": f"multipart/related; boundary={line}"}, raw_data=body)
    return {**DONE, "note": f"https://youtu.be/{vid}"}


step.STEPS.update({"video-research": video_research, "plan": plan, "takes": takes, "keep": keep, "cut": cut, "claims": claims, "rough": rough, "art": art,
                   "final": final, "polish": polish, "dates": dates, "schedule": schedule, "finish": finish})
step.JOHN |= {"agree", "film", "look", "aired"}
