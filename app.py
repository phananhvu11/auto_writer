import json
import logging

import gradio as gr

from src.config import load_config, save_config
from src.orchestrator import PipelineError, export_json, process_article, validate_result

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def process_url(url: str, llm_mode: str, progress=gr.Progress()):
    """Main pipeline triggered by UI button."""
    if not url or not url.strip():
        return "", "", [], "Vui lòng nhập URL bài báo", ""

    config = load_config()

    # Simple toggle: Local AI vs Cloud AI
    if llm_mode == "Local AI (Ollama)":
        config["llm_provider"] = "ollama"
        if not config.get("llm_model") or config["llm_provider"] != "ollama":
            config["llm_model"] = "qwen2.5"
    else:
        # Use whatever cloud provider is configured in config.json
        if config.get("llm_provider") == "ollama":
            config["llm_provider"] = "openai"

    save_config(config)

    try:
        progress(0.1, desc="Đang scrape bài báo...")
        result = process_article(url, config=config)

        progress(0.8, desc="Đang xuất JSON...")
        errors = validate_result(result)
        if errors:
            return "", "", [], f"Lỗi validation: {', '.join(errors)}", ""

        json_preview = json.dumps(result, ensure_ascii=False, indent=2)
        progress(1.0, desc="Hoàn tất!")

        image_files = result.get("images", [])

        return (
            result["title"],
            result["content"],
            image_files,
            "✅ Hoàn tất! Bạn có thể sửa tóm tắt bên dưới trước khi export.",
            json_preview,
        )

    except PipelineError as e:
        return "", "", [], f"❌ Lỗi ở bước {e.stage}: {e}", ""
    except Exception as e:
        return "", "", [], f"❌ Lỗi không xác định: {e}", ""


def export_result(title: str, content: str, json_preview: str):
    """Export edited result as JSON file."""
    if not title or not content:
        return "Chưa có kết quả để export"

    try:
        current = json.loads(json_preview) if json_preview else {}
        result = {
            "title": title,
            "content": content,
            "images": current.get("images", []),
        }

        path = export_json(result)
        return f"✅ Đã export: {path}"
    except Exception as e:
        return f"❌ Lỗi export: {e}"


def build_ui():
    """Build Gradio interface."""
    config = load_config()
    current_mode = (
        "Local AI (Ollama)"
        if config.get("llm_provider") == "ollama"
        else "Cloud AI"
    )

    with gr.Blocks(
        title="Auto Writer — Tóm tắt tin tức tự động",
    ) as app:
        gr.Markdown(
            "# 📰 Auto Writer\n"
            "**Tóm tắt tin tức tự động → JSON cho video**"
        )

        with gr.Row():
            with gr.Column(scale=3):
                url_input = gr.Textbox(
                    label="URL bài báo",
                    placeholder="https://vnexpress.net/...",
                    lines=1,
                )
            with gr.Column(scale=1):
                llm_mode = gr.Radio(
                    choices=["Cloud AI", "Local AI (Ollama)"],
                    value=current_mode,
                    label="LLM",
                )

        process_btn = gr.Button("🚀 Xử lý", variant="primary", size="lg")
        status_output = gr.Textbox(label="Trạng thái", interactive=False)

        gr.Markdown("---")
        gr.Markdown("## Kết quả")

        with gr.Row():
            with gr.Column(scale=2):
                title_output = gr.Textbox(label="Tiêu đề", interactive=False)
                content_output = gr.Textbox(
                    label="Nội dung tóm tắt (có thể sửa trước khi export)",
                    lines=8,
                    interactive=True,
                )

            with gr.Column(scale=1):
                image_gallery = gr.Gallery(
                    label="Ảnh minh hoạ",
                    columns=2,
                    height=300,
                )

        with gr.Row():
            json_preview = gr.Code(
                label="JSON Preview", language="json", lines=10
            )

        with gr.Row():
            export_btn = gr.Button(
                "📦 Export JSON", variant="secondary", size="lg"
            )
            export_status = gr.Textbox(label="Export", interactive=False)

        # Wire events
        process_btn.click(
            fn=process_url,
            inputs=[url_input, llm_mode],
            outputs=[
                title_output,
                content_output,
                image_gallery,
                status_output,
                json_preview,
            ],
        )

        export_btn.click(
            fn=export_result,
            inputs=[title_output, content_output, json_preview],
            outputs=[export_status],
        )

    return app


if __name__ == "__main__":
    app = build_ui()
    app.launch(server_name="0.0.0.0", server_port=7860)
