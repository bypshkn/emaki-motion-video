"""Stopwatch for one film: where the time of a run goes.

Every mv.py command on a project appends one line to out/run_log.jsonl (start, end, exit code).
Stages that are not commands (writing the concept, the critic subagent, a repair pass) are marked
by the agent with `mv.py mark <dir> <stage>`; a stage runs from its mark to the next one.
`mv.py timing <dir>` prints minutes per stage, how much of each was commands (rendering, QA) and
how much was the model and its subagents, and checks the machine time against the budget for the
film's length. `wait` (a gate stop: the user's turn) is not machine time.

Measured on a 14 s launch reel: 87-97 min to gate 2, of which rendering 1-2 min and the
critic about 50 min. Nobody could split that from the files alone; this log is why.
"""
import json
import os
import time

STAGES = {
    "brief": "stage 0: brief, references",
    "concept": "stage 1: concept, design.yaml, storyboard, copy",
    "directions": "2-3 look directions, one frame each (open look only)",
    "styleframes": "style frames",
    "draft": "rough animatic: animation, previews, QA fixes",
    "viewer": "first-time viewer subagent",
    "wait": "gate stop: the user's turn (not machine time)",
    "clean": "clean pass after the draft is approved",
    "critic": "critic subagent (+ first-time viewer in parallel)",
    "fix": "one repair pass after the critic",
    "sound": "sound beds, voice",
    "final": "final render",
    "delivery": "licenses, email, handover",
    "other": "anything else",
}

IDLE_S = 25 * 60        # a gap this long inside a stage with no command and no mark: a pause

# Machine minutes from `init` to the final, without the user's turns.
BUDGETS = ((20, 60, "short (up to 20 s)"), (60, 90, "standard (20-60 s)"), (1e9, 120, "long (over 60 s)"))


def path(dirp):
    return os.path.join(dirp, "out", "run_log.jsonl")


def append(dirp, entry):
    """One line per event. Never raises: the stopwatch must not break a render."""
    try:
        os.makedirs(os.path.join(dirp, "out"), exist_ok=True)
        entry = dict(entry)
        entry.setdefault("at", time.time())
        with open(path(dirp), "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


def mark(dirp, stage, note=""):
    if stage not in STAGES:
        raise SystemExit(f"[mark] unknown stage '{stage}'. Stages: " + ", ".join(STAGES))
    append(dirp, {"kind": "mark", "stage": stage, "note": note})


def read(dirp):
    out = []
    p = path(dirp)
    if not os.path.exists(p):
        return out
    for line in open(p, encoding="utf-8"):
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return sorted(out, key=lambda e: e.get("start", e.get("at", 0)))


def _brief(dirp):
    try:
        import yaml
        return yaml.safe_load(open(os.path.join(dirp, "brief.yaml"), encoding="utf-8")) or {}
    except Exception:
        return {}


def budget(dirp):
    """(minutes, label) by the film's length; a demo with an interface counts as long."""
    b = _brief(dirp)
    try:
        dur = float(b.get("duration") or 0)
    except Exception:
        dur = 0
    if str(b.get("type") or "").lower() == "demo":
        return 120, f"demo ({dur:g} s): the long budget", dur
    for top, mins, label in BUDGETS:
        if dur <= top:
            return mins, label, dur
    return 120, "long", dur


def summary(dirp, now=None):
    """Rows per stage and totals. A stage lasts from its mark to the next mark; the last one runs
    to the last event (or to `now` while the run is live). Commands before the first mark count as
    'other'."""
    ev = read(dirp)
    if not ev:
        return None
    now = now or time.time()
    t_first = min(e.get("start", e.get("at")) for e in ev)
    t_last = max(e.get("end", e.get("at")) for e in ev)
    marks = [e for e in ev if e.get("kind") == "mark"]
    cmds = [e for e in ev if e.get("kind") == "cmd"]
    spans = []
    if not marks or marks[0]["at"] > t_first:
        spans.append(["other", t_first, marks[0]["at"] if marks else t_last, ""])
    for i, m in enumerate(marks):
        end = marks[i + 1]["at"] if i + 1 < len(marks) else t_last
        spans.append([m["stage"], m["at"], end, m.get("note", "")])
    merged = []
    for sp in spans:                        # re-running `mv.py gate` marks 'wait' again: one row
        if merged and merged[-1][0] == sp[0]:
            merged[-1][2] = sp[2]
        else:
            merged.append(list(sp))
    spans = merged
    # Time nobody was working is the user's, not the machine's (2026-11-26: a gate package rebuilt
    # five hours after the delivery counted 297 min of "delivery"). Two rules: the delivery stage
    # ends a minute after its last command; inside any stage a gap of IDLE_S without a command or
    # a mark is a pause (a subagent that runs longer than that is rare: the critic takes 4-8 min).
    points = sorted({p for x in cmds for p in (x["start"], x["end"])} | {m["at"] for m in marks})
    rows = []
    idle_total = 0.0
    for stage, a, b, note in spans:
        if stage == "delivery":
            ends = [x["end"] for x in cmds if a <= x["start"] < b]
            b_work = min(b, (max(ends) if ends else a) + 60)
        else:
            b_work = b
        idle = b - b_work
        if stage != "wait":
            inside = [a] + [p for p in points if a < p < b_work] + [b_work]
            idle += sum(g for g in (q - p for p, q in zip(inside, inside[1:])) if g > IDLE_S)
        c = sum(max(0.0, min(x["end"], b) - max(x["start"], a)) for x in cmds)
        if stage == "wait":
            idle = 0.0
        idle_total += idle
        rows.append({"stage": stage, "start": a, "min": (b - a - idle) / 60, "cmd_min": c / 60, "note": note,
                     "idle_min": idle / 60})
    machine = sum(r["min"] for r in rows if r["stage"] != "wait")
    waiting = sum(r["min"] for r in rows if r["stage"] == "wait") + idle_total / 60
    return {"rows": rows, "machine_min": machine, "wait_min": waiting, "idle_min": idle_total / 60,
            "first": t_first, "last": t_last}


def report(dirp):
    s = summary(dirp)
    if not s:
        return "[timing] no out/run_log.jsonl yet: it starts with the first mv.py command on the project"
    mins, label, dur = budget(dirp)
    lines = [f"[timing] {os.path.basename(os.path.abspath(dirp))}: {dur:g} s film, {label}, budget {mins} min "
             "of machine time to the final",
             "| stage | started | min | of it commands | what |", "|---|---|---|---|---|"]
    for r in s["rows"]:
        lines.append(f"| {r['stage']} | {time.strftime('%H:%M', time.localtime(r['start']))} | {r['min']:.0f} | "
                     f"{r['cmd_min']:.1f} | {r['note'] or STAGES.get(r['stage'], '')} |")
    lines.append(f"machine time {s['machine_min']:.0f} min of {mins}; the user's turns {s['wait_min']:.0f} min "
                 "(not counted)" + (f", of them {s['idle_min']:.0f} min of pauses found in the log (no command or mark "
                                    f"for over {IDLE_S // 60} min, or after the delivery)" if s["idle_min"] >= 1 else ""))
    by = {}
    for r in s["rows"]:
        if r["stage"] != "wait":
            by[r["stage"]] = by.get(r["stage"], 0) + r["min"]
    if s["machine_min"] > mins:
        worst = max(by, key=by.get)
        lines.append(f"[WARN] over budget by {s['machine_min'] - mins:.0f} min: the biggest stage is "
                     f"'{worst}' ({by[worst]:.0f} min). Say so in the gate message.")
    crit = by.get("critic", 0)
    if crit > 12:
        lines.append(f"[WARN] the critic took {crit:.0f} min (target <= 10 per film): one pass, at most three "
                     "blockers (critic.md)")
    return "\n".join(lines)


def one_line(dirp):
    """For gate packages: 'Machine time: 34 of 60 min'."""
    s = summary(dirp)
    if not s:
        return "Machine time: not measured (no out/run_log.jsonl)"
    mins, label, _ = budget(dirp)
    return f"Machine time: {s['machine_min']:.0f} of {mins} min"
