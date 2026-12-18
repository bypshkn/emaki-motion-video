"""Automated QA for an Emaki project. Run after every preview and before the final.

Checks (FAIL blocks delivery, WARN needs a look, INFO is for the storyboard):
  safe_zone      copy text inside the 8% margin (FAIL) and platform UI zones (WARN); only the part
                 its containers' clips leave visible counts
  overflow       a word wider than its text box (FAIL), missing glyphs (FAIL)
  reading_time   readable time per phrase by design.yaml dynamics.text_pace: read (default)
                 1 s + 0.4 s per word, min 1.4 s, and up to 7 words per screen (WARN);
                 kinetic 0.35 s for one or two words, 0.3 s per word for longer ones (FAIL)
  contrast       text vs. actual rendered background >= 4.5:1 (FAIL)
  forbidden      nothing from design.yaml fx.forbidden is used (FAIL)
  brief_copy     copy marked src='brief' matches brief.yaml texts verbatim (FAIL);
                 invented copy is listed as [DEMO COPY] (INFO)
  copy           AI tells in our own copy (src='invented' on screen, our voice-over phrases):
                 "not X, but Y" reframes, empty promise words, stacks of short parallel
                 fragments (WARN; scripts/copycheck.py, motion.md 6c); interface labels (text
                 inside UI components) only for the reframe
  sync          accents on the BPM grid (+-1 frame) (FAIL); SFX transients land on
                 their frames in the mix (WARN)
  loudness       -14 LUFS +-0.5 and true peak <= -1 dBTP (ffmpeg ebur128) (FAIL)
  flicker        frame-to-frame luminance jumps / oscillating tiles outside cuts (WARN)
  aliasing       supersampling < 2, sub-pixel strokes, tiny copy text (WARN/FAIL)
  easing         linear transform keys, velocity jumps at keys (not where a UI component starts
                 its ease-out exit), strobing speed (WARN)
  in_frame       copy text cut by the frame edge for >= 0.2 s, kinetic words included (FAIL)
  choreography   slideshow detector from the scene graph: elements that only enter and sit,
                 holds where only the camera glides, uniform entrances, one easing everywhere,
                 one speed everywhere (FAIL / WARN); motion / viral: >= 4 elements of a group
                 entering the same way at equal gaps (+-1 frame), "uniform stagger moves like a
                 metronome" (WARN, folded into the uniform-entrances warning of the same scene);
                 a cascade whose total stagger runs past 0.5 s (WARN)
  scale_zero     an element that enters from under 0.6 of its size on both axes on its first
                 visible frame (first entrance or a re-entry after an exit to zero), or a
                 per-unit scale / pop reveal from s0 < 0.6 (WARN); one-axis draw-ons (an
                 underline, a bar), exits, particles, decor, markers under 4 % of the frame and
                 allow('scale_zero') are skipped
  ui_timing      brief type demo: a UI component entrance (Button, Toast, Menu, Tooltip, Modal,
                 Drawer, Card, Window, Chip, Toggle, Input) longer than 0.3 s, 0.5 s for Modal,
                 Drawer and Toast (open() records, else the first burst of keys that fades,
                 grows or slides it in); a group's total stagger over 0.3 s (WARN)
  dynamics       frozen share, longest freeze, big hits vs design.yaml `dynamics` (tempo
                 defaults; brief type demo at least DYN_DEMO: still while the viewer reads)
  allowed        exceptions declared with layer.allow(...) and their reasons (INFO)
  space          depth planes on screen, camera moves (dolly, small orbit, crane, truck, dolly
                 zoom), cuts, shot sizes and angles vs design.yaml `space` (FAIL / WARN); flat film (WARN)
  oblique        a flat layer held more than 15 deg away from head-on, or bent by a near camera
                 (opposite edges > 1.15x): the PowerPoint 3D look (FAIL on the subject and
                 foreground planes, WARN for far, soft backgrounds)
  type_scale     key frames where the biggest copy line spans under half the frame (WARN); not for demo films
  look           light and colour on the rendered frames: flat grey-on-grey, lifted blacks, no
                 real white, the accent missing from most of the film (WARN)
  format         duration vs brief, output resolution / fps / audio stream (FAIL)
  lint           design.yaml decisions without `why`, font fallbacks (WARN)
  voice          generated voice (brief voice: tts): assets/voice.wav made from the current
                 voice_script and used by the mix; a phrase past the film end (FAIL), pushed by
                 the previous one or past its scene, faster than 7.5 syllables/s, clipped by
                 Google (WARN); the monthly character counter (INFO, WARN above 80 %)
  rights         every external file (assets/, fonts/, drawn images, used fonts, the track and
                 the voice) has a source and a license in licenses/assets.yaml; on a commercial
                 film a file with no record or a blocked row fails the final (FAIL / WARN)

Usage: python3 qa.py <project_dir> [--video out/preview.mp4] [--final] [--no-render]
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys
from fractions import Fraction

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from engine.env import load_skia  # noqa: E402

skia = load_skia()

from engine import core  # noqa: E402
from engine.core import Group, color, contrast_ratio, luminance  # noqa: E402
from engine.layers.text import Text, TextOnPath, plain as strip_markup  # noqa: E402
from engine.render import load_project, raw_frame, out_size  # noqa: E402
from engine import fonts as F  # noqa: E402


class Report:
    def __init__(self):
        self.items = []

    def add(self, level, check, msg, t=None, layer=None):
        self.items.append({"level": level, "check": check, "msg": msg,
                           "t": None if t is None else round(float(t), 2), "layer": layer})

    @property
    def status(self):
        lv = {i["level"] for i in self.items}
        return "FAIL" if "FAIL" in lv else "WARN" if "WARN" in lv else "PASS"


# ----------------------------------------------------------------------------- traversal

def chains(P):
    """Yield (scene, [ancestors...], layer) for every layer."""
    def rec(scene, anc, node):
        for c in node.children:
            yield scene, anc, c
            if isinstance(c, Group):
                yield from rec(scene, anc + [c], c)
    for s in P.scenes:
        yield from rec(s, [], s)
    # the overlay group joins the chain only when it is shifted (P.overlay.offset: an intro scene
    # before the main one): its offset then counts like any group's (on a brand film QA read every
    # overlay 1.2 s early and reported holds that were not there)
    yield from rec(None, [P.overlay] if getattr(P.overlay, "offset", 0.0) else [], P.overlay)


def world(P, scene, anc, layer, t_abs):
    """(matrix scene->screen, local time, effective opacity, visible) at absolute time."""
    if scene is None:
        ts = t_abs
    else:
        ts = t_abs - scene.t0
        if not (0 <= ts < scene.dur):
            return None, ts, 0.0, False
    m = skia.Matrix()
    top = anc[0] if anc else layer
    if scene is not None:
        cm = scene.layer_matrix(top, ts)
        if cm is not None:
            m = cm
    lt = ts
    op = 1.0
    for a in anc:
        if not a.visible(lt):
            return m, lt, 0.0, False
        op *= max(0.0, min(1.0, a.opacity.at(lt)))
        m = skia.Matrix.Concat(m, a.matrix(lt))
        lt = lt - a.offset
    if not layer.visible(lt):
        return m, lt, 0.0, False
    op *= max(0.0, min(1.0, layer.opacity.at(lt)))
    return m, lt, op, True


def group_offset(anc):
    return sum(a.offset for a in anc)


def clip_rect(P, scene, anc, layer, t_abs):
    """Screen rect left visible by the clips of the layer's parents and its own (a Phone screen,
    a Window body, a Drawer), or None when nothing clips it. Same walk as world()."""
    ts = t_abs - (scene.t0 if scene is not None else 0.0)
    m = skia.Matrix()
    top = anc[0] if anc else layer
    if scene is not None:
        cm = scene.layer_matrix(top, ts)
        if cm is not None:
            m = cm
    lt = ts
    out = None
    for a in list(anc) + [layer]:
        m = skia.Matrix.Concat(m, a.matrix(lt))
        if a.clip is not None:
            x, y, w, h = a.clip.at(lt)
            r = m.mapRect(skia.Rect.MakeXYWH(x, y, w, h))
            r = (r.left(), r.top(), r.right(), r.bottom())
            out = r if out is None else (max(out[0], r[0]), max(out[1], r[1]), min(out[2], r[2]), min(out[3], r[3]))
        if a is not layer:
            lt -= a.offset
    return out


def text_layers(P):
    for s, anc, l in chains(P):
        if isinstance(l, (Text, TextOnPath)):
            yield s, anc, l


def in_transition(P, t):
    for s in P.scenes[1:]:
        if s.transition is not None and s.t0 <= t < s.t0 + s.transition.dur:
            return True
    return False


def _allowed(layer, anc=()):
    """Exceptions declared with layer.allow(...) on the layer or any of its parents."""
    out = set(getattr(layer, "allowed", set()))
    for a in anc:
        out |= set(getattr(a, "allowed", set()))
    return out


def _check_text_box(P, R, s, anc, L, txt, name, t0, t1, safe, strict):
    """Sample the text box every 0.1 s between t0 and t1 (absolute). FAIL when it is cut by the
    frame edge or leaves the 8% safe area for >= 0.2 s; WARN for the platform UI zones."""
    l, tp, r, b = safe
    ls, ts_, rs, bs = strict
    runs = {"edge": [], "safe": [], "ui": []}
    cur = {"edge": [], "safe": [], "ui": []}
    n = max(1, int((t1 - t0) / 0.1))
    for k in range(n + 1):
        t = t0 + 0.02 + k * (t1 - t0 - 0.04) / max(1, n)
        flags = set()
        ok = 0 <= t < P.duration and not in_transition(P, t)
        if ok and s is not None and s.camera.active and s.camera.speed_px(t - s.t0, 0.5 / P.fps) > 6:
            ok = False                         # mid-travel: a motion-blurred pass, not a layout
        box = None
        if ok:
            m, lt, op, vis = world(P, s, anc, L, t)
            if vis and op >= 0.5:
                bb = L.local_bounds(lt)
                rr = skia.Matrix.Concat(m, L.matrix(lt)).mapRect(skia.Rect.MakeLTRB(*bb))
                box = (rr.left(), rr.top(), rr.right(), rr.bottom())
                cr = clip_rect(P, s, anc, L, t)
                if cr is not None:             # only what the container's clip leaves on screen counts
                    box = (max(box[0], cr[0]), max(box[1], cr[1]), min(box[2], cr[2]), min(box[3], cr[3]))
                    if box[2] - box[0] < 1 or box[3] - box[1] < 1:
                        box = None             # clipped away (a sheet below a phone screen, scrolled out)
                if box is not None and (box[2] <= 0 or box[0] >= P.W or box[3] <= 0 or box[1] >= P.H):
                    box = None                 # wholly off screen: the camera is elsewhere on the canvas
        if box is not None:
            if box[0] < -2 or box[1] < -2 or box[2] > P.W + 2 or box[3] > P.H + 2:
                flags.add("edge")
            if box[0] < l - 1 or box[1] < tp - 1 or box[2] > r + 1 or box[3] > b + 1:
                flags.add("safe")
            if (ls, ts_, rs, bs) != (l, tp, r, b) and (box[0] < ls or box[1] < ts_ or box[2] > rs or box[3] > bs):
                flags.add("ui")
        for kind in runs:
            if kind in flags:
                cur[kind].append((t, box))
            elif cur[kind]:
                runs[kind].append(cur[kind])
                cur[kind] = []
    for kind in runs:
        if cur[kind]:
            runs[kind].append(cur[kind])
    held = {k: [r_ for r_ in v if r_[-1][0] - r_[0][0] >= 0.15] for k, v in runs.items()}
    if held["edge"]:
        r_ = max(held["edge"], key=len)
        R.add("FAIL", "in_frame", f"'{short(txt)}' is cut off by the frame edge for {r_[-1][0] - r_[0][0] + 0.1:.1f}s "
              f"(box {fmt_box(r_[len(r_) // 2][1])}); shrink it, move it, or declare allow('offframe', why=...)",
              t=r_[0][0], layer=name)
    elif held["safe"]:
        r_ = max(held["safe"], key=len)
        R.add("FAIL", "safe_zone", f"'{short(txt)}' leaves the 8% safe area {fmt_box((l, tp, r, b))} "
              + _zone_detail(r_, (l, tp, r, b)), t=r_[0][0], layer=name)
    elif held["ui"]:
        r_ = max(held["ui"], key=len)
        R.add("WARN", "safe_zone", f"'{short(txt)}' enters the {P.design.format.get('platform')} UI zone; keep it inside "
              f"{fmt_box((ls, ts_, rs, bs))}: " + _zone_detail(r_, (ls, ts_, rs, bs)), t=r_[0][0], layer=name)


def _zone_detail(run, rect):
    """Where and by how much a text box leaves a rectangle, from its worst sample in the run:
    '3.40-4.90s, worst at 4.60s: box (96, 1180, 640, 1290) crosses the bottom edge (y=1248) by 42 px'.
    Why (2026-12-01, a 10 s reel): the UI zone WARN gave only the zone, so the agent moved the layout
    three times before it found that a late camera drift pushed the last line 40 px into the zone."""
    names = (("left", "x", 0, -1), ("top", "y", 1, -1), ("right", "x", 2, 1), ("bottom", "y", 3, 1))
    worst = None
    for t, box in run:
        for edge, axis, i, sign in names:
            over = (box[i] - rect[i]) * sign
            if over > 0 and (worst is None or over > worst[0]):
                worst = (over, t, box, edge, axis, rect[i])
    span = f"{run[0][0]:.2f}-{run[-1][0]:.2f}s"
    if worst is None:
        return span
    over, t, box, edge, axis, lim = worst
    return (f"{span}, worst at {t:.2f}s: box {fmt_box(box)} crosses the {edge} edge ({axis}={lim:.0f}) "
            f"by {over:.0f} px (check camera moves late in the shot too)")


def check_allowances(P, R):
    for s, anc, l in chains(P):
        if getattr(l, "allowed", None):
            R.add("INFO", "allowed", f"{', '.join(sorted(l.allowed))}: {l.allow_why}",
                  layer=f"{s.name if s else 'overlay'}/{l.name}")


# ----------------------------------------------------------------------------- choreography

AMBIENT_KINDS = {"particles", "grid_plane", "waveform", "wire3d", "motes", "light_beam"}
BACKDROP_KINDS = {"background", "fill", "solid", "linear", "radial", "conic", "noise", "pattern", "floor"}
# copies of another layer (reflections): they move with their source and are not elements of
# their own
PROXY_KINDS = {"reflection"}
SIG = {"position": "move", "opacity": "fade", "scale": "scale", "rotation": "rotate", "trim_end": "draw",
       "trim_start": "draw", "trim_offset": "draw", "progress": "morph", "size": "grow", "clip": "wipe",
       "rx": "tilt", "ry": "tilt", "depth": "depth", "anchor": "move", "color_prop": "colour", "value": "count",
       "radius": "grow", "sweep": "draw", "p1": "draw", "p0": "draw"}


def _differs(a, b):
    if isinstance(a, tuple) and isinstance(b, tuple):
        return any(abs(x - y) > 1e-6 for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) > 1e-6
    return a != b


def element_actions(el):
    """Animated intervals of an element (a layer added to a scene) and all its children, in the
    element's parent time: ([(t0, t1, what, ease_spec)], ambient: bool). Procedural drivers,
    wiggles and hold zooms are ambient (alive, but not an action)."""
    acts, amb = [], []

    def rec(l, off):
        for pn, p in vars(l).items():
            if not isinstance(p, core.Prop):
                continue
            if p.fn is not None:
                amb.append(pn)
            for m in p.mods:
                if isinstance(m, core.Pulse):
                    # a punch under ~8 % is invisible on a phone (critic, clean test v2): not an action
                    if abs(m.amount) >= 0.08:
                        acts.append((m.t + off, m.t + m.dur + off, "punch", "pulse"))
                else:
                    amb.append(pn)
            ks = p.keys
            for i in range(1, len(ks)):
                if ks[i].ease.kind != "hold" and _differs(ks[i].v, ks[i - 1].v):
                    acts.append((ks[i - 1].t + off, ks[i].t + off, pn, ks[i].ease.spec))
        if isinstance(l, Text):
            n = {"char": len(l.L.glyphs), "word": max(1, l.L.n_words), "line": max(1, len(l.L.lines))}
            for a in l.anims:
                t1 = a.t0 + a.params.get("total", 0.8) if a.mode == "scramble" else a.end_time(n[a.by])
                acts.append((a.t0 + off, t1 + off, f"{a.direction}:{a.mode}/{a.by}", a.ease.spec))
            if l.typer:
                acts.append((l.typer["t0"] + off, l.type_end() + off, "in:typewriter", "linear"))
            if l.write:
                acts.append((l.write["t0"] + off, l.write_end() + off, "in:write_on", l.write["ease"].spec))
            if l.draw_on:
                t0, d, e, _ = l.draw_on
                acts.append((t0 + off, t0 + d + off, "in:outline", e.spec))
            for h in l.highlights:
                acts.append((h["t"] + off, h["t"] + h["dur"] + off, "highlight", h["ease"].spec))
        if l.kind in AMBIENT_KINDS:
            amb.append(l.kind)
        if isinstance(l, Group):
            for c in l.children:
                rec(c, off + l.offset)

    rec(el, 0.0)
    return acts, bool(amb)


def _clusters(acts, gap=0.15):
    """Merge overlapping or nearly touching actions into clusters (one 'thing the element does')."""
    out = []
    for a in sorted(acts, key=lambda x: x[0]):
        if out and a[0] <= out[-1]["t1"] + gap:
            c = out[-1]
            c["t1"] = max(c["t1"], a[1])
            c["acts"].append(a)
        else:
            out.append({"t0": a[0], "t1": a[1], "acts": [a]})
    return out


def _is_drift(c):
    """A long, gentle one-way move (a slow rotation of a decor ring, a background pan)."""
    return c["t1"] - c["t0"] >= 2.5 and all(str(a[3]).replace("in_out_", "").replace("out_", "").replace("in_", "")
                                            in ("linear", "sine", "quad") for a in c["acts"])


def _signature(c):
    parts = set()
    for a in c["acts"]:
        w = a[2]
        if w.startswith("in:") or w.startswith("out:"):
            parts.add(w.split(":", 1)[1])
        elif w in ("punch", "highlight"):
            parts.add(w)
        else:
            parts.add(SIG.get(w, w))
    return "+".join(sorted(parts))


def _is_element(el, P):
    if el.kind in BACKDROP_KINDS or el.kind in AMBIENT_KINDS or el.kind in PROXY_KINDS:
        return False
    if isinstance(el, Text) and getattr(el, "text_role", "copy") != "copy":
        return False
    try:
        if el.opacity.rest() < 0.25 and not el.opacity.keys:
            return False
    except Exception:
        pass
    return True


def brief_type(brief):
    """brief.yaml `type`: motion (default) | viral | demo."""
    t = str((brief or {}).get("type") or "motion").strip().lower()
    return t if t in ("motion", "viral", "demo") else "motion"


# kinds whose children enter in data order (bars, chart dots): their pacing is the data story,
# not a stagger to vary
STAGGER_SKIP_KINDS = {"bar_chart", "line_chart", "donut", "kinetic_words"}
STAGGER_BUDGET = {"motion": 0.5, "viral": 0.5, "demo": 0.3}


def _stagger_runs(P):
    """Cascades: in every scene and group, direct-child elements that enter the same way one
    after another (each start at most 0.25 s after the previous one; near-simultaneous starts
    stay in the run, an eased stagger begins with tiny gaps). -> [(scene, container, abs_offset,
    sig, [(start, el), ...])], start in the container's child time; at least 3 elements that do
    not all start together."""
    fps = float(P.fps or 30)
    conts = [(s, s, s.t0) for s in P.scenes] + [(None, P.overlay, float(getattr(P.overlay, "offset", 0.0)))]
    for s, anc, l in chains(P):
        if isinstance(l, Group) and l.kind not in STAGGER_SKIP_KINDS and l.children:
            conts.append((s, l, (s.t0 if s else 0.0) + group_offset(anc) + l.offset))
    out = []
    for s, cont, base in conts:
        if getattr(cont, "kind", "") in STAGGER_SKIP_KINDS:
            continue
        by = {}
        for el in cont.children:
            if not _is_element(el, P):
                continue
            acts, _ = element_actions(el)
            cl = [c for c in _clusters(acts) if not _is_drift(c)]
            if cl:
                by.setdefault(_signature(cl[0]), []).append((cl[0]["t0"], el))
        for sig, xs in by.items():
            xs.sort(key=lambda x: x[0])
            cur = [xs[0]]
            for x in xs[1:] + [None]:
                if x is not None and x[0] - cur[-1][0] <= 0.25:
                    cur.append(x)
                    continue
                if len(cur) >= 3 and cur[-1][0] - cur[0][0] >= 0.5 / fps:
                    out.append((s, cont, base, sig, cur))
                if x is not None:
                    cur = [x]
    return out


def check_choreography(P, R, brief=None):
    """Is this motion design or a slideshow? Read from the scene graph (what the code animates),
    not from pixels: a camera gliding over elements that only fade in and sit still passes the
    pixel `dynamics` check but reads as a presentation (user feedback 2026-10-08).
      enter-only   share of elements whose only action is their entrance (no transform, no hand-off,
                   no exit). FAIL >= 75 %, WARN >= 50 %.
      holds        stretches where nothing on screen animates and the camera only glides
                   (dynamics.max_hold; the closing hold may run to 1.5 s). FAIL > 2x, WARN > 1x.
      entrances    the same entrance on >= 4 elements of one scene (WARN).
      stagger      motion / viral: >= 4 elements of a group or scene entering the same way at equal
                   gaps (+-1 frame): a metronome (WARN; folded into the entrances warning when that
                   one covers the same scene). Every type: a cascade whose total (first to last
                   start) runs past 0.5 s (WARN; demo 0.3 s, reported as ui_timing).
      ease         one easing on >= 60 % of all actions (WARN).
      speed        slowest/fastest action ratio < 2.5 (everything at one speed) (WARN).
      overlap      motion / viral: in >= 70 % of >= 6 hand-overs the next action starts only after the
                   previous one landed (WARN)."""
    btype = brief_type(brief)
    fps = float(P.fps or 30)
    D = P.design
    tgt = dyn_targets(P, brief)
    max_hold = float(tgt["max_hold"])
    elements, activity, eases, durs, el_spans = [], [], [], [], []
    roots = [(s, s.t0, el) for s in P.scenes for el in s.children] + \
            [(None, float(getattr(P.overlay, "offset", 0.0)), el) for el in P.overlay.children]
    for s, t0s, el in roots:
        acts, amb = element_actions(el)
        cl = [c for c in _clusters(acts) if not _is_drift(c)]
        for c in cl:
            activity.append((t0s + c["t0"], t0s + c["t1"]))
        if not _is_element(el, P):
            continue
        for c in cl:
            el_spans.append((t0s + c["t0"], t0s + c["t1"]))
            durs.append(c["t1"] - c["t0"])
            for a in c["acts"]:
                eases.append(str(a[3]))
        if not cl and not amb:
            if isinstance(el, Text):
                elements.append({"el": el, "s": s, "kind": "static", "sig": "cut", "t": t0s})
            continue
        if not cl:
            continue
        kind = "enter_only" if len(cl) == 1 and not amb else "alive"
        if "static" in _allowed(el):
            kind = "allowed"
        elements.append({"el": el, "s": s, "kind": kind, "sig": _signature(cl[0]), "t": t0s + cl[0]["t0"]})
    # camera: short moves (travel, snap, punch, whip) are actions; long glides are not
    for s in P.scenes:
        for pn, p in vars(s.camera).items():
            if not isinstance(p, core.Prop):
                continue
            ks = p.keys
            for i in range(1, len(ks)):
                if ks[i].t - ks[i - 1].t < 1.0 and _differs(ks[i].v, ks[i - 1].v):
                    activity.append((s.t0 + ks[i - 1].t, s.t0 + ks[i].t))
        if s.transition is not None and s.transition.dur > 0:
            activity.append((s.t0, s.t0 + s.transition.dur))
        # a cut to a new setup is a hit; an orbit, crane or dolly zoom changes the perspective of
        # everything in frame (a glide or a zoom only slides and scales it), so they count as action
        for c in s.camera.cuts:
            activity.append((s.t0 + c - 0.15, s.t0 + c + 0.35))
        for pn, lim in (("rx", 8.0), ("ry", 8.0)):
            ks = getattr(s.camera, pn).keys
            for i in range(1, len(ks)):
                if ks[i].ease.kind != "hold" and abs(ks[i].v - ks[i - 1].v) >= lim:
                    activity.append((s.t0 + ks[i - 1].t, s.t0 + ks[i].t))
        ks = s.camera.lens.keys
        for i in range(1, len(ks)):
            if ks[i].ease.kind != "hold" and max(ks[i].v, ks[i - 1].v) / max(1e-3, min(ks[i].v, ks[i - 1].v)) >= 1.15:
                activity.append((s.t0 + ks[i - 1].t, s.t0 + ks[i].t))
    # global fx hits (glitch pulses, flashes driven by fx tracks) are actions too
    for name, p in getattr(P, "fx_tracks", {}).items():
        ks = p.keys
        for i in range(1, len(ks)):
            if _differs(ks[i].v, ks[i - 1].v):
                activity.append((ks[i - 1].t, ks[i].t))
    # --- enter-only share
    counted = [e for e in elements if e["kind"] in ("enter_only", "static", "alive")]
    lazy = [e for e in counted if e["kind"] in ("enter_only", "static")]
    share = len(lazy) / max(1, len(counted))
    names = ", ".join(f"'{e['el'].name}'" for e in lazy[:6]) + (" ..." if len(lazy) > 6 else "")
    # a motion or viral film FAILs from half (a brand reel draft with 18 of 29 read as very weak motion;
    # approved films measured 40-42 %); a demo keeps the old 75 %
    fail_share = 0.75 if brief_type(brief) == "demo" else 0.5
    if len(counted) >= 4 and share >= fail_share:
        R.add("FAIL", "choreography", f"slideshow: {len(lazy)} of {len(counted)} elements only enter and then sit "
              f"({names}). Give the hero elements a second action: transform into the next shape, hand off "
              "to the next idea, react to a beat, exit with intent. Labels that must sit: allow('static', why=...)")
    elif len(counted) >= 4 and share >= 0.5:
        R.add("WARN", "choreography", f"{len(lazy)} of {len(counted)} elements only enter and then sit ({names})")
    # --- holds: nothing on screen animates, the camera only glides
    acts = sorted((max(0.0, a), min(P.duration, b)) for a, b in activity if b > 0 and a < P.duration)
    holds, cur = [], 0.0
    for a, b in acts:
        if a > cur:
            holds.append((cur, a))
        cur = max(cur, b)
    if cur < P.duration:
        holds.append((cur, P.duration))
    bad = []
    for a, b in holds:
        lim = max(1.5, max_hold) if b >= P.duration - 1e-3 else max_hold
        if b - a > lim:
            bad.append((a, b, lim))
    for a, b, lim in sorted(bad, key=lambda x: x[0] - x[1])[:5]:
        lvl = "FAIL" if b - a > 2 * lim else "WARN"
        R.add(lvl, "choreography", f"hold {a:.2f}-{b:.2f}s ({b - a:.2f}s): nothing on screen animates, the camera at "
              f"most glides (target <= {lim:.1f}s). Start the next action earlier or let an element transform during it",
              t=a)
    # --- overlap: the next action starts before the previous one lands (critic item 7 until
    # 2026-11-26; measured here so the critic does not have to). A demo is sequential by nature.
    if btype != "demo":
        sp = sorted(x for x in el_spans if x[1] - x[0] > 1e-3)
        seq, tot, run_end, first_seq = 0, 0, None, None
        for a_, b_ in sp:
            if run_end is not None and a_ - prev_start > 0.05:
                tot += 1
                if a_ >= run_end - 1e-3:
                    seq += 1
                    first_seq = a_ if first_seq is None else first_seq
            if run_end is None or a_ - prev_start > 0.05:
                prev_start = a_
            run_end = b_ if run_end is None else max(run_end, b_)
        if tot >= 6 and seq / tot >= 0.7:
            R.add("WARN", "choreography", f"overlap: in {seq} of {tot} hand-overs the next action waits for the "
                  "previous one to land. Start the next move before the previous lands (actions overlap)",
                  t=first_seq)
    # --- stagger: equal gaps (a metronome) and the total of a cascade
    uniform = []
    budget = STAGGER_BUDGET[btype]
    for s, cont, base, sig, run in _stagger_runs(P):
        starts = [x[0] for x in run]
        gaps = [b - a for a, b in zip(starts, starts[1:])]
        total = starts[-1] - starts[0]
        where = f"scene '{cont.name}'" if cont is s else ("overlay" if cont is P.overlay else f"group '{cont.name}'")
        if total > budget + 0.5 / fps:
            R.add("WARN", "ui_timing" if btype == "demo" else "choreography",
                  f"{where}: {len(run)} elements cascade over {total:.2f}s ({sig}); keep a group's total stagger "
                  f"under {budget:.1f}s whatever the count: shorten the step or let the tail enter together",
                  t=base + starts[0])
        # a rhythm needs gaps the eye can count: 1-2 frame steps read as one move, not a metronome
        if btype != "demo" and len(run) >= 4 and min(gaps) >= 2.5 / fps and max(gaps) - min(gaps) <= 1.0 / fps + 1e-6:
            uniform.append({"s": s, "cont": cont, "where": where, "sig": sig, "n": len(run),
                            "gap": sum(gaps) / len(gaps), "t": base + starts[0]})
    # --- entrance variety per scene
    by_scene = {}
    for e in elements:
        if e["kind"] in ("enter_only", "alive", "static"):
            by_scene.setdefault(e["s"].name if e["s"] else "overlay", []).append(e["sig"])
    metronome = ("a metronome: order them by importance and vary the gaps (stagger=(step, \"out_cubic\") "
                 "shrinks them towards the end)")
    for sn, sigs in by_scene.items():
        top = max(set(sigs), key=sigs.count)
        if sigs.count(top) >= 4 and sigs.count(top) / len(sigs) >= 0.5:
            same = [u for u in uniform if u["sig"] == top and
                    (u["cont"] is P.overlay if sn == "overlay" else (u["s"] is not None and u["cont"] is u["s"]
                                                                     and u["s"].name == sn))]
            extra = ""
            if same:
                u = same[0]
                uniform.remove(u)
                extra = f"; {u['n']} of them also start {u['gap']:.2f}s apart, {metronome}"
            R.add("WARN", "choreography", f"scene '{sn}': {sigs.count(top)} of {len(sigs)} elements enter the same way "
                  f"({top}); vary entrances by role (lead, support, detail){extra}")
    for u in uniform:
        R.add("WARN", "choreography", f"{u['where']}: {u['n']} elements ({u['sig']}) start at equal {u['gap']:.2f}s "
              f"gaps: uniform stagger moves like {metronome}", t=u["t"])
    kinds = sorted({e["sig"] for e in elements if e["kind"] != "allowed"})
    n_allowed = sum(1 for e in elements if e["kind"] == "allowed")
    if n_allowed >= 3 and n_allowed / max(1, len(elements)) > 0.3:
        R.add("WARN", "choreography", f"{n_allowed} of {len(elements)} elements are declared allow('static'): exceptions "
              "are for labels and end cards, not a way around the slideshow check")
    # --- easing monopoly and speed contrast
    if len(eases) >= 6:
        top = max(set(eases), key=eases.count)
        style_linear = "linear" in [str(v) for v in D.motion.easing.values()]
        if eases.count(top) / len(eases) >= 0.6 and not (top == "linear" and style_linear):
            R.add("WARN", "choreography", f"'{top}' shapes {eases.count(top)} of {len(eases)} moves: one curve everywhere "
                  "reads mechanical; give lead, support and exits their own curves")
    ratio = None
    if len(durs) >= 5:
        p10, p90 = np.percentile(durs, 10), np.percentile(durs, 90)
        ratio = p90 / max(1e-3, p10)
        if ratio < 2.5:
            R.add("WARN", "choreography", f"everything moves at one speed ({p10:.2f}-{p90:.2f}s, x{ratio:.1f}); "
                  "contrast fast hits (0.15-0.3 s) with slow builds (0.8 s+)")
    longest = max((b - a for a, b in holds), default=0.0)
    R.add("INFO", "choreography", f"{len(lazy)} of {len(counted)} elements only enter; longest hold {longest:.2f}s "
          f"(target {max_hold:.1f}s); {len(kinds)} kinds of entrance; action durations x{ratio or 0:.1f} slowest/fastest")


# ----------------------------------------------------------------------------- scale from zero

SCALE_MIN = 0.6          # motion.md 0.5: an entrance starts at >= 0.6 of the element's size
TINY = 0.04              # markers under 4 % of the short side may grow from a point


def _chain_opacity(anc, layer, lt):
    """Effective opacity of a layer at its parent time lt (the parents' opacity included)."""
    ts = lt + group_offset(anc)
    op = 1.0
    for a in anc:
        if not a.visible(ts):
            return 0.0
        op *= max(0.0, min(1.0, a.opacity.at(ts)))
        ts -= a.offset
    if not layer.visible(ts):
        return 0.0
    return op * max(0.0, min(1.0, layer.opacity.at(ts)))


def _scale_axes(v, rest):
    """(x, y) scale as fractions of the rest scale (an axis with rest 0 counts as at rest)."""
    vx, vy = v if isinstance(v, tuple) else (v, v)
    rx, ry = rest if isinstance(rest, tuple) else (rest, rest)
    return (abs(vx / rx) if abs(rx) > 1e-9 else 1.0, abs(vy / ry) if abs(ry) > 1e-9 else 1.0)


def _scale_ratio(v, rest):
    """The smaller axis of _scale_axes (how far from its size the layer is on its worst axis)."""
    return min(_scale_axes(v, rest))


SCALE_GONE = 0.15        # a re-entry: the layer had shrunk to (near) nothing or was hidden


def _small_entrances(l, anc):
    """Scale segments of a layer that grow it from under SCALE_MIN on BOTH axes: the first growth
    while it has never been near its size, and every re-entry after an exit to (near) zero or
    while hidden. One axis at rest (an underline or a bar growing (0, 1) -> (1, 1)) is a draw-on,
    not a pop; a dip that stays visible (a squash to 0.5 and back) is not an entrance."""
    ks = l.scale.keys
    rest = l.scale.rest()
    segs, been_full = [], False
    for i in range(1, len(ks)):
        a0, a1 = _scale_axes(ks[i - 1].v, rest), _scale_axes(ks[i].v, rest)
        if max(a0) >= SCALE_MIN:
            been_full = True
            continue
        if ks[i].ease.kind == "hold" or max(a1) <= max(a0) + 1e-3:
            continue
        if been_full and max(a0) >= SCALE_GONE and _chain_opacity(anc, l, ks[i - 1].t) >= 0.2:
            continue                       # a visible squash, not a re-entry
        segs.append((ks[i - 1].t, ks[i].t))
    return segs


def check_scale_zero(P, R):
    """Entrances from (near) zero scale: an element whose scale, on the first frame it is
    visible (opacity >= 0.2) while it grows into place, is under 0.6 of its rest size on both
    axes (one axis at rest is a draw-on: an underline, a bar), on its first entrance or on a
    re-entry after an exit to zero; and copy revealed per unit with `scale` / `pop` from s0 < 0.6
    (WARN). Exits to zero, particles, backdrops, decor text and markers under 4 % of the frame are
    not flagged; allow('scale_zero', why=...) accepts one on purpose."""
    from engine.layers.text import S0_DEFAULT
    fps = float(P.fps or 30)
    short_side = min(P.W, P.H)
    for s, anc, l in chains(P):
        if not _is_element(l, P) or any(a.kind in AMBIENT_KINDS for a in anc) or "scale_zero" in _allowed(l, anc):
            continue
        nm = f"{s.name if s else 'overlay'}/{l.name}"
        base = (s.t0 if s else 0.0) + group_offset(anc)
        what = f"'{short(l.plain)}'" if isinstance(l, Text) else f"'{l.name}'"
        if isinstance(l, Text):
            for a in l.anims:
                if a.direction == "in" and a.mode in S0_DEFAULT:
                    s0 = float(a.params.get("s0", S0_DEFAULT[a.mode]))
                    if s0 < SCALE_MIN:
                        R.add("WARN", "scale_zero", f"{what}: the {a.mode} reveal grows each {a.by} from {s0:.2f} of its "
                              f"size; under {SCALE_MIN} it reads as popping out of nothing. Start at 0.85 (pop: 0.6) or "
                              "allow('scale_zero', why=...)", t=base + a.t0, layer=nm)
        rest = l.scale.rest()
        for seg in _small_entrances(l, anc):
            n = max(2, int((seg[1] - seg[0]) * fps) + 1)
            hit = None
            for j in range(n + 1):
                tt = seg[0] + (seg[1] - seg[0]) * j / n
                if _chain_opacity(anc, l, tt) >= 0.2:
                    hit = tt
                    break
            if hit is None:
                continue
            r = max(_scale_axes(l.scale.at(hit), rest))
            if r >= SCALE_MIN:
                continue
            bb = l.local_bounds(seg[1])
            if bb is not None:
                k = 1.0
                for a in list(anc) + [l]:
                    sc = a.scale.rest()
                    k *= abs(sc[0] if isinstance(sc, tuple) else sc)
                if max(bb[2] - bb[0], bb[3] - bb[1]) * k < TINY * short_side:
                    continue
            again = " again (a re-entry after an exit to zero)" if any(
                max(_scale_axes(kk.v, rest)) >= SCALE_MIN for kk in l.scale.keys if kk.t < seg[0]) else ""
            R.add("WARN", "scale_zero", f"{what} enters{again} from {r:.2f} of its size (first visible frame); under "
                  f"{SCALE_MIN} an entrance reads as popping out of nothing. Start at 0.85 (0.95 for UI): pop_in(t) "
                  "does by default; a dot on purpose: allow('scale_zero', why=...)", t=base + hit, layer=nm)


# ----------------------------------------------------------------------------- UI timing (demo films)

UI_LIMIT = {"modal": 0.5, "drawer": 0.5, "toast": 0.5}
UI_LIMIT_DEFAULT = 0.3


SLIDE_MIN_PX = 4.0       # a first move that lands on the rest position from farther than this


def _own_entrance(l):
    """(t0, t1) of a component's entrance from its own transform/opacity keys (no children):
    the first burst of keys, when it fades in, grows in, becomes visible there, or slides into
    its rest position from elsewhere (move_from, slide_in, a position key that lands on the
    rest value: a position-only slide-in is an entrance too)."""
    acts = []
    for pn, p in vars(l).items():
        if not isinstance(p, core.Prop):
            continue
        ks = p.keys
        for i in range(1, len(ks)):
            if ks[i].ease.kind != "hold" and _differs(ks[i].v, ks[i - 1].v):
                acts.append((ks[i - 1].t, ks[i].t, pn, ks[i].ease.spec))
    cl = [c for c in _clusters(acts, gap=0.05) if not _is_drift(c)]
    if not cl:
        return None
    c = cl[0]
    op_rest = max(1e-6, l.opacity.rest())
    entering = (l.opacity.base_at(c["t0"]) < 0.5 * op_rest or
                _scale_ratio(l.scale.base_at(c["t0"]), l.scale.rest()) < 0.9 or
                (l.start > 1e-6 and abs(l.start - c["t0"]) < 0.05))
    if not entering and any(a[2] == "position" for a in c["acts"]):
        rest = l.position.rest()
        p0, p1 = l.position.base_at(c["t0"]), l.position.base_at(c["t1"])
        d0 = math.hypot(p0[0] - rest[0], p0[1] - rest[1])
        d1 = math.hypot(p1[0] - rest[0], p1[1] - rest[1])
        entering = d0 > SLIDE_MIN_PX and d1 <= 1.0
    return (c["t0"], c["t1"]) if entering else None


def check_ui_timing(P, R, brief):
    """Demo films (brief.yaml type: demo): a UI component (Button, Toast, Menu, Tooltip, Modal,
    Drawer, Card, Window, Chip, Toggle, Input) whose entrance takes longer than a real product
    would: 0.3 s, 0.5 s for Modal, Drawer and Toast (WARN). The entrance is the component's
    open() record, else its own first burst of keys that fades it in, grows it in or slides it
    into its rest position (Window.move_from counts). The 0.3 s stagger budget of a group is
    reported by check_choreography under the same name."""
    if brief_type(brief) != "demo":
        return
    from engine.layers import ui as U
    kinds = (U.Button, U.Toast, U.Menu, U.Tooltip, U.Modal, U.Drawer, U.Card, U.Window, U.Chip, U.Toggle, U.Input)
    for s, anc, l in chains(P):
        if not isinstance(l, kinds) or "ui_timing" in _allowed(l, anc):
            continue
        lim = UI_LIMIT.get(l.kind, UI_LIMIT_DEFAULT)
        ents = [(a, b) for a, b, k in getattr(l, "ui_moves", ()) if k == "enter"]
        if not ents:
            e = _own_entrance(l)
            ents = [e] if e else []
        base = (s.t0 if s else 0.0) + group_offset(anc)
        for a, b in ents:
            if b - a > lim + 1e-3:
                R.add("WARN", "ui_timing", f"{l.kind} '{l.name}' enters in {b - a:.2f}s; a real product does it in "
                      f"<= {lim:.1f}s (modal, drawer, toast 0.5 s, everything else 0.3 s): slow UI reads as a "
                      "presentation. Use the open() defaults, or allow('ui_timing', why=...) for a hero shot",
                      t=base + a, layer=f"{s.name if s else 'overlay'}/{l.name}")


# ----------------------------------------------------------------------------- checks

NOT_UKRAINIAN = re.compile(r"[ЁёЫыЭэЪъ]")


def check_language(P, R, brief):
    """Ukrainian copy (`language: uk`): letters the Ukrainian alphabet does not have (Ё Ы Э Ъ) are
    typos or copy in another language. Other languages rely on the `glyphs` check."""
    lang = str(brief.get("language", "en")).lower()
    if not lang.startswith("uk"):
        return
    for s, anc, L in text_layers(P):
        txt = getattr(L, "plain", "") or ""
        m = NOT_UKRAINIAN.search(txt)
        if m:
            R.add("FAIL", "language", f"'{short(txt)}' has '{m.group(0)}', a letter Ukrainian does not use: "
                  "check the copy against the brief", layer=f"{s.name if s else 'overlay'}/{L.name}")


# product UI: labels inside these components are the interface, not our marketing copy
UI_COPY_KINDS = {"button", "chip", "toast", "menu", "tooltip", "modal", "drawer", "input", "toggle", "window",
                 "phone"}


def _ui_label(L, anc):
    """Text that is part of a recreated interface: inside a ui.py component (Button, Chip, Toast,
    Menu, Tooltip, Modal, Drawer, Input, Toggle, Window, Phone), or inside a Card unless it is
    set in the display role (a headline on a card is our copy)."""
    kinds = {getattr(a, "kind", "") for a in anc}
    if kinds & UI_COPY_KINDS:
        return True
    return "card" in kinds and getattr(L, "style", None) != "display"


def check_copy(P, R, root, brief):
    """AI tells in our own copy (motion.md 6c, scripts/copycheck.py): on-screen text with
    src='invented' (a kinetic phrase is read as one line) and our voice-over phrases. Brief copy
    (src='brief') and data labels are not ours and are skipped. Interface labels (text inside
    UI components, _ui_label) are product UI: only the reframe is checked there; promise words
    ("Unlock", "Copy link") and parallel menu items are what interfaces say, so neither the
    empty-word list nor the stack check applies to them."""
    import copycheck as CC
    lines, ui, phrases = [], [], {}
    for s, anc, L in text_layers(P):
        if getattr(L, "text_role", "copy") != "copy" or getattr(L, "src", "brief") != "invented":
            continue
        txt = getattr(L, "plain", "") or ""
        if not txt.strip():
            continue
        rs = getattr(L, "reveal_start", None)
        t = (s.t0 if s else 0.0) + group_offset(anc) + (rs() if callable(rs) else 0.0)
        name = f"{s.name if s else 'overlay'}/{L.name}"
        ph = getattr(L, "phrase_of", None)
        if ph is not None:
            rec = phrases.setdefault(id(ph), {"t": t, "words": [], "name": getattr(ph, "name", name)})
            rec["t"] = min(rec["t"], t)
            rec["words"].append((t, txt))
            continue
        (ui if _ui_label(L, anc) else lines).append((t, txt, name))
    for rec in phrases.values():
        lines.append((rec["t"], " ".join(w for _, w in sorted(rec["words"])), rec["name"]))
    lines.sort(key=lambda x: x[0])
    for t, txt, name in lines:
        for kind, m in CC.tells(txt):
            R.add("WARN", "copy", f"{kind} '{short(m)}' in '{short(txt)}': {CC.HINT[kind]}", t=t, layer=name)
    for t, txt, name in ui:
        for kind, m in CC.tells(txt):
            if kind == "reframe":
                R.add("WARN", "copy", f"interface label: {kind} '{short(m)}' in '{short(txt)}': {CC.HINT[kind]}",
                      t=t, layer=name)
    for i, run in CC.stacks([x[1] for x in lines]):
        R.add("WARN", "copy", f"stack '{short(run, 64)}': {CC.HINT['stack']}", t=lines[i][0], layer=lines[i][2])
    voice = CC.voice_lines(root, brief)
    for txt in voice:
        for kind, m in CC.tells(txt):
            R.add("WARN", "copy", f"voice-over: {kind} '{short(m)}' in '{short(txt)}': {CC.HINT[kind]}")
    for i, run in CC.stacks(voice):
        R.add("WARN", "copy", f"voice-over: stack '{short(run, 64)}': {CC.HINT['stack']}")


def _reading_need(words, pace, phrase=False):
    """Seconds a phrase needs on screen. `read` (default): 1 s to find it plus 0.4 s per word,
    at least 1.4 s; viewers who do not know the product need it (viewer feedback: "you don't
    have time to understand what's going on"). `kinetic` (dynamics.text_pace, for films built on
    speed): one or two words may flash for 0.35 s each, longer phrases need 0.3 s per word."""
    if pace == "kinetic":
        if phrase:
            return max(0.6, 0.3 * words)
        return max(0.35, 0.3 * words) if words <= 2 else max(1.0, 0.3 * words)
    return max(1.4, 1.0 + 0.4 * words)


def check_text(P, R, brief, render=True, qa_scale=0.4):
    pace = str((P.design.dynamics or {}).get("text_pace", "read")).lower()
    D = P.design
    l, tp, r, b = D.safe()
    ls, ts_, rs, bs = D.safe(strict=True)
    brief_texts = [norm(x) for x in (brief.get("texts") or [])]
    brief_lines = set()
    for bt in brief.get("texts") or []:
        for ln in re.split(r"\n|(?<=[.!?])\s+", bt):
            if ln.strip():
                brief_lines.add(norm(ln))
    seen = set()
    min_px = 0.018 * min(P.W, P.H)
    for s, anc, L in text_layers(P):
        name = f"{s.name if s else 'overlay'}/{L.name}"
        txt = L.plain
        if L.L.missing:
            R.add("FAIL", "glyphs", f"missing glyphs {''.join(sorted(set(L.L.missing)))} in font for '{short(txt)}'", layer=name)
        if getattr(L.L, "overflow", False):
            R.add("FAIL", "overflow", f"a word is wider than max_width in '{short(txt)}'", layer=name)
        role = getattr(L, "text_role", "copy")
        src = getattr(L, "src", "brief")
        off = group_offset(anc)
        base = s.t0 if s else 0.0
        # --- copy vs brief
        if role == "copy" and isinstance(L, Text) and not getattr(L, "kind", "") == "counter":
            nt = norm(txt)
            if src == "brief" and brief_texts:
                if not (nt in brief_texts or nt in brief_lines or any(nt and nt in bt for bt in brief_texts)):
                    R.add("FAIL", "brief_copy", f"text not found verbatim in brief: '{short(txt)}'", layer=name)
                seen.add(nt)
            elif src == "invented":
                R.add("INFO", "brief_copy", f"[DEMO COPY] '{short(txt)}'", layer=name)
            # src="data": values and labels generated from the user's data files
        if role != "copy" or not isinstance(L, Text):
            continue
        allowed = _allowed(L, anc)
        # words of a kinetic phrase are read as one phrase (checked below), but each word still gets
        # the size, safe-area and contrast checks: slams are the biggest copy on screen and their
        # punch / hold zoom grows them after they were fitted to the frame
        in_phrase = getattr(L, "phrase_of", None) is not None
        t_in, t_out = L.reveal_window()
        t_st = L.reveal_start()
        if s is None and t_out is None:
            t_out = P.duration
        if t_out is None:
            t_out = s.dur - off
        # an exit by motion (the text flies out of frame) ends the readable window where it starts
        pk = L.position.keys
        if len(pk) >= 2:
            a_, b_ = pk[-2], pk[-1]
            if b_.t >= t_out - 0.2 and a_.t > t_in and math.hypot(b_.v[0] - a_.v[0], b_.v[1] - a_.v[1]) > 0.2 * P.W:
                t_out = min(t_out, a_.t)
        # convert to scene/abs time
        t_in_abs, t_out_abs, t_st_abs = base + off + t_in, base + off + t_out, base + off + t_st
        if s is not None:
            t_out_abs = min(t_out_abs, s.t1)
        words = max(1, len(txt.split()))
        need = _reading_need(words, pace)
        readable = t_out_abs - (t_in_abs - 0.5 * max(0.0, t_in_abs - t_st_abs))
        if not in_phrase and readable + 1e-3 < need:
            R.add("FAIL", "reading_time", f"'{short(txt)}': {readable:.2f}s readable, needs {need:.2f}s ({words} words, "
                  f"text_pace {pace})", t=t_in_abs, layer=name)
        if pace == "read" and words > 7 and not in_phrase:
            R.add("WARN", "reading_time", f"'{short(txt)}': {words} words on one screen. One thought per screen, up to "
                  "7 words; the rest goes to the voice-over or the next beat", t=t_in_abs, layer=name)
        # --- size
        sz = L.st["size"]
        sx = abs(L.scale.rest()[0])
        if sz * sx < min_px:
            R.add("WARN", "aliasing", f"copy text {sz * sx:.0f}px is small for mobile (< {min_px:.0f}px)", layer=name)
        # --- frame edge and safe zone, every 0.1 s of the readable window (persistence-aware:
        # a one-sample blip is ignored, anything held for >= 0.2 s is reported)
        if "offframe" not in allowed:
            _check_text_box(P, R, s, anc, L, txt, name, t_in_abs, t_out_abs, (l, tp, r, b), (ls, ts_, rs, bs))
        # --- contrast against the real background
        if render and "overlap" not in allowed:
            t = (t_in_abs + t_out_abs) / 2
            # the text may fade with its parent (a toast, a modal card, a menu) inside its own
            # window: measure in the middle of the stretch where it is fully opaque
            m, lt, op, vis = world(P, s, anc, L, t) if 0 <= t < P.duration else (None, 0, 0.0, False)
            good = []
            for k in range(41):
                tk = t_in_abs + (t_out_abs - t_in_abs) * k / 40
                if 0 <= tk < P.duration and not in_transition(P, tk):
                    _, _, opk, vk = world(P, s, anc, L, tk)
                    if vk and opk >= 0.95:
                        good.append(tk)
            if good and (not vis or op < 0.95 or good[-1] - good[0] < 0.8 * (t_out_abs - t_in_abs)):
                t = good[len(good) // 2]
            if 0 <= t < P.duration and not in_transition(P, t):
                m, lt, op, vis = world(P, s, anc, L, t)
                if vis and op > 0.5:
                    cr = measure_contrast(P, L, t, qa_scale)
                    if cr is not None and cr < 4.5:
                        R.add("FAIL", "contrast", f"'{short(txt)}' contrast {cr:.2f}:1 (< 4.5:1)", t=t, layer=name)
    for s_, anc, G in chains(P):
        if G.kind == "kinetic_words":
            base = (s_.t0 if s_ else 0.0) + group_offset(anc) + G.offset
            words = len(G.words)
            need = _reading_need(words, pace, phrase=True)
            span = (G.end or G.times[-1]) - G.times[0]
            if span + 1e-3 < need:
                R.add("FAIL", "reading_time", f"kinetic phrase '{short(' '.join(G.words))}': {span:.2f}s on screen, needs "
                      f"{need:.2f}s", t=base + G.times[0], layer=G.name)
    check_occlusion(P, R)
    if brief_texts:
        for bt in brief.get("texts") or []:
            nb = norm(bt)
            if not any(nb == x or x in nb for x in seen if x):
                R.add("WARN", "brief_copy", f"brief text not used on screen: '{short(bt)}'")


def draw_order(P):
    """Flatten layers in draw order per scene: list of (order, scene, anc, layer)."""
    out = []
    k = 0
    for s, anc, l in chains(P):
        out.append((k, s, anc, l))
        k += 1
    return out


def _box(P, s, anc, l, t):
    m, lt, op, vis = world(P, s, anc, l, t)
    if not vis or op < 0.3:
        return None
    bb = l.local_bounds(lt)
    if bb is None:
        return None
    rr = skia.Matrix.Concat(m, l.matrix(lt)).mapRect(skia.Rect.MakeLTRB(*bb))
    return (rr.left(), rr.top(), rr.right(), rr.bottom())


def _drawn_above(s, t_abs, a, b):
    """Is layer b drawn above layer a at time t? In a 3D scene top-level layers draw by tier
    (backgrounds, floors, the rest) and then far to near; inside a group, and in 2D scenes, by
    the order they were added."""
    ka, anca, la = a
    kb, ancb, lb = b
    if s is None or not s.uses_3d():
        return kb > ka
    ta, tb = (anca[0] if anca else la), (ancb[0] if ancb else lb)
    if ta is tb:
        return kb > ka
    t = t_abs - s.t0
    kids = s.children
    lead = core._lead_backgrounds(kids)
    def key(x):
        return (core._draw_tier(x, lead), -x.depth.at(t), kids.index(x) if x in kids else 0)
    return key(tb) > key(ta)


# UI overlays cover what is under them by design (a modal and its backdrop, a menu, a toast)
OVERLAY_KINDS = {"toast", "menu", "tooltip", "modal", "drawer"}


def check_occlusion(P, R):
    """Copy text covered by a layer drawn above it (shape, image, other text). Layers inside a UI
    overlay (Toast, Menu, Tooltip, Modal, Drawer) are skipped: covering the content is their job."""
    order = draw_order(P)
    reported = set()
    for k, s, anc, L in order:
        if not isinstance(L, Text) or getattr(L, "text_role", "copy") != "copy" or "overlap" in _allowed(L, anc):
            continue
        t_in, t_out = L.reveal_window()
        base = (s.t0 if s else 0.0) + group_offset(anc)
        t_out = t_out if t_out is not None else ((s.dur if s else P.duration) - group_offset(anc))
        for t in (base + t_in + 0.05, base + (t_in + t_out) / 2):
            if t >= P.duration or in_transition(P, t):
                continue
            tb = _box(P, s, anc, L, t)
            if tb is None:
                continue
            ta = max(1.0, (tb[2] - tb[0]) * (tb[3] - tb[1]))
            for k2, s2, anc2, X in order:
                if s2 is not s or not _drawn_above(s, t, (k, anc, L), (k2, anc2, X)):
                    continue
                if isinstance(X, Group) or X in anc or X.kind in (
                        "background", "comet", "line", "grid_plane", "particles", "waveform", "wire3d",
                        "floor", "motes", "light_beam") or X.kind in PROXY_KINDS:
                    continue
                if X.mask is not None and X.mask is L:
                    continue
                if any(a.kind in OVERLAY_KINDS for a in anc2) and not any(a in anc for a in anc2 if a.kind in OVERLAY_KINDS):
                    continue                   # an overlay drawn over the page, not part of the copy's own overlay
                if getattr(X, "fill", None) is None and getattr(X, "stroke", None) is not None:
                    continue                   # an outline (ellipse around a word, frame) does not cover it
                xb = _box(P, s2, anc2, X, t)
                if xb is None:
                    continue
                ix = max(0.0, min(tb[2], xb[2]) - max(tb[0], xb[0])) * max(0.0, min(tb[3], xb[3]) - max(tb[1], xb[1]))
                if ix / ta > 0.12 and (L.uid, X.uid) not in reported:
                    reported.add((L.uid, X.uid))
                    R.add("WARN", "occlusion", f"'{short(L.plain)}' is covered {ix / ta:.0%} by '{X.name}' drawn above it",
                          t=t, layer=f"{s.name if s else 'overlay'}/{L.name}")


def measure_contrast(P, L, t, scale):
    """Worst-case contrast of a text layer against the background actually rendered under
    it. Text colour comes from the layer's declared colours (antialiased edge pixels would
    under-report contrast); the background is measured with the layer hidden."""
    vis = raw_frame(P, t, scale, 2)
    # the layer's own extrusion slices are part of the letters, not the background behind them
    own = {x.uid for _s, _a, x in chains(P) if getattr(x, "src", None) is L}
    hid = raw_frame(P, t, scale, 2, hidden={L.uid} | own)
    diff = np.abs(vis - hid).max(axis=2)
    if diff.max() < 0.05:
        return None
    mask = diff > max(0.03, 0.25 * diff.max())
    if mask.sum() < 6:
        return None
    from scipy import ndimage
    under = ndimage.binary_dilation(mask, iterations=2)
    bl = lin_lum(hid[under])
    cols = set()
    solid = L.fill is None and getattr(L, "color_prop", None) is None
    if solid:
        for g in L.L.glyphs:
            if not g.space:
                cols.add(tuple(color(g.color)))
    worst = None
    if cols:
        for c in cols:
            tl = luminance(c)
            # alpha < 1: composite over the median background
            if c[3] < 0.999:
                bm = float(np.median(bl))
                tl = tl * c[3] + bm * (1 - c[3])
            b_w = np.percentile(bl, 90) if tl < np.median(bl) else np.percentile(bl, 10)
            hi, lo = max(tl, b_w), min(tl, b_w)
            cr = (hi + 0.05) / (lo + 0.05)
            worst = cr if worst is None else min(worst, cr)
        return worst
    core = diff > np.percentile(diff[mask], 75)
    t_med = float(np.median(lin_lum(vis[core & mask]))) if (core & mask).any() else float(np.median(lin_lum(vis[mask])))
    b_w = np.percentile(bl, 90) if t_med < np.median(bl) else np.percentile(bl, 10)
    hi, lo = max(t_med, b_w), min(t_med, b_w)
    return (hi + 0.05) / (lo + 0.05)


def lin_lum(a):
    a = np.asarray(a, np.float64)
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return lin @ np.array([0.2126, 0.7152, 0.0722])


def check_forbidden(P, R):
    D = P.design
    forb = set(D.forbidden())
    if not forb:
        return
    used = {}
    for k in P.post:
        if k in P.fx_tracks or not (P.post[k] or {}).get("track_only"):
            used.setdefault(k, "global fx")
    for s in P.scenes[1:]:
        if s.transition is not None:
            used.setdefault(s.transition.kind, f"transition into {s.name}")
            used.setdefault(s.transition.ease.spec.split("(")[0].split("_")[-1], f"transition ease into {s.name}")
    for s, anc, l in chains(P):
        nm = f"{s.name if s else 'overlay'}/{l.name}"
        used.setdefault(l.kind, nm)
        for f in l.fx:
            used.setdefault(f.kind, nm)
        if getattr(l, "motion_blur", False):
            used.setdefault("motion_blur", nm)
        if isinstance(l, Text):
            if l.typer:
                used.setdefault("typewriter", nm)
            for a in l.anims:
                used.setdefault(f"text_{a.mode}", nm)
                used.setdefault(family(a.ease.spec), nm + " text ease")
        for pn in ("position", "scale", "rotation", "opacity"):
            p = getattr(l, pn)
            for k in p.keys[1:]:
                used.setdefault(family(k.ease.spec), f"{nm}.{pn}")
    if P.motion_blur or any(s.motion_blur for s in P.scenes):
        used.setdefault("motion_blur", "render")
    for f in forb:
        for u, where in used.items():
            if u.startswith("text_") and not f.startswith("text_") and f not in ("typewriter", "scramble"):
                continue          # forbidding the 'fade' transition does not forbid text fades
            if u == f or (len(f) > 3 and f.lower() in _tokens(u)):
                R.add("FAIL", "forbidden", f"'{u}' is forbidden by design.yaml (used: {where})")


def _tokens(name):
    """'ShapeWipe' / 'shape_wipe' / 'text_fade' -> {'shape', 'wipe', ...}. Whole words only: a
    forbidden 'back' (the easing family) must not match the 'background' layer (2026-11-26)."""
    import re as _re
    snake = _re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(name)).lower()
    return set(t for t in _re.split(r"[^a-z0-9]+", snake) if t)


def family(spec):
    s = spec.lower()
    for fam in ("elastic", "bounce", "spring", "back", "linear", "hold", "steps", "expo", "cubic", "quad",
                "quart", "quint", "sine", "circ", "bezier"):
        if fam in s:
            return fam
    return s


def _ui_exit_starts_at(l, anc, t):
    """True if a UI component (the layer or a parent) starts an exit at the layer's parent time t:
    UI exits ease out by design (Emil Kowalski), so they leave rest at full speed."""
    tt = t
    for x in [l] + list(reversed(anc)):
        if x is not l:
            tt += x.offset
        for a, b, k in getattr(x, "ui_moves", ()):
            if k == "exit" and abs(a - tt) < 1e-3:
                return True
    return False


def check_easing(P, R):
    lin = 0
    jerks = []
    fast = []
    lim = 0.12 * min(P.W, P.H)
    for s, anc, l in chains(P):
        nm = f"{s.name if s else 'overlay'}/{l.name}"
        for pn in ("position", "scale", "rotation", "opacity"):
            p = getattr(l, pn)
            ks = p.keys
            for i in range(1, len(ks)):
                # long linear drifts (progress bars, slow pans) are legitimate; short ones look mechanical
                if ks[i].ease.kind == "linear" and ks[i].v != ks[i - 1].v and 0.12 < ks[i].t - ks[i - 1].t < 2.0:
                    lin += 1
            if pn == "position" and len(ks) >= 2:
                h = 1 / 120
                for i in range(1, len(ks) - 1):
                    k = ks[i]
                    v_in = np.subtract(p.base_at(k.t), p.base_at(k.t - h)) / h
                    v_out = np.subtract(p.base_at(k.t + h), p.base_at(k.t)) / h
                    a, b = np.linalg.norm(v_in), np.linalg.norm(v_out)
                    if max(a, b) > 250 and np.linalg.norm(v_in - v_out) > 0.6 * max(a, b) and k.ease.kind != "hold" \
                            and not _ui_exit_starts_at(l, anc, k.t):
                        jerks.append((nm, k.t + (s.t0 if s else 0)))
                for i in range(1, len(ks)):
                    t0, t1 = ks[i - 1].t, ks[i].t
                    for j in range(1, 9):
                        ta, tb = t0 + (t1 - t0) * (j - 1) / 8, t0 + (t1 - t0) * j / 8
                        d = np.linalg.norm(np.subtract(p.base_at(tb), p.base_at(ta))) / max(1e-6, tb - ta) / P.fps
                        if d > lim:
                            fast.append((nm, ta + (s.t0 if s else 0), d))
                            break
    style_linear = "linear" in [str(v) for v in P.design.motion.easing.values()]
    if lin and not style_linear:
        R.add("WARN", "easing", f"{lin} linear transform keyframe segment(s); default should be eased")
    for nm, t in jerks[:8]:
        R.add("WARN", "easing", "velocity jump at keyframe (motion hitch)", t=t, layer=nm)
    mb = P.motion_blur or any(s.motion_blur for s in P.scenes)
    smeared = {f"{s.name if s else 'overlay'}/{l.name}" for s, anc, l in chains(P) if any(f.kind == "smear" for f in l.fx)}
    wins = getattr(P, "blur_windows", ())
    for nm, t, d in fast[:8]:
        if any(w[0] - 0.05 <= t <= w[1] for w in wins):
            continue                       # P.blur_window renders real motion blur here
        if not mb and nm not in smeared:
            R.add("WARN", "easing", f"moves {d:.0f}px/frame without motion blur (strobing risk)", t=t, layer=nm)


def check_strokes(P, R, scale=1.0):
    for s, anc, l in chains(P):
        if hasattr(l, "stroke_width") and getattr(l, "stroke", None) is not None:
            w = l.stroke_width.rest() * abs(l.scale.rest()[0])
            if 0 < w < 1.0:
                R.add("WARN", "aliasing", f"stroke {w:.2f}px is sub-pixel at final resolution (shimmer)",
                      layer=f"{s.name if s else 'overlay'}/{l.name}")


def check_camera(P, R):
    """The camera should glide, travel or follow, never wobble (user feedback 2026-10-08:
    'the camera shakes instead of moving smoothly'). Counts direction reversals of the
    on-screen camera motion and frequent zoom punches / shakes."""
    from engine.core import Pulse, _WindowWiggle
    for s in P.scenes:
        cam = s.camera
        if not cam.active:
            continue
        n = max(2, int(s.dur * P.fps))
        ts = np.linspace(0, s.dur, n)
        pos = np.array([cam.pos.at(t) for t in ts], float)
        z = np.array([cam.zoom.at(t) * cam.lens.at(t) for t in ts], float)
        rot = np.array([cam.rotation.at(t) for t in ts], float)
        orx = np.array([cam.rx.at(t) for t in ts], float)
        ory = np.array([cam.ry.at(t) for t in ts], float)
        half = math.hypot(P.W, P.H) / 2
        vel = {"pan x": np.diff(pos[:, 0]) * z[1:], "pan y": np.diff(pos[:, 1]) * z[1:],
               "zoom": np.diff(z) / z[1:] * half, "roll": np.radians(np.diff(rot)) * half,
               "orbit x": np.radians(np.diff(orx)) * half, "orbit y": np.radians(np.diff(ory)) * half}
        # a cut is a new setup, not a move: drop the frame steps that straddle one
        cut_idx = [i for i in range(n - 1) if any(ts[i] - 1e-6 <= c <= ts[i + 1] + 1e-6 for c in cam.cuts)]
        for v in vel.values():
            v[cut_idx] = 0.0
        rev = 0
        gap = max(1, int(0.25 * P.fps))
        for ax, v in vel.items():
            idx = np.where(np.abs(v) > 0.25)[0]       # px per frame: below this the camera is at rest
            sgn = np.sign(v[idx])
            # a turn-around without coming to rest (opposite moves < 0.25 s apart) reads as wobble;
            # a designed move after a settle (zoom in, hold, zoom out) does not
            rev += int(np.sum((sgn[1:] != sgn[:-1]) & (np.diff(idx) <= gap)))
        rate = rev / max(s.dur, 1e-6)
        if rate > 0.25 and rev >= 2:
            R.add("WARN", "camera", f"camera turns around {rev} times in {s.dur:.1f}s (reads as wobble/shake); "
                  "use glide/travel/follow, drift only with period >= 16 s", t=s.t0)
        shakes = [m for m in cam.pos.mods if isinstance(m, _WindowWiggle)]
        punches = [m for m in cam.zoom.mods if isinstance(m, Pulse)]
        if shakes:
            R.add("WARN", "camera", f"{len(shakes)} camera shake(s): only for impacts the brief asks for", t=s.t0)
        if len(punches) > max(2, s.dur / 4):
            R.add("WARN", "camera", f"{len(punches)} zoom punches in {s.dur:.1f}s: frequent punches read as shake", t=s.t0)


SPACE_DEFAULTS = {"flat": {"planes": 1, "shot_sizes": 1, "angles": 1},
                  "2.5d": {"planes": 3, "shot_sizes": 2, "angles": 1}}


def _clusters_1d(vals, gap):
    """Number of groups in sorted values where neighbours closer than `gap` join one group."""
    v = sorted(vals)
    if not v:
        return 0
    n = 1
    for a, b in zip(v, v[1:]):
        if b - a > gap:
            n += 1
    return n


def _angle_setups(samples, tol=12.0):
    """Distinct camera orientations (rx, ry, roll) among samples, greedy with an L-inf tolerance."""
    reps = []
    for a in samples:
        if not any(max(abs(a[i] - r[i]) for i in range(3)) <= tol for r in reps):
            reps.append(a)
    return len(reps)


def _scene_space(P, s, step=0.1):
    """Measure one scene: depth planes on screen, camera moves, setups."""
    cam = s.camera
    n = max(2, int(s.dur / step) + 1)
    ts = [min(s.dur - 1e-3, k * step) for k in range(n)]
    frame = skia.Rect.MakeWH(P.W, P.H)
    planes, scales, angles, ground = [], [], [], False
    use3d = s.uses_3d()
    for t in ts:
        D = cam.focal / max(0.01, cam.zoom.at(t))
        logs = []
        for l in s.children:
            if l.kind in PROXY_KINDS or l.kind in AMBIENT_KINDS or l.kind == "background" or l.kind in BACKDROP_KINDS \
                    and l.kind != "floor":
                continue
            if not l.visible(t) or l.opacity.at(t) < 0.05:
                continue
            b = l.local_bounds(t)
            if b is None:
                continue
            if use3d:
                H, _ = cam.homography_clip(t, l)
                if H is None:
                    continue
            else:
                H = l.matrix(t)
            r = H.mapRect(skia.Rect.MakeLTRB(*b))
            if not r.intersect(frame):
                continue
            if l.kind == "floor" or getattr(l, "ground", False):
                ground = True
                continue
            logs.append(math.log(max(1.0, D + l.depth.at(t))))
        planes.append(_clusters_1d(logs, math.log(1.08)))
    # setups: the camera at the start and the end of every continuous segment (between cuts);
    # sampling inside a move would count every in-between size and angle
    bounds = [0.0] + sorted(c for c in cam.cuts if 0 < c < s.dur) + [s.dur]
    moves = set()
    med_planes = float(np.median(planes)) if planes else 0.0
    for a, b in zip(bounds, bounds[1:]):
        for t in (a + 1e-3, b - 2e-3):
            scales.append(math.log(max(1e-3, cam.zoom.at(t) * cam.lens.at(t))))
            angles.append((cam.rx.at(t), cam.ry.at(t), cam.rotation.at(t)))
        seg = [t for t in ts if a + 1e-3 < t < b - 1e-3]
        if len(seg) < 2:
            continue
        # keyed values only: a slow drift() float is not a move
        rx = [cam.rx.base_at(t) for t in seg]
        ry = [cam.ry.base_at(t) for t in seg]
        zl = [cam.zoom.base_at(t) for t in seg]
        ln = [cam.lens.base_at(t) for t in seg]
        py = [cam.pos.base_at(t)[1] for t in seg]
        px = [cam.pos.base_at(t)[0] for t in seg]
        prod = [a * b for a, b in zip(zl, ln)]
        zr, lr = max(zl) / max(1e-3, min(zl)), max(ln) / max(1e-3, min(ln))
        if zr > 1.15 and lr > 1.15 and max(prod) / max(1e-3, min(prod)) < 1.2:
            moves.add("dolly_zoom")
        elif zr > 1.12:
            moves.add("dolly" if med_planes >= 2 or ground else "zoom")
        elif lr > 1.12:
            moves.add("zoom")
        if max(ry) - min(ry) > 6 or (max(rx) - min(rx) > 6 and max(py) - min(py) < 0.05 * P.H):
            moves.add("orbit")
        if max(py) - min(py) > 0.03 * P.H and max(rx) - min(rx) > 4:
            moves.add("crane")
        if math.hypot(max(px) - min(px), max(py) - min(py)) > 0.12 * P.W and (med_planes >= 2 or ground):
            moves.add("truck")
    return {"planes": med_planes, "ground": ground, "scales": scales, "angles": angles, "moves": moves,
            "cuts": len([c for c in cam.cuts if 0 < c < s.dur])}


def check_space(P, R):
    """Is the film shot in a space or laid out on one plane? Measured from the scene graph:
    depth planes on screen (layers whose on-screen scale differs by > 8 % under the camera, plus
    the floor), camera moves inside each setup (dolly with parallax, orbit, crane, truck, dolly
    zoom), cuts between setups, distinct shot sizes (x1.4 apart) and angles (12 deg apart).
    design.yaml `space` declares the intent (motion.md 2b): a declared move that never happens
    or too few planes FAILs (the design promised a space); too few sizes or angles WARN. Without
    a `space` block, a film that is flat in every sense WARNs."""
    if not P.scenes:
        return
    raw = (P.design.raw or {}).get("space") or {}
    sp = {"mode": raw} if isinstance(raw, str) else dict(raw)
    mode = str(sp.get("mode", "")).lower()
    if mode == "3d":
        mode = "2.5d"            # the engine is 2.5D; 3d in older designs means the same intent
    if isinstance(sp.get("moves"), str):
        sp["moves"] = [sp["moves"]]
    per = [(s, _scene_space(P, s)) for s in P.scenes]
    scales = [x for _, m in per for x in m["scales"]]
    angles = [x for _, m in per for x in m["angles"]]
    sizes = _clusters_1d(scales, math.log(1.4))
    n_ang = _angle_setups(angles)
    moves = set().union(*[m["moves"] for _, m in per])
    cuts = sum(m["cuts"] for _, m in per)
    w = sum(s.dur * m["planes"] for s, m in per) / max(1e-6, sum(s.dur for s, _ in per))
    ground = any(m["ground"] for _, m in per)
    R.add("INFO", "space", f"{w:.1f} depth planes on screen (median, time-weighted){' + a floor' if ground else ''}; "
          f"camera moves: {', '.join(sorted(moves)) or 'none'}; {cuts} cut(s) between setups; "
          f"{sizes} shot size(s), {n_ang} angle(s)")
    if not mode:
        flat = w < 1.5 and not ground and not (moves - {"zoom"}) and n_ang <= 1
        if flat and P.duration > 6:
            R.add("WARN", "space", "flat film: one plane, the camera only pans and zooms, one angle. It reads as a "
                  "screen, not a shot: stage the layers in depth, give the camera a dolly/orbit/crane and 2-3 setups "
                  "(motion.md 2b), or declare `space: {mode: flat}` in design.yaml with a why")
        return
    if mode == "flat":
        R.add("INFO", "space", "flat by design (design.yaml space.mode)")
        return
    tgt = dict(SPACE_DEFAULTS.get(mode, SPACE_DEFAULTS["2.5d"]))
    tgt.update({k: v for k, v in sp.items() if k in tgt})
    planes_eff = w + (1 if ground else 0)
    if planes_eff + 0.25 < float(tgt["planes"]):
        R.add("FAIL", "space", f"design.yaml space.planes = {tgt['planes']}, the frames show {planes_eff:.1f} "
              "(median depth planes on screen incl. the floor): put layers at distinct depths (foreground, subject, "
              "background) where the camera looks")
    for mv_ in sp.get("moves") or []:
        if mv_ not in moves:
            R.add("FAIL", "space", f"design.yaml space.moves promises '{mv_}', the camera never does it "
                  f"(found: {', '.join(sorted(moves)) or 'none'})")
    if sizes < int(tgt["shot_sizes"]):
        R.add("WARN", "space", f"{sizes} shot size(s), design.yaml asks for {tgt['shot_sizes']}: wide / medium / close "
              "(camera.shot or a dolly that changes the size)")
    if n_ang < int(tgt["angles"]):
        R.add("WARN", "space", f"{n_ang} camera angle(s), design.yaml asks for {tgt['angles']}: high, low, three-quarter "
              "(camera.shot(angle=, side=), orbit, crane)")
    if not (moves - {"zoom"}) and cuts == 0:
        R.add("FAIL", "space", f"space.mode is {mode} but the camera only pans and zooms: no dolly, crane, small orbit "
              "or cut to a new setup, so the planes never separate")


def _keystone(cam, l, t):
    """How much perspective bends a flat layer: the larger ratio of opposite edges of its
    projected outline (1.0 = no bend). A plane parallel to the picture plane is never bent; a
    small tilt seen from near bends it as much as a big tilt seen from far."""
    b = l.local_bounds(t)
    if b is None:
        return 1.0
    H = cam.homography(t, l)
    if H is None:
        return 1.0
    pts = [H.mapXY(x, y) for x, y in ((b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3]))]
    d = lambda a, c: math.hypot(a.x() - c.x(), a.y() - c.y())
    top, right, bottom, left = d(pts[0], pts[1]), d(pts[1], pts[2]), d(pts[2], pts[3]), d(pts[3], pts[0])
    r1 = max(top, bottom) / max(1e-6, min(top, bottom))
    r2 = max(left, right) / max(1e-6, min(left, right))
    return max(r1, r2)


def check_type_scale(P, R):
    """Type-led films lose their concept when the set and the camera shrink the words (one
    film's hook: "we lost the original concept with the big type"). In the key
    frames (P.keyframes) the biggest copy line should span at least half the frame width."""
    kf = [t for t, *_ in (getattr(P, "keyframes", None) or [])]
    if not kf:
        return
    small = []
    for t in kf:
        best = 0.0
        for s, anc, L in text_layers(P):
            if getattr(L, "text_role", "copy") != "copy":
                continue
            bx = _box(P, s, anc, L, t)
            if bx is not None:
                best = max(best, (min(bx[2], P.W) - max(bx[0], 0.0)) / P.W)
        if best < 0.5:
            small.append((t, best))
    if len(small) * 2 > len(kf):
        R.add("WARN", "type_scale", f"in {len(small)} of {len(kf)} key frames the biggest line spans under half the "
              f"frame width (e.g. {small[0][1]:.0%} at {small[0][0]:.1f}s). If the film is type-led, the word is the "
              "frame: 70-90 % of the width, the camera moves into it, not away from it")


def check_solo_word(P, R, step=0.25, min_share=0.8):
    """A word or a short line alone in the frame is the frame: 80-90 % of the width, in any style
    or scenario (a user correction: the words were at 72-74 % and should have been bigger). WARN
    when the only copy on screen is up to 3 words on one line and spans under 80 % of the width
    for 0.5 s or more. Interface films (type demo) are skipped by the caller."""
    low = {}
    t = 0.0
    while t < P.duration:
        vis = []
        for s, anc, L in text_layers(P):
            if not isinstance(L, Text) or getattr(L, "text_role", "copy") != "copy":
                continue
            bx = _box(P, s, anc, L, t)
            if bx is not None:
                vis.append((L, bx))
        if len(vis) == 1:
            L, bx = vis[0]
            n_words, n_lines = getattr(L.L, "n_words", 0), len(getattr(L.L, "lines", None) or [1])
            share = (min(bx[2], P.W) - max(bx[0], 0.0)) / P.W
            if 0 < n_words <= 3 and n_lines == 1 and share < min_share:
                low.setdefault(L.name, []).append((t, share, L.L.plain))
        t += step
    hits = [(v[0][0], max(x[1] for x in v), v[0][2]) for v in low.values() if len(v) * step >= 0.5]
    if hits:
        ex = "; ".join(f"'{_clip_words(txt, 4)}' at {t0:.1f}s, {w:.0%}" for t0, w, txt in sorted(hits)[:3])
        R.add("WARN", "type_scale", f"a word alone in the frame is small ({ex}): when the word is the whole idea of "
              "the frame it spans 80-90 % of the width", t=sorted(hits)[0][0])


def _clip_words(s, n):
    w = str(s).split()
    return " ".join(w[:n]) + (" ..." if len(w) > n else "")


def check_oblique(P, R, step=0.1, max_deg=15.0, max_hold=0.4, max_keystone=1.15):
    """2.5D stays head-on: a flat layer (text, card, photo, panel) turned more than 15 degrees
    away from the picture plane, by its own rx/ry or by the camera's angle, shows that it is
    paper. That is the PowerPoint 3D look ("from the side it already looks like a
    PowerPoint presentation"). FAIL when held >= 0.4 s on the subject or foreground planes (depth < 800, in
    focus), WARN for far or soft background sheets; a quick flip through that angle is a
    transition.
    Floors, backgrounds, beams, dust and layers declared allow('oblique', why=...) are skipped."""
    skip = BACKDROP_KINDS | AMBIENT_KINDS | PROXY_KINDS
    for s in P.scenes:
        if not s.uses_3d():
            continue
        cam = s.camera
        ts = np.arange(0.0, s.dur, step)
        for l in s.children:
            if l.kind in skip or getattr(l, "ground", False) or getattr(l, "billboard", False) or \
                    "oblique" in getattr(l, "allowed", set()):
                continue
            run, worst, t_first = 0.0, 0.0, None
            for t in ts:
                if not l.visible(t) or l.opacity.at(t) < 0.2:
                    run = 0.0
                    continue
                M = cam._view(t) @ core.layer_model(l, t)
                n = np.cross(M[:3, 0], M[:3, 1])
                nn = np.linalg.norm(n)
                if nn < 1e-9:
                    continue
                ang = math.degrees(math.acos(min(1.0, abs(n[2]) / nn)))
                ks = _keystone(cam, l, t)
                if ks > max_keystone:
                    ang = max(ang, max_deg + 0.01)        # a near camera bends the layer: same failure
                if ang > max_deg:
                    run += step
                    worst = max(worst, ang)
                    if t_first is None or run <= step + 1e-9:
                        t_first = t if run <= step + 1e-9 else t_first
                    if run >= max_hold:
                        # what the eye reads (subject and foreground planes, in focus) FAILs; a far,
                        # soft background sheet at an angle is a WARN
                        soft = l.depth.at(t) >= 800 or cam.dof_px(t, l.depth.at(t)) > 6
                        if ks > max_keystone:
                            msg = (f"'{l.name}' is bent by perspective (one edge {ks:.2f}x the opposite one) for >= "
                                   f"{max_hold:g}s: the camera is too near or too low. Close-ups through the lens "
                                   "(camera.shot does it), no dolly zoom on type")
                        else:
                            msg = (f"'{l.name}' is turned {worst:.0f} deg away from the camera for >= {max_hold:g}s: a "
                                   "flat layer seen from the side reads as PowerPoint 3D. Keep the camera and the layer "
                                   "within 15 deg of head-on, show depth by parallax, focus and light")
                        R.add("WARN" if soft else "FAIL", "oblique", msg, t=s.t0 + t_first, layer=f"{s.name}/{l.name}")
                        break
                else:
                    run, worst = 0.0, 0.0


def check_spectrum(P, R, mix_path):
    """Spectral balance of the mix against the analysed references (motion-lib INDEX):
    references keep the sub (< 60 Hz) at -6..-37 dB of total power and the mids (250 Hz-2 kHz)
    at -2..-5 dB; our iteration-2 beds had sub -3 dB and mids -17 dB (muddy, dated)."""
    if not mix_path or not os.path.exists(mix_path):
        return
    import analyze
    sr = 22050
    x = analyze._audio(mix_path, sr)
    if len(x) < sr:
        return
    _, S, _ = analyze._onset_env(x, sr)
    f = np.fft.rfftfreq(1024, 1 / sr)
    Pw = (S ** 2).sum(axis=0)
    band = lambda a, b: 10 * np.log10(Pw[(f >= a) & (f < b)].sum() / Pw.sum() + 1e-12)
    sub, mid, pres = band(0, 60), band(250, 2000), band(2000, 6000)
    bass, air = band(60, 250), band(6000, 11025)
    R.add("INFO", "spectrum", f"power share, dB: sub {sub:.0f} / bass {bass:.0f} / mids {mid:.0f} / presence {pres:.0f} / "
          f"air {air:.0f} (references: sub -6..-37, mids -2..-5, presence -15..-18, air -17..-24); judge by ear")
    if sub > -6:
        R.add("WARN", "spectrum", f"sub (< 60 Hz) is {sub:.1f} dB of the mix (references -6..-37): muddy; "
              "lower bass/kick/impacts or keep sound.bed_eq on")
    if mid < -12:
        R.add("WARN", "spectrum", f"mids (250 Hz-2 kHz) at {mid:.1f} dB (references -2..-5): the bed sounds hollow")
    if pres < -24:
        R.add("WARN", "spectrum", f"presence (2-6 kHz) at {pres:.1f} dB (references -15..-18): dull")


def check_sound_density(P, R):
    """Sound should follow the pulse, not every visual event: references put a sound under
    20-55 % of visual hits; ours had ~70 % and read as 'force-fitted' (feedback 2026-10-08)."""
    snd = P.design.sound or {}
    ev = [e for e in P.all_events() if e.kind not in ("music", "marker")]
    if not ev or P.duration <= 0:
        return
    rate = len(ev) / P.duration
    cap = float(snd.get("max_sfx_per_s", 1.0))
    manual = [e for e in ev if getattr(e, "source", "") != "auto"]
    R.add("INFO", "sound", "sound effects: " + ", ".join(f"{e.kind} {e.t:.2f}s" + (" (accent)" if e.accent else "")
                                                       for e in sorted(manual, key=lambda e: e.t)[:24])
          + (f" + {len(ev) - len(manual)} automatic" if len(ev) > len(manual) else ""))
    if rate > cap:
        R.add("WARN", "sound", f"{len(ev)} sound effects in {P.duration:.1f}s ({rate:.1f}/s > {cap:g}/s): keep SFX "
              "for transitions and key moments, let small moves ride the music")


def check_sync(P, R, mix_path=None):
    fr = 1.0 / P.fps
    snd = P.design.sound or {}
    events = P.all_events()
    if snd.get("music", True):
        for e in events:
            if e.accent:
                d = abs(e.t - P.snap(e.t, 2))
                if d > fr + 1e-6:
                    R.add("FAIL", "sync", f"accent '{e.kind}' {d * 1000:.0f} ms off the beat grid ({P.bpm:g} BPM)", t=e.t)
        for s in P.scenes[1:]:
            st = s.t0
            d = abs(st - P.snap(st, 2))
            if d > 2 * fr:
                R.add("WARN", "sync", f"scene '{s.name}' change is {d * 1000:.0f} ms off the beat grid", t=st)
    if mix_path and os.path.exists(mix_path):
        sys.path.insert(0, HERE)
        from audio.dsp import read_wav
        x, sr = read_wav(mix_path)
        m = np.abs(x).mean(axis=1)
        hop = int(sr / 200)
        env = np.array([m[i:i + hop].max() for i in range(0, len(m) - hop, hop)])
        perc = {"click", "type", "tick", "impact", "hit", "pop", "blip", "glitch", "kick", "crash", "sub_hit", "sub"}
        cands = [e for e in events if e.kind in perc]
        if len(cands) > 40:
            idx = np.linspace(0, len(cands) - 1, 40).astype(int)
            cands = [cands[i] for i in idx]
        miss = 0
        for e in cands:
            i = int(e.t * 200)
            pre = env[max(0, i - 6):max(1, i - 1)].mean() if i > 1 else 0
            post = env[i:i + 7].max() if i < len(env) else 0
            if post < pre * 1.15 + 1e-4:
                miss += 1
        if cands and miss / len(cands) > 0.25:
            R.add("WARN", "sync", f"{miss}/{len(cands)} percussive SFX have no clear transient at their frame")


def check_loudness(P, R, audio_dir, video=None):
    """Measured on the delivered file when there is one (AAC can raise the true peak)."""
    snd = P.design.sound or {}
    if video and os.path.exists(video):
        sys.path.insert(0, HERE)
        from audio.master import ffmpeg_loudness
        m = ffmpeg_loudness(video)
        if m.get("I") is not None:
            tgt = float(snd.get("loudness", -14))
            tp = float(snd.get("true_peak", -1))
            if abs(m["I"] - tgt) > 0.5:
                R.add("FAIL", "loudness", f"{os.path.basename(video)}: integrated {m['I']} LUFS, target {tgt}")
            if m.get("TP") is not None and m["TP"] > tp + 0.05:
                R.add("FAIL", "loudness", f"{os.path.basename(video)}: true peak {m['TP']} dBTP > {tp}")
            R.add("INFO", "loudness", f"{os.path.basename(video)}: {m['I']} LUFS, true peak {m.get('TP')} dBTP "
                  f"(target {tgt} / {tp})")
            return
    rp = os.path.join(audio_dir, "audio_report.json")
    if not os.path.exists(rp):
        R.add("WARN", "loudness", "no audio report (audio not rendered)")
        return
    rep = json.load(open(rp))
    snd = P.design.sound or {}
    tgt = float(snd.get("loudness", -14))
    tp = float(snd.get("true_peak", -1))
    I_ = rep.get("ffmpeg_I", rep.get("lufs"))
    TP = rep.get("ffmpeg_TP", rep.get("true_peak_db"))
    if I_ is None or abs(I_ - tgt) > 0.5:
        R.add("FAIL", "loudness", f"integrated {I_} LUFS, target {tgt}")
    if TP is None or TP > tp + 0.05:
        R.add("FAIL", "loudness", f"true peak {TP} dBTP > {tp}")
    for w in rep.get("warnings", []):
        R.add("WARN", "audio", w)


JUMP_RATIO = 3.0      # a frame change this many times larger than both neighbours is a single-frame jump
JUMP_FLOOR = 0.02     # ...and at least this mean change (0..1): grain and slow drifts never count
GHOST_PX = 10.0       # sub-frame spacing (px at 1080 on the short side) where motion blur shows as copies


def check_ghosts(P, R):
    """Double copies on fast moves: motion blur averages n sub-frames, and when a layer moves
    more than GHOST_PX between two of them the eye sees n copies, not a streak. Measured from the project, frame by frame, wherever blur is on."""
    from engine.render import _mb_settings, _cut_clamp, _camera_pan_px
    lim = GHOST_PX * min(P.W, P.H) / 1080.0
    fps = float(P.fps)
    n_fr = int(P.duration * fps)
    stride = 2 if n_fr > 900 else 1
    leaves = [(s, anc, l) for s, anc, l in chains(P)
              if not isinstance(l, Group) and l.kind != "background" and not getattr(l, "screen_space", False)]
    worst = {}
    for k in range(0, n_fr, stride):
        t = k / fps
        mb = _mb_settings(P, t)
        if not mb or mb.get("samples", 0) < 2:
            continue
        n = int(mb["samples"])
        half = mb.get("shutter", 180) / 360.0 / fps / 2
        lo, hi = _cut_clamp(P, t, half)
        clamped = lo > t - half + 1e-9 or hi < t + half - 1e-9
        px, py = (0.0, 0.0) if clamped else _camera_pan_px(P, t, 2 * half, 1.0)
        bridged = max(abs(px), abs(py)) / (n - 1) > 2.5
        for s, anc, l in leaves:
            if s is not None and not (s.t0 <= t < s.t1):
                continue
            a, b = _box(P, s, anc, l, lo), _box(P, s, anc, l, hi)
            if a is None or b is None or (a[2] - a[0]) > 1.5 * P.W or (a[3] - a[1]) > 1.5 * P.H:
                continue
            dv = [(b[i] - a[i], b[i + 1] - a[i + 1]) for i in (0, 2)]
            dist = max(math.hypot(x, y) for x, y in dv)
            if bridged:                    # frame() blurs along the camera pan: that part is a streak
                dist = min(dist, max(math.hypot(x - px, y - py) for x, y in dv))
            gap = dist / (n - 1)
            if gap > lim:
                nm = f"{s.name if s else 'overlay'}/{l.name}"
                w = worst.get(nm)
                if w is None or gap > w[1]:
                    worst[nm] = (t, gap, dist, n, w[4] + 1 if w else 1)
                else:
                    worst[nm] = (w[0], w[1], w[2], w[3], w[4] + 1)
    k1080 = 1080.0 / min(P.W, P.H)
    for nm, (t, gap, dist, n, cnt) in sorted(worst.items(), key=lambda kv: -kv[1][1])[:6]:
        R.add("WARN", "ghost", f"double copies: moves {dist * k1080:.0f}px during the shutter in {n} sub-frames, "
              f"{gap * k1080:.0f}px apart ({cnt} frame(s)): raise the samples with P.blur_window(t0, t1, "
              f"{max(12, int(math.ceil(dist / lim)) + 1)}) or slow the move", t=t, layer=nm)


def check_flicker(P, R, video, final=False):
    """Brightness jumps, single-frame pops and oscillating tiles outside designed cuts and hits.
    FAIL on the final, WARN on previews (a transformation is either clean or replaced by a cut;
    as WARNs they were explained away in 5 films of 5)."""
    if not video or not os.path.exists(video):
        return
    lvl = "FAIL" if final else "WARN"
    tail = "" if final else " (FAILs the final)"
    fix = (": raise the blur samples there (P.blur_window), retime the move, or replace the transformation "
           "with a hard cut on the beat")
    W = 96
    info = probe(video)
    vs = next((s for s in info.get("streams", []) if s["codec_type"] == "video"), None)
    if not vs:
        return
    H = int(round(W * vs["height"] / vs["width"] / 2) * 2)
    fps = frame_rate(vs["r_frame_rate"])
    if fps <= 0:
        return
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-vf", f"scale={W}:{H}", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], capture_output=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, H, W).astype(np.float32) / 255
    if len(fr) < 4:
        return
    mean = fr.mean(axis=(1, 2))
    d = np.abs(np.diff(mean))
    cuts = set()
    for s in P.scenes:
        cuts.add(int(round(s.t0 * fps)))
        if s.transition:
            for k in range(int(s.t0 * fps) - 1, int((s.t0 + s.transition.dur) * fps) + 2):
                cuts.add(k)
    for s in P.scenes:
        for c in s.camera.cuts:
            k = int(round((s.t0 + c) * fps))
            cuts.update(range(k - 1, k + 2))
    for name, tr in P.fx_tracks.items():
        for k in range(len(fr)):
            if tr.at(k / fps) > 0.05:
                cuts.update({k - 1, k, k + 1})
    # while the camera itself moves fast (a travel, a push) big shapes sweep across the tiles and
    # their brightness goes up and down: that is the picture passing, not flicker (tests/
    # handoff_demo 4.4 s, a push past giant letters, 2026-11-26). A camera that turns back is
    # QA `camera`; copies of a too-coarse blur are QA `ghost`
    k1080 = 1080.0 / min(P.W, P.H)
    for k in range(len(fr)):
        t = k / fps
        for s in P.scenes:
            if s.t0 <= t < s.t1 and s.camera.active and s.camera.speed_px(t - s.t0, 0.5 / fps) * k1080 > 20:
                cuts.update({k - 1, k, k + 1})
                break
    # designed hits (sounded events, flash frames, word slams) are not flicker
    for e in P.all_events():
        k = int(round(e.t * fps))
        cuts.update(range(k - 2, k + 3))
    for s_, anc, l in chains(P):
        ho = getattr(l, "flood", None) or getattr(l, "handoff", None)     # Flood / through_letter: designed
        if ho and s_ is not None:
            base = s_.t0 + group_offset(anc)
            cuts.update(range(int((base + ho["t"]) * fps) - 1, int((base + (ho["end"] or ho["t"] + 1.0)) * fps) + 2))
        if l.kind in ("background", "kinetic_words") or l.name.startswith(("Flash", "Word")):
            base = (s_.t0 if s_ else 0.0) + group_offset(anc)
            for tt in (l.start, l.end):
                if tt is not None:
                    k = int(round((base + tt) * fps))
                    cuts.update(range(k - 2, k + 3))
    jumps = [i for i in np.nonzero(d > 0.12)[0] if i + 1 not in cuts and i not in cuts]
    # a one-way step in brightness or one frame unlike its neighbours is usually a hard cut the
    # scene graph does not know about (a flood, a world flip): WARN only, a cut is allowed
    for i in jumps[:5]:
        R.add("WARN", "flicker", f"global brightness jump {d[i]:.2f} between frames: a cut on the beat is fine, "
              "a half-done transformation is not", t=(i + 1) / fps)
    # single-frame jumps: one frame changes 3x more than both neighbours (a pop: a stray key, a
    # layer that starts or ends without an entrance, a cut a frame off its beat)
    e = np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2))
    spikes = [i for i in range(1, len(e) - 1)
              if e[i] > JUMP_FLOOR and e[i] >= JUMP_RATIO * max(e[i - 1], e[i + 1], 1e-4)
              and not ({i, i + 1} & cuts) and i not in jumps[:5]]   # a brightness jump is reported above
    for i in spikes[:5]:
        R.add("WARN", "jump", f"single-frame jump: the picture changes {e[i] / max(e[i - 1], e[i + 1], 1e-4):.0f}x more "
              "than on the frames around it (a pop: a stray key, a layer that starts or ends without an entrance, "
              "or a cut a frame off its beat)", t=(i + 1) / fps)
    gy, gx = 6, 6
    th, tw = H // gy, W // gx
    tiles = fr[:, :th * gy, :tw * gx].reshape(len(fr), gy, th, gx, tw).mean(axis=(2, 4))
    dd = np.diff(tiles, axis=0)
    osc = (np.sign(dd[1:]) * np.sign(dd[:-1]) < 0) & (np.abs(dd[1:]) > 0.06) & (np.abs(dd[:-1]) > 0.06)
    hits = np.nonzero(osc.reshape(len(osc), -1).any(axis=1))[0]
    hits = [i for i in hits if (i + 1) not in cuts and (i + 2) not in cuts]
    # brightness that goes up, down, up in the same place: a wobble, a stutter, double copies of a
    # half-blurred move (a launch reel at 3.3 s; a product film at 0.3 s: the headline jumps right and
    # back as each word is appended). This is the defect: FAIL on the final
    if len(hits) > 2:
        R.add(lvl, "flicker", f"{len(hits)} frames with oscillating tile brightness (flicker: something jumps back and "
              f"forth), first at {(hits[0] + 1) / fps:.2f}s{tail}{fix}", t=(hits[0] + 1) / fps)


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
                       capture_output=True, text=True)
    return json.loads(r.stdout or "{}")


def frame_rate(rate):
    """ffprobe rate string ("30000/1001", "60/1", "0/0") -> fps; 0.0 when it cannot be read."""
    try:
        return float(Fraction(str(rate)))
    except (ValueError, ZeroDivisionError):
        return 0.0


def check_format(P, R, brief, video, final):
    end = max((sc.t1 for sc in P.scenes), default=0.0)
    if P.scenes and P.duration - end > 1.0 / P.fps + 1e-6:
        R.add("FAIL", "format", f"scenes end at {end:.2f}s but the video runs {P.duration:.2f}s: empty frames at the end")
    gaps = [(a.t1, b.t0) for a, b in zip(P.scenes, P.scenes[1:]) if b.t0 - a.t1 > 1.0 / P.fps + 1e-6]
    for a, b in gaps:
        R.add("FAIL", "format", f"gap between scenes {a:.2f}-{b:.2f}s (background only)", t=a)
    bd = brief.get("duration") or getattr(P, "target_duration", None)
    if bd and abs(float(bd) - P.duration) > 0.5:
        R.add("FAIL", "format", f"duration {P.duration:.1f}s vs brief {bd}s")
    if brief.get("aspect") and brief["aspect"] != P.aspect:
        R.add("FAIL", "format", f"aspect {P.aspect} vs brief {brief['aspect']}")
    if video and os.path.exists(video):
        info = probe(video)
        vs = next((s for s in info.get("streams", []) if s["codec_type"] == "video"), None)
        a = next((s for s in info.get("streams", []) if s["codec_type"] == "audio"), None)
        if vs is None:
            R.add("FAIL", "format", "no video stream")
            return
        if final:
            if min(vs["width"], vs["height"]) != 1080:
                R.add("FAIL", "format", f"final short side {min(vs['width'], vs['height'])}, expected 1080")
            if abs(frame_rate(vs["r_frame_rate"]) - P.fps) > 0.01:
                R.add("FAIL", "format", f"final fps {vs['r_frame_rate']}, expected {P.fps}")
        if a is None:
            R.add("FAIL", "format", "no audio stream")
        elif int(a.get("sample_rate", 0)) != 48000 or int(a.get("channels", 0)) != 2:
            R.add("FAIL", "format", f"audio {a.get('sample_rate')} Hz x{a.get('channels')}, expected 48000 x2")
        dur = float(info.get("format", {}).get("duration", 0))
        if abs(dur - P.duration) > 0.15:
            R.add("WARN", "format", f"file duration {dur:.2f}s vs project {P.duration:.2f}s")


DYN_DEFAULTS = {"calm": {"hit_interval": 1.6, "max_still": 2.0, "static_max": 0.25, "max_hold": 1.4},
                "medium": {"hit_interval": 1.0, "max_still": 1.2, "static_max": 0.12, "max_hold": 0.9},
                "fast": {"hit_interval": 0.7, "max_still": 0.8, "static_max": 0.06, "max_hold": 0.6}}
# brief type demo: the film holds still while the viewer reads the interface. A UI event is a
# 0.1-0.5 s move followed by a result to read (a toast, a dialog title: 2-5 words, 1 s + 0.4 s
# per word = 1.8-3 s), so up to ~30 % of the time is legitimately still and a freeze may last
# one reading time (2 s); one visible event every ~1.6 s and holds up to 1.4 s (the calm values).
DYN_DEMO = {"hit_interval": 1.6, "max_still": 2.0, "static_max": 0.30, "max_hold": 1.4}


def dyn_targets(P, brief=None):
    """Dynamics targets: tempo defaults, then design.yaml `dynamics`. For brief type demo the
    demo values are the floor (design.yaml may loosen them, not tighten them below the reading
    time of an interface)."""
    D = P.design
    tgt = dict(DYN_DEFAULTS.get(D.motion.tempo, DYN_DEFAULTS["medium"]))
    tgt.update({k: v for k, v in (D.dynamics or {}).items() if k in tgt})
    if brief_type(brief) == "demo":
        for k, v in DYN_DEMO.items():
            tgt[k] = max(float(tgt[k]), v)
    return tgt


# The energy at the end ("the energy does not drop at the end"): the motion
# of the last sixth of the film (at least 2 s) against the middle third, from analyze's
# energy_per_s. Measured on six films: a reel whose static end card the user disliked 0.06, the
# version whose ending the user liked 0.34, the approved finals 0.72-0.83.
ENERGY_WARN, ENERGY_FAIL = 0.35, 0.15


def check_energy(R, m, final=False):
    e = np.array(m.get("energy_per_s") or [], dtype=float)
    n = len(e)
    if n < 6:
        return
    mid = float(e[n // 3: 2 * n // 3].mean())
    k = max(2, n // 6)
    tail = float(e[-k:].mean())
    if mid <= 0:
        return
    r = tail / mid
    R.add("INFO", "energy", f"motion in the last {k} s is {r:.2f}x the middle of the film")
    msg = (f"the energy drops at the end: the last {k} s move {r:.2f}x as much as the middle (the last part "
           "moves at least as much; a number runs, parts move, the logo lands with an action and a hit, the end card "
           "keeps moving)")
    if r < ENERGY_FAIL:
        R.add("FAIL" if final else "WARN", "energy", msg + ("" if final else " (FAILs the final)"), t=m["duration_s"] - k)
    elif r < ENERGY_WARN:
        R.add("WARN", "energy", msg, t=m["duration_s"] - k)


def check_dynamics(P, R, video, brief=None, final=False):
    """Is the video alive? Measured on the rendered file (analyze.metrics), compared with
    design.yaml `dynamics` (or tempo defaults; demo films: at least DYN_DEMO). Frozen time FAILs;
    too few big hits WARNs (what counts as a hit depends on the look, so it stays advisory)."""
    if not video or not os.path.exists(video):
        return
    from analyze import metrics
    m = metrics(video)
    check_energy(R, m, final)
    tgt = dyn_targets(P, brief)
    R.add("INFO", "dynamics", f"frozen {m['static_pct']}% of the time (target <= {tgt['static_max'] * 100:.0f}%), longest "
          f"freeze {m['longest_still_s']}s (<= {tgt['max_still']}s), {m['hits']} big hits in {m['duration_s']}s "
          f"(median gap {m['hit_interval_s']}s, target ~{tgt['hit_interval']}s), motion density {m['motion_density_pct']}%")
    st = m["static_pct"] / 100
    if st > tgt["static_max"] * 1.6 + 0.03:
        R.add("FAIL", "dynamics", f"the picture is frozen {m['static_pct']}% of the time (target <= {tgt['static_max'] * 100:.0f}%): "
              "add continuous motion (camera drift/push, hold zoom, a moving secondary element)")
    elif st > tgt["static_max"]:
        R.add("WARN", "dynamics", f"frozen {m['static_pct']}% of the time, target <= {tgt['static_max'] * 100:.0f}%")
    if m["longest_still_s"] > tgt["max_still"] * 2:
        R.add("FAIL", "dynamics", f"the picture freezes for {m['longest_still_s']}s (target <= {tgt['max_still']}s)")
    elif m["longest_still_s"] > tgt["max_still"]:
        R.add("WARN", "dynamics", f"longest freeze {m['longest_still_s']}s > {tgt['max_still']}s")
    check_settle(P, R, m, brief)
    hits, added = designed_hits(P, m)
    if added:
        R.add("INFO", "dynamics", f"{added} designed cut(s) counted as hits that the picture alone does not show "
              f"(a cut between two similar pages): {hits} hits in total")
    expected = m["duration_s"] / tgt["hit_interval"]
    if hits < expected * 0.5:
        # under half the beat: FAIL for a motion or viral film (a brand reel draft had 2 of ~24 and read
        # as very weak; approved finals measured 61-92 % of their target). A calm brief
        # loosens design.yaml `dynamics.hit_interval` with a why instead
        lvl = "WARN" if brief_type(brief) == "demo" or expected < 4 else "FAIL"   # under 4 beats: too short to judge
        R.add(lvl, "dynamics", f"{hits} big hits in {m['duration_s']}s, ~{expected:.0f} expected at one per "
              f"{tgt['hit_interval']}s: slams, cuts, flashes, punches, whips land the beats. If the film is calm by "
              f"design, set design.yaml dynamics.hit_interval (seconds between hits) with a why instead of adding hits")


def designed_hits(P, m, tol=0.1):
    """Measured hits plus the cuts the project declares (a scene that starts without a transition,
    s.camera.cut / shot) that the video measure missed: (total, added).
    Why (2026-12-01, a 10 s editorial reel): two hard cuts between pages of serif type on paper
    changed under 8 % of the frame, so analyze.metrics saw 0 hits; the agent spent four loops
    moving reveals around the cuts to make QA see them."""
    seen = [float(t) for t in m.get("hit_times", [])]
    designed = []
    for s in P.scenes:
        if s.t0 > 1e-6 and not (s.transition and s.transition.dur > 0):
            designed.append(s.t0)
        designed += [s.t0 + c for c in s.camera.cuts if 0 < c < s.dur]
    added = 0
    for c in sorted(designed):
        if not any(abs(c - t) <= tol for t in seen):
            seen.append(c)
            added += 1
    return m["hits"] + added, added


SETTLE_DEFAULT = {"motion": 0.8, "demo": 0.8, "viral": 0.5}


def check_settle(P, R, m, brief=None):
    """A key frame gets a beat to be read. For every cut, look back inside its shot: when something
    appeared mid-shot (a reveal, not the cut itself) and the frame kept changing until the cut,
    the last reveal had too little time on screen. WARN only, with the times: how long depends on
    the film, but every "too fast" a user sent on a brand film (the opening prompt twice, a copied
    code block, a progress bar) was this pattern.
    Target: design.yaml `dynamics.settle` (s), else 0.8 for motion and demo, 0.5 for viral."""
    dyn = (P.design.dynamics or {}) if getattr(P, "design", None) else {}
    need = float(dyn.get("settle", SETTLE_DEFAULT.get(brief_type(brief), 0.8)))
    rows = [x for x in m.get("settles", []) if x[2] < need]
    if not rows:
        return
    for cut_t, last_t, settle in rows[:6]:
        R.add("WARN", "settle", f"the frame keeps changing until the cut at {cut_t:.2f}s; what appeared at "
              f"{last_t:.2f}s had {settle:.2f}s on screen (target {need:.1f}s, design.yaml dynamics.settle). "
              f"Hold the key frame a beat longer, or say why the moment is a pure flip", t=cut_t)
    if len(rows) > 6:
        R.add("WARN", "settle", f"{len(rows) - 6} more cuts arrive before their frame settles")


def check_literal_times(P, R, root):
    """Times in video.py written as seconds do not follow the voice: when it was re-generated with
    another speaker (a brand film) every literal had to be moved by hand. With a voice in
    data/words.json, count them and point to P.words (engine/words.py)."""
    import ast
    vp = os.path.join(root, "video.py")
    if not os.path.exists(os.path.join(root, "data", "words.json")) or not os.path.exists(vp):
        return
    try:
        tree = ast.parse(open(vp, encoding="utf-8").read())
    except SyntaxError:
        return
    timed = {"key", "cut", "glide", "travel", "sfx", "blur_window", "typewriter", "draw_on", "grow", "fade_in",
             "fade_out", "punch", "morph_to", "sheen", "shot", "dolly"}
    n = 0
    lines = []

    def lit(node):
        return isinstance(node, ast.Constant) and isinstance(node.value, float) and node.value >= 1.0

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
        hit = name in timed and node.args and lit(node.args[0])
        hit = hit or any(k.arg in ("start", "end", "t", "t0") and lit(k.value) for k in node.keywords)
        if hit:
            n += 1
            if len(lines) < 5:
                lines.append(str(node.lineno))
    if n > 15:
        R.add("WARN", "literal_times", f"{n} times in video.py are written as seconds (lines {', '.join(lines)}, ...): "
              "they will not follow the voice when a take, a speaker or a pause changes. Anchor them on the "
              "words: P.words.t(\"word\", phrase=N) (api.md, Words)")


def _saturated(c):
    r, g, b = c[:3]
    mx, mn = max(r, g, b), min(r, g, b)
    return mx > 0.35 and (mx - mn) / max(mx, 1e-3) > 0.45


def check_look(P, R, video, n=16, final=False):
    """Does the picture have light and colour, or is it grey-on-grey? Measured on frames of
    the rendered file: the darkest and lightest 1% of pixels (a designed frame has real darks
    and real lights) and how often the saturated accent is on screen. A flat film and an accent
    the design promises but does not show FAIL the final (the grey film, history.md); lifted
    blacks and a missing white stay WARNs (a brand ground may be navy or paper). A brand without
    a saturated accent (design.yaml accent unsaturated) skips the accent check."""
    if not video or not os.path.exists(video):
        return
    try:
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                                   capture_output=True, text=True).stdout.strip() or 0)
    except Exception:
        return
    if dur <= 0:
        return
    w = 480
    h = int(round(w * P.H / P.W / 2)) * 2
    ts = [dur * (k + 0.5) / n for k in range(n)]
    flat, lifted, dull, accent_frames = [], [], [], 0
    dark_design = luminance(color("bg")) < 0.5
    has_accent = "accent" in P.design.palette and _saturated(P.design.palette["accent"])
    lvl = "FAIL" if final else "WARN"
    tail = "" if final else " (FAILs the final)"
    for t in ts:
        raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", video, "-frames:v", "1",
                              "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        if len(raw) != w * h * 3:
            continue
        img = np.frombuffer(raw, np.uint8).reshape(h, w, 3).astype(np.float32) / 255.0
        lum = img @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        p1, p99 = np.percentile(lum, 1), np.percentile(lum, 99)
        if p99 - p1 < 0.55:
            flat.append((t, p1, p99))
        if dark_design and p1 > 0.09:
            lifted.append((t, p1))
        if not dark_design and p99 < 0.86:
            dull.append((t, p99))
        mx, mn = img.max(-1), img.min(-1)
        sat = (mx - mn) / np.maximum(mx, 1e-3)
        if ((sat > 0.45) & (mx > 0.35)).mean() > 0.002:
            accent_frames += 1
    if len(flat) >= max(2, n // 4):
        ex = ", ".join(f"{t:.1f}s ({a:.2f}-{b:.2f})" for t, a, b in flat[:4])
        R.add(lvl, "look", f"{len(flat)} of {n} sampled frames are flat: the darkest and lightest 1% of pixels are less "
              f"than 0.55 apart in luminance, e.g. {ex}. Give the frame a light source and a real dark: KeyLight, "
              f"a darker ground, a white object, a soft shadow (references/art_direction.md, Light and material){tail}",
              t=flat[0][0])
    if len(lifted) >= max(2, n // 4):
        R.add("WARN", "look", f"lifted blacks in {len(lifted)} of {n} frames (darkest 1% at {lifted[0][1]:.2f}, near-black is "
              f"< 0.06): a dark design without a real black looks washed out", t=lifted[0][0])
    if len(dull) >= max(2, n // 4):
        R.add("WARN", "look", f"no real white in {len(dull)} of {n} frames (lightest 1% at {dull[0][1]:.2f}): a light design "
              f"still needs one bright object or highlight", t=dull[0][0])
    if has_accent and accent_frames < n * 0.4:
        # under 20 %: the grey film of history.md (the accent in 2 of 16 frames) FAILs the final
        a_lvl = lvl if accent_frames < n * 0.2 else "WARN"
        R.add(a_lvl, "look", f"the saturated accent is on screen in {accent_frames} of {n} sampled frames: the film reads "
              f"grey. Spend the accent on the moving element, the key word or the light"
              f"{tail if a_lvl == 'FAIL' or accent_frames < n * 0.2 else ''}")
    R.add("INFO", "look", f"{n} frames: {len(flat)} flat, {len(lifted) if dark_design else len(dull)} without a real "
          f"{'black' if dark_design else 'white'}, accent visible in {accent_frames}"
          + ("" if has_accent else " (the palette has no saturated accent: accent share not checked)"))


def _lab(rgb):
    """sRGB 0..1 (..., 3) -> CIE Lab (D65)."""
    c = np.asarray(rgb, dtype=np.float64)[..., :3]
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    xyz = c @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]])
    xyz = xyz / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def _hex6(c):
    return "#%02X%02X%02X" % tuple(int(round(float(x) * 255)) for x in c[:3])


def _chromatic(c, s_min=0.35, v_min=0.35):
    mx, mn = max(c[:3]), min(c[:3])
    return mx > v_min and (mx - mn) / max(mx, 1e-3) > s_min


def check_palette(P, R, video, brief, final=False, n=12):
    """Colours come only from the brand (a user correction: a colour the brand does not have was
    out of place and the film lost the brand's palette). Two parts:
    - design.yaml: a chromatic palette colour whose why says [DESIGN DECISION] (not from the brand
      sources) FAILs the final, WARNs a preview, until the user's OK is recorded in brief.yaml
      `accepted` (check: palette, colour: "#RRGGBB"). Neutrals (greys, paper, near-black) pass.
    - the rendered film: a chromatic colour covering a visible part of the frames that is far from
      every palette colour WARNs (a hard-coded hex, a photo, a data colour nobody declared)."""
    raw = P.design.raw.get("palette") or {}
    lvl = "FAIL" if final else "WARN"
    for role, v in raw.items():
        if role == "why" or role not in P.design.palette:
            continue
        why = str(v.get("why", "")) if isinstance(v, dict) else ""
        rgb = P.design.palette[role]
        if _chromatic(rgb) and "DESIGN DECISION" in why.upper():
            R.add(lvl, "palette", f"palette.{role} {_hex6(rgb)} is not a brand colour (its why says DESIGN DECISION): "
                  "colours come only from the brand. Use a brand colour, or ask the user and record their OK in "
                  f"brief.yaml accepted (check: palette, colour: \"{_hex6(rgb)}\")" + ("" if final else " (FAILs the final)"))
    if not video or not os.path.exists(video):
        return
    pal = {r: c for r, c in P.design.palette.items() if _chromatic(c, 0.2, 0.2)}
    if not pal:
        return
    try:
        dur = float(probe(video).get("format", {}).get("duration", 0))
    except Exception:
        return
    if dur <= 0:
        return
    w = 160
    h = int(round(w * P.H / P.W / 2)) * 2
    raw_px = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", video, "-vf", f"fps={n / dur:.5f},scale={w}:{h}",
                             "-frames:v", str(n), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    k = len(raw_px) // (w * h * 3)
    if k == 0:
        return
    img = np.frombuffer(raw_px[:k * w * h * 3], np.uint8).reshape(k, h, w, 3).astype(np.float32) / 255.0
    px = img.reshape(-1, 3)
    mx, mn = px.max(1), px.min(1)
    sel = (mx > 0.3) & ((mx - mn) / np.maximum(mx, 1e-3) > 0.35)
    if sel.mean() < 0.003:
        return
    cp = px[sel]
    r_, g_, b_ = cp[:, 0], cp[:, 1], cp[:, 2]
    mxs, mns = cp.max(1), cp.min(1)
    d = np.maximum(mxs - mns, 1e-6)
    hue = np.where(mxs == r_, ((g_ - b_) / d) % 6, np.where(mxs == g_, (b_ - r_) / d + 2, (r_ - g_) / d + 4)) * 60
    bins = (hue // 15).astype(int)
    # what the palette can produce on screen: its colours, blends of any two (gradients, light
    # falloff from one role to another, motion blur) and each one darkened or washed towards white
    allc = [np.array(c[:3], float) for c in P.design.palette.values()]
    cand, names = [], []
    for (r1, c1) in P.design.palette.items():
        a = np.array(c1[:3], float)
        for k in (1.0, 0.8, 0.6, 0.4):
            cand.append(a * k); names.append(r1)
        for k in (0.2, 0.4):
            cand.append(a + (1 - a) * k); names.append(r1)
        for b in allc:
            for s in (0.25, 0.5, 0.75):
                cand.append(a * (1 - s) + b * s); names.append(r1)
    pal_lab = _lab(np.array(cand))
    off = []
    for b in np.unique(bins):
        m = bins == b
        share = m.sum() / len(px)
        if share < 0.004:
            continue
        mean = cp[m].mean(0)
        de = np.sqrt(((pal_lab - _lab(mean)) ** 2).sum(1))
        j = int(np.argmin(de))
        if de[j] > 20:
            off.append((share, mean, names[j], float(de[j])))
    for share, mean, near, de in sorted(off, key=lambda x: -x[0])[:3]:
        R.add("WARN", "palette", f"{_hex6(mean)} covers {share * 100:.1f}% of the sampled frames and matches no palette colour "
              f"(nearest palette.{near}, difference {de:.0f}): declare it in design.yaml with its brand source, or remove it")


def check_music(P, R, final=False):
    """Synthesized music is the draft's placeholder, never the film's music (users called the
    synthesized bed muddy on two films). No `sound.track` and the composer on: WARN on previews,
    FAIL on the final, until the user gives a licensed track or accepts the bed in brief.yaml
    `accepted` (check: music)."""
    snd = P.design.sound or {}
    if snd.get("track") or not snd.get("music", True):
        return
    R.add("FAIL" if final else "WARN", "music",
          "the music is the synthesized bed: a placeholder only. Ask the user for a licensed track "
          "(design.yaml sound.track, `mv.py beats`)" + ("" if final else " (FAILs the final)"))


def check_lint(P, R, final):
    for m in P.design.lint():
        R.add("WARN", "lint", f"design.yaml: {m}")
    for w in sorted(set(F.WARNINGS)):
        R.add("WARN", "fonts", w)
    if final and getattr(P, "render_ss", 2) < 2:
        R.add("FAIL", "aliasing", "final render without 2x supersampling")


# ----------------------------------------------------------------------------- helpers

def norm(s):
    s = strip_markup(str(s)).replace(" ", " ").replace(" ", " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def short(s, n=48):
    s = s.replace("\n", " / ")
    return s if len(s) <= n else s[: n - 1] + "…"


def fmt_box(b):
    return "(" + ", ".join(f"{v:.0f}" for v in b) + ")"


def check_rights(P, R, root, brief, final):
    """Every external file has a source and a license in licenses/assets.yaml (scripts/rights.py).
    Commercial film (brief.yaml `use`, default commercial): a file with no record or a blocked
    row FAILs the final and WARNs the preview; open gaps WARN the final. Internal: WARN only."""
    import rights
    try:
        A = rights.audit(root, P)
    except Exception as e:                      # a broken ledger must not hide the other checks
        R.add("FAIL" if final else "WARN", "rights", f"licenses/assets.yaml could not be read: {e}")
        return
    commercial = rights.is_commercial(root, brief)
    hard = "FAIL" if (final and commercial) else "WARN"
    for g in rights.group_paths(A["missing"]):
        if g.startswith("refs/"):
            R.add(hard, "rights", f"{g}: reference material is on screen. refs/ never reaches the film: "
                                  "rebuild it in code or use a licensed file")
            continue
        R.add(hard, "rights", f"{g}: no record in licenses/assets.yaml (where it came from, its license). "
                              "Run `mv.py licenses <dir>` and fill in the stub")
    for r in A["rows"]:
        if r["status"] == "blocked":
            R.add(hard, "rights", f"{rights.label(r)}: {'; '.join(r['blocked'])}")
        elif r["status"] == "gap":
            R.add("WARN" if final else "INFO", "rights", f"{rights.label(r)}: {'; '.join(r['gaps'])}")
        if r["item"].get("files") and not r["files"]:
            R.add("INFO", "rights", f"ledger row '{rights.label(r)}' matches no file in the project")
    n = rights.summary(A)
    if A["rows"] or A["missing"]:
        R.add("INFO", "rights", f"{'commercial' if commercial else 'internal'} film: {n['ok']} cleared, {n['gap']} with gaps, "
                                f"{n['blocked']} blocked, {len(A['missing'])} file(s) unrecorded, {len(A['auto'])} free font family(ies)")
    if final and commercial and (A["rows"] or A["missing"]):
        led = os.path.join(root, "licenses", "assets.yaml")
        rd = os.path.join(root, "licenses", "README.md")
        if not os.path.exists(rd) or (os.path.exists(led) and os.path.getmtime(led) > os.path.getmtime(rd)):
            R.add("WARN", "rights", "licenses/README.md is missing or older than the ledger: run `mv.py licenses <dir>` "
                                    "before the handover")


TTS_FAST_SYL_S = 7.5        # [ASSUMPTION] the fastest line approved in testing ran 6.6 syl/s


def check_voice(P, R, root, brief, final):
    """Generated voice (brief.yaml voice: tts, scripts/audio/tts.py): assets/voice.wav matches the
    current voice_script, the mix reads it, every phrase fits before the next one, inside its
    scene and before the end, speech rate per phrase, takes Google clipped, the monthly counter."""
    if str(brief.get("voice")) != "tts":
        return
    from audio import tts as T
    hard = "FAIL" if final else "WARN"
    rep_p = os.path.join(root, "data", "voice_phrases.json")
    if not os.path.exists(rep_p) or not os.path.exists(os.path.join(root, "assets", "voice.wav")):
        R.add(hard, "voice", "brief.yaml voice: tts, but no generated voice yet: run `mv.py tts <dir>`")
        return
    rep = json.load(open(rep_p, encoding="utf-8"))
    rows = rep.get("phrases") or []
    try:
        plan = T.plan(root)
    except T.TTSError as e:
        R.add(hard, "voice", f"voice_script: {e}")
        return
    now = [(p["key"], p["text"], p["at"]) for p in plan]
    made = [(r["key"], r["text"], r.get("at")) for r in rows]
    if now != made:
        R.add(hard, "voice", "voice_script changed after the last `mv.py tts`: assets/voice.wav says the old "
                             "script. Run `mv.py tts <dir>` (new phrases need a new take, heard by the user)")
    snd = P.design.sound or {}
    if snd.get("voice") != "assets/voice.wav":
        R.add(hard, "voice", f"design.yaml sound.voice is {snd.get('voice')!r}: set it to assets/voice.wav, "
                             "otherwise the mix has no generated voice")
    if float(snd.get("voice_offset") or 0.0):
        R.add("WARN", "voice", "design.yaml sound.voice_offset is not 0: assets/voice.wav already starts at 0 s")
    scenes = [s for s in (getattr(P, "scenes", None) or [])]
    for r in rows:
        tag = f"phrase {r['n']} «{short(r['text'], 40)}»"
        if r["end"] > P.duration - 0.2:
            R.add("FAIL", "voice", f"{tag} ends at {r['end']:.2f}s, the film at {P.duration:.2f}s", t=r["start"])
        if r.get("pushed"):
            R.add("WARN", "voice", f"{tag} was moved {r['pushed']:.2f}s later: the previous phrase runs into its `at`",
                  t=r["start"])
        if len(scenes) > 1:
            host = next((s for s in scenes if s.t0 <= r["start"] < s.t1), None)
            if host is not None and r["end"] > host.t1 + 0.25:
                R.add("WARN", "voice", f"{tag} starts in scene '{getattr(host, 'name', '?')}' and runs "
                                       f"{r['end'] - host.t1:.2f}s past its end", t=r["start"])
        if r["syl_per_s"] > TTS_FAST_SYL_S:
            R.add("WARN", "voice", f"{tag}: {r['syl_per_s']:.1f} syllables/s, faster than any approved line "
                                   f"({TTS_FAST_SYL_S:g}): lower its rate or cut words", t=r["start"])
        if r.get("clipped"):
            R.add("WARN", "voice", f"{tag}: Google returned {r['clipped']} clipped samples in take {r['take']}: "
                                   f"listen, or `mv.py tts <dir> --retake {r['n']}`", t=r["start"])
    if rows:
        rates = ", ".join(f"{r['n']}: {r['syl_per_s']:.1f}" for r in rows)
        R.add("INFO", "voice", f"generated voice {rep.get('voice')}, {len(rows)} phrase(s), syllables/s per phrase {rates}. "
                               "Not heard by Claude: the user approves each take by ear")
    used, limit = T.usage(root)
    if used is not None:
        R.add("WARN" if used > 0.8 * limit else "INFO", "voice",
              f"Google TTS characters this month: {used:,} of {limit:,} (free tier 1M, refused above {limit:,})")


# FAILs of taste checks the user may accept for one film, in brief.yaml, with their own words:
#   accepted:
#     - {check: flicker, at: 3.3, why: "...", by: "user 2026-11-27: \"keep it, it is intended\""}
# `at` (seconds) limits it to one moment (+-0.5 s); without it the whole film. No `by`, no effect:
# the agent cannot accept a defect for the user.
# `dynamics` since 2026-11-30 (the hit counter misses soft hits on a calm ground; accept it per
# film rather than drop the check). Use `match` to accept one
# message only, e.g. {check: dynamics, match: "big hits", ...}, so a frozen-film FAIL still blocks.
ACCEPTABLE = {"flicker", "look", "palette", "energy", "music", "dynamics"}


def apply_accepted(R, brief):
    acc = [a for a in (brief.get("accepted") or []) if isinstance(a, dict) and a.get("by") and a.get("check")]
    for it in R.items:
        if it["level"] != "FAIL" or it["check"] not in ACCEPTABLE:
            continue
        for a in acc:
            if a["check"] != it["check"]:
                continue
            if a.get("at") is not None and (it["t"] is None or abs(float(a["at"]) - it["t"]) > 0.5):
                continue
            if a.get("colour") and str(a["colour"]).upper() not in it["msg"].upper():
                continue
            if a.get("match") and str(a["match"]).lower() not in it["msg"].lower():
                continue
            it["level"] = "WARN"
            it["msg"] += f" (accepted: {a['by']})"
            break


def load_brief(root):
    import yaml
    p = os.path.join(root, "brief.yaml")
    if os.path.exists(p):
        return yaml.safe_load(open(p, encoding="utf-8")) or {}
    return {}


def run(root, video=None, final=False, render=True, P=None, out_md=None):
    root = os.path.abspath(root)
    if P is None:
        P = load_project(os.path.join(root, "video.py"))
    brief = load_brief(root)
    R = Report()
    check_lint(P, R, final)
    check_language(P, R, brief)
    check_text(P, R, brief, render=render)
    check_copy(P, R, root, brief)
    check_forbidden(P, R)
    check_easing(P, R)
    check_choreography(P, R, brief)
    check_scale_zero(P, R)
    check_ui_timing(P, R, brief)
    check_allowances(P, R)
    check_camera(P, R)
    check_space(P, R)
    check_oblique(P, R)
    if brief_type(brief) != "demo":       # a demo is interface-led, not type-led
        check_type_scale(P, R)
        check_solo_word(P, R)
    check_strokes(P, R)
    check_sound_density(P, R)
    audio_dir = os.path.join(root, "out", "audio")
    check_sync(P, R, os.path.join(audio_dir, "mix.wav"))
    check_spectrum(P, R, os.path.join(audio_dir, "mix.wav"))
    check_loudness(P, R, audio_dir, video)
    check_flicker(P, R, video, final)
    check_ghosts(P, R)
    check_dynamics(P, R, video, brief, final)
    check_look(P, R, video, final=final)
    check_palette(P, R, video, brief, final)
    check_music(P, R, final)
    check_format(P, R, brief, video, final)
    check_voice(P, R, root, brief, final)
    check_literal_times(P, R, root)
    check_rights(P, R, root, brief, final)
    apply_accepted(R, brief)
    out_md = out_md or os.path.join(root, "out", "qa_final.md" if final else "qa_preview.md")
    os.makedirs(os.path.dirname(out_md), exist_ok=True)
    order = {"FAIL": 0, "WARN": 1, "INFO": 2}
    items = sorted(R.items, key=lambda i: (order[i["level"]], i["check"], i["t"] or 0))
    with open(out_md, "w", encoding="utf-8") as f:
        f.write(f"# QA {'final' if final else 'preview'}: {R.status}\n\n")
        if not items:
            f.write("- [PASS] all checks\n")
        for i in items:
            tt = f" @{i['t']:.2f}s" if i["t"] is not None else ""
            ly = f" [{i['layer']}]" if i["layer"] else ""
            f.write(f"- [{i['level']}] {i['check']}{tt}{ly}: {i['msg']}\n")
    with open(out_md.replace(".md", ".json"), "w", encoding="utf-8") as f:
        json.dump({"status": R.status, "items": items}, f, ensure_ascii=False, indent=1)
    return R.status, items, out_md


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--video")
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--no-render", action="store_true")
    a = ap.parse_args()
    st, items, path = run(a.project, a.video, a.final, not a.no_render)
    print(open(path, encoding="utf-8").read())
    sys.exit(1 if st == "FAIL" else 0)
