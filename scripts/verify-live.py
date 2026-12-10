"""Uji browser dan backend asli dengan semua penyedia eksternal disimulasikan."""

import argparse
import base64
import hashlib
import json
import os
import re
import runpy
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from email.message import EmailMessage
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import cv2
import numpy as np
import requests
import uvicorn
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output" / "playwright"
PASSWORD = "sandi-sintetis-cekdulu"
PASSWORD_HASH = hashlib.sha1(PASSWORD.encode()).hexdigest().upper()
HARMLESS_STATS = {"malicious": 0, "suspicious": 0, "harmless": 7, "undetected": 4}
QR_TARGET = "https://jadwal.example/pertemuan"
RETRY_TARGET = "https://jadwal.example/ulang"


def local_port():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        return server.getsockname()[1]


def reply(status, payload, **headers):
    response = requests.Response()
    response.status_code = status
    response.headers.update(headers)
    response._content = json.dumps(payload).encode()
    return response


def provider_stubs(ports, counts):
    original = requests.sessions.Session.request

    def request(session, method, url, *args, **kwargs):
        target = urlsplit(url)
        if target.hostname == "127.0.0.1" and target.port in ports:
            return original(session, method, url, *args, **kwargs)
        if target.hostname == "www.virustotal.com":
            value = target.path.rsplit("/", 1)[-1]
            if "/urls/" in target.path:
                value = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode()
                assert ".example" in value and "data-pribadi" not in value
            counts[value] += 1
            if value == RETRY_TARGET and counts[value] == 1:
                return reply(429, {}, **{"Retry-After": "2"})
            if value.endswith("/tunda"):
                time.sleep(1.25)
            if value.endswith("/kosong"):
                stats = {"malicious": 0, "suspicious": 0, "harmless": 0, "undetected": 7}
            elif value.endswith("/gagal"):
                return reply(200, {"data": {"attributes": {}}})
            else:
                stats = HARMLESS_STATS
            return reply(200, {"data": {"attributes": {"last_analysis_stats": stats}}})
        if target.hostname == "opentip.kaspersky.com":
            counts["opentip"] += 1
            assert "data-pribadi" not in str(kwargs.get("params", {}))
            return reply(200, {"Zone": "Grey"})
        if target.hostname == "api.sightengine.com":
            counts["sightengine"] += 1
            return reply(200, {"status": "success", "type": {"ai_generated": 0.91, "deepfake": 0.04}})
        if target.hostname == "cloudflare-dns.com":
            counts["doh"] += 1
            return reply(200, {"Status": 0, "Answer": []})
        if target.hostname == "rdap.org":
            counts["rdap"] += 1
            return reply(200, {"events": []})
        counts["unapproved"] += 1
        raise AssertionError("Ada permintaan HTTP di luar fixture tes.")

    return request


def make_files(folder):
    sys.path.insert(0, str(ROOT / "backend/tests"))
    from apk_fixture import build_apk

    screenshot = np.full((230, 960, 3), 255, np.uint8)
    for index, text in enumerate(("Jadwal pertemuan kelas", "https://jadwal.example/info")):
        cv2.putText(screenshot, text, (20, 70 + index * 75), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (20, 20, 20), 2)
    image = folder / "screenshot-kelas.png"
    assert cv2.imwrite(str(image), screenshot)

    qr = folder / "kode-jadwal.png"
    pixels = cv2.QRCodeEncoder_create().encode(QR_TARGET)
    assert cv2.imwrite(str(qr), cv2.resize(pixels, None, fx=9, fy=9, interpolation=cv2.INTER_NEAREST))

    email = folder / "agenda-kelas.eml"
    message = EmailMessage()
    message["From"] = "Panitia <panitia@kelas.example>"
    message["To"] = "Peserta <peserta@kelas.example>"
    message["Subject"] = "Agenda kelas"
    message.set_content("Kalimat ini hanya untuk fixture audit email.")
    message.add_alternative("".join(
        f'<a href="https://jadwal.example/topik/{number}">Bagian {number}</a>' for number in range(6)
    ), subtype="html")
    email.write_bytes(message.as_bytes())
    apk = build_apk(folder / "aplikasi-sintetis.apk", permissions=["android.permission.INTERNET"])
    return image, qr, email, apk


def verify_browser(frontend, ports, counts, files):
    image, qr, email, apk = files
    denied = []
    calls = []
    errors = []
    hibp = {"fail": True}

    def route_request(route):
        target = urlsplit(route.request.url)
        if target.hostname == "127.0.0.1" and target.port in ports:
            if route.request.method == "POST":
                calls.append(target.path)
            route.continue_()
        elif target.hostname == "api.pwnedpasswords.com" and target.path == "/range/" + PASSWORD_HASH[:5]:
            assert route.request.post_data is None
            headers = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "add-padding"}
            if route.request.method == "OPTIONS":
                route.fulfill(status=204, headers=headers)
            else:
                assert route.request.header_value("add-padding") == "true"
                body = "" if hibp["fail"] else PASSWORD_HASH[5:] + ":3\r\n"
                route.fulfill(status=200, body=body, content_type="text/plain", headers=headers)
        else:
            denied.append(target.hostname)
            route.abort()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, reduced_motion="reduce")
        page.route("**/*", route_request)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(frontend)
        nav = page.get_by_role("navigation", name="Navigasi utama")
        field = page.get_by_label("Pesan, tautan, atau SHA-256")

        def button(name):
            return page.get_by_role("button", name=name, exact=True)

        def go(name):
            nav.get_by_role("button", name=name, exact=True).click()

        def review():
            button("Tinjau pemeriksaan").click()
            expect(page.get_by_role("heading", name=re.compile("^Tinjau (pemeriksaan|bahan tambahan)$"))).to_be_visible()

        def result(verdict):
            page.locator(".analyzer-actions").get_by_role("button").click()
            expect(page.get_by_role("heading", name="Hasil pemeriksaan")).to_be_visible(timeout=12_000)
            expect(page.locator("#verdict-heading")).to_have_text(verdict)

        expect(button("Tinjau pemeriksaan")).to_be_in_viewport(ratio=1)
        page.screenshot(path=OUTPUT / "live-home-390.png", full_page=True)
        field.fill("https://")
        button("Tinjau pemeriksaan").click()
        expect(page.get_by_role("alert")).to_contain_text("Alamat URL tidak valid")
        expect(field).to_have_value("https://")

        field.fill("Kirim kode OTP untuk contoh kelas ini. Lihat https://jadwal.example/gagal.")
        page.locator("#terms-home").press("Space")
        review()
        result("Berbahaya")
        expect(page.get_by_text("Pemeriksaan sebagian", exact=True).first).to_be_visible()
        assert counts["https://jadwal.example/gagal"] == 1
        button("Tambah bahan").click()
        expect(page.get_by_role("heading", name="Tambah bahan")).to_be_visible()
        field.fill("Jadwal pertemuan kelas sudah tersedia di papan pengumuman.")
        review()
        result("Berbahaya")
        expect(page.locator(".artifact-list .detail-row")).to_have_count(3)
        assert "/api/case-summary" in calls

        go("Cek baru")
        field.fill("https://jadwal.example/kosong")
        review()
        result("Belum dapat disimpulkan")
        expect(page.get_by_text("Tanpa catatan", exact=True).first).to_be_visible()
        go("Cek baru")
        field.fill("https://jadwal.example/privasi?token=data-pribadi")
        review()
        expect(page.get_by_text("URL memuat parameter rahasia", exact=False)).to_be_visible()
        result("Belum dapat disimpulkan")
        expect(page.get_by_text("data-pribadi", exact=False)).to_have_count(0)
        assert not any("privasi" in value for value in counts)

        go("Cek baru")
        field.fill(RETRY_TARGET)
        review()
        result("Belum dapat disimpulkan")
        expect(page.get_by_text("Batas pemeriksaan tercapai", exact=True)).to_be_visible()
        expect(button("Periksa ulang reputasi")).to_be_enabled(timeout=6000)
        button("Periksa ulang reputasi").click()
        expect(page.locator("#verdict-heading")).to_have_text("Tidak ada indikasi terdeteksi")
        assert counts[RETRY_TARGET] == 2

        go("Cek baru")
        field.fill("https://jadwal.example/tunda")
        review()
        page.locator(".analyzer-actions").get_by_role("button").click()
        expect(page.get_by_text("Memeriksa reputasi URL di VirusTotal", exact=True)).to_be_visible()
        button("Batalkan").click()
        expect(page.get_by_role("heading", name="Tinjau pemeriksaan")).to_be_visible()
        expect(page.get_by_role("status").filter(has_text="Pemeriksaan dibatalkan.")).to_have_count(1)

        go("Cek baru")
        field.fill("kampus.example")
        review()
        result("Belum dapat disimpulkan")
        assert counts["doh"] == 2 and counts["rdap"] == 1

        go("Cek baru")
        field.fill(hashlib.sha256(b"hash sintetis CekDulu").hexdigest())
        review()
        result("Tidak ada indikasi terdeteksi")
        assert "/api/check-hash" in calls

        go("Cek baru")
        button("Tautan & QR").click()
        page.locator("#check-file").set_input_files(image)
        button("Tinjau pemeriksaan").click()
        expect(page.get_by_role("alert")).to_contain_text("Kode QR tidak ditemukan")
        expect(page.get_by_text(image.name, exact=True)).to_be_visible()
        page.locator("#check-file").set_input_files(qr)
        review()
        expect(page.get_by_text(QR_TARGET, exact=True)).to_be_visible()
        expect(page.locator(".analyzer-actions").get_by_role("button")).to_be_disabled()
        assert not counts[QR_TARGET]
        page.screenshot(path=OUTPUT / "live-qr-review-390.png", full_page=True)
        button("Konfirmasi tautan dari QR").press("Enter")
        result("Tidak ada indikasi terdeteksi")
        expect(page.locator(".artifact-list").get_by_text("Dari kode qr yang diperiksa", exact=False)).to_be_visible()
        assert counts[QR_TARGET] == 1

        go("Cek baru")
        page.locator("#terms-home").press("Space")
        page.locator("#check-file").set_input_files(image)
        button("Baca teks").click()
        expect(field).to_have_value(re.compile("pertemuan", re.IGNORECASE), timeout=20_000)
        field.fill("Jadwal pertemuan kelas. https://jadwal.example/info")
        review()
        result("Belum dapat disimpulkan")
        expect(page.locator(".artifact-list").get_by_text("Teks dari tangkapan layar", exact=True)).to_be_visible()
        assert "/api/extract-text" in calls

        go("Cek baru")
        page.locator("#check-file").set_input_files(apk)
        review()
        result("Belum dapat disimpulkan")
        expect(page.get_by_text("Izin aplikasi Android (manifest)", exact=True)).to_be_visible()

        go("Cek baru")
        page.locator("#check-file").set_input_files(email)
        review()
        result("Belum dapat disimpulkan")
        expect(page.get_by_text("Tautan lain di pesan", exact=True)).to_be_visible()
        go("Riwayat")
        page.locator(".history-row").first.get_by_role("button", name="Buka hasil").click()
        expect(page.get_by_text("Detail bahan disamarkan dalam riwayat.", exact=True).first).to_be_visible()
        expect(page.get_by_text("Kalimat ini hanya untuk fixture audit email.", exact=False)).to_have_count(0)

        go("Cek baru")
        page.locator("#check-file").set_input_files(image)
        review()
        page.locator(".external-panel").get_by_role("button", name="Aktifkan").click()
        page.locator("#terms-policy").press("Space")
        button("Kembali ke pemeriksaan").click()
        expect(page.get_by_role("heading", name="Tinjau pemeriksaan")).to_be_visible()
        button("Cek keaslian gambar").click()
        expect(page.get_by_text("Kemungkinan dibuat AI", exact=True)).to_be_visible()
        assert counts["sightengine"] == 1

        go("Darurat")
        page.get_by_text("Saya memasang aplikasi (.apk) dari pesan", exact=True).click()
        page.get_by_text("Saya sudah mentransfer uang atau membayar", exact=True).click()
        expect(page.get_by_text("Mendesak", exact=True)).to_be_visible()
        expect(page.locator(".incident-step").first).to_contain_text("Nyalakan mode pesawat")

        go("Cek password")
        password = page.get_by_label("Password yang ingin dicek")
        submit = page.get_by_role("form", name="Cek password").get_by_role("button", name="Cek password")
        password.fill(PASSWORD)
        submit.click()
        expect(page.get_by_role("alert")).to_contain_text("belum mengembalikan daftar")
        hibp["fail"] = False
        password.fill(PASSWORD)
        submit.click()
        expect(page.get_by_text("Password ini pernah bocor", exact=True)).to_be_visible()
        assert not denied and not errors and not counts["unapproved"], (denied, errors)
        page.screenshot(path=OUTPUT / "live-password-390.png", full_page=True)
        browser.close()
    print("PASS live 390 px: validasi, URL privat, kasus gabungan, kuota, retry, batal, domain, hash, QR, OCR, APK, email, riwayat, gambar, Darurat, dan HIBP.", flush=True)


def wait_for(url):
    for _ in range(60):
        try:
            response = requests.get(url, timeout=1)
            if response.ok:
                return
        except requests.RequestException:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"Server pengujian tidak merespons: {url}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="Jalankan juga suite demo 1440, 768, dan 390 px.")
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(ROOT / "backend"))
    backend_port, frontend_port = local_port(), local_port()
    while backend_port == frontend_port:
        frontend_port = local_port()
    backend_url = f"http://127.0.0.1:{backend_port}"
    frontend = f"http://127.0.0.1:{frontend_port}/"
    env = {
        "CEKDULU_CORS_ORIGINS": frontend.rstrip("/"),
        "VITE_BACKEND_URL": backend_url,
        "CEKDULU_PREVIEW_URL": frontend,
        "VIRUSTOTAL_API_KEY": "fixture",
        "OPENTIP_API_KEY": "fixture",
        "SIGHTENGINE_API_USER": "fixture",
        "SIGHTENGINE_API_SECRET": "fixture",
        "ABUSEIPDB_API_KEY": "",
    }
    counts = Counter()
    ports = (backend_port, frontend_port)
    with patch.dict(os.environ, env), patch("cekdulu.settings.load_env"), patch.object(
        requests.Session, "request", provider_stubs(ports, counts)
    ), tempfile.TemporaryDirectory(prefix="cekdulu-live-") as temp:
        from api import app

        folder = Path(temp)
        files = make_files(folder)
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=backend_port, access_log=False, log_level="warning"))
        worker = threading.Thread(target=server.run, daemon=True)
        node = shutil.which("node")
        if not node:
            raise RuntimeError("Node.js belum tersedia di PATH.")
        vite_command = [node, str(ROOT / "node_modules/vite/bin/vite.js")]
        distribution = folder / "dist"
        with (OUTPUT / "live-vite.log").open("wb") as log:
            subprocess.run([*vite_command, "build", "--outDir", str(distribution)], cwd=ROOT,
                           stdout=log, stderr=subprocess.STDOUT, check=True)
            vite = subprocess.Popen(
                [*vite_command, "preview", "--outDir", str(distribution), "--host", "127.0.0.1",
                 "--port", str(frontend_port), "--strictPort"],
                cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
            )
            worker.start()
            try:
                wait_for(backend_url + "/api/health")
                wait_for(frontend)
                verify_browser(frontend, ports, counts, files)
                if args.demo:
                    runpy.run_path(str(ROOT / "scripts/verify-prototype.py"), run_name="__main__")
            finally:
                vite.terminate()
                vite.wait(timeout=10)
                server.should_exit = True
                worker.join(timeout=5)


if __name__ == "__main__":
    main()
