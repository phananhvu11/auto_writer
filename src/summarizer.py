import logging

import litellm

from src.config import load_config

logger = logging.getLogger(__name__)


class SummarizeError(Exception):
    """Raised when LLM summarization fails."""

    pass


def _build_model_string(config: dict) -> str:
    """Build LiteLLM model string from config."""
    provider = config.get("llm_provider", "openai")
    model = config.get("llm_model", "gpt-4o")

    if provider == "ollama":
        return f"ollama/{model}"
    elif provider == "anthropic":
        return f"anthropic/{model}"
    elif provider == "openai":
        # Custom base URL (DashScope etc.) needs openai/ prefix for LiteLLM
        if config.get("api_base_url"):
            return f"openai/{model}"
        return model
    else:
        return model


def _set_api_keys(config: dict) -> None:
    """Set API keys from config into environment for LiteLLM."""
    import os

    api_keys = config.get("api_keys", {})
    if api_keys.get("openai"):
        os.environ["OPENAI_API_KEY"] = api_keys["openai"]
    if api_keys.get("anthropic"):
        os.environ["ANTHROPIC_API_KEY"] = api_keys["anthropic"]


def summarize_article(
    text: str,
    title: str = "",
    config: dict | None = None,
) -> str:
    """
    Summarize article text using LLM (cloud or local).

    Args:
        text: Article body text from scraper
        title: Article title (included as context)
        config: Optional config dict. If None, loads from config.json/.env

    Returns:
        Vietnamese summary string (100-200 words)

    Raises:
        SummarizeError if LLM call fails
    """
    if config is None:
        config = load_config()

    _set_api_keys(config)

    model_string = _build_model_string(config)
    system_prompt = config.get("system_prompt", "")

    # Prompt header (instructions) + article content always appended
    user_content = f"Tiêu đề: {title}\n\nNội dung:\n{text}" if title else text
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content},
    ]

    # Build kwargs for litellm
    kwargs = {
        "model": model_string,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": 2000,
    }

    # Custom base URL (DashScope, Azure, etc.)
    api_base_url = config.get("api_base_url", "")
    if api_base_url:
        kwargs["api_base"] = api_base_url
        # Disable thinking mode for Qwen3.5 models on DashScope
        # (thinking mode returns content=null, breaking summarization)
        if "dashscope" in api_base_url:
            kwargs["extra_body"] = {"enable_thinking": False}

    # Set num_ctx for Ollama to avoid silent context truncation
    provider = config.get("llm_provider", "openai")
    if provider == "ollama":
        num_ctx = config.get("ollama_num_ctx", 4096)
        kwargs["num_ctx"] = num_ctx

    try:
        response = litellm.completion(**kwargs)
        content = response.choices[0].message.content
        if content is None:
            content = ""
        # Strip <think>...</think> blocks (Qwen thinking mode residue)
        import re
        summary = re.sub(r"<think>[\s\S]*?</think>", "", content).strip()
    except Exception as e:
        raise SummarizeError(f"LLM call failed ({model_string}): {e}") from e

    if not summary:
        raise SummarizeError("LLM returned empty response")

    return summary
