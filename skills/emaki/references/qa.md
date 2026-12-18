# QA: automated checks + your own frame review

Run automatically by `mv.py preview` and `mv.py final`; reports go to out/qa_preview.md and
out/qa_final.md. FAIL blocks delivery. WARN must be fixed or explained to the user. INFO lists
[DEMO COPY] for the storyboard.

Only the user can accept a FAIL of `flicker`, `look`, `palette`, `energy`, `music` or `dynamics`
for one film: ask them, then record their words in brief.yaml, and QA reports it as a WARN with
their quote:
```yaml
accepted:
  - {check: palette, colour: "#FF5B1F", why: "...", by: "user 2026-11-27: \"keep the orange\""}
  - {check: flicker, at: 3.3, why: "...", by: "user ...: \"...\""}   # at: one moment, +-0.5 s
```
`match: "big hits"` limits an entry to the messages that contain those words (accept the hit
count, not a frozen film). An entry without `by` does nothing.

## Automated (scripts/qa.py)

| check | rule | level |
|---|---|---|
| safe_zone | copy text inside 8% margins of the frame; only the part a container's clip leaves visible counts (a sheet below a phone screen, a list scrolled out) | FAIL |
| safe_zone | copy outside platform UI zones (Reels/TikTok/Shorts ad specs); the line names the element's worst box, the time span, the edge it crosses and by how many px (both safe_zone lines) | WARN |
| overflow / glyphs | no word wider than max_width; every glyph exists in the font | FAIL |
| reading_time | between reveal and exit (half the reveal counts), by `dynamics.text_pace`: `read` (default) 1 s + 0.4 s/word, at least 1.4 s, and over 7 words on one screen WARNs; `kinetic` 0.35 s for one or two words, 0.3 s/word for longer lines | FAIL / WARN |
| contrast | median text luminance vs real rendered background (worst decile) >= 4.5:1, measured while the text is fully opaque (inside a fading toast or modal: the middle of that stretch) | FAIL |
| occlusion | copy covered >12% by a layer drawn above it; layers of a UI overlay (Toast, Menu, Tooltip, Modal, Drawer) over other copy are skipped: covering is their job | WARN |
| forbidden | nothing from design.yaml fx.forbidden: fx, easing families, transitions, layer kinds, text modes | FAIL |
| brief_copy | src="brief" text equals a brief.yaml text (or its line); unused brief texts | FAIL / WARN |
| copy | AI tells in our own copy (src="invented" on screen, a kinetic phrase read as one line; our voice-over phrases): the "not X, but Y" reframe ("it's not about X, it's about Y", "this isn't about X"), empty promise words, stacks of short parallel fragments (a line splits only at . ! ? … before a space or the end, so "2.5.1", "$1.5M", "example.com" stay whole). Interface labels (text inside Button, Chip, Toast, Menu, Tooltip, Modal, Drawer, Input, Toggle, Window, Phone, or a Card unless set in the display role) are product UI: only the reframe is checked there ("Unlock", "Copy link / Copy as PNG" are what interfaces say). `mv.py copy` runs the same check on the storyboard at stage 1: hook candidates (each alone: alternatives are never a stack), the beat list's [DEMO COPY] cells (column "on-screen copy", "copy" or "text"), the voice-over and end-card sections, brief `voice_script`; it prints how many lines it read per source, skips placeholders (`<the line>`, "...") and fails without a storyboard.md. Rewrite the line or write why it stays | WARN |
| sync | accents on the BPM grid within one frame; scene changes near beats; SFX transients present | FAIL / WARN |
| music | design.yaml has no `sound.track` and the composer is on: the synthesized bed is a placeholder, not the film's music. WARN on previews, FAIL on the final (a user who wants the bed anyway accepts it in brief.yaml `accepted`, check: music) | FAIL / WARN |
| loudness | integrated -14 +-0.5 LUFS, true peak <= -1 dBTP (ffmpeg ebur128) | FAIL |
| flicker | oscillating tiles (brightness up, down, up in one place: a wobble, a stutter, double copies of a half-blurred move) outside cuts, glitch pulses and fast camera moves (there big shapes sweeping across the tiles are the picture passing): FAIL on the final, WARN on previews (a transformation is clean or it becomes a cut). A one-way global brightness jump is usually a cut: WARN | FAIL / WARN |
| jump | one frame changes 3x more than both neighbours (and > 2 % mean), outside cuts, sounded events, flashes and hand-offs: a stray key, a layer that starts or ends without an entrance, a cut off its beat | WARN |
| energy | motion of the last sixth of the film (at least 2 s) against the middle third (the energy does not drop at the end). Under 0.15x FAILs the final, under 0.35x WARNs (a static end card measured 0.06, approved finals 0.72-0.83) | FAIL / WARN |
| palette | design.yaml: a chromatic palette colour whose `why` says DESIGN DECISION (not from the brand) FAILs the final (colours come only from the brand). On screen: a chromatic colour over 0.4 % of the frames far from every palette colour WARNs | FAIL / WARN |
| ghost | wherever motion blur is on, a layer moving more than 10 px (at 1080) between two sub-frames shows as double copies, not a streak; the line names the `P.blur_window` samples that fix it | WARN |
| aliasing | final without 2x supersampling; sub-pixel strokes; copy smaller than 0.018 x short side | FAIL / WARN |
| easing | short linear transform segments (unless the style is linear), velocity jumps at keys (not the start of a UI component's exit: it eases out from rest by design), > 0.12 x short side per frame without motion blur (`P.blur_window` covers it) | WARN |
| format | duration vs brief, empty tail or gaps between scenes, final 1080 short side / fps, 48 kHz stereo audio | FAIL |
| lint | design.yaml blocks without `why`; font fallbacks | WARN |
| voice | generated voice (`brief.yaml voice: tts`): `assets/voice.wav` and `data/voice_phrases.json` exist and match the current `voice_script` (text, take key, `at`), design.yaml `sound.voice` points at it; a phrase past the film end FAILs; a phrase pushed by the previous one, running past its scene, faster than 7.5 syllables/s, or with samples Google clipped WARNs; the monthly character counter (WARN above 80 % of 900,000) | FAIL / WARN |
| dynamics | frozen share and longest freeze vs design `dynamics` (FAIL when far off), big hits per second (under half the target FAILs a motion or viral film with 4+ expected beats, since 2026-11-27; WARN for a demo); measured on the video at 15 fps / 160 px, grain filtered out first; a hard cut between flat fields counts as a hit (since 2026-12-01: the grain filter read it as 0); a cut the project declares (a scene without a transition, `camera.cut` / `shot`) counts even when the picture barely changes (since 2026-12-01); a calm film sets `dynamics.hit_interval` with a why, the FAIL says so. Brief `type: demo`: at least the demo targets (frozen <= 30 %, longest freeze <= 2.0 s, a hit every 1.6 s, holds <= 1.4 s for `choreography`): a demo holds still while the viewer reads the interface. Each UI event is a 0.1-0.5 s move followed by a result to read (2-5 words at 1 s + 0.4 s/word = 1.8-3 s), so up to ~30 % of still time and a 2 s freeze are reading, not a dead film. design.yaml `dynamics` can loosen these, not tighten them | FAIL / WARN |
| settle | measured on the video: per cut, when something appeared mid-shot and the frame kept changing until the cut, the time the last reveal had on screen vs `dynamics.settle` (default 0.8 s, viral 0.5 s); a change running right into the cut is a transition and is skipped. Since 2026-12-01 (on one brand film every "too fast" note was this pattern); how long depends on the film, so it only warns | WARN |
| literal_times | with a voice (data/words.json): more than 15 times in video.py written as seconds (keys, cuts, glides, sfx, start/end): they will not follow a new take, speaker or pause; use `P.words` (api.md). Since 2026-12-01 | WARN |
| in_frame | copy text (kinetic words included) cut by the frame edge for >= 0.2 s; safe area checked every 0.1 s, a one-sample blip is ignored | FAIL |
| choreography | from the scene graph: >= 50 % of elements only enter and sit FAILs a motion or viral film (since 2026-11-27; a demo: 75 % FAIL, 50 % WARN); holds where nothing animates and the camera at most glides (a cut, an orbit, a crane or a dolly zoom counts as action), vs `dynamics.max_hold` (FAIL > 2x, WARN > 1x); >= 4 elements of a scene with the same entrance; one easing on >= 60 % of moves; slowest/fastest action < 2.5x (WARN). Stagger (brief `type` motion / viral): >= 4 elements of a group or scene that enter the same way one after another (gaps up to 0.25 s) at equal gaps (+-1 frame) of 3 frames or more (1-2 frame steps read as one move): "uniform stagger moves like a metronome; order by importance, vary the gaps" (WARN; added to the same-entrance warning when that one covers the same scene). A cascade of >= 3 whose total (first to last start) runs past 0.5 s (WARN; demo 0.3 s under `ui_timing`). Overlap (motion / viral): in >= 70 % of >= 6 hand-overs the next action starts only after the previous one landed (WARN; was critic item 7 until 2026-11-26). Chart bars, chart dots, kinetic words and per-letter text reveals are not counted | FAIL / WARN |
| type_scale (solo word) | the only copy on screen is up to 3 words on one line and spans under 80 % of the width for 0.5 s or more: a word alone in the frame is the frame (since 2026-11-26). Not for `type: demo` | WARN |
| allowed | exceptions declared with `layer.allow(...)` and their reasons; > 1/3 of elements `static` is a WARN | INFO / WARN |
| language | Ukrainian copy (`language: uk`): no letters the Ukrainian alphabet does not have | FAIL |
| camera | the camera turns around more than once per 4 s, shakes, frequent zoom punches | WARN |
| sound | more sound effects per second than `sound.max_sfx_per_s` (default 1.0) | WARN |
| spectrum | power share of the mix: sub above -6 dB, mids below -12 dB, presence below -24 dB | WARN |
| fonts | a requested font was not found or skipped and a fallback was used | WARN |
| scale_zero | an entrance from under 0.6 of the element's size on both axes, read on its first visible frame (opacity >= 0.2) while it grows: the first entrance and every re-entry after an exit to (near) zero or while hidden; per-unit `scale` / `pop` text reveals from `s0` < 0.6 (motion.md 0.5). A draw-on along one axis (an underline or a bar growing `(0, 1) -> (1, 1)`), a squash that stays visible, exits to 0, particles, backdrops, decor text and markers under 4 % of the short side are skipped; `allow("scale_zero", why=...)` for a dot that grows into the next shape | WARN |
| ui_timing | brief `type: demo` only: a UI component (Button, Toast, Menu, Tooltip, Modal, Drawer, Card, Window, Chip, Toggle, Input) whose entrance takes longer than 0.3 s, 0.5 s for Modal, Drawer and Toast (from its `open()` record, else its own first burst of keys that fades it in, grows it in or slides it into its rest position: `move_from` / `slide_in` count); a group's total stagger over 0.3 s. `allow("ui_timing", why=...)` for a hero window that is the shot | WARN |
| look | 16 frames of the render: flat frames (darkest and lightest 1% less than 0.55 apart) in a quarter of them, or a saturated design accent on screen in < 20% of frames, FAIL the final (the grey film; < 40% WARNs); a palette without a saturated accent skips the accent share. Lifted blacks on a dark design, no real white on a light one: WARN (a brand ground may be navy or paper) | FAIL / WARN |
| space | from the scene graph at 10 fps: depth planes on screen (on-screen scales > 8 % apart; a floor counts), camera moves per setup from keyed values (dolly with parallax, small orbit, crane, truck, dolly zoom; a zoom on one plane or a lens change alone is "zoom"), cuts, shot sizes (x1.4 apart) and angles (12 deg apart) at the start and end of every setup. Against design.yaml `space`: a declared move that never happens, too few planes, or a camera that only pans and zooms FAIL; too few sizes/angles WARN. Without a `space` block a film that is flat in every sense WARNs | FAIL / WARN |
| type_scale | in more than half of P.keyframes the biggest copy line spans under half the frame width: in a type-led film the space ate the type. Not run for `type: demo` (interface-led) | WARN |
| rights | every external file (everything in assets/ and fonts/, each image or SVG drawn, each font used, the track and the voice) is covered by a row in licenses/assets.yaml (references/licensing.md). Commercial film (`brief.yaml use`, default): no row, `license: unknown`, a stock license with a source from another site, `status: blocked`, or a file from refs/ on screen FAIL the final and WARN the preview; open gaps (no page screenshot, no certificate for a Content ID track, no written OK from the client) WARN the final; a README older than the ledger WARNs. Internal film: WARN only. Fonts that declare OFL, Apache, Ubuntu or DejaVu licenses inside the file pass without a row | FAIL / WARN |
| oblique | a flat layer (text, card, photo, panel) turned more than 15 deg away from the camera, by its own rx/ry or the camera angle, or bent by a near camera (opposite edges > 1.15x), for >= 0.4 s: PowerPoint 3D. FAIL on the subject and foreground planes (depth < 800, in focus), WARN for far or soft background sheets. Floors, backgrounds, beams, dust and `allow("oblique", why=...)` are skipped | FAIL / WARN |

## Choreography map and motion strips

- `mv.py timeline <dir>` -> `out/timeline.png`: one row per element, green = entrance, blue = later
  actions, grey = ambient, yellow = camera moves, red = holds. A staircase of green bars with no
  blue is a slideshow. It reads brief.yaml like QA (a demo is checked as a demo) and prints the
  `choreography` and `ui_timing` lines.
- `mv.py strips <dir> [--at a,b] [--ref <id>]` -> `out/strips.png`: 12 fps, 1 s per row around the
  keyframes. Motion (overlap, easing, hand-offs) is only visible here, not on 0.5 s sheets.
- Then the independent review: `references/critic.md`.

## Your frame review (contact sheets every 0.5 s)

Open every contact sheet image and check, scene by scene:
- Composition: focal point clear, nothing accidentally touching edges, consistent margins.
- Text: no typos vs brief, no orphan words on a line, no broken words, no text over busy areas.
- Hierarchy and order: things appear in the storyboard's order; nothing appears before its
  context.
- Transitions: no empty or doubled frames, direction consistent.
- Style: matches design.yaml (palette, fonts, radius, fx, light). Nothing from `forbidden`.
- Light: you can point at the light source; there is a real dark and a real light; the accent
  is on the thing that matters. A frame that looks like a UI screenshot is a defect, not a style.
- Motion between samples: if two consecutive thumbnails differ wildly where nothing should
  move, render stills at 0.1 s steps there (`mv.py still <dir> <t>`).
- Data: values and labels match the CSV; axis starts at zero for bars; units present.
Write what you found and fixed in one or two lines per issue. Do not deliver a final with a
known bug.

## Re-render loop

Fix -> `mv.py preview` again (it re-runs QA). Previews and finals are incremental: only the 2 s
chunks whose picture changed are rendered again, the rest is reused, and a sound-only change just
re-mixes and re-muxes. So fix and re-run instead of reasoning about whether a re-render is
affordable. For one moment use `mv.py still <dir> <t>` (final quality) or
`mv.py styleframes <dir> --times a,b`.
