# Phase 2: LLM Integration - Context

**Gathered:** 2026-04-05
**Status:** Ready for planning
**Mode:** Auto-generated (autonomous mode)

<domain>
## Phase Boundary

Article text can be summarized in Vietnamese (100-200 words) using either a cloud or local LLM, with configurable provider, model, and prompt. Uses LiteLLM as unified interface. Covers LLM-01 through LLM-07.

</domain>

<decisions>
## Implementation Decisions

### Claude's Discretion
All implementation choices are at Claude's discretion. Key research findings:
- LiteLLM as single abstraction for OpenAI, Claude, and Ollama
- Set num_ctx >= 4096 for Ollama to avoid silent truncation
- Vietnamese diacritics quality depends on model size (7B+ recommended)
- System prompt must specify Vietnamese, 100-200 words, no hallucination

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- src/errors.py — ScrapeError, ErrorCode (may extend for LLM errors)
- src/scraper.py — scrape_article() returns {"title", "text", "image_urls"}

### Integration Points
- Receives text from scraper output
- Feeds into Phase 3 orchestrator

</code_context>

<specifics>
## Specific Ideas

No specific requirements beyond ROADMAP success criteria.

</specifics>

<deferred>
## Deferred Ideas

None.

</deferred>
