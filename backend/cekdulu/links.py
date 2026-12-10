"""Pengenalan tautan dan batas data untuk lookup reputasi."""

import ipaddress
import re
from urllib.parse import parse_qsl, unquote, urlsplit

DOMAIN_PATTERN = re.compile(
    r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
    r"(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})"
)
LINK_PATTERN = re.compile(
    r'https?://[^\s<>"“”]+|(?<![\w.@/-])'
    r'(?:[\w-]+(?:\.|\[\.\]))+[a-z][\w-]{1,62}'
    r'(?::\d{1,5})?(?:[/?#][^\s<>"“”]*)?',
    re.IGNORECASE,
)
FILE_SUFFIXES = {".apk", ".pdf", ".txt", ".png", ".jpeg", ".jpg", ".webp", ".eml", ".exe", ".docx"}
PRIVATE_SUFFIXES = (".local", ".localhost", ".internal", ".lan", ".home", ".onion")
SECRET_PARAMS = {
    "token", "accesstoken", "idtoken", "refreshtoken", "auth", "authorization", "otp", "code",
    "kode", "key", "apikey", "session", "sessionid", "sid", "sig", "signature", "reset",
    "password", "pass", "secret", "credential", "email", "phone",
}
PUBLIC_QUERY = {
    "id": r"[0-9]{1,8}", "page": r"[0-9]{1,6}", "p": r"[0-9]{1,6}",
    "lang": r"[a-z]{2,3}(?:-[a-z]{2})?",
}
PRIVATE_PATH = re.compile(
    r"(?:^|/)(?:auth|oauth|otp|session|reset(?:-password)?|token|invite|verify(?:-email)?)/[^/]+",
    re.IGNORECASE,
)
PRIVATE_PATH_VALUE = re.compile(r"[@=]|\d{7,}|[a-z0-9_-]{24,}", re.IGNORECASE)


def parse_host(host):
    """Normalisasikan host tanpa mengubah target menjadi alamat lain."""
    if not host:
        return None
    host = host.rstrip(".").lower()
    try:
        return "ip", str(ipaddress.ip_address(host))
    except ValueError:
        pass
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        return None
    if DOMAIN_PATTERN.fullmatch(host):
        return "domain", host
    return None


def is_public_host(host):
    target = parse_host(host)
    if not target:
        return False
    kind, value = target
    if kind == "domain":
        return not value.endswith(PRIVATE_SUFFIXES)
    address = ipaddress.ip_address(value)
    return address.is_global and not address.is_multicast and not address.is_reserved


def validate_url(url):
    url = url.strip()
    if len(url) > 2048 or re.search(r"[\s\\\x00-\x1f\x7f]", url):
        return False
    try:
        parsed = urlsplit(url)
        _port = parsed.port
        return parsed.scheme in ("http", "https") and bool(
            parse_host(parsed.hostname) or re.fullmatch(r"[a-z0-9-]+", parsed.hostname or "")
        )
    except ValueError:
        return False


def normalize_link(link):
    url = link.strip()
    if not re.match(r"https?://", url, re.IGNORECASE):
        url = "https://" + url
    scheme, rest = url.split("://", 1)
    authority, *tail = re.split(r"([/?#])", rest, maxsplit=1)
    url = f"{scheme}://{authority.replace('[.]', '.')}{''.join(tail)}"
    return url if validate_url(url) else None


def find_links(text):
    return list(dict.fromkeys(
        link for match in LINK_PATTERN.finditer(text)
        if (link := match.group().rstrip(".,!?;:)]}")) and (
            "://" in link or not any(link.lower().endswith(suffix) for suffix in FILE_SUFFIXES)
        )
    ))


def _parameter_name(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def secret_param(url):
    parsed = urlsplit(url)
    for part in (parsed.query, parsed.fragment):
        for name, value in parse_qsl(part, keep_blank_values=True):
            canonical = _parameter_name(name)
            if value and any(canonical == key or canonical.endswith(key) for key in SECRET_PARAMS):
                return name if re.fullmatch(r"[a-zA-Z0-9_-]{1,32}", name) else "sensitif"
    return ""


def lookup_block_reason(url):
    """Periksa cakupan data sebelum URL diizinkan keluar dari server."""
    parsed = urlsplit(url)
    if not is_public_host(parsed.hostname):
        return "Alamat lokal atau privat hanya diperiksa di CekDulu."
    secret = secret_param(url)
    if secret:
        return f"URL memuat parameter rahasia ({secret}), jadi tidak dikirim ke layanan eksternal."
    path = unquote(parsed.path)
    query = parse_qsl(parsed.query, keep_blank_values=True)
    if (
        parsed.username is not None or parsed.fragment
        or PRIVATE_PATH.search(path) or PRIVATE_PATH_VALUE.search(path)
        or (parsed.query and not query)
        or any(not re.fullmatch(PUBLIC_QUERY.get(name.lower(), r"(?!)"), value, re.IGNORECASE)
               for name, value in query)
    ):
        return "Alamat memuat bagian yang mungkin bersifat pribadi. Cek eksternal dilewati."
    return ""


def display_link(link):
    url = normalize_link(link)
    if not url:
        return "Alamat tidak valid"
    if not lookup_block_reason(url):
        return link
    parsed = urlsplit(url)
    host = parsed.hostname or ""
    host = f"[{host}]" if ":" in host else host
    port = f":{parsed.port}" if parsed.port else ""
    tail = "/…" if parsed.path not in ("", "/") or parsed.query or parsed.fragment else ""
    return f"{parsed.scheme}://{host}{port}{tail}"


def distinct_links(links):
    """Dedup target yang sama tanpa menghilangkan alamat yang belum bisa dibaca."""
    unique = {}
    for link in links:
        normalized = normalize_link(link)
        if normalized:
            parsed = urlsplit(normalized)
            key = (parsed.scheme, parsed.hostname.rstrip(".").lower(), parsed.port, parsed.path or "/", parsed.query, parsed.fragment,
                   parsed.username, parsed.password)
        else:
            key = link
        unique.setdefault(key, link)
    return list(unique.values())
