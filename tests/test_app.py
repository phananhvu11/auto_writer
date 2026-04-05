from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app

client = TestClient(app)


class TestIndex:
    def test_serves_html(self):
        response = client.get("/")
        assert response.status_code == 200
        assert "Auto Writer" in response.text


class TestApiProcess:
    @patch("app.process_article")
    @patch("app.load_config")
    @patch("app.save_config")
    def test_success(self, mock_save, mock_load, mock_process):
        mock_load.return_value = {
            "llm_provider": "openai", "llm_model": "gpt-4o",
            "system_prompt": "T", "api_keys": {"openai": "k"},
        }
        mock_process.return_value = {
            "title": "Tiêu đề", "content": "Tóm tắt", "images": [],
        }

        response = client.post("/api/process", json={
            "url": "http://example.com/article", "mode": "cloud",
        })

        assert response.status_code == 200
        data = response.json()
        assert data["title"] == "Tiêu đề"
        assert data["content"] == "Tóm tắt"

    def test_empty_url(self):
        response = client.post("/api/process", json={"url": "", "mode": "cloud"})
        assert response.status_code == 400

    @patch("app.process_article")
    @patch("app.load_config")
    @patch("app.save_config")
    def test_local_mode(self, mock_save, mock_load, mock_process):
        mock_load.return_value = {
            "llm_provider": "openai", "llm_model": "gpt-4o",
            "system_prompt": "T", "api_keys": {},
        }
        mock_process.return_value = {
            "title": "T", "content": "C", "images": [],
        }

        client.post("/api/process", json={
            "url": "http://example.com/a", "mode": "local",
        })

        saved = mock_save.call_args[0][0]
        assert saved["llm_provider"] == "ollama"


class TestApiExport:
    @patch("app.export_json")
    def test_export(self, mock_export):
        mock_export.return_value = "output/test.json"

        response = client.post("/api/export", json={
            "title": "T", "content": "C", "images": [],
        })

        assert response.status_code == 200
        assert response.json()["path"] == "output/test.json"
