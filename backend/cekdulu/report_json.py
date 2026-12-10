"""Penerjemah: Report (Python) -> CaseReport (format JSON yang dipahami frontend).

Bentuk JSON di sini harus sama persis dengan interface CaseReport di
src/analysis/model.ts. Kalau salah satu nama field beda, tampilan web
tidak bisa membacanya.
"""

import uuid
from dataclasses import replace
from datetime import datetime, timezone

from cekdulu.models import (
    COMPLETED, FAILED, INCONCLUSIVE, NOT_FLAGGED, STRONG_FLAG, SUSPICIOUS, UNSAFE, WARNING,
    Check, Report,
)

SOURCE = "Backend Python CekDulu (lokal)"

ACTION_TEXT = {
    UNSAFE: "Jangan ikuti instruksi, jangan bagikan kode atau data apa pun, lalu blokir pengirimnya.",
    SUSPICIOUS: "Tunda tindakan dan verifikasi lewat kontak resmi yang Anda cari sendiri.",
    NOT_FLAGGED: "Tetap cocokkan pengirim dengan kanal resmi sebelum memberi data pribadi.",
    INCONCLUSIVE: "Jangan buka tautannya dulu. Verifikasi alamat lewat kanal resmi.",
}


def check_entry(check: Check, attempt_id: str) -> dict:
    """Check (Python) -> entri checks[] di CaseReport."""
    entry = {
        "id": check.id,
        "artifactId": check.artifact_id,
        "label": check.label,
        "source": check.source or SOURCE,
        "method": check.method or "static",
        "required": check.required,
        "status": None,
        "coverage": "not_checked",
    }
    if check.status == COMPLETED:
        entry.update(status="completed", coverage="covered", attemptId=attempt_id)
    elif check.status == FAILED:
        entry.update(status="failed", coverage="unavailable", attemptId=attempt_id)
    if check.reason and check.status != COMPLETED:
        entry["reason"] = check.reason
    return entry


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

    # Setiap tautan jadi bahan sendiri, dengan verdict dari analyzer URL.
    for number, link in enumerate(report.link_results, start=1):
        artifacts.append({
            "id": link.artifact_id,
            "kind": "url",
            "label": f"Tautan {number}",
            "parentId": message_id,
            "displayValue": link.display,
            "extractionStatus": "not_needed",
            "verdict": link.verdict,
        })

    checks = [check_entry(check, attempt_id) for check in report.checks]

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

HOST_SOURCES = {
    "check-host-dns": ("Cloudflare DNS (DoH)", "lookup"),
    "check-host-rdap": ("RDAP (rdap.org)", "lookup"),
    "check-host-abuseipdb": ("AbuseIPDB", "lookup"),
}


def to_host_case_report(result) -> dict:
    """Hasil analyze_host -> CaseReport. Konteks domain/IP, maksimal SUSPICIOUS."""
    now = datetime.now(timezone.utc).isoformat()
    attempt_id = str(uuid.uuid4())
    artifact_id = "live-host"
    verdict = result["verdict"]
    target = result["target"]

    checks = []
    for check in result["checks"]:
        source, method = HOST_SOURCES.get(check.id, (SOURCE, "lookup"))
        checks.append(check_entry(replace(check, artifact_id=artifact_id, source=source, method=method), attempt_id))

    evidence = [{
        "id": item.id,
        "checkId": item.check_id,
        "attemptId": attempt_id,
        "signal": item.signal,
        "finding": item.finding,
        "retrievedAt": now,
        "limitations": item.limitations,
    } for item in result["evidence"]]

    flagged_ids = [item.id for item in result["evidence"] if item.signal in (STRONG_FLAG, WARNING)]
    all_required_done = all(check.status == COMPLETED for check in result["checks"] if check.required)

    actions = {
        SUSPICIOUS: "Jangan memasukkan data atau mentransfer uang sebelum memverifikasi pemilik situs lewat kanal resmi.",
        NOT_FLAGGED: "Data pendaftaran hanya konteks. Tetap cek alamat lengkap dan reputasi tautannya.",
        INCONCLUSIVE: "Data konteks belum lengkap. Jangan buka alamat ini sebelum diverifikasi.",
        UNSAFE: "Jangan buka alamat ini.",
    }

    return {
        "id": str(uuid.uuid4()),
        "createdAt": now,
        "mode": "live",
        "status": "completed" if all_required_done else "partial",
        "verdict": verdict,
        "summary": result["summary"],
        "artifacts": [{
            "id": artifact_id,
            "kind": "url",
            "label": "Domain yang diperiksa" if target["kind"] == "domain" else "Alamat IP yang diperiksa",
            "displayValue": target["value"],
            "extractionStatus": "not_needed",
            "verdict": verdict,
        }],
        "checks": checks,
        "evidence": evidence,
        "actions": [{"text": actions[verdict], "evidenceIds": flagged_ids}],
    }


def to_url_case_report(result, url):
    now = datetime.now(timezone.utc).isoformat()
    attempt_id = str(uuid.uuid4())
    artifact_id = "live-url"
    verdict = result["verdict"]

    artifacts = [{
        "id": artifact_id,
        "kind": "url",
        "label": "URL yang diperiksa",
        "displayValue": url,
        "extractionStatus": "not_needed",
        "verdict": verdict
    }]

    checks = []

    for check in result["checks"]:
        is_reputation = check.id == "check-url-reputation"

        entry = {
            "id": check.id,
            "artifactId": artifact_id,
            "label": check.label,
            "source": "VirusTotal" if is_reputation else SOURCE,
            "method": "lookup" if is_reputation else "static",
            "required": check.required,
            "status": None,
            "coverage": "not_checked"
        }

        if check.status == COMPLETED:
            entry["status"] = "completed"
            entry["coverage"] = "covered"
            entry["attemptId"] = attempt_id

        elif check.status == "failed":
            entry["status"] = "failed"
            entry["coverage"] = "unavailable"
            entry["attemptId"] = attempt_id

        if is_reputation:
            reason = result["reputation"].get("reason")

            if reason:
                entry["reason"] = reason

        checks.append(entry)

    evidence = []

    for item in result["evidence"]:
        evidence.append({
            "id": item.id,
            "checkId": item.check_id,
            "attemptId": attempt_id,
            "signal": item.signal,
            "finding": item.finding,
            "retrievedAt": now,
            "limitations": item.limitations
        })

    flagged_ids = [
        item.id for item in result["evidence"]
        if item.signal in (STRONG_FLAG, WARNING)
    ]

    all_required_done = all(
        check.status == COMPLETED
        for check in result["checks"]
        if check.required
    )

    summaries = {
        UNSAFE: "Ditemukan indikasi kuat bahwa URL berbahaya.",
        SUSPICIOUS: "Ditemukan indikasi mencurigakan pada URL.",
        NOT_FLAGGED: "Tidak ditemukan indikasi berbahaya dalam pemeriksaan.",
        INCONCLUSIVE: "Data pemeriksaan belum cukup untuk menyimpulkan keamanan URL."
    }

    actions = {
        UNSAFE: "Jangan buka URL atau masukkan data pribadi.",
        SUSPICIOUS: "Verifikasi URL melalui kanal resmi sebelum membukanya.",
        NOT_FLAGGED: "Tetap berhati-hati sebelum memasukkan data pribadi.",
        INCONCLUSIVE: "Jangan buka URL sebelum melakukan verifikasi lebih lanjut."
    }

    return {
        "id": str(uuid.uuid4()),
        "createdAt": now,
        "mode": "live",
        "status": "completed" if all_required_done else "partial",
        "verdict": verdict,
        "summary": summaries[verdict],
        "artifacts": artifacts,
        "checks": checks,
        "evidence": evidence,
        "actions": [{
            "text": actions[verdict],
            "evidenceIds": flagged_ids
        }]
    }



def to_image_case_report(result, filename):
    now = datetime.now(timezone.utc).isoformat()
    artifact_id = "live-image"
    check_id = "check-image-authenticity"
    attempt_id = str(uuid.uuid4())
    available = result["status"] == "completed"
    ai_generated = result.get("ai_generated") if available else None
    deepfake = result.get("deepfake") if available else None
    scores = {
        name: score for name, score in (("aiGenerated", ai_generated), ("deepfake", deepfake))
        if score is not None
    }

    assessment = "inconclusive"
    if deepfake is not None and deepfake >= 0.8:
        assessment = "possible_manipulated"
    elif ai_generated is not None and ai_generated >= 0.8:
        assessment = "possible_ai_generated"
    elif ai_generated is not None and deepfake is not None and max(ai_generated, deepfake) < 0.2:
        assessment = "no_indication"

    evidence = []
    if scores:
        evidence.append({
            "id": "image-scores",
            "checkId": check_id,
            "attemptId": attempt_id,
            "signal": "unknown",
            "finding": "Sightengine mengembalikan skor indikasi keaslian media.",
            "retrievedAt": now,
            "limitations": [
                "Model deepfake menilai manipulasi wajah pada gambar fotografis.",
                "Skor indikasi tidak memastikan keaslian gambar atau menilai malware dan penipuan.",
                "Ambang label CekDulu: indikasi tinggi ≥ 0,8; tidak ada indikasi jika kedua skor < 0,2.",
            ],
        })

    authenticity = {"assessment": assessment, "evidenceIds": [item["id"] for item in evidence]}
    if scores:
        authenticity["scores"] = scores

    check = {
        "id": check_id,
        "artifactId": artifact_id,
        "label": "Tinjau keaslian gambar",
        "source": "Sightengine",
        "method": "authenticity",
        "required": True,
        "attemptId": attempt_id,
        "consent": {
            "data": "Isi file gambar yang dipilih",
            "recipient": "Sightengine",
            "purpose": "Mendeteksi indikasi gambar AI dan deepfake",
            "visibility": "File gambar dikirim ke layanan pihak ketiga melalui API",
            "decision": "granted",
        },
    }
    if len(scores) == 2:
        check.update(status="completed", coverage="covered")
    elif scores:
        check.update(status="partial", coverage="covered", reason="Sebagian skor tidak tersedia.")
    else:
        check.update(
            status="failed", coverage="unavailable",
            reason=result.get("reason") or "Skor Sightengine tidak dapat diperoleh.",
        )

    return {
        "id": str(uuid.uuid4()),
        "createdAt": now,
        "mode": "live",
        "status": check["status"],
        "verdict": None,
        "summary": check.get("reason") or "Pemeriksaan keaslian gambar selesai.",
        "artifacts": [{
            "id": artifact_id, "kind": "screenshot", "label": "Gambar yang diperiksa",
            "displayValue": filename, "extractionStatus": "not_needed", "authenticity": authenticity,
        }],
        "checks": [check],
        "evidence": evidence,
        "actions": [{
            "text": "Verifikasi sumber gambar sebelum mempercayai atau membagikannya.",
            "evidenceIds": authenticity["evidenceIds"],
        }],
    }


def to_file_case_report(result, filename, size):
    now = datetime.now(timezone.utc).isoformat()
    attempt_id = str(uuid.uuid4())
    artifact_id = "live-file"
    verdict = result["verdict"]

    artifacts = [{
    "id": artifact_id,
    "kind": "file",
    "label": "File yang diperiksa",
    "displayValue": filename,
    "extractionStatus": "not_needed",
    "sha256": result["sha256"],
    "verdict": verdict
}]

    checks = []

    for check in result["checks"]:
        is_reputation = check.id == "check-file-reputation"

        entry = {
            "id": check.id,
            "artifactId": artifact_id,
            "label": check.label,
            "source": "VirusTotal" if is_reputation else SOURCE,
            "method": "lookup" if is_reputation else "static",
            "required": check.required,
            "status": None,
            "coverage": "not_checked"
        }

        if check.status == COMPLETED:
            entry["status"] = "completed"
            entry["coverage"] = "covered"
            entry["attemptId"] = attempt_id

        elif check.status == "failed":
            entry["status"] = "failed"
            entry["coverage"] = "unavailable"
            entry["attemptId"] = attempt_id

        if is_reputation:
            reason = result["reputation"].get("reason")

            if reason:
                entry["reason"] = reason

        checks.append(entry)

    evidence = [{
        "id": "file-hash",
        "checkId": "check-file-hash",
        "attemptId": attempt_id,
        "signal": "unknown",
        "finding": "SHA-256 file berhasil dihitung.",
        "rawResult": (
            f"SHA-256: {result['sha256']}\n"
            f"Ukuran: {size} bytes"
        ),
        "retrievedAt": now,
        "limitations": [
            "Hash tidak menentukan keamanan file secara langsung."
        ]
    }]

    for item in result["evidence"]:
        evidence.append({
            "id": item.id,
            "checkId": item.check_id,
            "attemptId": attempt_id,
            "signal": item.signal,
            "finding": item.finding,
            "retrievedAt": now,
            "limitations": item.limitations
        })

    flagged_ids = [
        item.id for item in result["evidence"]
        if item.signal in (STRONG_FLAG, WARNING)
    ]

    all_required_done = all(
        check.status == COMPLETED
        for check in result["checks"]
        if check.required
    )

    summaries = {
        UNSAFE: "Ditemukan indikasi kuat bahwa file berbahaya.",
        SUSPICIOUS: "Ditemukan indikasi mencurigakan pada file.",
        NOT_FLAGGED: "Tidak ditemukan indikasi berbahaya dalam laporan reputasi file.",
        INCONCLUSIVE: "Data pemeriksaan belum cukup untuk menyimpulkan keamanan file."
    }

    actions = {
        UNSAFE: "Jangan buka atau jalankan file tersebut.",
        SUSPICIOUS: "Verifikasi sumber file sebelum membukanya.",
        NOT_FLAGGED: "Tetap berhati-hati dan pastikan sumber file terpercaya.",
        INCONCLUSIVE: "Verifikasi sumber file dan lakukan pemeriksaan tambahan."
    }

    return {
        "id": str(uuid.uuid4()),
        "createdAt": now,
        "mode": "live",
        "status": "completed" if all_required_done else "partial",
        "verdict": verdict,
        "summary": summaries[verdict],
        "artifacts": artifacts,
        "checks": checks,
        "evidence": evidence,
        "actions": [{
            "text": actions[verdict],
            "evidenceIds": flagged_ids
        }]
    }


def to_qr_case_report(result, filename):
    now = datetime.now(timezone.utc).isoformat()
    attempt_id = str(uuid.uuid4())
    verdict = result["verdict"]

    qr_artifact = {
        "id": "live-qr",
        "kind": "qr",
        "label": "QR Code yang diperiksa",
        "displayValue": filename,
        "extractionStatus": "needs_confirmation",
        "verdict": verdict
    }

    qr_check = {
        "id": "check-qr-decode",
        "artifactId": "live-qr",
        "label": "Pembacaan QR Code",
        "source": SOURCE,
        "method": "static",
        "required": True,
        "status": "completed",
        "coverage": "covered",
        "attemptId": attempt_id
    }

    qr_evidence = {
        "id": "qr-content",
        "checkId": "check-qr-decode",
        "attemptId": attempt_id,
        "signal": "unknown",
        "finding": "QR Code berhasil dibaca.",
        "rawResult": result["qr_content"],
        "retrievedAt": now,
        "limitations": [
            "Pembacaan QR Code tidak menjamin keamanan isinya."
        ]
    }

    if result["content_type"] == "url":
        report = to_url_case_report(
            result, result["qr_content"]
        )

        report["artifacts"].insert(0, qr_artifact)
        report["checks"].insert(0, qr_check)
        report["evidence"].insert(0, qr_evidence)

        return report

    return {
        "id": str(uuid.uuid4()),
        "createdAt": now,
        "mode": "live",
        "status": "completed",
        "verdict": verdict,
        "summary": "QR Code berhasil dibaca, tetapi keamanan isinya belum dapat disimpulkan.",
        "artifacts": [qr_artifact],
        "checks": [qr_check],
        "evidence": [qr_evidence],
        "actions": [{
            "text": "Periksa isi dan sumber QR Code sebelum menggunakannya.",
            "evidenceIds": []
        }]
    }
