# Backend CekDulu (Python)

FastAPI menjalankan analisis lokal. Pemeriksaan eksternal memerlukan izin pengguna dan konfigurasi penyedia.

```
backend/
├── api.py                   # route FastAPI: validasi tipe & ukuran, lalu analyzer
├── cekdulu/
│   ├── models.py            # bentuk data: Evidence, Check, Report, konstanta verdict
│   ├── policy.py            # bukti -> UNSAFE / SUSPICIOUS / NOT_FLAGGED / INCONCLUSIVE
│   ├── pipeline.py          # alur pesan: isi + tautan (maks. 5) -> satu verdict
│   ├── report_json.py       # Report -> CaseReport untuk frontend
│   ├── reputation.py        # adapter VirusTotal dan Kaspersky OpenTIP
│   ├── incident.py          # pohon keputusan halaman Darurat
│   └── analyzers/           # message, url, qr, file, apk, eml, ocr, host
├── sightengine_service.py   # adapter keaslian gambar
├── tests/                   # pytest offline + pembuat APK dan email sintetis
└── demo.py                  # coba dari Terminal
```

## Endpoint

| Endpoint | Isi |
| --- | --- |
| `POST /api/check-message` | Pesan; `source: "screenshot"` untuk teks hasil OCR yang sudah dikonfirmasi |
| `POST /api/prepare-text`, `/api/prepare-qr`, `/api/prepare-email` | Pratinjau dan klasifikasi lokal sebelum izin lookup. QR memberikan sidik jari untuk konfirmasi isi |
| `POST /api/check-url`, `/api/check-hash`, `/api/check-host` | URL, SHA-256, domain atau IP |
| `POST /api/check-file` | File hingga 10 MB (APK hingga 30 MB, izin dibaca dari manifest) |
| `POST /api/check-qr`, `/api/check-image` | QR dan pemeriksaan gambar. Lookup QR memerlukan `confirmed_fingerprint` yang sesuai dengan hasil baca |
| `POST /api/extract-text` | OCR lokal tangkapan layar (PNG, JPG, WebP hingga 5 MB) |
| `POST /api/check-email` | Email `.eml` hingga 10 MB |
| `POST /api/case-summary` | Ringkasan kasus gabungan dari status cek dan verdict bahan |
| `GET /api/incident`, `POST /api/incident` | Daftar kejadian dan langkah aman halaman Darurat |
| `GET /api/health` | Status backend |

Endpoint pemeriksaan menerima `Accept: application/x-ndjson` untuk mengirim tahapan kerja dan laporan akhir. Respons JSON tetap tersedia untuk klien API biasa.

## Menjalankan

```bash
cd backend
python3 -m pip install -r requirements.txt   # sekali saja; termasuk RapidOCR + onnxruntime untuk OCR lokal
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

Unggah JPG, PNG, atau WebP hingga 5 MB dari beranda. Gambar juga bisa diseret atau ditempel ke formulir.
Di halaman **Tinjau pemeriksaan**, pilih **Keaslian gambar**, **Keamanan file**, atau **Keduanya**.
Untuk keamanan file, backend memeriksa format dan menghitung SHA-256. Jika cek eksternal aktif, VirusTotal dan Kaspersky OpenTIP menerima hash untuk mencari reputasi file. Mode keaslian memakai Sightengine dan mengirim gambar setelah cek eksternal disetujui di **Ketentuan & Privasi**.
Simpan `SIGHTENGINE_API_USER` dan `SIGHTENGINE_API_SECRET` di `backend/.env`, lalu jalankan ulang backend.
Nilai yang sudah diatur pada lingkungan proses diprioritaskan. Git mengabaikan file `.env`.
Tambahkan `VIRUSTOTAL_API_KEY` untuk lookup hash dan `OPENTIP_API_KEY` untuk reputasi tambahan. Jika bukti keamanan belum cukup, hasilnya **Belum dapat disimpulkan**.
Skor AI, deepfake, dan rincian per generator yang tersedia tampil pada **Keaslian media**.

## Batasan

- Deteksi berbasis aturan kata kunci, bisa keliru pada konteks tak biasa.
- Tautan tidak pernah dibuka. Tautan di pesan (maks. 5) diperiksa dengan analyzer URL yang sama
  dengan menu Cek URL. Ciri lokal selalu diperiksa, sedangkan reputasi VirusTotal dan OpenTIP memerlukan izin dan kunci masing-masing. Tanpa izin atau kunci, pesan berisi tautan tanpa tanda lain tetap
  `INCONCLUSIVE`.
- Ciri URL yang juga umum di situs resmi (HTTP, kata "login", URL panjang) hanya dicatat dan
  tidak menaikkan verdict. Yang menaikkan ke `SUSPICIOUS`: alamat IP, tanda `@`, punycode,
  penyingkat tautan.
- Tipe file dikenali dari byte awal (EXE, ELF, Mach-O, APK, ZIP, PDF, PNG, JPEG, GIF, WebP).
  Program atau APK yang namanya berakhiran dokumen/gambar (mis. `Surat.pdf`) dinilai
  `SUSPICIOUS`; tipe file sendiri tidak menentukan berbahaya.
- Kuota VirusTotal habis (HTTP 429) tercatat sebagai `rate_limited`, berbeda dari `failed`.
- APK: hanya `AndroidManifest.xml` yang dibaca (maks. 2 MB setelah dekompresi). Izin SMS, aksesibilitas,
  notifikasi, overlay, atau admin perangkat menaikkan verdict ke `SUSPICIOUS`; manifest rusak membuat cek gagal.
- Email: HTML tidak dirender, lampiran hanya di-hash. Tautan yang tersembunyi di balik teks HTML ikut diperiksa.
- OCR: model RapidOCR ikut terpasang lewat pip, tanpa unduhan saat dipakai. Hasil baca bisa keliru, jadi
  pengguna mengonfirmasi teks sebelum diperiksa.
