import ipaddress
import re
import socket
import urllib.parse

import httpx
import trafilatura
from lxml import html as lxml_html

from src.errors import ErrorCode, ScrapeError

MIN_WORD_COUNT = 100
USER_AGENT = "Mozilla/5.0 (compatible; AutoWriter/1.0)"


def _clean_text(text: str) -> str:
    """Remove markdown image links, captions, and leftover artifacts."""
    # Remove ![alt](url) markdown images
    text = re.sub(r'!\[([^\]]*)\]\([^)]+\)', '', text)
    # Remove standalone image URLs on their own line
    text = re.sub(r'^https?://\S+\.(jpg|jpeg|png|gif|webp)\S*$', '', text, flags=re.MULTILINE)
    # Remove photo credit lines: "Ảnh: Name" or "Ảnh: Name/Source"
    text = re.sub(r'^Ảnh:\s*.+$', '', text, flags=re.MULTILINE)
    # Remove "Video: Source" lines
    text = re.sub(r'^Video:\s*.+$', '', text, flags=re.MULTILINE)
    # Collapse multiple blank lines
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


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

    # trafilatura 2.0 returns Document object, not dict
    if hasattr(result, "as_dict"):
        title = getattr(result, "title", "") or ""
        text = getattr(result, "text", "") or ""
        image = getattr(result, "image", "") or ""
    else:
        title = result.get("title", "") or ""
        text = result.get("text", "") or ""
        image = result.get("image", "") or ""

    if len(text.split()) < MIN_WORD_COUNT:
        return None

    image_urls = []
    if image:
        image_urls.append(image)

    return title, text, image_urls


def _extract_article_images(html_content: str, url: str) -> list[str]:
    """Extract all meaningful images from article HTML."""
    try:
        doc = lxml_html.fromstring(html_content)
    except Exception:
        return []

    parsed_base = urllib.parse.urlparse(url)
    base_url = f"{parsed_base.scheme}://{parsed_base.netloc}"

    image_urls = []
    seen = set()

    # Skip og:image — it's typically a duplicate of the first article image

    # Get images from article body — common news site patterns
    selectors = [
        "//article//img",
        "//div[contains(@class,'article')]//img",
        "//div[contains(@class,'content')]//img",
        "//div[contains(@class,'body')]//img",
        "//div[contains(@class,'detail')]//img",
        "//div[contains(@class,'fck')]//img",
    ]

    for selector in selectors:
        for img in doc.xpath(selector):
            # Try data-src (lazy load), then src
            src = img.get("data-src") or img.get("src") or ""
            src = src.strip()
            if not src or src.startswith("data:"):
                continue

            # Make absolute URL
            if src.startswith("//"):
                src = parsed_base.scheme + ":" + src
            elif src.startswith("/"):
                src = base_url + src

            # Skip tiny icons, avatars, logos
            width = img.get("width", "")
            height = img.get("height", "")
            if width and width.isdigit() and int(width) < 100:
                continue
            if height and height.isdigit() and int(height) < 100:
                continue

            if src not in seen:
                seen.add(src)
                image_urls.append(src)

    return image_urls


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


def _fallback_title(html_content: str) -> str:
    """Extract title from og:title, <title> tag, or <h1> tag."""
    try:
        doc = lxml_html.fromstring(html_content)

        # Try og:title first
        for meta in doc.xpath("//meta[@property='og:title']"):
            content = meta.get("content", "").strip()
            if content:
                return content

        # Try <title> tag
        title_els = doc.xpath("//title/text()")
        if title_els:
            title = title_els[0].strip()
            # Remove site name suffix like " - VnExpress"
            for sep in [" - ", " | ", " :: ", " – "]:
                if sep in title:
                    title = title.split(sep)[0].strip()
            if title:
                return title

        # Try <h1>
        h1_els = doc.xpath("//h1//text()")
        if h1_els:
            return " ".join(t.strip() for t in h1_els if t.strip())
    except Exception:
        pass

    return "Không có tiêu đề"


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

    # Extract all article images from HTML (shared across tiers)
    all_images = _extract_article_images(html_content, url)

    # Tier 1: trafilatura
    result = _extract_trafilatura(html_content, url)
    if result:
        title, text, image_urls = result
        if not title:
            title = _fallback_title(html_content)
        # Merge: trafilatura images + HTML images, deduplicated
        merged_images = list(dict.fromkeys(image_urls + all_images))
        return {"title": title, "text": _clean_text(text), "image_urls": merged_images}

    # Tier 2: newspaper4k
    result = _extract_newspaper(url)
    if result:
        title, text, image_urls = result
        if not title:
            title = _fallback_title(html_content)
        merged_images = list(dict.fromkeys(image_urls + all_images))
        return {"title": title, "text": _clean_text(text), "image_urls": merged_images}

    # Tier 3: og:meta (last resort, no word count minimum)
    result = _extract_ogmeta(html_content, url)
    if result:
        title, text, image_urls = result
        return {"title": title, "text": _clean_text(text), "image_urls": image_urls}

    raise ScrapeError(
        "No extractable content after all fallbacks", ErrorCode.EXTRACTION_EMPTY
    )
