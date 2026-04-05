# Auto Writer

## What This Is

Tool tự động tóm tắt tin tức từ link báo. Người dùng paste URL bài báo vào Web UI, hệ thống scrape nội dung + ảnh, đẩy qua LLM để tóm tắt tiếng Việt 100-200 từ, rồi xuất JSON sẵn sàng cho tool tự động làm video có sẵn của người dùng.

## Core Value

Từ 1 link báo, ra được bản tóm tắt tiếng Việt cô đọng + ảnh minh hoạ + JSON output — sẵn sàng đẩy sang pipeline video tự động mà không cần thao tác thủ công nào thêm.

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] Người dùng paste URL bài báo vào Web UI và bấm xử lý
- [ ] Hệ thống scrape được title, nội dung bài viết, và ảnh minh hoạ từ URL
- [ ] Ảnh minh hoạ được tải về local và lưu trữ có tổ chức
- [ ] Nội dung bài được gửi tới LLM để tóm tắt tiếng Việt 100-200 từ
- [ ] Hỗ trợ cả LLM cloud (OpenAI/Claude) và local (Ollama)
- [ ] Người dùng chuyển đổi giữa cloud/local LLM ngay trên Web UI
- [ ] Cấu hình API keys và model settings trên Web UI
- [ ] Xuất JSON với 3 trường: title, content (cho TTS), images[] — đúng format tool video cần
- [ ] Web UI hiển thị kết quả tóm tắt và cho phép xem trước trước khi xuất

### Out of Scope

- Batch processing nhiều link cùng lúc — chỉ cần 1 link/lần cho v1
- Tool làm video — đã có sẵn, chỉ cần xuất JSON đúng format
- Đa ngôn ngữ output — v1 luôn tóm tắt tiếng Việt
- Mobile app — Web UI là đủ
- User authentication — tool cá nhân, không cần login

## Context

- Người dùng đã có sẵn tool tự động làm video nhận input: title, nội dung TTS, ảnh kiểu Ken Burns
- Tool này là mắt xích đầu trong pipeline: link báo → tóm tắt → video
- Cần hoạt động với nhiều nguồn báo khác nhau (báo Việt Nam và quốc tế)
- LLM local (Ollama) cho phép chạy offline và không tốn phí API
- LLM cloud cho chất lượng tóm tắt cao hơn khi cần

## Constraints

- **Tech stack**: Python backend — tối ưu cho scraping và LLM integration
- **Output format**: JSON phải tương thích với tool video hiện có (title, content, images[])
- **Tóm tắt**: Luôn tiếng Việt, 100-200 từ, cô đọng đầy đủ ý chính

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Python backend | Hệ sinh thái scraping/NLP mạnh (trafilatura, newspaper3k), nhiều SDK cho LLM | — Pending |
| Web UI (không CLI) | Người dùng muốn giao diện trực quan để paste link và quản lý LLM settings | — Pending |
| Hỗ trợ cả cloud + local LLM | Chưa biết model nào đáp ứng tốt nhất, cần linh hoạt chuyển đổi | — Pending |
| Xử lý 1 link/lần | Đơn giản cho v1, đủ dùng cho workflow hiện tại | — Pending |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-04-05 after initialization*
