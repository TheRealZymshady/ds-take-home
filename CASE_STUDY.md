# Case study: company summaries for supplier vetting

- **Companies:** all 50.
- **Writer:** Gemini 3.1 Flash-Lite (free). **Reviewer:** GPT-OSS-120B on Groq (free).
- **Scores, flags and decisions:** plain Python, no model.
- **How to run it:** `HOW_TO_RUN.md`.

---

## 1. What a good summary is for this team, and why

The team reads the summary first to decide one thing: **is this company worth a closer look?** So a good summary:

1. **Leads with the risk, the decision and the reason.** The page already shows the name and industry.
2. **Never misses a serious warning.** Missing a winding-up petition is worse than a clumsy sentence.
3. **Only uses numbers from the record.** No made-up figures.
4. **Compares the company with its own industry.** A hotel and a consultancy have different "normal" numbers. A
   smaller company can still be the best in its field.
5. **Says what's missing.** No accounts, a skipped year, old figures, and data the record doesn't have (customers,
   churn, staff turnover).
6. **Uses plain words, in the same layout every time.**

**The decisions behind it:**

- **Some events override the numbers.** Being wound up, a pending winding-up petition, an audit disclaimer, a
  going-concern warning, negative equity, no accounts, or a weak board all force High risk. **9 of the 11 companies
  hit by these would not be High risk on their numbers alone.** SYN-001389 scores 77/100 and has a petition to wind
  it up pending. SYN-000545 scores 69 and is already being wound up. (Sources: ISA 570, ISA 705, Companies Act 2016.)
- **No accounts means not eligible.** With no financial statements there's nothing to evaluate and nothing audited.
  Three companies (SYN-000302, -000333, -001203) are 11–28 years old with nothing on file.
- **The board comes first.** The board makes the decisions, so a weak board makes the future unstable, however good
  the past numbers look. It's worth 15 of 100 points, and a board rated below 6/10 forces High risk. That moved
  SYN-000029, SYN-000510 and SYN-001472 to High: in each, one person owns most of the company and either joined the
  board in the last year or sits on a two-person board.
- **The future counts more than the past.** Accounts are 12–21 months old. The board, a change of control and open
  court cases say more about what happens next. If the board changed recently, the summary says the numbers were
  earned under the old board.
- **The best in an industry gets credit.** Low risk, a strong board (8+/10) and first place in its industry make a
  company a **preferred counterparty** (main-supplier candidate), even with modest revenue.
- **Being sued counts. Suing doesn't.** Cases the company brings are usually it chasing its own customers.

Every company ends with one recommendation: **Preferred counterparty** 8 · **Approve** 13 · **Approve with conditions** 9 ·
**Refer for enhanced due diligence** 15 · **Decline** 5.

**Checked from an auditor's side** (`eval/decisions_draft.md`, question 9): ISA 570 and ISA 240 support putting the
board first. But a board change isn't automatically bad, and our board data only covers tenure, independence and
ownership. That's why a weak board means "refer for enhanced due diligence", not "decline".

**My view:** A good summary should be shown clearly to the user or the one who the objective of the summary is targeted towards to in order to fulfill an objective, for an example a stakeholder, stakeholder could consist of the partners, clients or even managers thus a good summary should get the point across with the easiest or the simplest way possible either by infographics/visualizations or even simple words but all three would have much better success rate for stakeholders to understand which is meant as a definition of a good summary in my point of view.

## 2. What you built

```
data → checks → red flags → scorecard → industry view → decision → prompt → Gemini → summary → evaluation
```

**Main idea: code works out the facts, the model only writes.** The model never calculates a ratio or picks a risk
level. Python does that, the same way every time.

| Part | File | What it does |
|---|---|---|
| Data checks | `src/data_checks.py` | Accounts add up, ratios recompute, no duplicates: 0 problems. 27 quirks handled (Malay descriptions, missing years, etc.). |
| Red flags | `src/flags.py` | Warning signs with their numbers. |
| Scorecard | `src/score.py` | 26 measures rated 1–10, in 9 weighted areas, total out of 100. 75+ Low, 55–74 Medium, under 55 High. Rules and sources: `eval/health_score_standard.md`. |
| Industry view | `src/industry.py` | Rank among peers, comparison with the industry median, business model from the accounts. |
| Recommendation | `src/decision.py` | One of five recommendations (Preferred counterparty, Approve, Approve with conditions, Refer for enhanced due diligence, Decline), plus a forward-looking assessment. |
| Prompts | `src/prompts.py` | v0 to v6. |
| Runner | `src/summarise.py` | Calls the model, retries when busy, saves every response in `runs/`. |
| Evaluation | `src/evaluate.py`, `src/judge.py` | Section 3. |
| Pipeline and viewer | `src/pipeline.py`, `app/` | One command runs everything; the viewer shows summary, scorecard and decision together. |

**Scorecard weights:** profitability 15 · cash flow 15 · board 15 · debt 15 · liquidity 10 · capital strength 10 ·
audit 10 · working capital 5 · legal 5. **Result:** 21 Low, 9 Medium, 20 High.

**Prompt versions** (each fixes what reading the last one showed):

| Version | Change | Why |
|---|---|---|
| v0 | "Summarise this company" + raw record | Starting point |
| v1 | Fixed layout, red flags given by code | v0 was long, buried the petition, used "$" |
| v2 | Bug fixes | v1 printed a placeholder and said "no gaps" for old accounts |
| v3 | Plain-English note, risk score first | v1/v2 read like a form |
| v4 | Industry view, no-accounts rule, ROE and debt-to-equity | My decisions |
| v5 | Board as a primary factor | My decision |
| v6 | Decision up front, "looking ahead" section | My decision: future evidence over past results |

**Two detours.** Gemini was overloaded at first, so runs moved to Qwen on Groq. Qwen's free tier ran out after one
version (200k tokens a day), so everything was rerun on Gemini to keep the comparison fair. Trial runs are kept in
`runs/gemini_trial/` and `runs/qwen_trial/`.

## 3. How you know whether it's good

**1. Automatic checks on all 50 companies:**

| Version | Critical flags caught | High flags caught | Numbers not in record | Avg words | Risk level correct* |
|---|---|---|---|---|---|
| v0 | 100% | 63% | 6 | 402 | n/a |
| v1 | 100% | 100% | 0 | 143 | 0% (placeholder bug) |
| v2 | 100% | 100% | 0 | 141 | 100% |
| v3 | 100% | 100% | 2 | 218 | 82% |
| v4 | 100% | 98% | 1 | 265 | 88% |
| v5 | 100% | 93% | 1 | 277 | 100% |
| v6 | 100% | 95% | 0 | 323 | 100% |
{{V7_ROW}}

\*Against today's scorecard. v3 and v4 ran before the board rule was added.

- **Biggest win:** v0 → v1. Giving the model the red flags took recall from 63% to 100% and cut length by two thirds.
- **The trade-off:** each later version added something useful and got longer, and a few flags started dropping out.
  v5 missed 3 that earlier versions caught (SYN-000148, SYN-001212, SYN-001389), likely crowded out by the board section.
  v6 (323 words, the longest) still drops the earlier winding-up petitions for SYN-000545 and SYN-001389.

**2. Checking the checker** (`eval/checker_audit.md`). Most of the checker's first complaints were its own fault: the
model writes "equity halved" where the pattern expected "equity fell". Read by hand, 10 of 11 were checker errors. So
its recall number is a floor, not the truth.

**3. A second model as reviewer**, on 10 chosen companies:

| Version | Reviewer saw | Reviewed | Passed | Errors flagged |
|---|---|---|---|---|
| v0 | the record | 10 | 7 | 3 (2 real) |
| v4 | the record only | 9 | 0 | 29 (mostly false) |
| v4 | what the writer saw | 6 | 5 | 1 (a definition difference) |

- **Lesson: the reviewer must see the same evidence as the writer.** Without the scorecard, it called every
  code-worked figure "made up".
- **It also makes mistakes,** so its pass rate alone isn't proof.
- **Four companies couldn't be reviewed** within the free tier's 8,000-token limit.

**What no check catches:** the v3 and v4 notes for SYN-000545 say it's "facing" a winding-up petition. It's actually
already being wound up. Every flag is there and every number is right, but the meaning is off. That needs a person.

**Human check:** A review by the stakeholders who will actually use the summaries, such as the vetting team, partners or managers, would be the strongest check of whether a summary gets the point across, and since the checks in this case study are automatic or done by a second model, a stakeholder review using the sheet in `eval/human_review.md` is the next step I would take.

## 4. What you'd do next, and how you'd keep improving it

- **Stop flags dropping out:** put every high flag in one short line at the top, then re-measure.
- **Fit the scorecard to outcomes:** with data on which companies later failed, fit the weights instead of reasoning them.
- **Industry thresholds from a bigger sample:** peer groups here are only 2–7 companies.
- **A human-rated test set:** two people from the team rate 30 summaries, and the AI reviewer is judged against them.
- **Sentence-level fact checks,** to catch errors like "facing a petition" vs "being wound up".
- **Fill the data gaps:** customer, delivery and staff data need a questionnaire to the company.
- **Re-run the evaluation on every change,** since free models change without notice.

## Tools used

- **Python:** the whole system is written in Python, from the data checks, red flags and risk scorecard to the sector benchmarking, the recommendations, the pipeline and the evaluation, with **uv** to manage the environment and packages.
- **Free LLM APIs, integrated through their OpenAI-compatible endpoints:** **Gemini 3.1 Flash-Lite** (Google AI Studio) writes the summaries, **GPT-OSS-120B on Groq** reviews them as a second model, and **Qwen 3.8 27B on Groq** was used for a trial run, with every response saved in `runs/` so the results can be scored again without calling the models.
- **Docker:** runs the viewer through Docker Compose, which is built on **FastAPI** with an HTML and JavaScript front end that shows the recommendation, risk scorecard, sector benchmarking, peer comparison and summary for each company.
- **Git and GitHub:** for version control, with every change committed as the work progressed and the repository published from OneCredit's template.
- **Claude Code:** was used as an assistant to write and debug the code, run the evaluations and draft the documents, while the design decisions such as what makes a good summary, the board as a primary decision factor, comparing each company with its sector, the no-accounts rule, the recommendation terms and the layout of the viewer were my own.
