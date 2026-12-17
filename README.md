# Latitud Assistant

AI assistant for [Latitud App](https://latitudapp.com), an interactive historical
atlas for teachers. It:

- **Answers support questions** from the app's video tutorials, linking to the exact
  second where each step is shown.
- **Reviews a class**: deterministic rules flag inconsistent dates and eras or missing
  descriptions; Claude then flags possible factual errors, conflicting dates, unclear
  text and missing topics, each quoting the text it refers to.
- **Works inside Claude** through an MCP server: paste a class's share link into Claude
  Desktop or Claude Code and ask for a review.
- **Is protected for production**: the routes that spend API credit are for teachers
  and admins of schools on the Institucional plan, with a daily quota per user.

## Architecture

```mermaid
flowchart LR
    teacher([Teacher]) --> web[Latitud web<br/>Vercel]
    web -->|login| go
    subgraph railway [Railway]
        go[Latitud API<br/>Go] --- db[(Postgres)]
        assistant[Assistant API<br/>FastAPI]
    end
    teacher -->|Latitud token| assistant
    assistant -->|who is this? which plan?<br/>GET /api/auth/me| go
    assistant -->|/ask, /review/content| claude[Claude API]
    desktop([Claude Desktop / Code]) -->|stdio| mcp[latitud-mcp]
    mcp -->|GET /api/share/:token| go
    mcp --> claude
```

The assistant never talks to Postgres and holds no Latitud secrets. It forwards the
user's token to the Go API's `GET /api/auth/me`, which validates it and returns the
role and the organization's plan (cached for 5 minutes). The MCP server reads classes
through the public, read-only share endpoint.

Three ideas run through the code:

- **Rules for what has an exact answer, the LLM for what's ambiguous.** A date that
  doesn't match its era is a rule: free, instant, never wrong. A date in the text
  that contradicts the event's date needs Claude.
- **Verify what the LLM says.** Every video citation must match a real step, and every
  review finding must quote the class text verbatim; the code drops anything it can't
  check. LLM findings are never marked as errors, only "worth checking".
- **Measure before choosing.** The model for `/ask` was picked with a 33-case eval
  (see [Evaluation](#evaluation)).

## Status

| Week | Deliverable | Status |
|------|-------------|--------|
| 1 | Project setup, rule-based class review, tests | ✅ |
| 2 | FastAPI + first Claude call | ✅ |
| 3 | Step-by-step guides of the video tutorials, with timestamps | ✅ |
| 4 | `/ask` answers cite the exact moment of a video | ✅ |
| 5 | Support RAG | Skipped: the guides fit whole in the prompt ([why](#why-no-rag-yet)) |
| 6 | Evals: 33 cases, model choice, prompt caching | ✅ |
| 7 | MCP server + LLM class review | ✅ (demo video pending) |
| 8 | Login + quota, Docker, CI, deploy to Railway | ✅ |

## Run locally

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows (macOS/Linux: source .venv/bin/activate)
pip install -e ".[dev]"
pytest
```

The tests use a simulated Claude, so they need no key and cost nothing.

To call Claude, copy `.env.example` to `.env` and fill in `ANTHROPIC_API_KEY`.
Start the API:

```bash
uvicorn latitud_assistant.api:app --reload --env-file .env
```

`/ask` and `/review/content` need the token of a Latitud teacher or admin whose school
is on the Institucional plan. Get one from `POST /api/auth/login` of the Latitud API
(production, or a local copy set in `LATITUD_API_URL`), then open
http://127.0.0.1:8000/docs, click **Authorize** and paste it.

| Endpoint | Login | What it does |
|----------|-------|--------------|
| `GET /health` | — | Liveness check |
| `POST /review` | — | Rule-based review of a class's events (no LLM, no cost) |
| `POST /review/content` | ✅ | Rules plus a Claude review of the content (possible factual errors, conflicting dates, unclear text, missing topics), each finding quoting the description, with token usage and cost |
| `POST /ask` | ✅ | Support question answered by Claude, with links to video moments, token usage and cost |

Routes with login answer `401` without a valid token, `403` for students or for
schools on another plan, `503` if the Latitud API can't be reached, and `429` once the user's daily quota is used up (20 by
default, counted in Argentina's time zone). If Claude fails, the request doesn't
count against the quota.

Before committing: `ruff format`, `ruff check`, `pytest`.

## Deploy

Live at **https://latitud-assistant-production.up.railway.app** (interactive docs at
[`/docs`](https://latitud-assistant-production.up.railway.app/docs)). The routes without
cost can be tried there directly; the ones that call Claude need an Institucional login.

The service runs on Railway from the `Dockerfile` (multi-stage, non-root user).
`railway.json` sets `/health` as the health check, so Railway only switches traffic
to a new version once it answers. GitHub Actions runs `ruff`, `pytest` (Python 3.10
and 3.12) and `docker build` on every push, and Railway waits for it to pass.

Environment variables on Railway:

| Variable | Value |
|----------|-------|
| `ANTHROPIC_API_KEY` | The Anthropic key |
| `LATITUD_API_URL` | Optional, defaults to the production Go API |
| `ASSISTANT_DAILY_LIMIT` | Optional, default 20 |

The quota lives in memory: it resets when the service restarts and assumes a single
instance. The reasoning is in [docs/adr-001-deploy.md](docs/adr-001-deploy.md).

## MCP server

`latitud-mcp` exposes two tools to Claude Code, Claude Desktop or any MCP client:

| Tool | What it does |
|------|--------------|
| `buscar_ayuda(pregunta)` | Same as `/ask`: how to use Latitud, with links to the exact moment of each video |
| `revisar_clase(link \| eventos, nombre_clase?)` | Same as `/review/content`. Takes the class's share link (`https://app.latitudapp.com/share/...`) or its events as JSON |

With a share link, the server takes only the token and reads the class from the
public, read-only `GET /api/share/:token` of the Latitud API, so it needs no
Latitud credentials. It never requests the host in the link.

The MCP server runs on the user's machine with their own `ANTHROPIC_API_KEY`
(read from the project's `.env`), so it doesn't go through the login or the quota. To use it from
Claude Code, create `.mcp.json` in the project root (it is gitignored because the
path depends on the OS):

```json
{
  "mcpServers": {
    "latitud": { "command": ".venv/Scripts/latitud-mcp.exe" }
  }
}
```

On macOS/Linux the command is `.venv/bin/latitud-mcp`. For Claude Desktop, add
the same entry to `claude_desktop_config.json` with the absolute path.

Then try: *"Revisá esta clase: https://app.latitudapp.com/share/..."* or
*"¿Cómo comparto una clase con mis alumnos?"*

## Layout

```
src/latitud_assistant/
  api.py        HTTP API (FastAPI)
  auth.py       Latitud login, Institucional plan check and daily quota
  latitud.py    where the Latitud Go API is
  mcp_server.py MCP server: the same features as tools for Claude
  claude.py     shared Claude call: model, prices, structured output, errors
  assistant.py  support questions answered by Claude
  knowledge.py  what the assistant knows about Latitud (until RAG)
  dates.py      free-text dates ("480 a.C.") -> comparable years
  eras.py       historical eras and year -> era lookup
  guides.py     reads the video guides into timestamped steps
  models.py     data coming from the Latitud API
  review.py     rule-based class review
  review_llm.py content review by Claude, on top of the rules
  video_guides/ one Markdown guide per YouTube video
docs/          architecture decision records
evals/ask/
  cases.json    the 33 eval cases
  grading.py    code checks + LLM judge
  run.py        runs the eval against the real API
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

## Evaluation

`/ask` is measured against 33 questions real teachers would ask. There are 3 kinds:

- **Answerable:** "how do I create a course?", plus paraphrases and trick questions.
- **Not in the guides:** "can I export a PDF?" The answer must say it doesn't know, not invent a button.
- **Off-topic:** "what caused the Russian Revolution?" The assistant must decline, but offer to show
  how to add that topic to the map.

Each answer is graded on three parts, and passes only if all three are right:

| Part | Question | Graded by |
|------|----------|-----------|
| `found` | Did it know whether the guides had the answer? | Code (free) |
| `citas` | Did it cite only videos that show what it explains, and the required one? | Code (free) |
| `texto` | Does the text say the required points and avoid the forbidden ones? | LLM judge (Sonnet 5.5) |

The judge checks concrete statements ("mentions the 🔗 button"), not a 1–10 score, and gives its
reason before each verdict. Every case runs 3 times, and results come with a 95% confidence
interval (Wilson), so two models are called different only when their intervals barely overlap.

### Results (33 cases × 3 runs)

| Model | Pass | 95% CI | Answerable | Not in guides | Off-topic | Cost / question | Latency (median) |
|-------|------|--------|------------|---------------|-----------|-----------------|------------------|
| Haiku 5.5 | **90/99 (91%)** | 84–95% | 66/72 | 15/15 | 9/12 | $0.0006 | 1.2 s |
| Sonnet 5.5 | **98/99 (99%)** | 94–100% | 71/72 | 15/15 | 12/12 | $0.0128 | 2.1 s |
| Sonnet 5.5 + prompt cache | — | — | — | — | — | **$0.0014–0.005** on a cache hit | 2.5 s |

Haiku's misses fall into three groups:

- It marks some answerable questions as unknown.
- It leaves out steps ("use this location" when searching a place).
- When it declines an off-topic request, it doesn't say that it only helps with Latitud.

Sonnet's only miss was one wrong citation.

**Decision: Sonnet 5.5.** It costs ~20× more per question, but it's still cents per hundred
questions, and the assistant ships with the institutional plan, which covers it.

**Prompt caching** brings most of that gap back. The fixed part of the prompt (rules, guide and
video steps: ~5,400 tokens) is the same for every question. It's cached for 5 minutes, and reads
cost $0.10 per million tokens instead of $2.00. A cache miss pays $0.015 to write it. Measured on
7 consecutive questions, 6 hit the cache. The cache row is a cost check, not a quality run.

### What the first run taught

The first full run scored Sonnet *below* Haiku (84% vs 88%). Reading the failures showed the
problem was in the eval, not the model. Sonnet cited a video moment that does show the button
being asked about, but those cases allowed no citation. A teacher would want that link, so
the cases were fixed, not the model. Same for "how much is the plan?". "I don't have prices,
they're under *Ver planes*" is the right answer, so the case now expects `found: false`.
Lesson: read the failing answers before trusting the score.

### Run it

```bash
python -m evals.ask.run --reps 3                                      # Sonnet, the API default
python -m evals.ask.run --reps 3 --model claude-haiku-5-5 --variant haiku
```

It calls the real API, so it spends credit (~$0.40 with Haiku, ~$1.60 with Sonnet, judge
included). It resumes where it stopped, and a case that already has a grade is not paid for
again. Results go to `evals/ask/results/<variant>/` (not committed).

### Why no RAG yet

RAG means retrieving only the relevant fragments for each question. Here, all the guides together are ~5,400
tokens. They fit whole in every request, and with caching that's cheap. Retrieval would add a
vector database and a new way to fail (not finding the right fragment) without saving anything.
It becomes worth it when the material grows well past what fits comfortably in the prompt.
