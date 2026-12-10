# Rencana CekDulu

**Status proyek (10 Desember 2026).** Desain **A — Cek Terpandu** dan prototipe lokal disetujui serta dibekukan pada 27 November 2026 (WIB). Backend FastAPI dan pemeriksaan live sudah diizinkan dan berjalan; kunci penyedia disimpan di `backend/.env`. Contoh bawaan tetap berlabel **DEMO/SIMULASI**. [Acuan desain](DESIGN.md)

Gunakan versi beku sebagai acuan untuk perubahan UI yang disetujui kemudian. Sebelum menyatakan perubahan siap, verifikasi kontinuitas gerak, tata letak, dan fokus sesuai [standar transisi](DESIGN.md#standar-transisi).

Tenggat proyek 10 Desember 2026. Brief menyebut pukul 23.59 WIB; tim menargetkan penyerahan pukul 18.00 WIB. Cocokkan jam tenggat dan rubrik dengan tugas resmi.

## Lingkup usulan

- **P0** — Cek pesan scam, ekstraksi dan konfirmasi teks tangkapan layar, reputasi URL, dekode QR lokal, tipe file dan reputasi SHA-256, serta laporan kasus bersama dengan bukti, cakupan, tindakan, dan riwayat demo.
- **P1** — Metadata APK statis, konteks domain/IP, bantuan insiden, dan pemeriksaan keaslian gambar jika akses penyedia sesuai. Mulai setelah P0 stabil.
- **P2** — Metadata `.eml`, pencarian cek fakta, pemeriksaan paparan kata sandi di sisi klien, dan sandbox eksternal bersyarat.

Pakai prioritas fitur dari brief produk. Riset API berfungsi sebagai katalog kandidat. Pemilihan penyedia serta verifikasi akses, kuota, biaya, dan kebijakan data mengikuti izin tahap live. [Brief produk](PROJECT_BRIEF.md) · [Katalog kandidat API](docs/API_RESEARCH.md)

## Status fitur

| Prioritas | Selesai | Tidak dikerjakan |
| --- | --- | --- |
| P0 | Cek pesan, OCR tangkapan layar dengan konfirmasi teks, reputasi URL (VirusTotal + Kaspersky OpenTIP), dekode QR lokal, tipe file dan SHA-256, laporan kasus bersama, riwayat | — |
| P1 | Metadata APK statis, konteks domain/IP, bantuan insiden (halaman Darurat), keaslian gambar (Sightengine) | — |
| P2 | Metadata `.eml`, pemeriksaan paparan kata sandi di sisi klien (HIBP) | Pencarian cek fakta, sandbox eksternal, asisten AI |

## Stack disetujui

Antarmuka memakai **React + Vite + TypeScript + CSS**. **FastAPI** adalah pilihan backend untuk logika inti Python setelah fase P0 diizinkan. Konfirmasi ke asdos tentang batas penggunaan frontend non-Python, tim 3–4 orang, repo publik, dan kontribusi kode individu. [Keputusan stack](PRODUCT.md#stack)

## Jadwal tentatif

| Target | Tahap dan gerbang |
| --- | --- |
| 25–27 Nov | **Selesai.** Discovery, spesifikasi, dan prototipe mock telah disetujui. Desain dibekukan pada 27 November. |
| Setelah izin backend | **Selesai.** Pipeline Python, tes offline (pytest), dan integrasi UI dengan FastAPI. |
| Setelah izin live terpisah | **Selesai.** VirusTotal, Kaspersky OpenTIP, Sightengine, AbuseIPDB, DoH, RDAP, dan HIBP diuji dengan input benign. Pengguna menyetujui pengiriman data sekali lewat halaman Ketentuan & Privasi. |
| 3–5 Des | **Selesai.** P1 dan sebagian P2 (lihat Status fitur). |
| 6–10 Des | Pembekuan fitur, evaluasi, README, video, dan penyerahan. GitHub Actions menjalankan tes di setiap push. |
