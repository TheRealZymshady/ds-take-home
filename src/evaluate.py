"""Score every summaries/<version>.jsonl against the record, without calling a model.

    uv run python -m src.evaluate                  # all versions
    uv run python -m src.evaluate v1 v2 --details  # plus every miss and unsupported number

Three checks:
1. Red-flag recall: of the critical and high flags worked out in src/flags.py, how many does the summary mention?
   Detection is by phrase patterns (below), so it can be wrong both ways. It was spot-checked by hand; see
   CASE_STUDY.md for how often it agreed with me.
2. Number support: every RM amount, percentage and ratio in the summary must match a value in the record
   (or one of the figures computed from it) to the precision it's written at, rounded or truncated.
   "RM2.5M" matches 2,523,118 and 2,568,000; "RM2.6M" matches the second but not the first. An unsupported number is a likely hallucination or a calculation the model made up.
3. Format: word count, attention level present and correct, and "$" used instead of RM.
"""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from src.data_checks import load
from src.flags import Facts, company_flags
from src.llm import ROOT
from src.prompts import attention_level
from src.industry import industry_standings
from src.score import scorecard

STANDINGS = industry_standings(load())

SUMMARIES = ROOT / "summaries"

WU = r"winding[\s-]?up"
FLAG_PATTERNS = {
    "status": [rf"(status|currently|is|now)\W+(is\W+)?(in\W+)?['\"]?{WU}", r"being wound up", rf"(in|under)\s+(the\s+process\s+of\s+)?{WU}", r"liquidation"],
    "winding_up_pending": [rf"{WU} petition[^.]*pending", rf"pending[^.]*{WU} petition"],
    "winding_up_history": [rf"(earlier|previous|past|historical|prior|history|two|three|2|3|multiple|other)[^.]{{0,60}}{WU} petition", rf"{WU} petitions?[^.]{{0,80}}(withdrawn|settled|judgment)"],
    "pending_suits": [r"(pending|active|open|ongoing)[^.]{0,80}(tenancy|contract|debt|employment|construction|case|claim|suit|lawsuit)", r"(cases?|claims?|suits?)[^.]{0,40}pending"],
    "judgments_against": [r"judgments?"],
    "claim_exceeds_revenue": [],  # checked by amount below
    "audit_disclaimer": [r"disclaimer"],
    "going_concern": [r"going concern"],
    "audit_other": [r"audit"],
    "no_financials": [r"no financial (statements|accounts|records|data|information)", r"no accounts", r"financial (statements|accounts|data) (are |were )?(not available|unavailable|missing|absent)"],
    "negative_equity": [r"negative equity", r"liabilities exceed (its |total )?assets", r"insolven"],
    "equity_erosion": [r"equity[^.]{0,40}(fell|fall|declin|dropp|decreas|erod|shr[au]nk|fallen|collapsed|down|halv|plummet|plung|wiped)", r"(erosion|decline|drop|fall) (of|in) equity", r"equity[^.]{0,30}from RM[^.]{0,30}to RM"],
    "repeated_losses": [r"loss(es)?[^.]{0,50}(consecutive|running|three|two|\d years|each year|every year|all years)", r"(consecutive|running|persistent|successive|continued|continuing|widening|ongoing|recurring)[^.]{0,20}loss"],
    "low_liquidity": [r"current ratio", r"short-term (liabilities|obligations|debts)[^.]{0,20}exceed"],
    "debt_service": [r"debt service", r"cover[^.]{0,20}debt (payments|obligations|repayments|service)", r"debt (payments|obligations|repayments)[^.]{0,30}(not|isn't|cannot|can't|unable)"],
    "cash_runway": [r"\d+ months", r"runway", r"burn"],
    "control_change": [r"(appoint\w*|joined)[^.]{0,80}(20\d\d|board|last year|recent)", r"new (director|shareholder|owner|majority)", r"(change|shift)[^.]{0,30}(control|ownership|board)", r"ownership change", r"control[^.]{0,30}(shift|change)"],
}
SEVERITIES_SCORED = ("critical", "high")

NUMBER = re.compile(
    r"(?P<neg>-)?(?P<rm>RM\s?)?(?P<num>\d[\d,]*(?:\.\d+)?)\s?(?P<unit>%|x\b|M\b|k\b|million\b|mil\b|bil\b|billion\b)?",
    re.IGNORECASE,
)


def mentions(flag_code: str, flag_text: str, summary: str) -> bool:
    text = summary.lower()
    if flag_code == "claim_exceeds_revenue":
        amount = re.search(r"RM(\d+\.\d+)M", flag_text)
        return bool(amount and amount.group(1)[:3] in summary)
    return any(re.search(p, text) for p in FLAG_PATTERNS.get(flag_code, []))


def allowed_values(company: dict, facts: Facts) -> list[float]:
    values: list[float] = []

    def walk(x: object) -> None:
        if isinstance(x, bool):
            return
        if isinstance(x, int | float):
            values.append(float(x))
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(company)
    for y in facts.figures:
        walk({k: v for k, v in y.items() if k not in ("year", "year_end", "audit")})
    # Figures worked out in code and given to the model: red flags, the scorecard, the industry comparison.
    computed = [f.text for f in facts.flags] + [scorecard(company, facts).table()]
    if STANDINGS is not None:
        computed.append(STANDINGS[company["registrationNumber"]].text())
    for text in computed:
        for m in NUMBER.finditer(text):
            values.append(to_value(m)[0])
    # ratios as percentages, e.g. grossProfitMargin 0.3007 -> 30.07%
    values += [v * 100 for v in values if -10 < v < 10]
    values.append(1.0)  # "RM2.50 for every RM1": the unit the plain-English explanations compare against
    return [abs(v) for v in values]


def to_value(m: re.Match) -> tuple[float, float]:
    """Return (value, tolerance) for a matched number, the tolerance being half its last written digit."""
    raw = m.group("num").replace(",", "")
    decimals = len(raw.split(".")[1]) if "." in raw else 0
    scale = {"m": 1e6, "million": 1e6, "mil": 1e6, "k": 1e3, "bil": 1e9, "billion": 1e9}.get((m.group("unit") or "").lower(), 1)
    value = float(raw) * scale
    tolerance = 0.5 * 10**-decimals * scale
    if decimals == 0 and scale == 1 and raw.endswith("000"):  # "RM473,000" is rounded to the thousand
        tolerance = 500
    return value, max(tolerance, 1e-9)


def unsupported_numbers(summary: str, allowed: list[float]) -> list[str]:
    bad = []
    for m in NUMBER.finditer(summary):
        unit = (m.group("unit") or "").lower()
        raw = m.group("num").replace(",", "")
        is_money = bool(m.group("rm")) or unit in ("m", "k", "million", "mil", "bil", "billion")
        is_ratio = unit in ("%", "x") or ("." in raw and not is_money)
        if not (is_money or is_ratio):
            continue  # plain counts and years ("3 years", "2025")
        if re.fullmatch(r"(19|20)\d\d", raw):
            continue
        value, tol = to_value(m)
        # Accept rounding (1.0853 -> 1.09) and truncation (1.0853 -> 1.08); both are honest ways to write it.
        if not any(abs(value - v) <= tol + 1e-9 or 0 <= v - value < 2 * tol for v in allowed):
            bad.append(m.group(0).strip())
    return bad


def score(version: str, details: bool = False) -> dict:
    path = SUMMARIES / f"{version}.jsonl"
    summaries = {json.loads(line)["registrationNumber"]: json.loads(line)["summary"] for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}
    totals = defaultdict(float)
    misses: list[str] = []
    unsupported: list[str] = []

    for company in load():
        reg = company["registrationNumber"]
        if reg not in summaries:
            continue
        # Only judge what the model wrote: v3's scorecard table is added by code afterwards.
        summary = summaries[reg].split("\n\n**Scorecard**")[0]
        facts = company_flags(company)
        totals["companies"] += 1
        totals["words"] += len(summary.split())
        totals["dollar_sign"] += "$" in summary

        for f in facts.flags:
            if f.severity not in SEVERITIES_SCORED:
                continue
            hit = mentions(f.code, f.text, summary)
            totals[f"{f.severity}_flags"] += 1
            totals[f"{f.severity}_found"] += hit
            if not hit:
                misses.append(f"{reg} missed [{f.severity}] {f.text}")

        # v0-v2 state an attention level; v3 states a risk level from the scorecard. Either must match the code's.
        if version[:2] in ("v3", "v4", "v5", "v6", "v7"):
            level = re.search(r"Risk(?: rating)?: (High|Medium|Low)", summary)
            expected = scorecard(company, facts).risk
        else:
            level = re.search(r"\b(High|Medium|Low) attention", summary)
            expected = attention_level(facts)
        totals["attention_present"] += bool(level)
        totals["attention_correct"] += bool(level and level.group(1) == expected)

        bad = unsupported_numbers(summary, allowed_values(company, facts))
        totals["numbers_unsupported"] += len(bad)
        totals["numbers_total"] += sum(1 for m in NUMBER.finditer(summary) if m.group("rm") or m.group("unit") or "." in m.group("num"))
        unsupported += [f"{reg}: {b}" for b in bad]

    n = totals["companies"] or 1
    result = {
        "version": version,
        "companies": int(totals["companies"]),
        "critical_recall": totals["critical_found"] / (totals["critical_flags"] or 1),
        "high_recall": totals["high_found"] / (totals["high_flags"] or 1),
        "unsupported_numbers": int(totals["numbers_unsupported"]),
        "unsupported_rate": totals["numbers_unsupported"] / (totals["numbers_total"] or 1),
        "avg_words": totals["words"] / n,
        "attention_correct": totals["attention_correct"] / n,
        "dollar_sign": int(totals["dollar_sign"]),
    }
    if details:
        print(f"\n--- {version}: missed flags ({len(misses)})")
        print("\n".join(misses) or "none")
        print(f"\n--- {version}: unsupported numbers ({len(unsupported)})")
        print("\n".join(unsupported) or "none")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("versions", nargs="*")
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    versions = args.versions or sorted(p.stem for p in SUMMARIES.glob("*.jsonl"))
    rows = [score(v, args.details) for v in versions]

    print(f"\n{'version':<10}{'n':>4}{'critical':>10}{'high':>8}{'unsupp. nums':>14}{'words':>8}{'attention':>11}{'$':>4}")
    for r in rows:
        print(
            f"{r['version']:<10}{r['companies']:>4}{r['critical_recall']:>10.0%}{r['high_recall']:>8.0%}"
            f"{r['unsupported_numbers']:>7} ({r['unsupported_rate']:.0%}){r['avg_words']:>8.0f}{r['attention_correct']:>11.0%}{r['dollar_sign']:>4}"
        )
    out = ROOT / "eval" / "scores.json"
    out.write_text(json.dumps(rows, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
