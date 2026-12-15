# Research AI Agent

A FastAPI-powered autonomous web research agent with a live streaming web UI. Given a research topic, the agent plans its investigation, searches the web via DuckDuckGo, extracts webpage content, stores and verifies evidence using an OpenAI-compatible LLM, and synthesizes a structured Markdown report.

## Features

- **Autonomous Research Loop**: Iterative `search_web` -> `read_webpage` -> `add_research_note` -> `verify_finding` -> Markdown report synthesis workflow.
- **Real-Time Streaming UI**: Server-Sent Events (`/research`) stream live agent steps, tool usage, verification status, and final reports to the web frontend (`frontend/`).
- **Production-Ready Resilience**:
  - Centralized environment configuration (`config.py`)
  - Structured console + timestamped file logging under `logs/` (`logger.py`)
  - Explicit LLM retry & backoff loop with configurable timeouts (`llm.py`)
  - HTTP request retries and timeouts for web search & scraping (`tools.py`)
  - Input & URL validation (`validation.py`)
  - Role-based tool permission allowlist (`permissions.py`)
  - Per-request isolated research state via `contextvars` (safe for concurrent requests)
- **Containerized Deployment**: Ready-to-run `Dockerfile`, `docker-compose.yml`, and `.dockerignore`.

---

## Project Structure

```text
Research_Agent/
├── agent.py              # Core research loop, tool orchestration, report synthesis
├── config.py             # Environment variable loading and validation
├── llm.py                # OpenAI-compatible client wrapper with retries & timeout
├── logger.py             # Console + file logger writing to logs/
├── main.py               # FastAPI server, static UI, /health, /chat, and /research SSE
├── permissions.py        # Tool permission allowlist
├── schemas.py            # Pydantic request/response and stream event schemas
├── tools.py              # DuckDuckGo search, webpage reader, notes store, LLM verifier
├── validation.py         # Topic and HTTP/HTTPS URL validation helpers
├── frontend/             # Web UI (HTML, CSS, JS)
├── requirements.txt      # Python runtime dependencies
├── .env.example          # Environment variable template (safe to commit)
├── Dockerfile            # Production container definition
├── docker-compose.yml    # Compose service with env_file and log volume
└── .dockerignore         # Excludes secrets, venv, logs, and git files from image
```

---

## Configuration

Copy `.env.example` to `.env` and fill in your credentials (never commit `.env` to Git):

```bash
cp .env.example .env
```

| Variable | Default | Description |
| --- | --- | --- |
| `BASE_URL` | `https://openrouter.ai/api/v1` | OpenAI-compatible API base URL |
| `API_KEY` | *(required)* | API key for your LLM provider |
| `MODEL` | `openrouter/free` | Model identifier used for agent & synthesis |
| `EMBED_MODEL` | `""` | Optional embedding model identifier |
| `MAX_STEPS` | `10` | Maximum reasoning/tool steps per research run |
| `TARGET_VERIFIED_NOTES` | `2` | Verified findings target before early synthesis |
| `MAX_TOPIC_LENGTH` | `5000` | Maximum allowed prompt/topic length |
| `MAX_RETRIES` | `3` | Retry count for LLM and HTTP requests |
| `TIMEOUT` | `60` | LLM request timeout in seconds |
| `HTTP_TIMEOUT` | `15` | Web search and webpage fetch timeout in seconds |
| `LOG_LEVEL` | `INFO` | Logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
| `HOST` | `0.0.0.0` | Server bind host |
| `PORT` | `8000` | Server bind port |

---

## Local Setup & Running

### 1. Create and activate a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment variables

```bash
cp .env.example .env
# Edit .env and set API_KEY, BASE_URL, MODEL, etc.
```

### 4. Start the server

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Open [http://localhost:8000](http://localhost:8000) in your browser to use the Research AI web interface.

---

## Running with Docker

> `.env` is excluded from the Docker image via `.dockerignore` and passed only at runtime.

### Option A: Docker Compose (Recommended)

1. Ensure `.env` exists locally (`cp .env.example .env` and set `API_KEY`).
2. Build and start the container:

```bash
docker compose up --build -d
```

3. View logs (live output and persisted files in `./logs`):

```bash
docker compose logs -f
```

4. Stop the container:

```bash
docker compose down
```

### Option B: Docker CLI

1. Build the image:

```bash
docker build -t research-agent:latest .
```

2. Run the container with runtime environment variables and mounted log directory:

```bash
docker run -d \
  --name research-agent \
  -p 8000:8000 \
  --env-file .env \
  -v "$(pwd)/logs:/app/logs" \
  research-agent:latest
```

3. Check container health and logs:

```bash
docker ps
docker logs -f research-agent
```

---

## API Endpoints

- `GET /` — Serves the web frontend (`frontend/index.html`).
- `GET /health` — Health check endpoint (`{"status": "healthy"}`).
- `POST /chat` — Synchronous research endpoint returning a JSON Markdown report:

```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Impact of Generative AI on Software Development"}'
```

- `GET /research?topic=...` — Server-Sent Events (SSE) stream emitting `plan`, `step`, `tool`, `tool_complete`, `verification`, `complete`, and `error` events:

```bash
curl -N "http://localhost:8000/research?topic=Impact%20of%20Generative%20AI%20on%20Software%20Development"
```
