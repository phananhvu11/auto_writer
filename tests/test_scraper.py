from unittest.mock import MagicMock, patch

import httpx
import pytest

from src.errors import ErrorCode, ScrapeError
from src.scraper import scrape_article

LONG_TEXT = " ".join(["word"] * 150)  # 150 words, passes min word count
SHORT_TEXT = "only a few words"

SAMPLE_HTML_TRAFILATURA = f"""
<html><head><title>Test Article</title></head>
<body>
<article>
<h1>Test Article</h1>
<p>{LONG_TEXT}</p>
<img src="http://example.com/img1.jpg" />
</article>
</body></html>
"""

OG_DESC = "This is a long enough description for the og meta check."
SAMPLE_HTML_OGMETA = (
    '<html><head>\n'
    '<meta property="og:title" content="OG Title Here" />\n'
    f'<meta property="og:description" content="{OG_DESC}" />\n'
    '<meta property="og:image" content="http://example.com/og-img.jpg" />\n'
    '</head><body><p>Short page.</p></body></html>'
)


def _mock_response(status_code=200, text="", content=b""):
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = status_code
    resp.text = text or ""
    resp.content = content or text.encode("utf-8") if text else b""
    return resp


class TestScrapeArticleHappyPath:
    @patch("src.scraper._fetch_html")
    @patch("src.scraper._validate_url")
    @patch("src.scraper._extract_trafilatura")
    def test_trafilatura_success(self, mock_traf, mock_validate, mock_fetch):
        mock_validate.return_value = None
        mock_fetch.return_value = SAMPLE_HTML_TRAFILATURA
        mock_traf.return_value = ("Test Title", LONG_TEXT, ["http://example.com/img1.jpg"])

        result = scrape_article("https://example.com/article")

        assert result["title"] == "Test Title"
        assert len(result["text"].split()) >= 100
        assert isinstance(result["image_urls"], list)
        assert len(result["image_urls"]) == 1

    @patch("src.scraper._fetch_html")
    @patch("src.scraper._validate_url")
    @patch("src.scraper._extract_trafilatura")
    @patch("src.scraper._extract_newspaper")
    def test_newspaper_fallback(self, mock_news, mock_traf, mock_validate, mock_fetch):
        mock_validate.return_value = None
        mock_fetch.return_value = "<html></html>"
        mock_traf.return_value = None  # trafilatura fails
        mock_news.return_value = ("News Title", LONG_TEXT, ["http://example.com/img2.jpg"])

        result = scrape_article("https://example.com/article")

        assert result["title"] == "News Title"
        assert len(result["text"].split()) >= 100

    @patch("src.scraper._fetch_html")
    @patch("src.scraper._validate_url")
    @patch("src.scraper._extract_trafilatura")
    @patch("src.scraper._extract_newspaper")
    @patch("src.scraper._extract_ogmeta")
    def test_ogmeta_fallback(self, mock_og, mock_news, mock_traf, mock_validate, mock_fetch):
        mock_validate.return_value = None
        mock_fetch.return_value = SAMPLE_HTML_OGMETA
        mock_traf.return_value = None
        mock_news.return_value = None
        mock_og.return_value = ("OG Title", "OG description text here", ["http://example.com/og.jpg"])

        result = scrape_article("https://example.com/article")

        assert result["title"] == "OG Title"
        assert isinstance(result["image_urls"], list)


class TestScrapeArticleErrors:
    def test_private_ip_blocked(self):
        with pytest.raises(ScrapeError) as exc_info:
            scrape_article("http://192.168.1.1/article")
        assert exc_info.value.error_code == ErrorCode.URL_INVALID

    def test_localhost_blocked(self):
        with pytest.raises(ScrapeError) as exc_info:
            scrape_article("http://localhost/article")
        assert exc_info.value.error_code == ErrorCode.URL_INVALID

    def test_ftp_scheme_blocked(self):
        with pytest.raises(ScrapeError) as exc_info:
            scrape_article("ftp://example.com/article")
        assert exc_info.value.error_code == ErrorCode.URL_INVALID

    @patch("src.scraper._validate_url")
    @patch("src.scraper.httpx.get")
    def test_http_404(self, mock_get, mock_validate):
        mock_validate.return_value = None
        mock_get.return_value = _mock_response(status_code=404)

        with pytest.raises(ScrapeError) as exc_info:
            scrape_article("https://example.com/missing")
        assert exc_info.value.error_code == ErrorCode.FETCH_BLOCKED

    @patch("src.scraper._fetch_html")
    @patch("src.scraper._validate_url")
    @patch("src.scraper._extract_trafilatura")
    @patch("src.scraper._extract_newspaper")
    @patch("src.scraper._extract_ogmeta")
    def test_all_fallbacks_fail(self, mock_og, mock_news, mock_traf, mock_validate, mock_fetch):
        mock_validate.return_value = None
        mock_fetch.return_value = "<html><body>Empty</body></html>"
        mock_traf.return_value = None
        mock_news.return_value = None
        mock_og.return_value = None

        with pytest.raises(ScrapeError) as exc_info:
            scrape_article("https://example.com/empty")
        assert exc_info.value.error_code == ErrorCode.EXTRACTION_EMPTY
