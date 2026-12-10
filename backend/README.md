# Backend CekDulu (Python)

FastAPI menjalankan analisis lokal. Pemeriksaan eksternal memerlukan izin pengguna dan konfigurasi penyedia.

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

## Memeriksa keaslian gambar

Pilih **Pesan & tangkapan layar**, lalu unggah JPG, PNG, atau WebP hingga 5 MB dan tinjau pemeriksaan.
Setelah pengguna menyetujui pengiriman, backend meminta skor gambar AI dan deepfake ke Sightengine.
Atur `SIGHTENGINE_API_USER` dan `SIGHTENGINE_API_SECRET` pada lingkungan proses backend untuk memakai penyedia.
Pengguna yang memilih **Lanjutkan tanpa cek eksternal** mendapat laporan dilewati dan gambar tetap di browser.
Skor tersedia pada **Keaslian media**, terpisah dari penilaian keamanan.

## Batasan

- Deteksi berbasis aturan kata kunci, bisa keliru pada konteks tak biasa.
- Tautan tidak pernah dibuka. Tautan di pesan (maks. 5) diperiksa dengan analyzer URL yang sama
  dengan menu Cek URL: ciri lokal selalu, reputasi VirusTotal hanya dengan izin dan
  `VIRUSTOTAL_API_KEY`. Tanpa izin atau kunci, pesan berisi tautan tanpa tanda lain tetap
  `INCONCLUSIVE`.
- Ciri URL yang juga umum di situs resmi (HTTP, kata "login", URL panjang) hanya dicatat dan
  tidak menaikkan verdict. Yang menaikkan ke `SUSPICIOUS`: alamat IP, tanda `@`, punycode,
  penyingkat tautan.
- Tipe file dikenali dari byte awal (EXE, ELF, Mach-O, APK, ZIP, PDF, PNG, JPEG, GIF, WebP).
  Program atau APK yang namanya berakhiran dokumen/gambar (mis. `Surat.pdf`) dinilai
  `SUSPICIOUS`; tipe file sendiri tidak menentukan berbahaya.
- Kuota VirusTotal habis (HTTP 429) tercatat sebagai `rate_limited`, berbeda dari `failed`.
