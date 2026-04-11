# Auto Writer

## What This Is

Tool tự động tóm tắt tin tức từ link báo và tạo video. Người dùng paste URL bài báo vào Web UI, hệ thống scrape nội dung + ảnh, đẩy qua LLM để tóm tắt tiếng Việt, rồi tạo video TikTok/YouTube với hiệu ứng KenBurns, overlay, watermark, và TTS tiếng Việt.

## Core Value

Từ 1 link báo, ra được bản tóm tắt tiếng Việt cô đọng + ảnh minh hoạ + video hoàn chỉnh — pipeline tự động end-to-end không cần thao tác thủ công.

## Requirements

### Validated

- ✓ Scrape title, nội dung, ảnh từ URL với fallback chain — v1.0
- ✓ Tóm tắt tiếng Việt 100-200 từ qua cloud/local LLM — v1.0
- ✓ Chuyển đổi cloud/local LLM trên Web UI — v1.0
- ✓ Cấu hình API keys, model, system prompt trên UI — v1.0
- ✓ Xuất JSON {title, content, images[]} đúng format — v1.0
- ✓ Web UI preview + edit trước khi export — v1.0
- ✓ Video creation với KenBurns, overlay, TTS — v1.0 (bonus)

### Active

- [ ] Batch processing nhiều URL cùng lúc
- [ ] Image quality filtering tốt hơn (loại tracking pixel, ads)
- [ ] History/recent articles list
- [ ] Video template presets
- [ ] Cải thiện smart crop accuracy
- [ ] Video rendering tests

### Out of Scope

- Đa ngôn ngữ output — v1 luôn tiếng Việt
- Mobile app — Web UI là đủ
- User authentication — tool cá nhân
- Cloud storage/sync — tool local

## Context

Shipped v1.0 với ~4,200 LOC (2,873 Python + 1,783 HTML/JS).
Tech stack: FastAPI, trafilatura, LiteLLM, FFmpeg, Vbee TTS.
Video pipeline là extension tự nhiên của summarizer — từ "tóm tắt tin" thành "tạo video tin tức".
Hiện dùng DashScope/Qwen3.5 làm LLM chính, Vbee cho Vietnamese TTS.

## Constraints

- **Tech stack**: Python backend + vanilla JS frontend
- **Output format**: JSON tương thích pipeline video (title, content, images[])
- **Tóm tắt**: Luôn tiếng Việt, cô đọng đầy đủ ý chính
- **Video**: FFmpeg-based, hỗ trợ TikTok (1080x1920) và YouTube (1920x1080)

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Python backend | Hệ sinh thái scraping/NLP mạnh | ✓ Good |
| FastAPI thay Gradio | Gradio quá giới hạn cho custom UI, cần control tốt hơn | ✓ Good |
| LiteLLM multi-provider | Tránh per-provider branching, dễ thêm provider mới | ✓ Good |
| trafilatura primary | SIGIR F1 0.883, outperforms newspaper4k | ✓ Good |
| DashScope/Qwen | Chi phí thấp, chất lượng Vietnamese tốt | ✓ Good |
| Vbee TTS | Vietnamese voice quality cao, API đơn giản | ✓ Good |
| FFmpeg video rendering | Flexible, no vendor lock-in, full control | ✓ Good |
| Vanilla JS (no framework) | Đủ cho single-page tool, zero build step | ✓ Good |

## Evolution

This document evolves at phase transitions and milestone boundaries.

---
*Last updated: 2026-04-11 after v1.0 milestone*
