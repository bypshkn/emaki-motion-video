#!/usr/bin/env python3
"""QA on the demos: the kinds of findings must not change unnoticed.

Why (2026-11-26): QA replaced half of the critic, and nothing tested QA itself. A false FAIL
(the forbidden easing `back` matched every `Background` layer) cost a full extra cycle and was
found only by a full run. This test renders the preview of each demo in a temporary copy, reads
the levels and checks it reports (`FAIL flicker`, `WARN look` ...) and compares them with
tests/qa_snapshot.json. The demos SKILL.md points to may not FAIL; handoff_demo
(a fixture for the hand-off helpers) is only compared.

    python3 tests/qa_snapshot.py            # compare (about 1-2 min)
    python3 tests/qa_snapshot.py --update   # after a deliberate QA change: rewrite the snapshot
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.join(HERE, "..", "scripts", "mv.py")
DEMOS = ["space_demo", "ui_demo", "handoff_demo", "light_demo"]
EXAMPLES = {"space_demo", "ui_demo", "light_demo"}   # SKILL.md points to these: they must not FAIL
SNAP = os.path.join(HERE, "qa_snapshot.json")


def kinds(demo, tmp):
    d = os.path.join(tmp, demo)
    shutil.copytree(os.path.join(HERE, demo), d, ignore=shutil.ignore_patterns("out", "__pycache__"))
    r = subprocess.run([sys.executable, MV, "preview", d], capture_output=True, text=True)
    p = os.path.join(d, "out", "qa_preview.json")
    if r.returncode != 0 or not os.path.exists(p):
        return None, (r.stdout + r.stderr)[-1500:]
    items = json.load(open(p))["items"]
    return sorted({f"{i['level']} {i['check']}" for i in items if i["level"] in ("FAIL", "WARN")}), ""


def main():
    update = "--update" in sys.argv
    got, bad = {}, []
    with tempfile.TemporaryDirectory() as tmp:
        for demo in DEMOS:
            k, err = kinds(demo, tmp)
            if k is None:
                bad.append(f"{demo}: preview failed\n{err}")
                continue
            got[demo] = k
            fails = [x for x in k if x.startswith("FAIL")]
            if fails and demo in EXAMPLES:
                bad.append(f"{demo}: a demo the skill points to FAILs its own QA: {', '.join(fails)}")
    if update:
        json.dump(got, open(SNAP, "w"), indent=1)
        print(f"[qa_snapshot] written {SNAP}")
    else:
        want = json.load(open(SNAP)) if os.path.exists(SNAP) else {}
        for demo in DEMOS:
            if demo in got and got[demo] != want.get(demo):
                new = sorted(set(got[demo]) - set(want.get(demo, [])))
                gone = sorted(set(want.get(demo, [])) - set(got[demo]))
                bad.append(f"{demo}: new {new or '-'}, gone {gone or '-'}; check it, then --update if it is right")
    if bad:
        sys.exit("[qa_snapshot] FAIL\n" + "\n".join(bad))
    print(f"[qa_snapshot] OK: {', '.join(f'{d} {len(got.get(d, []))} kinds' for d in DEMOS)}")


if __name__ == "__main__":
    main()
