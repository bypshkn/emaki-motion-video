# Critic: a fresh eye, once per film

The agent that wrote video.py is a kind judge of its own frames. An early 10-second test passed
QA and its builder's frame review, and the person who asked for it still called it "a
presentation". So a separate pass looks at the evidence with no stake in it.

Why one pass: an earlier 22-item yes/no rubric ran four times per film, 10-17 minutes each, and
returned FAIL 7 times out of 7 on a 14 s launch reel. A fresh critic always finds
something, so a binary verdict never converged; half of its items repeated what QA measures in
seconds. Now: one pass, taste only, at most three blockers, and a short recheck of those
blockers after the repair.

## When

- **Draft (gate 1): a short critic**, about 5 minutes, in parallel with the first-time viewer. It
  writes `out/critic_draft.md` in the format below, at most three blockers, and judges only what
  decides a draft: would a motion designer post where this is going; is the hook's promise on
  screen; is the motion strong (hits on the beat, transformations, a carrier) next to the
  reference; is the type as big as on the approved style or direction frames; is any picture a
  stock motion cliché (an Enter key, a price tag, an APPROVED plaque, a timer with a line) and
  what are two pictures from the film's own world instead. Fix its blockers and preview again
  before the gate; the gate 1 package shows them. Why: one draft reached the user with 2 hits in
  18 s, type a third the size of its direction frame and synthesized music; nobody had judged its
  strength, and the user called it very weak for motion.
- **Clean pass (gate 2): one critic pass**, after the user's "ok" on the draft, in parallel with the
  first-time viewer. Then one repair pass, `mv.py preview` (QA), and the **recheck** below. No
  second full critic unless the user asks.
- **A blocker in the plan** (the ideas do not hand off, the film does not read) never sends the
  work back to stage 1 on its own: put it first in the gate 2 notes with the change you propose.
  The user decides.
- **Sketch mode: no critic.**
- Mark the stopwatch: `$MV mark <dir> critic` before the subagents, `$MV mark <dir> fix` after.
  Target: 5 minutes for the draft critic, 10 for the clean pass, 2 for the recheck.

## First-time viewer: on the script, at the draft and at the clean pass

**On the script (stage 1, before any picture, 2 minutes):** the same stranger gets only the voice
script and the meaning table (motion.md 6b) and answers one question: which line would you not
understand, and why? A number with no owner, a period with no subject, a claim with no reason
comes back here as a line to rewrite, not as a round of edits after the animatic.

**On the film:** a separate subagent; a fast model is fine, it plays a stranger. It gets only
`out/viewer_frames/viewer_*.png` (`$MV viewer-frames <dir>`: frames at 800 px with times, four to
a sheet; the contact sheets are too small to judge whether something reads), plus
`out/strips*.png` at the clean pass, and the sound plan (the voice-over script, or "no voice");
no brief, no storyboard. It writes `out/first_viewer.md` in the user's language,
at most 150 words, numbered:

1. what the film is about;
2. who it is from;
3. what it asks the viewer to do;
4. the moment it got lost (time and why), or "nowhere".

It passes when 1-3 match `brief.goal` and 4 is "nowhere". A miss goes into the gate notes. Run
`$MV viewer-frames` before you start it: a preview running in parallel does not touch those sheets.

## Critic inputs (paths relative to the project)

- `brief.yaml`, `design.yaml`, `storyboard.md`
- `out/preview_contact*.png`, `out/strips*.png`, `out/timeline.png`, `out/qa_preview.md`
- the reference the design points to: the sheets `mv.py analyze-ref` wrote (`<file>_analysis/`),
  or with a library `<motion-lib>/references/<id>/sheet_*.png` and `breakdown.md`, and
  `<motion-lib>/references/INDEX.md` (what the references have in common)
- with a library, `<motion-lib>/taste.md`: the user's taste, their corrections as rules

## What to judge: taste only

QA already measures, so do not judge these again: holds and frozen frames, elements that only
enter, same entrances, metronome staggers, speed contrast, overlapping actions, frame edges and
overlaps, reading time, light, real dark and light, the accent, depth planes, camera moves and
angles, interface timings, flicker, the energy at the end, colours outside the palette, spectrum
and loudness. When a QA line is the evidence for a blocker, quote it.

1. **Hand-offs.** Every change of idea carries an element over, transforms or leads into the
   next. Name the element and the times.
2. **Memorable moments.** One every 3-4 s: a transformation, a hit, a reveal with a twist. Five
   words each.
3. **Against the reference.** The lead element's scale, the frame's density and finish at
   comparable moments. The biggest gap in one line.
4. **Promises.** The signature move and every promise in design.yaml and the storyboard is on
   screen. List the missing ones.
5. **The eye.** One focal point per moment; the next thing to read appears where the eye already
   is. The moment with the most competing things.
6. **Our copy** (skip when every line comes from the brief). The hook stops a stranger in the
   first beat and says what the first frame shows. No "not X, but Y", no stack of fragments, no
   promise word with nothing behind it. The weakest line of ours and a shorter, harder version.
7. **Restraint.** Up to three moves that could be deleted without losing anything.
8. **Interface** (a product UI; always for `type: demo`). It moves like the real product; the data
   is believable (product-shaped names and numbers, plural forms and the currency of the copy's
   language and market). The least believable element.
9. **Taste rules** (only with a library). Every rule in the user's taste.md that applies to this
   film type holds on screen. List each broken rule with the time, or "none".

## Blocker or note

A **blocker** is something a first-time viewer would notice on the first watch, or a break of a
hard rule in SKILL.md or of a rule in the user's taste.md. At most three, worst first. Everything
else is a **note**, at most three. "Mostly there" is a note, not a blocker. **PASS** means no
blockers.

Fixes follow this order: delete, reduce, change the curve, fix the origin, retime, polish.

## Output: out/critic.md, at most 400 words

Each blocker has three lines. The first two are in the user's language and go into the gate
package as they are: what is wrong, in words the user understands without the files; what we change,
in plain words. The third, `Code:`, is for the repair and stays out of the package.

```markdown
# Critic: FAIL (2 blockers)

## Blockers
1. 4.0-6.0 s: LIVE. sits still while the camera only drifts; it reads as a slide change.
   Fix: the dot starts the fill 0.6 s earlier, so the word never freezes.
   Code: strips_1.png; `flood(..., t=5.2)` -> `t=4.6`.
2. ...

## Notes
- ...

## Would a motion designer post it
No: one sentence why.
```

`mv.py gate <dir> 2` copies the blockers (first two lines), the recheck and the last line into
the gate package.

## Recheck after the repair

After the repair and the new preview, one short subagent (a fast model is fine) gets
`out/critic.md`, the new `out/preview_contact*.png` and `$MV strips <dir> --at <the blockers'
times>`, and nothing else. It writes `out/critic_recheck.md`, one line per blocker:

```markdown
1. closed: the mark lands on the full stop on the hit
2. open: the end line is still the smallest type in the frame
```

An open blocker goes to the user in the gate 2 notes; there is no second repair round on your own.
When the first-time viewer got lost somewhere, run it again on the repaired preview too (save the
first answer as `out/first_viewer_pre.md`): the package shows the answer after the repair.

## Prompt for the subagent

> You are a senior motion designer seeing this 10-60 s film once before it ships. You did not make
> it and owe its maker nothing. Read `<skill>/references/critic.md`, then open these files and
> nothing else: <the inputs, absolute paths>. Judge taste only; QA has measured the rest. Name at
> most three blockers, worst first, each with time, what is wrong and the fix in <the user's
> language>, and a `Code:` line with the file and a was -> now change with exact values; prefer
> deleting a move to adding one. Write `<project>/out/critic.md` in the format above, at most 400
> words, and return the verdict line and the blockers.

At the draft the same prompt with: "This is the rough animatic before the user sees it. Judge only
the draft items of critic.md (posting, the hook's promise, motion strength, type scale against
<the style or direction frames, paths>). Five minutes. Write `<project>/out/critic_draft.md`."
