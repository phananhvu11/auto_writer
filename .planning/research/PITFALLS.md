# Pitfalls Research

**Domain:** News scraping + LLM summarization (Vietnamese output) + image download + JSON export
**Researched:** 2026-04-05
**Confidence:** HIGH (core pitfalls verified via official docs, GitHub issues, and multiple production sources)

---

## Critical Pitfalls

### Pitfall 1: Ollama Silent Context Truncation

**What goes wrong:**
Ollama defaults to 2048 tokens context window regardless of what the underlying model supports (e.g., Llama 3.1 supports 128k but defaults to 2048 in Ollama). Long news articles are silently chopped — the model never sees the beginning of the article, so the summary reflects only the tail of the content. No error is raised. The output looks correct but is fundamentally wrong.

**Why it happens:**
Developers assume Ollama uses the model's full native context window. The gap between model capability (128k) and Ollama default (2048–4096 tokens) is never documented prominently in the happy-path setup guide. The API returns 200 OK regardless.

**How to avoid:**
Explicitly set `num_ctx` in every Ollama request. Calculate article token length before sending and either chunk the article or reject it if above a safe threshold. A 500-word Vietnamese news article is roughly 700–900 tokens; most articles are safe at `num_ctx: 8192` but long-form investigative pieces can exceed 4000 tokens easily.

```python
# Always pass num_ctx explicitly
response = ollama.chat(
    model="llama3.1",
    options={"num_ctx": 8192},
    messages=[...]
)
```

**Warning signs:**
- Summaries consistently describe only the conclusion or final paragraphs
- Summaries for long articles (>800 words) are noticeably weaker than short ones
- No errors, just subtly wrong output

**Phase to address:** Scraping + LLM integration phase (before any prompt tuning)

---

### Pitfall 2: JavaScript-Rendered News Sites Returning Empty Content

**What goes wrong:**
trafilatura and newspaper3k work on static HTML. Many modern Vietnamese news sites (and all major international outlets) render article body via JavaScript. The scraper fetches the HTML shell, trafilatura finds no article body, and either returns `None` or returns navigation/footer boilerplate as the article content.

**Why it happens:**
The tools are designed for static article pages. The assumption that "URL points to article = static HTML" is false for roughly 30–40% of modern news sites. The failure mode is especially bad because the tool returns _something_ — it doesn't raise an exception — so the LLM receives garbage input and generates a garbage summary.

**How to avoid:**
Add a content quality gate after extraction: if extracted text is under 100 words, flag as likely extraction failure and escalate to Playwright-based rendering. Do not silently pass short content to the LLM.

```python
text = trafilatura.extract(html)
if not text or len(text.split()) < 100:
    # escalate to playwright or return extraction error
    raise ContentExtractionError("Insufficient content extracted")
```

For v1, document which site categories require Playwright (SPAs, sites with heavy JS) so the user knows the scope.

**Warning signs:**
- Extracted text is navigation links, cookie banners, or "Read more" fragments
- Extracted text under 150 words for a news article
- Title extracted correctly but body is empty

**Phase to address:** Scraping phase, during initial multi-site testing

---

### Pitfall 3: LLM Generating Fabricated Facts in Summaries

**What goes wrong:**
The LLM adds details not present in the source article — names, statistics, dates, outcomes. This is "hallucination on grounded content": the model was given the article but still interpolates from its training data. For a news pipeline feeding a video TTS, fabricated facts become spoken misinformation.

**Why it happens:**
Summarization prompts that say "summarize this article" without grounding constraints invite the model to fill gaps. Local models (smaller quantized Ollama models) are more prone to this than GPT-4 or Claude. Higher temperature amplifies it.

**How to avoid:**
The prompt must explicitly forbid adding information not in the source. Use temperature 0 or 0.1. For cloud models, use the structured outputs / JSON mode to constrain format while using a grounding instruction.

```
System: Bạn là trợ lý tóm tắt tin tức. Chỉ sử dụng thông tin từ bài báo được cung cấp.
Không thêm thông tin, ý kiến, hay sự kiện nào không có trong bài gốc.
```

Test by comparing key proper nouns and numbers in the source vs. the summary.

**Warning signs:**
- Summary contains numbers or names not in the source article
- Summary makes definitive claims while source article uses hedged language
- Summary is longer or more detailed than expected from the source

**Phase to address:** LLM integration phase, specifically prompt engineering and model selection testing

---

### Pitfall 4: Vietnamese Diacritics Lost or Mangled by Local Models

**What goes wrong:**
Smaller quantized Ollama models (3B–7B at Q4 or Q3 quantization) inconsistently generate Vietnamese tone marks. Output drifts between correctly accented text (`đây là bài báo`), partially accented text (`day la bai bao`), or worst-case, completely Latin-ASCII fallback with no diacritics. Since this output goes to TTS for video, mispronunciation becomes a hard blocker.

**Why it happens:**
Vietnamese tokenization is underrepresented in smaller models. Aggressive quantization (Q3/Q4) disproportionately degrades low-frequency token quality — and Vietnamese diacritic combinations are lower frequency in most training corpora. Models trained without explicit Vietnamese fine-tuning have inconsistent behavior.

**How to avoid:**
Use models with documented Vietnamese support: Qwen2.5 7B+, Llama 4, or any Vietnamese-finetuned model. Test at Q6_K or Q8_0 quantization minimum for Vietnamese tasks. Use cloud LLM (GPT-4o, Claude) as the quality baseline and test local models against that baseline before shipping. Add a post-processing check: if output contains >5% ASCII-only word-tokens in Vietnamese output, flag as quality failure.

**Warning signs:**
- Summary output looks like "day la tin tuc ve..." instead of "đây là tin tức về..."
- Inconsistent diacritic use within the same sentence
- Model works for English but output quality degrades sharply for Vietnamese prompts

**Phase to address:** LLM integration phase, model selection and quality evaluation

---

### Pitfall 5: Image Download Failures Treated as Silent Success

**What goes wrong:**
Image URLs scraped from news articles frequently fail: hotlink protection returns a 403, CDN URL expires, image is lazy-loaded from a data-URI, or the URL is relative and not resolved correctly. The tool reports "images downloaded" but the `images[]` array in JSON contains empty paths or broken URLs. The downstream video pipeline then fails silently or crashes.

**Why it happens:**
Image URLs in news HTML are unreliable sources. Article images may be behind the same CDN anti-hotlink rules that protect article content. The scraper gets the URL but not the bytes.

**How to avoid:**
After each image download, verify the file exists on disk AND is non-zero bytes AND is a valid image format (check magic bytes or use `PIL.Image.open()`). If an image fails, log it clearly but do NOT include it in `images[]`. Send a `Referer` header matching the article URL when downloading images (hotlink protection often checks this). Respect cookies from the article page session.

```python
headers = {"Referer": article_url, "User-Agent": "..."}
response = requests.get(image_url, headers=headers, timeout=10)
if response.status_code == 200 and len(response.content) > 1000:
    # write and verify
```

**Warning signs:**
- Downloaded images are 0 bytes or 1x1 pixel tracking images
- HTTP 403 on image fetch but 200 on article fetch
- `images[]` in JSON has paths to files that do not exist

**Phase to address:** Image download phase

---

### Pitfall 6: JSON Output Breaking Due to LLM Format Drift

**What goes wrong:**
The LLM is asked to return a JSON object with `title`, `content`, `images[]`. It returns JSON wrapped in markdown code fences (` ```json\n{...}\n``` `), JSON with trailing commas, JSON with unescaped quotes in the Vietnamese content field, or no JSON at all if the model decides to respond conversationally. The downstream video pipeline receives unparseable input.

**Why it happens:**
LLMs are trained on text that contains JSON examples inside code blocks. Without hard constraints, they reproduce what they saw most — JSON in markdown. Local models are less reliable at strict format adherence than cloud models. High temperature increases format drift.

**How to avoid:**
Use OpenAI's structured outputs / JSON mode for cloud calls — this enforces valid JSON at the decoding level. For Ollama, use `format: "json"` in the request options (supported from Ollama 0.1.9+). Always wrap JSON parsing in a try/except and apply `json_repair` as a fallback before raising an error. Never trust raw LLM output as valid JSON.

```python
import json_repair

raw = llm_response_text
try:
    result = json.loads(raw)
except json.JSONDecodeError:
    result = json_repair.loads(raw)  # best-effort recovery
```

**Warning signs:**
- JSON parse errors in production
- Output starts with ` ```json ` or "Here is the JSON:"
- Vietnamese content field contains unescaped quote characters

**Phase to address:** LLM integration phase, JSON output design

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Hardcode model name in config | Faster to ship | Every model change requires code change | Never — use config file from day one |
| Skip content quality gate (min words check) | Simpler code | LLM silently summarizes garbage extraction; bad summaries never detected | Never |
| Use `requests` only, skip Playwright | No extra dependency | ~30-40% of modern news sites return empty content | Acceptable in MVP if documented; add Playwright in v1.1 |
| Trust LLM to always return valid JSON | Simpler parsing code | Pipeline crashes on any format drift; 1-in-20 requests will fail in production | Never |
| Store images by URL hash only | Simple naming | No way to trace which article an image belongs to; hard to debug broken pipelines | Never — include article domain + date in path |
| Ignore Ollama `num_ctx` setting | Works for short articles | Silently wrong summaries for any article over ~300 words | Never |

---

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| Ollama Python SDK | Not setting `num_ctx`, using default 2048 tokens | Always pass `options={"num_ctx": 8192}` (or higher) explicitly |
| Ollama Python SDK | No timeout — requests hang indefinitely for large models | Set `httpx` client timeout or wrap in `asyncio.wait_for` |
| OpenAI API | Not handling `429 Too Many Requests` | Implement exponential backoff with jitter using `tenacity` library |
| OpenAI API | Not using `response_format={"type": "json_object"}` | Always use JSON mode for structured output; never prompt-only JSON requests |
| trafilatura | Calling `extract(url)` instead of `extract(html)` | Fetch HTML separately with proper headers/session, then pass HTML string to extract |
| Image download | No `Referer` header, triggering hotlink protection | Mirror the session headers from the article request when downloading images |
| Vietnamese news sites | `requests` auto-detecting wrong encoding for Windows-1258 pages | Always set `response.encoding = response.apparent_encoding` before reading `.text` |
| JSON output | Saving `json.dumps(data)` without `ensure_ascii=False` | Always use `json.dumps(data, ensure_ascii=False, indent=2)` for Vietnamese text |

---

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| Synchronous Ollama call blocks UI | UI freezes during LLM processing (30–120s for local models) | Run LLM call in background task; show progress spinner in Web UI | From first use with local models |
| No request timeout on image downloads | One slow CDN stalls the whole pipeline | Set `timeout=10` on every `requests.get()` call | First time hitting a slow CDN |
| Loading full model for every request | First request after idle takes 30–60s (Ollama cold start) | Set `OLLAMA_KEEP_ALIVE=30m` to keep model hot | After any idle period |
| Downloading high-res images (5-10MB each) | Slow pipeline, large disk usage for a personal tool | Limit image download size (e.g., skip if >3MB) or resize after download | After accumulating 50+ articles |

---

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| Storing OpenAI/Claude API keys in source code or config files committed to git | Key leaked, unauthorized charges | Store in `.env` file, add `.env` to `.gitignore`, load via `python-dotenv` |
| Passing arbitrary user-supplied URLs directly to `requests.get()` without validation | SSRF: tool used to probe internal network, local services | Validate URL scheme is `http/https`, block private IP ranges (192.168.x.x, 10.x.x.x, 127.x.x.x) |
| Saving images to paths derived from scraped URL without sanitization | Path traversal if URL contains `../../etc/passwd` segments | Use `os.path.basename()` + `uuid` for filenames, never construct paths from URL components directly |

---

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| No progress feedback during 30–120s LLM processing | User clicks "Process" multiple times thinking it stalled | Show streaming output or a progress indicator with elapsed time and current step (Scraping / Summarizing / Downloading images) |
| Generic error message on extraction failure | User does not know if the URL is wrong, site is blocked, or content is empty | Return specific error state: `EXTRACTION_EMPTY`, `FETCH_BLOCKED`, `URL_INVALID` with human-readable Vietnamese explanation |
| Showing raw JSON output only | User cannot verify summary quality before export | Preview title + content + thumbnail in a readable card before offering JSON download |
| Switching LLM provider loses in-progress result | User changes from Cloud to Local, re-runs, gets different summary | Lock the LLM selector while processing; only allow switching between article submissions |
| No word count display on summary | User cannot verify 100–200 word requirement is met | Show live word count on the summary preview panel |

---

## "Looks Done But Isn't" Checklist

- [ ] **Content extraction:** Verify output word count > 100 words; short extractions = silent failure, not valid input for LLM
- [ ] **Ollama context window:** Confirm `num_ctx` is explicitly set in every request, not relying on defaults
- [ ] **Vietnamese output:** Spot-check 5 articles from different sources — count diacritic errors; model may pass English tests but fail Vietnamese
- [ ] **Image files:** Confirm downloaded images are >1KB and open correctly as images, not 1x1 tracking pixels or HTML error pages saved as .jpg
- [ ] **JSON encoding:** Open the exported JSON in a text editor and verify Vietnamese characters display correctly (not `\u0111\u1ea1y`)
- [ ] **JSON structure:** Validate exported JSON matches the exact schema the downstream video tool expects (field names, array structure)
- [ ] **Error handling:** Test with a paywalled URL, a 404 URL, and a JavaScript-heavy SPA — confirm errors are handled gracefully, not unhandled exceptions
- [ ] **API key handling:** Confirm switching from Cloud to Local LLM works without restarting the server; confirm missing API key shows a clear error, not a 500

---

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| Context truncation discovered in production | MEDIUM | Add `num_ctx` parameter and re-run affected articles; no data loss, just reprocessing |
| LLM hallucination in published videos | HIGH | Add grounding constraint to prompt, rebuild affected summaries; no automated detection — requires manual review |
| Image download failures at scale | LOW | Re-run image download step only (if designed as separate step); add Referer header fix |
| JSON parse failures in video pipeline | MEDIUM | Add `json_repair` fallback; backfill affected JSON exports; test new parser against historical outputs |
| Vietnamese diacritic failures from model | MEDIUM | Switch model (e.g., from llama3 to qwen2.5) or switch to cloud LLM; re-run affected articles |

---

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| Ollama silent context truncation | Phase: LLM Integration | Test with 1000+ word article and verify summary covers intro, not just conclusion |
| JS-rendered sites returning empty | Phase: Scraping | Test extraction on 5+ Vietnamese news sites and 3+ international sites; log word counts |
| LLM hallucination of facts | Phase: LLM Integration (prompt engineering) | Compare proper nouns and numbers in source vs. summary for 10 test articles |
| Vietnamese diacritic errors | Phase: LLM Integration (model selection) | Run 10 Vietnamese article summaries; count unaccented words; threshold <2% errors |
| Image download silent failures | Phase: Image download | Assert all items in `images[]` resolve to valid, non-zero files after download |
| JSON format drift | Phase: LLM Integration (output schema) | Feed 20 raw LLM responses through the JSON parser; zero failures required |
| Vietnamese encoding in JSON export | Phase: JSON export | Open JSON in text editor and grep for `\u` escape sequences in content field |
| API key exposure | Phase: Project setup (before any git commit) | Check `.gitignore` before first commit; run `git log --all` to confirm no keys committed |

---

## Sources

- Ollama context length defaults and configuration: https://docs.ollama.com/context-length
- Ollama connection and timeout issues: https://github.com/ollama/ollama/issues/2132 and https://markaicode.com/troubleshooting-ollama-connection-timeouts-network-optimization/
- trafilatura troubleshooting and JS rendering limitations: https://trafilatura.readthedocs.io/en/latest/troubleshooting.html
- newspaper3k common problems: https://glinteco.com/en/post/common-problems-with-newspaper3k-and-how-to-overcome-them/
- LLM JSON failure modes: https://medium.com/@mtdevworks2025/5-ways-llms-break-json-and-how-to-fix-them-f67fd8be5ba2
- json_repair library: https://github.com/mangiucugna/json_repair
- OpenAI rate limit handling: https://cookbook.openai.com/examples/how_to_handle_rate_limits
- LLM hallucination prevention: https://machinelearningmastery.com/7-prompt-engineering-tricks-to-mitigate-hallucinations-in-llms/
- Vietnamese LLM multilingual support: https://local-ai-zone.github.io/guides/best-ai-multilingual-models-ultimate-ranking-2025.html
- Web scraping legal landscape 2026: https://use-apify.com/blog/web-scraping-legal-landscape-2026
- Anti-bot detection and scraping pitfalls: https://earezki.com/ai-news/2026-03-18-i-built-34-web-scrapers-heres-what-i-learned-about-anti-bot-detection/
- Encoding issues in web scraping: https://forage.ai/blog/character-encoding-bugs-web-scraping-guide/
- Image scraping pitfalls: https://substack.thewebscraping.club/p/avoid-copyright-violations-scraping

---
*Pitfalls research for: News scraping + LLM summarization (Vietnamese output) + image download + JSON export*
*Researched: 2026-04-05*
