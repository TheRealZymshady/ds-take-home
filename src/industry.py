"""Judge each company against its own industry, not only against fixed thresholds.

Why: a hotel, a consultancy and a factory have very different "normal" margins, assets and payment cycles.
A company with modest revenue can still be the strongest in its industry, and the vetting team should know that
when picking a main supplier or partner.

Two parts:
1. Industry standing: where the company ranks among its industry peers (by scorecard total, and metric by metric
   against the industry median). The top-scoring company in an industry of 3 or more is marked "industry leader".
2. Business model profile, read from the accounts: stock-holding or service, asset-heavy or light, how fast its
   customers pay (a hint at who they are), size against peers, and how often it chases customers in court.

Limits, stated wherever this is shown: peer groups here are 2-7 companies, so ranks are indicative; and there's no
customer data in the record, so "customers" is inferred from payment days and debt-recovery cases only.
"""

from dataclasses import dataclass, field
from statistics import median

from src.flags import company_flags
from src.score import scorecard

# metric -> (label, higher is better?, how to read a value out of the latest year)
METRICS = {
    "revenue": ("revenue", True, lambda y: y["statements"]["revenue"]),
    "ebitda_margin": ("EBITDA margin", True, lambda y: y["ratiosAndMetrics"]["profitability"]["ebitdaMargin"]),
    "net_margin": ("net margin", True, lambda y: y["ratiosAndMetrics"]["profitability"]["netProfitMargin"]),
    "roe": ("return on equity", True, lambda y: y["statements"]["profitAfterTax"] / y["statements"]["totalEquity"] if y["statements"]["totalEquity"] > 0 else None),
    "ocf_margin": ("operating cash flow margin", True, lambda y: y["ratiosAndMetrics"]["liquidityAndCashFlow"]["operatingCashFlowMargin"]),
    "current_ratio": ("current ratio", True, lambda y: y["statements"]["currentAssets"] / y["statements"]["currentLiabilities"]),
    "debt_to_equity": ("debt-to-equity", False, lambda y: y["statements"]["borrowings"] / y["statements"]["totalEquity"] if y["statements"]["totalEquity"] > 0 else None),
    "asset_turnover": ("asset turnover", True, lambda y: y["ratiosAndMetrics"]["operationalEfficiency"]["assetTurnoverRatio"]),
    "receivable_days": ("days customers take to pay", False, lambda y: y["ratiosAndMetrics"]["operationalEfficiency"]["daysSalesOutstanding"]),
}
MIN_PEERS_FOR_LEADER = 3


@dataclass
class Standing:
    industry: str
    peers: int  # companies in the industry with a score, this one included
    rank: int | None  # 1 = best score in the industry
    leader: bool
    vs_median: list[tuple[str, str, str, str]] = field(default_factory=list)  # (label, better/worse, value, median)
    profile: list[str] = field(default_factory=list)

    def text(self) -> str:
        lines = []
        if self.rank is None:
            lines.append(f"Industry: {self.industry}. Not ranked: no financial statements to compare.")
        else:
            lead = " It is the industry leader in this sample." if self.leader else ""
            lines.append(f"Industry: {self.industry}. Ranks {self.rank} of {self.peers} scored companies in its industry.{lead}")
        if self.vs_median:
            better = [f"{label} ({v} vs median {m})" for label, side, v, m in self.vs_median if side == "better"]
            worse = [f"{label} ({v} vs median {m})" for label, side, v, m in self.vs_median if side == "worse"]
            if better:
                lines.append("Better than its industry median on: " + "; ".join(better) + ".")
            if worse:
                lines.append("Worse than its industry median on: " + "; ".join(worse) + ".")
        if self.profile:
            lines.append("Business model, from the accounts: " + " ".join(self.profile))
        lines.append(f"(Peer group of {self.peers} in this sample, so ranks are indicative. The record has no customer data.)")
        return "\n".join(lines)


def fmt(key: str, v: float) -> str:
    if key == "revenue":
        return f"RM{v / 1e6:.2f}M"
    if key.endswith("_margin") or key == "roe":
        return f"{v:.1%}"
    if key == "receivable_days":
        return f"{v:.0f} days"
    return f"{v:.2f}"


def business_profile(company: dict, peer_revenue_median: float | None) -> list[str]:
    years = company["financials"]["years"]
    if not years:
        return ["Can't be read: no financial statements."]
    y = years[-1]
    s = y["statements"]
    r = y["ratiosAndMetrics"]
    out = []
    if s["inventory"] > 0:
        out.append(f"Holds stock (about {r['operationalEfficiency']['daysInventoryOutstanding']:.0f} days' worth).")
    else:
        out.append("Holds no stock: a pure service business.")
    fixed = r["capitalStructure"]["fixedAssetComposition"]
    if fixed >= 0.6:
        out.append(f"Asset-heavy: {fixed:.0%} of its assets are long-term (property, plant, equipment).")
    elif fixed <= 0.3:
        out.append(f"Asset-light: only {fixed:.0%} of its assets are long-term.")
    dso = r["operationalEfficiency"]["daysSalesOutstanding"]
    if dso <= 30:
        out.append(f"Customers pay within about {dso:.0f} days, which points to cash or short-term customers.")
    elif dso <= 60:
        out.append(f"Customers take about {dso:.0f} days to pay, normal credit terms.")
    else:
        out.append(f"Customers take about {dso:.0f} days to pay, which suggests many buy on credit (often other businesses).")
    if peer_revenue_median:
        ratio = s["revenue"] / peer_revenue_median
        size = "larger than" if ratio >= 1.5 else "smaller than" if ratio <= 0.67 else "about the size of"
        out.append(f"At RM{s['revenue'] / 1e6:.2f}M revenue it is {size} the typical company in its industry here.")
    chasing = [k for k in company["litigation"]["cases"] if k["role"] == "plaintiff" and k["caseType"] == "Debt recovery"]
    if len(chasing) >= 2:
        out.append(f"It has taken {len(chasing)} customers to court for unpaid debts, so some customers pay badly.")
    return out


def industry_standings(companies: list[dict]) -> dict[str, Standing]:
    cards = {c["registrationNumber"]: scorecard(c, company_flags(c)) for c in companies}
    by_industry: dict[str, list[dict]] = {}
    for c in companies:
        by_industry.setdefault(c["profile"]["industry"], []).append(c)

    result = {}
    for industry, members in by_industry.items():
        scored = sorted(
            (c for c in members if cards[c["registrationNumber"]].total is not None),
            key=lambda c: cards[c["registrationNumber"]].total,
            reverse=True,
        )
        with_accounts = [c for c in members if c["financials"]["years"]]
        medians = {}
        for key, (_, _, get) in METRICS.items():
            values = [v for c in with_accounts if (v := get(c["financials"]["years"][-1])) is not None]
            medians[key] = median(values) if len(values) >= 2 else None

        for c in members:
            reg = c["registrationNumber"]
            rank = next((i for i, s in enumerate(scored, start=1) if s["registrationNumber"] == reg), None)
            st = Standing(industry, len(scored), rank, rank == 1 and len(scored) >= MIN_PEERS_FOR_LEADER)
            if c["financials"]["years"]:
                latest = c["financials"]["years"][-1]
                for key, (label, higher_better, get) in METRICS.items():
                    v, m = get(latest), medians[key]
                    if v is None or m is None or v == m:
                        continue
                    better = (v > m) == higher_better
                    st.vs_median.append((label, "better" if better else "worse", fmt(key, v), fmt(key, m)))
            st.profile = business_profile(c, medians["revenue"])
            result[reg] = st
    return result
