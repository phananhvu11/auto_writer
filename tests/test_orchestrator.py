import json
from pathlib import Path
from unittest.mock import patch

import pytest

from src.errors import ErrorCode, ScrapeError
from src.orchestrator import PipelineError, export_json, process_article, validate_result
from src.summarizer import SummarizeError

LONG_TEXT = " ".join(["word"] * 150)
SAMPLE_SUMMARY = "Đây là bản tóm tắt tiếng Việt về bài báo."


class TestProcessArticle:
    @patch("src.orchestrator.summarize_article")
    @patch("src.orchestrator.download_images")
    @patch("src.orchestrator.scrape_article")
    def test_full_pipeline_success(self, mock_scrape, mock_download, mock_summarize):
        mock_scrape.return_value = {
            "title": "Tiêu đề bài báo",
            "text": LONG_TEXT,
            "image_urls": ["http://example.com/img.jpg"],
        }
        mock_download.return_value = ["/tmp/output/001.jpg"]
        mock_summarize.return_value = SAMPLE_SUMMARY

        config = {
            "llm_provider": "openai",
            "llm_model": "gpt-4o",
            "system_prompt": "Test",
            "api_keys": {"openai": "sk-test"},
        }
        result = process_article("http://example.com/article", config=config)

        assert result["title"] == "Tiêu đề bài báo"
        assert result["content"] == SAMPLE_SUMMARY
        assert result["images"] == ["/tmp/output/001.jpg"]

    @patch("src.orchestrator.scrape_article")
    def test_scrape_failure_raises_pipeline_error(self, mock_scrape):
        mock_scrape.side_effect = ScrapeError("404", ErrorCode.FETCH_BLOCKED)

        config = {"llm_provider": "openai", "llm_model": "gpt-4o",
                  "system_prompt": "T", "api_keys": {"openai": "k"}}

        with pytest.raises(PipelineError) as exc_info:
            process_article("http://example.com/missing", config=config)
        assert exc_info.value.stage == "scrape"

    @patch("src.orchestrator.summarize_article")
    @patch("src.orchestrator.download_images")
    @patch("src.orchestrator.scrape_article")
    def test_image_failure_continues(self, mock_scrape, mock_download, mock_sum):
        mock_scrape.return_value = {
            "title": "Test", "text": LONG_TEXT, "image_urls": ["http://x.com/i.jpg"]
        }
        mock_download.side_effect = Exception("Network error")
        mock_sum.return_value = SAMPLE_SUMMARY

        config = {"llm_provider": "openai", "llm_model": "gpt-4o",
                  "system_prompt": "T", "api_keys": {"openai": "k"}}

        result = process_article("http://example.com/article", config=config)
        assert result["images"] == []  # Empty but no error

    @patch("src.orchestrator.summarize_article")
    @patch("src.orchestrator.download_images")
    @patch("src.orchestrator.scrape_article")
    def test_summarize_failure_raises_pipeline_error(
        self, mock_scrape, mock_download, mock_sum
    ):
        mock_scrape.return_value = {
            "title": "Test", "text": LONG_TEXT, "image_urls": []
        }
        mock_download.return_value = []
        mock_sum.side_effect = SummarizeError("API timeout")

        config = {"llm_provider": "openai", "llm_model": "gpt-4o",
                  "system_prompt": "T", "api_keys": {"openai": "k"}}

        with pytest.raises(PipelineError) as exc_info:
            process_article("http://example.com/article", config=config)
        assert exc_info.value.stage == "summarize"


class TestExportJson:
    def test_export_creates_json_file(self, tmp_path):
        result = {
            "title": "Tiêu đề Việt Nam",
            "content": "Nội dung tóm tắt tiếng Việt",
            "images": ["/tmp/img/001.jpg"],
        }
        output_path = str(tmp_path / "test.json")
        path = export_json(result, output_path=output_path)

        assert Path(path).exists()
        with open(path, encoding="utf-8") as f:
            data = json.load(f)

        assert data["title"] == "Tiêu đề Việt Nam"
        assert data["content"] == "Nội dung tóm tắt tiếng Việt"
        assert data["images"] == ["/tmp/img/001.jpg"]

    def test_export_preserves_vietnamese(self, tmp_path):
        result = {
            "title": "Đây là tiêu đề",
            "content": "Nội dung đầy đủ dấu tiếng Việt",
            "images": [],
        }
        output_path = str(tmp_path / "vn.json")
        export_json(result, output_path=output_path)

        raw = Path(output_path).read_text(encoding="utf-8")
        # ensure_ascii=False means Vietnamese chars are NOT escaped
        assert "Đây là tiêu đề" in raw
        assert "\\u" not in raw  # No unicode escapes


class TestValidateResult:
    def test_valid_result(self):
        result = {"title": "T", "content": "C", "images": []}
        assert validate_result(result) == []

    def test_missing_title(self):
        result = {"content": "C", "images": []}
        errors = validate_result(result)
        assert len(errors) == 1
        assert "title" in errors[0]

    def test_missing_content(self):
        result = {"title": "T", "images": []}
        errors = validate_result(result)
        assert len(errors) == 1
        assert "content" in errors[0]

    def test_missing_images(self):
        result = {"title": "T", "content": "C"}
        errors = validate_result(result)
        assert len(errors) == 1
        assert "images" in errors[0]
