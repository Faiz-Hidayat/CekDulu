"""Klasifikasi masukan yang sama untuk pratinjau dan pemeriksaan live."""

import re

from cekdulu.analyzers.file import is_sha256
from cekdulu.links import display_link, distinct_links, find_links, is_public_host, lookup_block_reason, normalize_link, parse_host
from cekdulu.pipeline import MAX_LINKS
from cekdulu.privacy import safe_text


def link_previews(text):
    return preview_links(distinct_links(find_links(text)))


def preview_links(links):
    previews = []
    for link in links[:MAX_LINKS]:
        url = normalize_link(link)
        previews.append({
            "display": display_link(link),
            "blocked": lookup_block_reason(url) if url else "Alamat belum bisa dibaca.",
        })
    return previews, max(0, len(links) - MAX_LINKS)


def prepare_text(text, source):
    text = text.strip()
    if not text:
        raise ValueError("Masukkan pesan, tautan, alamat IP, atau hash yang ingin diperiksa.")
    if source != "screenshot":
        if is_sha256(text):
            return {"kind": "hash", "display": text.lower()}
        if not re.search(r"\s", text):
            host = parse_host(text.strip("[]"))
            if host:
                kind, value = host
                return {"kind": kind, "display": value, "target": value, "local": not is_public_host(value)}
            if re.match(r"https?://", text, re.IGNORECASE) or (
                find_links(text) == [text] and any(char in text for char in "/?#")
            ):
                url = normalize_link(text)
                if not url:
                    raise ValueError("Alamat URL tidak valid. Periksa alamatnya lalu coba lagi.")
                return {"kind": "url", "display": display_link(url), "target": url, "blocked": lookup_block_reason(url)}
    links, skipped = link_previews(text)
    return {"kind": "message", "display": safe_text(text), "links": links, "skipped": skipped}
