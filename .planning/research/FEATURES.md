# Feature Research

**Domain:** News article summarization tool with video pipeline export
**Researched:** 2026-04-05
**Confidence:** MEDIUM — based on competitor analysis, community patterns, and project-specific constraints

## Feature Landscape

### Table Stakes (Users Expect These)

Features the tool must have for the workflow to function at all. Missing these breaks the pipeline.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| URL input field + submit | Entry point of the entire workflow | LOW | Single text input + button; HTML form or React component |
| Article content extraction | Without this, nothing downstream works | MEDIUM | trafilatura outperforms newspaper3k on precision; combine both as fallback |
| Article title extraction | Required JSON field; also used as preview header | LOW | Both trafilatura and newspaper3k extract title reliably |
| Image extraction from article | Required JSON field `images[]`; video tool consumes these | MEDIUM | Handle lazy-load (`data-src`), srcset, og:image as fallback; download + save locally |
| LLM summarization (Vietnamese, 100-200 words) | Core value proposition | MEDIUM | System prompt must specify language, word count, and concise style |
| Summary preview before export | User must validate output before it enters video pipeline; mistakes are expensive downstream | LOW | Render summary text in UI, show images, show title |
| JSON export in correct format | The only integration point with the video tool | LOW | `{title, content, images[]}` — exact field names matter |
| Cloud LLM support (OpenAI / Claude) | Higher quality summaries; user already has API keys | LOW | Standard SDK calls; model selection dropdown |
| Local LLM support (Ollama) | Offline operation; zero API cost | MEDIUM | Ollama REST API at localhost:11434; requires model to be pulled first |
| LLM toggle (cloud vs local) | User switches based on quality need vs cost | LOW | Radio/dropdown in settings panel; persisted in config |
| API key configuration via UI | Tool is personal; user manages own credentials | LOW | Store in local config file (not hardcoded); never send to remote |
| Error feedback on bad URLs | Paywalled / JS-heavy / 404 pages will fail silently otherwise | LOW | Surface scraper error clearly; suggest checking URL |

### Differentiators (Competitive Advantage)

Features that provide value beyond the baseline. Align with the project's core: speed from link to video-ready JSON.

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| Scraper fallback chain | Increases success rate across diverse Vietnamese and international news sources | MEDIUM | Try trafilatura first; fall back to newspaper3k; last resort: raw BeautifulSoup + og: meta tags |
| Configurable summary prompt | User can tune tone, length, or focus without changing code | LOW | Textarea in settings; default provided; sent verbatim as system prompt prefix |
| Model selection per LLM provider | Different models for cost vs quality tradeoff (gpt-4o vs gpt-4o-mini; llama3 vs qwen) | LOW | Dropdown populated from a config list; Ollama models discoverable via `/api/tags` endpoint |
| Image quality filtering | Avoid exporting tiny icons, tracking pixels, or ads as article images | MEDIUM | Filter by minimum dimension (e.g., 400px wide); skip SVG, GIF; prefer og:image as primary |
| Summary edit before export | User can fix a detail without re-running the whole pipeline | LOW | Contenteditable or textarea over the summary preview |
| Processing status feedback | Scraping + LLM can take 5-15s total; silent wait degrades perceived quality | LOW | Step indicators: "Scraping...", "Summarizing...", "Done" |
| Local image storage with organized naming | Images saved as `{slug}/{index}.jpg` makes video tool's file resolution predictable | LOW | Slug derived from URL or title; configurable output path |
| History / recent articles list | Re-export a previous summary without re-scraping | MEDIUM | Store last N results in local JSON log; UI shows list with re-export button |

### Anti-Features (Commonly Requested, Often Problematic)

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| Batch URL processing | "Process 10 links at once" — seems like efficiency | Multiplies scraping failures, LLM timeouts, image storage conflicts; makes debugging hard for v1 | Single-link flow is faster to fix when something goes wrong; add batch only after single-link is stable |
| User authentication / accounts | "Multi-user support" | Tool is explicitly personal; auth adds session management, password storage, security surface | No login; tool runs on localhost or trusted LAN only |
| Automatic language detection and multilingual output | "Summarize in English too" | Prompt complexity increases; Vietnamese-only is the explicit v1 constraint; multilingual dilutes focus | Hardcode Vietnamese in system prompt for v1; add language param in v2 if validated |
| Real-time streaming summary output | "Show tokens as they appear" | Adds WebSocket or SSE complexity; for 100-200 word summaries the latency gain is negligible | Show spinner during generation; display full result when complete |
| Built-in video creation | "End-to-end from link to video" | Video pipeline already exists; re-implementing it duplicates work and creates two maintenance surfaces | Produce JSON that the existing tool consumes; keep boundary clean |
| Cloud storage / remote sync | "Access exports from anywhere" | Scope creep; personal tool running locally; adds S3/GCS credentials, network dependency | Write exports to local disk; user manages their own files |
| Summarization quality scoring / A/B testing | "Automatically pick the best model" | Over-engineering for a personal tool; requires ground truth and evaluation infra | Let user manually compare cloud vs local and choose via toggle |

## Feature Dependencies

```
[URL Input]
    └──requires──> [Article Content Extraction]
                       └──requires──> [LLM Summarization]
                                          └──requires──> [Summary Preview]
                                                             └──requires──> [JSON Export]

[Image Extraction]
    └──requires──> [Article Content Extraction]
    └──feeds──> [JSON Export] (images[] field)
    └──feeds──> [Summary Preview] (visual preview)

[LLM Provider Toggle]
    └──requires──> [Cloud LLM Support]
    └──requires──> [Local LLM Support (Ollama)]

[Configurable Summary Prompt]
    └──enhances──> [LLM Summarization]

[Scraper Fallback Chain]
    └──enhances──> [Article Content Extraction]

[Image Quality Filtering]
    └──enhances──> [Image Extraction]

[Summary Edit]
    └──requires──> [Summary Preview]
    └──feeds──> [JSON Export] (user-edited content)

[History / Recent Articles]
    └──requires──> [JSON Export] (output must be logged)
    └──conflicts──> [v1 Batch Processing] (history assumes single-result review)
```

### Dependency Notes

- **Content extraction requires URL input:** Obvious, but scraper must receive a clean URL; validate input before dispatch.
- **JSON export requires all three fields:** title (from scraper), content (from LLM), images[] (from scraper + local storage). Export button should be disabled until all three are present.
- **Summary edit requires preview:** The edit textarea replaces or overlays the preview; cannot skip preview step.
- **Ollama requires local model pulled:** The UI should check `/api/tags` and warn if no model is available rather than failing silently at generation time.
- **Image quality filtering enhances but does not block extraction:** If all images fail the quality filter, export still proceeds with `images: []`; the video tool must handle empty image arrays gracefully (this is a downstream constraint to verify).

## MVP Definition

### Launch With (v1)

Minimum to close the link → video JSON loop without manual steps.

- [ ] URL input + submit button — entry point
- [ ] Article content + title extraction (trafilatura primary) — core scraping
- [ ] Image extraction with local storage — required JSON field
- [ ] LLM summarization in Vietnamese 100-200 words — core value
- [ ] Cloud LLM (OpenAI) support — baseline quality
- [ ] Local LLM (Ollama) support — offline / cost-free option
- [ ] LLM toggle + basic settings (API key, model) — user control
- [ ] Summary + image preview before export — catch errors before they hit video pipeline
- [ ] JSON export `{title, content, images[]}` — integration output
- [ ] Clear error messages for scraping failures — prevent silent bad output

### Add After Validation (v1.x)

Add when v1 loop is working and user has processed 10+ articles.

- [ ] Scraper fallback chain (newspaper3k + og: meta fallback) — trigger: user hits scraping failures on specific sites
- [ ] Configurable summary prompt textarea — trigger: user wants different tone or focus
- [ ] Image quality filtering (size threshold) — trigger: user gets bad images in video output
- [ ] Summary edit before export — trigger: user manually editing JSON after export

### Future Consideration (v2+)

Defer until core pipeline is validated and regularly used.

- [ ] History / recent articles list — defer: adds storage layer; not needed until user has a backlog of articles to revisit
- [ ] Model selection per provider — defer: start with one default model per provider; expand when user has a clear preference pattern
- [ ] Processing step status indicators — defer: acceptable as polish once v1 is stable; not a blocker

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| URL input + content extraction | HIGH | LOW | P1 |
| Vietnamese LLM summarization | HIGH | MEDIUM | P1 |
| JSON export (correct format) | HIGH | LOW | P1 |
| Image extraction + local storage | HIGH | MEDIUM | P1 |
| Cloud LLM (OpenAI/Claude) | HIGH | LOW | P1 |
| Local LLM (Ollama) | HIGH | MEDIUM | P1 |
| LLM toggle + settings UI | HIGH | LOW | P1 |
| Summary preview | HIGH | LOW | P1 |
| Error feedback on bad URLs | MEDIUM | LOW | P1 |
| Scraper fallback chain | MEDIUM | MEDIUM | P2 |
| Configurable prompt | MEDIUM | LOW | P2 |
| Image quality filtering | MEDIUM | MEDIUM | P2 |
| Summary edit before export | MEDIUM | LOW | P2 |
| Processing status indicators | LOW | LOW | P2 |
| History / recent articles | LOW | MEDIUM | P3 |
| Model selection dropdown | LOW | LOW | P3 |

**Priority key:**
- P1: Must have for launch
- P2: Should have, add when possible
- P3: Nice to have, future consideration

## Competitor Feature Analysis

| Feature | TLDR This | QuillBot Summarizer | Recapio | Our Approach |
|---------|-----------|---------------------|---------|--------------|
| URL input | Yes | Yes | Yes | Yes — primary input method |
| Content extraction | Yes | Manual paste only | Yes | Yes — auto scrape via trafilatura |
| Image handling | No | No | No | Yes — extracted, downloaded, included in export |
| Vietnamese output | Partial (translation) | No | No | Yes — native Vietnamese prompt; not translation |
| Export to JSON | No | No | No | Yes — explicit video pipeline format |
| Cloud LLM choice | Fixed (proprietary) | Fixed (proprietary) | GPT-4 option | Yes — OpenAI, Claude selectable |
| Local/offline LLM | No | No | No | Yes — Ollama integration |
| Summary edit | No | Yes | No | Yes — before export |
| Pipeline integration | None | None | None | JSON format matched to existing video tool |

**Key differentiation for this project:** No existing public tool combines URL scraping + image download + Vietnamese-language LLM summarization + structured JSON export for a downstream video pipeline. The value is in the integration, not the summarization quality alone.

## Sources

- [Best AI Article Summarizer Tools In 2026 — newsdata.io](https://newsdata.io/blog/ai-article-summarizer-tools/)
- [9 Best AI Summarizer Tools in 2026 — Lindy](https://www.lindy.ai/blog/best-ai-summarizer)
- [Best AI Summarizer Tools for 2026 — Cybernews](https://cybernews.com/ai-tools/best-ai-summarizer/)
- [Scraping Web Page Content: Trafilatura, Readability, Newspaper3k — JustToThePoint](https://www.justtothepoint.com/code/scrape/)
- [Trafilatura evaluation docs](https://trafilatura.readthedocs.io/en/latest/evaluation.html)
- [Newspaper3k scraping guide — ScraperAPI](https://www.scraperapi.com/blog/python-newspaper3k/)
- [Ultimate Guide: Best Open Source LLM For Vietnamese In 2026 — SiliconFlow](https://www.siliconflow.com/articles/en/best-open-source-LLM-for-Vietnamese)
- [Complete Guide to Running LLMs Locally with Ollama 2026 — n1n.ai](https://explore.n1n.ai/blog/guide-to-running-local-llms-with-ollama-2026-03-31)
- [How to Scrape Images from Any Website — Zyte](https://www.zyte.com/learn/how-to-scrape-images-from-any-website-a-complete-guide/)
- [LLM Summarization of Large Documents — Belitsoft](https://belitsoft.com/llm-summarization)

---
*Feature research for: news article summarization tool with video pipeline export*
*Researched: 2026-04-05*
