<!-- GSD:project-start source:PROJECT.md -->
## Project

**Auto Writer**

Tool tự động tóm tắt tin tức từ link báo. Người dùng paste URL bài báo vào Web UI, hệ thống scrape nội dung + ảnh, đẩy qua LLM để tóm tắt tiếng Việt 100-200 từ, rồi xuất JSON sẵn sàng cho tool tự động làm video có sẵn của người dùng.

**Core Value:** Từ 1 link báo, ra được bản tóm tắt tiếng Việt cô đọng + ảnh minh hoạ + JSON output — sẵn sàng đẩy sang pipeline video tự động mà không cần thao tác thủ công nào thêm.

### Constraints

- **Tech stack**: Python backend — tối ưu cho scraping và LLM integration
- **Output format**: JSON phải tương thích với tool video hiện có (title, content, images[])
- **Tóm tắt**: Luôn tiếng Việt, 100-200 từ, cô đọng đầy đủ ý chính
<!-- GSD:project-end -->

<!-- GSD:stack-start source:research/STACK.md -->
## Technology Stack

## Recommended Stack
### Core Technologies
| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| Python | 3.11+ | Runtime | 3.11 is the LTS sweet spot: faster than 3.10, broadly compatible with all ecosystem libs. Avoid 3.13 — too new for Gradio and LLM SDKs to have mature wheels. |
| Gradio | 6.11.0 | Web UI | Lowest-friction path to a functional form-based UI in pure Python. Handles URL text input, dropdowns for LLM selection, image preview, JSON output display — zero JS/CSS required. Gradio 5+ has SSR for fast loads. For a single-user personal tool, the "demo" mental model is exactly right. |
| trafilatura | 2.0.0 | Article content extraction | Consistently outperforms newspaper4k on text precision benchmarks (SIGIR: 0.883 F1). Supports `include_images=True` via `bare_extraction()` to get image URLs alongside text. Used by HuggingFace, IBM, Microsoft Research. Apache 2.0. |
| LiteLLM | 1.83.3 | Unified LLM interface | Single API across OpenAI, Anthropic Claude, and Ollama local models. Call `litellm.completion(model="gpt-4o", ...)` and swap to `"ollama/llama3"` or `"claude-3-5-sonnet-20241022"` by changing one string. Built-in retry logic, cost tracking. Avoids writing three separate SDK integration paths. |
| httpx | 0.28.1 | HTTP requests (image download) | Handles both sync and async. Used for downloading image URLs extracted by trafilatura. Better timeout control and HTTP/2 support over `requests`. |
### Supporting Libraries
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| newspaper4k | 0.9.5 | Fallback article extractor | Use as fallback when trafilatura fails on a URL. Newspaper4k has better metadata extraction (author, publish_date) but slightly weaker text precision. Import both, try trafilatura first. |
| Pillow | 11.x | Image validation + resizing | Validate downloaded images are real image files (not placeholder SVGs). Resize oversized images before saving to keep disk footprint manageable. |
| lxml | 5.x | HTML parser backend | trafilatura and BeautifulSoup both use lxml as their fast parser backend. Install explicitly — trafilatura pulls it in, but pinning avoids silent fallback to slower html.parser. |
| python-dotenv | 1.x | API key management | Load OPENAI_API_KEY, ANTHROPIC_API_KEY from a `.env` file. Keeps secrets out of code. Used alongside Gradio's runtime settings UI for switching keys without restart. |
| pydantic | 2.x | Output schema validation | Validate the final JSON output matches the required `{title, content, images[]}` format before export. Catches malformed output before it reaches the video pipeline. |
### Development Tools
| Tool | Purpose | Notes |
|------|---------|-------|
| uv | Package manager + virtualenv replacement | 10-100x faster than pip. Replaces pip, venv, pip-tools in one tool. Standard in 2025-2026 Python projects. `uv init`, `uv add litellm`, done. |
| pytest | Test runner | For testing scraper extraction logic and LLM prompt output shape — not the UI. |
| ruff | Linter + formatter | Replaces black + flake8 + isort in one fast Rust-based tool. |
## Installation
# Initialize project with uv
# Core dependencies
# Supporting libraries
# Dev dependencies
## Alternatives Considered
| Recommended | Alternative | When to Use Alternative |
|-------------|-------------|-------------------------|
| Gradio | Streamlit | If you need multi-page app, data dashboards, or session state across many interactions. Overkill for this single-form tool. |
| Gradio | FastAPI + React/Vue | If this becomes a team product needing custom branding, mobile support, or user accounts. Not appropriate for a personal single-user tool. |
| trafilatura | newspaper4k | If metadata (author, publish date) matters more than text quality. trafilatura has better text precision but weaker metadata. Use as primary; newspaper4k as fallback. |
| LiteLLM | Direct OpenAI SDK + Ollama SDK | If you only ever target one provider and want zero abstraction overhead. LiteLLM adds ~50ms overhead per call but eliminates maintaining two separate integration paths. |
| LiteLLM | LangChain | LangChain has massive overhead and complexity for a simple summarization use case. LiteLLM does the multi-provider routing without the abstraction tax. |
| httpx | requests | requests is fine for synchronous use. httpx is preferred because it supports both sync and async from the same client, useful if Gradio's async event loop is leveraged. |
## What NOT to Use
| Avoid | Why | Use Instead |
|-------|-----|-------------|
| newspaper3k (original) | Unmaintained since September 2020. Broken on Python 3.11+, multiple open security issues. | newspaper4k (active fork, 0.9.5 as of Feb 2026) |
| Scrapy | Framework designed for large-scale crawling pipelines. Brings spiders, middlewares, item pipelines — massive overhead for a single-URL-at-a-time tool. | trafilatura + httpx |
| Selenium / Playwright | JS rendering is not needed for the majority of news article URLs. Adds 2-5s cold-start overhead per request, requires browser binary. | trafilatura handles most sites without JS execution. Use Playwright only if a specific site blocks trafilatura repeatedly. |
| LangChain | Designed for agentic multi-step pipelines. Adds ~20 transitive dependencies for what amounts to `litellm.completion()` call. Significant learning curve, brittle version compatibility. | LiteLLM directly |
| pip + venv (manually) | Slower, more boilerplate, requires separate virtualenv activation steps. | uv (handles env creation + package management together) |
## Stack Patterns by Variant
- Add `playwright` as optional dependency
- Use `playwright.sync_api` to render page, extract HTML, then pass HTML string to `trafilatura.extract(html_str)`
- Keep Playwright out of default requirements — most sites don't need it
- Use Gradio `gr.Dropdown` for model selection bound to a `gr.State`
- Pass model name string directly to `litellm.completion(model=selected_model, ...)`
- Store API keys in `.env` but allow UI override via `gr.Textbox(type="password")`
- LiteLLM will raise `litellm.exceptions.APIConnectionError`
- Catch at the UI layer and show a Gradio `gr.Warning` message
- Do not crash the app — cloud LLMs should remain available
## Version Compatibility
| Package | Compatible With | Notes |
|---------|-----------------|-------|
| gradio 6.x | Python 3.10+ | Gradio 5+ dropped Python 3.8/3.9 support. Use Python 3.11 for best compatibility. |
| litellm 1.83.x | openai>=1.0.0 | LiteLLM 1.x requires openai SDK v1.x (not v0.x legacy). `uv add litellm` pulls correct openai version automatically. |
| trafilatura 2.0.0 | lxml>=4.9 | trafilatura 2.0 requires lxml 4.9+. Explicit lxml pin prevents silent install of older versions. |
| newspaper4k 0.9.5 | Python 3.8-3.12 | Python 3.13 support unconfirmed — another reason to stay on Python 3.11. |
| pydantic 2.x | litellm 1.x | LiteLLM internally uses pydantic v2. Do not install pydantic v1 — it will conflict. |
## Sources
- [trafilatura PyPI](https://pypi.org/project/trafilatura/) — version 2.0.0 confirmed, HIGH confidence
- [trafilatura docs](https://trafilatura.readthedocs.io/) — `include_images=True` parameter in `bare_extraction()`, HIGH confidence
- [LiteLLM PyPI](https://pypi.org/project/litellm/) — version 1.83.3 confirmed, HIGH confidence
- [LiteLLM docs](https://docs.litellm.ai/docs/) — Ollama + Anthropic + OpenAI support, HIGH confidence
- [Gradio PyPI](https://pypi.org/project/gradio/) — version 6.11.0 confirmed, HIGH confidence
- [newspaper4k PyPI](https://pypi.org/project/newspaper4k/) — version 0.9.5 (Feb 2026), HIGH confidence
- [httpx PyPI](https://pypi.org/project/httpx/) — version 0.28.1, HIGH confidence
- [Comparative analysis of news crawlers](https://htdocs.dev/posts/comparative-analysis-of-open-source-news-crawlers/) — trafilatura vs newspaper4k benchmark, MEDIUM confidence
- [uv GitHub](https://github.com/astral-sh/uv) — package manager recommendation, HIGH confidence
- [Streamlit vs Gradio 2025](https://www.squadbase.dev/en/blog/streamlit-vs-gradio-in-2025-a-framework-comparison-for-ai-apps) — framework selection rationale, MEDIUM confidence
<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->
## Conventions

Conventions not yet established. Will populate as patterns emerge during development.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->
## Architecture

Architecture not yet mapped. Follow existing patterns found in the codebase.
<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->
## Project Skills

No project skills found. Add skills to any of: `.claude/skills/`, `.agents/skills/`, `.cursor/skills/`, or `.github/skills/` with a `SKILL.md` index file.
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->
## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:
- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->



<!-- GSD:profile-start -->
## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
