# Membuat folder backend dikenali pytest sebagai root, supaya "import cekdulu" berhasil.

import pytest

PROVIDER_KEYS = (
    "VIRUSTOTAL_API_KEY", "SIGHTENGINE_API_USER", "SIGHTENGINE_API_SECRET",
    "ABUSEIPDB_API_KEY", "OPENTIP_API_KEY", "GEMINI_API_KEY",
)


@pytest.fixture(autouse=True)
def tanpa_kunci_api(monkeypatch):
    """Tes selalu offline: kunci dari backend/.env tidak boleh membuat tes memanggil internet."""
    for name in PROVIDER_KEYS:
        monkeypatch.delenv(name, raising=False)
