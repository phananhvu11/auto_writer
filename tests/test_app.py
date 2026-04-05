import json
from unittest.mock import patch

from app import build_ui, export_result, process_url


class TestProcessUrl:
    @patch("app.process_article")
    @patch("app.load_config")
    @patch("app.save_config")
    def test_success(self, mock_save, mock_load, mock_process):
        mock_load.return_value = {
            "llm_provider": "openai",
            "llm_model": "gpt-4o",
            "system_prompt": "Test",
            "api_keys": {"openai": "sk-test", "anthropic": ""},
        }
        mock_process.return_value = {
            "title": "Tiêu đề",
            "content": "Tóm tắt bài báo",
            "images": ["/tmp/img/001.jpg"],
        }

        title, content, images, status, json_str = process_url(
            "http://example.com/article", "Cloud AI",
        )

        assert title == "Tiêu đề"
        assert content == "Tóm tắt bài báo"
        assert "Hoàn tất" in status

    def test_empty_url(self):
        title, content, images, status, json_str = process_url("", "Cloud AI")
        assert "Vui lòng nhập URL" in status

    @patch("app.process_article")
    @patch("app.load_config")
    @patch("app.save_config")
    def test_pipeline_error(self, mock_save, mock_load, mock_process):
        from src.orchestrator import PipelineError

        mock_load.return_value = {
            "llm_provider": "openai", "llm_model": "gpt-4o",
            "system_prompt": "T", "api_keys": {"openai": "", "anthropic": ""},
        }
        mock_process.side_effect = PipelineError("404", stage="scrape")

        title, content, images, status, json_str = process_url(
            "http://example.com/missing", "Cloud AI",
        )

        assert "scrape" in status
        assert "❌" in status

    @patch("app.process_article")
    @patch("app.load_config")
    @patch("app.save_config")
    def test_local_mode_sets_ollama(self, mock_save, mock_load, mock_process):
        mock_load.return_value = {
            "llm_provider": "openai", "llm_model": "gpt-4o",
            "system_prompt": "T", "api_keys": {},
        }
        mock_process.return_value = {
            "title": "T", "content": "C", "images": [],
        }

        process_url("http://example.com/article", "Local AI (Ollama)")

        saved_config = mock_save.call_args[0][0]
        assert saved_config["llm_provider"] == "ollama"


class TestExportResult:
    def test_export_success(self, tmp_path):
        result_json = json.dumps({
            "title": "Test",
            "content": "Tóm tắt",
            "images": [],
        }, ensure_ascii=False)

        with patch("app.export_json") as mock_export:
            mock_export.return_value = str(tmp_path / "test.json")
            status = export_result("Test", "Tóm tắt", result_json)
            assert "export" in status.lower()

    def test_export_empty(self):
        status = export_result("", "", "")
        assert "Chưa có kết quả" in status


class TestBuildUI:
    def test_ui_builds(self):
        app = build_ui()
        assert app is not None
