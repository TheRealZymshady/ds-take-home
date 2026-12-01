# How to run it

**See the results (no keys needed):**

```bash
just setup
just assess
just up
```

Open http://localhost:8000 and pick a company.
- **Risk & decision** tab: the decision, why, and the full scorecard.
- **Summary** panel: the written summary. Pick a second version to compare.

**Run everything again (needs a free Gemini key):**

```bash
export GEMINI_API_KEY=your-key
just pipeline
```

**Other commands:** `just summarise v4` (one version) · `just evaluate` (scores) · `just review` (second-model check, needs `GROQ_API_KEY`).

**Where things are:** write-up `CASE_STUDY.md` · scoring rules `eval/health_score_standard.md` · decisions `eval/decisions_draft.md` · code `src/`.
