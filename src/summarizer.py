import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import httpx
import litellm

from src.config import load_config

logger = logging.getLogger(__name__)


class SummarizeError(Exception):
    """Raised when LLM summarization fails."""

    pass


def _is_openrouter_config(config: dict) -> bool:
    provider = config.get("llm_provider", "openai")
    api_base_url = config.get("api_base_url", "")
    return provider == "openrouter" or "openrouter.ai" in api_base_url


def _build_model_string(config: dict) -> str:
    """Build LiteLLM model string from config."""
    provider = config.get("llm_provider", "openai")
    model = config.get("llm_model", "gpt-4o")

    if _is_openrouter_config(config):
        return model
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
    api_keys = config.get("api_keys", {})
    if _is_openrouter_config(config):
        openrouter_key = os.getenv("OPENROUTER_API_KEY") or api_keys.get("openrouter")
        if openrouter_key:
            os.environ["OPENROUTER_API_KEY"] = openrouter_key
    if api_keys.get("openai"):
        os.environ["OPENAI_API_KEY"] = api_keys["openai"]
    if api_keys.get("anthropic"):
        os.environ["ANTHROPIC_API_KEY"] = api_keys["anthropic"]


def _summarize_openrouter(
    model: str,
    messages: list[dict],
    config: dict,
) -> str:
    """Call OpenRouter through its OpenAI-compatible chat completions endpoint."""
    api_keys = config.get("api_keys", {})
    api_key = (
        os.getenv("OPENROUTER_API_KEY")
        or api_keys.get("openrouter")
        or api_keys.get("openai")
    )
    if not api_key:
        raise SummarizeError("OpenRouter API key is missing")

    api_base_url = config.get("api_base_url") or "https://openrouter.ai/api/v1"
    url = f"{api_base_url.rstrip('/')}/chat/completions"
    try:
        payload = {
            "model": model,
            "messages": messages,
            "temperature": 0.3,
            "max_tokens": 2000,
            "reasoning": {"exclude": True},
        }
        openrouter_providers = config.get("openrouter_providers") or []
        if openrouter_providers:
            payload["provider"] = {
                "only": openrouter_providers,
                "allow_fallbacks": True,
            }

        response = httpx.post(
            url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=120,
        )
        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"].get("content") or ""
    except httpx.HTTPStatusError as e:
        detail = e.response.text[:500]
        raise SummarizeError(f"OpenRouter HTTP {e.response.status_code}: {detail}") from e
    except Exception as e:
        raise SummarizeError(f"OpenRouter call failed: {e}") from e

    summary = re.sub(r"<think>[\s\S]*?</think>", "", content).strip()
    if not summary:
        raise SummarizeError("OpenRouter returned empty response")
    return summary


def _summarize_claude_cli(model: str, messages: list[dict]) -> str:
    """Call Claude through the local Claude Code CLI, billed to the logged-in Claude plan."""
    claude_bin = shutil.which("claude") or str(Path.home() / ".local/bin/claude")
    if not Path(claude_bin).exists():
        raise SummarizeError("Claude Code CLI not found (claude)")

    system_prompt = messages[0]["content"]
    user_content = messages[1]["content"]
    # Drop API keys so the CLI authenticates with the Claude subscription login
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    cmd = [
        claude_bin, "-p",
        "--model", model or "haiku",
        "--system-prompt", system_prompt,
        "--tools", "",
        "--strict-mcp-config",
        "--setting-sources", "",
        "--no-session-persistence",
        "--output-format", "json",
    ]
    try:
        # Neutral cwd so the CLI does not pick up this project's CLAUDE.md
        result = subprocess.run(
            cmd,
            input=user_content,
            capture_output=True,
            text=True,
            timeout=180,
            cwd=tempfile.gettempdir(),
            env=env,
        )
        data = json.loads(result.stdout)
    except subprocess.TimeoutExpired as e:
        raise SummarizeError("Claude CLI timed out") from e
    except json.JSONDecodeError as e:
        detail = (result.stderr or result.stdout)[:500]
        raise SummarizeError(f"Claude CLI failed (exit {result.returncode}): {detail}") from e

    if data.get("is_error"):
        raise SummarizeError(f"Claude CLI error: {str(data.get('result'))[:500]}")
    summary = (data.get("result") or "").strip()
    if not summary:
        raise SummarizeError("Claude CLI returned empty response")
    return summary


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

    if config.get("llm_provider") == "claude_cli":
        return _summarize_claude_cli(config.get("llm_model", "haiku"), messages)
    if _is_openrouter_config(config):
        return _summarize_openrouter(model_string, messages, config)

    # Build kwargs for litellm
    kwargs = {
        "model": model_string,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": 2000,
    }

    # Custom base URL (DashScope, Z.AI, Azure, etc.)
    api_base_url = config.get("api_base_url", "")
    if api_base_url and not _is_openrouter_config(config):
        kwargs["api_base"] = api_base_url
        model = config.get("llm_model", "").lower()
        # Disable thinking mode — changes output format and can return content=null
        if "z.ai" in api_base_url:
            kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
            litellm.drop_params = False
        elif "qwen" in model:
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
        summary = re.sub(r"<think>[\s\S]*?</think>", "", content).strip()
    except Exception as e:
        raise SummarizeError(f"LLM call failed ({model_string}): {e}") from e

    if not summary:
        raise SummarizeError("LLM returned empty response")

    return summary
