"""Batas dimensi untuk gambar sebelum OpenCV mendekode piksel."""

from io import BytesIO

from PIL import Image, UnidentifiedImageError

MAX_IMAGE_PIXELS = 16_000_000
ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP"}


def inspect_image(data: bytes, expected_format: str | None = None) -> str:
    try:
        with Image.open(BytesIO(data)) as image:
            if image.format not in ALLOWED_FORMATS or (expected_format and image.format != expected_format.upper()):
                raise ValueError("Isi file tidak cocok dengan format JPG, PNG, atau WebP.")
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ValueError("Dimensi gambar terlalu besar. Kecilkan gambar lalu coba lagi.")
            if getattr(image, "is_animated", False):
                raise ValueError("Pilih gambar satu bingkai agar pemeriksaan menilai gambar yang terlihat.")
            image.verify()
            return image.format
    except Image.DecompressionBombError as error:
        raise ValueError("Dimensi gambar terlalu besar. Kecilkan gambar lalu coba lagi.") from error
    except (UnidentifiedImageError, OSError, SyntaxError) as error:
        raise ValueError("Gambar tidak dapat dibaca. Pilih file JPG, PNG, atau WebP yang dapat dibuka.") from error
