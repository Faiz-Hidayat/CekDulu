"""Membaca kunci API dari backend/.env tanpa library tambahan.

Format satu baris: NAMA=nilai. Baris kosong dan baris diawali # diabaikan.
Variabel yang sudah diset di terminal TIDAK ditimpa.
"""

import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def load_env(path=ENV_FILE):
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        if value:
            os.environ.setdefault(name.strip(), value)
