# Backend CekDulu (Python)

Logika inti analisis pesan. Belum memakai FastAPI atau API eksternal; semua jalan offline.

```
backend/
├── cekdulu/
│   ├── models.py            # bentuk data: Evidence, Check, Report, konstanta verdict
│   ├── analyzers/message.py # aturan deteksi tanda penipuan di teks
│   ├── policy.py            # bukti -> UNSAFE / SUSPICIOUS / NOT_FLAGGED / INCONCLUSIVE
│   └── pipeline.py          # alur utama: check_message(text)
├── tests/test_message.py    # tes pytest dengan pesan sintetis
└── demo.py                  # coba dari Terminal
```

## Menjalankan

```bash
cd backend
python3 -m pip install -r requirements.txt   # sekali saja (fastapi, uvicorn, pytest)
python3 demo.py "Selamat anda menang undian! Kirimkan kode OTP sekarang juga"
python3 -m pytest
```

## Menyambungkan ke website

Butuh dua Terminal yang jalan bersamaan:

```bash
# Terminal 1: backend Python
cd backend
python3 -m uvicorn api:app --reload --port 8000

# Terminal 2: frontend
npm run dev
```

Buka http://127.0.0.1:5173, ketik pesan sendiri, lalu periksa. Contoh demo bawaan tetap memakai
fixture simulasi; pesan bebas dikirim ke `POST /api/check-message` (lihat `src/live/backendService.ts`).
Dokumentasi API interaktif: http://127.0.0.1:8000/docs

## Batasan

- Deteksi berbasis aturan kata kunci, bisa keliru pada konteks tak biasa.
- Link hanya dicatat, tidak pernah dibuka. Reputasi link belum dicek (status `not_checked`),
  sehingga pesan berisi link tanpa tanda lain menghasilkan `INCONCLUSIVE`.
