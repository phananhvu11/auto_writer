# Project Retrospective

*A living document updated after each milestone. Lessons feed forward into future planning.*

## Milestone: v1.0 — MVP

**Shipped:** 2026-04-11
**Phases:** 4 | **Plans:** 2 (tracked) | **Commits:** 14

### What Was Built
- 3-tier article scraper with SSRF protection (trafilatura -> newspaper4k -> og:meta)
- Multi-provider LLM summarizer (OpenAI, Anthropic, Ollama, DashScope/Qwen)
- Pipeline orchestrator with JSON export
- Custom dark editorial Web UI (FastAPI + vanilla JS)
- Video creation pipeline: FFmpeg + KenBurns + smart crop + Vbee TTS
- Test suite: 6 files, 717 LOC

### What Worked
- Rapid iteration: 4 phases shipped in 3 days
- Replacing Gradio with FastAPI early — avoided sunk cost on limited framework
- LiteLLM abstraction paid off immediately when adding DashScope/Qwen
- trafilatura as primary extractor — reliable across Vietnamese and international news sites

### What Was Inefficient
- GSD planning artifacts not maintained during execution — all 21 requirements show "Pending" despite being complete
- No SUMMARY.md files created — lost structured documentation of what was built per phase
- Video pipeline scope crept significantly (originally out of scope) without updating roadmap
- batch.py written with imports from non-existent module — dead code shipped

### Patterns Established
- FastAPI + vanilla JS for personal tools (no framework overhead)
- Config persistence via config.json (not .env for runtime settings)
- FFmpeg filter graph construction pattern for video rendering
- Smart crop with OpenCV cascade classifiers + smartcrop fallback

### Key Lessons
1. When building fast, commit to either GSD tracking OR freeform — mixing creates stale artifacts that mislead future planning
2. Video pipeline was the right call despite being "out of scope" — the core value shifted from "JSON export" to "full video pipeline"
3. DashScope/Qwen is a viable cost-effective alternative to OpenAI for Vietnamese content

### Cost Observations
- Model mix: Mostly direct implementation, minimal AI-assisted planning
- Sessions: ~3-4 sessions over 3 days
- Notable: Fast execution but documentation debt accumulated

---

## Cross-Milestone Trends

### Process Evolution

| Milestone | Sessions | Phases | Key Change |
|-----------|----------|--------|------------|
| v1.0 | ~4 | 4 | Rapid build, planning artifacts not maintained |

### Cumulative Quality

| Milestone | Tests | Coverage | Zero-Dep Additions |
|-----------|-------|----------|-------------------|
| v1.0 | 22 | Core pipeline | 5 (video/, config, errors) |

### Top Lessons (Verified Across Milestones)

1. Keep planning artifacts in sync or skip them entirely — stale artifacts are worse than none
