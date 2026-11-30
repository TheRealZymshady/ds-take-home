"""Integrity checks on data/companies.jsonl.

Run with:  uv run python -m src.data_checks

Nothing here changes the data. The records turned out to be internally consistent, so the job is to
confirm that (and know which ratio definitions they use) before trusting them in a prompt, and to list
the things that are odd but legitimate so the summaries don't misread them.
"""

import json
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "companies.jsonl"
RECORD_DATE = "2025-12-31"
TOLERANCE_RM = 2  # statements are rounded to whole ringgit
TOLERANCE_RATIO = 0.001

# Places that show up in natureOfBusiness, mapped to the state they're in.
PLACES = {
    "Kuching": "Sarawak",
    "Kota Kinabalu": "Sabah",
    "Penang": "Pulau Pinang",
    "Johor Bahru": "Johor",
    "Kuantan": "Pahang",
    "Seremban": "Negeri Sembilan",
    "Melaka": "Melaka",
}

# Malay words that only show up in Malay descriptions in this file.
MALAY_HINTS = {"dan", "untuk", "di", "kedai", "perkhidmatan", "pengeluaran", "kerja", "perunding", "hotel butik"}


def load(path: Path = DATA) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def close(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol


def check_duplicates(companies: list[dict]) -> list[str]:
    problems = []
    for field, values in {
        "registrationNumber": [c["registrationNumber"] for c in companies],
        "companyName": [c["profile"]["companyName"].strip().lower() for c in companies],
        "caseNumber": [case["caseNumber"] for c in companies for case in c["litigation"]["cases"]],
    }.items():
        dupes = [v for v, n in Counter(values).items() if n > 1]
        if dupes:
            problems.append(f"duplicate {field}: {dupes}")

    for c in companies:
        reg = c["registrationNumber"]
        rel = c["relationships"]
        for label, names in [
            ("director", [d["name"] for d in rel["directors"]]),
            ("shareholder", [s["name"] for s in rel["shareholders"]]),
            ("financial year", [y["financialYear"] for y in c["financials"]["years"]]),
        ]:
            if len(names) != len(set(names)):
                problems.append(f"{reg}: duplicate {label}")
    return problems


def check_statements(reg: str, year: dict) -> list[str]:
    """Accounting identities. If these fail the numbers can't be trusted at all."""
    s = year["statements"]
    fy = year["financialYear"]
    identities = [
        ("gross profit", s["revenue"] - s["costOfSales"], s["grossProfit"]),
        ("operating profit", s["grossProfit"] - s["operatingExpenses"], s["operatingProfit"]),
        ("profit before tax", s["operatingProfit"] - s["interestExpense"], s["profitBeforeTax"]),
        ("profit after tax", s["profitBeforeTax"] - s["taxExpense"], s["profitAfterTax"]),
        ("total assets", s["currentAssets"] + s["nonCurrentAssets"], s["totalAssets"]),
        ("balance sheet", s["totalLiabilities"] + s["totalEquity"], s["totalAssets"]),
    ]
    problems = [
        f"{reg} FY{fy}: {name} doesn't add up ({got} vs {expected})"
        for name, got, expected in identities
        if not close(got, expected, TOLERANCE_RM)
    ]
    if s["currentLiabilities"] > s["totalLiabilities"]:
        problems.append(f"{reg} FY{fy}: current liabilities exceed total liabilities")
    if s["cash"] + s["tradeReceivables"] + s["inventory"] > s["currentAssets"] + TOLERANCE_RM:
        problems.append(f"{reg} FY{fy}: cash + receivables + inventory exceed current assets")
    if not year["financialYearEnd"].startswith(str(fy)):
        problems.append(f"{reg} FY{fy}: year end {year['financialYearEnd']} is in a different year")
    return problems


def check_ratios(reg: str, year: dict) -> list[str]:
    """Recompute the ratios we're likely to quote and make sure they mean what we think they mean."""
    s = year["statements"]
    r = year["ratiosAndMetrics"]
    fy = year["financialYear"]
    problems = []

    def compare(name: str, given: float | None, expected: float | None, tol: float = TOLERANCE_RATIO) -> None:
        if given is None or expected is None:
            if given is not expected:
                problems.append(f"{reg} FY{fy}: {name} is {given}, expected {expected}")
        elif not close(given, expected, tol):
            problems.append(f"{reg} FY{fy}: {name} is {given}, recomputed {expected:.4f}")

    rev = s["revenue"]
    if rev:
        compare("gross margin", r["profitability"]["grossProfitMargin"], s["grossProfit"] / rev)
        compare("net margin", r["profitability"]["netProfitMargin"], s["profitAfterTax"] / rev)
    compare("EBITDA", r["profitability"]["ebitda"], s["operatingProfit"] + s["depreciation"], TOLERANCE_RM)
    compare(
        "free cash flow",
        r["liquidityAndCashFlow"]["freeCashFlow"],
        s["operatingCashFlow"] - s["capitalExpenditure"],
        TOLERANCE_RM,
    )
    if s["currentLiabilities"]:
        compare(
            "quick ratio",
            r["liquidityAndCashFlow"]["quickRatio"],
            (s["currentAssets"] - s["inventory"]) / s["currentLiabilities"],
        )
    # leverageRatio is total liabilities / equity (checked against the alternatives, this is the one that matches)
    if s["totalEquity"]:
        compare("leverage (TL/equity)", r["capitalStructure"]["leverageRatio"], s["totalLiabilities"] / s["totalEquity"])
    if s["interestExpense"] and r["capitalStructure"]["interestCoverageRatio"] is not None:
        compare(
            "interest cover",
            r["capitalStructure"]["interestCoverageRatio"],
            s["operatingProfit"] / s["interestExpense"],
        )

    # Nulls should only appear where the ratio genuinely can't be computed.
    inventory_null = r["operationalEfficiency"]["inventoryTurnover"] is None
    if inventory_null != (s["inventory"] == 0):
        problems.append(f"{reg} FY{fy}: inventory turnover null={inventory_null} but inventory={s['inventory']}")
    tax_null = r["profitability"]["taxEfficiencyRatio"] is None
    if tax_null != (s["profitBeforeTax"] <= 0):
        problems.append(f"{reg} FY{fy}: tax efficiency null={tax_null} but PBT={s['profitBeforeTax']}")
    return problems


def check_dates_and_people(c: dict) -> list[str]:
    reg = c["registrationNumber"]
    p = c["profile"]
    rel = c["relationships"]
    incorporated = p["incorporationDate"]
    problems = []

    for d in rel["directors"]:
        if not incorporated <= d["appointedOn"] <= RECORD_DATE:
            problems.append(f"{reg}: {d['name']} appointed {d['appointedOn']}, outside {incorporated}..{RECORD_DATE}")
    for case in c["litigation"]["cases"]:
        if case["filedOn"] > RECORD_DATE:
            problems.append(f"{reg}: case {case['caseNumber']} filed after the record date")
        if case["claimAmount"] <= 0:
            problems.append(f"{reg}: case {case['caseNumber']} has claim amount {case['claimAmount']}")
    for year in c["financials"]["years"]:
        if year["financialYearEnd"] < incorporated:
            problems.append(f"{reg}: FY{year['financialYear']} ends before incorporation")
    for former in p["formerNames"]:
        if not incorporated <= former["changedOn"] <= RECORD_DATE or former["name"] == p["companyName"]:
            problems.append(f"{reg}: odd former name {former}")

    total_pct = sum(s["percentage"] for s in rel["shareholders"])
    if not close(total_pct, 100, 0.05):
        problems.append(f"{reg}: shareholdings add up to {total_pct}%")
    directors = {d["name"] for d in rel["directors"]}
    for s in rel["shareholders"]:
        if s["type"] == "individual" and s["name"] not in directors:
            problems.append(f"{reg}: individual shareholder {s['name']} isn't a director")
        if s["type"] == "company" and not s.get("registrationNumber"):
            problems.append(f"{reg}: corporate shareholder {s['name']} has no registration number")
    for key in ("companyName", "natureOfBusiness", "industry", "state"):
        if not p[key] or p[key] != p[key].strip():
            problems.append(f"{reg}: {key} is empty or has stray whitespace")
    return problems


def find_quirks(c: dict) -> list[str]:
    """Not errors, but things a summary could get wrong if nobody points them out."""
    reg = c["registrationNumber"]
    p = c["profile"]
    years = [y["financialYear"] for y in c["financials"]["years"]]
    quirks = []

    if not years:
        quirks.append(f"{reg}: no financial statements at all")
    elif years != list(range(years[0], years[-1] + 1)):
        quirks.append(f"{reg}: financial years {years} skip a year")

    for place, state in PLACES.items():
        if place in p["natureOfBusiness"] and state != p["state"]:
            quirks.append(f"{reg}: operates in {place} ({state}) but registered in {p['state']}")

    words = set(p["natureOfBusiness"].lower().split())
    if words & MALAY_HINTS or "hotel butik" in p["natureOfBusiness"].lower():
        quirks.append(f"{reg}: business description is in Malay: {p['natureOfBusiness']!r}")
    return quirks


def run() -> tuple[list[str], list[str]]:
    companies = load()
    problems = check_duplicates(companies)
    quirks = []
    for c in companies:
        reg = c["registrationNumber"]
        for year in c["financials"]["years"]:
            problems += check_statements(reg, year)
            problems += check_ratios(reg, year)
        problems += check_dates_and_people(c)
        quirks += find_quirks(c)
    return problems, quirks


def main() -> None:
    problems, quirks = run()
    print(f"{len(load())} companies checked")
    print(f"\nIntegrity problems: {len(problems)}")
    for line in problems:
        print("  -", line)
    print(f"\nQuirks to handle in the summaries: {len(quirks)}")
    for line in quirks:
        print("  -", line)


if __name__ == "__main__":
    main()
