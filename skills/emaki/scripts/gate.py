"""The gate package, assembled from the project files: `mv.py gate <dir> 1|2` -> gate1.md / gate2.md.

Gate 1 is the draft (style frames + rough animatic, QA, first-time viewer; no critic). Gate 2 is
the clean pass (critic once, first-time viewer, one repair). The user decides on the pictures and
the animatic; the package only points at them and lists what the checks found.

Why code and not prose (2026-11-25): the agent wrote 1 600 and 2 270 words of gate messages for a
14 s reel. The facts were already in the files; the user needs them in under a minute. The agent
adds its own lines in out/gate<N>_notes.md: at most five.
"""
import glob
import json
import os
import re

NOTES_MAX_LINES = 5
NOTE_MAX_WORDS = 25
PROSE_MAX_WORDS = 250          # without the beat table and the file list


def _read(p):
    try:
        return open(p, encoding="utf-8").read()
    except Exception:
        return ""


def _yaml(p):
    try:
        import yaml
        return yaml.safe_load(open(p, encoding="utf-8")) or {}
    except Exception:
        return {}


def section(md, name):
    """Body of the first `## ` heading that contains `name` (case-insensitive), up to the next `## `."""
    m = re.search(r"^##\s+[^\n]*" + re.escape(name) + r"[^\n]*\n(.*?)(?=^##\s|\Z)", md, re.I | re.S | re.M)
    return m.group(1).strip() if m else ""


def _clip(s, words):
    w = s.split()
    return " ".join(w[:words]) + (" ..." if len(w) > words else "")


def bullets(text, n, words=30):
    out = [ln.strip() for ln in text.splitlines() if re.match(r"\s*(-|\*|\d+\.)\s+\S", ln)]
    return [_clip(x, words) for x in out[:n]]


def first_para(text, words=60):
    para = re.split(r"\n\s*\n", text.strip())[0] if text.strip() else ""
    return _clip(" ".join(para.split()), words)


def beat_rows(md, max_rows=14):
    """t | what the viewer gets | on-screen copy, from the storyboard's beat list."""
    body = section(md, "Beat list")
    rows = [ln for ln in body.splitlines() if ln.strip().startswith("|")]
    if len(rows) < 3:
        return []
    head = [c.strip().lower() for c in rows[0].strip().strip("|").split("|")]

    def col(*keys):
        for i, h in enumerate(head):
            if any(k in h for k in keys):
                return i
        return None
    it, iv, ic = col("t"), col("viewer", "get"), col("copy", "text")
    it = 0 if it is None else it
    out = []
    for ln in rows[2:]:
        c = [x.strip() for x in ln.strip().strip("|").split("|")]
        if not any(c):
            continue
        g = lambda i: (_clip(c[i], 12) if i is not None and i < len(c) else "")
        if not (g(iv) or g(ic)):
            continue                     # a row with only a time: a camera or sound beat, not for the user
        out.append((g(it), g(iv), g(ic)))
    return out[:max_rows]


def qa_block(dirp, final=False):
    p = os.path.join(dirp, "out", "qa_final.json" if final else "qa_preview.json")
    if not os.path.exists(p):
        return ["QA: no report yet (run `mv.py preview`)"], []
    d = json.load(open(p))
    items = d.get("items", [])
    fails = [i for i in items if i["level"] == "FAIL" and i["check"] != "rights"]
    warns = [i for i in items if i["level"] == "WARN" and i["check"] != "rights"]
    allowed = len([i for i in items if i["level"] == "INFO" and i["check"] == "allowed"])

    def fmt(i):
        t = f" @{i['t']:.2f}s" if i.get("t") is not None else ""
        return f"[{i['level']}] {i['check']}{t}: {_clip(i['msg'], 22)}"
    groups = {}
    for i in fails + warns:                 # one entry per check: the user reads kinds, not rows
        groups.setdefault((i["level"], i["check"]), []).append(i)
    kinds = []
    for (lvl, chk), its in groups.items():
        ts = [x["t"] for x in its if x.get("t") is not None]
        when = (f" {min(ts):.1f}-{max(ts):.1f} s" if len(set(ts)) > 1 else f" {ts[0]:.1f} s") if ts else ""
        kinds.append(f"{'FAIL ' if lvl == 'FAIL' else ''}{chk}{f' x{len(its)}' if len(its) > 1 else ''}{when}")
    md = os.path.basename(p).replace(".json", ".md")
    lines = [f"QA: {len(fails)} FAIL, {len(warns)} WARN" +
             (f" ({'; '.join(kinds)}); details in out/{md}" if kinds else "")]
    rights = [i for i in items if i["check"] == "rights" and i["level"] in ("FAIL", "WARN")]
    rsum = [i for i in items if i["check"] == "rights" and i["level"] == "INFO" and "cleared" in i["msg"]]
    rl = [("Rights: " + _clip(rsum[0]["msg"], 14)) if rsum else "Rights: no external files recorded"]
    rl += ["  " + fmt(i) for i in rights if i["level"] == "FAIL" or "blocked" in i["msg"]][:3]
    return lines, rl


VIEWER_LABELS = (r"what the film is about|who it is from|what it asks the viewer to do|"
                 r"the moment i got lost( \(time and why\))?|where it got lost")


def viewer_block(dirp):
    txt = _read(os.path.join(dirp, "out", "first_viewer.md"))
    if not txt:
        return ["First-time viewer: not run yet (critic.md)"]
    lines = [ln.strip() for ln in txt.splitlines() if re.match(r"\s*\d+\.\s", ln)]
    if not lines:
        lines = [ln.strip() for ln in txt.splitlines() if ln.strip() and not ln.startswith("#")]
    lines = [re.sub(r"^\d+\.\s*(" + VIEWER_LABELS + r")\s*[:—-]?\s*", "", x, flags=re.I) for x in lines[:4]]
    labels = ["about", "from", "asks", "got lost"]
    return ["First-time viewer (no brief):"] + [f"  {labels[k]}: {_clip(x, 25)}" for k, x in enumerate(lines)]


def copy_block(dirp):
    try:
        import copycheck as CC
        found, counts = CC.scan_project(dirp)
    except Exception as e:
        return [f"Our copy: not checked ({e})"]
    total = sum(counts.values())
    if total == 0:
        return ["Our copy: nothing to check (all copy is from the brief, or the storyboard has no copy yet)"]
    out = [f"Our copy (`mv.py copy`): {total} lines read, {len(found)} to rewrite or justify" +
           ("".join(f"; {f['kind']}: '{_clip(f['text'], 8)}'" for f in found[:2]))]
    return out


def _blockers(txt):
    """[(head, fix)] from critic.md: '1. <time>: <what is wrong>' then an indented 'Fix: ...' line;
    the 'Code:' line is for the repair and stays out of the package."""
    out = []
    for blk in re.split(r"\n(?=\s*\d+\.\s)", section(txt, "Blockers")):
        lines = [ln.strip() for ln in blk.strip().splitlines() if ln.strip()]
        if not lines or not re.match(r"\d+\.\s", lines[0]):
            continue
        head = lines[0]
        fix = next((re.sub(r"^fix\s*:\s*", "", ln, flags=re.I) for ln in lines[1:]
                    if re.match(r"fix\s*:", ln, re.I)), "")
        out.append((_clip(head, 60), _clip(fix, 45)))
    return out[:3]


def recheck(dirp):
    """{blocker number: (closed?, why)} from out/critic_recheck.md ('1. closed: ...' / '2. open: ...')."""
    res = {}
    for ln in _read(os.path.join(dirp, "out", "critic_recheck.md")).splitlines():
        m = re.match(r"\s*(\d+)\.\s*(closed|open)\s*[:—-]?\s*(.*)", ln, re.I)
        if m:
            res[int(m.group(1))] = (m.group(2).lower() == "closed", m.group(3).strip())
    return res


def critic_block(dirp, fname="critic.md", title="Critic"):
    txt = _read(os.path.join(dirp, "out", fname))
    if not txt:
        return [f"{title}: not run yet ({fname})"]
    bl = _blockers(txt)
    rc = recheck(dirp) if fname == "critic.md" else {}
    out = [f"{title}: {len(bl)} blocker(s)" if bl else f"{title}: no blockers"]
    for k, (head, fix) in enumerate(bl, 1):
        st = ""
        if k in rc:
            st = " — after the repair: " + ("closed" if rc[k][0] else "NOT closed") + (f" ({_clip(rc[k][1], 15)})" if rc[k][1] else "")
        out.append(head + st)
        if fix:
            out.append("   Fix: " + fix)
    post = section(txt, "post it") or section(txt, "Would a motion designer")
    if post:
        out.append("Would a motion designer post it? " + _clip(" ".join(post.split()), 30))
    return out


def notes_block(dirp, n):
    p = os.path.join(dirp, "out", f"gate{n}_notes.md")
    lines = [ln.rstrip() for ln in _read(p).splitlines() if ln.strip() and not ln.startswith("#")]
    warn = None
    long_ = [ln for ln in lines if len(ln.split()) > NOTE_MAX_WORDS]
    if len(lines) > NOTES_MAX_LINES or long_:
        warn = (f"[WARN] out/gate{n}_notes.md: {len(lines)} lines, {len(long_)} over {NOTE_MAX_WORDS} words; the "
                f"package keeps {NOTES_MAX_LINES} lines of up to {NOTE_MAX_WORDS} words, in the user's language. "
                "Details stay in the files")
    return [_clip(ln, NOTE_MAX_WORDS) for ln in lines[:NOTES_MAX_LINES]], warn


def _estimate(dirp):
    """Seconds of final rendering from the last measured estimate (preview or `mv.py estimate`)."""
    try:
        log = json.load(open(os.path.join(dirp, "out", "render_log.json")))
        rows = [r for r in log if r.get("kind") in ("preview", "estimate") and r.get("estimate_final")]
        e = rows[-1]["estimate_final"]
        return e.get("estimate_s") or e.get("rough_s")
    except Exception:
        return None


def _rel(dirp, pats):
    out = []
    for pat in pats:
        out += sorted(glob.glob(os.path.join(dirp, pat)))
    return [os.path.relpath(p, dirp) for p in out]


def build(dirp, n):
    import runlog
    brief = _yaml(os.path.join(dirp, "brief.yaml"))
    sb = _read(os.path.join(dirp, "storyboard.md"))
    topic = brief.get("topic") or os.path.basename(dirp)
    head = f"{brief.get('duration', '?')} s, {brief.get('aspect', '?')}, {brief.get('type', 'motion')}"
    L, prose = [], []                       # prose: lines that count towards the word limit

    def add(lines, count=True):
        L.extend(lines)
        if count:
            prose.extend(lines)
    qa, rights = qa_block(dirp)
    notes, nwarn = notes_block(dirp, n)
    if n == 1:
        add([f"# Gate 1, draft: {topic} ({head})", ""], False)
        look = _rel(dirp, ["out/styleframes.png", "out/preview.mp4", "out/preview_contact*.png"])
        add(["Watch: " + ", ".join(f"`{x}`" for x in look), ""], False)
        one = first_para(section(sb, "one sentence"), 30)
        if one:
            add([one, ""])
        mc = bullets(section(sb, "Motion concept"), 6, 14)
        if mc:
            add(["## Motion concept"] + mc + [""])
        rows = beat_rows(sb)
        if rows:
            add(["## Beats", "| t | what the viewer gets | copy |", "|---|---|---|"] +
                [f"| {a} | {b} | {c} |" for a, b, c in rows] + [""], False)
        hs = section(sb, "Hook line")
        picked = [ln for ln in hs.splitlines() if re.match(r"\s*-\s*(chosen|runner)", ln, re.I)]
        hook = bullets("\n".join(picked) if picked else hs, 3, 12)
        if hook:
            add(["## Hook (our copy)"] + hook + [""])
        if notes:
            add(["## Notes"] + notes + [""])
        add(["## Draft critic"] + critic_block(dirp, "critic_draft.md", "Draft critic") + [""])
        add(["## Checks"] + qa + viewer_block(dirp) + copy_block(dirp) + rights)
        add([runlog.one_line(dirp), "",
             "Reply \"ok\" or with edits. This gate decides the concept and the look; the full critic runs once, on the clean pass."], False)
    else:
        add([f"# Gate 2, clean pass: {topic} ({head})", ""], False)
        look = _rel(dirp, ["out/preview.mp4", "out/sound/*.mp3", "out/timeline.png"])
        est = _estimate(dirp)
        add(["Watch and listen: " + ", ".join(f"`{x}`" for x in look) +
             (f". The final renders in about {max(1, round(est / 60))} min." if est else ""), ""], False)
        add(["## Critic"] + critic_block(dirp) + [""])
        if notes:
            add(["## What changed since the draft"] + notes + [""])
        add(["## Checks"] + qa + viewer_block(dirp) + rights)
        snd = (_yaml(os.path.join(dirp, "design.yaml")).get("sound") or {})
        ear = ("The sound is your track: check the mix by ear." if snd.get("track") else
               "The sound is generated: a placeholder that must be checked by ear.")
        add([runlog.one_line(dirp), "", "Reply \"ok\" for the final, or with edits. " + ear],
            False)
    words = sum(len(x.split()) for x in prose if not x.startswith("|"))
    path = os.path.join(dirp, f"gate{n}.md")
    open(path, "w", encoding="utf-8").write("\n".join(L).rstrip() + "\n")
    warns = [w for w in [nwarn] if w]
    if words > PROSE_MAX_WORDS + 50:
        warns.append(f"[WARN] gate {n} package has {words} words of prose (target {PROSE_MAX_WORDS}): shorten your notes"
                     + (" and the storyboard's one-sentence and motion-concept sections" if n == 1 else "")
                     + ", not the package")
    sw, lim = storyboard_words(dirp, brief)
    if sw > lim:
        warns.append(f"[WARN] storyboard.md has {sw} words (limit {lim} for this length): the beat list carries the "
                     "detail; drop candidate tables, reduction logs and history")
    return path, words, warns


def storyboard_words(dirp, brief):
    """(words, limit): 700 up to 20 s, 1 200 up to 60 s, 1 800 longer (SKILL.md stage 1)."""
    try:
        dur = float(brief.get("duration") or 0)
    except Exception:
        dur = 0
    lim = 700 if dur <= 20 else 1200 if dur <= 60 else 1800
    return len(_read(os.path.join(dirp, "storyboard.md")).split()), lim
