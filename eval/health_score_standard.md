# Risk scorecard: the standard

**In short:**
- Each company is rated 1–10 on 26 measures, grouped into 9 areas, and totalled out of 100.
- **75+ is Low risk, 55–74 Medium, under 55 High.**
- Some events force High risk whatever the score: being wound up, a pending winding-up petition, an audit disclaimer,
  a going-concern warning, negative equity, no accounts, or a board rated below 6/10.
- The board is weighted as a primary factor, because it makes the decisions.
- Every threshold below says where it comes from.


Every summary from v3 on carries a risk level (Low / Medium / High) and a score out of 100. Code calculates both
(`src/score.py`) from the record, so the same record always gets the same result and every rating can be traced
to a threshold below.

It answers the vetting team's question: **can this company be relied on as a supplier or partner?** It's a
triage aid, not a credit rating, and not a decision.

## Where the thresholds come from

There's no single licensed standard that publishes "good / medium / bad" cut-offs for these ratios. Rating agencies
(e.g. RAM and MARC in Malaysia) use their own methodologies, and audit standards say *which* signals matter, not
where to draw the line. So each threshold is anchored to the most authoritative source available for it, and the
source is named:

| Source | What it's used for |
|---|---|
| **ISA 705 (Revised)**, *Modifications to the Opinion in the Independent Auditor's Report* | Rating audit opinions (unmodified, qualified, adverse, disclaimer) |
| **ISA 570 (Revised)**, *Going Concern* | The knockouts, and which financial signals count: net liability or net current liability position, negative operating cash flows, substantial operating losses, adverse key ratios, legal proceedings the company may be unable to satisfy, changes in key management |
| **ISA 315 (Revised 2019)**, understanding the entity | Why ownership and board changes are rated |
| **Companies Act 2016** (winding up by the Court) | Why winding-up status and petitions are knockouts |
| **MFRS** (Malaysian Financial Reporting Standards) | How the figures themselves are measured (equity, EBITDA, cash flows) |
| **Altman Z″-score** (Altman, 1995), the published model for non-manufacturing and emerging-market companies | Solvency zones: above 2.6 safe, 1.1–2.6 grey, below 1.1 distress |
| **Common bank lending practice** | Debt service cover (lenders typically require at least 1.25), interest cover, debt to EBITDA |
| **Conventional credit terms** (30 / 60 / 90 days) | Receivable, inventory and payable days |

The bands *between* those anchor points (e.g. EBITDA margin 10% = 7/10) are my judgment, checked against how the
50 companies spread out (median EBITDA margin 10%, median current ratio 1.7, median debt service cover 1.6).

## How the score is built

1. **Rate each metric 1–10** using the tables below (latest financial year).
2. **Average the metrics in each pillar**, then weight the pillars. The weights add up to 100.
3. **Total = sum of the weighted pillars, out of 100.** A metric that can't be calculated (e.g. no inventory) is
   left out. A pillar with nothing to rate is left out and the total is rescaled. If less than half of the 100
   points can be assessed (no accounts at all), **no total is given**.
4. **Risk level from the total:** 75–100 **Low**, 55–74 **Medium**, below 55 **High**.
5. **Knockouts force High risk** whatever the total. These are events where ISA 570 or the Companies Act say the
   company's survival is in question, so strong ratios elsewhere can't make up for them.

### Knockouts (forced High)

| Event | Basis |
|---|---|
| Status is "Winding up" (or any non-active status) | Companies Act 2016 |
| A winding-up petition against it is pending | Companies Act 2016; ISA 570 (legal proceedings) |
| Disclaimer of opinion on any year | ISA 705: the numbers are unverified |
| Material uncertainty about going concern | ISA 570 |
| Negative equity | ISA 570: net liability position |
| No financial statements at all | Nothing can be verified (my rule: doesn't meet the minimum requirement) |
| Board rating below 6/10 | My rule: the board makes the decisions, so a weak board makes the future unstable (ISA 570 also lists loss or change of key management) |

### Pillars and weights

| Pillar | Weight | Metrics |
|---|---|---|
| Profitability and growth | 15 | EBITDA margin, net margin, return on equity, yearly revenue growth |
| Cash flow | 15 | Operating cash flow margin, free cash flow margin |
| Liquidity | 10 | Current ratio, quick ratio, net working capital (as a share of revenue) |
| Working capital and efficiency | 5 | Days customers take to pay, days inventory is held, days it takes to pay suppliers, asset turnover |
| Debt | 15 | Debt-to-equity (borrowings/equity), borrowings/EBITDA, interest cover, debt service cover |
| Capital strength | 10 | Change in equity over the years shown, Altman Z″ |
| Audit and reporting | 10 | Audit opinions |
| Legal | 5 | Court cases against it |
| **Board and ownership** | **15** | Directors' experience, board stability, change of control, independent oversight, key-person dependence |

**The board is a primary factor** (my decision): the board makes the company's decisions, so a weak board means its
future is unstable however good its numbers look. It carries 15 points, has five ratings of its own, and a board rating
below 6/10 forces High risk. Debt carries 15 as well, because for a supplier or partner the main way a relationship
fails is the company being unable to pay its debts. Legal is weighted lightly *because* its worst cases are knockouts.

### Rating tables (1–10)

**Higher is better.** The rating is the first row the value reaches. Anything below the last row gets 1.

| Metric | 10 | 8 | 7 | 6 | 5 | 4 | 3 | 2 |
|---|---|---|---|---|---|---|---|---|
| EBITDA margin | ≥ 20% | ≥ 15% | ≥ 10% | | ≥ 5% | | ≥ 0% | |
| Net margin | ≥ 10% | ≥ 5% | | ≥ 2% | | ≥ 0% | | ≥ −5% |
| Return on equity (profit / average equity) | ≥ 15% | ≥ 10% | | ≥ 5% | | ≥ 0% | | ≥ −10% |
| Net working capital / revenue | ≥ 10% | ≥ 5% | | ≥ 0% | | | ≥ −5% | |
| Asset turnover (revenue / assets) | ≥ 1.5x | ≥ 1.0x | | ≥ 0.75x | | ≥ 0.5x | | ≥ 0.25x |
| Revenue growth (per year) | ≥ 15% | ≥ 5% | | ≥ 0% | | ≥ −5% | | ≥ −15% |
| Operating cash flow margin | ≥ 15% | ≥ 10% | | ≥ 5% | | ≥ 0% | | ≥ −5% |
| Free cash flow margin | ≥ 5% | | ≥ 0% | | | ≥ −5% | | ≥ −10% |
| Current ratio | ≥ 2.0 | ≥ 1.5 | | ≥ 1.2 | | ≥ 1.0 | | ≥ 0.8 |
| Quick ratio | ≥ 1.5 | ≥ 1.0 | | | ≥ 0.8 | | ≥ 0.5 | |
| Interest cover | ≥ 5x | ≥ 3x | | ≥ 2x | | ≥ 1.5x | | ≥ 1x |
| Debt service cover | ≥ 2.0 | ≥ 1.5 | | ≥ 1.25 | | ≥ 1.0 | | ≥ 0.8 |
| Equity change over the period | ≥ +10% | ≥ 0% | | | ≥ −20% | | ≥ −50% | |
| Altman Z″ | ≥ 2.6 (safe) | | ≥ 2.0 | | ≥ 1.1 (grey) | | ≥ 0 | |

**Lower is better.** The rating is the first row the value is within.

| Metric | 10 | 8 | 6 | 4 | 2 |
|---|---|---|---|---|---|
| Days customers take to pay | ≤ 30 | ≤ 45 | ≤ 60 | ≤ 90 | ≤ 120 |
| Days inventory is held | ≤ 30 | ≤ 60 | ≤ 90 | ≤ 120 | ≤ 180 |
| Days it takes to pay suppliers | ≤ 30 | ≤ 45 | ≤ 60 | ≤ 90 | ≤ 120 |
| Debt-to-equity (borrowings / equity) | ≤ 0.25 | ≤ 0.5 | ≤ 1.0 | ≤ 1.5 | ≤ 2.5 |
| Borrowings / EBITDA | ≤ 1x | ≤ 2x | ≤ 3x | ≤ 4x | ≤ 5x |

Special cases: negative equity rates debt-to-equity and return on equity 1 (the ratio is meaningless). Borrowings with negative
EBITDA rate 1, and no borrowings rate 10.

**Why slow supplier payment scores low:** the team is vetting this company *as a supplier or partner*. A company
that takes 90+ days to pay its own suppliers is either stretched for cash or a difficult counterparty.

**Audit and reporting** (ISA 705 / ISA 570): clean opinion every year 10; clean but a year missing 7; qualified or
adverse 4; going-concern uncertainty 3; disclaimer, or no accounts at all, 1.

**Legal:** nothing against it 10; past cases against it, none open 8; open cases against it 5; then −1 for a
judgment entered against it, −2 for earlier winding-up petitions, −2 for a settled or lost claim bigger than a year's
revenue (minimum 1). A pending winding-up petition is 1. Cases the company *brought* don't count against it.

**Board and ownership** (five ratings, averaged; the record date is 31 Dec 2025):

| Rating | 10 | 8 | 6 | 5 | 4 | 3 | 2 |
|---|---|---|---|---|---|---|---|
| Directors' average time on the board | ≥ 10 yrs | ≥ 5 yrs | ≥ 3 yrs | | ≥ 1 yr | | under 1 yr |
| Share of directors appointed in the last 12 months | none | ≤ 20% | | ≤ 40% | | ≤ 60% | (1 above 60%; −1 for a recent name change) |
| Change of control (a 25%+ owner joined the board in the last 12 months) | no | | | | | | yes |
| Independent oversight | an independent director | | | none, 3+ directors | none, 2 directors | | |
| Key-person dependence (largest owner) | under 50% | owned by a company | | | 75% or more | | |

Key-person dependence rates 7 when the largest individual owner holds 50–74%. A company owned by a holding company
rates 8, since decisions sit with the parent.

## Not assessable from the record

These are part of a full assessment, but they aren't in the data, so they're listed in every scorecard instead of
being guessed:

- **Strategy:** needs a management interview or business plan.
- **Logistics and operations** (on-time delivery, capacity use): needs a site visit or reference checks.
- **Customers** (lifetime value vs acquisition cost, retention or churn, NPS): needs the company's own customer data.
- **People** (employee productivity and turnover): needs headcount and HR data.
- **Inventory carrying cost:** not reported. It's *estimated* for companies holding inventory, at an assumed 25% of
  inventory value a year (the commonly quoted range is 20–30%), and shown for context, not scored. Inventory
  efficiency is scored through days inventory is held.

## Known limits

- **The weights and bands are judgment, not calibration.** There's no outcome data (which companies later failed),
  so they can't be fitted. With outcome data, a logistic regression on these same metrics would be the next step.
- **One scale for every industry.** A builder normally waits longer to be paid than a café. Industry benchmarks
  would make the working-capital and margin bands fairer.
- **Cliffs at thresholds.** A current ratio of 0.99 and 1.00 land in different bands.
- **Altman Z″ uses an approximation:** retained earnings aren't in the record, so they're taken as equity minus
  share capital (assuming no other reserves).
- **Old accounts.** The latest accounts are 12–21 months old, so the financial part describes the company as it was then.

## Where the 50 companies land

| Risk | Count | Typical reasons |
|---|---|---|
| High | 20 | 14 by knockout (winding up, pending petitions, disclaimers, going-concern doubt, negative equity, no accounts, weak board); 6 on score: sustained losses, cash burn, debt cover below 1 |
| Medium | 9 | Thin margins, debt service cover around 1, slow payment cycles |
| Low | 21 | Profitable, cash-generative, clean audits, no cases against them |

Two companies show why the knockouts exist: **SYN-000545** (being wound up) and **SYN-001389** (pending winding-up
petition) score **75/100 and 73/100 on their numbers alone** (Low and Medium). On their ratios they look healthy.
Only the legal and audit record shows the risk.

## Industry view (alongside the score, not part of it)

Each company is also compared with its own industry in this sample (`src/industry.py`): its rank by score, where it
beats or trails the industry median (revenue, margins, return on equity, cash flow, liquidity, debt-to-equity, asset
turnover, payment days), and a business-model profile read from its accounts. The top scorer in an industry of three
or more is marked **industry leader**, so a smaller company that's the strongest in its field gets credit when the
team picks a main supplier. It isn't folded into the 100 points, because peer groups here are only 2–7 companies,
which is too few to set ratings on.
