import cv2
from cekdulu.analyzers.url import validate_url, analyze_url

def decode_qr(file_path):
    image = cv2.imread(file_path)

    if image is None:
        raise ValueError("Gambar tidak dapat dibaca.")

    detector = cv2.QRCodeDetector()

    data, points, _ = detector.detectAndDecode(image)

    if not data:
        raise ValueError("QR Code tidak ditemukan atau tidak dapat dibaca.")

    return data
def analyze_qr(file_path, consent=False):
    data = decode_qr(file_path)

    if validate_url(data):
        result = analyze_url(data, consent)
        result["qr_content"] = data
        result["content_type"] = "url"

        return result

    return {
        "qr_content": data,
        "content_type": "text",
        "verdict": "INCONCLUSIVE",
        "findings": [
            "QR Code berhasil dibaca.",
            "Isi QR Code bukan URL HTTP atau HTTPS."
        ]
    }