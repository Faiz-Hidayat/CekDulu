"""Ringkasan yang aman untuk ditampilkan di laporan."""

import re

from cekdulu.links import LINK_PATTERN, display_link

EMAIL = re.compile(r"\b[\w.+-]+@([\w-]+(?:\.[\w-]+)+)")
SECRET_VALUE = re.compile(
    r"\b(otp|pin|kode verifikasi|password|kata sandi|token|api key)\s*[:=]\s*\S+",
    re.IGNORECASE,
)
CONTACT_NUMBER = re.compile(r"(?<!\w)(?:\+?\d(?:[ .()-]*\d){7,16})(?!\w)")


def safe_text(text: str) -> str:
    def replace_link(match):
        value = match.group()
        link = value.rstrip(".,!?;:)]}")
        displayed = display_link(link)
        if displayed == "Alamat tidak valid" and "://" not in link:
            return value
        return displayed + value[len(link):]

    text = LINK_PATTERN.sub(replace_link, text)
    text = EMAIL.sub(r"•••@\1", text)
    text = SECRET_VALUE.sub(r"\1: •••", text)
    return CONTACT_NUMBER.sub("•••", text)


def safe_filename(name: str, fallback: str = "File") -> str:
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(char for char in name if char.isprintable()).strip()
    return safe_text(name)[:120] or fallback
