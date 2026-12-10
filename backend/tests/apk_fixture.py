"""Pembuat APK sintetis untuk tes: ZIP berisi AndroidManifest.xml biner minimal.

Bukan aplikasi sungguhan (tanpa kode), hanya cukup untuk menguji pembaca manifest.
Format mengikuti ResXMLTree Android: string pool, resource map, lalu elemen.
"""

import struct
import zipfile

ANDROID_NS = "http://schemas.android.com/apk/res/android"
ATTR_RES_IDS = {
    "name": 0x01010003, "permission": 0x01010006, "versionCode": 0x0101021B,
    "versionName": 0x0101021C, "minSdkVersion": 0x0101020C, "targetSdkVersion": 0x01010270,
}
NO_INDEX = 0xFFFFFFFF


def _pool(strings, utf8):
    offsets, blob = [], b""
    for text in strings:
        offsets.append(len(blob))
        if utf8:
            raw = text.encode("utf-8")
            blob += bytes([len(text), len(raw)]) + raw + b"\x00"
        else:
            blob += struct.pack("<H", len(text)) + text.encode("utf-16-le") + b"\x00\x00"
    blob += b"\x00" * (-len(blob) % 4)
    start = 28 + 4 * len(strings)
    header = struct.pack("<HHIIIIII", 0x0001, 28, start + len(blob), len(strings), 0, 0x100 if utf8 else 0, start, 0)
    return header + b"".join(struct.pack("<I", offset) for offset in offsets) + blob


def _node(kind, body):
    return struct.pack("<HHIII", kind, 16, 16 + len(body), 1, NO_INDEX) + body


def build_manifest(package="id.contoh.undangan", permissions=(), services=(), *, utf8=False, hide_names=False):
    """services: izin yang diikat ke <service android:permission=...>."""
    tree = [("manifest", [("package", package, False), ("versionCode", 3, True), ("versionName", "1.2", True)]),
            ("uses-sdk", [("minSdkVersion", 24, True), ("targetSdkVersion", 34, True)])]
    tree += [("uses-permission", [("name", name, True)]) for name in permissions]
    tree += [("application", [])]
    tree += [("service", [("name", ".Layanan", True), ("permission", name, True)]) for name in services]

    # Nama atribut ber-ID resource ada di depan pool, sejajar dengan resource map.
    res_names = list(ATTR_RES_IDS)
    strings = ["" if hide_names else name for name in res_names] + ["android", ANDROID_NS]
    index = {name: position for position, name in enumerate(res_names)}

    def intern(text):
        if text not in strings[len(res_names):]:
            strings.append(text)
        return strings.index(text, len(res_names))

    chunks = [_node(0x0100, struct.pack("<II", intern("android"), intern(ANDROID_NS)))]
    for tag, attrs in tree:
        encoded = b""
        for name, value, android in attrs:
            name_index = index[name] if android else intern(name)
            ns = intern(ANDROID_NS) if android else NO_INDEX
            if isinstance(value, int):
                encoded += struct.pack("<IIIHBBI", ns, name_index, NO_INDEX, 8, 0, 0x10, value)
            else:
                value_index = intern(value)
                encoded += struct.pack("<IIIHBBI", ns, name_index, value_index, 8, 0, 0x03, value_index)
        ext = struct.pack("<IIHHHHHH", NO_INDEX, intern(tag), 20, 20, len(attrs), 0, 0, 0)
        chunks.append(_node(0x0102, ext + encoded))
        if tag != "application" and tag != "manifest":
            chunks.append(_node(0x0103, struct.pack("<II", NO_INDEX, intern(tag))))
    chunks.append(_node(0x0103, struct.pack("<II", NO_INDEX, intern("application"))))
    chunks.append(_node(0x0103, struct.pack("<II", NO_INDEX, intern("manifest"))))
    chunks.append(_node(0x0101, struct.pack("<II", intern("android"), intern(ANDROID_NS))))

    resource_map = struct.pack("<HHI", 0x0180, 8, 8 + 4 * len(res_names)) + b"".join(
        struct.pack("<I", ATTR_RES_IDS[name]) for name in res_names)
    body = _pool(strings, utf8) + resource_map + b"".join(chunks)
    return struct.pack("<HHI", 0x0003, 8, 8 + len(body)) + body


def build_apk(path, manifest=None, **kwargs):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("AndroidManifest.xml", manifest if manifest is not None else build_manifest(**kwargs))
        archive.writestr("res/raw/catatan.txt", "APK sintetis untuk tes CekDulu, tanpa kode.")
    return path
