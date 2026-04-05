import json
import logging

import gradio as gr

from src.config import DEFAULT_SYSTEM_PROMPT, load_config, save_config
from src.orchestrator import PipelineError, export_json, process_article, validate_result

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _load_current_config():
    """Load config for UI defaults."""
    return load_config()


def process_url(
    url: str,
    provider: str,
    model: str,
    system_prompt: str,
    openai_key: str,
    anthropic_key: str,
    progress=gr.Progress(),
):
    """Main pipeline triggered by UI button."""
    if not url or not url.strip():
        return "", "", [], "Vui lòng nhập URL bài báo", ""

    # Build config from UI values
    config = load_config()
    config["llm_provider"] = provider
    config["llm_model"] = model
    config["system_prompt"] = system_prompt
    if openai_key:
        config["api_keys"]["openai"] = openai_key
    if anthropic_key:
        config["api_keys"]["anthropic"] = anthropic_key

    # Save config for next session
    save_config(config)

    try:
        progress(0.1, desc="Đang scrape bài báo...")
        # Run pipeline
        result = process_article(url, config=config)

        progress(0.8, desc="Đang xuất JSON...")
        # Validate
        errors = validate_result(result)
        if errors:
            return "", "", [], f"Lỗi validation: {', '.join(errors)}", ""

        # Format JSON preview
        json_preview = json.dumps(result, ensure_ascii=False, indent=2)

        progress(1.0, desc="Hoàn tất!")

        # Return images as list of file paths for gallery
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
        # Parse current JSON to get images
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


def save_settings(provider, model, system_prompt, openai_key, anthropic_key):
    """Save settings without running pipeline."""
    config = load_config()
    config["llm_provider"] = provider
    config["llm_model"] = model
    config["system_prompt"] = system_prompt
    if openai_key:
        config["api_keys"]["openai"] = openai_key
    if anthropic_key:
        config["api_keys"]["anthropic"] = anthropic_key
    save_config(config)
    return "✅ Đã lưu cấu hình"


def build_ui():
    """Build Gradio interface."""
    config = _load_current_config()

    with gr.Blocks(
        title="Auto Writer — Tóm tắt tin tức tự động",
    ) as app:
        gr.Markdown("# 📰 Auto Writer\n**Tóm tắt tin tức tự động → JSON cho video**")

        with gr.Row():
            with gr.Column(scale=3):
                url_input = gr.Textbox(
                    label="URL bài báo",
                    placeholder="https://vnexpress.net/...",
                    lines=1,
                )
                process_btn = gr.Button("🚀 Xử lý", variant="primary", size="lg")
                status_output = gr.Textbox(label="Trạng thái", interactive=False)

            with gr.Column(scale=2):
                with gr.Accordion("⚙️ Cài đặt LLM", open=False):
                    provider_input = gr.Dropdown(
                        choices=["openai", "anthropic", "ollama"],
                        value=config.get("llm_provider", "openai"),
                        label="Provider",
                    )
                    model_input = gr.Textbox(
                        value=config.get("llm_model", "gpt-4o"),
                        label="Model",
                        placeholder="gpt-4o, claude-sonnet-4-20250514, llama3...",
                    )
                    openai_key_input = gr.Textbox(
                        value=config.get("api_keys", {}).get("openai", ""),
                        label="OpenAI API Key",
                        type="password",
                    )
                    anthropic_key_input = gr.Textbox(
                        value=config.get("api_keys", {}).get("anthropic", ""),
                        label="Anthropic API Key",
                        type="password",
                    )
                    system_prompt_input = gr.Textbox(
                        value=config.get("system_prompt", DEFAULT_SYSTEM_PROMPT),
                        label="System Prompt",
                        lines=4,
                    )
                    save_btn = gr.Button("💾 Lưu cài đặt")
                    save_status = gr.Textbox(label="", interactive=False, visible=True)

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
            json_preview = gr.Code(label="JSON Preview", language="json", lines=10)

        with gr.Row():
            export_btn = gr.Button("📦 Export JSON", variant="secondary", size="lg")
            export_status = gr.Textbox(label="Export", interactive=False)

        # Wire events
        process_btn.click(
            fn=process_url,
            inputs=[
                url_input,
                provider_input,
                model_input,
                system_prompt_input,
                openai_key_input,
                anthropic_key_input,
            ],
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

        save_btn.click(
            fn=save_settings,
            inputs=[
                provider_input,
                model_input,
                system_prompt_input,
                openai_key_input,
                anthropic_key_input,
            ],
            outputs=[save_status],
        )

    return app


if __name__ == "__main__":
    app = build_ui()
    app.launch(server_name="0.0.0.0", server_port=7860, theme=gr.themes.Soft())
