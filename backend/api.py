"""Jembatan antara website (frontend) dan logika Python (backend).

Jalankan dari folder backend:
    python3 -m uvicorn api:app --reload --port 8000
Lalu buka http://127.0.0.1:8000/docs untuk mencoba API-nya langsung.
"""

import hashlib
import hmac
import os
import tempfile
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Request, UploadFile, File, Form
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
from cekdulu.analyzers.qr import analyze_qr_content, decode_qr_bytes
from cekdulu.image_input import inspect_image
from cekdulu.links import display_link, lookup_block_reason, validate_url
from cekdulu.live import run_analysis
from cekdulu.preflight import prepare_text, preview_links
from cekdulu.privacy import safe_text
from cekdulu.progress import progress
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


class CaseCheckState(BaseModel):
    status: Literal["pending", "running", "completed", "partial", "failed", "unsupported", "rate_limited"] | None
    required: bool
    coverage: Literal["covered", "no_data", "not_checked", "unavailable"]


class CaseSummaryRequest(BaseModel):
    verdicts: list[Literal["UNSAFE", "SUSPICIOUS", "NOT_FLAGGED", "INCONCLUSIVE"] | None] = Field(min_length=1, max_length=256)
    checks: list[CaseCheckState] = Field(max_length=2000)


@app.post("/api/case-summary")
def api_case_summary(request: CaseSummaryRequest):
    """Rangkum ulang kasus dari status dan verdict bahan, tanpa menerima bahan mentah."""
    verdicts = set(request.verdicts)
    verdict = next((value for value in ("UNSAFE", "SUSPICIOUS", "INCONCLUSIVE", "NOT_FLAGGED")
                    if value in verdicts), None)
    partial = any(
        check.status in ("partial", "failed", "rate_limited", "unsupported")
        or (check.required and check.status != "completed")
        for check in request.checks
    )
    if verdict == "NOT_FLAGGED" and any(check.required and check.coverage != "covered" for check in request.checks):
        verdict = "INCONCLUSIVE"
    summary = {
        "UNSAFE": "Ada bukti kuat pada salah satu bahan. Jangan lanjutkan tindakan yang diminta.",
        "SUSPICIOUS": "Ada bahan dengan indikasi mencurigakan. Verifikasi sumber melalui kanal resmi.",
        "INCONCLUSIVE": "Sebagian bahan belum memiliki bukti yang cukup. Lihat cakupan tiap pemeriksaan.",
        "NOT_FLAGGED": "Pemeriksaan tercatat tanpa indikasi relevan. Tetap periksa sumber sebelum bertindak.",
        None: "Lihat hasil dan cakupan tiap bahan.",
    }[verdict]
    return {"verdict": verdict, "status": "partial" if partial else "completed", "summary": summary}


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
def api_check_message(request: MessageRequest, http: Request = None):
    def analyze():
        progress("Menilai konteks dan tautan di pesan")
        try:
            report = check_message(request.text, request.consent)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return to_case_report(report, request.text.strip(), request.source, request.source_name)
    return run_analysis(http, analyze)


@app.post("/api/prepare-text")
def api_prepare_text(request: MessageRequest):
    try:
        return prepare_text(request.text, request.source)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post("/api/check-url")
def api_check_url(request: URLRequest, http: Request = None):
    def analyze():
        progress("Memeriksa format dan cakupan URL")
        result = analyze_url(request.url, request.consent)
        if result is None:
            raise HTTPException(status_code=422, detail="Format URL tidak valid. Periksa alamat yang ditempel.")
        return to_url_case_report(result, request.url.strip())
    return run_analysis(http, analyze)


@app.post("/api/check-hash")
def api_check_hash(request: HashRequest, http: Request = None):
    if not is_sha256(request.sha256):
        raise HTTPException(
            status_code=422,
            detail="SHA-256 harus 64 karakter heksadesimal (0-9, a-f)."
        )

    return run_analysis(http, lambda: to_hash_case_report(analyze_hash(request.sha256, request.consent)))


@app.post("/api/check-host")
def api_check_host(request: HostRequest, http: Request = None):
    def analyze():
        result = analyze_host(request.target, request.consent)
        if result is None:
            raise HTTPException(status_code=422, detail="Masukkan alamat IP atau nama domain yang valid.")
        return to_host_case_report(result)
    return run_analysis(http, analyze)


@app.post("/api/check-file")
def api_check_file(
    file: UploadFile = File(...),
    consent: bool = Form(False),
    http: Request = None,
):
    return run_analysis(http, lambda: check_file_upload(file, consent))


def check_file_upload(file, consent):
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
def api_check_email(file: UploadFile = File(...), consent: bool = Form(False), http: Request = None):
    """Email .eml: header, isi, tautan (reputasi hanya dengan izin), dan lampiran (hash lokal)."""
    return run_analysis(http, lambda: check_email_upload(file, consent))


def check_email_upload(file, consent):
    result = read_email(file, consent)
    return to_email_case_report(result, file.filename or "email.eml")


@app.post("/api/prepare-email")
def api_prepare_email(file: UploadFile = File(...)):
    report = read_email(file, False)["report"]
    links, skipped = preview_links(report.links)
    return {"links": links, "skipped": skipped}


def read_email(file, consent):
    try:
        data = file.file.read(MAX_EMAIL_BYTES + 1)
    finally:
        file.file.close()
    if not data:
        raise HTTPException(status_code=422, detail="File kosong.")
    if len(data) > MAX_EMAIL_BYTES:
        raise HTTPException(status_code=413, detail="Ukuran email maksimal 10 MB.")
    try:
        return check_email(data, consent)
    except EmailError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


def read_qr(file):
    try:
        data = file.file.read(5 * 1024 * 1024 + 1)
        if len(data) > 5 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Ukuran gambar QR maksimal 5 MB.")
        content = decode_qr_bytes(data)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    finally:
        file.file.close()
    return content, hashlib.sha256(content.encode()).hexdigest()


@app.post("/api/prepare-qr")
def api_prepare_qr(file: UploadFile = File(...)):
    content, fingerprint = read_qr(file)
    is_url = validate_url(content)
    return {
        "kind": "url" if is_url else "text",
        "display": display_link(content) if is_url else safe_text(content),
        "fingerprint": fingerprint,
        "blocked": lookup_block_reason(content) if is_url else "",
    }


@app.post("/api/check-qr")
def api_check_qr(
    file: UploadFile = File(...),
    consent: bool = Form(False),
    confirmed_fingerprint: str = Form("", max_length=64),
    http: Request = None,
):
    def analyze():
        progress("Membaca ulang tujuan kode QR", "check-qr-decode")
        content, fingerprint = read_qr(file)
        confirmed = bool(confirmed_fingerprint) and hmac.compare_digest(confirmed_fingerprint.encode(), fingerprint.encode())
        if (consent or confirmed_fingerprint) and not confirmed:
            raise HTTPException(status_code=409, detail="Isi kode QR belum dikonfirmasi. Kembali ke Tinjau dan konfirmasi lagi.")
        progress("Isi kode QR terbaca", "check-qr-decode", "completed")
        return to_qr_case_report(analyze_qr_content(content, consent, confirmed=confirmed), file.filename or "Kode QR")
    return run_analysis(http, analyze)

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
    http: Request = None,
):
    return run_analysis(http, lambda: check_image_upload(file, consent, case_report, hash_consent, scope))


def check_image_upload(file, consent, case_report, hash_consent, scope):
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
        progress("Tanda format gambar cocok", "check-image-format", "completed")

        extension, image_format = IMAGE_EXTENSIONS[file.content_type]
        if scope != "security" and consent:
            try:
                inspect_image(image_bytes, image_format)
            except ValueError as error:
                raise HTTPException(status_code=422, detail=str(error)) from error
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
