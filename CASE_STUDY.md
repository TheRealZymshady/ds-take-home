# Case study: company summaries for supplier vetting

> **Draft. Edit before submitting.** Lines marked ✏️ need your own words or a check by you.

All 50 companies were used. A pass over all of them fits comfortably in a free tier, and with 50 the red flags are
varied enough to test against (2 companies being wound up, 2 with pending winding-up petitions, 2 audit disclaimers,
3 with no accounts at all).

**Models:** summaries are written by **Gemini 3.1 Flash-Lite** (Google AI Studio, free tier). A second model,
**GPT-OSS-120B on Groq** (free tier), reviews them. Rules and scores are plain Python with no model.

---

## 1. What a good summary is for this team, and why

The team vets companies before taking them on as suppliers or partners. They read the summary first to decide
**"is this worth a closer look?"** That makes it a triage tool, and it sets what "good" means:

1. **Lead with the risk and the reason.** The page header already shows the name and industry, so the first line
   should be the verdict ("High risk") and why ("a creditor has been trying to wind it up since Feb 2024").
2. **Never miss a serious warning sign.** For this reader, missing a pending winding-up petition is far worse than an
   awkward sentence, so *recall of red flags* matters more than style.
3. **Be faithful.** Every number must be in the record. No arithmetic invented by the model.
4. **Judge against the right yardstick.** Fixed thresholds (e.g. a current ratio below 1) catch distress, but a
   hotel and a consultancy have different "normal" margins and assets. So each company is also compared with its own
   industry: a smaller company can be the strongest in its field, and the team should know that when picking a main
   supplier.
5. **Say what's missing.** No accounts, a skipped year, figures 12–21 months old, and the things the record can't
   show (customers, churn, NPS, staff turnover, on-time delivery) are stated, not hidden. Silence would read as "fine".
6. **Plain words, same shape every time.** Readers aren't all accountants. Ratios are explained in everyday words,
   and the layout never changes, so people learn where to look.

Five decisions behind this, and why:

- **Knockouts override the numbers.** Being wound up, a pending winding-up petition, an audit disclaimer, a
  going-concern warning, negative equity, no accounts at all, or a weak board force High risk. The data shows why:
  **9 of the 11 knockout companies that can be scored would *not* be High risk on their numbers alone**. SYN-001389
  scores 77/100 (Low) and has a winding-up petition pending; SYN-000545 scores 69 and is already being wound up. Ratios alone would
  wave them through. These events come from ISA 570 (going concern), ISA 705 (audit opinions) and the Companies Act 2016.
- **No accounts means not eligible.** A company with no financial statements can't be evaluated for strengths or
  weaknesses, and with nothing audited its audit score is 1/10. So it doesn't meet the minimum requirement to be
  taken on as a client until it provides audited accounts. Three companies (SYN-000302, -000333, -001203) are 11–28
  years old with nothing on file.
- **The board is a primary factor.** The board makes the company's decisions, so if it scores low, the company's
  future isn't stable, however good the numbers are. It carries 15 of the 100 points, with five ratings (directors'
  experience, board stability, change of control, independent oversight, key-person dependence), and a board rating
  below 6/10 forces High risk. That rule moved three companies to High: SYN-000029 (a new 58% owner joined the board
  in Nov 2025), SYN-000510 (the 97% owner joined in the last year) and SYN-001472 (a two-person board, one director
  new, one owner holding 94%, no independent director).
- **The future counts more than the past.** The accounts describe the past (12–21 months old here). The board, a
  recent change of control, open court cases and the direction of revenue say more about the future. So if the board
  changed recently, the note says the numbers were earned under the previous board and may not carry on. And a
  company that's the best in its industry, with Low risk and a strong board, is flagged as a **main supplier
  candidate** even if its revenue is modest. Every company ends with one of five decisions: Preferred (main supplier
  candidate) 8, Suitable 13, Acceptable with conditions 9, Look closer 15, Not eligible 5. I checked this reasoning
  against audit standards (`eval/decisions_draft.md`, question 9). ISA 570 and ISA 240 back it up, but a board change
  isn't automatically bad, and our board data is only an indicator, which is why a weak board means "look closer",
  not "reject".
- **Being sued counts; suing doesn't.** Cases *against* the company (someone says it didn't pay or deliver) count
  against it. Cases it *brings* are mostly it chasing its own customers, so they're context, not a red flag.

✏️ *Add your own view on questions 1, 2, 4, 5 and 6 in `eval/decisions_draft.md` here, or delete the drafts you don't agree with.*

## 2. What you built

```
data → checks → red flags → risk scorecard + industry view → prompt → Gemini → summary (+ scorecard table) → evaluation
```

The main design choice: **code works out the facts, and the model only writes.** The model never calculates a ratio,
picks a risk level or hunts for the one bad field in 2,000 tokens. Python does that, consistently and checkably, and
the model turns it into a note a busy person can read.

| Step | File | What it does |
|---|---|---|
| Data checks | `src/data_checks.py` | Every set of accounts adds up, every ratio recomputes, no duplicates: **0 problems**. 27 quirks to handle (12 Malay descriptions, 4 missing years, registered state ≠ where it operates). `leverageRatio` turned out to be liabilities ÷ equity. |
| Red flags | `src/flags.py` | Warning signs with their numbers, by severity (critical / high / watch). |
| Risk scorecard | `src/score.py` | 22 metrics rated 1–10 against written thresholds, in 9 weighted areas, totalled out of 100: **75+ Low, 55–74 Medium, below 55 High**, with knockouts. The full standard and the source of every threshold is in `eval/health_score_standard.md`. |
| Decision | `src/decision.py` | Turns risk, board and industry standing into one of five decisions, and writes the "looking ahead" read. |
| Industry view | `src/industry.py` | Rank among industry peers, metrics vs the industry median, "industry leader" for the top scorer, and a business-model profile from the accounts. |
| Prompts | `src/prompts.py` | v0 → v4 (below). |
| Runner | `src/llm.py`, `src/summarise.py` | Calls the model, retries when it's busy, and saves every raw response in `runs/` so scores can be recomputed without calling it again. Writes `summaries/<version>.jsonl` for the viewer. |
| Evaluation | `src/evaluate.py`, `src/judge.py` | See section 3. |

**Scorecard areas (weight):** profitability and growth incl. ROE (15), cash flow (15), liquidity incl. net working
capital (10), working capital and efficiency incl. asset turnover (5), debt incl. debt-to-equity and debt service
cover (15), capital strength incl. Altman Z″ (10), audit (10), legal (5), **board and ownership (15)**.
**Result:** 21 Low, 9 Medium, 20 High (14 of them by knockout).

**The prompt versions**, each fixing what reading the last one showed:

| Version | What changed | Why |
|---|---|---|
| v0 | "Summarise this company for a vetting team" + the raw record | Baseline |
| v1 | Fixed layout; red flags worked out in code and given to the model | v0 was long, buried the petition, and used "$" |
| v2 | Fixes from reading v1 | v1 printed a template placeholder, leaked severity tags, said "no gaps" for 15-month-old accounts |
| v3 | Plain-English analyst note; risk score up front; ratios explained in fixed everyday meanings; code adds the scorecard table | v1/v2 read like a form. The first v3 draft misread "liabilities 2.5× equity" as "owes more than it owns", so meanings are now given, not left to the model |
| v4 | Industry view, the no-accounts rule, ROE / debt-to-equity / asset turnover, and naming the KPIs the record can't give | My own decisions on top of v3 |
| v5 | The board as a primary factor: its own section in the note, 15 points, five ratings, and the below-6 rule | My decision: the board makes the decisions, so a weak board means an unstable future |
| v6 | A decision up front, a "Looking ahead" section that keeps future signals apart from past results, more on business model and customers, written like a colleague explaining it | My decision: weigh evidence by what it says about the future, and name the best in each industry as a main supplier candidate |

**Run it:** `uv sync`, set `GEMINI_API_KEY` (and `GROQ_API_KEY` for the reviewer), then
`uv run python -m src.summarise v6`, `uv run python -m src.evaluate`, `uv run python -m src.judge v6`.
`just up` opens the viewer, where any two versions can be compared side by side.

**Two detours, kept honest.** Gemini was overloaded on the first attempt (most calls returned 503), so the runs moved
to Qwen 3.8 27B on Groq. Then Qwen's free tier turned out to allow 200k tokens a day, which v0 alone used up, so
every version was rerun on Gemini once it recovered. Mixing models within one comparison would have made it unfair.
Both trial runs are kept in `runs/gemini_trial/` and `runs/qwen_trial/`.

## 3. How you know whether it's good

Three layers, because each catches what the others can't.

**1. Automatic checks on all 50 companies** (`src/evaluate.py`, no model involved):

| Version | Critical flags caught | High flags caught | Numbers not in the record | Avg words | Risk level correct* |
|---|---|---|---|---|---|
| v0 simple prompt | 100% | 63% | 6 | 402 | n/a (none stated) |
| v1 layout + flags | 100% | 100% | 0 | 143 | 0% (placeholder bug) |
| v2 fixes | 100% | 100% | 0 | 141 | 100% |
| v3 plain-English note | 100% | 100% | 2 | 218 | 82% |
| v4 + industry view, my rules | 100% | 98% | 1 | 265 | 88% |
| v5 + board as a primary factor | 100% | 93% | 1 | 277 | 100% |

\*Checked against the *current* scorecard. v3 and v4 ran before ROE, debt-to-equity and the board rule were added,
so some of their stated risk levels are now out of date. v5 uses the current scorecard.

The big jump is v0 → v1: giving the model red flags worked out in code took high-flag recall from 63% to 100% and cut
length by two thirds. After that it's a trade-off. Each version added something the team needs (plain English, the
industry view, the board), the notes got longer, and a few lower-priority flags started dropping out. v5's 3 real
misses (SYN-000148's fall in equity, SYN-001212's court judgment, SYN-001389's two earlier petitions) look like the
new board section crowding them out. Fixing that is the first item in section 4.

- *Flags caught*: of the critical and high red flags worked out in code, how many the summary mentions.
- *Numbers not in the record*: RM amounts, percentages and ratios that don't match any value in the record (rounding
  and truncation allowed). A likely hallucination or invented arithmetic.
- *Risk level correct*: the stated level matches the one code worked out. (v0 has none by design; v1's is 0% because
  of the placeholder bug, which is exactly how it was found.)

**2. Checking the checker** (`eval/checker_audit.md`). The keyword checker first reported 5 misses for v3. Read by
hand, all 5 were the checker's fault: the plain-English prompt makes the model paraphrase ("equity halved", "four
active lawsuits"), and the patterns were written for v1's literal wording. Likewise, the first "unsupported numbers"
in v0 were honest truncations (1.0853 → 1.08). So recall from the checker is a floor, not the truth.

**3. A second model as reviewer** (`src/judge.py`): GPT-OSS-120B, a different model family from the writer, reads
each summary against the evidence and lists factual errors and omissions. It ran on the same 10 companies for v0 and v4,
chosen to cover every kind of red flag, plus clean companies as a control (`eval/judge_*.json`):

| Version | What the reviewer saw | Reviewed | Passed | Factual errors flagged | Risk level reasonable | Clarity |
|---|---|---|---|---|---|---|
| v0 | the record | 10 | 7 | 3 | 8/10 | 4.7/5 |
| v4 | the record only | 9 | 0 | 29 | 5/9 | 3.9/5 |
| v4 | the same evidence the writer had | 6 | 5 | 1 | 6/6 | 4.8/5 |

How to read it:
- **v0's 3 "errors":** 2 are real (it called a quick ratio of 0.63 the current ratio, and said a ratio was "consistently
  above 1" when it was 0.84 in 2022). The third is the reviewer's own mistake (it put the record date in 2026).
- **v4 against the record only:** almost all 29 were figures worked out in code (Altman Z″, scorecard ratings,
  industry ranks and medians) that the reviewer couldn't see, so it called them unsupported. Several were also its own
  errors, e.g. it gave SYN-000067's current ratio as 1.13 when the record gives 0.81. **The reviewer has to see the same
  evidence as the writer**, so it was rerun that way.
- **v4 with the writer's evidence:** 5 of 6 pass. The one flag is return on equity, measured here on *average*
  equity, which the reviewer recomputed on year-end equity: a definition difference, not an error. Four companies
  couldn't be reviewed on the free tier: two requests were over Groq's 8,000-token limit, and two answers came back
  without the JSON verdict.

So the reviewer is useful for catching real slips (v0's ratio mix-ups), but it makes mistakes of its own and needs
the same evidence as the writer. On its own, its pass rate isn't proof of quality.

**What the checks can't see.** They confirm a flag is *mentioned* and a number *exists*, not that the sentence is
*right*. Example: v3's note for SYN-000545 says it "is currently subject to a winding-up petition", when it is already
being wound up. Every flag is present and every number real, yet it understates the situation. The reviewer is there
for this, but it was lenient in testing: it passed a v0 note that buried a pending petition halfway down.

✏️ *Before submitting, read 5 of the v4 summaries next to their records (`eval/human_review.md`) and add a line here
on what you found. A human check is the strongest evidence, and you'll be asked about it.*

## 4. What you'd do next, and how you'd keep improving it

- **Stop v5 dropping flags.** v5 missed 3 high flags that v1–v3 caught, likely because the board section took the
  space. Next prompt: list every high flag in a compact line before the sections, then measure recall again.
- **Calibrate the scorecard on outcomes.** The weights and bands are reasoned from audit standards and lending
  practice, not fitted, because there's no outcome data. With a history of which companies later defaulted or were
  wound up, I'd fit them (e.g. logistic regression on the same metrics) and report how well the score separates them.
- **Industry benchmarks from a bigger sample.** Peer groups here are 2–7 companies. With a few hundred per industry,
  the thresholds could be set per industry instead of one scale for all.
- **A real human evaluation set.** Have two people from the vetting team rate 30 summaries, measure how much they
  agree with each other, and use that as the bar for the AI reviewer. Track it over time, not once.
- **Better faithfulness checking.** Move from keyword patterns to checking each sentence against the facts it cites,
  so errors like "facing a petition" vs "being wound up" get caught.
- **Fill the gaps the record can't.** Customer KPIs (lifetime value vs acquisition cost, churn, NPS), on-time
  delivery and staff turnover need data from the company itself. The summary already names them; the next step is a
  questionnaire the team sends before a closer look.
- **Keep it honest in production.** Re-run the evaluation on every prompt or model change before release, save every
  response, and re-check a sample each month, since free-tier models change without notice (as Gemini's availability
  did during this project).

## Tools used

- **Claude Code (Anthropic):** helped write and debug the Python, run the evaluations, and draft this document and the
  scorecard standard. ✏️ *The design decisions (what counts as a red flag, the scorecard, knockouts, the
  no-accounts rule, the industry view) are mine; edit this line so it's true for you.*
- **Gemini 3.1 Flash-Lite** (Google AI Studio, free): writes the summaries.
- **GPT-OSS-120B on Groq** (free): reviews them. **Qwen 3.8 27B on Groq** was used for a trial run.
