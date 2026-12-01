set shell := ["bash", "-euo", "pipefail", "-c"]

default: setup

# Install the dependencies on your machine (add your own with `uv add`).
setup:
    uv sync --locked

# Start the viewer at http://localhost:${APP_PORT:-8000}, and wait until it's up.
up:
    docker compose up -d --wait
    @echo "Viewer: http://localhost:${APP_PORT:-8000}"

# Stop the viewer.
down:
    docker compose down -v

# Check the viewer's code (app/) with Ruff and Pyrefly.
lint:
    uv run ruff check
    uv run ruff format --check
    uv run pyrefly check

# Run everything: data checks, scorecards and decisions, v6 summaries, evaluation. Needs GEMINI_API_KEY.
pipeline version="v6":
    uv run python -m src.pipeline --version {{version}}

# The same, without calling a model (uses the summaries already saved). No keys needed.
assess:
    uv run python -m src.pipeline --no-llm

# Write summaries for one prompt version, e.g. `just summarise v4`.
summarise version="v6":
    uv run python -m src.summarise {{version}}

# Score every summary version.
evaluate:
    uv run python -m src.evaluate

# Have the second model review 10 summaries. Needs GROQ_API_KEY.
review version="v6":
    uv run python -m src.judge {{version}} --only SYN-001389 SYN-000545 SYN-000217 SYN-000451 SYN-000067 SYN-001455 SYN-000302 SYN-000397 SYN-000640 SYN-001102
