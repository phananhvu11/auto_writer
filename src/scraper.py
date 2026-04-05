import ipaddress
import socket
import urllib.parse

import httpx
import trafilatura
from lxml import html as lxml_html

from src.errors import ErrorCode, ScrapeError

MIN_WORD_COUNT = 100
USER_AGENT = "Mozilla/5.0 (compatible; AutoWriter/1.0)"


def _validate_url(url: str) -> None:
    """Validate URL scheme and block private/local IPs (SSRF protection)."""
    parsed = urllib.parse.urlparse(url)

    if parsed.scheme not in ("http", "https"):
        raise ScrapeError(f"Invalid URL scheme: {parsed.scheme}", ErrorCode.URL_INVALID)

    if not parsed.hostname:
        raise ScrapeError("URL has no hostname", ErrorCode.URL_INVALID)

    try:
        addr_infos = socket.getaddrinfo(parsed.hostname, None)
    except socket.gaierror:
        raise ScrapeError(f"Cannot resolve hostname: {parsed.hostname}", ErrorCode.URL_INVALID)

    for addr_info in addr_infos:
        ip = ipaddress.ip_address(addr_info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_reserved:
            raise ScrapeError(
                f"Blocked private/reserved IP: {ip}", ErrorCode.URL_INVALID
            )


def _fetch_html(url: str) -> str:
    """Fetch page HTML with timeout and error handling."""
    try:
        response = httpx.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=15,
            follow_redirects=True,
        )
    except httpx.RequestError as e:
        raise ScrapeError(f"Connection error: {e}", ErrorCode.FETCH_BLOCKED)

    if response.status_code in (403, 404, 429) or response.status_code >= 500:
        raise ScrapeError(
            f"HTTP {response.status_code}", ErrorCode.FETCH_BLOCKED
        )

    if response.status_code != 200:
        raise ScrapeError(
            f"Unexpected HTTP {response.status_code}", ErrorCode.FETCH_BLOCKED
        )

    return response.text


def _extract_trafilatura(html_content: str, url: str) -> tuple[str, str, list[str]] | None:
    """Try trafilatura extraction. Returns (title, text, image_urls) or None."""
    try:
        result = trafilatura.bare_extraction(html_content, include_images=True, url=url)
    except Exception:
        return None

    if not result:
        return None

    title = result.get("title", "") or ""
    text = result.get("text", "") or ""

    if len(text.split()) < MIN_WORD_COUNT:
        return None

    image_urls = []
    images = result.get("images", [])
    if isinstance(images, list):
        for img in images:
            if isinstance(img, dict) and img.get("src"):
                image_urls.append(img["src"])
            elif isinstance(img, str):
                image_urls.append(img)

    return title, text, image_urls


def _extract_newspaper(url: str) -> tuple[str, str, list[str]] | None:
    """Try newspaper4k extraction. Returns (title, text, image_urls) or None."""
    try:
        import newspaper

        article = newspaper.Article(url)
        article.download()
        article.parse()
    except Exception:
        return None

    title = article.title or ""
    text = article.text or ""

    if len(text.split()) < MIN_WORD_COUNT:
        return None

    image_urls = list(article.images) if article.images else []
    return title, text, image_urls


def _extract_ogmeta(html_content: str, url: str) -> tuple[str, str, list[str]] | None:
    """Last resort: extract og:meta tags. No minimum word count applied."""
    try:
        doc = lxml_html.fromstring(html_content)
    except Exception:
        return None

    og_title = None
    og_description = None
    og_image = None

    for meta in doc.xpath("//meta[@property]"):
        prop = meta.get("property", "")
        content = meta.get("content", "")
        if prop == "og:title" and content:
            og_title = content
        elif prop == "og:description" and content:
            og_description = content
        elif prop == "og:image" and content:
            og_image = content

    if not og_title or not og_description or len(og_description) < 20:
        return None

    image_urls = [og_image] if og_image else []
    return og_title, og_description, image_urls


def scrape_article(url: str) -> dict:
    """
    Scrape a news article from URL.

    Returns:
        {"title": str, "text": str, "image_urls": list[str]}

    Raises:
        ScrapeError with error_code URL_INVALID, FETCH_BLOCKED, or EXTRACTION_EMPTY
    """
    _validate_url(url)
    html_content = _fetch_html(url)

    # Tier 1: trafilatura
    result = _extract_trafilatura(html_content, url)
    if result:
        title, text, image_urls = result
        return {"title": title, "text": text, "image_urls": image_urls}

    # Tier 2: newspaper4k
    result = _extract_newspaper(url)
    if result:
        title, text, image_urls = result
        return {"title": title, "text": text, "image_urls": image_urls}

    # Tier 3: og:meta (last resort, no word count minimum)
    result = _extract_ogmeta(html_content, url)
    if result:
        title, text, image_urls = result
        return {"title": title, "text": text, "image_urls": image_urls}

    raise ScrapeError(
        "No extractable content after all fallbacks", ErrorCode.EXTRACTION_EMPTY
    )
