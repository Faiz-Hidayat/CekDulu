"""Metadata aplikasi Android (.apk) tanpa menjalankan atau memasangnya.

APK adalah arsip ZIP. CekDulu hanya membaca AndroidManifest.xml (format XML biner
Android) untuk nama paket, versi, dan izin yang diminta. Tidak ada kode yang
dijalankan, tidak ada file yang diekstrak ke disk, dan tidak ada yang dikirim keluar.
Semua pembacaan dibatasi ukuran dan jumlahnya karena isinya data tak tepercaya.
"""

import struct
import zipfile

from cekdulu.models import Check, Evidence, COMPLETED, FAILED, WARNING, NO_FLAG, UNKNOWN

MAX_MANIFEST_BYTES = 2 * 1024 * 1024
MAX_STRINGS = 50_000
MAX_STRING_CHARS = 2_000_000
MAX_ELEMENTS = 20_000
MAX_LISTED = 200

RES_STRING_POOL = 0x0001
RES_XML = 0x0003
RES_XML_START_ELEMENT = 0x0102
RES_XML_RESOURCE_MAP = 0x0180
UTF8_FLAG = 0x100
NO_INDEX = 0xFFFFFFFF
ATTRIBUTE_SIZE = 20

# ID resource atribut android:* yang dibaca. Dipakai bila nama atribut disamarkan.
ATTR_IDS = {
    0x01010003: "name",
    0x01010006: "permission",
    0x0101021B: "versionCode",
    0x0101021C: "versionName",
    0x0101020C: "minSdkVersion",
    0x01010270: "targetSdkVersion",
}

TYPE_REFERENCE, TYPE_STRING, TYPE_INT_DEC, TYPE_INT_HEX, TYPE_BOOL = 0x01, 0x03, 0x10, 0x11, 0x12

PREFIX = "android.permission."

# Izin yang sering dipakai aplikasi penipuan (mis. "undangan.apk") untuk mencuri OTP
# atau mengambil alih HP. Ada di manifest = aplikasi meminta kemampuan itu.
HIGH_RISK = {
    PREFIX + "READ_SMS": "membaca SMS, termasuk kode OTP",
    PREFIX + "RECEIVE_SMS": "menerima SMS masuk, termasuk kode OTP",
    PREFIX + "SEND_SMS": "mengirim SMS dari nomor Anda",
    PREFIX + "BIND_ACCESSIBILITY_SERVICE": "layanan aksesibilitas yang bisa membaca layar dan menekan tombol",
    PREFIX + "BIND_NOTIFICATION_LISTENER_SERVICE": "membaca semua notifikasi, termasuk OTP",
    PREFIX + "BIND_DEVICE_ADMIN": "menjadi admin perangkat sehingga sulit dihapus",
    PREFIX + "REQUEST_INSTALL_PACKAGES": "memasang aplikasi lain",
    PREFIX + "SYSTEM_ALERT_WINDOW": "tampil di atas aplikasi lain, bisa untuk layar login palsu",
}

OTHER_SENSITIVE = {
    PREFIX + "READ_CONTACTS": "membaca kontak",
    PREFIX + "READ_CALL_LOG": "membaca riwayat panggilan",
    PREFIX + "CALL_PHONE": "melakukan panggilan",
    PREFIX + "READ_PHONE_STATE": "membaca status dan identitas HP",
    PREFIX + "READ_PHONE_NUMBERS": "membaca nomor HP",
    PREFIX + "QUERY_ALL_PACKAGES": "melihat semua aplikasi terpasang, termasuk aplikasi bank",
    PREFIX + "RECORD_AUDIO": "merekam suara",
    PREFIX + "CAMERA": "memakai kamera",
    PREFIX + "ACCESS_FINE_LOCATION": "membaca lokasi akurat",
    PREFIX + "READ_EXTERNAL_STORAGE": "membaca file di penyimpanan",
    PREFIX + "MANAGE_EXTERNAL_STORAGE": "mengelola semua file di penyimpanan",
}

LIMITATIONS = [
    "Dibaca dari AndroidManifest.xml saja; aplikasi tidak dijalankan atau dipasang.",
    "Izin menunjukkan kemampuan yang diminta, bukan bukti niat jahat. Perilaku kode tidak terlihat dari manifest.",
]


class ManifestError(ValueError):
    """Manifest tidak ada, terlalu besar, atau rusak."""


def _string(strings, index):
    return strings[index] if 0 <= index < len(strings) else ""


def _read_utf16(data, pos):
    (length,) = struct.unpack_from("<H", data, pos)
    pos += 2
    if length & 0x8000:
        (low,) = struct.unpack_from("<H", data, pos)
        length = ((length & 0x7FFF) << 16) | low
        pos += 2
    raw = data[pos:pos + length * 2]
    if len(raw) != length * 2:
        raise ManifestError("string terpotong")
    return raw.decode("utf-16-le", errors="replace")


def _read_utf8(data, pos):
    def varlen(at):
        first = data[at]
        if first & 0x80:
            return ((first & 0x7F) << 8) | data[at + 1], at + 2
        return first, at + 1

    _, pos = varlen(pos)          # panjang dalam karakter UTF-16 (tidak dipakai)
    length, pos = varlen(pos)     # panjang dalam byte UTF-8
    raw = data[pos:pos + length]
    if len(raw) != length:
        raise ManifestError("string terpotong")
    return raw.decode("utf-8", errors="replace")


def _string_pool(data, offset, size):
    header_size = struct.unpack_from("<H", data, offset + 2)[0]
    count, _styles, flags, strings_start, _ = struct.unpack_from("<IIIII", data, offset + 8)
    if count > MAX_STRINGS or header_size + count * 4 > size:
        raise ManifestError("string pool tidak wajar")
    read = _read_utf8 if flags & UTF8_FLAG else _read_utf16
    base = offset + strings_start
    strings = []
    total_chars = 0
    for index in range(count):
        position = base + struct.unpack_from("<I", data, offset + header_size + index * 4)[0]
        if not base <= position < offset + size:
            raise ManifestError("posisi string tidak valid")
        value = read(data, position)
        total_chars += len(value)
        if total_chars > MAX_STRING_CHARS:
            raise ManifestError("teks manifest terlalu besar")
        strings.append(value)
    return strings


def _value(strings, raw, data_type, value):
    if raw != NO_INDEX:
        return _string(strings, raw)
    if data_type == TYPE_STRING:
        return _string(strings, value)
    if data_type == TYPE_INT_DEC:
        return str(value)
    if data_type == TYPE_INT_HEX:
        return hex(value)
    if data_type == TYPE_BOOL:
        return "true" if value else "false"
    if data_type == TYPE_REFERENCE:
        return f"@{value:08x}"
    return str(value)


def _start_element(data, offset, header_size, strings, resource_ids):
    ext = offset + header_size
    _, name, attr_start, attr_size, attr_count = struct.unpack_from("<IIHHH", data, ext)
    if attr_count and attr_size < ATTRIBUTE_SIZE:
        raise ManifestError("atribut rusak")
    attrs = {}
    for index in range(attr_count):
        _, attr_name, raw, _, _, data_type, value = struct.unpack_from("<IIIHBBI", data, ext + attr_start + index * attr_size)
        key = _string(strings, attr_name)
        if attr_name < len(resource_ids) and resource_ids[attr_name] in ATTR_IDS:
            key = ATTR_IDS[resource_ids[attr_name]]
        if key:
            attrs[key] = _value(strings, raw, data_type, value)
    return _string(strings, name), attrs


def parse_manifest(data):
    """XML biner Android -> daftar (tag, {atribut: nilai}) sesuai urutan dokumen."""
    if len(data) < 8:
        raise ManifestError("manifest terlalu pendek")
    chunk_type, header_size, total = struct.unpack_from("<HHI", data, 0)
    if chunk_type != RES_XML or not 8 <= header_size <= total <= len(data):
        raise ManifestError("bukan XML biner Android")
    end = total
    offset = header_size
    strings, resource_ids, elements = [], [], []
    while offset + 8 <= end:
        kind, chunk_header, size = struct.unpack_from("<HHI", data, offset)
        if not 8 <= chunk_header <= size or offset + size > end:
            raise ManifestError("potongan data rusak")
        if kind == RES_STRING_POOL:
            strings = _string_pool(data, offset, size)
        elif kind == RES_XML_RESOURCE_MAP:
            count = (size - chunk_header) // 4
            resource_ids = list(struct.unpack_from(f"<{count}I", data, offset + chunk_header))
        elif kind == RES_XML_START_ELEMENT:
            if len(elements) >= MAX_ELEMENTS:
                raise ManifestError("terlalu banyak elemen")
            elements.append(_start_element(data, offset, chunk_header, strings, resource_ids))
        offset += size
    if offset != end:
        raise ManifestError("potongan data tidak lengkap")
    return elements


def summarize(elements):
    manifest = next((attrs for tag, attrs in elements if tag == "manifest"), None)
    if manifest is None:
        raise ManifestError("elemen <manifest> tidak ditemukan")
    permissions, bound = {}, {}
    for tag, attrs in elements:
        if tag in ("uses-permission", "uses-permission-sdk-23", "uses-permission-sdk-m") and attrs.get("name"):
            permissions[attrs["name"]] = None
        # Izin yang diikat ke komponen, mis. layanan aksesibilitas atau admin perangkat.
        if tag in ("service", "receiver") and attrs.get("permission"):
            bound[attrs["permission"]] = None
    sdk = next((attrs for tag, attrs in elements if tag == "uses-sdk"), {})
    return {
        "package": manifest.get("package", "")[:255],
        "version_name": manifest.get("versionName", "")[:100],
        "version_code": manifest.get("versionCode", "")[:20],
        "min_sdk": sdk.get("minSdkVersion", "")[:10],
        "target_sdk": sdk.get("targetSdkVersion", "")[:10],
        "permissions": list(permissions),
        "bound_permissions": list(bound),
    }


def read_manifest(file_path):
    """Baca metadata APK. Gagal -> ManifestError dengan alasan singkat."""
    try:
        with zipfile.ZipFile(file_path) as archive:
            info = archive.getinfo("AndroidManifest.xml")
            if info.file_size > MAX_MANIFEST_BYTES:
                raise ManifestError("manifest terlalu besar")
            with archive.open(info) as handle:
                data = handle.read(MAX_MANIFEST_BYTES + 1)   # batas tetap berlaku walau ukuran dipalsukan
    except ManifestError:
        raise
    except (KeyError, zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError, EOFError) as error:
        raise ManifestError("arsip APK tidak dapat dibaca") from error
    if len(data) > MAX_MANIFEST_BYTES:
        raise ManifestError("manifest terlalu besar")
    try:
        return summarize(parse_manifest(data))
    except (struct.error, IndexError) as error:
        raise ManifestError("manifest rusak") from error


def short(permission):
    return permission[len(PREFIX):] if permission.startswith(PREFIX) else permission


def manifest_evidence(meta):
    """Bukti dari izin yang diminta. Return (signal, finding, raw)."""
    requested = list(dict.fromkeys(meta["permissions"] + meta["bound_permissions"]))
    high = [HIGH_RISK[name] for name in requested if name in HIGH_RISK]
    other = [OTHER_SENSITIVE[name] for name in requested if name in OTHER_SENSITIVE]
    subject = f"Aplikasi {meta['package']}" if meta["package"] else "Aplikasi ini"

    if high:
        signal = WARNING
        finding = (f"{subject} meminta izin berisiko: {'; '.join(high[:4])}. "
                   "Aplikasi undangan, resi, atau tagihan tidak memerlukan izin seperti ini.")
    elif other:
        signal = UNKNOWN
        finding = (f"{subject} meminta {len(other)} izin sensitif ({', '.join(other[:3])}). "
                   "Pastikan sesuai dengan fungsi aplikasinya.")
    else:
        signal = NO_FLAG
        finding = f"{subject} tidak meminta izin sensitif yang dikenali CekDulu."

    version = meta["version_name"] or meta["version_code"] or "-"
    shown = list(dict.fromkeys([name for name in requested if name in HIGH_RISK] + requested))[:MAX_LISTED]
    omitted = f" · {len(requested) - len(shown)} izin lain diperiksa" if len(shown) < len(requested) else ""
    # Satu baris dengan pemisah "·" agar tetap terbaca walau baris baru diringkas UI.
    raw = " · ".join([
        f"Paket: {meta['package'] or '-'}",
        f"Versi: {version}",
        f"SDK minimum {meta['min_sdk'] or '-'}, target {meta['target_sdk'] or '-'}",
        f"Izin diminta ({len(requested)}): {', '.join(short(name) for name in shown) or 'tidak ada'}{omitted}",
    ])
    return signal, finding, raw


def analyze_apk(file_path):
    """Return (Check, Evidence, meta|None) untuk dimasukkan ke laporan file."""
    check = Check("check-apk-manifest", "Izin aplikasi Android (manifest)", True, COMPLETED,
                  source="Pembaca manifest CekDulu (lokal)", method="static")
    try:
        meta = read_manifest(file_path)
    except ManifestError as error:
        check.status = FAILED
        check.reason = f"Manifest APK tidak dapat dibaca ({error})."
        evidence = Evidence("apk-manifest", check.id, UNKNOWN,
                            "Izin aplikasi tidak dapat dibaca. Jangan pasang aplikasi dari sumber tidak resmi.",
                            limitations=["File mungkin rusak atau sengaja disamarkan agar sulit diperiksa."])
        return check, evidence, None

    signal, finding, raw = manifest_evidence(meta)
    return check, Evidence("apk-manifest", check.id, signal, finding, limitations=list(LIMITATIONS), raw=raw), meta
