from unittest.mock import MagicMock, patch

import pytest

from src.summarizer import SummarizeError, summarize_article

SAMPLE_TEXT = " ".join(["từ"] * 200)  # 200 Vietnamese words
SAMPLE_SUMMARY = "Đây là bản tóm tắt tiếng Việt khoảng 100 từ về nội dung bài báo."


def _mock_litellm_response(content: str):
    """Create mock LiteLLM response."""
    message = MagicMock()
    message.content = content
    choice = MagicMock()
    choice.message = message
    response = MagicMock()
    response.choices = [choice]
    return response


class TestSummarizeArticle:
    @patch("src.summarizer.litellm.completion")
    def test_openai_cloud_success(self, mock_completion):
        mock_completion.return_value = _mock_litellm_response(SAMPLE_SUMMARY)

        config = {
            "llm_provider": "openai",
            "llm_model": "gpt-4o",
            "system_prompt": "Tóm tắt tiếng Việt",
            "api_keys": {"openai": "sk-test-key"},
        }
        result = summarize_article(SAMPLE_TEXT, title="Test", config=config)

        assert isinstance(result, str)
        assert len(result) > 0
        mock_completion.assert_called_once()

        # Verify model string
        call_kwargs = mock_completion.call_args[1]
        assert call_kwargs["model"] == "gpt-4o"

    @patch("src.summarizer.litellm.completion")
    def test_anthropic_cloud_success(self, mock_completion):
        mock_completion.return_value = _mock_litellm_response(SAMPLE_SUMMARY)

        config = {
            "llm_provider": "anthropic",
            "llm_model": "claude-sonnet-4-20250514",
            "system_prompt": "Tóm tắt tiếng Việt",
            "api_keys": {"anthropic": "sk-ant-test"},
        }
        result = summarize_article(SAMPLE_TEXT, config=config)

        assert isinstance(result, str)
        call_kwargs = mock_completion.call_args[1]
        assert call_kwargs["model"] == "anthropic/claude-sonnet-4-20250514"

    @patch("src.summarizer.litellm.completion")
    def test_ollama_local_success(self, mock_completion):
        mock_completion.return_value = _mock_litellm_response(SAMPLE_SUMMARY)

        config = {
            "llm_provider": "ollama",
            "llm_model": "llama3",
            "system_prompt": "Tóm tắt tiếng Việt",
            "ollama_num_ctx": 8192,
            "api_keys": {},
        }
        result = summarize_article(SAMPLE_TEXT, config=config)

        assert isinstance(result, str)
        call_kwargs = mock_completion.call_args[1]
        assert call_kwargs["model"] == "ollama/llama3"
        assert call_kwargs["num_ctx"] == 8192

    @patch("src.summarizer.litellm.completion")
    def test_provider_switch_no_code_change(self, mock_completion):
        """Switching provider only requires changing config values."""
        mock_completion.return_value = _mock_litellm_response(SAMPLE_SUMMARY)

        for provider, model, expected_prefix in [
            ("openai", "gpt-4o", "gpt-4o"),
            ("anthropic", "claude-sonnet-4-20250514", "anthropic/"),
            ("ollama", "llama3", "ollama/"),
        ]:
            config = {
                "llm_provider": provider,
                "llm_model": model,
                "system_prompt": "Test",
                "api_keys": {"openai": "k", "anthropic": "k"},
            }
            summarize_article(SAMPLE_TEXT, config=config)
            call_kwargs = mock_completion.call_args[1]
            assert expected_prefix in call_kwargs["model"]

    @patch("src.summarizer.litellm.completion")
    def test_custom_system_prompt(self, mock_completion):
        mock_completion.return_value = _mock_litellm_response(SAMPLE_SUMMARY)

        custom_prompt = "Tóm tắt ngắn gọn bằng tiếng Việt, tối đa 50 từ."
        config = {
            "llm_provider": "openai",
            "llm_model": "gpt-4o",
            "system_prompt": custom_prompt,
            "api_keys": {"openai": "sk-test"},
        }
        summarize_article(SAMPLE_TEXT, config=config)

        call_kwargs = mock_completion.call_args[1]
        system_msg = call_kwargs["messages"][0]
        assert system_msg["content"] == custom_prompt

    @patch("src.summarizer.litellm.completion")
    def test_title_included_in_prompt(self, mock_completion):
        mock_completion.return_value = _mock_litellm_response(SAMPLE_SUMMARY)

        config = {
            "llm_provider": "openai",
            "llm_model": "gpt-4o",
            "system_prompt": "Test",
            "api_keys": {"openai": "sk-test"},
        }
        summarize_article(SAMPLE_TEXT, title="Tin nóng hôm nay", config=config)

        call_kwargs = mock_completion.call_args[1]
        user_msg = call_kwargs["messages"][1]
        assert "Tin nóng hôm nay" in user_msg["content"]

    @patch("src.summarizer.litellm.completion")
    def test_llm_error_raises_summarize_error(self, mock_completion):
        mock_completion.side_effect = Exception("API connection failed")

        config = {
            "llm_provider": "openai",
            "llm_model": "gpt-4o",
            "system_prompt": "Test",
            "api_keys": {"openai": "sk-test"},
        }
        with pytest.raises(SummarizeError) as exc_info:
            summarize_article(SAMPLE_TEXT, config=config)

        assert "API connection failed" in str(exc_info.value)

    @patch("src.summarizer.litellm.completion")
    def test_empty_response_raises_error(self, mock_completion):
        mock_completion.return_value = _mock_litellm_response("")

        config = {
            "llm_provider": "openai",
            "llm_model": "gpt-4o",
            "system_prompt": "Test",
            "api_keys": {"openai": "sk-test"},
        }
        with pytest.raises(SummarizeError):
            summarize_article(SAMPLE_TEXT, config=config)
