import os
import requests


def _score(value):
    if type(value) in (int, float) and 0 <= value <= 1:
        return value
    return None


def check_image(image_bytes, filename, consent=False):
    if not consent:
        return {"status": "skipped",
                "reason": "Izin pengguna belum diberikan."}

    api_user = os.getenv("SIGHTENGINE_API_USER")
    api_secret = os.getenv("SIGHTENGINE_API_SECRET")

    if not api_user or not api_secret:
        return {"status": "unavailable",
                "reason": "API Sightengine belum tersedia."}

    failure = {"status": "failed", "reason": "Pemeriksaan Sightengine gagal."}
    try:
        response = requests.post(
            "https://api.sightengine.com/1.0/check.json",
            data={
                "models": "genai,deepfake",
                "api_user": api_user,
                "api_secret": api_secret
            },
            files={"media": (filename, image_bytes)},
            timeout=30,
            allow_redirects=False,
        )

        response.raise_for_status()
        if response.status_code != 200:
            return failure
        result = response.json()
    except (requests.RequestException, ValueError):
        return failure

    if not isinstance(result, dict) or result.get("status") != "success":
        return failure
    scores = result.get("type")
    if not isinstance(scores, dict):
        return failure

    return {
        "status": "completed",
        "ai_generated": _score(scores.get("ai_generated")),
        "deepfake": _score(scores.get("deepfake")),
    }
