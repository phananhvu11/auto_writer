# Roadmap: Auto Writer

## Overview

Four phases that build the pipeline from the inside out: article extraction first (the foundational dependency), then LLM summarization (the highest-risk phase), then pipeline assembly and JSON export (integration), then the Gradio UI wired to the working pipeline. Each phase delivers a coherent, independently testable capability before the next begins.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [ ] **Phase 1: Scraper and Image Downloader** - Extract article content and download images from news URLs
- [ ] **Phase 2: LLM Integration** - Summarize article content in Vietnamese via cloud and local LLMs
- [ ] **Phase 3: Orchestrator and JSON Export** - Compose pipeline end-to-end and produce valid JSON output
- [ ] **Phase 4: Gradio UI** - Web interface for URL input, LLM settings, preview, and export

## Phase Details

### Phase 1: Scraper and Image Downloader
**Goal**: Given a news article URL, the system reliably extracts title, body text, and downloads images to local storage
**Depends on**: Nothing (first phase)
**Requirements**: SCRP-01, SCRP-02, SCRP-03, SCRP-04, SCRP-05, SCRP-06
**Success Criteria** (what must be TRUE):
  1. User can provide a news URL and get back the article title and clean body text (ads, navigation, sidebar removed)
  2. Images from the article are downloaded to an organized local directory (slug-based path) and non-zero valid files
  3. When a primary extractor fails, the system automatically falls back to the next extractor in the chain (trafilatura → newspaper4k → og:meta)
  4. When a URL is paywalled, returns 404, or is JS-heavy with no extractable content, the system returns a clear error message rather than passing garbage downstream
**Plans**: 2 plans

Plans:
- [ ] 01-01-PLAN.md — Project scaffold + scraper service with 3-tier fallback chain and error handling
- [ ] 01-02-PLAN.md — Image downloader service with Referer header, Pillow validation, and slug-based organized storage

### Phase 2: LLM Integration
**Goal**: Article text can be summarized in Vietnamese (100-200 words) using either a cloud or local LLM, with configurable provider, model, and prompt
**Depends on**: Phase 1
**Requirements**: LLM-01, LLM-02, LLM-03, LLM-04, LLM-05, LLM-06, LLM-07
**Success Criteria** (what must be TRUE):
  1. User can send article text to a cloud LLM (OpenAI or Claude) and receive a 100-200 word Vietnamese summary that does not add facts not present in the source
  2. User can send article text to a local Ollama model and receive a Vietnamese summary with correct diacritics and no silent context truncation
  3. User can switch between cloud and local providers by changing a config value, with no code branching required
  4. User can select a specific model per provider (e.g., gpt-4o, claude-sonnet, llama3) and customize the system prompt
  5. API keys are stored locally and never transmitted to any service other than the intended LLM provider
**Plans**: TBD

### Phase 3: Orchestrator and JSON Export
**Goal**: A single function call takes a URL through the full pipeline (scrape → download images → summarize) and produces a validated JSON payload ready for the video tool
**Depends on**: Phase 2
**Requirements**: EXPRT-01, EXPRT-02, EXPRT-03
**Success Criteria** (what must be TRUE):
  1. Calling the orchestrator with a news URL produces a JSON file with exactly the fields `title`, `content`, and `images[]` in the format the video tool expects
  2. Vietnamese characters in the JSON output are preserved correctly (not ASCII-escaped)
  3. Malformed or markdown-wrapped JSON from the LLM is repaired automatically before export; export is blocked if required fields are missing
**Plans**: TBD

### Phase 4: Gradio UI
**Goal**: Users can operate the full pipeline through a web interface — paste a URL, configure LLM settings, preview the result, edit if needed, and export the JSON — without touching the command line
**Depends on**: Phase 3
**Requirements**: UI-01, UI-02, UI-03, UI-04, UI-05
**Success Criteria** (what must be TRUE):
  1. User can paste a URL into the web UI and click a button to start processing
  2. User sees live progress indicators for each pipeline stage (Scraping, Summarizing, Done) during a 30-120 second LLM call
  3. User can preview the title, summary text, and images before exporting, and edit the summary text inline
  4. User can configure LLM provider, model, API keys, and system prompt from a settings panel in the UI without editing any files
**Plans**: TBD
**UI hint**: yes

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Scraper and Image Downloader | 0/2 | Planned | - |
| 2. LLM Integration | 0/? | Not started | - |
| 3. Orchestrator and JSON Export | 0/? | Not started | - |
| 4. Gradio UI | 0/? | Not started | - |
