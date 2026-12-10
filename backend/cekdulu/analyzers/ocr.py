"""Baca teks dari tangkapan layar secara lokal (tanpa layanan eksternal).

Tangkapan layar chat sering berisi percakapan pribadi, jadi teksnya dibaca di
server CekDulu sendiri memakai RapidOCR (model ONNX yang ikut terpasang).
Hasilnya selalu dikembalikan ke pengguna untuk diperiksa dan dikoreksi dulu
sebelum dicek sebagai pesan; OCR bisa salah baca.
"""

import logging

import cv2
import numpy as np

from cekdulu.image_input import inspect_image

MAX_SIDE = 2000          # gambar besar diperkecil agar cepat dan hemat memori
MIN_SCORE = 0.5          # baris dengan keyakinan rendah dibuang
MAX_CHARS = 4000         # sama dengan batas kolom teks di web
LINE_TOLERANCE = 0.6     # kotak yang tingginya bertumpuk >60% dianggap satu baris

_engine = None


def _get_engine():
    """Muat model sekali saja (butuh ~0,5 detik). None bila pustaka belum terpasang."""
    global _engine
    if _engine is None:
        try:
            from rapidocr import RapidOCR
        except ImportError:
            return None
        logging.getLogger("RapidOCR").setLevel(logging.WARNING)
        _engine = RapidOCR()
    return _engine


def decode_image(image_bytes):
    """Bytes -> gambar OpenCV yang sudah diperkecil, atau None bila bukan gambar."""
    image = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        return None
    height, width = image.shape[:2]
    scale = MAX_SIDE / max(height, width)
    if scale < 1:
        image = cv2.resize(image, (max(1, int(width * scale)), max(1, int(height * scale))), interpolation=cv2.INTER_AREA)
    return image


def group_lines(items):
    """Susun potongan teks (kotak, teks, skor) menjadi baris dari atas ke bawah, kiri ke kanan.

    OCR mengembalikan potongan per kotak. Dua potongan yang sejajar secara vertikal
    (misalnya nama pengirim dan jam di chat) digabung menjadi satu baris.
    """
    boxes = []
    for box, text, score in items:
        if score < MIN_SCORE or not text.strip():
            continue
        ys = [point[1] for point in box]
        xs = [point[0] for point in box]
        boxes.append({"top": min(ys), "bottom": max(ys), "left": min(xs), "text": text.strip()})

    boxes.sort(key=lambda b: (b["top"], b["left"]))
    lines = []
    for box in boxes:
        line = lines[-1] if lines else None
        if line:
            overlap = min(line["bottom"], box["bottom"]) - max(line["top"], box["top"])
            height = min(line["bottom"] - line["top"], box["bottom"] - box["top"]) or 1
            if overlap / height > LINE_TOLERANCE:
                line["parts"].append(box)
                line["bottom"] = max(line["bottom"], box["bottom"])
                continue
        lines.append({"top": box["top"], "bottom": box["bottom"], "parts": [box]})

    return [" ".join(part["text"] for part in sorted(line["parts"], key=lambda p: p["left"])) for line in lines]


def extract_text(image_bytes, engine=None):
    """Return {"status", "text", "lines", "confidence", "reason"}.

    status: completed (ada teks), empty (tidak ada teks terbaca),
    unavailable (pustaka OCR belum terpasang), failed (gambar rusak/galat).
    """
    try:
        inspect_image(image_bytes)
        image = decode_image(image_bytes)
    except (ValueError, cv2.error) as error:
        reason = str(error) if isinstance(error, ValueError) else "Gambar tidak dapat dibaca."
        return {"status": "failed", "text": "", "lines": 0, "confidence": None, "reason": reason}
    if image is None:
        return {"status": "failed", "text": "", "lines": 0, "confidence": None,
                "reason": "Gambar tidak dapat dibaca."}

    try:
        engine = engine or _get_engine()
        if engine is None:
            return {"status": "unavailable", "text": "", "lines": 0, "confidence": None,
                    "reason": "Pembaca teks belum tersedia di server. Tempel teks secara manual atau hubungi pengelola CekDulu."}
        result = engine(image)
        boxes, texts, scores = result.boxes, result.txts, result.scores
    except Exception:  # model bisa gagal pada gambar ganjil; jangan bocorkan detailnya
        return {"status": "failed", "text": "", "lines": 0, "confidence": None,
                "reason": "Teks pada gambar gagal dibaca."}

    if boxes is None or not texts:
        return {"status": "empty", "text": "", "lines": 0, "confidence": None,
                "reason": "Tidak ada teks yang terbaca pada gambar."}

    kept = [score for score in scores if score >= MIN_SCORE]
    lines = group_lines(zip(boxes.tolist(), texts, scores))
    if not lines:
        return {"status": "empty", "text": "", "lines": 0, "confidence": None,
                "reason": "Teks pada gambar terlalu samar untuk dibaca."}

    text = "\n".join(lines)[:MAX_CHARS]
    return {
        "status": "completed",
        "text": text,
        "lines": len(lines),
        "confidence": round(sum(kept) / len(kept), 2),
        "reason": "",
    }
