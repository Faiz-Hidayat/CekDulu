import os
import re
import requests

from cekdulu.progress import progress, timeout_for
from cekdulu.reputation import rate_limit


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
    progress("Meminta penilaian keaslian dari Sightengine", "check-image-authenticity")
    try:
        response = requests.post(
            "https://api.sightengine.com/1.0/check.json",
            data={
                "models": "genai,deepfake",
                "api_user": api_user,
                "api_secret": api_secret
            },
            files={"media": (filename, image_bytes)},
            timeout=timeout_for(20),
            allow_redirects=False,
        )

        if response.status_code in (401, 403):
            return {"status": "failed",
                    "reason": "Kunci API Sightengine ditolak. Periksa SIGHTENGINE_API_USER dan SIGHTENGINE_API_SECRET di backend/.env."}
        if response.status_code == 429:
            return rate_limit(response, "Sightengine")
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

    report = {
        "status": "completed",
        "ai_generated": _score(scores.get("ai_generated")),
        "deepfake": _score(scores.get("deepfake")),
    }
    candidates = scores.get("ai_generators")
    if isinstance(candidates, dict):
        generators = []
        for name, value in candidates.items():
            score = _score(value)
            if isinstance(name, str) and re.fullmatch(r"[a-z0-9_-]{1,40}", name) and score is not None:
                generators.append((name, score))
        if generators:
            report["ai_generators"] = dict(sorted(generators, key=lambda entry: (-entry[1], entry[0]))[:30])
    return report
