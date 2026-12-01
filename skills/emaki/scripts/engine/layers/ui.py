"""UI kit for recreating product interfaces as vectors: Card, Button, Chip, Window, Phone,
Cursor, Toggle, Input, Toast, Menu, Tooltip, Modal, Drawer, Avatar, Icon, plus swap_views()
(one view replaces another inside a container) and locate() (where a nested layer is on
screen). Every component is a Group of primitives, so it exports to After Effects as shape +
text layers.

Take sizes, radii and colors from the brand source (screenshots / design system). Values
here are only defaults; anything not in the source is a [DESIGN DECISION].

Motion defaults are those of real products (Emil Kowalski's animation skills, review
2026-11-24), in seconds: press 0.07 down / 0.14 up to 0.95 with no overshoot; menu 0.2 from
0.95 at its trigger; tooltip 0.125 from 0.97; modal 0.25 from 0.96 with the backdrop on the same
timing; drawer 0.5 from 100 % of its height on the `drawer` curve; toast 0.4 from its edge.
Exits are ease-out at 70 % of the entrance. Nothing starts from scale 0. Every overlay enters
with open(t) and leaves with close(t) (Toast and Tooltip also leave by themselves after `hold`);
Layer.show(start, end) stays the plain visibility window. Components record their moves in
`ui_moves` for QA `ui_timing` (demo films).

Overshoot policy: interface components never bounce by default (`out_quint` / `spring:ui`).
`release="out_back"` or `"spring:playful"` (<= 5 %) only in a playful viral reel. Premium
motion: 0 overshoot; playful viral graphics: 5-15 %.

design.yaml `compat: "2026-11-22"` keeps the press and click of films approved before
2026-11-24 (0.94 + out_back release over 0.22 s; the old cursor dip with out_back).
"""
from ..core import Group, Prop, P_, color, CURRENT, DropShadow, SoftShadow, Blur, _anchor_point, skia
from .shape import Rect, Ellipse, PathShape, Line, svg_path
from .text import Text

# real-product timings (s) and start scales; exits run at EXIT_K x the entrance
UI_TIMING = {"press_down": 0.07, "press_up": 0.14, "menu": 0.2, "tooltip": 0.125, "modal": 0.25,
             "drawer": 0.5, "toast": 0.4, "swap": 0.2, "swap_out": 0.09}
UI_SCALE = {"press": 0.95, "menu": 0.95, "tooltip": 0.97, "modal": 0.96, "swap": 0.96}
EXIT_K = 0.7


def _legacy():
    """design.yaml compat predates 2026-11-24: the old press / click defaults."""
    d = CURRENT["design"]
    return bool(d is not None and getattr(d, "legacy", None) and d.legacy("2026-11-24"))


def _words(*texts):
    return sum(len(str(t).split()) for t in texts if t)


def _record(layer, t0, t1, kind):
    """Remember a component move for QA ui_timing: kind 'enter' | 'exit' | 'press'."""
    if not hasattr(layer, "ui_moves"):
        layer.ui_moves = []
    layer.ui_moves.append((float(t0), float(t1), kind))


def _pivot(layer, ox, oy):
    """Put the transform origin at local (ox, oy) without moving the layer on screen (rest scale
    taken into account, rotation ignored): position and every position key shift with it."""
    ax, ay = layer.anchor.rest()
    sc = layer.scale.rest()
    sx, sy = sc if isinstance(sc, tuple) else (sc, sc)
    dx, dy = sx * (ox - ax), sy * (oy - ay)
    layer.anchor.set((ox, oy))
    x, y = layer.position.rest()
    layer.position.set((x + dx, y + dy))
    for k in layer.position.keys:
        k.v = (k.v[0] + dx, k.v[1] + dy)
    layer._anchor_spec = None
    return layer


def _scale_in(layer, t, dur, s0, ease, opacity=True):
    rest = layer.scale.rest()
    layer.scale.key(t, (rest[0] * s0, rest[1] * s0)).key(t + dur, rest, ease)
    if opacity:
        layer.opacity.key(t, 0.0).key(t + dur, layer.opacity.rest(), ease)


def _scale_out(layer, t, dur, s1, ease):
    rest = layer.scale.rest()
    layer.scale.key(t, layer.scale.base_at(t)).key(t + dur, (rest[0] * s1, rest[1] * s1), ease)
    layer.opacity.key(t, layer.opacity.base_at(t)).key(t + dur, 0.0, ease)


def _fade(layer, t, dur, a, b, ease):
    layer.opacity.key(t, a).key(t + dur, b, ease)


def locate(root, target, t=0.0, point=(0.0, 0.0)):
    """Where a nested layer is, in `root`'s coordinates (root = the scene: scene px), at scene
    time t. `point` is in the target's local coords ((0, 0) = its origin: the centre of a
    Button, the top-left of a Card). Use it to aim a Cursor at a button inside a phone."""
    def path(node):
        for c in getattr(node, "children", []):
            if c is target:
                return [c]
            if isinstance(c, Group):
                p = path(c)
                if p:
                    return [c] + p
        return None
    p = path(root)
    if p is None:
        raise ValueError(f"locate(): '{target.name}' is not inside '{root.name}'")
    m = skia.Matrix()
    lt = t
    for l in p:
        m = skia.Matrix.Concat(m, l.matrix(lt))
        if isinstance(l, Group):
            lt -= l.offset
    q = m.mapXY(float(point[0]), float(point[1]))
    return (q.x(), q.y())

# 24x24 icon outlines (stroke-based, original simple geometry)
ICONS = {
    "check": "M5 12.5 L10 17.5 L19 7",
    "plus": "M12 5 V19 M5 12 H19",
    "minus": "M5 12 H19",
    "close": "M6 6 L18 18 M18 6 L6 18",
    "arrow_right": "M5 12 H19 M13 6 L19 12 L13 18",
    "arrow_left": "M19 12 H5 M11 6 L5 12 L11 18",
    "arrow_up": "M12 19 V5 M6 11 L12 5 L18 11",
    "chevron_right": "M9 6 L15 12 L9 18",
    "play": "M8 5 L19 12 L8 19 Z",
    "search": "M10.5 4 A6.5 6.5 0 1 1 10.49 4 Z M15.5 15.5 L20 20",
    "menu": "M4 7 H20 M4 12 H20 M4 17 H20",
    "bell": "M6 16 V11 A6 6 0 0 1 18 11 V16 L19.5 18 H4.5 Z M10 20.5 H14",
    "heart": "M12 20 C5 15 3 11.5 3 8.5 A4.5 4.5 0 0 1 12 6.5 A4.5 4.5 0 0 1 21 8.5 C21 11.5 19 15 12 20 Z",
    "star": "M12 3.5 L14.6 9 L20.5 9.6 L16 13.6 L17.3 19.5 L12 16.5 L6.7 19.5 L8 13.6 L3.5 9.6 L9.4 9 Z",
    "user": "M12 12 A4 4 0 1 1 12.01 12 Z M4.5 20.5 C5.5 16.5 8.5 15 12 15 C15.5 15 18.5 16.5 19.5 20.5",
    "lock": "M6 11 H18 V20 H6 Z M8.5 11 V8 A3.5 3.5 0 0 1 15.5 8 V11",
    "bolt": "M13 3 L5 13.5 H11.5 L10.5 21 L19 10 H12.5 Z",
    "chart": "M5 19 V11 M10 19 V6 M15 19 V13 M20 19 V8",
    "calendar": "M4 6.5 H20 V20 H4 Z M4 10.5 H20 M8.5 4 V8 M15.5 4 V8",
    "chat": "M4 5.5 H20 V16 H11 L7 19.5 V16 H4 Z",
    "mail": "M3.5 6 H20.5 V18 H3.5 Z M3.5 6.5 L12 13 L20.5 6.5",
    "home": "M4 11 L12 4 L20 11 V20 H14.5 V14.5 H9.5 V20 H4 Z",
    "gear": "M12 8.5 A3.5 3.5 0 1 1 11.99 8.5 Z M12 2.5 V5 M12 19 V21.5 M2.5 12 H5 M19 12 H21.5 M5.3 5.3 L7.1 7.1 M16.9 16.9 L18.7 18.7 M5.3 18.7 L7.1 16.9 M16.9 7.1 L18.7 5.3",
    "pin": "M12 21 C7 15.5 5.5 12.5 5.5 9.5 A6.5 6.5 0 0 1 18.5 9.5 C18.5 12.5 17 15.5 12 21 Z M12 7.5 A2 2 0 1 1 11.99 7.5 Z",
    "globe": "M12 3 A9 9 0 1 1 11.99 3 Z M3 12 H21 M12 3 C9 6 9 18 12 21 C15 18 15 6 12 3",
    "sparkle": "M12 3 L13.8 10.2 L21 12 L13.8 13.8 L12 21 L10.2 13.8 L3 12 L10.2 10.2 Z",
}
CURSOR = "M0 0 L0 22 L6 16.5 L10 25 L13.5 23.5 L9.6 15.2 L17 15.2 Z"


def _d():
    return CURRENT["design"]


class Icon(Group):
    kind = "icon"

    def __init__(self, name, size=48, color_="text", stroke_width=None, filled=False, **kw):
        super().__init__(**kw)
        s = size / 24.0
        sw = stroke_width or 1.8
        p = svg_path(ICONS[name])
        from ..core import skia
        m = skia.Matrix()
        m.setScale(s, s)
        m.preTranslate(-12, -12)
        p.transform(m)
        shp = PathShape(p, fill=color_ if filled else None, stroke=None if filled else color_,
                        stroke_width=sw * s, name=f"Icon {name}")
        self.add(shp)
        self.shape = shp


class Card(Group):
    """Rounded surface with optional soft shadow. Children go in card-local coords where
    (0, 0) is the card's top-left corner."""
    kind = "card"

    def __init__(self, w, h, fill="surface", radius=None, shadow=True, stroke=None, **kw):
        super().__init__(**kw)
        d = _d()
        r = radius if radius is not None else (d.radius if d else 16)
        bg = Rect(w, h, radius=r, fill=fill, stroke=stroke, stroke_width=1.5 if stroke else None,
                  pos=(w / 2, h / 2), name=f"{self.name} BG")
        if shadow == "soft":
            bg.fx.append(SoftShadow(elev=h * 0.1 + 12, opacity=0.3))
        elif shadow:
            bg.fx.append(DropShadow(0, h * 0.04 + 6, sigma=h * 0.08 + 12, color="#000000",
                                    opacity=0.18 if shadow is True else shadow))
        self.add(bg)
        self.bg = bg
        self.w, self.h = w, h


class Button(Group):
    kind = "button"

    def __init__(self, label, w=None, h=None, fill="accent", text_color="bg", radius=None, style="body",
                 weight=None, src="brief", **kw):
        super().__init__(**kw)
        d = _d()
        t = Text(label, style=style, color=text_color, weight=weight or 600, anchor="center", src=src)
        h = h or t.height * 2.6
        w = w or t.width + h * 1.2
        r = radius if radius is not None else h / 2
        self.bg = Rect(w, h, radius=r, fill=fill, name=f"{self.name} BG")
        self.label = t
        self.add(self.bg, t)
        self.w, self.h = w, h

    def press(self, t, depth=None, release=None, down=None, up=None):
        """Tap feedback: down to `depth` (0.95) in 0.07 s, back in 0.14 s with no overshoot (a
        film press is a touch deeper than the live 0.97: watched small and often muted).
        Interface components never bounce by default (`out_quint` / `spring:ui`);
        `release="out_back"` or `"spring:playful"` (<= 5 %) only in a playful viral reel.
        Until 2026-11-24: 0.94 in 0.08 s, then 0.22 s back with out_back (design.yaml
        compat: "2026-11-22" keeps that)."""
        old = _legacy()
        depth = depth if depth is not None else (0.94 if old else UI_SCALE["press"])
        release = release or ("out_back" if old else "out_quint")
        down = down if down is not None else (0.08 if old else UI_TIMING["press_down"])
        up = up if up is not None else (0.22 if old else UI_TIMING["press_up"])
        rest = self.scale.rest()
        self.scale.key(t, rest).key(t + down, (rest[0] * depth, rest[1] * depth), "out_quad") \
            .key(t + down + up, rest, release)
        _record(self, t, t + down + up, "press")
        return self


class Chip(Group):
    kind = "chip"

    def __init__(self, label, fill="accent@0.14", text_color="accent", style="caption", src="brief", **kw):
        super().__init__(**kw)
        t = Text(label, style=style, color=text_color, anchor="center", src=src)
        h = t.height * 2.2
        w = t.width + h
        self.add(Rect(w, h, radius=h / 2, fill=fill, name=f"{self.name} BG"), t)
        self.w, self.h = w, h


class Window(Group):
    """Desktop/browser window: title bar with three dots and optional URL pill.
    Put content into `.body` (coords from the body's top-left)."""
    kind = "window"

    def __init__(self, w, h, url=None, fill="surface", bar="bg", radius=None, shadow=True, **kw):
        super().__init__(**kw)
        d = _d()
        r = radius if radius is not None else (d.radius if d else 14)
        bar_h = max(36.0, h * 0.075)
        frame = Rect(w, h, radius=r, fill=fill, pos=(w / 2, h / 2), name="Window Frame")
        if shadow:
            frame.fx.append(DropShadow(0, 18, 50, "#000000", 0.22))
        self.add(frame)
        self.frame = frame
        topbar = Rect(w, bar_h, radius=0, fill=bar, pos=(w / 2, bar_h / 2), name="Window Bar")
        topbar.clip = Prop((-w / 2, -bar_h / 2, w, bar_h), "clip")
        self.add(topbar)
        for i, c in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
            self.add(Ellipse(bar_h * 0.3, fill=c, pos=(bar_h * 0.6 + i * bar_h * 0.45, bar_h / 2), name=f"Dot {i + 1}"))
        if url:
            pill_w = w * 0.45
            self.add(Rect(pill_w, bar_h * 0.6, radius=bar_h * 0.3, fill="surface", pos=(w / 2, bar_h / 2), name="URL Pill"))
            self.add(Text(url, style="caption", color="muted", anchor="center", pos=(w / 2, bar_h / 2), role="decor", src="decor"))
        self.body = Group(pos=(0, bar_h), name="Window Body")
        self.body.clip = Prop((0, 0, w, h - bar_h), "clip")
        self.add(self.body)
        self.w, self.h, self.bar_h = w, h, bar_h


class Phone(Group):
    """Phone frame centered on origin. Content goes into `.screen` (screen top-left = 0,0)."""
    kind = "phone"

    def __init__(self, w=420, h=880, body="#0E0E10", screen_fill="bg", radius=None, notch=True, shadow=True, **kw):
        super().__init__(**kw)
        r = radius if radius is not None else w * 0.14
        bezel = w * 0.035
        fr = Rect(w, h, radius=r, fill=body, name="Phone Body")
        if shadow:
            fr.fx.append(DropShadow(0, 24, 60, "#000000", 0.3))
        self.add(fr)
        sw_, sh_ = w - 2 * bezel, h - 2 * bezel
        self.add(Rect(sw_, sh_, radius=r - bezel, fill=screen_fill, name="Phone Screen BG"))
        self.screen = Group(pos=(-sw_ / 2, -sh_ / 2), name="Phone Screen")
        self.screen.clip = Prop((0, 0, sw_, sh_), "clip")
        self.add(self.screen)
        if notch:
            self.add(Rect(w * 0.3, h * 0.032, radius=h * 0.016, fill=body, pos=(0, -sh_ / 2 + h * 0.03), name="Notch"))
        self.w, self.h, self.sw, self.sh = w, h, sw_, sh_


class Cursor(Group):
    """Mouse pointer. Tip is at the layer origin. click(t, target=button) adds the arrow dip,
    a ripple, the click sound and presses the target on the same frame."""
    kind = "cursor"

    def __init__(self, size=1.0, fill="#FFFFFF", outline="#111111", ripple="accent", **kw):
        super().__init__(**kw)
        from ..core import skia
        p = svg_path(CURSOR)
        m = skia.Matrix()
        m.setScale(1.6 * size, 1.6 * size)
        p.transform(m)
        self.ripple_color = ripple
        self.size = size
        self.arrow = PathShape(p, fill=fill, stroke=outline, stroke_width=2.2 * size, name="Cursor Arrow")
        self.arrow.fx.append(DropShadow(0, 3, 8, "#000000", 0.3))
        self.add(self.arrow)
        self.clicks = []

    def click(self, t, sound="click", target=None, dip=0.86, release=None):
        """Click at t: the arrow dips to `dip` in 0.07 s and comes back in 0.14 s with no
        overshoot, a ripple spreads (a decor ring: it grows in size, not from scale 0) and
        `target.press(t)` runs when the target has a press() (Button): press and click land on
        the same frame. Interface components never bounce by default (`out_quint` /
        `spring:ui`); `release="out_back"` or `"spring:playful"` (<= 5 %) only in a playful viral
        reel. Until 2026-11-24 the arrow started 0.02 s early, reached the dip at t + 0.06 and
        came back at t + 0.25 with out_back (design.yaml compat: "2026-11-22" keeps that)."""
        r = Ellipse(10, fill=None, stroke=self.ripple_color, stroke_width=3 * self.size, name=f"Ripple {len(self.clicks) + 1}")
        r.size.key(t, (6.0, 6.0)).key(t + 0.45, (90.0 * self.size, 90.0 * self.size), "out_cubic")
        r.opacity.key(t, 0.9).key(t + 0.45, 0.0, "in_quad")
        r.show(t, t + 0.5)
        r.scene = self.scene
        self.children.insert(0, r)          # ripple under the arrow
        rest = self.arrow.scale.rest()
        if _legacy():
            self.arrow.scale.key(t - 0.02, rest).key(t + 0.06, (rest[0] * dip, rest[1] * dip), "out_quad") \
                .key(t + 0.25, rest, release or "out_back")
        else:
            down, up = UI_TIMING["press_down"], UI_TIMING["press_up"]
            self.arrow.scale.key(t, rest).key(t + down, (rest[0] * dip, rest[1] * dip), "out_quad") \
                .key(t + down + up, rest, release or "out_quint")
        self.clicks.append((t, sound))
        if target is not None and callable(getattr(target, "press", None)):
            target.press(t)
        return self

    def audio_events(self):
        return [(t, s, {}) for t, s in self.clicks if s]


class Toggle(Group):
    kind = "toggle"

    def __init__(self, w=96, on=False, on_color="accent", off_color="muted@0.4", knob="#FFFFFF", **kw):
        super().__init__(**kw)
        h = w * 0.58
        self.track = Rect(w, h, radius=h / 2, fill=off_color if not on else on_color, name="Toggle Track")
        self.knob = Ellipse(h * 0.8, fill=knob, pos=((w - h) / 2 * (1 if on else -1), 0), name="Toggle Knob")
        self.knob.fx.append(DropShadow(0, 2, 6, "#000000", 0.25))
        self.add(self.track, self.knob)
        self.w, self.h, self.on_color, self.off_color, self.on = w, h, on_color, off_color, on

    def switch(self, t, dur=0.3):
        x = (self.w - self.h) / 2
        a, b = (-x, x) if not self.on else (x, -x)
        self.knob.position.key(t, (a, 0.0)).key(t + dur, (b, 0.0), "in_out_cubic")
        c0, c1 = (self.off_color, self.on_color) if not self.on else (self.on_color, self.off_color)
        self.track.fill.color.key(t, color(c0)).key(t + dur, color(c1), "in_out_sine")
        self.on = not self.on
        return self


class Input(Group):
    """Text field. type(t, text) types into it with a caret."""
    kind = "input"

    def __init__(self, w, h=None, placeholder="", fill="surface", stroke="muted@0.5", style="body", **kw):
        super().__init__(**kw)
        d = _d()
        h = h or (d.size(style) * 2.4 if d else 64)
        r = d.radius if d else 12
        self.bg = Rect(w, h, radius=r, fill=fill, stroke=stroke, stroke_width=2, pos=(w / 2, h / 2), name="Input BG")
        self.add(self.bg)
        self.style, self.w, self.h = style, w, h
        self.ph = None
        if placeholder:
            self.ph = Text(placeholder, style=style, color="muted", anchor="cl", pos=(h * 0.4, h / 2), role="decor", src="decor")
            self.add(self.ph)

    def type(self, t, text, cps=14, sound="type", src="brief"):
        tx = Text(text, style=self.style, anchor="cl", pos=(self.h * 0.4, self.h / 2), src=src)
        tx.typewriter(t, cps=cps, cursor=True, cursor_shape="bar", sound=sound)
        self.add(tx)
        if self.ph is not None:
            self.ph.opacity.key(t - 0.01, 1.0).key(t, 0.0, "hold")
        return tx


class Toast(Group):
    """Notification card. open(t): slides in from `edge` and leaves by itself after `hold`
    seconds (default: long enough to read it); close(t): leaves now. show(start, end) is the
    plain visibility window of every layer."""
    kind = "toast"

    def __init__(self, title, body=None, w=640, icon="bell", fill="surface", src="brief", **kw):
        super().__init__(**kw)
        d = _d()
        pad0 = 0.04 * w
        tx0 = pad0 * 2 + 0.14 * w if icon else pad0
        th = Text(title, style="body", weight=700, anchor="tl", src=src, max_width=w - tx0 - pad0)
        bh = Text(body, style="body", color="muted", anchor="tl", max_width=w - tx0 - pad0, src=src) if body else None
        pad = 0.04 * w
        icon_s = 0.1 * w
        lh = th.st["size"] * th.st.get("line_height", 1.2)
        h = pad * 2 + th.height + lh * 0.35 + ((bh.height + bh.st["size"] * 0.9) if bh else 0)
        card = Card(w, h, fill=fill, shadow=True, name="Toast Card")
        self.add(card)
        if icon:
            self.add(Ellipse(icon_s * 1.4, fill="accent@0.15", pos=(pad + icon_s * 0.7, h / 2), name="Toast Icon BG"))
            self.add(Icon(icon, icon_s, "accent", pos=(pad + icon_s * 0.7, h / 2)))
        tx = pad * 2 + icon_s * 1.4 if icon else pad
        th.position.set((tx, pad))
        self.add(th)
        if bh:
            bh.position.set((tx, pad + th.height + lh * 0.55))
            self.add(bh)
        self.w, self.h = w, h
        self.words = _words(title, body)
        self._edge, self._open_dur = "bottom", UI_TIMING["toast"]

    _EDGES = {"bottom": (0, 1), "top": (0, -1), "left": (-1, 0), "right": (1, 0)}

    def read_hold(self):
        """Seconds a toast stays: max(2.0, 1.0 + 0.4 x words of title + body) (the reading rule)."""
        return max(2.0, 1.0 + 0.4 * self.words)

    def _away(self, edge, margin):
        ex, ey = self._EDGES[edge]
        return ex * (self.w + margin), ey * (self.h + margin)

    def open(self, t, hold="auto", edge="bottom", dur=UI_TIMING["toast"], margin=24.0, ease="out_quint",
             exit_ease="out_cubic"):
        """Slide in from `edge` (bottom | top | left | right) by its own height (width for left
        / right) + `margin` with a fade, out_quint over 0.4 s; stay `hold` s, then leave to the
        same edge with ease-out in 70 % of the entrance. hold="auto" (default): read_hold(),
        max(2.0, 1.0 + 0.4 s per word of title + body); a number: that many seconds; None: it
        stays until close(t)."""
        if hold == "auto":
            hold = self.read_hold()
        dx, dy = self._away(edge, margin)
        x, y = self.position.rest()
        op = self.opacity.rest()
        self.position.key(t, (x + dx, y + dy)).key(t + dur, (x, y), ease)
        _fade(self, t, dur, 0.0, op, ease)
        _record(self, t, t + dur, "enter")
        self._edge, self._margin, self._open_dur, self._exit_ease = edge, margin, dur, exit_ease
        if hold is not None:
            self.close(t + dur + float(hold))
        return self

    def close(self, t, dur=None, ease=None):
        """Leave to the edge it came from, ease-out, in 70 % of the entrance."""
        dur = dur if dur is not None else self._open_dur * EXIT_K
        ease = ease or getattr(self, "_exit_ease", "out_cubic")
        dx, dy = self._away(self._edge, getattr(self, "_margin", 24.0))
        x, y = self.position.rest()
        self.position.key(t, self.position.base_at(t)).key(t + dur, (x + dx, y + dy), ease)
        _fade(self, t, dur, self.opacity.base_at(t), 0.0, ease)
        _record(self, t, t + dur, "exit")
        return self


class Menu(Group):
    """Dropdown / popover: a card with a list of items that grows out of its trigger.
    `pos` is the point it grows from (the trigger's edge), `origin` which point of the menu sits
    there: "tl" (default: hangs below the trigger, left-aligned), "tc", "tr", or "bl" / "bc" /
    "br" (opens upwards). items: "Label", ("icon", "Label") or "-" (separator).
    open(t): 0.95 -> 1 + fade, 0.2 s, out_quint; close(t): 70 % of that, ease-out.
    hover(t, i): row i highlights (a cursor over it). item_pos(i): row centre in parent coords."""
    kind = "menu"

    def __init__(self, items, pos=(0, 0), origin="tl", w=None, style="body", fill="surface", text_color="text",
                 icon_color="muted", hover_fill="accent@0.12", radius=None, shadow="soft", src="brief", **kw):
        super().__init__(pos=pos, **kw)
        d = _d()
        rows = []
        for it in items:
            if it == "-":
                rows.append(None)
                continue
            icon, label = it if isinstance(it, (tuple, list)) else (None, it)
            rows.append((icon, Text(label, style=style, color=text_color, anchor="cl", src=src)))
        th = max((r[1].height for r in rows if r), default=20.0)
        row_h = th * 2.6
        pad = row_h * 0.18
        padx = row_h * 0.45
        icon_s = th * 1.3
        has_icon = any(r and r[0] for r in rows)
        tx = padx + (icon_s + padx * 0.7 if has_icon else 0.0)
        w = w or (max((r[1].width for r in rows if r), default=100.0) + tx + padx * 2.2)
        sep_h = pad * 2
        h = pad * 2 + sum(row_h if r else sep_h for r in rows)
        r_ = radius if radius is not None else min(max(d.radius if d else 12, 8.0), row_h * 0.45)
        self.add(Card(w, h, fill=fill, radius=r_, shadow=shadow, name=f"{self.name} Card"))
        self.rows, self.row_bgs, self._row_y = [], [], []
        y = pad
        for r in rows:
            if r is None:
                self.add(Line((padx * 0.5, y + sep_h / 2), (w - padx * 0.5, y + sep_h / 2), stroke="muted@0.3",
                              stroke_width=1.5, name="Separator"))
                y += sep_h
                continue
            icon, txt = r
            bg = Rect(w - pad * 2, row_h, radius=max(4.0, r_ - pad), fill=hover_fill, pos=(w / 2, y + row_h / 2),
                      opacity=0.0, name=f"{self.name} Hover {len(self.rows) + 1}")
            self.add(bg)
            if icon:
                self.add(Icon(icon, icon_s, icon_color, pos=(padx + icon_s / 2, y + row_h / 2)))
            txt.position.set((tx, y + row_h / 2))
            self.add(txt)
            self.rows.append(txt)
            self.row_bgs.append(bg)
            self._row_y.append(y + row_h / 2)
            y += row_h
        self.w, self.h, self.row_h = w, h, row_h
        self._open_dur = UI_TIMING["menu"]
        self._hover = None
        ox, oy = _anchor_point(origin, (0.0, 0.0, w, h))
        self.anchor.set((ox, oy))          # pos is where the origin sits: the menu grows from it
        self._anchor_spec = None

    def item_pos(self, i, t=0.0):
        """Centre of row i in the menu's parent coordinates (aim the cursor here)."""
        ax, ay = self.anchor.rest()
        x, y = self.position.at(t)
        return (x - ax + self.w / 2, y - ay + self._row_y[i])

    def open(self, t, dur=UI_TIMING["menu"], ease="out_quint", s0=UI_SCALE["menu"]):
        _scale_in(self, t, dur, s0, ease)
        self._open_dur = dur
        _record(self, t, t + dur, "enter")
        return self

    def close(self, t, dur=None, ease="out_cubic", s1=UI_SCALE["menu"]):
        dur = dur if dur is not None else self._open_dur * EXIT_K
        _scale_out(self, t, dur, s1, ease)
        _record(self, t, t + dur, "exit")
        return self

    def hover(self, t, i, dur=0.08):
        """Row i lights up (and the previous one goes out): the cursor is over it."""
        if self._hover is not None and self._hover != i:
            _fade(self.row_bgs[self._hover], t, dur, 1.0, 0.0, "out_cubic")
        if i is not None:
            _fade(self.row_bgs[i], t, dur, 0.0, 1.0, "out_cubic")
        self._hover = i
        return self


class Tooltip(Group):
    """Small label that points at something. `pos` is the point it points at (the target's top
    centre for side="top"); it sits `gap` px away on `side` (top | bottom | left | right) and
    grows from its arrow tip. open(t, hold): 0.97 -> 1 + fade in 0.125 s, out_quint; it leaves
    after `hold` s in 70 % of that (hold=None: it stays until close(t)). show(start, end) is the
    plain visibility window of every layer."""
    kind = "tooltip"

    def __init__(self, text, pos=(0, 0), side="top", gap=10.0, fill="text", text_color="bg", style="body",
                 size=None, arrow=True, radius=None, src="brief", **kw):
        super().__init__(**kw)
        d = _d()
        size = size or ((d.size(style) if d else 40) * 0.8)
        tx = Text(text, style=style, size=size, color=text_color, anchor="center", src=src)
        h = tx.height * 2.4
        w = tx.width + h * 0.9
        r = radius if radius is not None else min(h * 0.3, max(6.0, d.radius if d else 8))
        a = h * 0.28 if arrow else 0.0
        self.add(Rect(w, h, radius=r, fill=fill, pos=(w / 2, h / 2), name=f"{self.name} BG"))
        tx.position.set((w / 2, h / 2))
        self.add(tx)
        tips = {"top": ((w / 2, h + a), [(w / 2 - a, h - 1), (w / 2 + a, h - 1), (w / 2, h + a)]),
                "bottom": ((w / 2, -a), [(w / 2 - a, 1), (w / 2 + a, 1), (w / 2, -a)]),
                "left": ((w + a, h / 2), [(w - 1, h / 2 - a), (w - 1, h / 2 + a), (w + a, h / 2)]),
                "right": ((-a, h / 2), [(1, h / 2 - a), (1, h / 2 + a), (-a, h / 2)])}
        tip, tri = tips[side]
        if arrow:
            p = skia.Path()
            p.moveTo(*tri[0])
            p.lineTo(*tri[1])
            p.lineTo(*tri[2])
            p.close()
            self.add(PathShape(p, fill=fill, name=f"{self.name} Arrow"))
        gx, gy = {"top": (0, -gap), "bottom": (0, gap), "left": (-gap, 0), "right": (gap, 0)}[side]
        self.anchor.set(tip)
        self.position.set((pos[0] + gx, pos[1] + gy))
        self._anchor_spec = None
        self.w, self.h = w, h
        self._open_dur, self._s0, self._exit_ease = UI_TIMING["tooltip"], UI_SCALE["tooltip"], "out_cubic"

    def open(self, t, hold=1.5, dur=UI_TIMING["tooltip"], ease="out_quint", s0=UI_SCALE["tooltip"],
             exit_ease="out_cubic"):
        """0.97 -> 1 + fade in 0.125 s (out_quint) from the arrow tip; leaves after `hold` s
        (None: stays until close(t))."""
        _scale_in(self, t, dur, s0, ease)
        _record(self, t, t + dur, "enter")
        self._open_dur, self._s0, self._exit_ease = dur, s0, exit_ease
        if hold is not None:
            self.close(t + dur + hold)
        return self

    def close(self, t, dur=None, ease=None):
        """Shrink back towards the arrow tip with a fade, ease-out, in 70 % of the entrance."""
        dur = dur if dur is not None else self._open_dur * EXIT_K
        _scale_out(self, t, dur, self._s0, ease or self._exit_ease)
        _record(self, t, t + dur, "exit")
        return self


def _area(area):
    if area is not None:
        return tuple(float(v) for v in area)
    P = CURRENT.get("project")
    return (0.0, 0.0, float(P.W), float(P.H)) if P is not None else (0.0, 0.0, 1080.0, 1920.0)


class Modal(Group):
    """Dialog centred over a backdrop. `area` (x, y, w, h) is what the backdrop covers in the
    parent's coordinates (default the whole frame; inside a Phone pass (0, 0, ph.sw, ph.sh) and
    add it to ph.screen). The card holds a title, a body and action buttons (the last one is the
    primary): `.card`, `.backdrop`, `.buttons`. open(t): the card 0.96 -> 1 + fade in 0.25 s,
    out_quint, the backdrop on the same timing; close(t): 70 % of that, ease-out."""
    kind = "modal"

    def __init__(self, w=None, h=None, title=None, body=None, actions=("OK",), area=None, fill="surface",
                 scrim="#000000", scrim_opacity=0.45, radius=None, title_style="title", body_style="body",
                 button_style="body", src="brief", **kw):
        ax, ay, aw, ah = _area(area)
        kw.setdefault("pos", (ax, ay))
        super().__init__(**kw)
        d = _d()
        btns = []
        for i, lab in enumerate(reversed(list(actions or ()))):
            primary = i == 0               # the last action is the primary one, at the right
            btns.append(Button(lab, fill="accent" if primary else "muted@0.16", text_color="bg" if primary else "text",
                               style=button_style, src=src, name=f"{self.name} {lab}"))
        w = w or min(aw * 0.82, 900.0)
        pad = w * 0.07
        need = sum(b.w for b in btns) + pad * 0.4 * max(0, len(btns) - 1) + 2 * pad
        if need > w:                       # widen to fit the buttons, up to 95 % of the area
            w = min(need, aw * 0.95)
            pad = min(pad, w * 0.07)
        self.backdrop = Rect(aw, ah, radius=0, fill=scrim, pos=(aw / 2, ah / 2), opacity=scrim_opacity,
                             name=f"{self.name} Backdrop")
        self.add(self.backdrop)
        self.scrim_opacity = scrim_opacity
        parts = []
        y = pad
        self.title = self.body = None
        if title:
            self.title = Text(title, style=title_style, weight=700, anchor="tl", max_width=w - 2 * pad, src=src,
                              pos=(pad, y))
            parts.append(self.title)
            y += self.title.height + pad * 0.6
        if body:
            self.body = Text(body, style=body_style, color="muted", anchor="tl", max_width=w - 2 * pad, src=src,
                             pos=(pad, y))
            parts.append(self.body)
            y += self.body.height + pad * 0.9
        bh = max((b.h for b in btns), default=0.0)
        if h is None:
            h = y + bh + pad
        bx = w - pad
        for b in btns:
            b.position.set((bx - b.w / 2, h - pad - bh / 2))
            bx -= b.w + pad * 0.4
        self.buttons = list(reversed(btns))
        r = radius if radius is not None else (d.radius * 1.5 if d and d.radius else 20.0)
        self.card = Group(name=f"{self.name} Card", pos=(aw / 2, ah / 2), anchor=(w / 2, h / 2))
        self.card.add(Card(w, h, fill=fill, radius=r, shadow="soft", name=f"{self.name} Surface"))
        for p in parts + self.buttons:
            self.card.add(p)
        self.add(self.card)
        self.w, self.h, self.area = w, h, (ax, ay, aw, ah)
        self._open_dur = UI_TIMING["modal"]

    def open(self, t, dur=UI_TIMING["modal"], ease="out_quint", s0=UI_SCALE["modal"]):
        _scale_in(self.card, t, dur, s0, ease)
        _fade(self.backdrop, t, dur, 0.0, self.scrim_opacity, ease)
        self._open_dur = dur
        _record(self, t, t + dur, "enter")
        return self

    def close(self, t, dur=None, ease="out_cubic", s1=UI_SCALE["modal"]):
        dur = dur if dur is not None else self._open_dur * EXIT_K
        _scale_out(self.card, t, dur, s1, ease)
        _fade(self.backdrop, t, dur, self.backdrop.opacity.base_at(t), 0.0, ease)
        _record(self, t, t + dur, "exit")
        return self


class Drawer(Group):
    """Bottom sheet. `area` (x, y, w, h) is the screen it rises in (default the whole frame;
    inside a Phone pass (0, 0, ph.sw, ph.sh) and add it to ph.screen); the drawer clips to it.
    Put content into `.body` (sheet coords below the handle; width `.w`). open(t): the sheet
    rises from 100 % of its height in 0.5 s on the `drawer` curve, the backdrop fades on the
    same timing; close(t): 70 % of that."""
    kind = "drawer"

    def __init__(self, h, w=None, area=None, fill="surface", radius=None, handle=True, scrim="#000000",
                 scrim_opacity=0.4, **kw):
        ax, ay, aw, ah = _area(area)
        kw.setdefault("pos", (ax, ay))
        super().__init__(**kw)
        d = _d()
        w = w or aw
        r = radius if radius is not None else max(24.0, (d.radius if d else 16) * 2)
        self.clip = Prop((0.0, 0.0, aw, ah), "clip")
        self.backdrop = None
        if scrim:
            self.backdrop = Rect(aw, ah, radius=0, fill=scrim, pos=(aw / 2, ah / 2), opacity=scrim_opacity,
                                 name=f"{self.name} Backdrop")
            self.add(self.backdrop)
        self.scrim_opacity = scrim_opacity
        x0 = (aw - w) / 2
        self.sheet = Group(name=f"{self.name} Sheet", pos=(x0, ah - h))
        bg = Rect(w, h + r, radius=r, fill=fill, pos=(w / 2, (h + r) / 2), name=f"{self.name} Surface")
        bg.fx.append(DropShadow(0, -6, 40, "#000000", 0.18))
        self.sheet.add(bg)
        top = 0.0
        if handle:
            hw = min(w * 0.12, 120.0)
            self.sheet.add(Rect(hw, 10, radius=5, fill="muted@0.45", pos=(w / 2, 22), name=f"{self.name} Handle"))
            top = 44.0
        self.body = Group(name=f"{self.name} Body", pos=(0, top))
        self.sheet.add(self.body)
        self.add(self.sheet)
        self.w, self.h, self.area, self._rest_y = w, h, (ax, ay, aw, ah), ah - h
        self._open_dur = UI_TIMING["drawer"]

    def open(self, t, dur=UI_TIMING["drawer"], ease="drawer"):
        x, y = self.sheet.position.rest()
        self.sheet.position.key(t, (x, y + self.h)).key(t + dur, (x, y), ease)
        # hidden (not only clipped) while closed: QA reads what is visible, not what is clipped
        self.sheet.opacity.key(t - 1e-3, 0.0).key(t, 1.0, "hold")
        if self.backdrop is not None:
            _fade(self.backdrop, t, dur, 0.0, self.scrim_opacity, ease)
        self._open_dur = dur
        _record(self, t, t + dur, "enter")
        return self

    def close(self, t, dur=None, ease="drawer"):
        dur = dur if dur is not None else self._open_dur * EXIT_K
        x, y = self.sheet.position.rest()
        self.sheet.position.key(t, self.sheet.position.base_at(t)).key(t + dur, (x, y + self.h), ease)
        self.sheet.opacity.key(t + dur, 1.0).key(t + dur + 1e-3, 0.0, "hold")
        if self.backdrop is not None:
            _fade(self.backdrop, t, dur, self.backdrop.opacity.base_at(t), 0.0, ease)
        _record(self, t, t + dur, "exit")
        return self


def _set_height(c, t, dur, h0, h1, ease):
    """Animate a container's height from h0 to h1 with its top edge fixed: a Window (frame and
    body clip), a Card (its bg) or a Rect."""
    if isinstance(c, Window):
        w = c.w
        c.frame.size.key(t, (w, h0)).key(t + dur, (w, h1), ease)
        c.frame.position.key(t, (w / 2, h0 / 2)).key(t + dur, (w / 2, h1 / 2), ease)
        c.body.clip.key(t, (0, 0, w, h0 - c.bar_h)).key(t + dur, (0, 0, w, h1 - c.bar_h), ease)
        c.h = h1
        return True
    rect = c.bg if isinstance(getattr(c, "bg", None), Rect) else (c if isinstance(c, Rect) else None)
    if rect is None:
        return False
    w, hc = rect.size.base_at(t)
    x, y = rect.position.base_at(t)
    top = y - hc / 2                       # the top edge stays where it is now
    rect.size.key(t, (w, h0)).key(t + dur, (w, h1), ease)
    rect.position.key(t, (x, top + h0 / 2)).key(t + dur, (x, top + h1 / 2), ease)
    if hasattr(c, "h"):
        c.h = h1
    return True


def swap_views(t, old, new, h_from=None, h_to=None, container=None, blur=2.0, s0=UI_SCALE["swap"],
               ease="out_quint", height_ease="out_quart"):
    """One view replaces another inside the same container (a Window body, a Card, a Phone
    screen): the old content fades out in 0.09 s; the new one starts a frame before it is gone,
    scales 0.96 -> 1 around its centre with a fade; a `blur` px (real px at the final size) blur
    on both masks the crossfade. Duration: clamp(0.15, |h_to - h_from| / 500, 0.27) s when the
    heights are given, else 0.2 s; with `container` its height eases h_from -> h_to (out_quart)
    over the same time. old / new: a layer or a list of layers (both already added).
    Returns the swap duration."""
    olds = old if isinstance(old, (list, tuple)) else [old]
    news = new if isinstance(new, (list, tuple)) else [new]
    if h_from is not None and h_to is not None:
        d = min(0.27, max(0.15, abs(h_to - h_from) / 500.0))
    else:
        d = UI_TIMING["swap"]
    out_d = min(UI_TIMING["swap_out"], d)
    fps = getattr(CURRENT.get("project"), "fps", 30) or 30
    t_new = t + max(0.0, out_d - 1.0 / fps)
    sig = max(0.0, blur) / 2.0                 # Blur takes legacy half-px values (api.md 10)
    for l in olds:
        _fade(l, t, out_d, l.opacity.base_at(t), 0.0, "out_cubic")
        if sig > 0:
            b = Blur(0.0)
            b.sigma.key(t, 0.0).key(t + out_d, sig, "out_quad")
            l.fx.append(b)
    for l in news:
        b = l.local_bounds(t_new + d)
        if b is not None and s0 != 1.0:
            _pivot(l, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
        _scale_in(l, t_new, d, s0, ease)
        if sig > 0:
            bl = Blur(0.0)
            bl.sigma.key(t_new, sig).key(t_new + d * 0.5, 0.0, "out_cubic")
            l.fx.append(bl)
    if container is not None and h_from is not None and h_to is not None:
        if not _set_height(container, t, d, float(h_from), float(h_to), height_ease):
            raise TypeError(f"swap_views(): can't resize '{container.name}' (a Window, a Card or a Rect)")
    return d


class Avatar(Group):
    kind = "avatar"

    def __init__(self, initials, size=96, fill="accent", text_color="bg", **kw):
        super().__init__(**kw)
        self.add(Ellipse(size, fill=fill, name="Avatar BG"))
        self.add(Text(initials, size=size * 0.38, weight=700, color=text_color, anchor="center", role="decor", src="decor"))
