import datetime
import logging
import os
import urllib.parse
from pathlib import Path

import httpx
from PIL import Image
from slugify import slugify

logger = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (compatible; AutoWriter/1.0)"
MAX_IMAGE_SIZE = 3_145_728  # 3MB
MIN_IMAGE_SIZE = 1024  # 1KB — reject tracking pixels
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}


def _make_output_dir(article_url: str, output_base: str) -> Path:
    """Create organized output directory: output_base/YYYY-MM-DD/slug/"""
    parsed = urllib.parse.urlparse(article_url)
    slug = slugify(f"{parsed.netloc}{parsed.path}", separator="-", max_length=60)
    date_str = datetime.date.today().strftime("%Y-%m-%d")
    output_dir = Path(output_base) / date_str / slug
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def _safe_filename(index: int, url: str) -> str:
    """Generate safe filename from index. Never use URL path components directly."""
    ext = os.path.splitext(urllib.parse.urlparse(url).path)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        ext = ".jpg"
    return f"{index:03d}{ext}"


def _is_valid_image(file_path: Path) -> bool:
    """Validate file is a real image and not a tracking pixel or error page."""
    if not file_path.exists():
        return False
    if file_path.stat().st_size < MIN_IMAGE_SIZE:
        return False
    try:
        img = Image.open(file_path)
        img.verify()
        return True
    except Exception:
        return False


def download_images(
    image_urls: list[str],
    article_url: str,
    output_base: str = "output/images",
) -> list[str]:
    """
    Download images from URLs to organized local storage.

    Args:
        image_urls: List of image URLs extracted by scraper
        article_url: The article's URL — used for Referer header and slug generation
        output_base: Base directory for image storage (default: output/images)

    Returns:
        List of local file paths for successfully downloaded, validated images.
        Failed downloads are silently skipped.
    """
    if not image_urls:
        return []

    output_dir = _make_output_dir(article_url, output_base)
    results = []
    headers = {"Referer": article_url, "User-Agent": USER_AGENT}

    for index, url in enumerate(image_urls, start=1):
        try:
            # HEAD check for size (optional — not all servers support HEAD)
            try:
                head_resp = httpx.head(url, headers=headers, timeout=5, follow_redirects=True)
                content_length = int(head_resp.headers.get("content-length", 0))
                if content_length > MAX_IMAGE_SIZE:
                    logger.info(f"Skipping {url}: too large ({content_length})")
                    continue
            except Exception:
                pass  # HEAD failed, proceed with GET

            # Download
            response = httpx.get(url, headers=headers, timeout=15, follow_redirects=True)
            if response.status_code != 200 or len(response.content) == 0:
                logger.info(f"Skipping {url}: HTTP {response.status_code}")
                continue

            if len(response.content) > MAX_IMAGE_SIZE:
                logger.info(f"Skipping {url}: body too large")
                continue

            # Save
            filename = _safe_filename(index, url)
            file_path = output_dir / filename
            file_path.write_bytes(response.content)

            # Validate
            if not _is_valid_image(file_path):
                logger.info(f"Removing invalid image: {file_path}")
                file_path.unlink(missing_ok=True)
                continue

            results.append(str(file_path))

        except Exception as e:
            logger.warning(f"Failed to download {url}: {e}")
            continue

    return results
