import math
import os
import subprocess

from PIL import Image

EFFECT_CYCLE = ["zoom-in", "zoom-out", "pan-left", "pan-right"]
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
OUTRO_PATH = os.path.join(_PROJECT_ROOT, "static", "outro.mp4")
OUTRO_CROSSFADE = 1.0  # seconds


def _crop_image(image_path: str, width: int, height: int,
                crop_x: float, crop_y: float, crop_zoom: float) -> str:
    """Pre-crop image based on user's pan/zoom selection from preview.

    Returns path to cropped temp image. If zoom=1 and pan=center, returns
    a center-cropped image (same as default cover behavior).
    """
    img = Image.open(image_path)
    iw, ih = img.size

    base_scale = max(width / iw, height / ih)

    if crop_zoom >= 1.0:
        # Zoom in: crop source region
        total_scale = base_scale * crop_zoom
        sw = width / total_scale
        sh = height / total_scale
        max_sx = iw - sw
        max_sy = ih - sh
        sx = max(0, min(max_sx, crop_x * max_sx))
        sy = max(0, min(max_sy, crop_y * max_sy))
        cropped = img.crop((int(sx), int(sy), int(sx + sw), int(sy + sh)))
        cropped = cropped.resize((width, height), Image.LANCZOS)
    else:
        # Zoom out: fit image smaller on black background
        fit_scale = base_scale * crop_zoom
        dw = int(iw * fit_scale)
        dh = int(ih * fit_scale)
        dx = int(crop_x * (width - dw))
        dy = int(crop_y * (height - dh))
        cropped = Image.new('RGB', (width, height), (0, 0, 0))
        resized = img.resize((dw, dh), Image.LANCZOS)
        if resized.mode == 'RGBA':
            cropped.paste(resized, (dx, dy), mask=resized.split()[3])
        else:
            cropped.paste(resized, (dx, dy))

    # Convert RGBA to RGB before saving as JPEG
    if cropped.mode == 'RGBA':
        bg = Image.new('RGB', cropped.size, (0, 0, 0))
        bg.paste(cropped, mask=cropped.split()[3])
        cropped = bg

    # Save to temp file
    out_path = image_path + '_cropped.jpg'
    cropped.save(out_path, 'JPEG', quality=95)
    return out_path


def _build_zoompan_filter(
    effect: str, total_frames: int, width: int, height: int, fps: int,
    input_idx: int = 0, output_label: str = "zoomed",
) -> str:
    """Build zoompan filter expression for the given effect preset.

    Supported effects: zoom-in, zoom-out, pan-left, pan-right.
    Falls back to zoom-in for unknown effect names.

    Returns ONLY the zoompan portion with configurable input stream index
    and output label. Does NOT include overlay.
    """
    zoom_increment = 0.3 / total_frames

    presets = {
        "zoom-in": {
            "z": f"min(zoom+{zoom_increment:.6f},1.5)",
            "x": "iw/2-(iw/zoom/2)",
            "y": "ih/2-(ih/zoom/2)",
        },
        "zoom-out": {
            "z": f"if(eq(on,1),1.3,max(1.001,zoom-{zoom_increment:.6f}))",
            "x": "iw/2-(iw/zoom/2)",
            "y": "ih/2-(ih/zoom/2)",
        },
        "pan-left": {
            "z": "1.3",
            "x": f"(iw-iw/zoom)*on/{total_frames}",
            "y": "ih/2-(ih/zoom/2)",
        },
        "pan-right": {
            "z": "1.3",
            "x": f"(iw-iw/zoom)*(1-on/{total_frames})",
            "y": "ih/2-(ih/zoom/2)",
        },
    }

    p = presets.get(effect, presets["zoom-in"])
    return (
        f"[{input_idx}:v]scale=8000:-1,"
        f"zoompan=z='{p['z']}':x='{p['x']}':y='{p['y']}':"
        f"d={total_frames}:s={width}x{height}:fps={fps}"
        f"[{output_label}]"
    )


def compute_image_sequence(
    image_paths: list[str],
    per_image_duration: float,
    crossfade_duration: float,
    audio_duration: float,
) -> list[str]:
    """Repeat images to fill audio duration if needed. Returns expanded list.

    Calculates total video duration as n * D - (n-1) * C where D is per_image_duration
    and C is crossfade_duration. If total >= audio_duration, returns original list.
    Otherwise, computes minimum images needed and builds a looped sequence.
    """
    n = len(image_paths)
    total = n * per_image_duration - max(0, n - 1) * crossfade_duration
    if total >= audio_duration:
        return image_paths

    # Calculate minimum images needed: k * (D - C) + C >= audio_duration
    # k >= (audio_duration - C) / (D - C)
    k = math.ceil((audio_duration - crossfade_duration) / (per_image_duration - crossfade_duration))
    k = max(k, n)  # at least original count

    # Build looped sequence
    return [image_paths[i % n] for i in range(k)]


def _build_multi_image_filter(
    num_images: int,
    overlay_idx: int,
    per_image_duration: float,
    crossfade_duration: float,
    width: int,
    height: int,
    fps: int,
    effects: list[str] | None = None,
) -> str:
    """Build filter_complex string for N images with xfade transitions.

    Each image gets a zoompan filter with auto-rotating Ken Burns effect.
    Multi-image outputs are chained with xfade crossfade transitions.
    The overlay is applied to the final composited stream.
    """
    total_frames = int(per_image_duration * fps)
    parts = []

    # Step 1: zoompan for each image
    for i in range(num_images):
        if effects and i < len(effects) and effects[i] != "auto":
            effect = effects[i]
        else:
            effect = EFFECT_CYCLE[i % len(EFFECT_CYCLE)]
        zp = _build_zoompan_filter(
            effect, total_frames, width, height, fps,
            input_idx=i, output_label=f"v{i}",
        )
        parts.append(zp)

    # Step 2: chain xfade transitions (skip if single image)
    if num_images == 1:
        last_label = "v0"
    else:
        prev = "v0"
        for i in range(1, num_images):
            offset = i * (per_image_duration - crossfade_duration)
            if i < num_images - 1:
                label = f"x{i-1}"
            else:
                label = "xfinal"
            parts.append(
                f"[{prev}][v{i}]xfade=transition=fade"
                f":duration={crossfade_duration}:offset={offset:.3f}[{label}]"
            )
            prev = label
        last_label = prev

    # Step 3: overlay
    parts.append(f"[{last_label}][{overlay_idx}:v]overlay=0:0:format=auto[out]")

    return ";\n".join(parts)


def render_video(
    image_paths: list[str],
    overlay_path: str,
    audio_path: str,
    output_path: str,
    duration: float,
    fps: int = 25,
    width: int = 1080,
    height: int = 1920,
    per_image_duration: float = 7.0,
    crossfade_duration: float = 0.5,
    crops: list[dict] | None = None,
    effects: list[str] | None = None,
    watermark_path: str | None = None,
) -> str:
    """Render final video with multi-image Ken Burns effects, crossfade transitions,
    title overlay, and audio.

    Each image gets an auto-rotating Ken Burns effect (zoom-in, zoom-out, pan-left,
    pan-right cycle). Multiple images are joined with crossfade transitions.
    Images loop from the beginning if audio is longer than total image duration.

    Single image (list of 1) produces video without xfade, same as v1.0 pipeline.

    Returns the output file path.
    """
    if crops is None:
        crops = []

    # Pre-crop images based on per-image crop settings
    cropped_temps = []
    processed_paths = []
    for i, img_path in enumerate(image_paths):
        if i < len(crops):
            crop_data = crops[i]
            cx = crop_data.get("crop_x", 0.5)
            cy = crop_data.get("crop_y", 0.5)
            cz = crop_data.get("crop_zoom", 1.0)
        else:
            cx, cy, cz = 0.5, 0.5, 1.0

        if abs(cz - 1.0) > 0.01 or abs(cx - 0.5) > 0.01 or abs(cy - 0.5) > 0.01:
            cropped_path = _crop_image(img_path, width, height, cx, cy, cz)
            cropped_temps.append(cropped_path)
            processed_paths.append(cropped_path)
        else:
            processed_paths.append(img_path)

    # Compute image sequence (loop if audio is longer than total image duration)
    final_images = compute_image_sequence(
        processed_paths, per_image_duration, crossfade_duration, duration,
    )

    # Calculate input indices for overlay, watermark, and audio
    overlay_idx = len(final_images)
    next_idx = overlay_idx + 1
    if watermark_path:
        watermark_idx = next_idx
        next_idx += 1
    audio_idx = next_idx

    # Build filter graph
    filter_complex = _build_multi_image_filter(
        len(final_images), overlay_idx, per_image_duration, crossfade_duration,
        width, height, fps, effects=effects,
    )

    # Add watermark with fade in (0-1s) and fade out (6-7s)
    if watermark_path:
        fade_in = 1.0
        fade_out_start = 6.0
        fade_out = 1.0
        filter_complex += (
            f";\n[{watermark_idx}:v]fade=t=in:st=0:d={fade_in}:alpha=1,"
            f"fade=t=out:st={fade_out_start}:d={fade_out}:alpha=1[wm];"
            f"[out][wm]overlay=0:0:enable='between(t,0,7)':format=auto[out2]"
        )
        # Rename final output
        filter_complex = filter_complex.replace("[out2]", "[out2]")
        final_out_label = "[out2]"
    else:
        final_out_label = "[out]"

    # Build FFmpeg command
    cmd = ["ffmpeg", "-y"]

    # Add image inputs (each looped for per_image_duration)
    for img_path in final_images:
        cmd.extend([
            "-loop", "1",
            "-t", str(per_image_duration),
            "-framerate", str(fps),
            "-i", img_path,
        ])

    # Add overlay and audio inputs
    cmd.extend(["-i", overlay_path])
    if watermark_path:
        cmd.extend(["-loop", "1", "-t", "7", "-framerate", str(fps), "-i", watermark_path])
    cmd.extend(["-i", audio_path])

    # Filter complex and output mapping
    cmd.extend(["-filter_complex", filter_complex])
    cmd.extend([
        "-map", final_out_label,
        "-map", f"{audio_idx}:a",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "128k",
        "-pix_fmt", "yuv420p",
        "-t", str(duration),
        "-movflags", "+faststart",
        output_path,
    ])

    result = subprocess.run(cmd, capture_output=True, text=True)

    # Clean up cropped temp files
    for tmp in cropped_temps:
        if os.path.exists(tmp):
            os.remove(tmp)

    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg failed: {result.stderr}")

    # Append outro with crossfade (if outro file exists)
    if os.path.exists(OUTRO_PATH):
        _append_outro(output_path, width, height, fps)

    return output_path


def _append_outro(video_path: str, width: int, height: int, fps: int) -> None:
    """Append outro video with crossfade transition to the end of the main video."""
    # Get main video duration
    probe = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", video_path],
        capture_output=True, text=True,
    )
    main_duration = float(__import__('json').loads(probe.stdout)["format"]["duration"])

    xfade_offset = main_duration - OUTRO_CROSSFADE
    tmp_out = video_path + "_with_outro.mp4"

    # Scale outro to match main video dimensions and crossfade
    filter_complex = (
        f"[0:v]fps={fps},setpts=PTS-STARTPTS[v0];"
        f"[1:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},fps={fps},setpts=PTS-STARTPTS[v1];"
        f"[v0][v1]xfade=transition=fade:duration={OUTRO_CROSSFADE}:offset={xfade_offset:.3f}[vout];"
        f"[0:a][1:a]acrossfade=d={OUTRO_CROSSFADE}[aout]"
    )

    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-i", OUTRO_PATH,
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "128k",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        tmp_out,
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        # If outro append fails, keep the original video without outro
        if os.path.exists(tmp_out):
            os.remove(tmp_out)
        return

    # Replace original with version that has outro
    os.replace(tmp_out, video_path)


if __name__ == "__main__":
    print("Video service loaded. Requires image_paths, overlay_path, audio_path to run.")
