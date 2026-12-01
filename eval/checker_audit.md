# Checking the checker

`src/evaluate.py` decides whether a summary mentions each red flag by matching phrases. That can be wrong in both
directions, so its misses were checked by hand before trusting the numbers.

## Red-flag recall on v3 (50 companies)

The first run reported **5 missed flags (89% of high flags caught)**. Read by hand, **all 5 were checker errors**:

| Company | Flag | What the summary actually said |
|---|---|---|
| SYN-000067 | Control change | "a significant ownership change occurring in late 2025" |
| SYN-000148 | Equity fell | "its equity has been halved since 2022" |
| SYN-000545 | 4 pending cases | "four active lawsuits against the company … totaling RM2.50M" |
| SYN-000785 | Equity fell | "equity having plummeted from RM5.34M to RM397k" |
| SYN-001212 | Pending employment claims | "two active employment claims totaling RM479k" |

The plain-English prompt makes the model paraphrase ("halved", "active lawsuits"), and the patterns had been written
against the more literal v1/v2 wording. After adding those phrasings, v3 shows 0 misses. **Lesson: the keyword
checker under-counts recall for natural writing, so a high recall number from it is a floor, not the truth.**

## Numbers not in the record

The first run flagged three v0 numbers (1.08, RM25.1M, RM681k). All three were honest truncations of record values
(1.0853, RM25.15M, RM681.6k), so the check now accepts truncation as well as rounding. It also flagged "RM1.00" in v3,
from the plain-English explanation "RM2.62 for every RM1 of the owners' money", so 1 is now an accepted value.

## What the checker can't see

It confirms that a flag is *mentioned* and that numbers *exist* in the record. It can't tell whether the statement is
*right*. Example from v3, SYN-000545: the note says the company "is currently subject to a winding-up petition", but
its status is **already "Winding up"**. Every flag is mentioned and every number is real, yet the note understates
the situation. That's why the evaluation also has a second model reviewing each note, and human spot checks.

## v4

The checker first reported 2 missed flags and 4 numbers not in the record for v4. By hand:
- "nearly 70% of assets" (69%), "RM473,000", "RM966,000", "RM269,000": all correct, rounded to the thousand. The check
  now accepts a trailing ",000" as rounding.
- "Control of the board shifted … with the appointment of Director 1 and Director 2": a correct mention of the
  control change that the pattern didn't recognise.
- **Real:** SYN-000545's note leaves out its two earlier winding-up petitions, and, like v3, says it is "facing a
  winding-up petition" when it is already being wound up.

Across v3 and v4, 10 of the checker's 11 first-pass complaints were checker errors and 1 was real. The bigger problem, the
wrong status for SYN-000545, wasn't flagged by the checker at all.

## v5

The checker reported 4 missed flags and 1 unsupported number. By hand: 3 misses are real (SYN-000148's fall in equity,
SYN-001212's judgment, SYN-001389's earlier petitions). For SYN-000545 the note does say two of its three directors
are new, which covers the change. "Under RM100k" for a profit of RM96,805 is correct.

## v6

Checker: 3 missed flags. By hand: 2 are real (the earlier winding-up petitions for SYN-000545 and SYN-001389). For
SYN-000545 the note does say two of its three directors were appointed in the last 12 months, which covers the change
of control.
