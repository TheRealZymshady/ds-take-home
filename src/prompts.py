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


# v3: the risk scorecard (src/score.py) replaces the High/Medium/Low attention level.
# The model writes the explanation; the scorecard table itself is added by code afterwards (see
# scorecard_markdown), so the ratings in it can't be misquoted.
from src.score import scorecard  # noqa: E402

V3_RULES = """
- The first line must be exactly: **Risk: {risk}. {score}.** followed by one sentence naming the main reasons.
- If the risk was forced to High by a knockout, say so plainly in that sentence (e.g. "despite strong financials").
- Don't add a scorecard table; one is attached automatically after your text."""


def v3(company: dict) -> list[dict]:
    facts = company_flags(company)
    card = scorecard(company, facts)
    score = f"Score {card.total:.0f}/100" if card.total is not None else "No overall score (not enough data)"
    system = (
        V1_SYSTEM.replace("**{Attention} attention.** One sentence giving the main reason.\n\n", "")
        .replace("- Use the attention level given in the facts. Don't change it.\n", "")
        + V2_RULES
        + V3_RULES.replace("{risk}", card.risk).replace("{score}", score)
    )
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
    rows.append(f"| **Total** | 100 | **{total}** | **Risk: {card.risk}** |")
    notes = [f"_{i[0].upper() + i[1:]}._" for i in card.info]
    return "\n\n**Scorecard**\n\n" + "\n".join(rows) + "\n\n" + "  \n".join(notes)


VERSIONS["v3"] = v3
POSTPROCESS = {"v3": scorecard_markdown}
