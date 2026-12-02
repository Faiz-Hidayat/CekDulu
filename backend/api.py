"""Jembatan antara website (frontend) dan logika Python (backend).

Jalankan dari folder backend:
    python3 -m uvicorn api:app --reload --port 8000
Lalu buka http://127.0.0.1:8000/docs untuk mencoba API-nya langsung.
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from cekdulu.pipeline import check_message
from cekdulu.report_json import to_case_report

app = FastAPI(title="CekDulu Backend")

# Izinkan HANYA website lokal kita (Vite di port 5173) untuk memanggil API ini.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["POST", "GET"],
    allow_headers=["Content-Type"],
)


class MessageRequest(BaseModel):
    # Batasi panjang pesan supaya server tidak dibanjiri teks raksasa.
    text: str = Field(min_length=1, max_length=5000)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/check-message")
def api_check_message(request: MessageRequest):
    try:
        report = check_message(request.text)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))
    return to_case_report(report, request.text.strip())
