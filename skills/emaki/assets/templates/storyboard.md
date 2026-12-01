# Storyboard

Format: __ASPECT__, __DURATION__ s, __FPS__ fps. BPM: __BPM__ (bar = __BAR__ s). Type: motion | viral | demo (brief.yaml `type`).
Copy marked [DEMO COPY] was written by Claude; everything else is verbatim from the brief.
Length: up to 700 words for a film up to 20 s, 1 200 up to 60 s. The beat list carries the detail;
`mv.py gate` copies the one sentence, the motion concept, the beats and the hook into the gate package.

## The film in one sentence (what a first-time viewer must get)

What it is, who it is from, what the viewer should do. Voice: user recording / file / tts / none.

## Voice-over script [DEMO COPY] (with a voice; the screen text is its key words)

(One phrase per bullet. Lines taken verbatim from the brief lose the [DEMO COPY] mark. No voice:
delete this section.)

- <phrase 1>
- <phrase 2>

## Hook line [DEMO COPY] (motion.md 6c; skip if the brief gives the first line)

- chosen: <the line> (mechanic: number -> result | belief vs fact | a case | the cost of a mistake)
- runner-up: <the line> (mechanic: ...)
- runner-up: <the line> (mechanic: ...)

## Motion concept (five lines, before any design)

- Carrier: the object that lives through the whole film
- Chain: idea 1 -> idea 2 -> ... (one arrow per transformation; no fade, no cut to empty)
- Camera: its path through the whole piece, the setups (size, angle) and where it cuts
- Space: the set (floor, air, lamps), what sits in the foreground, the subject plane, the background
- Signature moments: two or three, with times
- Rhythm: BPM and how often something hits

## Light (art_direction.md 5b)

Where the light comes from, what it falls on, where the accent lives, what has material
(soft shadow, glass, sheen), what is in focus when.

## Beat list (one world, setups cut on beats)

| t | what the viewer must get | what the carrier becomes | setup (size / angle) and move | on-screen copy | light / depth | sound |
|---|---|---|---|---|---|---|
| 0.00 | | | | | | |

## Action chains (motion.md section 0, rules 1 and 5)

Role: lead | support | decoration (fades in place) | static. Relation to the element it follows:
together (same start) | overlap (stagger) | sequence (waits) | carry (moves with its parent).

| element | role | relation | enter (t, how) | then (t, what) | then / hand-off (t, into what) | technique |
|---|---|---|---|---|---|---|
| | | | | | | |

## End card [DEMO COPY] (the last line, the call to action; verbatim from the brief when it has one)

- <end line>

## Gates

- Gate 1, draft: out/styleframes.png + out/preview.mp4 (rough animatic) + QA + first-time viewer + `mv.py copy` -> `mv.py gate <dir> 1`
- Gate 2, clean: out/preview.mp4 + critic once + first-time viewer + QA -> `mv.py gate <dir> 2`
