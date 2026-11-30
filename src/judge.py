"""A second model (on Groq, a different family from the Gemini writer) reviews each summary against the record.

    GROQ_API_KEY=... uv run python -m src.judge v2

Why a different model: a model grading its own writing tends to agree with itself.
Why it isn't trusted blindly: its verdicts on 10 summaries are compared with a human review
(eval/human_review.md); src/compare_review.py reports how often they agree.
"""

import argparse
import json
import re
import time

from src.data_checks import load
from src.llm import ROOT, LLMError, cached_chat
from src.prompts import VERSIONS

JUDGE_PROVIDER = "groq"
JUDGE_MODEL = "openai/gpt-oss-120b"

JUDGE_SYSTEM = """You review short summaries of Malaysian company records, written for a team that vets suppliers \
and project partners. You get the record and the summary. Check the summary only against the record.

Answer in JSON only, with these keys:
{
  "factual_errors": [list of statements in the summary that the record contradicts or doesn't support; [] if none],
  "missing": [list of things a vetting team must know that the summary leaves out; [] if none],
  "attention_level_ok": true/false (is the stated High/Medium/Low attention level reasonable for this record?),
  "clarity": 1-5 (5 = a busy reader gets the point in 10 seconds),
  "verdict": "pass" or "fail" (fail if there's any factual error or a serious omission)
}
Be strict but fair: rounding is fine, and leaving out minor detail is fine. Figures in the evidence that were worked
out in code (ratings, ranks, medians, Altman Z'', return on equity on average equity) count as supported."""


def parse_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("no JSON in judge response")
    return json.loads(match.group(0))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    parser.add_argument("--only", nargs="*")
    parser.add_argument("--pause", type=float, default=20, help="seconds between calls (Groq free tier: 8k tokens/min)")
    args = parser.parse_args()

    path = ROOT / "summaries" / f"{args.version}.jsonl"
    summaries = {json.loads(line)["registrationNumber"]: json.loads(line)["summary"] for line in path.read_text(encoding="utf-8").splitlines()}
    results = {}
    for company in load():
        reg = company["registrationNumber"]
        if reg not in summaries or (args.only and reg not in args.only):
            continue
        # The judge sees exactly the evidence the writer was given (record plus anything worked out in code), so
        # it can check figures like the scorecard ratings and industry ranks instead of calling them made up.
        # A first run that showed only the raw record flagged those as errors: runs/judge_v4_record_only/.
        record = VERSIONS[args.version.split("_")[0]](company)[-1]["content"]
        messages = [
            {"role": "system", "content": JUDGE_SYSTEM},
            {"role": "user", "content": f"RECORD:\n{record}\n\nSUMMARY:\n{summaries[reg]}"},
        ]
        try:
            saved = cached_chat(f"judge_{args.version}", reg, JUDGE_PROVIDER, JUDGE_MODEL, messages, temperature=0)
            results[reg] = parse_json(saved["text"])
        except (LLMError, ValueError) as e:
            print(f"{reg} FAILED: {e}")
            continue
        print(f"{reg} {results[reg].get('verdict')} ({saved['seconds']}s)")
        if not saved.get("cached"):
            time.sleep(args.pause)

    out = ROOT / "eval" / f"judge_{args.version}.json"
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    passed = sum(r.get("verdict") == "pass" for r in results.values())
    errors = sum(len(r.get("factual_errors", [])) for r in results.values())
    clarity = sum(r.get("clarity", 0) for r in results.values()) / (len(results) or 1)
    print(f"\n{args.version}: {passed}/{len(results)} pass, {errors} factual errors flagged, clarity {clarity:.1f}/5")


if __name__ == "__main__":
    main()
