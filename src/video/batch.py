"""Batch processing: CSV/JSON parsing and per-entry video pipeline."""

import csv
import io
import json as json_module
import os
import urllib.request

from services.overlay import create_title_overlay
from services.tts import generate_tts
from services.video import render_video

REQUIRED_FIELDS = {"image_path", "title", "description"}

DEFAULTS = {
    "bar_color": "#dc1e1e",
    "text_color": "#ffffff",
    "font_size": "52",
    "position": "bottom",
    "format": "tiktok",
}


def format_sse(data: dict, event: str = "message") -> str:
    """Format a dict as an SSE event string."""
    return f"event: {event}\ndata: {json_module.dumps(data)}\n\n"


def parse_batch_file(file_storage) -> list:
    """Parse a CSV or JSON batch file into a list of entry dicts.

    Accepts a Flask FileStorage object. Detects file type by extension.
    Validates required fields and applies defaults for optional fields.
    """
    filename = file_storage.filename or ""
    ext = os.path.splitext(filename)[1].lower()

    if ext == ".csv":
        text_stream = io.TextIOWrapper(file_storage.stream, encoding="utf-8")
        reader = csv.DictReader(text_stream)
        entries = list(reader)
    elif ext == ".json":
        raw = json_module.load(file_storage.stream)
        if not isinstance(raw, list):
            raise ValueError("JSON file must contain an array of objects")
        entries = raw
    else:
        raise ValueError(f"Unsupported file type '{ext}'. Use .csv or .json")

    if not entries:
        raise ValueError("Batch file is empty (no entries)")

    # Validate required fields and apply defaults
    for i, entry in enumerate(entries):
        missing = REQUIRED_FIELDS - set(entry.keys())
        if missing:
            raise ValueError(
                f"Entry {i + 1} missing required fields: {', '.join(sorted(missing))}"
            )
        for key, default_value in DEFAULTS.items():
            if key not in entry or not entry[key]:
                entry[key] = default_value

    return entries


def resolve_image_path(image_path: str, job_id: str) -> str:
    """Resolve an image path: download URLs to uploads/, verify local paths exist."""
    if image_path.startswith("http://") or image_path.startswith("https://"):
        # Extract extension from URL (strip query params first)
        url_path = image_path.split("?")[0]
        _, ext = os.path.splitext(url_path)
        if not ext:
            ext = ".jpg"
        local_path = os.path.join("uploads", f"{job_id}{ext}")
        urllib.request.urlretrieve(image_path, local_path)
        return local_path
    else:
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Image not found: {image_path}")
        return image_path


def process_single_entry(entry: dict, batch_id: str, batch_dir: str, index: int) -> str:
    """Process a single batch entry through the TTS -> overlay -> render pipeline.

    Returns the output video path on success. Raises on failure.
    """
    from app import FORMATS, hex_to_rgba

    job_id = f"{batch_id}_{index:03d}"

    # Resolve image
    image_path = resolve_image_path(entry["image_path"], job_id)
    downloaded_from_url = entry["image_path"].startswith("http://") or entry["image_path"].startswith("https://")

    # Parse entry fields
    bar_color = hex_to_rgba(entry["bar_color"], alpha=230)
    text_color = hex_to_rgba(entry["text_color"], alpha=255)
    font_size = int(entry["font_size"])
    position = entry["position"]
    format_name = entry.get("format", "tiktok")
    width, height = FORMATS.get(format_name, (1080, 1920))

    audio_path = os.path.join("temp", f"{job_id}.mp3")
    overlay_path = None
    output_path = os.path.join(batch_dir, f"{job_id}.mp4")

    try:
        # Step 1: Generate TTS audio
        duration = generate_tts(entry["description"], audio_path)

        # Step 2: Create title overlay
        overlay_path = create_title_overlay(
            entry["title"], width, height, font_size,
            bar_color=bar_color, text_color=text_color, position=position,
        )

        # Step 3: Render video (wrap single image in list for multi-image API)
        render_video(
            [image_path], overlay_path, audio_path, output_path, duration,
            width=width, height=height,
        )

        return output_path
    finally:
        # Clean up temp files
        for tmp in [audio_path, overlay_path]:
            if tmp and os.path.exists(tmp):
                os.remove(tmp)
        # Clean up URL-downloaded images
        if downloaded_from_url and os.path.exists(image_path):
            os.remove(image_path)
