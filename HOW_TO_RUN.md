# How to run it

You need what the README asks for (Docker, uv, just), plus free API keys if you want to write new summaries:
a **Gemini** key from Google AI Studio (writes the summaries) and, optionally, a **Groq** key (the second-model review).
Everything already generated is in the repo, so you can look at the results without any key.

## Just look at the results (no keys)

```bash
just setup
just assess      # data checks, scorecards and decisions, evaluation
just up          # open http://localhost:8000
```

In the viewer:
- **The company list** shows each company's risk (Low / Medium / High) and decision. Use the dropdown to see, for
  example, only the *Preferred (main supplier candidate)* companies.
- **The Risk & decision tab** shows the decision and why, what the evidence says about the future, anything that
  forced High risk, the full scorecard (each area rated out of 10, with the figures behind it), the red flags, how it
  compares with its industry, and its business model.
- **The Summary panel** shows the written summary for any prompt version (v0 to v6), with that version's quality
  scores. Pick a second version to compare them side by side.

## Run everything again

```bash
export GEMINI_API_KEY=...     # and GROQ_API_KEY=... for the review
just pipeline                 # checks, scorecards, decisions, v6 summaries, evaluation
just review                   # optional: second-model review of 10 summaries
```

Every model response is saved in `runs/`, so a rerun only calls the model for anything that changed. Free tiers are
small and sometimes busy; the runner waits and retries, and a company that still fails can be rerun on its own with
`uv run python -m src.summarise v6 --only SYN-000165`.

## Where things are

| What | Where |
|---|---|
| The write-up | `CASE_STUDY.md` |
| How the risk score works, and where each threshold comes from | `eval/health_score_standard.md` |
| The design decisions and the auditor's check of them | `eval/decisions_draft.md` |
| Scorecard, decision and industry view for every company | `eval/assessment.json` |
| Summaries, one file per prompt version | `summaries/` |
| Quality scores per version | `eval/scores.json` |
| Code | `src/` (`pipeline.py` runs it all) |
