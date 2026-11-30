"""Work out each company's red flags and key figures from its record, in plain Python.

Two reasons this is code and not left to the LLM:
1. Arithmetic and "did it notice the one bad field in 2,000 tokens" are where LLMs slip. Code doesn't.
2. The same list is the checklist the evaluation scores summaries against.

Severity is about what the vetting team should do with it:
- critical: on its own, enough to stop and look closely (or walk away)
- high: a real weakness the reader must see
- watch: context worth a line, not alarming on its own
"""

from dataclasses import dataclass, field
from datetime import date

RECORD_DATE = date(2025, 12, 31)
RECENT_DAYS = 365  # "recent" director/ownership changes
NAME_CHANGE_DAYS = 2 * 365


@dataclass
class Flag:
    code: str
    severity: str  # critical | high | watch
    text: str  # a plain-English line with the numbers, given to the LLM


@dataclass
class Facts:
    registration_number: str
    name: str
    flags: list[Flag] = field(default_factory=list)
    figures: list[dict] = field(default_factory=list)  # one per financial year, oldest first
    notes: list[str] = field(default_factory=list)  # neutral context (ownership, location, language)

    def by_severity(self, severity: str) -> list[Flag]:
        return [f for f in self.flags if f.severity == severity]


def rm(amount: float) -> str:
    """RM 1,234,567 -> 'RM1.23M', RM 45,000 -> 'RM45k'."""
    sign = "-" if amount < 0 else ""
    amount = abs(amount)
    if amount >= 1_000_000:
        return f"{sign}RM{amount / 1_000_000:.2f}M"
    if amount >= 1_000:
        return f"{sign}RM{amount / 1_000:.0f}k"
    return f"{sign}RM{amount:.0f}"


def days_before_record(iso: str) -> int:
    return (RECORD_DATE - date.fromisoformat(iso)).days


def year_figures(year: dict) -> dict:
    s = year["statements"]
    r = year["ratiosAndMetrics"]
    cl = s["currentLiabilities"]
    return {
        "year": year["financialYear"],
        "year_end": year["financialYearEnd"],
        "audit": year["audit"]["opinion"],
        "revenue": s["revenue"],
        "profit_after_tax": s["profitAfterTax"],
        "equity": s["totalEquity"],
        "cash": s["cash"],
        "operating_cash_flow": s["operatingCashFlow"],
        "borrowings": s["borrowings"],
        "current_ratio": s["currentAssets"] / cl if cl else None,
        # leverageRatio = total liabilities / equity. Meaningless once equity is negative, so drop it then.
        "leverage": r["capitalStructure"]["leverageRatio"] if s["totalEquity"] > 0 else None,
        "interest_cover": r["capitalStructure"]["interestCoverageRatio"],
        "debt_service_cover": r["capitalStructure"]["debtServiceCoverageRatio"],
        "days_sales_outstanding": r["operationalEfficiency"]["daysSalesOutstanding"],
    }


def company_flags(c: dict) -> Facts:
    p = c["profile"]
    years = c["financials"]["years"]
    cases = c["litigation"]["cases"]
    rel = c["relationships"]
    facts = Facts(c["registrationNumber"], p["companyName"])
    facts.figures = [year_figures(y) for y in years]
    add = facts.flags.append

    # --- status and court ---------------------------------------------------------------------------
    if p["status"].lower() != "active":
        add(Flag("status", "critical", f"Company status is '{p['status']}'."))

    def defendant(case_type: str | None = None, statuses: tuple[str, ...] = ()) -> list[dict]:
        return [
            k
            for k in cases
            if k["role"] == "defendant"
            and (case_type is None or k["caseType"] == case_type)
            and (not statuses or k["status"] in statuses)
        ]

    pending_wu = defendant("Winding-up petition", ("Pending",))
    if pending_wu:
        oldest = min(k["filedOn"] for k in pending_wu)
        add(Flag("winding_up_pending", "critical",
                 f"{len(pending_wu)} winding-up petition(s) against it still pending (oldest filed {oldest}), "
                 f"claims {', '.join(rm(k['claimAmount']) for k in pending_wu)}."))  # fmt: skip
    past_wu = [k for k in defendant("Winding-up petition") if k["status"] != "Pending"]
    if past_wu:
        outcomes = ", ".join(f"{k['status'].lower()} ({k['filedOn'][:4]})" for k in past_wu)
        add(Flag("winding_up_history", "high", f"{len(past_wu)} earlier winding-up petition(s) against it: {outcomes}."))

    pending_other = [k for k in defendant(statuses=("Pending",)) if k["caseType"] != "Winding-up petition"]
    if pending_other:
        total = sum(k["claimAmount"] for k in pending_other)
        kinds = sorted({k["caseType"].lower() for k in pending_other})
        add(Flag("pending_suits", "high",
                 f"{len(pending_other)} other pending case(s) against it ({', '.join(kinds)}), {rm(total)} claimed in total."))  # fmt: skip

    lost = [k for k in defendant(statuses=("Judgment entered",)) if k["caseType"] != "Winding-up petition"]
    if lost:
        add(Flag("judgments_against", "high",
                 f"{len(lost)} judgment(s) entered against it, {rm(sum(k['claimAmount'] for k in lost))} in total."))  # fmt: skip

    # A settled or lost claim bigger than a year's revenue is a shock to the business even if it's over.
    if facts.figures:
        latest_revenue = facts.figures[-1]["revenue"]
        big = [k for k in defendant(statuses=("Settled", "Judgment entered")) if k["claimAmount"] > latest_revenue]
        for k in big:
            add(Flag("claim_exceeds_revenue", "high",
                     f"{k['status']} a {rm(k['claimAmount'])} {k['caseType'].lower()} claim ({k['filedOn']}), "
                     f"more than its latest annual revenue of {rm(latest_revenue)}."))  # fmt: skip

    # --- audit and missing information --------------------------------------------------------------
    for y in years:
        opinion = y["audit"]["opinion"]
        if opinion.startswith("Disclaimer"):
            add(Flag("audit_disclaimer", "critical",
                     f"Auditor gave a disclaimer of opinion on FY{y['financialYear']}: those accounts weren't verified."))  # fmt: skip
        elif "going concern" in opinion.lower():
            add(Flag("going_concern", "critical",
                     f"Auditor flagged material uncertainty about it continuing as a going concern (FY{y['financialYear']})."))  # fmt: skip
        elif opinion != "Unqualified":
            add(Flag("audit_other", "high", f"Audit opinion for FY{y['financialYear']}: {opinion}."))

    if not years:
        age = days_before_record(p["incorporationDate"]) // 365
        add(Flag("no_financials", "high", f"No financial statements on record, despite being incorporated {age} years ago."))
    else:
        fys = [y["financialYear"] for y in years]
        missing = sorted(set(range(fys[0], fys[-1] + 1)) - set(fys))
        if missing:
            add(Flag("missing_year", "watch", f"No accounts for FY{', FY'.join(map(str, missing))} (gap in the record)."))

    # --- financial health (latest year, with the trend where it matters) ----------------------------
    if facts.figures:
        f = facts.figures
        last = f[-1]

        if last["equity"] < 0:
            add(Flag("negative_equity", "critical",
                     f"Negative equity of {rm(last['equity'])} in FY{last['year']}: liabilities exceed assets."))  # fmt: skip
        elif len(f) > 1 and f[0]["equity"] > 0 and last["equity"] < 0.5 * f[0]["equity"]:
            add(Flag("equity_erosion", "high",
                     f"Equity fell from {rm(f[0]['equity'])} (FY{f[0]['year']}) to {rm(last['equity'])} (FY{last['year']})."))  # fmt: skip

        losses = 0
        for y in reversed(f):
            if y["profit_after_tax"] >= 0:
                break
            losses += 1
        if losses >= 2:
            trail = " -> ".join(rm(y["profit_after_tax"]) for y in f[-losses:])
            add(Flag("repeated_losses", "high", f"Loss-making for {losses} years running ({trail})."))
        elif losses == 1:
            add(Flag("latest_loss", "watch", f"Made a loss of {rm(last['profit_after_tax'])} in FY{last['year']}."))

        if last["current_ratio"] is not None and last["current_ratio"] < 1:
            add(Flag("low_liquidity", "high",
                     f"Current ratio {last['current_ratio']:.2f} in FY{last['year']}: short-term liabilities exceed short-term assets."))  # fmt: skip

        dscr = last["debt_service_cover"]
        if dscr is not None and dscr < 1 and last["borrowings"] > 0:
            below = sum(1 for y in f if y["debt_service_cover"] is not None and y["debt_service_cover"] < 1)
            span = f" ({below} of {len(f)} years)" if below > 1 else ""
            add(Flag("debt_service", "high",
                     f"Debt service cover {dscr:.2f} in FY{last['year']}{span}: operating cash doesn't cover debt payments."))  # fmt: skip

        if last["operating_cash_flow"] < 0 and last["cash"] < -last["operating_cash_flow"]:
            months = 12 * last["cash"] / -last["operating_cash_flow"]
            add(Flag("cash_runway", "high",
                     f"Burned {rm(-last['operating_cash_flow'])} of operating cash in FY{last['year']} with {rm(last['cash'])} "
                     f"in the bank: about {months:.0f} months at that rate."))  # fmt: skip

        if last["leverage"] is not None and last["leverage"] > 2:
            add(Flag("high_leverage", "watch", f"Liabilities are {last['leverage']:.1f}x equity in FY{last['year']}."))

        ic = last["interest_cover"]
        if ic is not None and 0 <= ic < 1.5 and last["profit_after_tax"] >= 0:
            add(Flag("thin_interest_cover", "watch", f"Interest cover only {ic:.1f}x in FY{last['year']}."))

        if len(f) > 1 and f[0]["revenue"] > 0:
            change = last["revenue"] / f[0]["revenue"] - 1
            if change <= -0.2:
                add(Flag("revenue_decline", "watch",
                         f"Revenue down {abs(change):.0%} from {rm(f[0]['revenue'])} (FY{f[0]['year']}) to {rm(last['revenue'])}."))  # fmt: skip

        stale = days_before_record(last["year_end"])
        facts.notes.append(f"Latest accounts are FY{last['year']}, ending {last['year_end']} ({stale // 30} months before the record date).")

    # --- people and ownership -----------------------------------------------------------------------
    holdings = {s["name"]: s["percentage"] for s in rel["shareholders"]}
    recent = [d for d in rel["directors"] if days_before_record(d["appointedOn"]) <= RECENT_DAYS]
    new_owners = [d for d in recent if holdings.get(d["name"], 0) >= 25]
    if new_owners:
        who = ", ".join(f"{d['name']} ({holdings[d['name']]}%, appointed {d['appointedOn']})" for d in new_owners)
        add(Flag("control_change", "high", f"Major shareholder joined the board in the last year: {who}."))
    elif len(recent) >= 2:
        add(Flag("board_turnover", "watch",
                 f"{len(recent)} of {len(rel['directors'])} directors appointed in the last 12 months."))  # fmt: skip

    for former in p["formerNames"]:
        if days_before_record(former["changedOn"]) <= NAME_CHANGE_DAYS:
            add(Flag("recent_rename", "watch", f"Changed its name from {former['name']} on {former['changedOn']}."))

    top = max(rel["shareholders"], key=lambda s: s["percentage"])
    if top["type"] == "company":
        facts.notes.append(f"{top['percentage']:g}% owned by {top['name']} (a company), so parent support matters.")
    elif top["percentage"] >= 75:
        facts.notes.append(f"Effectively one-owner: {top['name']} holds {top['percentage']:g}%.")

    plaintiff = [k for k in cases if k["role"] == "plaintiff"]
    if plaintiff and not defendant():
        facts.notes.append(f"All {len(plaintiff)} court cases are ones it brought (mostly chasing money owed to it), none against it.")
    return facts
