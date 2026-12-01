"""Hand-off demo (test fixture): Flood, through_letter (counter and glyph modes) and a
camera push with the log-scale zoom. 6 s, 16:9, 120 BPM (beat 0.5 s).
Run: mv.py styleframes / preview tests/handoff_demo (copy it out first)."""
from engine import *


def build():
    P = Project("design.yaml")
    W, H = P.W, P.H
    s = P.scene("one shot", 6.0, energy=0.7)
    s.add(Background("bg"))
    # 1. a pill button; on the beat it floods the frame and contracts into the next card's header
    btn = s.add(Rect(360, 120, radius=60, fill="accent", pos=(W / 2, H / 2), name="button", end=1.0))
    btn.pop_in(0.1)
    lab = s.add(Text("Start", style="title", color="text", anchor="center", pos=(W / 2, H / 2 + 4),
                     src="invented", name="label", end=2.2))
    lab.reveal(0.2, "rise", by="char", dur=0.4)
    card = s.add(Rect(900, 520, radius=36, fill="surface", pos=(W / 2, H / 2 + 60), name="card", start=1.3, end=4.0))
    head = s.add(Rect(900, 140, radius=36, fill="accent", pos=(W / 2, H / 2 - 130), name="card head", start=1.3, end=4.0))
    for i in range(3):
        row = s.add(Rect(780, 34, radius=17, fill="#E7E3DA", pos=(W / 2, H / 2 + 20 + i * 80), name=f"row {i}",
                         start=1.3, end=4.0))
        row.grow(1.55 + i * 0.08, "x", dur=0.35)
        row.fade_out(2.1, 0.2)
    for l in (card, head, lab):
        l.fade_out(2.1, 0.25)
    Flood(s, 1.0, btn, to=head, grow=0.3, hold=0.2, shrink=0.3, carry=[lab])
    # 2. a word; the next world opens through the counter of its O
    word = s.add(Text("OPEN", style="display", color="text", anchor="center", pos=(W / 2, H / 2), src="invented",
                      name="word", start=2.3))
    word.reveal(2.3, "rise", by="char", dur=0.4)
    nxt = Group(name="next world")
    nxt.add(Text("NEXT", style="display", color="surface", anchor="center", pos=(W / 2, H / 2), src="invented",
                 name="next word"))
    dot = nxt.add(Ellipse(40, fill="accent", pos=(W * 0.78, H * 0.72), name="dot"))
    through_letter(s, 2.9, word, nxt, letter="O", mode="counter", dur=0.6, bg="accent_2")
    # 3. the camera pushes 1 -> 6x into the dot: log zoom keeps the speed even to the end
    s.camera.travel(3.7, to=(W * 0.78, H * 0.72), zoom=6.0, dur=1.8, ease="in_out_cubic")
    for t, k in ((1.0, "whoosh"), (1.5, "impact"), (2.9, "whoosh"), (3.5, "impact"), (3.7, "whoosh")):
        s.sfx(t, k)
    P.keyframes = [(0.6, "button"), (1.15, "flood"), (1.9, "card"), (3.2, "through the O"), (4.8, "push")]
    return P
