"""The prompt versions. Each one takes a company record and returns chat messages.

v0 is the naive starting point on purpose: it shows what you get without thinking about the reader.
v1 adds what we decided a vetting team needs: a fixed layout, the red flags worked out in code, and rules
for the traps found in the data (negative-equity ratios, null ratios, Malay descriptions, plaintiff vs defendant).
"""

import json

from src.flags import Facts, company_flags, rm


def v0(company: dict) -> list[dict]:
    return [
        {
            "role": "user",
            "content": "Summarise this company for a team that vets suppliers and partners.\n\n" + json.dumps(company),
        }
    ]


def attention_level(facts: Facts) -> str:
    """Decided in code, so the same record always gets the same level."""
    if facts.by_severity("critical"):
        return "High"
    if facts.by_severity("high"):
        return "Medium"
    return "Low"


V1_SYSTEM = """You write the summary a vetting team reads first, before the full record of a Malaysian company \
they might take on as a supplier or project partner. They use it to decide whether the company needs a closer look.

Use exactly this layout, in Markdown:

**{Attention} attention.** One sentence giving the main reason.

**Business:** what it does (in English), where it operates, how old it is, who owns it.

**Red flags:**
- one bullet per red flag listed in the facts, most serious first, with its numbers
(write "- None found in the record." if there are none)

**Financials (FY<latest>):** revenue, profit, and the direction over the years shown; liquidity and debt in a few words.

**Court cases:** one line. Say whether cases are against the company or brought by it.

**Gaps:** missing or old information, in one line.

Rules:
- Use the attention level given in the facts. Don't change it.
- Mention every critical and high red flag. Watch items can be shortened but not dropped.
- Only use numbers that appear in the facts or the record. Don't calculate new ones. Money in RM, ratios as given.
- If equity is negative, say "negative equity". Never quote a leverage ratio for that year.
- A null ratio means it couldn't be calculated, not zero. Don't mention it.
- The registered state can differ from where the company operates; describe where it operates from the description.
- Translate Malay business descriptions into English.
- Directors and shareholders have placeholder names like "Director 1"; refer to them that way.
- No advice on whether to sign a deal. Plain, factual, 120 to 200 words."""


def fact_sheet(company: dict, facts: Facts) -> str:
    p = company["profile"]
    lines = [
        f"Company: {p['companyName']} ({company['registrationNumber']}), {p['status']}, incorporated {p['incorporationDate']}",
        f"Industry: {p['industry']}. Registered in {p['state']}. Business: {p['natureOfBusiness']}",
        f"Attention level: {attention_level(facts)}",
        "",
        "Red flags (worked out from the record):",
    ]
    lines += [f"- [{f.severity}] {f.text}" for f in facts.flags] or ["- none"]
    lines += ["", "Other notes:"] + [f"- {n}" for n in facts.notes]

    if facts.figures:
        lines += ["", "Key figures by year:"]
        for y in facts.figures:
            parts = [
                f"FY{y['year']} (to {y['year_end']}, audit: {y['audit']})",
                f"revenue {rm(y['revenue'])}",
                f"profit after tax {rm(y['profit_after_tax'])}",
                f"equity {rm(y['equity'])}",
                f"cash {rm(y['cash'])}",
                f"operating cash flow {rm(y['operating_cash_flow'])}",
                f"current ratio {y['current_ratio']:.2f}" if y["current_ratio"] is not None else None,
                f"liabilities/equity {y['leverage']:.2f}" if y["leverage"] is not None else None,
                f"debt service cover {y['debt_service_cover']:.2f}" if y["debt_service_cover"] is not None else None,
            ]
            lines.append("- " + ", ".join(x for x in parts if x))
    return "\n".join(lines)


def v1(company: dict) -> list[dict]:
    facts = company_flags(company)
    user = (
        fact_sheet(company, facts)
        + "\n\nFull record (for details such as directors, shareholders and individual court cases):\n"
        + json.dumps(company)
    )
    return [{"role": "system", "content": V1_SYSTEM}, {"role": "user", "content": user}]


VERSIONS = {"v0": v0, "v1": v1}


# v2: fixes from reading the v1 trial output.
# - v1 printed "{High} attention." literally, so the level is now written into the prompt itself
# - severity tags like "[critical]" leaked into the bullets
# - "Gaps: None" was written even when the accounts were 15 months old
# - it called liquidity "tight" with a current ratio of 1.20, i.e. a judgment the numbers didn't support
V2_RULES = """
- Don't copy the [critical]/[high]/[watch] tags into the summary. Order the bullets by seriousness instead.
- The Gaps line must always say how old the latest accounts are, plus anything missing.
- Only describe liquidity or debt as weak if a red flag says so. Otherwise give the figure without a judgment."""


def v2(company: dict) -> list[dict]:
    facts = company_flags(company)
    level = attention_level(facts)
    system = V1_SYSTEM.replace("**{Attention} attention.**", f"**{level} attention.**") + V2_RULES
    messages = v1(company)
    messages[0] = {"role": "system", "content": system}
    return messages


VERSIONS["v2"] = v2


# v3: the risk scorecard (src/score.py) replaces the High/Medium/Low attention level, and the note is written
# the way an analyst would brief a colleague (plain words, ratios explained) instead of a form to fill in.
# The model writes the explanation; the scorecard table itself is added by code afterwards (see
# scorecard_markdown), so the ratings in it can't be misquoted.
from src.score import scorecard  # noqa: E402

V3_SYSTEM = """You're an experienced credit analyst briefing a colleague on a Malaysian company they might take on \
as a supplier or project partner. Your colleague is busy and isn't an accountant. Write the note they read before \
opening the full record.

Use this layout, in Markdown:

**Risk: {risk} · {score}**

A short opening paragraph (2-3 sentences): what the company does and where, then your overall read and the main \
reason for it. Say it the way you'd say it out loud, e.g. "On paper it's growing fast and making money, but a \
creditor has been trying to have it wound up since February 2024."

**What to look at**
- one bullet per red flag in the facts, most serious first; say what it means in everyday words, then the number
  (e.g. "It owes more in the next 12 months than it can readily turn into cash (current ratio 0.81).")
(if there are none: "- Nothing in the record stands out.")

**The numbers:** two or three sentences on revenue, profit and cash over the years shown, and how stretched it is on debt.

**People and court cases:** one or two sentences: who owns and runs it, any recent changes, and whether court cases \
are against it or brought by it.

**What we don't know:** one sentence: how old the latest accounts are, anything missing, and that strategy and \
logistics aren't covered by the record.

Rules:
- Use the risk level and score given in the facts exactly. If a knockout forced High risk, say so plainly in the
  opening paragraph, e.g. "its numbers alone would put it at Medium".
- Mention every knockout and every critical or high red flag.
- Only use numbers from the facts or the record; don't work out new ones. Money in RM.
- Explain any ratio in plain words the first time it appears, using these meanings (don't invent others):
  current ratio = whether it can cover the next 12 months' bills from assets it can turn into cash within a year;
  liabilities/equity = how much of the business creditors fund compared with the owners (2.5 means creditors put in
  RM2.50 for every RM1 from the owners; it does NOT mean it owes more than it owns);
  debt service cover = how many times its operating cash covers the debt payments due (below 1 means it can't);
  interest cover = how many times operating profit covers interest; Altman Z'' = a published insolvency-risk score.
- Your judgment words must match the scorecard rating of the metric: 8-10 is strong/comfortable, 5-7 is moderate,
  1-4 is weak/stretched. Don't call something stretched if it's rated 8.
- If equity is negative, say it owes more than it owns ("negative equity"); never quote a leverage ratio for it.
- A null ratio means it couldn't be calculated, not zero; leave it out.
- Describe where it operates from the business description; the registered state can differ.
- Translate Malay business descriptions into English. Refer to people by their placeholder names ("Director 1").
- Don't recommend signing or rejecting. No filler ("it is important to note", "overall"), no exclamation marks.
- Don't add a scorecard table; one is attached automatically after your text.
- 150 to 230 words before the table."""


def v3(company: dict) -> list[dict]:
    facts = company_flags(company)
    card = scorecard(company, facts)
    score = f"{card.total:.0f}/100" if card.total is not None else "no overall score (not enough data)"
    system = V3_SYSTEM.replace("{risk}", card.risk).replace("{score}", score)
    user = (
        fact_sheet(company, facts).replace(f"Attention level: {attention_level(facts)}", "Risk scorecard:\n" + card.table())
        + "\n\nFull record (for details such as directors, shareholders and individual court cases):\n"
        + json.dumps(company)
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def scorecard_markdown(company: dict) -> str:
    card = scorecard(company, company_flags(company))
    rows = ["| Area | Weight | Rating | Based on |", "|---|---|---|---|"]
    for p in card.pillars:
        rating = f"{p.rating:.1f}/10" if p.rating is not None else "n/a"
        basis = "; ".join(f"{m.shown} ({m.rating})" for m in p.metrics if m.rating is not None) or "not in the record"
        rows.append(f"| {p.name} | {p.weight} | {rating} | {basis} |")
    total = f"{card.total:.0f}/100" if card.total is not None else "n/a (not enough data)"
    verdict = f"Risk: {card.risk}"
    if not company["financials"]["years"]:
        verdict += ", doesn't meet the minimum requirement (no accounts)"
    rows.append(f"| **Total** | 100 | **{total}** | **{verdict}** |")
    notes = [f"_{i[0].upper() + i[1:]}._" for i in card.info]
    return "\n\n**Scorecard**\n\n" + "\n".join(rows) + "\n\n" + "  \n".join(notes)


VERSIONS["v3"] = v3
POSTPROCESS = {"v3": scorecard_markdown}



# v4: the project owner's own decisions on top of v3.
# - Industry view (src/industry.py): a company is also judged against its industry peers and its business model,
#   so a smaller company that's the strongest in its industry gets credit.
# - No financial statements: say there isn't enough data to evaluate it and that it doesn't meet the minimum
#   requirement to be taken on as a client.
from src.industry import industry_standings  # noqa: E402

_STANDINGS = None

V4_RULES = """
- Add a section after "The numbers": **Against its industry:** two or three sentences on where it ranks among its
  industry peers, where it beats or trails the industry median, and what its accounts say about its business model and
  customers. If it is the industry leader, say so, and note that a company can be the strongest in its industry
  without the highest revenue. Say the peer group is small, and don't claim anything about customers beyond what the
  payment days and court cases show.
- If the company has no financial statements: say plainly in the opening paragraph that there isn't enough data to
  evaluate its strengths and weaknesses, that its audit rating is 1/10 because nothing has been audited, and that it
  doesn't meet the minimum requirement to be taken on as a client until it provides audited accounts. Skip
  "The numbers" and "Against its industry" for it.
- Plain meanings for the newer measures: return on equity = profit as a share of the owners' money in the business;
  debt-to-equity = borrowings for every RM1 of the owners' money; asset turnover = revenue for every RM1 of assets;
  net working capital = short-term assets minus short-term bills.
- In "What we don't know", name the KPIs the record can't give: customer lifetime value vs acquisition cost,
  retention or churn, NPS, on-time delivery, capacity use, and employee productivity and turnover."""


def v4(company: dict) -> list[dict]:
    global _STANDINGS
    if _STANDINGS is None:
        from src.data_checks import load

        _STANDINGS = industry_standings(load())
    messages = v3(company)
    system = messages[0]["content"].replace("- 150 to 230 words before the table.", "- 170 to 260 words before the table.")
    messages[0] = {"role": "system", "content": system + V4_RULES}
    standing = _STANDINGS[company["registrationNumber"]].text()
    messages[1] = {"role": "user", "content": messages[1]["content"].replace(
        "\n\nFull record", "\n\nIndustry standing:\n" + standing + "\n\nFull record", 1)}
    return messages


VERSIONS["v4"] = v4
POSTPROCESS["v4"] = scorecard_markdown


# v5: the board as a primary factor (project owner's decision). The board makes the decisions, so a weak board means
# an unstable future: it now has 15 of the 100 points, five ratings of its own, and a rating below 6/10 forces High
# risk (src/score.py). The note gives the board its own section, ahead of the numbers.
V5_RULES = """
- Replace "People and court cases" with two sections placed straight after "What to look at":
  **The board:** two or three sentences on the people who make the decisions: how long the directors have been on the
  board, any recent appointments or change of control, whether there's an independent director, and how much rides
  on one owner. Give the board's rating out of 10 from the scorecard and what it means. If the board rule forced High
  risk, say so plainly: a weak board makes the company's future decisions hard to rely on.
  **Court cases:** one sentence: whether cases are against it or brought by it."""


def v5(company: dict) -> list[dict]:
    messages = v4(company)
    messages[0] = {"role": "system", "content": messages[0]["content"] + V5_RULES}
    return messages


VERSIONS["v5"] = v5
POSTPROCESS["v5"] = scorecard_markdown


# v6: the decision (src/decision.py). Weighs what points to the future (the board, a change of control, open court
# cases, trends) separately from past results, and names a main-supplier candidate when a company is the best in
# its industry with a strong board. Both are the project owner's decisions.
from src.decision import decide  # noqa: E402

V6_RULES = """
- Add a line straight under the risk line: **Decision: {decision}.** followed by the reason in one sentence, using
  the decision given in the facts exactly.
- Add a section after "Against its industry": **Looking ahead:** two or three sentences that keep what points to
  the future (the board, any recent change of control, open court cases, the direction of revenue and profit)
  apart from past results. If the board changed recently, say plainly that the numbers were earned under the
  previous board and may not carry on. Use the outlook given in the facts.
- In "Against its industry", say what kind of business it is (its business model) and what its accounts suggest
  about its customers, and whether it is the strongest in its industry, even if its revenue is modest.
- Write it the way a colleague would explain it across the desk: short sentences, everyday words."""


def v6(company: dict) -> list[dict]:
    from src.data_checks import load
    from src.flags import company_flags
    from src.score import scorecard

    global _STANDINGS
    if _STANDINGS is None:
        _STANDINGS = industry_standings(load())
    facts = company_flags(company)
    decision = decide(company, facts, scorecard(company, facts), _STANDINGS[company["registrationNumber"]])
    messages = v5(company)
    messages[0] = {"role": "system", "content": messages[0]["content"] + V6_RULES.replace("{decision}", decision.label)}
    messages[1] = {"role": "user", "content": messages[1]["content"].replace(
        "\n\nIndustry standing:", "\n\n" + decision.text() + "\n\nIndustry standing:", 1)}
    return messages


VERSIONS["v6"] = v6
POSTPROCESS["v6"] = scorecard_markdown


# v7: short and direct, but every aspect covered. One line per aspect (risk and decision, red flags, board,
# numbers, industry and business model, looking ahead, court cases, what's unknown), so nothing gets crowded out:
# v5 and v6 grew long and started dropping red flags. Same facts as v6.
V7_SYSTEM = """You write the opening note of a counterparty due-diligence report on a Malaysian company being considered \
as a supplier or partner. It's read by a credit and procurement team. Be brief and precise, use standard finance and \
audit terms, and cover every section below. Each line is one sentence.

Use exactly this layout, in Markdown:

**Risk rating: {risk} · Risk score: {score} · Recommendation: {decision}**
One sentence: the company's principal activity and location, and the main basis for the recommendation.

**Adverse findings**
- one bullet per critical or significant finding in the facts, most serious first, each under 15 words with its key figure
(if there are none: "- No adverse findings in the record.")

**Governance ({board}/10):** one sentence on board tenure, any change of control, independent oversight and ownership concentration.
**Financial position:** one sentence on revenue and profit trend, liquidity, and leverage (gearing, DSCR).
**Sector position:** one sentence on its sector ranking (say if it ranks first), its business model, and its customer base as the accounts suggest.
**Outlook:** one sentence on forward-looking factors (governance, change of control, pending litigation, trend).
**Litigation:** one sentence: cases against the company or brought by it, and what remains pending.
**Limitations:** one sentence: the date of the latest audited accounts, plus "no customer, delivery or staff data".

Rules:
- Use the risk rating, risk score, recommendation and governance rating exactly as given in the facts.
- List every critical and high finding (call high findings "significant"). Fold minor observations into the line they belong to.
- Only use figures from the facts or the record. Money in RM. Don't calculate new figures.
- Standard meanings (don't invent others): current ratio = short-term assets over short-term liabilities; gearing =
  borrowings over equity; liabilities/equity of 2.5 means creditors fund RM2.50 per RM1 of equity (it does NOT mean
  liabilities exceed assets); DSCR = operating cash over debt service due (below 1 means it can't service its debt).
- Negative equity: say liabilities exceed assets. A null ratio means not available, not zero.
- A company in winding up "is in liquidation (winding up)", not "faces a petition".
- If control changed recently, say the results were achieved under the previous board.
- If there are no financial statements: say the company can't be assessed and is declined until it provides audited
  accounts; write "not available" for Financial position and Sector position.
- Translate Malay descriptions into English. Use placeholder names like "Director 1".
- The recommendation is for the team to decide on, not an action already taken: never say "selected" or "approved".
- No headings beyond the layout, no filler. 120 to 180 words.
- Don't add a scorecard table; one is attached automatically."""


def v7(company: dict) -> list[dict]:
    from src.data_checks import load
    from src.flags import company_flags
    from src.score import scorecard

    global _STANDINGS
    if _STANDINGS is None:
        _STANDINGS = industry_standings(load())
    facts = company_flags(company)
    card = scorecard(company, facts)
    standing = _STANDINGS[company["registrationNumber"]]
    decision = decide(company, facts, card, standing)
    board = next(p.rating for p in card.pillars if p.name == "Board and ownership")
    score = f"{card.total:.0f}/100" if card.total is not None else "no score (not enough data)"
    system = (V7_SYSTEM.replace("{risk}", card.risk).replace("{score}", score)
              .replace("{decision}", decision.label).replace("{board}", f"{board:.1f}"))  # fmt: skip
    user = (
        fact_sheet(company, facts).replace(f"Attention level: {attention_level(facts)}", "Risk scorecard:\n" + card.table())
        + "\n\n" + decision.text()
        + "\n\nIndustry standing:\n" + standing.text()
        + "\n\nFull record (for details such as directors, shareholders and individual court cases):\n"
        + json.dumps(company)
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


VERSIONS["v7"] = v7
POSTPROCESS["v7"] = scorecard_markdown
