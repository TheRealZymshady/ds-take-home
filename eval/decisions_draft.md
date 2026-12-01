# Draft answers to the 6 design questions (for you to edit)

These are **my drafts**, written to show the reasoning. For each one: keep it, change it, or overrule it,
and add a line in your own words saying why. What you end up with goes into section 1 of `CASE_STUDY.md`,
and you'll be asked about it in the presentation, so only keep what you actually agree with.

---

## 1. If the summary could show only one sentence, what must it contain?

**Draft:** the attention level and the single most serious reason for it. For example: "High attention: a winding-up petition
against it has been pending since Feb 2024." What the company *does* comes second, because the team already sees
the name and industry in the page header (see the mock in the README).

*Alternative:* lead with what the company does, then the risk. That's friendlier to read, but the risk can be missed.

**Your view:**

---

## 2. Pending winding-up petition but excellent financials (SYN-001389): look closer or reject? Should the summary decide?

**Draft:** "look closer", and **the summary doesn't decide**. Its job is triage, not a decision. A pending petition is
serious enough to make the attention High no matter what the financials say, because petitions are often filed over
unpaid debts, and growth funded by borrowing (liabilities went from 1.5x to 2.5x equity) fits that pattern.
But the RM50k petition could be a dispute the company is about to win. Only a person reading the case can tell.

*Alternative:* auto-reject anything with a pending winding-up petition. That's simpler, but a summary that rejects
takes the decision away from the team, and one mistake loses a good partner.

**Your view:**

---

## 3. How should missing information be treated (no accounts, a missing year, old figures)?

**Draft:** as a finding, not as neutral. No accounts for an 11-year-old company is a High-level flag, because
we can't check anything. A single missing year is a "watch" item. The age of the latest accounts is always stated,
because a 21-month-old balance sheet (SYN-000545's latest is Mar 2024) can hide a company that has since collapsed.

*Alternative:* only flag what's present and wrong, and stay silent on gaps. That's cleaner, but silence reads as "all fine".

**Your view:** a company without financial statements can't be evaluated: there isn't enough data to judge its
strengths or weaknesses, and with nothing audited its audit score is too low. So it doesn't meet the required level to
be taken on as a client until it provides audited accounts. *(Built into the scorecard and prompt v4.)*

---

## 4. Plaintiff vs defendant: does being sued count more? Should settled or withdrawn cases be mentioned?

**Draft:** yes, being sued counts more. A defendant case is someone saying *this company* didn't pay or deliver.
Plaintiff cases (SYN-000640 sues customers often) say more about its customers, so they're context, not a flag.
Pending cases against the company are flagged. Settled or withdrawn ones only get a mention when they're large
(SYN-000397 settled RM7.4M, more than a year's revenue) or are winding-up petitions, because a history of them is a pattern.

*Alternative:* count all cases equally. That's simpler, but it punishes companies for chasing their own debts.

**Your view:**

---

## 5. Is 100% ownership by a holding company safer or riskier?

**Draft:** neither on its own, so it's a note, not a flag. It matters when the subsidiary is weak: SYN-000785 is
losing money with equity down to RM0.4M, and whether its parent keeps funding it decides whether it survives.
The record can't tell us, so the summary raises the question rather than answering it.

**Your view:**

---

## 6. Which lens (auditor, business owner, accountant) is most convincing?

**Draft:** for *this* team, the auditor's first question, "can I trust these numbers?", comes first, because every other
judgment depends on it. After that comes the business owner's "will they still be around?", which is the team's real
question. The accountant's ratios are the evidence for it. SYN-000545 shows why the order matters: an accountant
reading its FY2024 numbers sees a healthy company, but it's being wound up.

**Your view:**

---

## 7. (Added by you) Judge a company against its own industry, not only against fixed ratings

**Your view:** different businesses get their strength from different places, so analyse each one against its
industry. Some have lower revenue but are strong businesses that will carry on, so evaluate the business model too,
and what can be seen of their customers, not just the rating. If a company is the best in its industry, that should
be taken into account when choosing a main supplier or client.

*(Built in as `src/industry.py` and prompt v4: each company's rank among its industry peers, how it compares with the
industry median on each key metric, an "industry leader" mark for the top scorer in an industry of 3 or more, and a
business-model profile read from its accounts. Limits: peer groups here are 2–7 companies, and the record has no
customer data, so customers are inferred from payment days and debt-recovery cases only.)*

---

## 8. (Added by you) The board is a primary decision factor

**Your view:** when deciding on a company, take its board into account as a key metric, because the board makes the
decisions. If the board scores low, the company's future isn't stable, so the board is a primary factor in the decision.

*(Built into `src/score.py` and prompt v5: the board now carries 15 of the 100 points with five ratings of its own
(directors' experience, board stability, change of control, independent oversight, key-person dependence), and a
board rating below 6/10 forces High risk. That rule newly moved SYN-000029, SYN-000510 and SYN-001472 to High.
In each, one person owns most of the company and either joined the board in the last year or sits on a two-person board.)*

---

## 9. (Added by you) Not all evidence weighs the same: the board tells you the future, the accounts tell you the past

**Your view:** take the severity of each kind of data into account. The board shows where the company is heading: a
good board can make it better or keep performance going. If the board is bad but every other metric is good, the
good metrics are no use, because they could be past performance under a board that has since changed, so we can't
trust the future if the current board is bad. And when choosing a main supplier or client, take into account if a
company is the best in its industry, even when its revenue isn't the highest.

**Checked from an auditor's point of view:**
- *Supported:* ISA 570 lists a change in key management as an event that can cast doubt on going concern, so a new
  board does weaken what past results say about the future. ISA 240 names "domination of management by a single
  person … without compensating controls" as a fraud risk factor, which is the key-person concern. ISA 315 expects
  the auditor to understand governance before relying on anything else.
- *Refinement:* a board change isn't automatically bad (new owners can bring capital or a turnaround). It means "the
  past may not repeat", not "the future will be worse". And the record only shows tenure, designations and
  ownership, not competence or track record, so the board rating is an indicator, not proof.
- *Refinement:* an auditor wouldn't discard good audited accounts because of the board alone; they'd weigh both. So a
  weak board forces High risk, which means "look closer", not an automatic rejection.

*(Built into `src/decision.py` and prompts v6–v7: each company gets a recommendation in standard credit terms
(Preferred counterparty, Approve, Approve with conditions, Refer for enhanced due diligence, Decline) and a
forward-looking assessment that keeps the forward-looking evidence apart from past results, and says when the
numbers were earned under a previous board. "Preferred counterparty" needs Low risk, a board of 8+/10 and first
place in a sector of three or more: 8 companies.)*
