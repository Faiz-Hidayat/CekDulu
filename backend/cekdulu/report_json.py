"""Penerjemah: Report (Python) -> CaseReport (format JSON yang dipahami frontend).

Bentuk JSON di sini harus sama persis dengan interface CaseReport di
src/analysis/model.ts. Kalau salah satu nama field beda, tampilan web
tidak bisa membacanya.
"""

import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from cekdulu.links import display_link
from cekdulu.privacy import safe_filename as clean_filename, safe_text

from cekdulu.models import (
    COMPLETED, FAILED, INCONCLUSIVE, NOT_CHECKED, NOT_FLAGGED, RATE_LIMITED, STRONG_FLAG, SUSPICIOUS, UNSAFE, WARNING,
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
        "coverage": check.evidence_coverage(),
    }
    if check.status == COMPLETED:
        entry.update(status="completed", attemptId=attempt_id)
    elif check.status == FAILED:
        entry.update(status="failed", attemptId=attempt_id)
    elif check.status == RATE_LIMITED:
        entry.update(status="rate_limited", attemptId=attempt_id)
    if check.reason:
        entry["reason"] = safe_text(check.reason)
    if check.method == "lookup" and check.status in (FAILED, RATE_LIMITED):
        entry["retryable"] = True
        if check.retry_at:
            entry["retryAt"] = check.retry_at
        elif check.status == RATE_LIMITED:
            entry["retryAt"] = (datetime.now(timezone.utc) + timedelta(minutes=1)).isoformat()
    return entry


def safe_filename(name: str) -> str:
    return clean_filename(name, "Gambar")


def case_status(checks):
    return "partial" if any(
        check.status in (FAILED, RATE_LIMITED) or (check.required and check.status != COMPLETED)
        for check in checks
    ) else "completed"


def to_case_report(report: Report, text: str, source: str = "paste", source_name: str = "") -> dict:
    now = datetime.now(timezone.utc).isoformat()
    attempt_id = str(uuid.uuid4())
    message_id = "live-message"
    from_screenshot = source == "screenshot"

    artifacts = [{
        "id": message_id,
        "kind": "message",
        "label": "Teks dari tangkapan layar" if from_screenshot else "Pesan yang ditempel",
        "displayValue": safe_text(text),
        "extractionStatus": "confirmed" if from_screenshot else "not_needed",
        "verdict": report.verdict,
    }]
    if from_screenshot:
        # Asal bukti: Tangkapan layar -> Teks -> Tautan (DESIGN.md).
        artifacts[0]["parentId"] = "live-screenshot"
        artifacts.insert(0, {
            "id": "live-screenshot",
            "kind": "screenshot",
            "label": "Tangkapan layar",
            "displayValue": safe_filename(source_name),
            "extractionStatus": "confirmed",
        })

    # Setiap tautan jadi bahan sendiri, dengan verdict dari analyzer URL.
    for number, link in enumerate(report.link_results, start=1):
        artifacts.append({
            "id": link.artifact_id,
            "kind": "url",
            "label": f"Tautan {number}",
            "parentId": message_id,
            "displayValue": display_link(link.display),
            "extractionStatus": "not_needed",
            "verdict": link.verdict,
        })

    checks = [check_entry(check, attempt_id) for check in report.checks]

    evidence = []
    if from_screenshot:
        checks.insert(0, {
            "id": "check-screenshot-ocr",
            "artifactId": "live-screenshot",
            "label": "Baca teks tangkapan layar",
            "source": "OCR lokal CekDulu",
            "method": "extraction",
            "required": True,
            "status": "completed",
            "coverage": "covered",
            "attemptId": attempt_id,
        })
        evidence.append({
            "id": "screenshot-ocr",
            "checkId": "check-screenshot-ocr",
            "attemptId": attempt_id,
            "signal": "unknown",
            "finding": "Teks dibaca dengan OCR lokal di server CekDulu, lalu diperiksa pengguna sebelum dicek.",
            "retrievedAt": now,
            "limitations": [
                "OCR bisa salah membaca huruf, angka, atau tautan. Pemeriksaan memakai teks yang Anda konfirmasi.",
                "Gambar tidak dikirim ke layanan eksternal untuk dibaca.",
            ],
        })
    for item in report.evidence:
        entry = {
            "id": item.id,
            "checkId": item.check_id,
            "attemptId": attempt_id,
            "signal": item.signal,
            "finding": safe_text(item.finding),
            "retrievedAt": now,
            "limitations": item.limitations,
        }
        if item.quote:
            entry["rawResult"] = f"Kutipan: “{safe_text(item.quote)}”"
        if item.raw:
            entry["rawResult"] = safe_text(item.raw)
        evidence.append(entry)

    flagged_ids = [item.id for item in report.evidence if item.signal in (STRONG_FLAG, WARNING)]

    return {
        "id": str(uuid.uuid4()),
        "createdAt": now,
        "mode": "live",
        "status": case_status(report.checks),
        "verdict": report.verdict,
        "summary": report.summary,
        "artifacts": artifacts,
        "checks": checks,
        "evidence": evidence,
        "actions": [{"text": ACTION_TEXT[report.verdict], "evidenceIds": flagged_ids}],
    }

def to_email_case_report(result: dict, filename: str) -> dict:
    """Email (.eml): Email -> Isi email -> Tautan, plus lampiran sebagai bahan terpisah."""
    report = result["report"]
    data = to_case_report(report, result["display_text"])
    message = next(artifact for artifact in data["artifacts"] if artifact["id"] == "live-message")
    message.update(label="Isi email", parentId="live-email")
    subject = result["subject"]
    email = {
        "id": "live-email",
        "kind": "file",
        "label": "Email (.eml)",
        "displayValue": safe_text(f"{subject} · dari {result['from']}") if subject else clean_filename(filename),
        "extractionStatus": "not_needed",
        "verdict": report.verdict,
    }
    attachments = [{
        "id": f"live-attachment-{number}",
        "kind": "file",
        "label": f"Lampiran {number}",
        "parentId": "live-email",
        "displayValue": clean_filename(item["name"]),
        "extractionStatus": "not_needed",
        "sha256": item["sha256"],
    } for number, item in enumerate(result["attachments"], start=1)]
    data["artifacts"] = [email, *data["artifacts"], *attachments]
    return data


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
        "finding": safe_text(item.finding),
        "retrievedAt": now,
        "limitations": item.limitations,
    } for item in result["evidence"]]

    flagged_ids = [item.id for item in result["evidence"] if item.signal in (STRONG_FLAG, WARNING)]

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
        "status": case_status(result["checks"]),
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
        "displayValue": display_link(url),
        "extractionStatus": "not_needed",
        "verdict": verdict
    }]

    reason = result["reputation"].get("reason", "")
    checks = [
        check_entry(replace(
            check,
            artifact_id=artifact_id,
            source=check.source or ("VirusTotal" if check.id == "check-url-reputation" else ""),
            method=check.method or ("lookup" if check.id == "check-url-reputation" else "static"),
            reason=check.reason or (reason if check.id == "check-url-reputation" else ""),
        ), attempt_id)
        for check in result["checks"]
    ]

    evidence = []

    for item in result["evidence"]:
        evidence.append({
            "id": item.id,
            "checkId": item.check_id,
            "attemptId": attempt_id,
            "signal": item.signal,
            "finding": safe_text(item.finding),
            "retrievedAt": now,
            "limitations": item.limitations
        })

    flagged_ids = [
        item.id for item in result["evidence"]
        if item.signal in (STRONG_FLAG, WARNING)
    ]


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
        "status": case_status(result["checks"]),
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



def _image_security_report(security, filename, size, image_format, hash_consent):
    report = to_file_case_report(security, filename, size, artifact_id="live-image")
    now = report["createdAt"]
    artifact = report["artifacts"][0]

    format_attempt = str(uuid.uuid4())
    report["checks"].insert(0, {
        "id": "check-image-format",
        "artifactId": artifact["id"],
        "label": "Validasi format gambar",
        "source": SOURCE,
        "method": "static",
        "required": True,
        "status": "completed",
        "coverage": "covered",
        "attemptId": format_attempt,
    })
    report["evidence"].insert(0, {
        "id": "image-format",
        "checkId": "check-image-format",
        "attemptId": format_attempt,
        "signal": "unknown",
        "finding": f"Tanda format file cocok dengan {image_format}.",
        "retrievedAt": now,
        "limitations": ["Cek ini membaca tanda format file. Teks, tautan, dan kode QR dalam gambar berada di luar cakupannya."],
    })
    reputation_check = next(check for check in report["checks"] if check["id"] == "check-file-reputation")
    reputation_check["consent"] = {
        "data": "Hash SHA-256 gambar",
        "recipient": "VirusTotal dan Kaspersky OpenTIP",
        "purpose": "Mencocokkan reputasi file gambar",
        "visibility": "Hanya hash yang dikirim ke VirusTotal dan Kaspersky OpenTIP",
        "decision": "granted" if hash_consent else "declined",
    }
    if report["verdict"] == INCONCLUSIVE:
        if not hash_consent:
            reason = "Reputasi VirusTotal dilewati karena izin belum diberikan."
        else:
            reason = reputation_check.get("reason", "VirusTotal belum memiliki hasil pemindaian yang cukup.")
        report["summary"] = f"Format dan SHA-256 sudah diperiksa. {reason}"
    return report


def to_image_case_report(security, result, filename, size, image_format, hash_consent, *, scope):
    if scope == "authenticity":
        report = {
            "id": str(uuid.uuid4()),
            "createdAt": datetime.now(timezone.utc).isoformat(),
            "mode": "live",
            "verdict": None,
            "summary": "",
            "artifacts": [{
                "id": "live-image", "displayValue": clean_filename(filename), "extractionStatus": "not_needed",
            }],
            "checks": [],
            "evidence": [],
            "actions": [],
        }
    else:
        report = _image_security_report(security, filename, size, image_format, hash_consent)

    report["imageScope"] = scope
    artifact = report["artifacts"][0]
    artifact.update(
        kind="screenshot",
        label="Gambar yang diperiksa",
        imageInfo={"format": image_format, "size": size},
    )
    if scope == "security":
        return report

    now = report["createdAt"]
    check_id = "check-image-authenticity"
    attempt_id = str(uuid.uuid4())
    available = result is not None and result["status"] == "completed"
    ai_generated = result.get("ai_generated") if available else None
    deepfake = result.get("deepfake") if available else None
    generators = result.get("ai_generators") if available else None
    scores = {
        name: score for name, score in (("aiGenerated", ai_generated), ("deepfake", deepfake))
        if score is not None
    }

    assessment = "not_checked" if result is None else "inconclusive"
    if deepfake is not None and deepfake >= 0.8:
        assessment = "possible_manipulated"
    elif ai_generated is not None and ai_generated >= 0.8:
        assessment = "possible_ai_generated"
    elif ai_generated is not None and deepfake is not None and max(ai_generated, deepfake) < 0.2:
        assessment = "no_indication"

    evidence = []
    if scores or generators:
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
    if generators:
        authenticity["generators"] = generators
    artifact["authenticity"] = authenticity

    check = {
        "id": check_id,
        "artifactId": artifact["id"],
        "label": "Tinjau keaslian gambar",
        "source": "Sightengine",
        "method": "authenticity",
        "required": scope == "authenticity",
        "consent": {
            "data": "Isi file gambar yang dipilih",
            "recipient": "Sightengine",
            "purpose": "Mendeteksi indikasi gambar AI dan deepfake",
            "visibility": "File gambar dan metadata yang melekat dikirim ke Sightengine",
            "decision": "granted" if result is not None else "declined",
        },
    }
    if result is None:
        check.update(status=None, coverage="not_checked", reason="Izin pengiriman gambar belum diberikan.")
    elif len(scores) == 2:
        check.update(status="completed", coverage="covered", attemptId=attempt_id)
    elif scores or generators:
        check.update(status="partial", coverage="covered", attemptId=attempt_id, reason="Sebagian skor tidak tersedia.")
    elif result["status"] == "rate_limited":
        check.update(status="rate_limited", coverage="unavailable", attemptId=attempt_id,
                     reason=result["reason"], retryAt=result["retry_at"])
    else:
        check.update(
            status="failed", coverage="unavailable", attemptId=attempt_id,
            reason=result.get("reason") or "Skor Sightengine tidak dapat diperoleh.",
        )
    if scope == "authenticity":
        report["status"] = check["status"] or "partial"
    elif result is not None and check["status"] != "completed":
        report["status"] = "partial"

    report["checks"].append(check)
    report["evidence"].extend(evidence)
    return report


def to_file_case_report(result, filename, size, *, artifact_id="live-file"):
    now = datetime.now(timezone.utc).isoformat()
    attempt_id = str(uuid.uuid4())
    verdict = result["verdict"]

    artifacts = [{
    "id": artifact_id,
    "kind": "file",
    "label": "File yang diperiksa",
    "displayValue": clean_filename(filename),
    "extractionStatus": "not_needed",
    "sha256": result["sha256"],
    "verdict": verdict
}]

    reputation = result["reputation"]
    checks = []
    for check in result["checks"]:
        is_reputation = check.id == "check-file-reputation"
        entry = check_entry(replace(
            check,
            artifact_id=artifact_id,
            source=check.source or ("VirusTotal" if is_reputation else ""),
            method=check.method or ("lookup" if is_reputation else "static"),
            reason=check.reason or (reputation.get("reason", "") if is_reputation else ""),
        ), attempt_id)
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
        entry = {
            "id": item.id,
            "checkId": item.check_id,
            "attemptId": attempt_id,
            "signal": item.signal,
            "finding": safe_text(item.finding),
            "retrievedAt": now,
            "limitations": item.limitations,
        }
        if item.raw:
            entry["rawResult"] = safe_text(item.raw)
        if item.check_id == "check-file-reputation":
            entry["limitations"] = [
                *item.limitations,
                "Reputasi berlaku untuk hash file ini dan mengikuti catatan yang tersedia di VirusTotal.",
            ]
            if reputation["status"] == "completed":
                entry["rawResult"] = (
                    f"Berbahaya {reputation['malicious']} · Mencurigakan {reputation['suspicious']} · "
                    f"Tidak berbahaya {reputation['harmless']} · Tidak terdeteksi {reputation['undetected']}"
                )
                if reputation.get("analyzed_at"):
                    entry["analyzedAt"] = reputation["analyzed_at"]
        evidence.append(entry)

    flagged_ids = [
        item.id for item in result["evidence"]
        if item.signal in (STRONG_FLAG, WARNING)
    ]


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
        "status": case_status(result["checks"]),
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
        "label": "Kode QR yang diperiksa",
        "displayValue": clean_filename(filename),
        "extractionStatus": "confirmed" if result.get("confirmed") else "needs_confirmation",
        "verdict": verdict
    }

    qr_check = {
        "id": "check-qr-decode",
        "artifactId": "live-qr",
        "label": "Pembacaan kode QR",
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
        "finding": "Kode QR berhasil dibaca.",
        "rawResult": safe_text(result["qr_content"]),
        "retrievedAt": now,
        "limitations": [
            "Pembacaan kode QR tidak menjamin keamanan isinya."
        ]
    }

    if result["content_type"] == "url":
        report = to_url_case_report(
            result, result["qr_content"]
        )

        report["artifacts"][0]["parentId"] = qr_artifact["id"]
        report["artifacts"][0]["extractionStatus"] = qr_artifact["extractionStatus"]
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
        "summary": "Kode QR berhasil dibaca. Bukti keamanan isinya belum cukup untuk disimpulkan.",
        "artifacts": [qr_artifact],
        "checks": [qr_check],
        "evidence": [qr_evidence],
        "actions": [{
            "text": "Periksa isi dan sumber kode QR sebelum menggunakannya.",
            "evidenceIds": []
        }]
    }


def to_hash_case_report(result):
    """Hash SHA-256 yang ditempel pengguna -> CaseReport (tanpa file)."""
    sha256 = result["sha256"]
    report = to_file_case_report(result, sha256, None)

    artifact = report["artifacts"][0]
    artifact.update(kind="hash", label="Hash SHA-256 yang diperiksa", displayValue=sha256)
    report["checks"][0]["label"] = "Validasi format SHA-256"
    report["evidence"][0].update(
        finding="Format SHA-256 valid. Hanya hash ini yang dipakai untuk lookup.",
        rawResult=f"SHA-256: {sha256}",
        limitations=["Hash tidak menentukan keamanan file secara langsung."],
    )
    report["summary"] = report["summary"].replace("file", "file dengan hash ini", 1)
    return report
