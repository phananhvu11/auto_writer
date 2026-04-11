import os as _os
import tempfile
import textwrap
import unicodedata

from PIL import Image, ImageDraw, ImageFont

_PROJECT_ROOT = _os.path.dirname(_os.path.dirname(_os.path.dirname(__file__)))
_FONT_DIR = _os.path.join(_PROJECT_ROOT, "static", "fonts")

def _load_font(size, bold=False):
    """Load a Vietnamese-compatible font with fallback chain."""
    if bold:
        font_paths = [
            _os.path.join(_FONT_DIR, "Montserrat-ExtraBold.ttf"),
            _os.path.join(_FONT_DIR, "Montserrat-Bold.ttf"),
        ]
    else:
        font_paths = [
            _os.path.join(_FONT_DIR, "Montserrat-Medium.ttf"),
            _os.path.join(_FONT_DIR, "Montserrat-Regular.ttf"),
        ]
    # System fallbacks
    font_paths += [
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/Library/Fonts/Arial Unicode.ttf",
    ]
    for fp in font_paths:
        try:
            return ImageFont.truetype(fp, size)
        except OSError:
            continue
    return ImageFont.load_default()


def create_title_overlay(
    title: str,
    width: int = 1080,
    height: int = 1920,
    font_size: int = 52,
    padding: int = 30,
    bar_color: tuple = (220, 30, 30, 230),
    text_color: tuple = (255, 255, 255, 255),
    position: str = "bottom",
) -> str:
    """Generate transparent PNG with styled title bar (auto-generated mode)."""
    title = unicodedata.normalize('NFC', title)
    font = _load_font(font_size)

    temp_img = Image.new("RGBA", (1, 1))
    temp_draw = ImageDraw.Draw(temp_img)
    chars_per_line = int((width - padding * 2) / (font_size * 0.55))
    # Respect explicit \n line breaks from user, then wrap each line
    wrapped = "\n".join(
        textwrap.fill(line, width=chars_per_line)
        for line in title.split("\n")
    )
    bbox = temp_draw.multiline_textbbox((0, 0), wrapped, font=font)
    text_height = bbox[3] - bbox[1]
    text_width = bbox[2] - bbox[0]

    bar_height = text_height + (padding * 2)
    if position == "top":
        bar_y = 0
    elif position == "middle":
        bar_y = (height - bar_height) // 2
    else:
        bar_y = height - bar_height

    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    draw.rectangle([0, bar_y, width, bar_y + bar_height], fill=bar_color)
    text_x = (width - text_width) // 2
    text_y = bar_y + padding
    draw.multiline_text(
        (text_x, text_y), wrapped,
        font=font, fill=text_color, align="center"
    )

    tmp = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
    overlay.save(tmp.name, "PNG")
    tmp.close()
    return tmp.name


def _find_opaque_boundary(image):
    """Scan overlay PNG from top to find the first row with significant opacity.

    Returns the Y coordinate where the overlay's opaque content starts.
    Scans the LEFT 60% of each row (right side may have small decorative elements).
    """
    w, h = image.size
    pixels = image.load()
    scan_width = int(w * 0.6)
    for y in range(h):
        opaque_count = 0
        for x in range(scan_width):
            if pixels[x, y][3] > 30:  # alpha > 30
                opaque_count += 1
        # Row is "opaque" if >10% of scanned pixels are non-transparent
        if opaque_count > scan_width * 0.1:
            return y
    return int(h * 0.5)  # fallback: middle


def _find_logo_bottom(image, opaque_start):
    """Find where the logo/banner section ends by scanning for a gap or
    transition below the opaque boundary. Looks for the bottom edge of
    the first content block (logo area).

    Returns Y coordinate just below the logo section.
    """
    _w, h = image.size

    logo_height_estimate = int(h * 0.08)
    return opaque_start + logo_height_estimate


def create_template_overlay(
    title: str,
    template_path: str,
    date_text: str = "",
    width: int = 1080,
    height: int = 1920,
    title_font_size: int = 48,
    date_font_size: int = 27,
    text_color: tuple = (255, 255, 255, 255),
    right_safe_margin: int = 150,
    watermark_source: str = "",
    watermark_credit: str = "",
) -> str:
    """Generate overlay by compositing title + date onto a user-provided PNG template.

    Auto-detects where the overlay's opaque content starts (logo/banner),
    places date + title just below that. Adds right safe margin to avoid
    TikTok/YouTube action buttons.
    """
    title = unicodedata.normalize('NFC', title)
    # Load and resize template to match output dimensions
    template = Image.open(template_path).convert("RGBA")
    if template.size != (width, height):
        template = template.resize((width, height), Image.LANCZOS)

    draw = ImageDraw.Draw(template)

    scale_x = width / 1080
    scale_y = height / 1920
    left_pad = int(55 * scale_x)
    right_margin = int(right_safe_margin * scale_x)
    t_font_size = int(title_font_size * scale_x)
    d_font_size = int(date_font_size * scale_x)

    # Measure title first to calculate layout from bottom up
    title_font = _load_font(t_font_size, bold=True)
    title_upper = title.upper()
    max_text_width = width - left_pad - right_margin
    # Respect explicit \n line breaks, then auto-wrap each line
    lines = []
    for paragraph in title_upper.split('\n'):
        words = paragraph.split(' ')
        line = ''
        for w in words:
            test = f"{line} {w}".strip() if line else w
            bbox = draw.textbbox((0, 0), test, font=title_font)
            if bbox[2] - bbox[0] > max_text_width and line:
                lines.append(line)
                line = w
            else:
                line = test
        if line:
            lines.append(line)

    line_height = int(t_font_size * 1.25)

    # Date sits 350px below where the overlay's opaque content starts
    opaque_start = _find_opaque_boundary(template)
    date_y = opaque_start + int(350 * scale_y)

    # Draw date with rounded dark background pill (text vertically centered)
    date_bottom = date_y
    if date_text:
        date_font = _load_font(d_font_size)
        date_display = f"Ngày đăng: {date_text}"
        dbbox = draw.textbbox((0, 0), date_display, font=date_font)
        dtw = dbbox[2] - dbbox[0]
        dth = dbbox[3] - dbbox[1]
        dt_y_offset = dbbox[1]
        pill_pad_x = int(14 * scale_x)
        pill_pad_y = int(8 * scale_y)
        pill_r = int(6 * scale_x)
        pill_h = dth + pill_pad_y * 2
        pill_top = date_y
        draw.rounded_rectangle(
            [left_pad, pill_top,
             left_pad + dtw + pill_pad_x * 2, pill_top + pill_h],
            radius=pill_r,
            fill=(0, 0, 0, 128),
        )
        text_y = pill_top + pill_pad_y - dt_y_offset
        draw.text((left_pad + pill_pad_x, text_y), date_display, font=date_font, fill=text_color)
        date_bottom = pill_top + pill_h

    # Title sits 100px below date pill
    title_y = date_bottom + int(100 * scale_y)

    # Draw title lines
    for i, ln in enumerate(lines):
        draw.text((left_pad, title_y + i * line_height), ln, font=title_font, fill=text_color)

    # Save
    tmp = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
    template.save(tmp.name, "PNG")
    tmp.close()
    return tmp.name


def create_watermark_overlay(
    watermark_source: str = "",
    watermark_credit: str = "",
    width: int = 1080,
    height: int = 1920,
    text_color: tuple = (255, 255, 255, 255),
) -> str | None:
    """Generate a transparent PNG with watermark text (Nguồn/Ảnh) only.

    Returns the temp file path, or None if no watermark text provided.
    """
    wm_lines = []
    if watermark_source:
        wm_lines.append(f"Theo: {watermark_source}")
    if watermark_credit:
        wm_lines.append(f"Ảnh: {watermark_credit}")
    if not wm_lines:
        return None

    scale_x = width / 1080
    scale_y = height / 1920
    left_pad = int(55 * scale_x)

    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    wm_font_size = int(27 * scale_x)
    wm_font = _load_font(wm_font_size)
    wm_pad_x = int(10 * scale_x)
    wm_pad_y = int(6 * scale_y)
    wm_line_gap = int(4 * scale_y)
    wm_top = int(120 * scale_y)
    wm_x = left_pad
    cur_y = wm_top
    for wm_text in wm_lines:
        bbox = draw.textbbox((0, 0), wm_text, font=wm_font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        t_offset = bbox[1]
        bg_h = th + wm_pad_y * 2
        draw.rounded_rectangle(
            [wm_x, cur_y, wm_x + tw + wm_pad_x * 2, cur_y + bg_h],
            radius=int(4 * scale_x),
            fill=(0, 0, 0, 160),
        )
        pos = (wm_x + wm_pad_x, cur_y + wm_pad_y - t_offset)
        draw.text(pos, wm_text, font=wm_font, fill=text_color)
        cur_y += bg_h + wm_line_gap

    tmp = tempfile.NamedTemporaryFile(suffix='_wm.png', delete=False)
    overlay.save(tmp.name, "PNG")
    tmp.close()
    return tmp.name


if __name__ == "__main__":
    path = create_title_overlay("Breaking News: Test Title")
    print(f"Overlay saved to: {path}")
