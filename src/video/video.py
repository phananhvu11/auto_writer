import math
import os
import subprocess

from PIL import Image, ImageFilter

EFFECT_CYCLE = ["zoom-in", "zoom-out", "pan-left", "pan-right"]
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
OUTRO_PATH = os.path.join(_PROJECT_ROOT, "static", "outro.mp4")
OUTRO_CROSSFADE = 1.0  # seconds
OUTRO_GAP = 1.0  # seconds of black between main video and outro


def _crop_image(
    image_path: str, width: int, height: int, crop_x: float, crop_y: float, crop_zoom: float
) -> tuple[str, bool]:
    """Pre-crop image based on user's pan/zoom selection from preview.

    Returns (path_to_cropped_image, is_precomposed).
    is_precomposed=True when zoom<1 (image has blurred background baked in).
    These images should NOT be upscaled by zoompan's scale=8000 filter.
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
        is_precomposed = False
    else:
        # Zoom out: compose blurred background + foreground
        fit_scale = base_scale * crop_zoom
        dw = int(iw * fit_scale)
        dh = int(ih * fit_scale)
        dx = int(crop_x * (width - dw))
        dy = int(crop_y * (height - dh))
        bg_w = int(iw * base_scale)
        bg_h = int(ih * base_scale)
        bg_x = (width - bg_w) // 2
        bg_y = (height - bg_h) // 2
        bg_resized = img.resize((bg_w, bg_h), Image.LANCZOS)
        # Apply Gaussian blur to background
        bg_resized = bg_resized.filter(ImageFilter.GaussianBlur(radius=30))
        cropped = Image.new("RGB", (width, height), (0, 0, 0))
        if bg_resized.mode == "RGBA":
            cropped.paste(bg_resized, (bg_x, bg_y), mask=bg_resized.split()[3])
        else:
            cropped.paste(bg_resized, (bg_x, bg_y))
        dark = Image.new("RGBA", (width, height), (0, 0, 0, 102))
        cropped = cropped.convert("RGBA")
        cropped = Image.alpha_composite(cropped, dark)
        cropped = cropped.convert("RGB")
        resized = img.resize((dw, dh), Image.LANCZOS)
        if resized.mode == "RGBA":
            cropped.paste(resized, (dx, dy), mask=resized.split()[3])
        else:
            cropped.paste(resized, (dx, dy))
        is_precomposed = True

    # Convert RGBA to RGB before saving as JPEG
    if cropped.mode == "RGBA":
        bg = Image.new("RGB", cropped.size, (0, 0, 0))
        bg.paste(cropped, mask=cropped.split()[3])
        cropped = bg

    # Save to temp file
    out_path = image_path + "_cropped.jpg"
    cropped.save(out_path, "JPEG", quality=95)
    return out_path, is_precomposed


def _build_zoompan_filter(
    effect: str,
    total_frames: int,
    width: int,
    height: int,
    fps: int,
    input_idx: int = 0,
    output_label: str = "zoomed",
    precomposed: bool = False,
) -> str:
    """Build zoompan filter expression for the given effect preset.

    Supported effects: zoom-in, zoom-out, pan-left, pan-right.
    Falls back to zoom-in for unknown effect names.

    When precomposed=True (image already has blurred background baked in at
    target resolution), skip scale=8000 upscale so zoompan sees the full
    composition at z=1.0 instead of zooming into a corner.

    Returns ONLY the zoompan portion with configurable input stream index
    and output label. Does NOT include overlay.
    """
    zoom_increment = 0.2 / total_frames

    presets = {
        "zoom-in": {
            "z": f"min(zoom+{zoom_increment:.6f},1.2)",
            "x": "iw/2-(iw/zoom/2)",
            "y": "ih/2-(ih/zoom/2)",
        },
        "zoom-out": {
            "z": f"if(eq(on,1),1.2,max(1.001,zoom-{zoom_increment:.6f}))",
            "x": "iw/2-(iw/zoom/2)",
            "y": "ih/2-(ih/zoom/2)",
        },
        "pan-left": {
            "z": "1.0",
            "x": f"(iw-iw/zoom)*on/{total_frames}",
            "y": "ih/2-(ih/zoom/2)",
        },
        "pan-right": {
            "z": "1.0",
            "x": f"(iw-iw/zoom)*(1-on/{total_frames})",
            "y": "ih/2-(ih/zoom/2)",
        },
    }

    # Pan effects: use scale+crop with animated position instead of zoompan.
    # zoompan at z=1.0 has zero pan room (viewport = source size).
    # scale+crop pans naturally using the extra pixels from upscaling.
    if effect in ("pan-left", "pan-right"):
        # crop uses 'n' (frame number), not 'on' (zoompan-only variable)
        direction = "n" if effect == "pan-left" else f"({total_frames}-n)"
        if precomposed:
            # Image at target res — slight upscale to create pan headroom
            return (
                f"[{input_idx}:v]scale={width + 200}:-1,"
                f"crop={width}:{height}:"
                f"x='200*{direction}/{total_frames}':"
                f"y='(ih-{height})/2',"
                f"fps={fps}"
                f"[{output_label}]"
            )
        return (
            f"[{input_idx}:v]scale=8000:-1,"
            f"crop={width}:{height}:"
            f"x='(iw-{width})*{direction}/{total_frames}':"
            f"y='(ih-{height})/2',"
            f"fps={fps}"
            f"[{output_label}]"
        )

    p = presets.get(effect, presets["zoom-in"])

    if precomposed:
        # Image is already at target resolution with blurred bg baked in.
        # Skip scale=8000 so zoompan at z=1 shows the full composition.
        return (
            f"[{input_idx}:v]"
            f"zoompan=z='{p['z']}':x='{p['x']}':y='{p['y']}':"
            f"d={total_frames}:s={width}x{height}:fps={fps}"
            f"[{output_label}]"
        )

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
    precomposed: list[bool] | None = None,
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
        is_precomposed = precomposed[i] if precomposed and i < len(precomposed) else False
        zp = _build_zoompan_filter(
            effect,
            total_frames,
            width,
            height,
            fps,
            input_idx=i,
            output_label=f"v{i}",
            precomposed=is_precomposed,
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
                label = f"x{i - 1}"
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
    precomposed_flags = []
    for i, img_path in enumerate(image_paths):
        if i < len(crops):
            crop_data = crops[i]
            cx = crop_data.get("crop_x", 0.5)
            cy = crop_data.get("crop_y", 0.5)
            cz = crop_data.get("crop_zoom", 1.0)
        else:
            cx, cy, cz = 0.5, 0.5, 1.0

        if abs(cz - 1.0) > 0.01 or abs(cx - 0.5) > 0.01 or abs(cy - 0.5) > 0.01:
            cropped_path, is_precomposed = _crop_image(img_path, width, height, cx, cy, cz)
            cropped_temps.append(cropped_path)
            processed_paths.append(cropped_path)
            precomposed_flags.append(is_precomposed)
        else:
            processed_paths.append(img_path)
            precomposed_flags.append(False)

    # Compute image sequence (loop if audio is longer than total image duration)
    final_images = compute_image_sequence(
        processed_paths,
        per_image_duration,
        crossfade_duration,
        duration,
    )
    # Loop precomposed flags to match expanded image sequence
    n_orig = len(processed_paths)
    final_precomposed = [precomposed_flags[i % n_orig] for i in range(len(final_images))]

    # Calculate input indices for overlay, watermark, and audio
    overlay_idx = len(final_images)
    next_idx = overlay_idx + 1
    if watermark_path:
        watermark_idx = next_idx
        next_idx += 1
    audio_idx = next_idx

    # Build filter graph
    filter_complex = _build_multi_image_filter(
        len(final_images),
        overlay_idx,
        per_image_duration,
        crossfade_duration,
        width,
        height,
        fps,
        effects=effects,
        precomposed=final_precomposed,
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
        cmd.extend(
            [
                "-loop",
                "1",
                "-t",
                str(per_image_duration),
                "-framerate",
                str(fps),
                "-i",
                img_path,
            ]
        )

    # Add overlay and audio inputs
    cmd.extend(["-i", overlay_path])
    if watermark_path:
        cmd.extend(["-loop", "1", "-t", "7", "-framerate", str(fps), "-i", watermark_path])
    cmd.extend(["-i", audio_path])

    # Filter complex and output mapping
    cmd.extend(["-filter_complex", filter_complex])
    cmd.extend(
        [
            "-map",
            final_out_label,
            "-map",
            f"{audio_idx}:a",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-pix_fmt",
            "yuv420p",
            "-t",
            str(duration),
            "-movflags",
            "+faststart",
            output_path,
        ]
    )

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
    import json as _json

    # Resolve symlinks for reliable file operations
    real_path = str(os.path.realpath(video_path))
    real_outro = str(os.path.realpath(OUTRO_PATH))
    tmp_out = real_path + "_with_outro.mp4"

    try:
        # Get main video duration
        probe = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", real_path],
            capture_output=True,
            text=True,
        )
        main_duration = float(_json.loads(probe.stdout)["format"]["duration"])

        # Concat approach: main (fade out) + black gap + outro (fade in)
        # More reliable than xfade+tpad — no offset math, no silent failures
        filter_complex = (
            # Main video: normalize SAR, fade to black over last 1s
            f"[0:v]fps={fps},setsar=1,setpts=PTS-STARTPTS,format=yuv420p,"
            f"fade=t=out:st={main_duration - 1:.3f}:d=1[v0];"
            # Black gap
            f"color=c=black:s={width}x{height}:d={OUTRO_GAP}:r={fps},format=yuv420p,setsar=1[gap];"
            # Outro: scale to match, normalize SAR, fade in over first 1s
            f"[1:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},fps={fps},setsar=1,setpts=PTS-STARTPTS,format=yuv420p,"
            f"fade=t=in:st=0:d=1[v1];"
            # Concat video
            f"[v0][gap][v1]concat=n=3:v=1:a=0[vout];"
            # Audio: normalize all to stereo 44100Hz, then concat
            f"[0:a]aresample=44100,pan=stereo|c0=c0|c1=c0,asetpts=PTS-STARTPTS[a0];"
            f"anullsrc=r=44100:cl=stereo,atrim=duration={OUTRO_GAP},asetpts=PTS-STARTPTS[silence];"
            f"[1:a]aresample=44100,pan=stereo|c0=c0|c1=c1,asetpts=PTS-STARTPTS[a1];"
            f"[a0][silence][a1]concat=n=3:v=0:a=1[aout]"
        )

        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            real_path,
            "-i",
            real_outro,
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            tmp_out,
        ]

        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"FFmpeg outro failed: {result.stderr[-500:]}")

        # Replace original with version that has outro
        os.replace(tmp_out, real_path)

    except Exception as e:
        # Log error instead of silently swallowing
        import sys
        print(f"[video] _append_outro FAILED: {e}", file=sys.stderr)
        # Clean up temp file on any error, keep original video
        if os.path.exists(tmp_out):
            os.remove(tmp_out)


if __name__ == "__main__":
    print("Video service loaded. Requires image_paths, overlay_path, audio_path to run.")
