# Architecture Research

**Domain:** News scraping + LLM summarization pipeline with Web UI
**Researched:** 2026-04-05
**Confidence:** HIGH

## Standard Architecture

### System Overview

```
┌─────────────────────────────────────────────────────────────┐
│                      Frontend Layer                          │
├─────────────────────────────────────────────────────────────┤
│  ┌──────────────────────────────────────────────────────┐   │
│  │  React/Vite Web UI                                    │   │
│  │  - URL input form                                     │   │
│  │  - LLM provider switcher (cloud / local)              │   │
│  │  - API key + model settings panel                     │   │
│  │  - Result preview + JSON export                       │   │
│  └──────────────────────┬───────────────────────────────┘   │
└─────────────────────────┼───────────────────────────────────┘
                          │ HTTP (REST)
┌─────────────────────────┼───────────────────────────────────┐
│                   Backend Layer (FastAPI)                     │
├─────────────────────────┼───────────────────────────────────┤
│  ┌────────────┐  ┌──────┴──────┐  ┌──────────────────────┐  │
│  │  /process  │  │  /settings  │  │  /result/{id}        │  │
│  │  endpoint  │  │  endpoint   │  │  endpoint            │  │
│  └─────┬──────┘  └─────────────┘  └──────────────────────┘  │
│        │                                                      │
│  ┌─────▼──────────────────────────────────────────────────┐  │
│  │                  Orchestrator Service                   │  │
│  │  1. Receive URL + LLM config                           │  │
│  │  2. Dispatch to scraper                                 │  │
│  │  3. Dispatch to LLM client                             │  │
│  │  4. Assemble JSON output                               │  │
│  └──────┬─────────────────────────┬───────────────────────┘  │
│         │                         │                           │
│  ┌──────▼──────┐           ┌──────▼──────┐                   │
│  │   Scraper   │           │  LLM Client │                   │
│  │   Service   │           │  (unified)  │                   │
│  └──────┬──────┘           └──────┬──────┘                   │
│         │                         │                           │
│  ┌──────▼──────┐     ┌────────────┼───────────────┐          │
│  │  Image      │     │            │               │          │
│  │  Downloader │     │  OpenAI /  │  Anthropic /  │          │
│  │  Service    │     │  Claude    │  Ollama        │          │
│  └──────┬──────┘     └────────────┴───────────────┘          │
└─────────┼────────────────────────────────────────────────────┘
          │
┌─────────┼────────────────────────────────────────────────────┐
│              Storage Layer                                    │
├─────────┼────────────────────────────────────────────────────┤
│  ┌──────▼──────┐   ┌────────────────┐                        │
│  │  images/    │   │  output/*.json │                        │
│  │  (local FS) │   │  (local FS)    │                        │
│  └─────────────┘   └────────────────┘                        │
└───────────────────────────────────────────────────────────────┘
```

### Component Responsibilities

| Component | Responsibility | Typical Implementation |
|-----------|----------------|------------------------|
| React/Vite UI | URL input, LLM selector, settings, result preview | React + Vite, Tailwind or simple CSS |
| FastAPI backend | HTTP API, request routing, response assembly | FastAPI + Uvicorn |
| Orchestrator Service | Coordinates scraper → LLM → output assembly | Python service class |
| Scraper Service | Fetch HTML, extract article text + metadata + images | trafilatura (primary), newspaper4k (fallback) |
| Image Downloader Service | Download image URLs to local FS, return organized paths | httpx + pathlib |
| LLM Client (unified) | Abstract over cloud/local LLMs via unified interface | LiteLLM (single API for OpenAI/Claude/Ollama) |
| Settings Store | Persist LLM provider, API keys, model names | JSON config file or env vars |
| Storage (local FS) | images/ directory, output JSON files | Flat file system, organized by date or job ID |

## Recommended Project Structure

```
auto_writer/
├── backend/
│   ├── main.py                  # FastAPI app, mounts routes
│   ├── routers/
│   │   ├── process.py           # POST /process — main pipeline trigger
│   │   └── settings.py          # GET/PUT /settings — LLM config
│   ├── services/
│   │   ├── orchestrator.py      # Pipeline coordinator
│   │   ├── scraper.py           # Content extraction (trafilatura + fallback)
│   │   ├── image_downloader.py  # Image fetch + local save
│   │   └── llm_client.py        # LiteLLM wrapper, provider switching
│   ├── models/
│   │   └── schemas.py           # Pydantic models for request/response
│   └── config.py                # Settings (API keys, model names, paths)
├── frontend/
│   ├── src/
│   │   ├── App.tsx
│   │   ├── components/
│   │   │   ├── UrlInput.tsx
│   │   │   ├── ProviderSwitcher.tsx
│   │   │   ├── SettingsPanel.tsx
│   │   │   └── ResultPreview.tsx
│   │   └── api/
│   │       └── client.ts        # Fetch calls to FastAPI
│   ├── package.json
│   └── vite.config.ts
├── output/
│   └── images/                  # Downloaded article images
├── requirements.txt
└── .env                         # API keys (git-ignored)
```

### Structure Rationale

- **backend/services/:** One file per concern — scraper, LLM, images, orchestration — makes each independently testable and replaceable.
- **backend/routers/:** Thin HTTP layer; all business logic lives in services/.
- **frontend/api/:** Isolates all HTTP calls in one place so backend URL changes don't scatter through components.
- **output/images/:** Flat local storage is sufficient for a single-user personal tool.

## Architectural Patterns

### Pattern 1: Provider Abstraction via LiteLLM

**What:** Wrap all LLM calls behind LiteLLM so the caller does not know whether it is talking to OpenAI, Claude, or Ollama. Provider is a runtime config value, not a code branch.

**When to use:** Any tool that needs to support multiple LLM providers without duplicating call logic.

**Trade-offs:** Adds one dependency (LiteLLM), but eliminates N provider-specific code paths and reduces maintenance burden significantly.

**Example:**
```python
# services/llm_client.py
import litellm

def summarize(text: str, provider: str, model: str, api_key: str | None) -> str:
    response = litellm.completion(
        model=f"{provider}/{model}",     # e.g. "openai/gpt-4o" or "ollama/llama3"
        messages=[
            {"role": "system", "content": "Tóm tắt bài báo bằng tiếng Việt, 100-200 từ."},
            {"role": "user", "content": text},
        ],
        api_key=api_key,
    )
    return response.choices[0].message.content
```

### Pattern 2: Cascading Extractor (Graceful Fallback)

**What:** Try the most reliable extractor first; fall back in order until content is extracted or all options exhausted.

**When to use:** News scraping — sites vary wildly in structure; no single library handles all cases.

**Trade-offs:** Slightly more complex scraper code, but far more robust across Vietnamese and international news sources.

**Example:**
```python
# services/scraper.py
import trafilatura
from newspaper import Article

def extract(url: str) -> dict:
    # Tier 1: trafilatura (best recall on multilingual sites)
    html = trafilatura.fetch_url(url)
    text = trafilatura.extract(html, include_images=True)
    if text:
        return {"text": text, "source": "trafilatura"}

    # Tier 2: newspaper4k (strong on news-format pages)
    article = Article(url)
    article.download()
    article.parse()
    if article.text:
        return {"text": article.text, "top_image": article.top_image, "source": "newspaper4k"}

    raise ValueError(f"Could not extract content from {url}")
```

### Pattern 3: Synchronous Pipeline for Single-Request Tool

**What:** Run scrape → LLM → assemble as a synchronous blocking chain within a single FastAPI request. No task queue, no background workers.

**When to use:** Personal tool processing one URL at a time. Celery/Dramatiq is overkill here and adds operational complexity with no benefit.

**Trade-offs:** Request hangs while LLM processes (10-30 seconds typical). Acceptable for a single-user tool; use streaming response or SSE if UX needs progress feedback.

## Data Flow

### Primary Request Flow

```
User pastes URL + selects LLM provider
    ↓ POST /process { url, provider, model }
FastAPI router
    ↓
Orchestrator.run(url, llm_config)
    ├── Scraper.extract(url)
    │       → { title, text, image_urls[] }
    ├── ImageDownloader.download_all(image_urls[])
    │       → { local_paths[] }
    ├── LLMClient.summarize(text, provider, model)
    │       → { summary_vi }
    └── Assembles JSON:
            { title, content: summary_vi, images: local_paths[] }
    ↓
FastAPI returns JSON response
    ↓
UI displays result preview + "Copy / Export JSON" button
```

### Settings Flow

```
User edits LLM settings in UI
    ↓ PUT /settings { provider, model, api_key }
FastAPI saves to config.json (or .env)
    ↓
Next /process call reads new settings from config
```

### Key Data Flows

1. **Scrape → LLM:** Raw article text passes directly to LLM; no chunking needed for 100-200 word summaries of typical news articles (well within context window).
2. **Image → Storage:** Images downloaded immediately after scrape, stored under `output/images/{date}/{slug}/`, paths written into final JSON.
3. **Settings persistence:** LLM config written to local file; read fresh per request so UI changes take effect immediately.

## Scaling Considerations

| Scale | Architecture Adjustments |
|-------|--------------------------|
| 1 user / personal tool | Current design is correct — synchronous, local FS, no DB |
| 5-10 users / small team | Add request queue (asyncio or simple task list), move images to shared storage |
| 100+ users | Add Celery + Redis for background jobs, PostgreSQL for results, S3/R2 for images, rate limiting |

### Scaling Priorities

1. **First bottleneck:** LLM response time (10-30 sec) causes HTTP timeout on slow models. Fix: switch to async streaming response or Server-Sent Events (SSE) to stream summary token by token.
2. **Second bottleneck:** Concurrent scraping of slow sites. Fix: async HTTP with httpx, or offload to background task.

## Anti-Patterns

### Anti-Pattern 1: One Fat Function

**What people do:** Write a single `process_url()` function that scrapes, downloads images, calls LLM, and writes output in one block.

**Why it's wrong:** Cannot test scraper without triggering LLM costs; cannot swap LLM without touching scrape logic; hard to add error handling per stage.

**Do this instead:** Separate services with clear inputs/outputs. Orchestrator composes them.

### Anti-Pattern 2: Hardcoding LLM Provider

**What people do:** Import `openai` directly in business logic, then add `if ollama: ... else: openai_call()` branches when adding local support.

**Why it's wrong:** Every provider addition multiplies conditionals; prompt formatting and error handling diverge.

**Do this instead:** Use LiteLLM as the single interface. Provider name is a config value.

### Anti-Pattern 3: Skipping Extraction Fallback

**What people do:** Use only one scraping library and mark Vietnamese news sites as "unsupported" when it fails.

**Why it's wrong:** No single library handles all sites; trafilatura performs best overall but newspaper4k handles specific news-format pages better.

**Do this instead:** Cascading extractor (trafilatura → newspaper4k → raw BeautifulSoup as last resort).

### Anti-Pattern 4: Storing Raw HTML or Full Article Text in JSON Output

**What people do:** Pass raw scraped text as the `content` field in the output JSON.

**Why it's wrong:** Output JSON feeds a video TTS tool — it expects clean, concise Vietnamese. Raw article text will break the downstream pipeline.

**Do this instead:** LLM summary is always the `content` field; raw text never leaves the backend.

## Integration Points

### External Services

| Service | Integration Pattern | Notes |
|---------|---------------------|-------|
| OpenAI / Claude API | LiteLLM completion call, API key from config | Rate limit errors need graceful handling |
| Ollama (local) | LiteLLM with `ollama/` model prefix, no API key | Must be running locally; add health check |

### Internal Boundaries

| Boundary | Communication | Notes |
|----------|---------------|-------|
| UI ↔ FastAPI | REST HTTP (JSON) | Keep payload small; images returned as paths, not base64 |
| Orchestrator ↔ Scraper | Direct Python function call | Scraper raises on failure; orchestrator catches and returns error response |
| Orchestrator ↔ LLMClient | Direct Python function call | LLM errors (quota, timeout) surface as HTTP 503 to UI |
| Orchestrator ↔ ImageDownloader | Direct Python function call | Image download failures are non-fatal; skip and continue |
| Backend ↔ Storage | Local filesystem via pathlib | Absolute paths in config; relative paths in JSON output |

## Build Order (Phase Dependencies)

The natural dependency order for implementation:

1. **Scraper Service** — foundational; everything else depends on having article text.
2. **LLM Client** — needs only config; can be tested with hardcoded text before scraper is ready.
3. **Image Downloader** — independent; can be built in parallel with LLM client.
4. **Orchestrator** — composes the above three; build after each service has a stable interface.
5. **FastAPI Routes** — thin layer over orchestrator; build after orchestrator works.
6. **React UI** — build after FastAPI endpoint is responding; mock the endpoint first if needed.
7. **Settings persistence** — can be added incrementally; start with env vars, migrate to UI config later.

## Sources

- [Architecting Scalable FastAPI Systems for LLM Applications](https://medium.com/@moradikor296/architecting-scalable-fastapi-systems-for-large-language-model-llm-applications-and-external-cf72f76ad849) — MEDIUM confidence
- [LiteLLM Getting Started](https://docs.litellm.ai/docs/) — HIGH confidence (official docs)
- [Trafilatura vs Newspaper3k comparison](https://webscraping.fyi/lib/compare/python-newspaper-vs-python-trafilatura/) — MEDIUM confidence
- [FastAPI + React in 2025](https://www.joshfinnie.com/blog/fastapi-and-react-in-2025/) — MEDIUM confidence
- [Using OpenAI Python SDK with Local Ollama Models](https://safjan.com/openai-python-sdk-with-local-ollama-models-and-alternatives/) — MEDIUM confidence
- [Scraping Web Page Content: Trafilatura, Newspaper3k, Playwright](https://www.justtothepoint.com/code/scrape/) — MEDIUM confidence

---
*Architecture research for: news scraping + LLM summarization pipeline*
*Researched: 2026-04-05*
