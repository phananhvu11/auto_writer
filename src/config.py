import json
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()
load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)

CONFIG_FILE = Path("config.json")

DEFAULT_SYSTEM_PROMPT = (
    "Bạn là chuyên gia tóm tắt tin tức. "
    "Hãy tóm tắt bài báo sau bằng tiếng Việt trong khoảng 100-200 từ. "
    "Giữ nguyên các sự kiện chính, không thêm thông tin nào không có trong bài gốc. "
    "Viết mạch lạc, cô đọng, dễ hiểu. "
    "Chỉ trả về nội dung tóm tắt, không thêm tiêu đề hay chú thích."
)

DEFAULT_CONFIG = {
    "llm_provider": "openai",
    "llm_model": "gpt-4o",
    "system_prompt": DEFAULT_SYSTEM_PROMPT,
    "ollama_num_ctx": 4096,
    "api_base_url": "",  # Custom base URL (e.g. DashScope, Azure)
    "openrouter_providers": [],
    "api_keys": {
        "openai": os.getenv("OPENAI_API_KEY", ""),
        "anthropic": os.getenv("ANTHROPIC_API_KEY", ""),
        "openrouter": os.getenv("OPENROUTER_API_KEY", ""),
    },
}


def load_config() -> dict:
    """Load config from config.json, falling back to defaults."""
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE) as f:
            saved = json.load(f)
        config = {**DEFAULT_CONFIG, **saved}
        # Merge nested api_keys
        if "api_keys" in saved:
            config["api_keys"] = {**DEFAULT_CONFIG["api_keys"], **saved["api_keys"]}
        return config
    return DEFAULT_CONFIG.copy()


def save_config(config: dict) -> None:
    """Save config to config.json."""
    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
