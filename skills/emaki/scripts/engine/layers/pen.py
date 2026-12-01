"""Hand marks and print stamps (from a brand film, approved after review).

pen_stroke: the engineer's pen. One crisp stroke of even width, normal blend, drawn on, with a
round nib that leads it. What the user rejected first: a multiply-blended stroke drawn while the
camera moved read as smeared, like a glitch. Keep the camera calm while the pen draws.

print_stamp: big type pressed onto the sheet, optionally with a colour plate printed out of
register under it. The plate only on big display words, never on code, small text or the end
card.

Both add their layers to `target`: a scene or group (scene time) or the Project (the overlay,
project time).
"""
import math

from .shape import PathShape, Ellipse
from .text import Text


def _add(target, layer):
    if hasattr(target, "add_overlay"):
        target.add_overlay(layer)
    else:
        target.add(layer)
    return layer


def _densify(pts, step=24.0):
    out = [tuple(pts[0])]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) / step))
        for k in range(1, n + 1):
            f = k / n
            out.append((x0 + (x1 - x0) * f, y0 + (y1 - y0) * f))
    return out


def _point_at(pts, cum, frac):
    target = frac * cum[-1]
    for i in range(1, len(cum)):
        if cum[i] >= target:
            a = (target - cum[i - 1]) / max(1e-6, cum[i] - cum[i - 1])
            return (pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * a, pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * a)
    return pts[-1]


def pen_stroke(target, points, t, dur, width=10, color="accent", nib=True, smooth=0.5, ease="out_cubic",
               end=None, name="pen"):
    """Draw a polyline on as a pen mark. points in the target's coordinates; returns the stroke.
    smooth 0 = straight segments (boxes, ticks), 0.5-0.6 = a hand line (circles, signatures)."""
    kw = {"start": t}
    if end is not None:
        kw["end"] = end
    p = PathShape(list(points), smooth=smooth, fill=None, stroke=color, stroke_width=width, cap="round",
                  join="round", name=name, **kw)
    p.draw_on(t, dur=dur, ease=ease)
    p.allow("static", why="pen mark: drawn once, it stays")
    _add(target, p)
    if nib:
        dp = _densify(points)
        cum = [0.0]
        for (x0, y0), (x1, y1) in zip(dp, dp[1:]):
            cum.append(cum[-1] + math.hypot(x1 - x0, y1 - y0))
        nb = Ellipse(width * 1.7, fill=color, name=name + " nib", start=t, end=t + dur)
        # default arguments bind the values now: a lambda that reads a name from the enclosing
        # function sees its LAST value when the frame is drawn (api.md, "Late binding")
        nb.position.drive(lambda tt, p_=p, dp_=dp, cum_=cum: _point_at(dp_, cum_, max(0.0, min(1.0, p_.trim_end.at(tt)))))
        nb.allow("static", why="the nib rides the stroke")
        _add(target, nb)
    return p


def print_stamp(target, text, size, pos, t, color="ink", plate=None, offset=(9, 6), press=16, end=None,
                anchor="bl", font=None, weight=700, name="stamp", **kw):
    """Big type cut on at t and pressed onto the sheet (a short drop of `press` px, 0.3 s).
    plate="accent" prints a colour copy `offset` px out of register under it (big words only).
    Returns [plate?, ink]."""
    out = []
    base = dict(size=size, anchor=anchor, weight=weight, src=kw.pop("src", "invented"), start=t)
    if font:
        base["font"] = font
    else:
        base["style"] = "hero"
    if end is not None:
        base["end"] = end
    layers = []
    if plate:
        pl = Text(text, color=plate, role="decor", pos=(pos[0] + offset[0], pos[1] + offset[1]),
                  name=name + " plate", **base, **kw)
        layers.append((pl, (pos[0] + offset[0], pos[1] + offset[1])))
    ink = Text(text, color=color, pos=pos, name=name, blend="multiply" if plate else "normal", **base, **kw)
    layers.append((ink, tuple(pos)))
    for L, (x, y) in layers:
        if press:
            L.position.key(t, (x, y - press)).key(t + 0.3, (x, y), "out_expo")
        L.allow("offframe", why="print type bleeds off the sheet on purpose")
        L.allow("static", why="a print: the stamp lands and stays")
        _add(target, L)
        out.append(L)
    return out
