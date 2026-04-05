# Project Research Summary

**Project:** auto_writer
**Domain:** Python news article scraping + LLM summarization tool with Web UI
**Researched:** 2026-04-05
**Confidence:** HIGH (stack + pitfalls HIGH; features + architecture HIGH/MEDIUM)

## Executive Summary

auto_writer is a personal single-user productivity tool that bridges a URL to a video-ready JSON payload: it scrapes a news article, downloads its images, and generates a Vietnamese-language summary via an LLM. This is not a novel domain — the stack choices are proven and the patterns are well-documented — but the specific combination of Vietnamese-language output, image pipeline, and structured JSON export for a downstream video tool is genuinely unique. There are no public tools that cover all four concerns together, which means the value proposition is in the integration rather than any individual feature.

The recommended approach is a pure-Python stack: Gradio for the Web UI (zero JS/CSS overhead for a single-user form), trafilatura for article extraction, LiteLLM for provider-agnostic LLM calls (OpenAI, Claude, Ollama), and httpx for image downloads. The architecture should be organized as a thin pipeline: Scraper Service → Image Downloader → LLM Client → Orchestrator → FastAPI routes → Gradio UI. Each service is independently testable. The architecture research recommends a synchronous pipeline for v1 — no task queues, no background workers — which is the right call for a personal tool.

The most serious risks are not architectural but behavioral: Ollama silently truncates context to 2048 tokens by default (producing subtly wrong summaries with no error), smaller local models inconsistently drop Vietnamese diacritics (producing text that will mispronounce in TTS), and LLMs without explicit grounding instructions hallucinate facts that become spoken misinformation. All three are preventable with specific prompt and configuration choices that must be baked in from Phase 1 LLM integration, not bolted on later.

## Key Findings

### Recommended Stack

The stack is settled and high-confidence. All library versions are verified against PyPI as of 2026-04-05. The key choice is Gradio over FastAPI+React: for a single-user personal tool, the form-based "demo" mental model is exactly right and eliminates all frontend complexity. LiteLLM is the correct abstraction for multi-provider LLM support — it avoids the per-provider if/else branching that becomes unmaintainable and it is far lighter than LangChain. Python 3.11 is the target runtime; avoid 3.13 for Gradio and LLM SDK compatibility.

**Core technologies:**
- Python 3.11: Runtime — LTS sweet spot, compatible with all ecosystem libs, avoid 3.13
- Gradio 6.11.0: Web UI — lowest-friction path to form-based UI in pure Python, no JS/CSS required
- trafilatura 2.0.0: Article extraction — outperforms newspaper4k on precision (SIGIR F1 0.883), supports `include_images=True`
- LiteLLM 1.83.3: Unified LLM interface — single API across OpenAI, Claude, Ollama; swap provider by changing one config string
- httpx 0.28.1: Image downloads — sync/async capable, better timeout control than requests
- newspaper4k 0.9.5: Fallback extractor — stronger metadata, used as fallback when trafilatura fails
- pydantic 2.x: Output schema validation — validates final JSON before export to video pipeline
- uv: Package manager — replaces pip+venv, 10-100x faster

### Expected Features

The feature research identifies a clean MVP boundary. Every P1 feature is required to close the link-to-video-JSON loop; nothing in the P1 list is speculative. The most important design constraint: JSON export must be disabled until all three required fields are present (title from scraper, content from LLM, images[] from downloader). The feature dependency graph makes this constraint explicit.

**Must have (table stakes) — launch blockers:**
- URL input + submit — entry point, everything depends on this
- Article content + title extraction (trafilatura primary) — pipeline starts here
- Image extraction with local storage — required `images[]` field in JSON
- LLM summarization in Vietnamese, 100-200 words — core value proposition
- Cloud LLM support (OpenAI / Claude) — baseline quality
- Local LLM support (Ollama) — offline / zero-cost option
- LLM toggle + settings (API key, model) — user control
- Summary + image preview before export — catch errors before video pipeline
- JSON export `{title, content, images[]}` — the only integration point with video tool
- Clear error messages on scraping failures — prevent silent bad output

**Should have (competitive) — add after v1 loop validated:**
- Scraper fallback chain (newspaper4k + og: meta fallback) — increases success rate on diverse sites
- Configurable summary prompt textarea — tune tone/length without code changes
- Image quality filtering (size threshold) — exclude tracking pixels and icons from export
- Summary edit before export — avoid re-running pipeline for minor corrections
- Processing step status indicators ("Scraping...", "Summarizing...", "Done") — UX polish

**Defer (v2+):**
- History / recent articles list — adds storage layer, not needed until backlog exists
- Model selection dropdown per provider — start with one default model per provider
- Batch URL processing — multiply failures in v1; add only after single-link is stable

### Architecture Approach

The architecture research recommends a clean services-based layout where the Gradio UI calls an Orchestrator that composes three independent services: Scraper, Image Downloader, and LLM Client. The Orchestrator is the only component with knowledge of the full pipeline; each service has a narrow, testable interface. This avoids the "one fat function" anti-pattern that makes scraping and LLM untestable independently. The synchronous pipeline pattern is correct for v1 — no Celery, no background workers, one request at a time.

**Major components:**
1. Scraper Service — fetches HTML, extracts article text + metadata + image URLs; cascading fallback (trafilatura → newspaper4k)
2. Image Downloader Service — downloads image URLs to local FS with Referer header; validates downloaded files are non-zero valid images
3. LLM Client — LiteLLM wrapper; provider and model are config values, not code branches; explicit `num_ctx` for Ollama
4. Orchestrator — composes Scraper → Image Downloader → LLM Client → JSON assembly; single point of error handling
5. Gradio UI — URL input, LLM provider selector, settings panel, result preview, export button

**Build order (natural dependency sequence):**
1. Scraper Service — everything depends on having article text
2. LLM Client — can be built and tested with hardcoded text in parallel with scraper
3. Image Downloader — independent; buildable in parallel with LLM Client
4. Orchestrator — composes the above three after each has a stable interface
5. Gradio UI — built after Orchestrator endpoint is responding

### Critical Pitfalls

The pitfalls research is the most actionable of the four files. Six critical pitfalls are identified; all are preventable if addressed at the right phase.

1. **Ollama silent context truncation** — Always explicitly set `num_ctx: 8192` (or higher) in every Ollama request. Never rely on defaults. A 500-word article is ~700-900 tokens; safe at 8192 but long-form pieces can exceed 4000. No error is raised on truncation — only subtly wrong summaries.

2. **JS-rendered sites returning empty content** — Add a content quality gate after extraction: if extracted text is under 100 words, flag as extraction failure, do not pass garbage to the LLM. For v1, document which sites require Playwright; add Playwright as optional dependency in v1.1.

3. **LLM hallucination in summaries** — System prompt must explicitly state: use only information from the provided article, do not add anything not in the source. Use temperature 0 or 0.1. Verify by comparing proper nouns and numbers in source vs. summary.

4. **Vietnamese diacritics dropped by local models** — Smaller quantized models (3B-7B at Q3/Q4) inconsistently generate Vietnamese tone marks. Use Qwen2.5 7B+ or Llama 4 for local models; test at Q6_K or Q8_0 quantization minimum. Use cloud LLM as quality baseline. Add post-processing check: flag if >5% of word-tokens are ASCII-only in Vietnamese output.

5. **JSON format drift from LLM** — LLMs return JSON wrapped in markdown fences or with trailing commas. Always use OpenAI JSON mode (`response_format={"type": "json_object"}`) for cloud calls and `format: "json"` for Ollama. Wrap JSON parsing in try/except with `json_repair` as fallback.

6. **Image download silent failures** — After each download, verify file exists, is non-zero bytes, and opens as a valid image. Send `Referer` header matching the article URL (hotlink protection checks this). Never include failed downloads in `images[]`.

## Implications for Roadmap

Based on combined research, the natural phase structure follows the build order from ARCHITECTURE.md, hardened by the pitfall-to-phase mapping from PITFALLS.md.

### Phase 1: Project Setup and Scraper Foundation

**Rationale:** Scraping is the foundational dependency — nothing downstream works without article text. This phase also establishes the project structure, environment, and security baseline (API key handling must be correct before any git commits).
**Delivers:** Working article extraction from URLs with title, body text, and image URL list. Content quality gate (>100 word check). URL validation (SSRF prevention). Project scaffold with uv, ruff, pytest, .env configured.
**Addresses:** URL input, article content + title extraction, error messages on bad URLs
**Avoids:** API key exposure (setup .gitignore before first commit), JS-site empty extraction (add content quality gate from the start), encoding bugs on Vietnamese sites (`response.encoding = response.apparent_encoding`)

### Phase 2: Image Downloader

**Rationale:** Image downloading is independent of LLM and can be built and tested immediately after scraper has a stable interface. Images are a required JSON field; getting this right early means the JSON schema is fully populated before any UI work.
**Delivers:** Downloaded image files organized as `output/images/{date}/{slug}/{index}.jpg`. Validation that downloaded files are non-zero and valid images. Referer header mirroring. Size filtering (skip >3MB). Returns local paths list for JSON assembly.
**Addresses:** Image extraction with local storage
**Avoids:** Silent image download failures (validate each file), hotlink protection (Referer header), path traversal (uuid + basename for filenames), tracking pixel inclusion (minimum size filter)

### Phase 3: LLM Integration and Prompt Engineering

**Rationale:** LLM Client is the most risk-dense phase. Multiple pitfalls cluster here (context truncation, hallucination, diacritics, JSON format drift) and all must be resolved before the pipeline is trustworthy. Build and test with hardcoded article text — no dependency on the scraper being in the loop.
**Delivers:** LiteLLM wrapper supporting OpenAI, Claude, and Ollama. Vietnamese summarization system prompt with grounding constraint. Explicit `num_ctx: 8192` for Ollama. JSON mode enforced. `json_repair` fallback. Temperature 0 default. Vietnamese diacritic quality check. Tested against 10+ articles across cloud and local models.
**Addresses:** Cloud LLM support, Local LLM (Ollama) support, LLM toggle + settings, Vietnamese 100-200 word summarization
**Avoids:** Ollama context truncation (explicit `num_ctx`), hallucination (grounding prompt), diacritic failures (model selection + quality check), JSON format drift (JSON mode + json_repair)

### Phase 4: Orchestrator and JSON Assembly

**Rationale:** Orchestrator composes the three services into a working pipeline. This phase is the integration point — it is where the full scrape-to-JSON flow runs end-to-end for the first time and where integration bugs surface.
**Delivers:** End-to-end pipeline: URL in → `{title, content, images[]}` JSON out. Pydantic schema validation on output. Export only enabled when all three fields present. Error handling per stage (scraper errors, LLM errors, image download non-fatal).
**Addresses:** JSON export in correct format, preview before export
**Avoids:** Raw article text in content field (LLM summary is always content), missing fields in export, unhandled exceptions

### Phase 5: Gradio UI

**Rationale:** UI is built last, after the pipeline is confirmed working end-to-end. Mock the Orchestrator endpoint during UI development if needed, but the pipeline must be stable before wiring up the UI.
**Delivers:** Gradio interface with URL input, LLM provider dropdown, API key settings, summary + image preview card, word count display, JSON export button. Processing step indicators. Clear error state display (EXTRACTION_EMPTY, FETCH_BLOCKED, URL_INVALID). LLM selector locked during processing.
**Addresses:** Summary preview, LLM toggle UI, API key config via UI, processing feedback, error UX
**Avoids:** UI freezing during 30-120s LLM calls (show progress), provider switching losing results (lock during processing), no word count feedback

### Phase 6: Hardening and Fallback Chain

**Rationale:** After the core pipeline is validated with real articles, add robustness features. This phase addresses the P2 features that improve success rate and user experience but are not launch blockers.
**Delivers:** Scraper fallback chain (newspaper4k + og: meta tags). Configurable summary prompt textarea. Image quality filtering with configurable dimension threshold. Summary edit before export.
**Addresses:** Scraper fallback chain, configurable prompt, image quality filtering, summary edit
**Avoids:** Sites unsupported due to single-extractor brittleness

### Phase Ordering Rationale

- Scraper first because it is the foundational dependency; LLM Client and Image Downloader can be built in parallel after scraper has a stable interface.
- LLM integration before Orchestrator because it is the highest-risk phase — prompt engineering and model selection require iteration that should not be mixed with integration work.
- Orchestrator before UI because the UI should be wired to a working pipeline, not built speculatively against a mock.
- Hardening phase last because it improves robustness of an already-working pipeline; doing it earlier adds complexity before the happy path is validated.
- Security baseline (API key handling, URL validation) is in Phase 1 because it must be in place before any git commits.

### Research Flags

Phases likely needing deeper research during planning:

- **Phase 3 (LLM Integration):** Vietnamese-capable local model selection is a moving target. Qwen2.5 7B+ and Llama 4 are current recommendations but model landscape changes fast. Verify available Ollama models and their Vietnamese benchmark scores at planning time.
- **Phase 3 (LLM Integration):** Optimal prompt for Vietnamese news summarization with grounding constraints may need A/B testing during development. Treat prompt as configuration, not code.
- **Phase 2 (Image Downloader):** Hotlink protection behavior varies by Vietnamese news site. May need to add cookie mirroring for specific sites that check session state on image CDN.

Phases with standard patterns (skip additional research):

- **Phase 1 (Scraper):** trafilatura + newspaper4k cascading fallback is a documented, well-tested pattern. Follow the code examples in ARCHITECTURE.md directly.
- **Phase 4 (Orchestrator):** Synchronous pipeline with service composition is standard Python. No novel patterns required.
- **Phase 5 (Gradio UI):** Gradio form components (Textbox, Dropdown, Image, JSON output) are well-documented. No research needed.
- **Phase 6 (Hardening):** All fallback patterns are documented in ARCHITECTURE.md and PITFALLS.md.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | All versions verified against PyPI 2026-04-05; official docs confirmed for each library |
| Features | MEDIUM | Based on competitor analysis and project constraints; no user research — MVP feature set is reasonable but may need adjustment after first real usage |
| Architecture | HIGH | Standard services pattern; synchronous pipeline for single-user tool is well-established; build order is logical and dependency-validated |
| Pitfalls | HIGH | Core pitfalls verified via official docs, GitHub issues, and multiple production sources; Ollama context truncation and Vietnamese diacritic issues confirmed from multiple independent sources |

**Overall confidence:** HIGH

### Gaps to Address

- **Downstream JSON schema:** The exact field names and structure expected by the video pipeline tool should be confirmed before Phase 4. The research assumes `{title, content, images[]}` but this needs verification against the actual consuming tool.
- **Vietnamese news site coverage:** The scraper fallback chain (trafilatura → newspaper4k → og: meta) has not been tested against a list of specific Vietnamese news sites. During Phase 1, test against 5+ Vietnamese sites and document which require Playwright escalation.
- **Ollama model availability:** Model recommendations (Qwen2.5 7B+, Llama 4) assume the user has these pulled locally. At Phase 3, verify what models are actually available and tested for Vietnamese quality.
- **Image empty array handling:** FEATURES.md notes that if all images fail quality filtering, export proceeds with `images: []`. Confirm the downstream video tool handles empty image arrays gracefully — this is an external dependency assumption.

## Sources

### Primary (HIGH confidence)
- trafilatura PyPI + docs (pypi.org/project/trafilatura, trafilatura.readthedocs.io) — version 2.0.0, `bare_extraction()` with `include_images=True`
- LiteLLM PyPI + docs (pypi.org/project/litellm, docs.litellm.ai) — version 1.83.3, Ollama/OpenAI/Anthropic support
- Gradio PyPI (pypi.org/project/gradio) — version 6.11.0
- newspaper4k PyPI (pypi.org/project/newspaper4k) — version 0.9.5
- httpx PyPI (pypi.org/project/httpx) — version 0.28.1
- Ollama context length docs (docs.ollama.com/context-length) — `num_ctx` default behavior confirmed
- OpenAI rate limit handling (cookbook.openai.com/examples/how_to_handle_rate_limits)
- LLM hallucination prevention (machinelearningmastery.com) — grounding prompt patterns

### Secondary (MEDIUM confidence)
- trafilatura vs newspaper4k benchmark (SIGIR F1 0.883) — htdocs.dev comparative analysis
- FastAPI + React in 2025 (joshfinnie.com) — architecture pattern confirmation
- Streamlit vs Gradio 2025 (squadbase.dev) — framework selection rationale
- LLM JSON failure modes (medium.com/@mtdevworks2025) — format drift patterns
- Vietnamese LLM support ranking 2025 (local-ai-zone.github.io) — model selection for Vietnamese
- Anti-bot detection patterns 2026 (earezki.com) — scraping pitfall context
- Character encoding bugs in web scraping (forage.ai) — Windows-1258 handling for Vietnamese sites

### Tertiary (LOW confidence)
- Ollama connection timeout issues (github.com/ollama/ollama/issues/2132) — workarounds, needs validation at implementation time
- json_repair library (github.com/mangiucugna/json_repair) — best-effort JSON recovery; verify API at implementation

---
*Research completed: 2026-04-05*
*Ready for roadmap: yes*
