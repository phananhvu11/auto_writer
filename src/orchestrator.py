import json
import logging
from pathlib import Path

from src.config import load_config
from src.image_downloader import download_images
from src.scraper import scrape_article
from src.summarizer import SummarizeError, summarize_article

logger = logging.getLogger(__name__)


class PipelineError(Exception):
    """Raised when the pipeline fails at any stage."""

    def __init__(self, message: str, stage: str):
        super().__init__(message)
        self.stage = stage


def process_article(url: str, config: dict | None = None) -> dict:
    """
    Full pipeline: URL → scrape → download images → summarize → JSON output.

    Args:
        url: News article URL
        config: Optional config dict. If None, loads from config.json/.env

    Returns:
        {
            "title": str,
            "content": str,      # Vietnamese summary for TTS
            "images": list[str]  # Local file paths to downloaded images
        }

    Raises:
        PipelineError with .stage indicating where it failed
    """
    if config is None:
        config = load_config()

    # Stage 1: Scrape
    try:
        article = scrape_article(url)
    except Exception as e:
        raise PipelineError(f"Scraping failed: {e}", stage="scrape") from e

    title = article["title"]
    text = article["text"]
    image_urls = article["image_urls"]

    # Stage 2: Download images
    try:
        image_paths = download_images(image_urls, url)
    except Exception as e:
        logger.warning(f"Image download failed: {e}")
        image_paths = []  # Non-blocking — continue without images

    # Stage 3: Summarize
    try:
        summary = summarize_article(text, title=title, config=config)
    except SummarizeError as e:
        raise PipelineError(f"Summarization failed: {e}", stage="summarize") from e

    return {
        "title": title,
        "content": summary,
        "images": image_paths,
    }


def export_json(result: dict, output_path: str | None = None) -> str:
    """
    Export pipeline result as JSON file.

    Args:
        result: Pipeline output dict with title, content, images
        output_path: Optional file path. If None, uses output/{slug}.json

    Returns:
        Path to the written JSON file
    """
    if output_path is None:
        output_dir = Path("output")
        output_dir.mkdir(parents=True, exist_ok=True)
        # Use title slug for filename
        from slugify import slugify

        slug = slugify(result["title"], separator="-", max_length=60)
        output_path = str(output_dir / f"{slug}.json")

    json_str = json.dumps(result, ensure_ascii=False, indent=2)

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(json_str)

    return output_path


def validate_result(result: dict) -> list[str]:
    """
    Validate pipeline result has required fields.

    Returns:
        List of validation errors (empty = valid)
    """
    errors = []

    if "title" not in result or not result["title"]:
        errors.append("Missing or empty 'title'")

    if "content" not in result or not result["content"]:
        errors.append("Missing or empty 'content'")

    if "images" not in result or not isinstance(result["images"], list):
        errors.append("Missing or invalid 'images' (must be list)")

    return errors
