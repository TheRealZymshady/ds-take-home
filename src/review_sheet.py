"""Make eval/human_review.md: 10 summaries for a person to review against the record, with the same
questions the Groq judge answers, so the two can be compared (src/compare_review.py).

    uv run python -m src.review_sheet v2
"""

import argparse
import json

from src.llm import ROOT

# Picked to cover each kind of red flag, plus clean companies as a control. See CASE_STUDY.md.
REVIEW_SET = [
    "SYN-001389",  # star growth, pending winding-up petition
    "SYN-000545",  # winding up, healthy-looking recent accounts
    "SYN-000217",  # auditor disclaimer
    "SYN-000451",  # negative equity, renamed
    "SYN-000067",  # widening losses, under a year of cash
    "SYN-001455",  # profitable but can't cover debt payments
    "SYN-000302",  # no accounts at all
    "SYN-000397",  # settled a claim bigger than its revenue, missing FY2023
    "SYN-000640",  # mostly sues others (plaintiff)
    "SYN-001102",  # clean company, the control
]

QUESTIONS = """Answer for each one (short is fine, e.g. `Y / none / Y / 4 / pass`):

1. **Correct?** Is everything it says supported by the record? (Y, or list what's wrong)
2. **Missing?** Does it leave out anything the vetting team must know? (none, or what)
3. **Attention level right?** (Y, or the level you'd give)
4. **Clarity 1–5:** 5 = you get the point in 10 seconds.
5. **Verdict:** pass or fail (fail if anything is wrong or something serious is missing)."""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", default="v2", nargs="?")
    args = parser.parse_args()
    path = ROOT / "summaries" / f"{args.version}.jsonl"
    summaries = {json.loads(line)["registrationNumber"]: json.loads(line)["summary"] for line in path.read_text(encoding="utf-8").splitlines()}

    lines = [
        f"# Human review of {args.version} summaries",
        "",
        "Read each summary, then check it against the full record in `eval/records_for_gold.md` (or in the viewer).",
        "Don't look at the Groq reviewer's results first.",
        "",
        QUESTIONS,
    ]
    for reg in REVIEW_SET:
        lines += ["", "---", "", f"## {reg}", "", summaries.get(reg, "_(no summary yet)_"), "", "**Your review:** "]
    out = ROOT / "eval" / "human_review.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
