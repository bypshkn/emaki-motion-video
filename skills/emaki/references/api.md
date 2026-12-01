# Engine API (for writing video.py)

`from engine import *` gives everything below. `build()` must return a `Project`.
Units: final-resolution pixels (1080 on the short side). Times: seconds from the scene start
(overlay layers use project time). Colors: palette role (`"accent"`), `"role@0.5"` (alpha),
`"#RRGGBB"`, or RGB tuples.

## Contents
1. Project, scenes, time grid
2. Layers: common transform + animation helpers
3. Text (reveals, typewriter, scramble, highlight, counters, dynamic text, text on path)
4. Shapes, fills, masks, blend modes
5. Groups, repeaters, grids, layout
6. Data: CSV/JSON, Counter, BarChart, LineChart, Donut
7. UI kit (product interfaces as vectors)
8. Camera and parallax
8b. Space: the set (floor, haze, beams, dust, reflection) and camera setups
9. Transitions
10. Effects (per layer and global), motion blur
10b. Light, material, focus
11. Sound events
12. Particles, images, SVG
13. Writing a new primitive (engine_ext)

## Changed 2026-11-24

These defaults changed. A film approved before that date keeps its old defaults with one line in
its design.yaml: `compat: "2026-11-22"` (top level, or
`motion: {compat: "2026-11-22"}`; any date before 2026-11-24 does the same). Use it only to
re-render an approved film unchanged; QA still reports what the old defaults do. Values written
in the film (an explicit `stagger: 0.04`, `pop_in(t, frm=0)`) never change.

| default | before (compat) | now |
|---|---|---|
| `pop_in(t)` start scale | 0.0 | `frm=0.85` |
| `pop_out(t)` | to 0, `in_back`, no fade, `short` duration | to 0.85 with a fade, `in_cubic`, 0.7 x `medium` (pop_in's duration) |
| text `reveal` / `unreveal` modes `scale`, `pop` | `s0=0` | `s0=0.85` / `0.6` |
| `Button.press(t)` | 0.94 in 0.08 s, back in 0.22 s `out_back` | 0.95 in 0.07 s, back in 0.14 s `out_quint` |
| `Cursor.click(t)` | dip from t - 0.02 to 0.86 at t + 0.06, back at t + 0.25 `out_back` | from t, 0.07 s down, 0.14 s back `out_quint`; `target=` presses on the same frame |
| design.yaml `motion.stagger` when missing | 0.04 x tempo, equal steps | `[0.04 x tempo, out_cubic]` |
| `Grid(step=)`, `order_delays(step=)` | 0.05, equal steps | `(0.05, "out_cubic")` |

Also new that day (no compat needed): `Toast.open(t)` / `close(t)` (a Toast had no motion
before), `Menu`, `Tooltip`, `Modal`, `Drawer`, `swap_views`, `locate`, springs by bounce, eased
staggers; the template and the style cards write `stagger: [step, out_cubic]`.
`layer.show(start, end)` is unchanged: the visibility window of every layer, components included.

## Changed 2026-11-25

Camera zoom moves (`glide`, `travel`, `push`, `frame_on`, eased `cut` / `shot`) run in log scale:
equal ratios in equal times, so a big push no longer crawls at its end and a pull-back no longer
rushes. Small zooms (1.0 -> 1.06) look the same. A film approved before that date:
`compat: "2026-11-24"` (or any earlier date) keeps zoom by value. New, no compat needed:
`Flood`, `through_letter`, `zoom_about`, `log_ease` (section 9).

## Changed 2026-11-27

Camera auto blur on a fast push, roll or orbit: the frame edges move radially, and the blur along
the pan does not cover that, so the sub-frames now follow that movement (2.5 px apart, up to 32)
instead of stopping at 10. Before, type on a fast push showed as a staircase of copies 8-10 px
apart. A film approved before that date: `compat: "2026-11-26"` (or earlier) keeps the old count.

## Changed 2026-12-01 (no compat needed)

**Words, not seconds.** `P.words` reads `data/words.json` and `data/voice_phrases.json`:
```python
W = P.words
t = W.t("got", phrase=12, n=2)         # the 2nd "got" of phrase 12 (numbered as mv.py tts prints)
t = W.t("over", after=W.t("and", phrase=4))
W.start(12), W.end(12), W.t1("last", phrase=13)
Ws = W.shift(1.2)                      # times for a scene that starts at 1.2 s
```
Words of one or two letters match exactly ("A" never finds "app."); a miss raises KeyError with the
phrase's words. QA `literal_times` warns when video.py writes more than 15 times as seconds: they
do not follow a new take, speaker or pause.

**Hand marks and print stamps** (`engine/layers/pen.py`):
```python
pen_stroke(s, [(x, y), ...], t, dur, width=10, color="accent", nib=True, smooth=0.5)   # P = overlay
print_stamp(s, "SHIPPED", 230, (x, y), t, plate="accent", offset=(9, 6))               # big words only
```
**Counter steps:** `Counter(0, 120, t0, dur=1.0, step=0.17)` changes the digits every 5 frames; a
number rolling on every frame flickers.

**Recorded sounds:** `s.sfx(t, "file", path="assets/sfx/stamp.mp3", seg=(0.5, 0.6), hit=0.55,
rate=0.9, gain_db=-4)` (sound.md; every file needs its row in licenses/assets.yaml).

**The overlay can start later:** with an intro scene before the main one, `P.overlay.offset = 1.2`
shifts every overlay layer (QA reads the shift too). `P.blur_window` stays in project seconds.

**Hits count cuts:** QA `dynamics` counts a hard cut between flat fields as a hit (it measured 0
before). A voice-led film with planned freezes declares its real cadence in `dynamics.hit_interval`
(one voice-led brand film: 2.5 s).

**Late binding.** A lambda reads names when the frame is drawn, not when it was written:
```python
fill.position.drive(lambda t: (ox + fill.size.at(t)[0] / 2, oy))              # wrong: ox of the LAST scene
fill.position.drive(lambda t, f=fill, x0=ox, y0=oy: (x0 + f.size.at(t)[0] / 2, y0))   # right
```

---

## 1. Project, scenes, time grid

```python
P = Project("design.yaml")             # size/fps from design.format (aspect, fps); duration = end of last scene
D = P.design                           # palette, type scale, grid, motion, fx, sound
W, H = P.W, P.H
x0, y0, x1, y1 = D.safe()              # 8% safe area (QA FAIL outside); D.safe(strict=True) adds platform UI zones
s = P.scene("hook", dur=3.2, transition=None, energy=0.4, notes="", bg="bg")   # bg: role/hex or a Background layer
P.scene("next", dur=4.0, transition=Push(0.6, "left"))   # starts at prev.end - transition.dur (overlap)
P.add_overlay(layer)                   # above all scenes, PROJECT time (HUD, logo bug, progress bar)
P.keyframes = [(abs_t, "caption"), ...]   # storyboard contact sheet moments
P.meta["name"] = "Client promo"
```
Beat grid (from `sound.bpm`, `sound.beat_offset`): `P.beat(n)`, `P.bar(n)` (absolute seconds),
`P.snap(t, div=2)` (nearest 8th), `s.beat(n)` (scene-local). Make scene durations whole bars
(`dur=P.bar(2)`) and put accents on beats; QA fails accents off the grid by more than one frame.
`scene.energy` (0..1) drives the music arrangement for that scene.

Design helpers: `D.size("display")` px for a type role, `D.col(i, span)` -> (x, width) on the grid,
`D.x(i)`, `D.rows(n)`, `D.margin`, `D.gutter`, `D.radius`, `D.stroke`, `D.center`,
`D.motion.durations["medium"]`, `D.motion.easing["enter"]`, `D.motion.stagger` (a number, or
`[step, ease]` in design.yaml; without the key `[0.04 x tempo, out_cubic]`: see Stagger in
section 2).

## 2. Layers: transform + helpers

Every layer accepts: `name, pos=(x,y), anchor=(ax,ay) or "tl|tc|tr|cl|center|cr|bl|bc|br", scale,
rotation (deg), opacity (0..1), depth (px, camera parallax), blend ("normal", "multiply", "screen",
"overlay", "add", "difference", ...), start, end (visibility, scene s), fx=[...], clip=(x,y,w,h)`.
Transform order is After Effects': translate(pos) * rotate * scale * translate(-anchor).

Animatable properties are `Prop`s: `layer.position`, `.scale` (sx, sy), `.rotation`, `.opacity`,
`.anchor`, `.depth`, and type-specific ones (`rect.size`, `shape.trim_end`, ...).
```python
p.key(t, value, ease=None)     # ease shapes the segment ARRIVING at this key
p.wiggle(freq=2, amp=10)       # additive smooth noise (AE: wiggle)
p.drive(lambda t: ..., ae_expr=None)   # procedural; AE uses ae_expr or bakes
```
Easing specs: `linear`, `hold`, `in_/out_/in_out_` + `sine|quad|cubic|quart|quint|expo|circ|back`,
`back_out(2.2)`, `bezier(.2,.8,.2,1)`, `ui_in_out` (0.77, 0, 0.175, 1: slow start, long soft
landing, for UI moves between two rests), `drawer` (0.32, 0.72, 0, 1: bottom sheets; credit:
Ionic), `spring(bounce=0.2)`, `spring:ui|soft|playful`, `elastic_out(1,.3)`, `bounce_out`,
`steps(4)`. Emil Kowalski's strong ease-out (0.23, 1, 0.32, 1) is our `out_quint`. Defaults come
from `design.motion.easing` (enter / exit / move / emphasis / transition). Animation is never
linear by default.

Springs: write them by bounce. `spring(bounce=b)` has damping ratio 1 - b (b from 0 to 0.9; 0 =
critically damped, no overshoot). Presets: `spring:ui` (0, no overshoot), `spring:soft` (0.15,
0.4 % overshoot), `spring:playful` (0.3, 4.7 %); bounce 0.2 gives 1.4 %, 0.5 gives 16 %. A spring
key is time-normalised: the curve is stretched over the key's duration, so the duration sets the
speed and only the damping ratio sets the shape; the move looks finished at about 40-55 % of the
key (the rest is a 0.1 % settle). Stiffness and mass on their own do nothing: `spring(170,26)`
and `spring(680,52)` are the same curve. The old forms still work, with what they really do:
`spring` / `spring(170,26)` no overshoot, `spring:snappy` 4.7 %, `spring:stiff` 5.1 %,
`spring:gentle` 7.4 %, `spring:wobbly` 21 % (above the 15 % cap even for a playful viral reel:
use `spring(bounce=0.4)`), `spring:slow` no overshoot and
not slower (overdamped, a long tail).
Overshoot policy: interface components never bounce by default (`out_quint` / `spring:ui`).
`release="out_back"` or `"spring:playful"` (<= 5 %) only in a playful viral reel. Premium
motion: 0 overshoot; playful viral graphics: 5-15 %.

Stagger: wherever the engine takes a `stagger` (text reveals, `Repeater`, `Grid(step=...)`,
`BarChart`, design.yaml `motion.stagger`), a number is an equal step, and `(step, "ease")` keeps
the same total ((n - 1) x step) but spreads the starts along the ease, so the gaps are not equal:
`(0.06, "out_cubic")` shrinks them towards the end, `"in_cubic"` grows them. Use an ease without
overshoot. The defaults are eased: design.yaml `stagger: [0.04, out_cubic]` (the template and the
style cards; the same without the key) and `Grid(step=(0.05, "out_cubic"))`; a plain number gives
equal steps, the metronome QA `choreography` warns about. `D.motion.stagger` still reads as 0.04
in arithmetic (equal steps), the engine's own helpers keep the ease, so in your own loops over
elements use the delays, not `i * step`:
`ds = stagger_delays(D.motion.stagger, len(cards)); for i, c in enumerate(cards): c.fade_in(t + ds[i])`.

Helpers (return the layer, chainable; dur/ease default from design.motion):
`fade_in(t)`, `fade_out(t)`, `slide_in(t, "up|down|left|right", dist)`, `slide_out(...)`,
`move_from(t, (dx,dy))`, `move_to(t, (dx,dy))`, `move(t, (x,y))`, `pop_in(t, frm=0.85)`,
`pop_out(t, to=0.85)`, `scale_from(t, s0)`, `scale_to(t, s1)`, `rotate_from(t, deg)`,
`blur_in(t, sigma)`, `enter(t, "rise|drop|left|right|fade|pop|blur|scale")`,
`exit(t, "fade|rise|drop|left|right|pop")`, `show(start, end)` (the visibility window, scene s;
UI overlays animate with `open(t)` / `close(t)`), `add_fx(...)`,
`matte(layer, "alpha|alpha_inv|luma|luma_inv")`, `tween("opacity", t, dur, a, b, ease)`.
Nothing enters from scale 0: `pop_in` grows from 0.85 of the size with a 0.15 s fade over the
`medium` duration; `pop_out` shrinks to 0.85 while it fades out, ease `in_cubic`, in 0.7 x that
duration (an exit takes 65-75 % of its entrance). `pop_out(t, to=0.0)` collapses to a point
without the fade: the dot that becomes the next lead (QA `scale_zero` never flags exits). Entrances
from under 0.6 of the size on both axes WARN in QA `scale_zero`, also a re-entry after an exit to
zero; a draw-on along one axis (an underline or a bar growing from `(0, 1)`) is not flagged.
`allow("static" | "offframe" | "overlap" | "oblique" | "scale_zero" | "ui_timing", why="...")`
declares an intentional exception QA accepts and lists: an element that enters and sits on
purpose, copy cropped by the frame on purpose, copy that overprints or sits under other layers on
purpose, a layer held at an angle on purpose, an entrance from under 0.6 of the size on purpose
(a dot growing into the next shape), a UI component slower than the product on purpose (a hero
window that is the shot). `why` is required.

## 3. Text

```python
t = s.add(Text("Кожна *розмова*\nпочинається з нуля.", style="display", pos=(x0, 600),
               max_width=x1 - x0, align="left", anchor="tl", role="copy", src="brief"))
```
- `style` = type role from design.yaml (family, weight, size/step, tracking, line_height, case,
  features). Override per layer: `size, color, font, weight, italic, tracking, line_height, case`.
- Markup: `*accent*`, `**bold**`, `[word](role_or_hex)`, `\n`. Markup is stripped for QA.
- `anchor` uses the optical box: top = cap height of line 1, bottom = last baseline.
- `t.width`, `t.height`, `t.plain`, `t.L.lines` for layout math. Words wider than `max_width`
  fail QA (overflow). Missing glyphs fail QA.
- `role="copy"` gets reading-time, contrast, safe-area and occlusion checks; `role="decor"` (HUD,
  timecodes, watermarks) only safe-area of the frame. `src="brief"` must match brief.yaml texts
  verbatim; anything you write yourself is `src="invented"` and is listed as [DEMO COPY].

Per-unit reveals (unit = `by="char"|"word"|"line"`, `order="forward|reverse|center|edges|random"`):
```python
t.reveal(0.3, "rise", by="word", dur=None, stagger=None, ease=None, dist=40)
# modes: fade | rise | drop | left | right | scale (s0=0.85) | pop (s0=0.6) | blur (sigma)
#        | rotate (deg) | spread (k) | mask (lines slide up from under a clip, depth)
# stagger: a number (equal gaps) or (step, "out_cubic") (gaps shrink towards the end)
# scale / pop started from s0=0 before 2026-11-24; pop keeps 0.6 for kinetic slams
t.unreveal(2.6, "fade", by="line")        # same modes, reversed
t.typewriter(0.5, cps=22, scramble=3, cursor=True, cursor_until=3.0, cursor_shape="block|bar|underscore", sound="type")
t.scramble(0.2, dur=0.8, order="random")  # chars cycle random glyphs and settle
t.draw_outline(0.2, dur=1.2)              # outlines draw on, then fill (AE: baked)
t.highlight((2, 3), 1.0, dur=0.45, color="accent")   # marker behind words 2..3
t.animate_color(1.5, "accent")
```
Other text layers: `Counter(a, b, t0, dur, ease, decimals, sep, dec, prefix, suffix, style, sound="tick")` (sep/dec default to the project language: "1,284.5" in English, "1 284,5" otherwise)
(tabular figures on); `DynamicText(fn, sample, style=..., ae_expr=None)` for clocks/timecodes;
`TextOnPath("text", "M 0 0 Q ...", style, offset=Prop)`.

## 4. Shapes, fills, masks

Shapes are centred on their position like AE shape layers (except PathShape: raw coords).
```python
Rect(w, h, radius=None, fill="accent", stroke=None, stroke_width=None, cap="round", join="round", dash=(on, off))
Ellipse(w, h=None, ...); Polygon(sides, radius); Star(points, outer, inner); Arc(radius, start, sweep)  # 0deg = 12 o'clock
Line(p0, p1, stroke="text"); PathShape("M10 10 C ...", fill=None, stroke="accent")  # or points list + smooth=0..1
Morph([path_a, path_b, ...]).morph_to(t, index, dur, ease)
rect.grow(t, axis="x", origin="start")         # bar growth
shape.draw_on(t, dur) / shape.draw_off(t)      # stroke trim (trim_start/trim_end/trim_offset Props)
```
Fills: colour spec, `Linear(p0, p1, [(0, "accent"), (1, "bg")])`, `Radial(center, r, stops)`,
`Conic(center, stops, angle)`, `Noise(freq, octaves, c0, c1, drift)`, `Pattern("dots|lines|grid|checker|diagonal", spacing, size, c, move)`.
Full-frame: `Background(fill)` (use as `scene(bg=Background(...))` or add as first layer).
Masks: `layer.clip = Prop((x, y, w, h))` (animatable rect clip in local coords);
`target.matte(matte_layer, "alpha")` - the matte is drawn only as a matte (AE track matte).

## 5. Groups, repeaters, layout

`Group(*children, pos, offset=0.0)` - children in group-local coords; `offset` delays all child
animation (AE precomp). `g.add(...)`, `g.walk()`.
`Repeater(factory(i) -> Layer, count, offset=(dx,dy), rotate, scale, opacity_end, stagger)`;
`stagger=(0.06, "out_cubic")` spreads the copies' delays along the ease.
`Grid(rows, cols, (cw, ch), factory(i, j, k, delay, (x, y)) -> Layer, gap, order="row|col|diagonal|center|edges|random", step)`;
`step` takes the same tuple, default `(0.05, "out_cubic")` (with `order="center"` the ease runs
over the distance from the centre).
`vstack([layers], x, y, gap, align)` / `hstack(...)` set positions from measured bounds.

## 6. Data

```python
rows = load_csv("data/metrics.csv")        # numbers converted; ; , or tab delimiters
data = [(r["month"], r["revenue"]) for r in rows]
s.add(BarChart(data, w=800, h=520, t0=0.4, pos=(x0, 300), highlight=[len(data) - 1], suffix=" %",
               orientation="v", values=True, labels=True, stagger=None, ease=None))   # stagger: number or (step, "ease")
s.add(LineChart([v for _, v in data], 800, 420, t0=0.3, labels=[m for m, _ in data], area=True, tip=True, dots=False))
s.add(Donut([40, 30, 30], radius=180, thickness=44, t0=0.5, colors=["accent", "accent_2", "muted"]))
s.add(Counter(0, 1284500, t0=0.5, dur=1.6, style="display", suffix=" ₴", sound="tick"))
nice_max(v); fmt_number(v, decimals=0, sep=" ", dec=",")
```
Charts are groups of plain shapes/text, so they export natively to AE. Always show the source
of the numbers on screen (caption) when the brief provides it.

## 7. UI kit

`Card(w, h, fill="surface", radius, shadow="soft")` (children: top-left origin; `shadow="soft"` =
SoftShadow, `True` = the old single drop shadow, `False` = none),
`Window(w, h, url)` (put content into `.body`), `Phone(w, h)` (content into `.screen`, size
`.sw` x `.sh`), `Chip(label)`, `Toggle(w).switch(t)`, `Input(w, placeholder).type(t, "text")`,
`Avatar("AB")`, `Icon(name, size, color)` with names in `ICONS` (check, plus, arrow_right, play,
search, bell, heart, star, user, lock, bolt, chart, calendar, chat, mail, home, gear, pin, globe,
sparkle, ...). Take sizes, radii and colours from the brand source; anything invented is a
[DESIGN DECISION - not in source docs].

Motion of the components follows real products (Emil Kowalski's animation skills): short,
ease-out, from 0.95-0.97 of the size, never from 0; exits ease out at 70 % of the entrance. The
defaults below are the numbers; `UI_TIMING` / `UI_SCALE` hold them. Every overlay enters with
`open(t)` and leaves with `close(t)`; `show(start, end)` stays the plain visibility window.
Interface components never bounce by default (`out_quint` / `spring:ui`). `release="out_back"` or
`"spring:playful"` (<= 5 %) only in a playful viral reel. In a demo film (brief.yaml
`type: demo`) QA `ui_timing` warns when a component enters slower than 0.3 s (0.5 s for Modal,
Drawer, Toast), a position-only slide-in (`move_from`) included.
```python
btn = Button("Export").press(t, depth=0.95, release="out_quint")  # down 0.07 s, back 0.14 s, no bounce
cur = s.add(Cursor(pos=(x, y)))                    # add it last: drawn above everything
cur.move(t0, locate(s, btn, t), 0.5, "ui_in_out").click(t, target=btn)   # press lands on the click frame
toast.open(t, edge="bottom", dur=0.4)              # in from its edge by its height + 24 px, out_quint;
                                                   # stays max(2.0, 1.0 + 0.4 s per word of title + body),
                                                   # leaves to the same edge in 0.28 s
toast.open(t, hold=None); toast.close(t2)          # stays until close(); hold=3.0: a number of seconds
menu = Menu([("chart", "Export as PNG"), "Send", "-", ("lock", "Share")], pos=(x, y), origin="tr")
menu.open(t)                                       # 0.95 -> 1 + fade, 0.2 s, out_quint, grows from `pos`
menu.hover(t, 1); menu.close(t)                    # row highlight; close 0.14 s; menu.item_pos(i) aims
tip = Tooltip("Smart summary", pos=(x, y), side="left").open(t, hold=1.5)   # 0.97 -> 1, 0.125 s;
                                                   # hold=None + tip.close(t2) to choose the exit
modal = Modal(title="Delete draft?", body="...", actions=("Cancel", "Delete"), area=(0, 0, ph.sw, ph.sh))
modal.open(t); modal.close(t)                      # card 0.96 -> 1 + backdrop, same 0.25 s; .buttons
drawer = Drawer(380, area=(0, 0, ph.sw, ph.sh))    # content into drawer.body
drawer.open(t); drawer.close(t)                    # from 100 % of its height, 0.5 s, `drawer` curve
swap_views(t, old, new, h_from=300, h_to=420, container=card)   # one view replaces another
```
- `Button.press(t, depth=0.95, release="out_quint", down=0.07, up=0.14)`: no overshoot. Interface
  components never bounce by default (`out_quint` / `spring:ui`); `release="out_back"` or
  `"spring:playful"` (<= 5 %) only in a playful viral reel. Before 2026-11-24: 0.94 and an
  `out_back` release over 0.22 s (`compat: "2026-11-22"`).
- `Cursor.click(t, target=None, dip=0.86, release="out_quint")`: the arrow dips in 0.07 s and
  returns in 0.14 s with no overshoot (the same policy as `press`); a `target` with `press()` is
  pressed at the same t (keep both in the same time base: no Group offset between them). The
  ripple is a decor ring.
- `Toast.open(t, hold="auto", edge="bottom|top|left|right", dur=0.4, margin=24)` and
  `Toast.close(t)`: `hold="auto"` is `toast.read_hold()`, max(2.0, 1.0 + 0.4 x words of title +
  body), so the body can be read; a number holds that long; `None` stays until `close(t)`.
- `Tooltip.open(t, hold=1.5, dur=0.125, s0=0.97)` and `Tooltip.close(t)`.
- `Menu(items, pos, origin="tl|tc|tr|bl|bc|br", w, style)`: `pos` is the trigger edge it grows
  from (below a button: its bottom corner + 8 px; "bl"/"br" open upwards). Items: "Label",
  ("icon", "Label"), "-" separator.
- `Tooltip(text, pos, side="top|bottom|left|right", gap=10)`: `pos` is the point it points at;
  it grows from its arrow tip.
- `Modal(w, h, title, body, actions, area, scrim_opacity=0.45, button_style)` and
  `Drawer(h, w, area, handle=True, scrim=...)`: `area` (x, y, w, h) is what the backdrop covers in
  the parent's coords (default the whole frame; in a phone add them to `ph.screen` with
  `area=(0, 0, ph.sw, ph.sh)`). The last action is the primary button. The drawer clips to its
  area and is hidden while closed.
- `swap_views(t, old, new, h_from, h_to, container, blur=2)`: the old view fades out in 0.09 s,
  the new one starts a frame before it is gone and scales 0.96 -> 1 around its centre with a fade
  (out_quint); 2 px blur on both masks the crossfade. Duration clamp(0.15, |h_to - h_from| / 500,
  0.27) s, 0.2 s without heights; `container` (a Window, a Card or a Rect) eases its height over the
  same time (out_quart), top edge fixed. `old` / `new`: a layer or a list. Returns the duration.
- `locate(root, layer, t, point=(0, 0))`: where a nested layer is in `root`'s coords (root = the
  scene: scene px), to aim the cursor at a button inside a phone.
- Every component records its moves in `.ui_moves` (enter / exit / press) for QA.
The full example: `tests/ui_demo/video.py`.

## 8. Camera

Each scene has `s.camera` with `pos` (x, y), `zoom`, `rotation`, `rx`, `ry` Props. Move it like an
operator (motion.md section 2): `glide(t0, t1, dx, dy, zoom, rotate, ease)` one-way move inside a
shot; `travel(t, to=(x, y), zoom, dur, ease)` to another place on a big canvas; `follow(layer_or_fn,
t0, t1, lag, offset, axes)` smooth tracking (baked to keys); `frame_on(t, (x0, y0, x1, y1), margin)`
re-frame to a box. Effects for a specific beat only: `punch(t)`, `snap(t, dx, dy)`, `shake(t0, t1)`.
`drift()` is a very slow float (period clamped to >= 16 s). QA `camera` warns on wobble.
Give layers `depth` (px; + is farther) for parallax: scale = focal * lens / (focal/zoom + depth), the
same projection as an AE one-node camera. With a camera, layers draw back-to-front by depth
(backgrounds first, then floors, then far to near). A layer partly behind the lens is clipped at
the near plane, not dropped, so the camera can fly past or through it.
Cinematography (motion.md 2b): `zoom` is the camera distance (a change of zoom is a dolly with
real parallax), `lens` the focal-length multiplier at that distance, `rx` the tilt (+ = high
angle, the camera above looking down), `ry` the arc (+ = the camera swings to the subject's
right), `rotation` the roll. The camera orbits a point on the stage plane (depth 0). Keep `rx`
and `ry` within 15 degrees (head-on): flat layers seen from the side read as PowerPoint 3D and
QA `oblique` fails them.
```python
cam = s.camera
cam.shot(0.0, box_or_layer, "wide", angle="high")                  # a setup: size, angle, side (dur=0: cut)
cam.shot(4.4, hero, "close", angle="low", side="slight")           # hard cut on the beat
cam.shot(6.0, hero, "medium", dur=0.8, lens=1.0)                   # the same as an eased move; reset the lens
cam.cut(t, pos=(x, y), zoom=1.4, rx=8, ry=-6, rotation=0, lens=1.0)     # absolute setup values
cam.dolly(t0, t1, 600)            # move 600 px closer (negative: pull back)
cam.orbit(t0, t1, ry=10)          # a small arc (<= 12 deg): the planes slide against each other
cam.crane(t0, t1, dy=-200, tilt=8)    # rise and look down a little; dy > 0, tilt < 0: drop lower
cam.dolly_zoom(t0, t1, k=1.6)     # vertigo: the subject keeps its size, the set stretches
cam.project(t, x, y, z)           # world point -> (screen x, screen y, distance)
layer.face_camera()               # billboard: keeps facing the camera
```
Sizes: extreme_wide, wide, full, medium, close, extreme_close (or a number: how much of the
frame the subject fills; a layer subject's depth is taken into account). Angles: eye, high (10),
low (-8). Sides: front, slight (8), "-slight". Cuts are recorded in `cam.cuts`: motion blur
never blends two setups, QA counts them as hits. Write the camera in time order: a cut ends the
move that runs through it.

## 8b. Space: the set

```python
FY = 700                                                     # world height of the floor (y grows down)
s.add(Background(Radial((W/2, H*0.38), W*0.9, [(0, "#141821"), (1, "bg")])))
s.haze("bg", near=700, far=7000, amount=0.85)                # far layers fade into the air
fl = s.add(Floor(FY, near="surface", bays=520))              # default: 20000 px, near edge behind the camera
fl.pool(560, 900, 900, "accent", 0.4, squash=0.8)            # pool of light at world (x, z); returns a Prop
s.add(LightBeam(length=FY + 420, width=1100, color_="accent", intensity=0.18, pos=(560, -420), depth=900))
hero = s.add(Text("ГЛИБИНА", style="display", size=430, anchor="bc", pos=(W/2, FY)))   # stands on the floor
s.add(Reflection(hero, FY, opacity=0.2, blur=5))             # the hero only
dust(s, (W/2, 360, 1200), size=(4200, 1500, 5200), n=110)   # motes behind and in front of the subject
cam.dof(aperture=9, focus=0)                                 # dust and the foreground open into bokeh
```
- `Floor(y, z=3000, size=(20000, 20000), near, far=None, horizon, lines, bays, line_color)`:
  ground plane at world height y; fades out towards the horizon and dissolves at the projected
  horizon line (`soft_horizon`), so it never ends on a hard edge. Drawn after the backgrounds,
  clipped at the lens. `pool(x, z, r, color_, intensity, squash)`.
- `s.haze(color_, near, far, amount)`: atmospheric perspective by layer depth.
- `LightBeam(length, width, top, color_, intensity, softness, source)`: a lamp at `pos`, the beam
  down its local y.
- `Reflection(layer, floor_y, opacity, blur, fade)`: a top-level layer mirrored in the floor.
- `Motes(center, size, n, radius, color_, alpha, drift, twinkle)` / `dust(s, ...)`: dust in screen
  space through the camera, each mote at its own depth (bokeh with dof).
- Draw order in a camera scene: the backgrounds added first, then floors, then far to near,
  then `on_top` layers (`Flash` sets it).
The full example: `tests/space_demo/video.py`.

## 9. Transitions (scene-to-scene, `transition=` on the incoming scene)

`Cut()`, `Fade(dur)`, `Dip(dur, color_)`, `Push(dur, direction)`, `Slide(dur, direction, parallax)`,
`Wipe(dur, direction, softness)`, `Iris(dur, center)`, `Zoom(dur, amount)`, `BlurDissolve(dur, sigma)`,
`ShapeWipe(dur, color_, angle, direction)`, `Glitch(dur, amount)`. All take `ease=` and `sound=`
(default whoosh/swish/glitch where it fits; `sound=None` to mute). Glitch pulses the global glitch
fx track.

Hand-offs inside one scene (prefer them to scene transitions; worked example `tests/handoff_demo`):
```python
Flood(s, t, frm=btn, to=head, grow=0.3, hold=None, shrink=0.25, carry=[label])
# frm/to: a layer (nested is fine) or a box. The object floods past the far corner in `grow`
# (0.3-0.35 s; 0.1 s reads as a flash), holds under a beat (default half a beat), contracts into
# `to`. A pill or dot stays round. `carry`: words that ride with it. Swap the scene under the hold.
push, win = through_letter(s, t, word, inside=next_group, letter="O", mode="counter", dur=0.6, bg="accent_2")
# `inside` (not added yet) opens inside the letters of `word`; the push goes through the
# letter until the window fills the frame. mode="glyph": every letter is a window, the push goes
# into the thickest ink; "counter": the hole of the letter (O, A, B, D). with_=[...] zooms
# other old layers along.
zoom_about(layer, t, dur, point, k)      # scale about a scene point in log scale; log_ease(ease, ratio)
```
QA treats both as designed hits (no flicker or jump warnings over them).

## 10. Effects

Per layer (native in AE): `Blur(sigma)`, `DropShadow(dx, dy, sigma, color, opacity)`,
`Glow(sigma, color, strength)`; their params are Props (animatable). Units: these four (and
`Smear`, the blur transitions, text `blur` reveals) take legacy half-px values: the result at the
final size is 2x the number (`Blur(10)` = 20 px). Every render size (preview, still, final)
shows the same picture.
`SoftShadow(elev, color, opacity)`: contact + ambient shadow of a lifted object, real px; animate
`elev` for lift and land. `layer.sheen(t, dur, angle, width, strength, color_)`: a band of light
sweeps across the layer's own pixels (one per object, on its key moment).
`layer.on_twos(fps=12)`: the layer animates at 12 fps (hand-made accent; one element, not the film).
Global post fx come from `design.yaml fx.enabled` and run after downscale:
`grade` (contrast, saturation, lift, gamma, gain, temperature), `bloom` (threshold, intensity, radius),
`chroma` (amount px), `glitch` (split, slices, region, track_only), `vignette` (strength, softness),
`scanlines` (period px@1080, strength), `grain` (amount, size, luma_weighted).
Time-varying intensity: `P.fx_track("glitch").key(t, 1.0)` or `P.pulse("glitch", t, amount)`.
Motion blur: automatic for fast camera moves (`P.auto_blur`, on by default: 3-10 sub-frames only
on frames where the camera travels or orbits, nothing extra on held shots, never across a cut).
Fast moves of layers without a camera move (a logo flying in, a group scaling 6x in 0.5 s):
`P.blur_window(t0, t1, samples=12)` in project seconds renders real motion blur there (6-8
samples for a short move, 12-16 for a big pull-back; keep the window clear of hard colour
flips). A window renders samples x 4 (full supersampling), so keep windows short. QA `easing`
stops warning about strobing inside it. Sub-frames render without
supersampling (`P.mb_ss = 1`): their average already smooths the moving edges, so a blurred frame
costs about n x 1 instead of n x 4. Forced for a scene: `scene.motion_blur = {"samples": 8,
"shutter": 180}` (or `P.motion_blur`), costs samples x render time. Per-layer streak without
sub-frames: `layer.smear(k)`.

## 10b. Light, material, focus (art_direction.md 5b)

```python
kl = s.add(KeyLight(radius=1100, color_="#9DB8FF", intensity=0.3, squash=0.7, pos=(300, 160)))
kl.position.key(0, (300, 160)).key(6.0, (1500, 260), "in_out_sine")   # the light may travel
# blend: "screen" (dark grounds, default) | "soft_light" (light grounds) | "multiply" + dark colour = shadow pool
g = s.add(Glass(760, 420, radius=36, blur=26, tint="#FFFFFF", tint_alpha=0.1, rim=0.55, pos=(x, y)))
g.amount.key(0.3, 0.0).key(1.2, 1.0, "out_cubic")       # appear via amount, not opacity
card.bg.fx.append(SoftShadow(elev=36, opacity=0.4))     # Card(..., shadow=False) + SoftShadow
card.sheen(2.0, 0.9, angle=25, strength=0.6)
s.camera.dof(aperture=16, focus=0)                      # blur = 16 px per 1000 px of depth from focus
s.camera.rack_focus(3.4, 600, 0.7)                      # pull focus to depth 600
```
All values in real px at the final size. `Glass` blurs what was drawn before it in the same
layer: keep it at the top level of the scene or in groups without opacity, blend, mask or fx.
Depth of field needs layers with `depth` (the 3D path); copy sits on the focus plane while it is
read. Cost: a blurred layer costs its own area, not the frame (bounded layers), so DOF on 5-10
layers is cheap.

## 11. Sound events

```python
P.sfx(t_abs, "whoosh"); s.sfx(t_local, "impact", accent=True)    # accents must sit on the beat grid
```
Voice-over and music track come from design.yaml (`sound.voice`, `sound.track`, see sound.md).
Word times: `json.load(open(root + "/data/words.json"))` after `mv.py voice <dir>` (the user's
recording) or `mv.py tts <dir>` (generated voice: each word also has `phrase`, the phrase number;
phrase times are in `data/voice_phrases.json`), e.g.
`KineticWords([w["word"] for w in W], [w["t0"] - s.t0 for w in W], ...)`.
Kinds: whoosh, swish, riser (ends at t), downlifter, impact/hit, sub_hit, click, type, tick, blip,
pop, chime/notify, glitch, shimmer, beep, crash, kick. Params: `gain_db`, `pan`, kind-specific
(`dur`, `freq`, `size`). Layers emit events automatically: `typewriter(sound="type")`,
`Counter(sound="tick")`, `Cursor.click()`, transitions. Events are snapped to frames.

## 12. Particles, images, SVG

`Particles(emitter="point|line|rect|circle|ring", at, size_of_emitter, rate, bursts=[(t, n)], life,
speed, direction, spread, gravity, drag, size, size_end, colors, opacity=(1, 0), shape="circle|square|line|glyph:★",
turbulence, spin, seed)` - stateless, deterministic. AE: baked.
`Image("assets/logo.png", w, h, fit="contain|cover|stretch", radius)`, `Svg("assets/logo.svg", w)`.
Only the user's files from assets/ and fonts/.

## 12b. Dynamics primitives (see motion.md for when to use them)

```python
s.camera.glide(0, s.dur, dx=-40, zoom=1.06)                # held shot: one-way push/pan
s.camera.travel(t, to=(x, y), zoom=1.0, dur=0.45)          # fly to the next idea on the canvas
s.camera.follow(dot, t0, t1, lag=0.18)                     # track a moving layer or fn(t)->(x, y)
s.camera.frame_on(t, (x0, y0, x1, y1), margin=0.12)        # re-frame to a group
s.camera.push(t0, t1, 1.08); s.camera.punch(t, 0.05)       # punch/snap/shake: one beat, by brief
s.camera.rx / .ry                                          # orbit tilt Props (deg)
layer = Card(..., rx=0, ry=-20)                            # any layer can tilt in 3D (true perspective)
layer.tilt_in(t, ry=-60); layer.tilt_out(t, ry=60); layer.punch(t, 0.06); layer.echo(4, 0.03, 0.5)
layer.smear(0.01)
Text(..., fit=x1 - x0)                                     # shrink a one-liner to fit a width
txt.write_on(t, cps=10, head=True, head_color="accent", glow=1.0)   # glow=0 -> ink pen
Comet(path, t0, dur, ease, tail=0.22, head=9, stroke="accent", glow=1.0, keep=True)
GridPlane(w, h, step, stroke, scroll=(0, 140), fade=0.4, pos=(W/2, H*0.8), rx=74)   # floor
Wire3D("icosa"|"cube"|"octa"|"tetra", size, spin=(20, 35, 0), stroke)
Waveform(w, h, bars=64, mode="mirror"|"bars"|"line", stroke)      # reads out/audio/mix.wav
KineticWords(words, times, style="display", colors=[..], flashes=[..], mode="replace"|"stack",
             enter="pop"|"rise"|"mask", hold_zoom=0.06)           # group at (0, 0), scene coords
Flash(t, color_, dur=0.16)                                         # full-frame hit layer
transitions: Whip(dur, direction, blur, rotate=0, zoom=0), FlashCut(dur, color_), ScaleThrough(dur, amount)
```
With a camera active (glide, travel, follow, push, tilt, or any layer with depth/rx/ry), top-level layers are
projected through the camera and drawn far-to-near. Children of a Group stay in their parent's
plane (like a non-collapsed AE precomp).

## 13. New primitive (engine_ext)

When the brief needs something the engine lacks, write `<project>/engine_ext/<name>.py`; mv.py
imports it before video.py. Same interface as built-ins:
```python
from engine import Layer, Prop, color, skia
class Ribbon(Layer):
    kind = "ribbon"
    exportable = False          # True only if ae/export.py knows how to rebuild it natively
    def __init__(self, length, **kw):
        super().__init__(**kw); self.length = Prop(length, "length")
    def local_bounds(self, t):  # (l, t, r, b) in local coords, for QA and mattes
        return (0, -20, self.length.at(t), 20)
    def render(self, canvas, t, ctx):   # skia canvas in local coords; ctx.px = device px per unit
        ...
```
Then `from ribbon import Ribbon` in video.py (engine_ext is on sys.path). `render()` may be recorded
into a picture and replayed inside a layer sized to its ink: draw relative to the canvas you get,
never read `canvas.getTotalMatrix()` for absolute decisions (use `ctx.px`), and return honest
`local_bounds`. Non-exportable layers are
baked to ProRes 4444 for AE. A post fx: add a function `(img, params, amount, ctx) -> img` to
`engine.fx.post.FX` and its name to `ORDER` from the extension module.
