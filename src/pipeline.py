"""Run the whole system in one go.

    uv run python -m src.pipeline                 # checks, scorecards, decisions, v6 summaries, evaluation
    uv run python -m src.pipeline --no-llm        # everything except calling a model (uses saved summaries)
    uv run python -m src.pipeline --version v4    # a different prompt version
    uv run python -m src.pipeline --judge         # also have the second model review 10 summaries

Steps:
1. Data checks: stop if any record doesn't add up.
2. Assessment: red flags, risk scorecard, industry standing and decision for every company, written to
   eval/assessment.json. The viewer reads this file to show the scorecard next to each summary.
3. Summaries: write summaries/<version>.jsonl with the model (saved responses are reused, so a rerun is cheap).
4. Evaluation: score every summary version and write eval/scores.json, also shown in the viewer.
5. Optional: the second-model review.

Keys come from GEMINI_API_KEY (writer) and GROQ_API_KEY (reviewer). Without them, use --no-llm.
"""

import argparse
import json
import os
import subprocess
import sys

from src.data_checks import load
from src.data_checks import run as run_checks
from src.decision import decide
from src.flags import company_flags
from src.industry import industry_standings
from src.llm import ROOT
from src.score import scorecard

REVIEW_SET = ["SYN-001389", "SYN-000545", "SYN-000217", "SYN-000451", "SYN-000067",
              "SYN-001455", "SYN-000302", "SYN-000397", "SYN-000640", "SYN-001102"]  # fmt: skip


def step(title: str) -> None:
    print(f"\n== {title}")


def build_assessment() -> dict:
    companies = load()
    standings = industry_standings(companies)
    out = {}
    for c in companies:
        reg = c["registrationNumber"]
        facts = company_flags(c)
        card = scorecard(c, facts)
        standing = standings[reg]
        decision = decide(c, facts, card, standing)
        out[reg] = {
            "risk": card.risk,
            "score": round(card.total, 1) if card.total is not None else None,
            "assessed_points": card.assessed_weight,
            "knockouts": card.knockouts,
            "decision": decision.label,
            "decision_reason": decision.reason,
            "outlook": decision.outlook,
            "pillars": [
                {
                    "area": p.name,
                    "weight": p.weight,
                    "rating": round(p.rating, 1) if p.rating is not None else None,
                    "metrics": [{"metric": m.shown, "rating": m.rating} for m in p.metrics if m.rating is not None],
                }
                for p in card.pillars
            ],
            "not_assessable": card.info,
            "flags": [{"severity": f.severity, "flag": f.text} for f in facts.flags],
            "notes": facts.notes,
            "industry": {
                "industry": standing.industry,
                "rank": standing.rank,
                "peers": standing.peers,
                "leader": standing.leader,
                "vs_median": [{"metric": label, "side": side, "value": v, "median": m} for label, side, v, m in standing.vs_median],
                "business_model": standing.profile,
            },
        }
    return out


def run_module(*args: str) -> int:
    return subprocess.call([sys.executable, "-m", *args], cwd=ROOT)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", default="v6", help="prompt version to run (default v6)")
    parser.add_argument("--no-llm", action="store_true", help="don't call any model; use saved summaries")
    parser.add_argument("--judge", action="store_true", help="also run the second-model review on 10 companies")
    args = parser.parse_args()

    step("1. Data checks")
    problems, quirks = run_checks()
    print(f"{len(problems)} integrity problems, {len(quirks)} quirks handled in the summaries")
    if problems:
        print("\n".join(problems))
        sys.exit("Stopping: fix the data problems above first.")

    step("2. Assessment (flags, scorecard, industry, decision)")
    assessment = build_assessment()
    path = ROOT / "eval" / "assessment.json"
    path.write_text(json.dumps(assessment, indent=1, ensure_ascii=False), encoding="utf-8")
    counts: dict[str, int] = {}
    for a in assessment.values():
        counts[a["decision"]] = counts.get(a["decision"], 0) + 1
    print(f"wrote {path.relative_to(ROOT)}: " + ", ".join(f"{n} {d}" for d, n in sorted(counts.items(), key=lambda x: -x[1])))

    step(f"3. Summaries ({args.version})")
    if args.no_llm:
        print("skipped (--no-llm): the viewer shows the summaries already saved")
    elif not os.environ.get("GEMINI_API_KEY"):
        print("skipped: set GEMINI_API_KEY to write summaries (or pass --no-llm to silence this)")
    elif run_module("src.summarise", args.version) != 0:
        sys.exit("Summaries failed; see above.")

    step("4. Evaluation")
    run_module("src.evaluate")

    if args.judge:
        step("5. Second-model review")
        if os.environ.get("GROQ_API_KEY"):
            run_module("src.judge", args.version, "--only", *REVIEW_SET)
        else:
            print("skipped: set GROQ_API_KEY to run the review")

    print("\nDone. Run `just up` and open http://localhost:8000 to see the summaries and scorecards.")


if __name__ == "__main__":
    main()
