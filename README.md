# Auto Writer

Dán link bài báo → scrape nội dung + ảnh → LLM tóm tắt tiếng Việt 100–200 từ → xuất JSON (`title`, `content`, `images[]`) và dựng video ngắn (TTS Vbee, overlay, Ken Burns).

## Cài đặt

```bash
uv sync
cp .env.example .env   # điền API key
uv run python app.py   # http://localhost:7860
```

Cần `ffmpeg` trong PATH để dựng video.

## LLM

Chọn trong `config.json` (tự tạo khi chạy, không commit):

| `cloud_provider` | `cloud_model` ví dụ | Ghi chú |
|---|---|---|
| `openai` | `gpt-4o` | `OPENAI_API_KEY` |
| `anthropic` | `claude-haiku-4-5` | `ANTHROPIC_API_KEY` |
| `openrouter` | `deepseek/deepseek-v4-flash` | `OPENROUTER_API_KEY` |
| `claude_cli` | `haiku` | Dùng gói Claude qua Claude Code CLI đã đăng nhập |

Chế độ Local dùng Ollama (`ollama_model`).

## Test

```bash
uv run pytest
```
