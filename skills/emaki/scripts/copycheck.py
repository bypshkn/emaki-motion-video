"""Copy check: AI tells in the lines we write (motion.md 6c).

Scans only our own copy:
  storyboard.md  the "Hook line" section (each candidate on its own: the chosen line and the
                 runners-up are alternatives, not consecutive screens, so they are never read as
                 a stack), the beat list's copy column (header "on-screen copy", "copy" or
                 "text"; only cells marked [DEMO COPY]), a section whose heading contains
                 "voice-over" and one whose heading contains "end card" (one phrase per line or
                 bullet)
  brief.yaml     `voice_script` (or data/vo_script.md) minus phrases taken verbatim from `texts`
Template placeholders (`<the line>`, "the line", "...") are skipped. The user's and the client's
texts are never checked here: they are not ours to rewrite.

Three kinds of tells (WARN: rewrite the line or write why it stays):
  reframe   "not X, but Y": це не про X / не про X — про Y / не просто X, а Y / it's not about X /
            this isn't about X / not just X but Y
  empty     promise words with no fact behind them: revolutionary, seamless, next level,
            революційний, новий рівень ...
  stack     a stack of short parallel fragments: "No limits. No excuses. Just results.",
            "Без меж. Без компромісів. Без зусиль." One sentence split over kinetic beats is fine.
            A line splits into fragments only at . ! ? … followed by a space or the end, or at a
            line break: decimals, versions, money and URLs ("2.5.1", "$1.5M", "example.com")
            stay whole.

Used by `mv.py copy <dir>` at stage 1 (before any video.py) and by qa.py (check `copy`) on the
built film. It imports only the standard library and PyYAML (to read brief.yaml): no engine,
skia or numpy, so it runs at stage 1 without the render environment.
"""
import os
import re

_F = re.IGNORECASE | re.UNICODE
_AP = "['’]"          # straight and typographic apostrophe

REFRAME = [
    # Ukrainian
    re.compile(r"\bце не (?:про|лише|тільки|просто)\b", _F),
    # «не про X, а про Y», «не про X — про Y», «не про X, це про Y»
    re.compile(r"\bне про\b[^.!?]{1,60}?(?:,|\s[—–-])\s*(?:(?:а|це)\s+)?про\b", _F),
    re.compile(r"\bне просто\b[^.!?]{1,60}?[,—–-]\s*(?:а|це)\b", _F),
    re.compile(r"\bне (?:лише|тільки)\b[^.!?]{1,60}?[,—–-]\s*(?:а|це)\b", _F),
    re.compile(r"\b(?:це )?більше,?\s+ніж\s+просто\b", _F),
    # English
    re.compile(rf"\b(?:it{_AP}?s|this is|that{_AP}?s) not (?:about|just|only|merely)\b", _F),
    re.compile(rf"\b(?:it|this|that)\s+(?:is\s+not|isn{_AP}t|was\s+not|wasn{_AP}t)\s+(?:about|just|only|merely)\b", _F),
    re.compile(rf"\b(?:isn{_AP}?t|is not) (?:about|just|only)\b[^.!?]{{0,60}}?\b(?:it{_AP}?s|but)\b", _F),
    re.compile(r"\bnot (?:just|only|merely)\b[^.!?]{1,60}?[,—–-]?\s*but\b", _F),
    re.compile(rf"\bnot about\b[^.!?]{{1,60}}?\b(?:it{_AP}?s|but)\b", _F),
    re.compile(rf"\b(?:more than just|it{_AP}?s more than)\b", _F),
]

EMPTY = re.compile(
    r"\b(?:revolutionary|revolutioni[sz]e\w*|seamless(?:ly)?|next[- ]level|unlock(?:s|ing)?|"
    r"elevate[sd]?|elevating|game[- ]chang\w*|cutting[- ]edge|world[- ]class|effortless(?:ly)?|"
    r"supercharg\w*|redefin\w*|reimagin\w*|unleash\w*|"
    r"революційн\w*|інноваційн\w*|безшовн\w*|неймовірн\w*|"
    r"(?:на )?нов(?:ий|ого|ому) рів(?:ень|ня|ні))\b", _F)

# sentence ends only: . ! ? … followed by a space, a closing quote/bracket or the end, or a line
# break. "2.5.1", "$1.5M", "1.28M", "example.com" are not split.
_FRAG_SPLIT = re.compile(r"[.!?…]+(?=[\s\"'»”’)\]]|$)|\n")

# beat-list headers whose column holds the on-screen copy
COPY_HEADERS = ("on-screen copy", "copy", "text", "on-screen text")

# sources in report order; the hook candidates are alternatives: no stack check across them
SOURCES = ("storyboard hook", "storyboard copy column", "storyboard voice-over", "storyboard end card",
           "voice_script")
_NO_STACK = {"storyboard hook"}


def _clean(s):
    s = re.sub(r"\[DEMO COPY\]", "", str(s), flags=re.I)
    s = re.sub(r"[*_`]", "", s)                       # markdown emphasis and *word* accent markup
    return " ".join(s.split()).strip(" -|")


def is_placeholder(s):
    """Template text, not a line: `<the line>`, "<hook> / <runner-up>", "the line", "...", "TBD"."""
    t = _clean(s).lower().strip()
    if not t:
        return True
    rest = re.sub(r"<[^<>]*>", "", t)
    if not re.search(r"\w", rest):
        return True
    return t.strip(" .…:;") in ("the line", "tbd", "todo", "")


def _first(s):
    w = re.findall(r"\w+", s.lower())
    return w[0] if w else ""


def fragments(text):
    return [f.strip(" \"'«»“”’()") for f in _FRAG_SPLIT.split(text) if f.strip(" \"'«»“”’()")]


def tells(text):
    """Tells inside one line or phrase: list of (kind, matched text)."""
    t = _clean(text)
    out = []
    for rx in REFRAME:
        m = rx.search(t)
        if m:
            out.append(("reframe", m.group(0)))
            break
    for m in EMPTY.finditer(t):
        out.append(("empty", m.group(0)))
    frags = fragments(t)
    if len(frags) >= 3 and all(len(f.split()) <= 3 for f in frags):
        out.append(("stack", " / ".join(frags[:4])))
    return out


def stacks(lines):
    """Stacks across consecutive lines (each on its own screen or phrase): three or more in a
    row, each up to 3 words, starting with the same word. Returns (index of the first, text).
    Only for lines that follow each other in the film, never for alternatives."""
    out = []
    ls = [_clean(x) for x in lines]
    i = 0
    while i + 2 < len(ls):
        run = [ls[i]]
        j = i + 1
        while j < len(ls) and len(ls[j].split()) <= 3 and _first(ls[j]) and _first(ls[j]) == _first(ls[i]):
            run.append(ls[j])
            j += 1
        if len(run) >= 3 and len(ls[i].split()) <= 3:
            out.append((i, " / ".join(run)))
            i = j
        else:
            i += 1
    return out


def _norm(s):
    return " ".join(re.sub(r"[«»\"“”]", "", str(s)).replace("—", "-").split()).lower()


def voice_lines(root, brief):
    """Our voice-over phrases: brief.yaml voice_script (or data/vo_script.md) minus brief texts."""
    raw = brief.get("voice_script") or []
    md = os.path.join(root, "data", "vo_script.md")
    if not raw and os.path.exists(md):
        with open(md, encoding="utf-8") as f:
            raw = [ln.strip()[2:].split(" | ")[0] for ln in f if ln.strip().startswith("- ")]
    texts = [_norm(t) for t in (brief.get("texts") or [])]
    out = []
    for ph in raw:
        text = ph if isinstance(ph, str) else str((ph or {}).get("text") or "")
        if not text.strip() or is_placeholder(text):
            continue
        if not any(_norm(text) in t for t in texts if t):
            out.append(text.strip())
    return out


def _section(heading):
    h = heading.lower()
    if "hook" in h:
        return "hook"
    if re.search(r"voice[- ]?over", h):
        return "voice-over"
    if re.search(r"end[- ]?card", h):
        return "end card"
    return None


def _is_copy_header(cell):
    c = re.sub(r"[*_`]", "", cell).strip().lower()
    return c in COPY_HEADERS or "on-screen copy" in c


def storyboard_sections(path):
    """Our on-screen lines in storyboard.md by section: {"hook", "copy", "voice-over",
    "end card"} -> [line]. Hook: every bullet of the "Hook line" section ("chosen:",
    "runner-up:" and "(mechanic: ...)" stripped). Copy: cells of the beat list's copy column
    (header "on-screen copy", "copy" or "text") marked [DEMO COPY]. Voice-over / end card: in a
    section whose heading contains "voice-over" / "end card", every bullet, or every plain line
    when the section has no bullets (a prose line next to bullets is an instruction); a " | "
    column after the phrase is dropped; lines in parentheses, HTML comments and placeholders are
    not lines."""
    out = {"hook": [], "copy": [], "voice-over": [], "end card": []}
    if not os.path.exists(path):
        return out
    sec, col, in_comment = None, None, False
    entries = []                    # (is_bullet, text) of the current voice-over / end-card section

    def flush():
        # a section with bullets: the bullets are the lines (a prose line is an instruction);
        # without bullets every plain line is a phrase. Placeholder bullets count as bullets.
        if sec in ("voice-over", "end card"):
            bul = any(b for b, _ in entries)
            for b, txt in entries:
                if (b or not bul) and not is_placeholder(txt):
                    out[sec].append(_clean(txt))
        entries.clear()

    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.rstrip("\n")
            s = line.strip()
            if in_comment:
                if "-->" in s:
                    in_comment = False
                continue
            if s.startswith("<!--"):
                in_comment = "-->" not in s
                continue
            if s.startswith("#"):
                if len(s) - len(s.lstrip("#")) <= 2:          # "# " / "## " start a section
                    flush()
                    sec = _section(s.lstrip("#"))
                    col = None
                continue
            if s.startswith("|"):
                cells = [c.strip() for c in s.strip("|").split("|")]
                hdr = next((i for i, c in enumerate(cells) if _is_copy_header(c)), None)
                if hdr is not None:
                    col = hdr
                    continue
                if col is not None and col < len(cells) and "[demo copy]" in cells[col].lower():
                    txt = _clean(cells[col])
                    if not is_placeholder(txt):
                        out["copy"].append(txt)
                continue
            if col is not None and s == "":
                col = None
            if sec == "hook":
                if re.match(r"\s*[-*+]\s+", line):
                    txt = re.sub(r"^\s*[-*+]\s+", "", line)
                    txt = re.sub(r"(?i)^(?:chosen|runner[- ]up(?: \d)?|candidate(?: \d+)?)\s*:\s*", "", txt)
                    txt = re.sub(r"(?i)\s*\(mechanic[^)]*\)\s*$", "", txt)   # "(mechanic: number -> result)"
                    if not is_placeholder(txt):
                        out["hook"].append(_clean(txt))
            elif sec in ("voice-over", "end card") and s:
                bullet = bool(re.match(r"(?:>\s*)?(?:[-*+]|\d+[.)])\s+", s))
                txt = re.sub(r"^(?:>\s*)?(?:[-*+]|\d+[.)])\s+", "", s)
                txt = re.sub(r"^>\s*", "", txt).split(" | ")[0]
                if re.fullmatch(r"\(.*\)", txt.strip()):
                    continue                                   # an instruction in parentheses
                entries.append((bullet, txt))
    flush()
    return out


def storyboard_lines(path):
    """All our storyboard lines in one list (hook candidates, copy column, voice-over, end card)."""
    d = storyboard_sections(path)
    return d["hook"] + d["copy"] + d["voice-over"] + d["end card"]


def project_lines(root, brief=None):
    """{source: [lines]} in SOURCES order (see the module docstring)."""
    import yaml
    if brief is None:
        p = os.path.join(root, "brief.yaml")
        brief = (yaml.safe_load(open(p, encoding="utf-8")) or {}) if os.path.exists(p) else {}
    sb = storyboard_sections(os.path.join(root, "storyboard.md"))
    return {"storyboard hook": sb["hook"], "storyboard copy column": sb["copy"],
            "storyboard voice-over": sb["voice-over"], "storyboard end card": sb["end card"],
            "voice_script": voice_lines(root, brief)}


def scan_project(root, brief=None):
    """Stage 1 check before any video.py. Returns (found, counts): found is a list of
    {where, kind, text, match}; counts is {source: number of lines checked}."""
    src = project_lines(root, brief)
    found = []
    for where, lines in src.items():
        for ln in lines:
            for kind, m in tells(ln):
                found.append({"where": where, "kind": kind, "text": ln, "match": m})
        if where not in _NO_STACK:
            for i, run in stacks(lines):
                found.append({"where": where, "kind": "stack", "text": run, "match": run})
    return found, {k: len(v) for k, v in src.items()}


def check_project(root, brief=None):
    """Stage 1 check: the list of {where, kind, text, match} (scan_project without the counts)."""
    return scan_project(root, brief)[0]


HINT = {
    "reframe": "say what it is directly, with a fact (motion.md 6c)",
    "empty": "replace the promise word with a number, a name or something the frame shows",
    "stack": "one real sentence instead of parallel fragments (splitting one sentence over beats is fine)",
}
