"""Coba backend dari Terminal tanpa frontend.

Cara pakai (dari folder backend):
    python3 demo.py "Selamat anda menang hadiah! Kirimkan kode OTP segera."
Atau tanpa argumen untuk mengetik pesan sendiri.
"""

import sys

from cekdulu.pipeline import check_message

LABEL = {
    "UNSAFE": "🔴 BERBAHAYA",
    "SUSPICIOUS": "🟠 MENCURIGAKAN",
    "NOT_FLAGGED": "🟢 TIDAK ADA TEMUAN",
    "INCONCLUSIVE": "⚪ BELUM BISA DISIMPULKAN",
}

text = " ".join(sys.argv[1:]) or input("Tempel pesan yang ingin dicek:\n> ")
report = check_message(text)

print(f"\nVerdict : {LABEL[report.verdict]} ({report.verdict})")
print(f"Ringkas : {report.summary}\n")
for item in report.evidence:
    print(f"- [{item.signal}] {item.finding}")
    if item.quote:
        print(f"    kutipan: \"{item.quote}\"")
print("\nCek yang direncanakan:")
for check in report.checks:
    wajib = "wajib" if check.required else "opsional"
    print(f"- {check.label} ({wajib}): {check.status}")
