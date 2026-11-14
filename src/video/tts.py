import os
import time

import requests
from mutagen.mp3 import MP3

VBEE_API_URL = "https://vbee.vn/api/v1/tts"
VBEE_VOICE = "hn_female_ngochuyen_full_48k-fhg"
POLL_INTERVAL = 2  # seconds between status checks
POLL_TIMEOUT = 120  # max seconds to wait for TTS completion


def _format_vbee_error(data: dict) -> str:
    """Return a useful Vbee error message from a non-success API response."""
    error_code = data.get("error_code")
    error_message = data.get("error_message") or data.get("message") or "Unknown error"
    if error_code:
        detail = f"Vbee error {error_code}: {error_message}"
    else:
        detail = f"Vbee error: {error_message}"
    if error_code == 1002:
        detail += " (thường gặp khi tài khoản hết điểm/quota hoặc gói không còn quyền TTS)"
    return detail


def generate_tts(text: str, output_path: str) -> float:
    """Generate Vietnamese TTS audio using Vbee API and return duration in seconds."""
    last_error = None
    for attempt in range(2):
        try:
            return _call_vbee_api(text, output_path)
        except Exception as e:
            last_error = e
            if attempt == 0:
                time.sleep(2)
    raise RuntimeError(f"Vbee TTS failed after retry: {last_error}")


def _call_vbee_api(text: str, output_path: str) -> float:
    """Internal: call Vbee TTS API, poll for result, download audio, return duration."""
    api_token = os.environ.get("VBEE_API_TOKEN")
    app_id = os.environ.get("VBEE_APP_ID")

    if not api_token or not app_id:
        raise RuntimeError("VBEE_API_TOKEN and VBEE_APP_ID must be set in .env file")

    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json",
    }

    payload = {
        "app_id": app_id,
        "input_text": text,
        "voice_code": VBEE_VOICE,
        "callback_url": "https://localhost/callback",
        "audio_type": "mp3",
        "bitrate": 128,
        "speed_rate": 1.0,
    }

    # POST to create TTS request
    resp = requests.post(VBEE_API_URL, json=payload, headers=headers, timeout=30)
    resp.raise_for_status()
    result = resp.json()
    if result.get("status") == 0 or "result" not in result:
        raise RuntimeError(_format_vbee_error(result))

    request_id = result["result"]["request_id"]

    # Poll for completion
    poll_url = f"{VBEE_API_URL}/{request_id}"
    elapsed = 0
    audio_link = None

    while elapsed < POLL_TIMEOUT:
        time.sleep(POLL_INTERVAL)
        elapsed += POLL_INTERVAL

        auth = {"Authorization": f"Bearer {api_token}"}
        poll_resp = requests.get(poll_url, headers=auth, timeout=15)
        poll_resp.raise_for_status()
        poll_data = poll_resp.json()
        if poll_data.get("status") == 0 or "result" not in poll_data:
            raise RuntimeError(_format_vbee_error(poll_data))
        status = poll_data["result"]["status"]

        if status == "SUCCESS":
            audio_link = poll_data["result"]["audio_link"]
            break
        elif status == "FAILED":
            raise RuntimeError(f"Vbee TTS synthesis failed: {status}")
        # Otherwise IN_PROGRESS -- continue polling

    if audio_link is None:
        raise RuntimeError("Vbee TTS timed out waiting for audio")

    # Download audio file
    audio_resp = requests.get(audio_link, timeout=60)
    audio_resp.raise_for_status()
    with open(output_path, "wb") as f:
        f.write(audio_resp.content)

    # Measure duration
    audio = MP3(output_path)
    return audio.info.length


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    test_text = "Xin chao, day la bai kiem tra giong noi Vbee."
    output = "/tmp/test_vbee_tts.mp3"
    d = generate_tts(test_text, output)
    print(f"Generated TTS audio: {output}")
    print(f"Duration: {d:.2f} seconds")
