# How to run it

No API keys are needed to see the results. Everything is already generated.

## First time

1. Install **Git**, **Docker Desktop** and **uv**. On Windows, in PowerShell: `winget install Git.Git`, `winget install astral-sh.uv`, and Docker Desktop from docker.com (Windows AMD64). Open Docker Desktop once and wait for "Engine running".
2. Open a new PowerShell (not as admin) and run, one line at a time:

```bash
cd $HOME
```

```bash
git clone https://github.com/TheRealZymshady/ds-take-home
```

```bash
cd ds-take-home
```

```bash
uv sync --locked
```

## Every time

```bash
uv run python -m src.pipeline --no-llm
```

```bash
docker compose up -d --wait
```

Open **http://localhost:8000**. When finished:

```bash
docker compose down
```

No Docker? Run `uv run uvicorn app.main:app --port 8000` instead, and stop it with Ctrl + C.

On Mac or Linux with `just` installed, the same steps are `just setup`, `just assess`, `just up`, `just down`.

## Using the viewer

- **Portfolio summary:** all 50 counterparties by recommendation. Select a figure to filter; tick companies to compare.
- **Peer comparison:** the ticked companies side by side; the strongest value in each row in green (◆), the weakest in red.
- **Recommendation:** the recommendation and its basis, key financial figures, forward-looking assessment and adverse findings.
- **Risk scorecard:** each area rated out of 10; select an area to see the underlying measures.
- **Sector benchmarking:** ranking within the sector, comparison with the sector median, and the business profile.
- **Analyst summary:** key figures, key matters for review, and the written summary.
- **Company records:** corporate profile, directors and shareholding, financial statements and litigation, as filed.

## Writing new summaries (optional, needs a free Gemini key)

```bash
$env:GEMINI_API_KEY="your-key"
```

```bash
uv run python -m src.pipeline
```

The first line sets the key for this PowerShell window. On Mac or Linux, use `export GEMINI_API_KEY=your-key`.
