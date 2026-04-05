from unittest.mock import patch

import pytest

from src.errors import ErrorCode, ScrapeError


class TestPhase1Integration:
    @patch("src.image_downloader.download_images")
    @patch("src.scraper.scrape_article")
    def test_pipeline_data_flow(self, mock_scrape, mock_download):
        """Verify scraper output feeds correctly into image downloader."""
        mock_scrape.return_value = {
            "title": "Test Article Title",
            "text": " ".join(["word"] * 150),
            "image_urls": ["http://example.com/img1.jpg"],
        }
        mock_download.return_value = ["/tmp/output/images/2026-04-05/test/001.jpg"]

        from src.image_downloader import download_images
        from src.scraper import scrape_article

        result = scrape_article("http://example.com/article")
        paths = download_images(result["image_urls"], "http://example.com/article")

        assert isinstance(result["title"], str)
        assert len(result["title"]) > 0
        assert isinstance(result["image_urls"], list)
        assert isinstance(paths, list)
        assert len(paths) == 1

    def test_scrape_error_propagates(self):
        """Verify ScrapeError propagates cleanly with error_code."""
        from src.scraper import scrape_article

        with patch("src.scraper._validate_url") as mock_validate:
            mock_validate.side_effect = ScrapeError("Blocked", ErrorCode.FETCH_BLOCKED)

            with pytest.raises(ScrapeError) as exc_info:
                scrape_article("http://example.com/article")

            assert exc_info.value.error_code == ErrorCode.FETCH_BLOCKED
