# Requirements: Auto Writer

**Defined:** 2026-04-05
**Core Value:** Từ 1 link báo, ra được bản tóm tắt tiếng Việt cô đọng + ảnh minh hoạ + JSON output — sẵn sàng đẩy sang pipeline video tự động

## v1 Requirements

### Scraping

- [ ] **SCRP-01**: Hệ thống extract được title bài báo từ URL
- [ ] **SCRP-02**: Hệ thống extract được nội dung chính bài viết (loại bỏ quảng cáo, navigation, sidebar)
- [ ] **SCRP-03**: Hệ thống extract và tải về local các ảnh minh hoạ trong bài
- [ ] **SCRP-04**: Ảnh được lưu trữ có tổ chức theo thư mục (slug từ title/URL)
- [ ] **SCRP-05**: Fallback chain: trafilatura → newspaper4k → BeautifulSoup + og:meta khi source chính fail
- [ ] **SCRP-06**: Hiển thị lỗi rõ ràng khi URL paywall, 404, hoặc JS-heavy không scrape được

### LLM

- [ ] **LLM-01**: Gửi nội dung bài tới LLM cloud (OpenAI/Claude) để tóm tắt tiếng Việt 100-200 từ
- [ ] **LLM-02**: Gửi nội dung bài tới LLM local (Ollama) để tóm tắt tiếng Việt 100-200 từ
- [ ] **LLM-03**: Người dùng chuyển đổi giữa cloud và local LLM trên Web UI
- [ ] **LLM-04**: Người dùng chọn model cụ thể theo provider (gpt-4o, claude-sonnet, llama3...)
- [ ] **LLM-05**: Người dùng tuỳ chỉnh system prompt tóm tắt trên Web UI
- [ ] **LLM-06**: Người dùng nhập và lưu API keys trên Web UI (lưu local, không gửi remote)
- [ ] **LLM-07**: Set num_ctx cho Ollama để tránh truncate context (mặc định ≥ 4096)

### UI

- [ ] **UI-01**: Web UI với ô nhập URL và nút xử lý
- [ ] **UI-02**: Hiển thị tiến trình xử lý: Scraping → Summarizing → Done
- [ ] **UI-03**: Preview kết quả: title + nội dung tóm tắt + ảnh minh hoạ
- [ ] **UI-04**: Cho phép sửa nội dung tóm tắt trước khi export
- [ ] **UI-05**: Panel settings: chọn LLM provider, model, API keys, system prompt

### Export

- [ ] **EXPRT-01**: Xuất JSON với format: `{title, content, images[]}` đúng cho tool video
- [ ] **EXPRT-02**: JSON sử dụng `ensure_ascii=False` để giữ nguyên tiếng Việt
- [ ] **EXPRT-03**: Validate và repair JSON output từ LLM trước khi export

## v2 Requirements

### Enhancement

- **ENH-01**: Batch processing nhiều URL cùng lúc
- **ENH-02**: Image quality filtering (loại icon nhỏ, tracking pixel, ads)
- **ENH-03**: History/recent articles list để re-export không cần re-scrape
- **ENH-04**: Hỗ trợ đa ngôn ngữ output (không chỉ tiếng Việt)

## Out of Scope

| Feature | Reason |
|---------|--------|
| Video creation | Đã có tool riêng — chỉ cần xuất JSON đúng format |
| User authentication | Tool cá nhân, chạy localhost, không cần login |
| Cloud storage/sync | Tool local, người dùng tự quản lý file |
| Streaming LLM output | Summary 100-200 từ — latency gain không đáng để thêm WebSocket/SSE |
| Mobile app | Web UI chạy trên browser là đủ |
| A/B testing models | Over-engineering — người dùng tự so sánh qua toggle |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| SCRP-01 | Phase 1 | Pending |
| SCRP-02 | Phase 1 | Pending |
| SCRP-03 | Phase 1 | Pending |
| SCRP-04 | Phase 1 | Pending |
| SCRP-05 | Phase 1 | Pending |
| SCRP-06 | Phase 1 | Pending |
| LLM-01 | Phase 2 | Pending |
| LLM-02 | Phase 2 | Pending |
| LLM-03 | Phase 2 | Pending |
| LLM-04 | Phase 2 | Pending |
| LLM-05 | Phase 2 | Pending |
| LLM-06 | Phase 2 | Pending |
| LLM-07 | Phase 2 | Pending |
| UI-01 | Phase 4 | Pending |
| UI-02 | Phase 4 | Pending |
| UI-03 | Phase 4 | Pending |
| UI-04 | Phase 4 | Pending |
| UI-05 | Phase 4 | Pending |
| EXPRT-01 | Phase 3 | Pending |
| EXPRT-02 | Phase 3 | Pending |
| EXPRT-03 | Phase 3 | Pending |

**Coverage:**
- v1 requirements: 21 total
- Mapped to phases: 21
- Unmapped: 0 ✓

---
*Requirements defined: 2026-04-05*
*Last updated: 2026-04-05 after roadmap creation*
