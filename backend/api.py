"""Jembatan antara website (frontend) dan logika Python (backend).

Jalankan dari folder backend:
    python3 -m uvicorn api:app --reload --port 8000
Lalu buka http://127.0.0.1:8000/docs untuk mencoba API-nya langsung.
"""

import hashlib
import os
import tempfile
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from cekdulu.pipeline import check_message
from cekdulu.report_json import (
    to_case_report,
    to_image_case_report,
    to_url_case_report,
    to_file_case_report,
    to_qr_case_report,
    to_host_case_report,
    to_hash_case_report,
    to_email_case_report,
)
from cekdulu.analyzers.url import analyze_url
from cekdulu.analyzers.host import analyze_host
from cekdulu.analyzers.ocr import extract_text
from cekdulu.incident import incident_plan, scenario_list
from cekdulu.analyzers.eml import MAX_EMAIL_BYTES, EmailError, check_email
from cekdulu.analyzers.file import analyze_file, analyze_hash, is_sha256
from cekdulu.analyzers.qr import analyze_qr
from cekdulu.settings import load_env
from sightengine_service import check_image

load_env()   # kunci API dari backend/.env (lihat .env.example)

app = FastAPI(title="CekDulu Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ] + [
        origin.strip()
        for origin in os.getenv("CEKDULU_CORS_ORIGINS", "").split(",")
        if origin.strip()
    ],
    allow_methods=["POST", "GET"],
    allow_headers=["Content-Type"],
)


class MessageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    consent: bool = False   # izin memeriksa reputasi tautan di pesan
    # "screenshot" bila teks hasil OCR lokal yang sudah dikonfirmasi pengguna
    source: Literal["paste", "screenshot"] = "paste"
    source_name: str = Field(default="", max_length=255)


class URLRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    consent: bool = False


class HashRequest(BaseModel):
    sha256: str = Field(min_length=64, max_length=64)
    consent: bool = False


class HostRequest(BaseModel):
    target: str = Field(min_length=1, max_length=2048)
    consent: bool = False


@app.get("/api/health")
def health():
    return {"status": "ok"}


class IncidentRequest(BaseModel):
    # id kejadian dari GET /api/incident; id yang tidak dikenal diabaikan
    selected: list[Annotated[str, Field(max_length=40)]] = Field(default_factory=list, max_length=20)


@app.get("/api/incident")
def api_incident_scenarios():
    """Daftar kejadian untuk halaman Darurat."""
    return {"scenarios": scenario_list()}


@app.post("/api/incident")
def api_incident_plan(request: IncidentRequest):
    """Langkah aman untuk kejadian yang dipilih: pohon keputusan lokal, tanpa AI dan internet."""
    return incident_plan(request.selected)


@app.post("/api/check-message")
def api_check_message(request: MessageRequest):
    try:
        report = check_message(request.text, request.consent)
    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error)
        )

    return to_case_report(report, request.text.strip(), request.source, request.source_name)


@app.post("/api/check-url")
def api_check_url(request: URLRequest):
    result = analyze_url(
        request.url,
        request.consent
    )

    if result is None:
        raise HTTPException(
            status_code=422,
            detail="Format URL tidak valid."
        )

    return to_url_case_report(result, request.url.strip())


@app.post("/api/check-hash")
def api_check_hash(request: HashRequest):
    if not is_sha256(request.sha256):
        raise HTTPException(
            status_code=422,
            detail="SHA-256 harus 64 karakter heksadesimal (0-9, a-f)."
        )

    return to_hash_case_report(analyze_hash(request.sha256, request.consent))


@app.post("/api/check-host")
def api_check_host(request: HostRequest):
    result = analyze_host(request.target, request.consent)

    if result is None:
        raise HTTPException(
            status_code=422,
            detail="Masukkan alamat IP atau nama domain yang valid."
        )

    return to_host_case_report(result)


@app.post("/api/check-file")
def api_check_file(
    file: UploadFile = File(...),
    consent: bool = Form(False)
):
    # APK asli biasanya lebih besar dari dokumen; hanya manifest-nya yang dibaca.
    is_apk = (file.filename or "").lower().endswith(".apk")
    max_size = (30 if is_apk else 10) * 1024 * 1024
    total_size = 0
    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(
            delete=False
        ) as temp_file:
            temp_path = temp_file.name

            while True:
                chunk = file.file.read(8192)

                if not chunk:
                    break

                total_size += len(chunk)

                if total_size > max_size:
                    raise HTTPException(
                        status_code=413,
                        detail="Ukuran APK maksimal 30 MB." if is_apk else "Ukuran file maksimal 10 MB."
                    )

                temp_file.write(chunk)

        if total_size == 0:
            raise HTTPException(
                status_code=422,
                detail="File kosong."
            )

        result = analyze_file(temp_path, consent, file.filename or "")

        return to_file_case_report(
            result,
            file.filename,
            total_size
        )

    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)

        file.file.close()

@app.post("/api/check-email")
def api_check_email(file: UploadFile = File(...), consent: bool = Form(False)):
    """Email .eml: header, isi, tautan (reputasi hanya dengan izin), dan lampiran (hash lokal)."""
    try:
        data = file.file.read(MAX_EMAIL_BYTES + 1)
    finally:
        file.file.close()
    if not data:
        raise HTTPException(status_code=422, detail="File kosong.")
    if len(data) > MAX_EMAIL_BYTES:
        raise HTTPException(status_code=413, detail="Ukuran email maksimal 10 MB.")
    try:
        result = check_email(data, consent)
    except EmailError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return to_email_case_report(result, file.filename or "email.eml")


@app.post("/api/check-qr")
def api_check_qr(
    file: UploadFile = File(...),
    consent: bool = Form(False)
):
    max_size = 5 * 1024 * 1024
    total_size = 0
    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(delete=False) as temp_file:
            temp_path = temp_file.name

            while True:
                chunk = file.file.read(8192)

                if not chunk:
                    break

                total_size += len(chunk)

                if total_size > max_size:
                    raise HTTPException(
                        status_code=413,
                        detail="Ukuran gambar maksimal 5 MB."
                    )

                temp_file.write(chunk)

        if total_size == 0:
            raise HTTPException(
                status_code=422,
                detail="File gambar kosong."
            )

        result = analyze_qr(temp_path, consent)

        return to_qr_case_report(result, file.filename)

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error)
        )

    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)

        file.file.close()

IMAGE_EXTENSIONS = {
    "image/jpeg": (".jpg", "JPEG"),
    "image/png": (".png", "PNG"),
    "image/webp": (".webp", "WebP"),
}


def image_matches_type(data: bytes, content_type: str) -> bool:
    if content_type == "image/jpeg":
        return data.startswith(b"\xff\xd8\xff")
    if content_type == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    return data.startswith(b"RIFF") and data[8:12] == b"WEBP"


@app.post("/api/extract-text")
def api_extract_text(file: UploadFile = File(...)):
    """Baca teks tangkapan layar secara lokal. Tidak ada data yang dikirim ke luar."""
    max_size = 5 * 1024 * 1024
    if file.content_type not in IMAGE_EXTENSIONS:
        raise HTTPException(status_code=422, detail="Gunakan gambar JPG, PNG, atau WEBP.")
    image_bytes = file.file.read(max_size + 1)
    if len(image_bytes) > max_size:
        raise HTTPException(status_code=413, detail="Ukuran gambar maksimal 5 MB.")
    if not image_matches_type(image_bytes, file.content_type):
        raise HTTPException(status_code=422, detail="Isi file tidak cocok dengan jenis gambarnya.")
    return extract_text(image_bytes)


@app.post("/api/check-image")
def api_check_image(
    file: UploadFile = File(...),
    consent: Annotated[bool, Form()] = False,
    case_report: Annotated[bool, Form()] = False,
    hash_consent: Annotated[bool, Form()] = False,
    scope: Annotated[Literal["authenticity", "security", "combined"] | None, Form()] = None,
):
    max_size = 5 * 1024 * 1024
    raw_scores = not case_report and scope is None
    scope = scope or "combined"

    try:
        if not consent and (raw_scores or scope == "authenticity"):
            raise HTTPException(
                status_code=403,
                detail="Izin pengiriman gambar belum diberikan."
            )

        if file.content_type not in IMAGE_EXTENSIONS:
            raise HTTPException(
                status_code=422,
                detail="Gunakan gambar JPG, PNG, atau WEBP."
            )

        image_bytes = file.file.read(max_size + 1)

        if len(image_bytes) > max_size:
            raise HTTPException(
                status_code=413,
                detail="Ukuran gambar maksimal 5 MB."
            )

        if not image_bytes:
            raise HTTPException(
                status_code=422,
                detail="File gambar kosong."
            )

        if not image_matches_type(image_bytes, file.content_type):
            raise HTTPException(
                status_code=422,
                detail="Isi file tidak cocok dengan format gambar yang dipilih."
            )

        extension, image_format = IMAGE_EXTENSIONS[file.content_type]
        if raw_scores:
            return check_image(image_bytes, "gambar" + extension, consent)

        security = None
        if scope != "authenticity":
            sha256 = hashlib.sha256(image_bytes).hexdigest()
            security = analyze_hash(sha256, hash_consent)
        authenticity = None
        if scope != "security" and consent:
            authenticity = check_image(image_bytes, "gambar" + extension, True)
        return to_image_case_report(
            security, authenticity, file.filename or "Gambar", len(image_bytes), image_format, hash_consent, scope=scope,
        )

    finally:
        file.file.close()
