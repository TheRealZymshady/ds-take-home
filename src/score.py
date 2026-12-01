"""Risk scorecard: each metric is rated 1-10 against a stated threshold table, metrics roll up into weighted
pillars, and the pillars add up to a total out of 100. The total sets the risk level, and a few events
("knockouts") force High risk whatever the total is.

The standard, with the source of every threshold, is in eval/health_score_standard.md. In short:
- audit-related ratings follow ISA 705 (audit opinions) and ISA 570 (going concern)
- solvency uses the Altman Z''-score zones (Altman, 1995, for non-manufacturing and emerging-market firms)
- debt ratings follow common bank lending thresholds (e.g. debt service cover of at least 1.25)
- working-capital days follow conventional credit-term benchmarks (30/60/90 days)

Everything is from the latest financial year unless a rule says otherwise. A metric that can't be calculated
(no inventory, no prior year) is left out and its pillar is averaged over the rest. A pillar with nothing to
score is left out of the total, and the total is rescaled to the pillars that could be scored. If less than half
of the 100 points can be assessed (no accounts at all), no total is given: a number built on 20 points would mislead.
"""

from dataclasses import dataclass, field

from src.flags import Facts, rm

# --- thresholds: (lower bound, rating), checked top to bottom; higher is better ------------------------
HIGHER_IS_BETTER = {
    "ebitda_margin": [(0.20, 10), (0.15, 8), (0.10, 7), (0.05, 5), (0.0, 3)],
    "net_margin": [(0.10, 10), (0.05, 8), (0.02, 6), (0.0, 4), (-0.05, 2)],
    "roe": [(0.15, 10), (0.10, 8), (0.05, 6), (0.0, 4), (-0.10, 2)],  # profit / average equity
    "working_capital_to_revenue": [(0.10, 10), (0.05, 8), (0.0, 6), (-0.05, 3)],
    "asset_turnover": [(1.5, 10), (1.0, 8), (0.75, 6), (0.5, 4), (0.25, 2)],
    "revenue_growth": [(0.15, 10), (0.05, 8), (0.0, 6), (-0.05, 4), (-0.15, 2)],  # yearly, compounded
    "ocf_margin": [(0.15, 10), (0.10, 8), (0.05, 6), (0.0, 4), (-0.05, 2)],
    "fcf_margin": [(0.05, 10), (0.0, 7), (-0.05, 4), (-0.10, 2)],
    "current_ratio": [(2.0, 10), (1.5, 8), (1.2, 6), (1.0, 4), (0.8, 2)],
    "quick_ratio": [(1.5, 10), (1.0, 8), (0.8, 5), (0.5, 3)],
    "interest_cover": [(5.0, 10), (3.0, 8), (2.0, 6), (1.5, 4), (1.0, 2)],
    "debt_service_cover": [(2.0, 10), (1.5, 8), (1.25, 6), (1.0, 4), (0.8, 2)],
    "equity_change": [(0.10, 10), (0.0, 8), (-0.20, 5), (-0.50, 3)],
    "altman_z": [(2.6, 10), (2.0, 7), (1.1, 5), (0.0, 3)],
}
# (upper bound, rating); lower is better
LOWER_IS_BETTER = {
    "receivable_days": [(30, 10), (45, 8), (60, 6), (90, 4), (120, 2)],
    "inventory_days": [(30, 10), (60, 8), (90, 6), (120, 4), (180, 2)],
    "payable_days": [(30, 10), (45, 8), (60, 6), (90, 4), (120, 2)],
    "debt_to_equity": [(0.25, 10), (0.5, 8), (1.0, 6), (1.5, 4), (2.5, 2)],  # borrowings / equity
    "borrowings_to_ebitda": [(1.0, 10), (2.0, 8), (3.0, 6), (4.0, 4), (5.0, 2)],
}

# pillar -> (weight out of 100, metrics in it)
PILLARS = {
    "Profitability and growth": (15, ["ebitda_margin", "net_margin", "roe", "revenue_growth"]),
    "Cash flow": (15, ["ocf_margin", "fcf_margin"]),
    "Liquidity": (10, ["current_ratio", "quick_ratio", "working_capital_to_revenue"]),
    "Working capital and efficiency": (5, ["receivable_days", "inventory_days", "payable_days", "asset_turnover"]),
    "Debt": (15, ["debt_to_equity", "borrowings_to_ebitda", "interest_cover", "debt_service_cover"]),
    "Capital strength": (10, ["equity_change", "altman_z"]),
    "Audit and reporting": (10, ["audit"]),
    "Legal": (5, ["litigation"]),
    # The board makes the decisions, so it's weighted as a primary factor (project owner's decision), and a weak
    # board forces High risk on its own (BOARD_MIN below).
    "Board and ownership": (15, ["board_experience", "board_stability", "board_control", "board_oversight", "key_person"]),
}
BOARD_MIN = 6.0  # a board rating below this (in practice, two or more serious board concerns) forces High risk

RISK_LEVELS = [(75, "Low"), (55, "Medium"), (0, "High")]

# Events that force High risk, whatever the total (flag code -> reason shown to the reader)
KNOCKOUTS = {
    "status": "company is being wound up",
    "winding_up_pending": "a winding-up petition against it is pending",
    "audit_disclaimer": "the auditor disclaimed an opinion on its accounts",
    "going_concern": "the auditor flagged material uncertainty about going concern",
    "negative_equity": "it has negative equity",
}

NOT_ASSESSABLE = [
    "strategy (not in the record; needs a management interview)",
    "logistics and operations, e.g. on-time delivery and capacity use (needs a site visit or reference checks)",
    "customers: lifetime value vs acquisition cost, retention/churn, NPS (needs the company's customer data)",
    "people: employee productivity and turnover (needs headcount and HR data)",
]
CARRYING_COST_RATE = 0.25  # assumed yearly cost of holding inventory, a common rule of thumb (20-30%)


@dataclass
class Metric:
    name: str
    value: float | None
    rating: int | None  # 1-10, None if it can't be calculated
    shown: str  # how the value is written for the reader


@dataclass
class Pillar:
    name: str
    weight: int
    metrics: list[Metric]

    @property
    def rating(self) -> float | None:
        rated = [m.rating for m in self.metrics if m.rating is not None]
        return sum(rated) / len(rated) if rated else None

    @property
    def points(self) -> float | None:
        return None if self.rating is None else self.rating / 10 * self.weight


@dataclass
class Scorecard:
    pillars: list[Pillar]
    total: float | None  # out of 100, rescaled to the pillars that could be scored; None if under half assessable
    assessed_weight: int  # how much of the 100 could actually be scored
    risk: str
    knockouts: list[str] = field(default_factory=list)
    info: list[str] = field(default_factory=list)  # context that isn't scored

    def table(self) -> str:
        score = f"Score {self.total:.0f}/100" if self.total is not None else "No overall score (not enough data)"
        lines = [f"Risk: {self.risk}. {score} ({self.assessed_weight} of 100 points could be assessed)."]
        if self.knockouts:
            lines.append("Forced to High risk because " + "; ".join(self.knockouts) + ".")
        for p in self.pillars:
            head = f"- {p.name} (weight {p.weight}): " + (f"{p.rating:.1f}/10" if p.rating is not None else "not assessable")
            detail = ", ".join(f"{m.shown} -> {m.rating}/10" for m in p.metrics if m.rating is not None)
            lines.append(head + (f" [{detail}]" if detail else ""))
        lines += [f"- Note: {i}" for i in self.info]
        return "\n".join(lines)


def rate(name: str, value: float | None) -> int | None:
    if value is None:
        return None
    if name in HIGHER_IS_BETTER:
        return next((r for bound, r in HIGHER_IS_BETTER[name] if value >= bound), 1)
    return next((r for bound, r in LOWER_IS_BETTER[name] if value <= bound), 1)


def pct(x: float) -> str:
    return f"{x:.1%}"


def financial_metrics(company: dict) -> dict[str, Metric]:
    years = company["financials"]["years"]
    if not years:
        return {}
    last = years[-1]
    s = last["statements"]
    r = last["ratiosAndMetrics"]
    revenue = s["revenue"]
    ebitda = r["profitability"]["ebitda"]
    m: dict[str, Metric] = {}

    def add(name: str, value: float | None, shown: str, rating: int | None = None) -> None:
        m[name] = Metric(name, value, rating if rating is not None else rate(name, value), shown)

    add("ebitda_margin", r["profitability"]["ebitdaMargin"], f"EBITDA margin {pct(r['profitability']['ebitdaMargin'])}")
    add("net_margin", r["profitability"]["netProfitMargin"], f"net margin {pct(r['profitability']['netProfitMargin'])}")
    equity_avg = (s["totalEquity"] + years[-2]["statements"]["totalEquity"]) / 2 if len(years) > 1 else s["totalEquity"]
    if equity_avg <= 0:
        add("roe", None, "return on equity n/a (no positive equity)", rating=1)
    else:
        roe = s["profitAfterTax"] / equity_avg
        add("roe", roe, f"return on equity {pct(roe)}")
    if len(years) > 1 and years[0]["statements"]["revenue"] > 0:
        span = last["financialYear"] - years[0]["financialYear"]
        growth = (revenue / years[0]["statements"]["revenue"]) ** (1 / span) - 1
        add("revenue_growth", growth, f"revenue growth {pct(growth)}/yr")
    else:
        add("revenue_growth", None, "revenue growth n/a")

    add("ocf_margin", r["liquidityAndCashFlow"]["operatingCashFlowMargin"], f"operating cash flow margin {pct(r['liquidityAndCashFlow']['operatingCashFlowMargin'])}")
    fcf = r["liquidityAndCashFlow"]["freeCashFlow"]
    add("fcf_margin", fcf / revenue if revenue else None, f"free cash flow {rm(fcf)}")

    current = s["currentAssets"] / s["currentLiabilities"]
    add("current_ratio", current, f"current ratio {current:.2f}")
    add("quick_ratio", r["liquidityAndCashFlow"]["quickRatio"], f"quick ratio {r['liquidityAndCashFlow']['quickRatio']:.2f}")
    nwc = r["operationalEfficiency"]["netWorkingCapital"]
    add("working_capital_to_revenue", nwc / revenue if revenue else None, f"net working capital {rm(nwc)}")

    ops = r["operationalEfficiency"]
    add("receivable_days", ops["daysSalesOutstanding"], f"customers pay in {ops['daysSalesOutstanding']:.0f} days")
    dio = ops["daysInventoryOutstanding"]
    add("inventory_days", dio, f"inventory held {dio:.0f} days" if dio is not None else "no inventory")
    add("payable_days", ops["daysPayablesOutstanding"], f"pays suppliers in {ops['daysPayablesOutstanding']:.0f} days")
    add("asset_turnover", ops["assetTurnoverRatio"], f"asset turnover {ops['assetTurnoverRatio']:.2f}x")

    if s["totalEquity"] <= 0:
        add("debt_to_equity", None, "debt-to-equity n/a (negative equity)", rating=1)
    else:
        de = s["borrowings"] / s["totalEquity"]
        add("debt_to_equity", de, f"debt-to-equity {de:.2f}")
    if s["borrowings"] == 0:
        add("borrowings_to_ebitda", 0, "no borrowings", rating=10)
    elif ebitda <= 0:
        add("borrowings_to_ebitda", None, f"borrowings {rm(s['borrowings'])} with negative EBITDA", rating=1)
    else:
        add("borrowings_to_ebitda", s["borrowings"] / ebitda, f"borrowings {s['borrowings'] / ebitda:.1f}x EBITDA")
    ic = r["capitalStructure"]["interestCoverageRatio"]
    add("interest_cover", ic, f"interest cover {ic:.1f}x" if ic is not None else "interest cover n/a")
    dscr = r["capitalStructure"]["debtServiceCoverageRatio"]
    add("debt_service_cover", dscr, f"debt service cover {dscr:.2f}" if dscr is not None else "debt service cover n/a")

    if len(years) > 1 and years[0]["statements"]["totalEquity"] > 0:
        change = s["totalEquity"] / years[0]["statements"]["totalEquity"] - 1
        add("equity_change", change, f"equity {'+' if change >= 0 else ''}{pct(change)} since FY{years[0]['financialYear']}")
    else:
        add("equity_change", None, "equity change n/a")

    # Altman Z'' (1995). Retained earnings aren't in the record, so they're taken as equity minus share capital.
    ta = s["totalAssets"]
    retained = s["totalEquity"] - company["profile"]["shareCapital"]
    z = (
        6.56 * (s["currentAssets"] - s["currentLiabilities"]) / ta
        + 3.26 * retained / ta
        + 6.72 * s["operatingProfit"] / ta
        + 1.05 * s["totalEquity"] / s["totalLiabilities"]
    )
    zone = "safe" if z > 2.6 else "grey" if z >= 1.1 else "distress"
    add("altman_z", z, f"Altman Z'' {z:.2f} ({zone} zone)")
    return m


def audit_rating(facts: Facts, has_financials: bool) -> Metric:
    codes = {f.code for f in facts.flags}
    if not has_financials:
        return Metric("audit", None, 1, "no financial statements filed")
    if "audit_disclaimer" in codes:
        return Metric("audit", None, 1, "disclaimer of opinion")
    if "going_concern" in codes:
        return Metric("audit", None, 3, "going-concern uncertainty")
    if "audit_other" in codes:
        return Metric("audit", None, 4, "modified opinion")
    if "missing_year" in codes:
        return Metric("audit", None, 7, "clean opinions, one year missing")
    return Metric("audit", None, 10, "clean opinions every year")


def litigation_rating(company: dict, facts: Facts) -> Metric:
    codes = {f.code for f in facts.flags}
    against = [k for k in company["litigation"]["cases"] if k["role"] == "defendant"]
    if "winding_up_pending" in codes:
        return Metric("litigation", None, 1, "winding-up petition pending")
    rating = 10
    if against:
        rating = 8  # sued before, but nothing open
    if "pending_suits" in codes:
        rating = 5
    for code, penalty in (("judgments_against", 1), ("winding_up_history", 2), ("claim_exceeds_revenue", 2)):
        if code in codes:
            rating -= penalty
    shown = f"{len(against)} case(s) against it" if against else "no cases against it"
    return Metric("litigation", None, max(rating, 1), shown)


def board_metrics(company: dict, facts: Facts) -> dict[str, Metric]:
    """Five ratings of the board, the people who make the company's decisions."""
    from src.flags import RECORD_DATE, days_before_record

    rel = company["relationships"]
    directors = rel["directors"]
    years_on_board = [days_before_record(d["appointedOn"]) / 365 for d in directors]
    m: dict[str, Metric] = {}

    # Experience: how long, on average, the directors have run the company.
    avg = sum(years_on_board) / len(years_on_board)
    exp = next((r for bound, r in [(10, 10), (5, 8), (3, 6), (1, 4)] if avg >= bound), 2)
    m["board_experience"] = Metric("board_experience", avg, exp, f"directors' average time on the board {avg:.1f} years")

    # Stability: share of the board appointed in the 12 months before the record date.
    new = sum(1 for y in years_on_board if y <= 1)
    share = new / len(directors)
    stab = next((r for bound, r in [(0, 10), (0.2, 8), (0.4, 5), (0.6, 3)] if share <= bound), 1)
    if any(f.code == "recent_rename" for f in facts.flags):
        stab = max(stab - 1, 1)
    m["board_stability"] = Metric("board_stability", share, stab,
                                  f"{new} of {len(directors)} directors appointed in the last 12 months")  # fmt: skip

    # Control: did a 25%+ owner join the board in the last year?
    changed = any(f.code == "control_change" for f in facts.flags)
    m["board_control"] = Metric("board_control", None, 2 if changed else 10,
                                "a major owner joined the board in the last year" if changed else "no recent change of control")  # fmt: skip

    # Independent oversight: is anyone on the board there to check the owners?
    has_independent = any("independent" in d["designation"].lower() for d in directors)
    if has_independent:
        ovs, text = 10, "has an independent director"
    else:
        ovs, text = (5, "no independent director") if len(directors) >= 3 else (4, f"{len(directors)} directors, none independent")
    m["board_oversight"] = Metric("board_oversight", None, ovs, text)

    # Key-person dependence: how much rides on one owner.
    top = max(rel["shareholders"], key=lambda s: s["percentage"])
    if top["type"] == "company":
        kp, text = 8, f"{top['percentage']:g}% owned by {top['name']} (decisions sit with the parent)"
    else:
        kp = 4 if top["percentage"] >= 75 else 7 if top["percentage"] >= 50 else 10
        text = f"largest owner {top['name']} holds {top['percentage']:g}%"
    m["key_person"] = Metric("key_person", top["percentage"] / 100, kp, text)
    return m


def scorecard(company: dict, facts: Facts) -> Scorecard:
    metrics = financial_metrics(company)
    metrics["audit"] = audit_rating(facts, bool(company["financials"]["years"]))
    metrics["litigation"] = litigation_rating(company, facts)
    metrics.update(board_metrics(company, facts))

    pillars = [Pillar(name, weight, [metrics[k] for k in keys if k in metrics]) for name, (weight, keys) in PILLARS.items()]
    scored = [p for p in pillars if p.points is not None]
    assessed = sum(p.weight for p in scored)
    total = 100 * sum(p.points for p in scored) / assessed if assessed >= 50 else None

    knockouts = [reason for code, reason in KNOCKOUTS.items() if any(f.code == code for f in facts.flags)]
    board = next(p for p in pillars if p.name == "Board and ownership")
    if board.rating is not None and board.rating < BOARD_MIN:
        # Rule set by the project owner: the board makes the decisions, so a weak board means an unstable future.
        knockouts.append(f"its board rates only {board.rating:.1f}/10, too weak to rely on the company's future decisions")
    if not company["financials"]["years"]:
        # Rule set by the project owner: without accounts there's nothing to evaluate strengths or weaknesses
        # against, and the audit rating is 1/10, so the company doesn't meet the minimum requirement to be a client.
        knockouts.append(
            "there are no financial statements to evaluate its strengths and weaknesses, and nothing has been audited, "
            "so it doesn't meet the minimum requirement to be taken on as a client"
        )
    risk = "High" if knockouts or total is None else next(level for low, level in RISK_LEVELS if total >= low)

    info = list(NOT_ASSESSABLE)
    years = company["financials"]["years"]
    if years and years[-1]["statements"]["inventory"] > 0:
        inv = years[-1]["statements"]["inventory"]
        info.append(f"estimated inventory carrying cost about {rm(inv * CARRYING_COST_RATE)} a year "
                    f"(inventory {rm(inv)} x an assumed {CARRYING_COST_RATE:.0%} holding cost)")  # fmt: skip
    return Scorecard(pillars, total, assessed, risk, knockouts, info)
