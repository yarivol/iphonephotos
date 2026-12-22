"""Работа с изображениями на стороне ПК: HEIC -> JPEG и миниатюры."""

from __future__ import annotations

import io
import os
import re

import pillow_heif
from PIL import Image, ImageCms, ImageOps

pillow_heif.register_heif_opener()

JPEG_QUALITY = 95
_ORIENTATION_TAG = 0x0112
_EXIF_IFD = 0x8769
_GPS_IFD = 0x8825
_INTEROP_IFD = 0xA005

_SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))
_XMP_ORIENTATION = re.compile(rb'(tiff:Orientation\s*=\s*["\'])\d(["\'])|(<tiff:Orientation>)\d(</tiff:Orientation>)')


def _normalized_exif(raw: bytes | None) -> bytes | None:
    """EXIF без изменений, кроме Orientation=1: libheif уже повернул пиксели по irot/imir."""
    if not raw:
        return None
    exif = Image.Exif()
    exif.load(raw)
    # Явно загружаем вложенные IFD, чтобы tobytes() гарантированно записал их обратно.
    for ifd in (_EXIF_IFD, _GPS_IFD, _INTEROP_IFD):
        try:
            exif.get_ifd(ifd)
        except Exception:
            pass
    exif[_ORIENTATION_TAG] = 1
    return exif.tobytes()


def _normalized_xmp(xmp) -> bytes | None:
    if not xmp:
        return None
    if isinstance(xmp, str):
        xmp = xmp.encode("utf-8")

    def repl(m: re.Match) -> bytes:
        if m.group(1) is not None:
            return m.group(1) + b"1" + m.group(2)
        return m.group(3) + b"1" + m.group(4)

    return _XMP_ORIENTATION.sub(repl, bytes(xmp))


def heic_to_jpeg(data: bytes, dst: str | os.PathLike) -> None:
    """Конвертирует HEIC/HEIF в JPEG (quality=95, 4:4:4) с сохранением EXIF, GPS, XMP и ICC (Display P3)."""
    with Image.open(io.BytesIO(data)) as im:
        im.load()
        exif = _normalized_exif(im.info.get("exif"))
        icc = im.info.get("icc_profile")
        xmp = _normalized_xmp(im.info.get("xmp"))
        img = im if im.mode in ("RGB", "L") else im.convert("RGB")

        params: dict = {"quality": JPEG_QUALITY, "subsampling": 0, "optimize": True}
        if exif:
            params["exif"] = exif
        if icc:
            params["icc_profile"] = icc
        if xmp:
            params["xmp"] = xmp
        img.save(dst, "JPEG", **params)


def make_thumbnail(data: bytes, px: int) -> tuple[bytes, int, int]:
    """Квадратная миниатюра (cover) в sRGB. Возвращает RGB-байты, ширину и высоту."""
    with Image.open(io.BytesIO(data)) as im:
        if im.format == "JPEG":
            im.draft("RGB", (px * 2, px * 2))
        icc = im.info.get("icc_profile")
        img = ImageOps.exif_transpose(im)
        if img.mode not in ("RGB",):
            img = img.convert("RGB")
        if icc:
            try:
                src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
                img = ImageCms.profileToProfile(img, src, _SRGB, outputMode="RGB") or img
            except Exception:
                pass
        thumb = ImageOps.fit(img, (px, px), Image.Resampling.LANCZOS)
        return thumb.tobytes(), thumb.width, thumb.height
