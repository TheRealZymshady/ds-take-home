"""Write summaries for every company with one prompt version, and save them for the viewer.

    GEMINI_API_KEY=... uv run python -m src.summarise v1

The writer is Gemini 3.1 Flash-Lite. Two detours on the way, kept for the record:
- Gemini was overloaded on the first attempt (most calls returned 503), so the runs moved to Qwen 3.8 27B on Groq;
  those trial outputs are in runs/gemini_trial/.
- Qwen on Groq's free tier allows 200k tokens a day, which v0 alone used up, so every version was rerun on Gemini
  once it recovered. The Qwen outputs are in runs/qwen_trial/.

    uv run python -m src.summarise v1 --only SYN-001389 SYN-000545   # a few companies

Raw responses go to runs/<version>/, and the viewer file to summaries/<version>.jsonl.
"""

import argparse
import json
import time

from src.data_checks import load
from src.llm import ROOT, LLMError, cached_chat
from src.prompts import POSTPROCESS, VERSIONS

DEFAULT_PROVIDER = "gemini"
DEFAULT_MODEL = "gemini-3.1-flash-lite"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", choices=sorted(VERSIONS))
    parser.add_argument("--provider", default=DEFAULT_PROVIDER)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--name", help="output name, defaults to the version (e.g. v1_groq to compare models)")
    parser.add_argument("--only", nargs="*", help="registration numbers to run")
    parser.add_argument("--pause", type=float, default=2.0, help="seconds between calls, to stay under rate limits")
    args = parser.parse_args()

    name = args.name or args.version
    build_prompt = VERSIONS[args.version]
    companies = [c for c in load() if not args.only or c["registrationNumber"] in args.only]

    out_path = ROOT / "summaries" / f"{name}.jsonl"
    existing = {}
    if out_path.exists():
        for line in out_path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            existing[row["registrationNumber"]] = row["summary"]

    failed = []
    for i, company in enumerate(companies, start=1):
        reg = company["registrationNumber"]
        try:
            record = cached_chat(name, reg, args.provider, args.model, build_prompt(company))
        except LLMError as e:
            print(f"[{i}/{len(companies)}] {reg} FAILED: {e}")
            failed.append(reg)
            continue
        existing[reg] = record["text"].strip()
        if args.version in POSTPROCESS:  # parts written by code rather than the model (e.g. v3's scorecard table)
            existing[reg] += POSTPROCESS[args.version](company)
        print(f"[{i}/{len(companies)}] {reg} ok ({record['seconds']}s)")
        if not record.get("cached"):  # only pause after a real call
            time.sleep(args.pause)

    order = [c["registrationNumber"] for c in load()]
    with out_path.open("w", encoding="utf-8") as f:
        for reg in order:
            if reg in existing:
                f.write(json.dumps({"registrationNumber": reg, "summary": existing[reg]}, ensure_ascii=False) + "\n")
    print(f"wrote {len(existing)} summaries to {out_path.relative_to(ROOT)}; failed: {failed or 'none'}")


if __name__ == "__main__":
    main()
