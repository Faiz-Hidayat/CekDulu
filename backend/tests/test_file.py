
from cekdulu.analyzers.file import (
    calculate_sha256,
    analyze_file
)


def test_calculate_sha256(tmp_path):
    file = tmp_path / "contoh.txt"
    file.write_bytes(b"hello")

    result = calculate_sha256(file)

    assert result == (
        "2cf24dba5fb0a30e26e83b2ac5b9e29e"
        "1b161e5c1fa7425e73043362938b9824"
    )


def test_file_without_consent(tmp_path):
    file = tmp_path / "contoh.txt"
    file.write_bytes(b"hello")

    result = analyze_file(file, consent=False)

    assert result["verdict"] == "INCONCLUSIVE"
    assert result["reputation"]["status"] == "not_checked"




def test_file_not_flagged(tmp_path, monkeypatch):
    file = tmp_path / "contoh.txt"
    file.write_bytes(b"hello")

    monkeypatch.setattr(
        "cekdulu.analyzers.file.check_file_reputation",
        lambda *args: {
            "status": "completed",
            "malicious": 0,
            "suspicious": 0,
            "harmless": 10,
            "undetected": 50
        }
    )

    result = analyze_file(file, consent=True)

    assert result["verdict"] == "NOT_FLAGGED"


def test_file_suspicious(tmp_path, monkeypatch):
    file = tmp_path / "contoh.txt"
    file.write_bytes(b"hello")

    monkeypatch.setattr(
        "cekdulu.analyzers.file.check_file_reputation",
        lambda *args: {
            "status": "completed",
            "malicious": 1,
            "suspicious": 2,
            "harmless": 0,
            "undetected": 57
        }
    )

    result = analyze_file(file, consent=True)

    assert result["verdict"] == "SUSPICIOUS"


def test_file_unsafe(tmp_path, monkeypatch):
    file = tmp_path / "contoh.txt"
    file.write_bytes(b"hello")

    monkeypatch.setattr(
        "cekdulu.analyzers.file.check_file_reputation",
        lambda *args: {
            "status": "completed",
            "malicious": 10,
            "suspicious": 2,
            "harmless": 0,
            "undetected": 48
        }
    )

    result = analyze_file(file, consent=True)

    assert result["verdict"] == "UNSAFE"


def test_file_not_found(tmp_path, monkeypatch):
    file = tmp_path / "contoh.txt"
    file.write_bytes(b"hello")

    monkeypatch.setattr(
        "cekdulu.analyzers.file.check_file_reputation",
        lambda *args: {
            "status": "not_checked",
            "reason": "File belum ditemukan dalam database."
        }
    )

    result = analyze_file(file, consent=True)

    assert result["verdict"] == "INCONCLUSIVE"
    assert result["checks"][1].status == "not_checked"


def test_file_api_error(tmp_path, monkeypatch):
    file = tmp_path / "contoh.txt"
    file.write_bytes(b"hello")

    monkeypatch.setattr(
        "cekdulu.analyzers.file.check_file_reputation",
        lambda *args: {
            "status": "error",
            "reason": "Gagal terhubung ke VirusTotal."
        }
    )

    result = analyze_file(file, consent=True)

    assert result["verdict"] == "INCONCLUSIVE"
    assert result["checks"][1].status == "failed"
