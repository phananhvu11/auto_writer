import struct
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx

from src.image_downloader import download_images


def _make_valid_jpeg(size: int = 2048) -> bytes:
    """Create minimal valid JPEG bytes of approximately the given size."""
    # Minimal JPEG: SOI + APP0 + padding + EOI
    header = b"\xff\xd8\xff\xe0"  # SOI + APP0 marker
    app0 = struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    # Add enough padding to reach desired size
    padding = b"\xff\xfe" + struct.pack(">H", size - 24) + b"\x00" * (size - 26)
    eoi = b"\xff\xd9"
    return header + app0 + padding + eoi


def _make_tiny_bytes() -> bytes:
    """Create bytes smaller than 1KB (tracking pixel size)."""
    return b"\x89PNG\r\n\x1a\n" + b"\x00" * 100  # 108 bytes


def _mock_response(status_code=200, content=b"", headers=None):
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = status_code
    resp.content = content
    resp.headers = headers or {}
    return resp


def _mock_head_response(content_length=None, headers=None):
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = 200
    h = headers or {}
    if content_length is not None:
        h["content-length"] = str(content_length)
    resp.headers = h
    return resp


class TestDownloadImages:
    def test_empty_input(self, tmp_path):
        result = download_images([], "http://example.com/article", str(tmp_path))
        assert result == []

    @patch("src.image_downloader.httpx.get")
    @patch("src.image_downloader.httpx.head")
    @patch("src.image_downloader._is_valid_image")
    def test_happy_path_two_images(self, mock_valid, mock_head, mock_get, tmp_path):
        valid_jpeg = _make_valid_jpeg()
        mock_head.return_value = _mock_head_response(content_length=len(valid_jpeg))
        mock_get.return_value = _mock_response(status_code=200, content=valid_jpeg)
        mock_valid.return_value = True

        urls = ["http://example.com/img1.jpg", "http://example.com/img2.png"]
        result = download_images(urls, "http://example.com/article", str(tmp_path))

        assert len(result) == 2
        for path in result:
            assert Path(path).exists()
            assert Path(path).stat().st_size > 0

    @patch("src.image_downloader.httpx.get")
    @patch("src.image_downloader.httpx.head")
    @patch("src.image_downloader._is_valid_image")
    def test_single_failure_skipped(self, mock_valid, mock_head, mock_get, tmp_path):
        valid_jpeg = _make_valid_jpeg()
        mock_head.return_value = _mock_head_response(content_length=len(valid_jpeg))

        # First URL returns 403, second succeeds
        mock_get.side_effect = [
            _mock_response(status_code=403, content=b""),
            _mock_response(status_code=200, content=valid_jpeg),
        ]
        mock_valid.return_value = True

        urls = ["http://example.com/blocked.jpg", "http://example.com/ok.jpg"]
        result = download_images(urls, "http://example.com/article", str(tmp_path))

        assert len(result) == 1

    @patch("src.image_downloader.httpx.get")
    @patch("src.image_downloader.httpx.head")
    def test_all_fail_returns_empty(self, mock_head, mock_get, tmp_path):
        mock_head.return_value = _mock_head_response()
        mock_get.return_value = _mock_response(status_code=403, content=b"")

        urls = ["http://example.com/img1.jpg", "http://example.com/img2.jpg"]
        result = download_images(urls, "http://example.com/article", str(tmp_path))

        assert result == []

    @patch("src.image_downloader.httpx.get")
    @patch("src.image_downloader.httpx.head")
    def test_tracking_pixel_skipped(self, mock_head, mock_get, tmp_path):
        tiny = _make_tiny_bytes()
        mock_head.return_value = _mock_head_response(content_length=len(tiny))
        mock_get.return_value = _mock_response(status_code=200, content=tiny)

        urls = ["http://example.com/pixel.gif"]
        result = download_images(urls, "http://example.com/article", str(tmp_path))

        assert result == []

    @patch("src.image_downloader.httpx.get")
    @patch("src.image_downloader.httpx.head")
    def test_oversized_head_skipped(self, mock_head, mock_get, tmp_path):
        mock_head.return_value = _mock_head_response(content_length=5_000_000)

        urls = ["http://example.com/huge.jpg"]
        result = download_images(urls, "http://example.com/article", str(tmp_path))

        assert result == []
        mock_get.assert_not_called()

    @patch("src.image_downloader.httpx.get")
    @patch("src.image_downloader.httpx.head")
    def test_invalid_image_removed(self, mock_head, mock_get, tmp_path):
        # Content is large enough but not a valid image
        fake_html = b"<html>Error page</html>" + b"\x00" * 2000
        mock_head.return_value = _mock_head_response(content_length=len(fake_html))
        mock_get.return_value = _mock_response(status_code=200, content=fake_html)

        urls = ["http://example.com/fake.jpg"]
        result = download_images(urls, "http://example.com/article", str(tmp_path))

        assert result == []

    @patch("src.image_downloader.httpx.get")
    @patch("src.image_downloader.httpx.head")
    @patch("src.image_downloader._is_valid_image")
    def test_output_directory_structure(self, mock_valid, mock_head, mock_get, tmp_path):
        valid_jpeg = _make_valid_jpeg()
        mock_head.return_value = _mock_head_response(content_length=len(valid_jpeg))
        mock_get.return_value = _mock_response(status_code=200, content=valid_jpeg)
        mock_valid.return_value = True

        urls = ["http://example.com/img.jpg"]
        result = download_images(
            urls, "http://vnexpress.net/tin-tuc/bai-viet-123", str(tmp_path)
        )

        assert len(result) == 1
        path = Path(result[0])
        # Should contain date directory and slug directory
        parts = path.relative_to(tmp_path).parts
        assert len(parts) == 3  # date/slug/filename
        assert parts[2] == "001.jpg"
