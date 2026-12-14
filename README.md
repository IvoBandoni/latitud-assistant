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
| 2 | FastAPI + first Claude call | ✅ |
| 3 | Step-by-step guides of the video tutorials, with timestamps | ✅ |
| 4 | `/ask` answers cite the exact moment of a video | ✅ |
| 5–6 | Support RAG + evals | — |
| 7 | MCP server + LLM class review | — |
| 8 | Deploy | — |

## Run locally

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows (macOS/Linux: source .venv/bin/activate)
pip install -e ".[dev]"
pytest
```

To use `/ask`, copy `.env.example` to `.env` and add your Anthropic API key. The tests
use a simulated Claude, so they need no key and cost nothing.

Start the API and open http://127.0.0.1:8000/docs to try it from the browser:

```bash
uvicorn latitud_assistant.api:app --reload --env-file .env
```

| Endpoint | What it does |
|----------|--------------|
| `GET /health` | Liveness check |
| `POST /review` | Rule-based review of a class's events (no LLM, no cost) |
| `POST /ask` | Support question answered by Claude, with links to video moments, token usage and cost |

Before committing: `ruff format`, `ruff check`, `pytest`.

## Layout

```
src/latitud_assistant/
  api.py        HTTP API (FastAPI)
  assistant.py  support questions answered by Claude
  knowledge.py  what the assistant knows about Latitud (until RAG)
  dates.py      free-text dates ("480 a.C.") -> comparable years
  eras.py       historical eras and year -> era lookup
  guides.py     reads the video guides into timestamped steps
  models.py     data coming from the Latitud API
  review.py     rule-based class review
  video_guides/ one Markdown guide per YouTube video
tests/
```

## Video guides

The [YouTube tutorials](https://www.youtube.com/@LatitudApp) have no audio, so there are
no subtitles to extract. Each guide in `video_guides/` was written by watching its video,
one step per line with the second where it happens:

```markdown
# Cómo crear tu primer curso en Latitud App
video: 8B7ncZ3Wa2w

[0:05] En el panel, tocar el botón "+" de la fila de cursos.
```

When a video is added or the app changes, update its guide: the assistant repeats what
the guides say. `pytest` checks that every guide follows the format.

All guides go in every `/ask` request (they are short). Claude cites a video id and the
second of a step; the code keeps only citations that match a real step and builds the
link itself, so a wrong citation is dropped instead of sending the teacher to the wrong
moment:

```json
"sources": [{
  "title": "Cómo crear tu primer curso en Latitud App",
  "step": "En el panel, tocar el botón \"+\" de la fila de cursos, arriba a la izquierda.",
  "url": "https://youtu.be/8B7ncZ3Wa2w?t=5"
}]
```
