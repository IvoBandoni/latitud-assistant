# Latitud Assistant

AI assistant for [Latitud App](https://latitudapp.com), an interactive historical
atlas for teachers. It will:

- **Answer support questions** using the app's video guides (RAG with timestamped citations).
- **Review a class**: flag inconsistent dates and eras, missing descriptions or sources
  (deterministic rules), plus possible content issues (LLM).
- **Draft a class**: propose geolocated events for a topic, for the teacher to approve.
- **Expose these as MCP tools**, so Claude can work with Latitud data directly.

## Status

| Week | Deliverable | Status |
|------|-------------|--------|
| 1 | Project setup, rule-based class review, tests | ✅ |
| 2 | FastAPI + first Claude call | 🚧 |
| 3–6 | Support RAG + evals | — |
| 7 | MCP server + LLM class review | — |
| 8 | Deploy | — |

## Run locally

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows (macOS/Linux: source .venv/bin/activate)
pip install -e ".[dev]"
pytest
```

Start the API and open http://127.0.0.1:8000/docs to try it from the browser:

```bash
uvicorn latitud_assistant.api:app --reload
```

| Endpoint | What it does |
|----------|--------------|
| `GET /health` | Liveness check |
| `POST /review` | Rule-based review of a class's events (no LLM, no cost) |

Before committing: `ruff format`, `ruff check`, `pytest`.

## Layout

```
src/latitud_assistant/
  api.py      HTTP API (FastAPI)
  dates.py    free-text dates ("480 a.C.") -> comparable years
  eras.py     historical eras and year -> era lookup
  models.py   data coming from the Latitud API
  review.py   rule-based class review
tests/
```
