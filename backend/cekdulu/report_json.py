"""Penerjemah: Report (Python) -> CaseReport (format JSON yang dipahami frontend).

Bentuk JSON di sini harus sama persis dengan interface CaseReport di
src/analysis/model.ts. Kalau salah satu nama field beda, tampilan web
tidak bisa membacanya.
"""

import uuid
from datetime import datetime, timezone

from cekdulu.analyzers.message import CHECK_ID
from cekdulu.models import COMPLETED, INCONCLUSIVE, NOT_FLAGGED, STRONG_FLAG, SUSPICIOUS, UNSAFE, WARNING, Report

SOURCE = "Backend Python CekDulu (lokal)"

ACTION_TEXT = {
    UNSAFE: "Jangan ikuti instruksi, jangan bagikan kode atau data apa pun, lalu blokir pengirimnya.",
    SUSPICIOUS: "Tunda tindakan dan verifikasi lewat kontak resmi yang Anda cari sendiri.",
    NOT_FLAGGED: "Tetap cocokkan pengirim dengan kanal resmi sebelum memberi data pribadi.",
    INCONCLUSIVE: "Jangan buka tautannya dulu. Verifikasi alamat lewat kanal resmi.",
}


def to_case_report(report: Report, text: str) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    attempt_id = str(uuid.uuid4())
    message_id = "live-message"

    artifacts = [{
        "id": message_id,
        "kind": "message",
        "label": "Pesan yang ditempel",
        "displayValue": text,
        "extractionStatus": "not_needed",
        "verdict": report.verdict,
    }]
    checks = [{
        "id": CHECK_ID,
        "artifactId": message_id,
        "label": "Tinjau konteks pesan",
        "source": SOURCE,
        "method": "context",
        "required": True,
        "status": "completed",
        "coverage": "covered",
        "attemptId": attempt_id,
    }]

    # Setiap link jadi artifact sendiri dengan cek reputasi yang belum dijalankan.
    for number, link in enumerate(report.links, start=1):
        url_id = f"live-url-{number}"
        artifacts.append({
            "id": url_id,
            "kind": "url",
            "label": f"Tautan {number}",
            "parentId": message_id,
            "displayValue": link,
            "extractionStatus": "not_needed",
            "verdict": INCONCLUSIVE,
        })
        checks.append({
            "id": f"check-url-reputation-{number}",
            "artifactId": url_id,
            "label": "Cek reputasi tautan",
            "source": SOURCE,
            "method": "lookup",
            "required": True,
            "status": None,
            "coverage": "not_checked",
            "reason": "Cek reputasi tautan belum tersedia di backend.",
        })

    evidence = []
    for item in report.evidence:
        entry = {
            "id": item.id,
            "checkId": item.check_id,
            "attemptId": attempt_id,
            "signal": item.signal,
            "finding": item.finding,
            "retrievedAt": now,
            "limitations": item.limitations,
        }
        if item.quote:
            entry["rawResult"] = f"Kutipan: “{item.quote}”"
        evidence.append(entry)

    flagged_ids = [item.id for item in report.evidence if item.signal in (STRONG_FLAG, WARNING)]
    all_required_done = all(check.status == COMPLETED for check in report.checks if check.required)

    return {
        "id": str(uuid.uuid4()),
        "createdAt": now,
        "mode": "live",
        "status": "completed" if all_required_done else "partial",
        "verdict": report.verdict,
        "summary": report.summary,
        "artifacts": artifacts,
        "checks": checks,
        "evidence": evidence,
        "actions": [{"text": ACTION_TEXT[report.verdict], "evidenceIds": flagged_ids}],
    }
