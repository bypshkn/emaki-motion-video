"""Hand-off helpers: one scene element becomes the next idea.

  Flood(s, t, frm, to)                    an object floods the frame and contracts into the next object
  through_letter(s, t, text, inside)      the next composition opens inside the letters, the push goes through one
  zoom_about(layer, t, dur, point, k)     scale a layer about a scene point, in log scale

Times are scene seconds, coordinates scene px. Both hand-offs are built inside one scene (not as
scene transitions), so the camera, the carrier and the sound stay continuous.
"""
import math

import numpy as np

from .core import CURRENT, Group, Layer, skia
from .easing import log_ease
from .layers.shape import Ellipse, PathShape, Rect
from .layers.ui import locate


def _box_of(s, x, t):
    """Scene-space box (x0, y0, x1, y1) of a layer (nested is fine) or a box passed as is."""
    if isinstance(x, Layer):
        b = x.local_bounds(t)
        if b is None:
            p = locate(s, x, t)
            return (p[0] - 1, p[1] - 1, p[0] + 1, p[1] + 1)
        pts = [locate(s, x, t, (px, py)) for px in (b[0], b[2]) for py in (b[1], b[3])]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return (min(xs), min(ys), max(xs), max(ys))
    return tuple(float(v) for v in x)


def _radius_of(x, box):
    """Corner radius of the source/target: a Rect keeps its own, anything else reads as a pill."""
    w, h = box[2] - box[0], box[3] - box[1]
    if isinstance(x, Rect):
        r = float(x.radius.at(0.0))
        return 1e6 if r >= min(w, h) / 2 - 0.5 else r
    return 1e6        # Ellipse, dot, text, button label: round


def _fill_of(x, fill):
    if fill is not None:
        return fill
    f = getattr(x, "fill", None)
    if f is not None and hasattr(f, "paint"):
        return f
    return "accent"


def _view_box(s, t):
    """The part of the stage plane (depth 0) the camera sees at scene time t."""
    p = s.project
    cam = s.camera
    if not cam.active:
        return (0.0, 0.0, float(p.W), float(p.H))
    k = max(1e-3, cam.scale_at(t, 0.0))
    cx, cy = cam.pos.at(t)
    hw, hh = p.W / 2 / k, p.H / 2 / k
    return (cx - hw, cy - hh, cx + hw, cy + hh)


def _far_corner(s, c, ts):
    """Largest distance from point c to a corner of the visible frame over the times ts."""
    d = 0.0
    for t in ts:
        x0, y0, x1, y1 = _view_box(s, t)
        for x, y in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
            d = max(d, math.hypot(x - c[0], y - c[1]))
    return d


def Flood(s, t, frm, to=None, fill=None, grow=0.3, hold=None, shrink=0.25, carry=(), radius=None,
          grow_ease="in_cubic", shrink_ease="out_cubic", name="Flood"):
    """Flood and contract. A small object of the scene (`frm`: a layer, nested is fine, or a
    box x0, y0, x1, y1) grows past the far corner of the frame in `grow` s, holds solid for `hold`
    s, then contracts into `to` (the next scene's object, same forms) in `shrink` s. A pill or a
    dot stays round, a rounded rect keeps its corner radius until it meets the frame edges.
    Swap the composition under it during the hold; give `to` the same fill so the hand-off is
    seamless (it is drawn when the flood ends). `carry`: top-level layers (the words of the bubble,
    the button label) that ride with the flood: drawn above it, moved by the same offset as the
    flood's centre. Without `to` the flood stays and becomes the next ground.
    grow: 0.3-0.35 s reads as a move; 0.1 s and under reads as a flash.
    hold: under one beat (default half a beat). Returns the flood layer (a Rect)."""
    p = s.project
    beat = 60.0 / float(getattr(p, "bpm", 100) or 100)
    hold = 0.5 * beat if hold is None else float(hold)
    t1 = t + grow
    t2 = t1 + hold
    t3 = t2 + shrink if to is not None else None
    b0 = _box_of(s, frm, t)
    c0 = ((b0[0] + b0[2]) / 2, (b0[1] + b0[3]) / 2)
    s0 = (max(1.0, b0[2] - b0[0]), max(1.0, b0[3] - b0[1]))
    r0 = _radius_of(frm, b0) if radius is None else float(radius)
    tend = t3 if t3 is not None else t2
    ts = [t + i * (tend - t) / 6 for i in range(7)]
    if to is not None:
        b1 = _box_of(s, to, t3)
        c1 = ((b1[0] + b1[2]) / 2, (b1[1] + b1[3]) / 2)
        s1 = (max(1.0, b1[2] - b1[0]), max(1.0, b1[3] - b1[1]))
        r1 = _radius_of(to, b1)
    else:
        c1, s1, r1 = c0, s0, r0
    pill = r0 >= 1e5
    fl = Rect(s0[0], s0[1], radius=r0 if not pill else s0[1] / 2, fill=_fill_of(frm, fill), pos=c0, name=name,
              start=t, end=t3)

    def geometry():
        """Key the cover size from the camera as it is when the film is built (re-run by
        Project.finalize, so camera moves written after this call are covered too)."""
        big = 2.0 * 1.06 * max(_far_corner(s, c0, ts),
                               _far_corner(s, c1, ts) + math.hypot(c1[0] - c0[0], c1[1] - c0[1]))
        if not pill:                   # a rounded rect: its corners must also leave the frame
            big += 2 * r0
        ra = big / 2 if pill else r0   # the radius it really has at full size (Rect clamps to half the side)
        fl.radius.keys.clear()
        fl.radius.set(ra)
        fl.size.key(t, s0).key(t1, (big, big), grow_ease)
        if to is not None:
            if t2 > t1 + 1e-6:
                fl.size.key(t2, (big, big), "hold")
                fl.position.key(t2, c0, "hold")
                fl.radius.key(t2, ra, "hold")
            else:
                fl.position.key(t1, c0, "hold")
                fl.radius.key(t1, ra, "hold")
            fl.size.key(t3, s1, shrink_ease)
            fl.position.key(t3, c1, shrink_ease)
            fl.radius.key(t3, min(r1, min(s1) / 2), shrink_ease)

    geometry()
    if hasattr(p, "defer"):
        p.defer(geometry)
    fl.allow("scale_zero", why="flood: grows from the carrier object, not from nothing")
    s.add(fl)
    for c in carry:                    # ride with the flood, drawn above it
        if c in s.children:
            s.children.remove(c)
        s.children.append(c)
        if to is not None:
            px, py = c.position.base_at(t2)
            c.position.key(t2, (px, py), "hold").key(t3, (px + c1[0] - c0[0], py + c1[1] - c0[1]), shrink_ease)
    fl.flood = {"t": t, "grown": t1, "hold_end": t2, "end": t3}
    return fl


def zoom_about(layer, t, dur, point, k, ease="in_out_cubic"):
    """Scale a layer by k about a fixed point (scene px) over [t, t + dur], in log scale: the point
    stays put, equal ratios in equal times. Keys position and scale with the same eased weight.
    For a Group use its anchor instead (through_letter does)."""
    e = log_ease(ease, k)
    p0 = layer.position.base_at(t)
    sc = layer.scale.base_at(t)
    sx, sy = sc if isinstance(sc, tuple) else (sc, sc)
    p1 = (point[0] + k * (p0[0] - point[0]), point[1] + k * (p0[1] - point[1]))
    layer.position.key(t, p0).key(t + dur, p1, e)
    layer.scale.key(t, (sx, sy)).key(t + dur, (sx * k, sy * k), e)
    return layer


def _glyph_region(text, index, mode):
    """(region path in text-local coords, focus point in text-local coords, inscribed radius)
    for glyph `index` (a non-space glyph number or a character). mode 'glyph': the window is
    every letter of the text, the focus is the thickest ink of the chosen letter. 'counter':
    the window and the focus are the counter (the hole) of the chosen letter."""
    gl = [g for g in text.L.glyphs if not g.space and g.path is not None and not g.path.isEmpty()]
    if not gl:
        raise ValueError(f"through_letter(): '{text.name}' has no glyphs")
    if isinstance(index, str):
        cand = [g for g in gl if g.ch == index]
        if not cand:
            raise ValueError(f"through_letter(): no '{index}' in '{text.plain}'")
        g = cand[0]
    else:
        g = gl[int(index)]

    def local(gg):
        m = skia.Matrix()
        m.setTranslate(gg.x, gg.y)
        m.preScale(gg.size, gg.size)
        q = skia.Path(gg.path)
        q.transform(m)
        return q

    pg = local(g)
    if mode == "counter":
        solid = skia.Path()
        it = skia.Path.Iter(pg, False)
        cur = None
        while True:
            verb, pts = it.next()
            if verb == skia.Path.Verb.kDone_Verb:
                break
            if verb == skia.Path.Verb.kMove_Verb:
                if cur is not None and not cur.isEmpty():
                    solid = skia.Op(solid, cur, skia.PathOp.kUnion_PathOp) or solid
                cur = skia.Path()
                cur.moveTo(pts[0])
            elif verb == skia.Path.Verb.kLine_Verb:
                cur.lineTo(pts[1])
            elif verb == skia.Path.Verb.kQuad_Verb:
                cur.quadTo(pts[1], pts[2])
            elif verb == skia.Path.Verb.kConic_Verb:
                cur.conicTo(pts[1], pts[2], it.conicWeight())
            elif verb == skia.Path.Verb.kCubic_Verb:
                cur.cubicTo(pts[1], pts[2], pts[3])
            elif verb == skia.Path.Verb.kClose_Verb:
                cur.close()
        if cur is not None and not cur.isEmpty():
            solid = skia.Op(solid, cur, skia.PathOp.kUnion_PathOp) or solid
        region = skia.Op(solid, pg, skia.PathOp.kDifference_PathOp)
        if region is None or region.isEmpty():
            raise ValueError(f"through_letter(): '{g.ch}' has no counter; use mode='glyph' or a letter like O, A, B, D")
        focus_src = region
    else:
        region = skia.Path()
        for gg in gl:
            region.addPath(local(gg))
        focus_src = pg
    # focus = the point deepest inside focus_src (distance transform on a small raster)
    from scipy import ndimage
    r = focus_src.computeTightBounds()
    n = 160
    sc = n / max(r.width(), r.height(), 1e-6)
    W, H = int(math.ceil(r.width() * sc)) + 4, int(math.ceil(r.height() * sc)) + 4
    surf = skia.Surface(W, H)
    cv = surf.getCanvas()
    cv.clear(skia.ColorTRANSPARENT)
    cv.translate(2, 2)
    cv.scale(sc, sc)
    cv.translate(-r.left(), -r.top())
    cv.drawPath(focus_src, skia.Paint(AntiAlias=False, Color=skia.ColorBLACK))
    a = np.array(surf.makeImageSnapshot().toarray())[..., 3] > 127
    dist = ndimage.distance_transform_edt(a)
    iy, ix = np.unravel_index(int(np.argmax(dist)), dist.shape)
    fx = (ix - 2 + 0.5) / sc + r.left()
    fy = (iy - 2 + 0.5) / sc + r.top()
    return region, (fx, fy), float(dist.max()) / sc


def through_letter(s, t, text, inside, letter=0, dur=0.6, mode="glyph", zoom=None, with_=(), bg=None,
                   ease="in_cubic", name=None):
    """Mask through a letter. At t the next composition (`inside`: a layer or Group in scene
    coordinates, not added to the scene yet) shows inside the letters of `text` (a top-level
    Text), then the push goes through `letter` (index of a non-space glyph, or the character)
    until the window fills the frame at t + dur; from then on `inside` is the picture.
    mode 'glyph': every letter is a window and the push goes into the thickest ink of the chosen
    letter (the outgoing line as the mask). mode 'counter': only the hole of the chosen
    letter is a window and the push goes through it (zoom through the O).
    `with_`: other top-level layers of the outgoing composition that zoom along. `bg`: a ground
    colour for `inside` (otherwise give it its own full-frame ground). zoom: the push factor
    (default: just enough for the window to cover the frame). Log-scale push, `ease` shapes it
    (in_cubic: falls through, the classic). Returns (push group, window group)."""
    if text not in s.children:
        raise ValueError("through_letter(): `text` must be a top-level layer of the scene")
    t1 = t + dur
    region_l, focus_l, rho_l = _glyph_region(text, letter, mode)
    m = text.matrix(t)
    region = skia.Path(region_l)
    region.transform(m)
    q = m.mapXY(*focus_l)
    F = (q.x(), q.y())
    k_text = math.sqrt(abs(m.getScaleX() * m.getScaleY() - m.getSkewX() * m.getSkewY()))
    rho = max(0.5, rho_l * k_text)
    zoom_given = zoom
    nm = name or f"Through '{text.plain[:12]}'"
    # the outgoing composition, pushed about F (a group anchored at F: position stays still)
    olds = [text] + [l for l in with_ if l in s.children]
    idx = min(s.children.index(l) for l in olds)
    for l in olds:
        s.children.remove(l)
    push = Group(*olds, pos=F, anchor=F, name=nm + " push", end=t1)
    push.allow("offframe", "overlap", why="through_letter: the push goes through the letter, the word leaves past the frame")
    s.add(push)
    s.children.remove(push)
    s.children.insert(idx, push)
    # the window: `inside` matted by the letters, pushed with them; after t1 a full cover
    big = 40.0 * max(s.project.W, s.project.H)
    cover = Rect(big, big, radius=0, fill="#ffffff", pos=F, start=t1, name=nm + " cover")
    matte = Group(PathShape(region, fill="#ffffff", name=nm + " letters"), cover, pos=F, anchor=F, name=nm + " matte")
    kids = []
    if bg is not None:
        kids.append(Rect(big, big, radius=0, fill=bg, pos=F, name=nm + " ground"))
    if inside in s.children:
        s.children.remove(inside)
    kids.append(inside)
    content = Group(*kids, name=nm + " content")
    content.matte(matte, "alpha")
    win = Group(content, name=nm + " window", start=t)
    s.add(win)
    win.handoff = {"t": t, "end": t1, "focus": F, "mode": mode}

    def push_keys():
        """The push factor from the camera as it is when the film is built (re-run by
        Project.finalize): just enough for the window to cover the frame at t1."""
        z = zoom_given if zoom_given is not None else 1.15 * _far_corner(s, F, [t1]) / rho
        z = max(1.01, float(z))
        e = log_ease(ease, z)
        for g in (push, matte):
            g.scale.key(t, (1.0, 1.0)).key(t1, (z, z), e)
        win.handoff["zoom"] = z

    push_keys()
    if hasattr(s.project, "defer"):
        s.project.defer(push_keys)
    return push, win
