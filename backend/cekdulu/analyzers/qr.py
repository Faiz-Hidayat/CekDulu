from pathlib import Path

import cv2
import numpy as np

from cekdulu.analyzers.url import validate_url, analyze_url
from cekdulu.image_input import inspect_image


def decode_qr_bytes(data):
    inspect_image(data)
    try:
        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        decoded, _, _ = cv2.QRCodeDetector().detectAndDecode(image) if image is not None else ("", None, None)
    except (cv2.error, UnicodeDecodeError) as error:
        raise ValueError("Kode QR tidak bisa dibaca. Gunakan gambar QR yang jelas.") from error
    if not decoded:
        raise ValueError("Kode QR tidak ditemukan. Unggah gambar yang menampilkan satu kode QR dengan jelas.")
    return decoded


def decode_qr(file_path):
    try:
        return decode_qr_bytes(Path(file_path).read_bytes())
    except OSError as error:
        raise ValueError("Gambar tidak dapat dibaca.") from error


def analyze_qr_content(data, consent=False, *, confirmed=False):
    if validate_url(data):
        result = analyze_url(data, consent)
        result["qr_content"] = data
        result["content_type"] = "url"
        result["confirmed"] = confirmed

        return result

    return {
        "qr_content": data,
        "content_type": "text",
        "confirmed": confirmed,
        "verdict": "INCONCLUSIVE",
        "findings": [
            "QR Code berhasil dibaca.",
            "Isi QR Code bukan URL HTTP atau HTTPS."
        ]
    }


def analyze_qr(file_path, consent=False):
    return analyze_qr_content(decode_qr(file_path), consent, confirmed=consent)
