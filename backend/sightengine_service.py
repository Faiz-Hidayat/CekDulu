import os
import requests


def check_image(image_bytes, filename, consent=False):
    if not consent:
        return {"status": "skipped",
                "reason": "Izin pengguna belum diberikan."}

    api_user = os.getenv("SIGHTENGINE_API_USER")
    api_secret = os.getenv("SIGHTENGINE_API_SECRET")

    if not api_user or not api_secret:
        return {"status": "unavailable",
                "reason": "API Sightengine belum tersedia."}

    try:
        response = requests.post(
            "https://api.sightengine.com/1.0/check.json",
            data={
                "models": "genai,deepfake",
                "api_user": api_user,
                "api_secret": api_secret
            },
            files={"media": (filename, image_bytes)},
            timeout=30
        )

        response.raise_for_status()
        result = response.json()

        if result.get("status") != "success":
            return {"status": "failed"}

        scores = result.get("type", {})

        return {
            "status": "completed",
            "ai_generated": scores.get("ai_generated"),
            "deepfake": scores.get("deepfake")
        }

    except (requests.RequestException, ValueError):
        return {
            "status": "failed",
            "reason": "Pemeriksaan Sightengine gagal."
        }