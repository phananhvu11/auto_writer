from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app

client = TestClient(app)


class TestIndex:
    def test_serves_html(self):
        response = client.get("/")
        assert response.status_code == 200
        assert "Auto Writer" in response.text


class TestApiScrape:
    @patch("app.scrape_article")
    def test_success(self, mock_scrape):
        mock_scrape.return_value = {
            "title": "Tiêu đề", "text": "nội dung " * 50, "image_urls": [],
        }
        response = client.post("/api/scrape", json={"url": "http://example.com/a"})
        assert response.status_code == 200
        data = response.json()
        assert data["title"] == "Tiêu đề"
        assert data["word_count"] > 0

    def test_empty_url(self):
        response = client.post("/api/scrape", json={"url": ""})
        assert response.status_code == 400


class TestApiSummarize:
    @patch("app.summarize_article")
    @patch("app.download_images")
    @patch("app.load_config")
    @patch("app.save_config")
    def test_success(self, mock_save, mock_load, mock_download, mock_summarize):
        mock_load.return_value = {
            "llm_provider": "openai", "llm_model": "gpt-4o",
            "system_prompt": "T", "api_keys": {"openai": "k"},
        }
        mock_summarize.return_value = "Tóm tắt bài báo"
        mock_download.return_value = []

        response = client.post("/api/summarize", json={
            "url": "http://example.com/a",
            "title": "Tiêu đề",
            "text": "nội dung bài",
            "image_urls": [],
            "mode": "cloud",
        })
        assert response.status_code == 200
        assert response.json()["content"] == "Tóm tắt bài báo"

    @patch("app.summarize_article")
    @patch("app.download_images")
    @patch("app.load_config")
    @patch("app.save_config")
    def test_local_mode(self, mock_save, mock_load, mock_download, mock_sum):
        mock_load.return_value = {
            "llm_provider": "openai", "llm_model": "gpt-4o",
            "system_prompt": "T", "api_keys": {},
        }
        mock_sum.return_value = "Tóm tắt"
        mock_download.return_value = []

        client.post("/api/summarize", json={
            "url": "http://example.com/a", "title": "T",
            "text": "text", "mode": "local",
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


class TestApiUpload:
    def test_upload_image(self, tmp_path):
        import io
        fake_img = io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)
        response = client.post(
            "/api/upload-image",
            files={"file": ("test.png", fake_img, "image/png")},
        )
        assert response.status_code == 200
        assert "path" in response.json()
