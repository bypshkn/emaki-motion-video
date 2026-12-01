# How this skill has failed before

Kept out of SKILL.md to keep it short. Each failure below now has a check in QA or a rule in a
reference file; read this when a film starts to drift towards one of them, or before you change
the rules.

- **Slideshow** (the first test films): elements enter and sit, the camera glides over finished
  layouts, ideas joined by fades and wipes. The user: "it looks like a slide deck". Now: QA
  `choreography`, `dynamics`.
- **Grey film** (a later product film): the motion was close to the references, the picture was
  not. Slate UI on a grey-blue ground, no light source, no real white or black, the accent on
  screen in 2 of 16 frames. The references all have a light logic. Now: art_direction.md 5b, QA
  `look`.
- **Preview lied** (fixed): blurs, glows and shadows rendered 4x weaker in the preview than in
  the final, so the final "looked different". The engine now scales them the same at any size.
- **Two-three hours to a final** (one product film: 13 previews and 3 critic rounds in one round
  of edits, three 10-minute finals in another, an 18-minute final in the last), then the picture
  or the sound was wrong. Now: gates with cheap renders before the final, and finals that
  re-render only what changed.
- **Clipped slams, web-sized type, filler decoration** (rotating wireframes, blurred grey cards)
  to cover empty space. Now: QA `type_scale`, the rule "no decoration in empty space"
  (art_direction.md).
- **Flat film** (a type-led product film): good layout and light, still "fine but ordinary".
  Everything lived on one plane, the camera only slid and zoomed, one size, one angle. The user:
  "it's all flat: no depth, no cinema, no camera, no angles". Now: a set in depth and camera
  setups (motion.md 2b), design.yaml `space`, QA `space`.
- **PowerPoint 3D** (its first 3D test): the head-on opening worked, the side views did not:
  "from the side it already looks like a PowerPoint presentation". Extruded letters with flat
  sides, cards turned in space, photo walls on tilted planes; then a close-up from a low, near
  camera that bent the letters ("don't bend them"). The engine is 2.5D: film it head-on (within
  15 degrees), close-ups through the lens, no extruded type; QA `oblique` fails both.
- **The space ate the type** (the same film's hook): camera and depth arrived, the big-type
  concept left: numbers at 45 % of the width on a neon grid, glow on every word, HUD clutter.
  "We lost the original concept with the big type, and it still feels clumsy." In a type-led
  film the word stays the frame; QA `type_scale` warns.
- **Nobody understood it** (first-time viewers of the same film): "it needs a voice-over,
  otherwise it's not clear what it's about"; "the amount of text on screen needs calibrating,
  you don't have time to understand what's going on". Now: the voice question at stage 0,
  `text_pace`, reading time by pace, the lead element as the eye's guide, the first-time viewer
  check.
- **Pictures nobody licensed** (a client ad, found after approval, before publishing): 86 photos
  of 41 lots from two auction websites and both sites' logos, collected "for the mockup", went
  into the film. One of the sites allows its content for personal, non-commercial use only. The
  music was licensed, but no proof was saved. Now: the rights ledger, QA `rights` fails the
  final, `$MV licenses` writes the pack that goes to the client.
- **An hour and a half and no film** (an A/B test on a 14 s launch reel): 87-97 minutes to gate 2;
  rendering took 1-2 minutes, the critic about 50. Four critic passes per run, 7 FAIL out of 7: a
  fresh critic always found something new. The second round (back to stage 1, a second critic)
  cost 26-31 minutes and never changed the verdict. Now: a short critic on the draft, one critic
  on the clean pass with at most three blockers, the stopwatch (`$MV timing`) and a time budget
  by length. The same brief then took 30 minutes to the final.
- **Too fast, unclear, template** (a 60 s brand film): eight rounds, 23 notes at the gates; about
  two thirds a pass could have caught. "Too fast" five times (the opening twice, a block of code,
  a progress bar: the frame never settled before the cut); four stock pictures (an Enter key, a
  price tag, a REVIEWED plaque, a timer with a line); four unclear lines (big numbers with no
  owner, a period with no subject, a scene titled with a year: whose, why); a voice changed at
  the end moved every literal second in video.py; about a dozen flicker loops on the same few
  patterns. Now: the meaning table and the voice audition at stage 1 (motion.md 6b, sound.md),
  QA `settle` and `literal_times`, `P.words`, motion.md 6e (flicker-safe patterns), the cliché
  question for the draft critic, `mv.py viewer-frames`.
