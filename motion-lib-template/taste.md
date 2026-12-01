# Taste: rules from your corrections

Emaki reads this file at stage 0 with `README.md` and `references/INDEX.md`; the critic reads it
on the draft and the clean pass. It wins over the skill's SKILL.md and reference files.

Rules land here through the skill's step "Corrections into rules": after a delivery Claude lists
the corrections you made once, proposes one rule per correction, and writes only the ones you
approve. A rule a machine can check goes to QA or to design.yaml `forbidden` instead, with one
line here pointing to that check.

## Format

```
### <rule, for the whole class of cases>
- Why: <your reason in your words> | *inferred, confirmed YYYY-MM-DD*
- Said: "<quote>" (YYYY-MM-DD, <project>)
- Applies to: motion | viral | demo | all
- Checked by: <QA check / forbidden / nothing>
```

## Rules

(none yet)
