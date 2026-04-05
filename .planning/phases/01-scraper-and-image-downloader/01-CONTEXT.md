# Phase 1: Scraper and Image Downloader - Context

**Gathered:** 2026-04-05
**Status:** Ready for planning
**Mode:** Auto-generated (infrastructure phase — discuss skipped)

<domain>
## Phase Boundary

Given a news article URL, the system reliably extracts title, body text, and downloads images to local storage. This covers SCRP-01 through SCRP-06: title extraction, content extraction, image download, organized storage, fallback chain, and error feedback.

</domain>

<decisions>
## Implementation Decisions

### Claude's Discretion
All implementation choices are at Claude's discretion — pure infrastructure phase. Use ROADMAP phase goal, success criteria, and research findings (STACK.md, PITFALLS.md) to guide decisions.

Key research findings to incorporate:
- Use trafilatura as primary extractor, newspaper4k as fallback, og:meta as last resort
- Use httpx for async HTTP requests and image downloads
- Use slugify for organized image storage paths
- Minimum content length check before accepting extraction results
- Handle lazy-loaded images (data-src, srcset attributes)

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- Greenfield project — no existing code to reuse

### Established Patterns
- Python project using uv package manager (from research STACK.md)
- Project structure to be established in this phase

### Integration Points
- Scraper output feeds into Phase 2 (LLM Integration) and Phase 3 (Orchestrator)
- Image paths feed into Phase 3 JSON export

</code_context>

<specifics>
## Specific Ideas

No specific requirements — infrastructure phase. Refer to ROADMAP phase description and success criteria.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>
