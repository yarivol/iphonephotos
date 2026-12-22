"""Проверка конвейера экспорта без iPhone: фейковый AFC отдаёт файлы из памяти.

Запуск: .venv\\Scripts\\python.exe tests\\test_pipeline.py
"""

import asyncio
import io
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pillow_heif  # noqa: E402
from PIL import Image, ImageCms  # noqa: E402

from app.exporter import Exporter, ExportOptions, plan_targets  # noqa: E402
from app.media import MediaItem, media_ext  # noqa: E402

pillow_heif.register_heif_opener()


class FakeAfc:
    def __init__(self, files: dict[str, bytes]):
        self.files = files
        self.handles: dict[int, list] = {}
        self.next = 1
        self.closed = 0

    async def fopen(self, path, mode="r"):
        h = self.next
        self.next += 1
        self.handles[h] = [self.files[path], 0]
        return h

    async def fread(self, h, size):
        await asyncio.sleep(0)
        data, pos = self.handles[h]
        chunk = data[pos:pos + size]
        self.handles[h][1] = pos + len(chunk)
        return chunk

    async def fclose(self, h):
        self.handles.pop(h, None)
        self.closed += 1


def make_heic() -> bytes:
    exif = Image.Exif()
    exif[0x010F] = "Apple"
    exif[0x0110] = "iPhone 15 Pro"
    exif.get_ifd(0x8769)[0x9003] = "2023:07:14 18:20:05"
    gps = exif.get_ifd(0x8825)
    gps[1], gps[2], gps[3], gps[4] = "N", (59.0, 56.0, 12.0), "E", (30.0, 18.0, 40.0)
    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    buf = io.BytesIO()
    Image.new("RGB", (640, 480), (40, 120, 200)).save(buf, "HEIF", exif=exif.tobytes(), icc_profile=icc)
    return buf.getvalue()


def item(path: str, data: bytes, birth: float, mtime: float) -> MediaItem:
    name = path.rsplit("/", 1)[1]
    rel = path.split("/")[2]
    return MediaItem(path=path, rel_dir=rel, name=name, ext=media_ext(name), size=len(data),
                     mtime=mtime, birthtime=birth)


def main() -> None:
    heic = make_heic()
    mov = os.urandom(9 * 1024 * 1024 + 123)  # больше одного чанка
    jpg = io.BytesIO()
    Image.new("RGB", (100, 100), "red").save(jpg, "JPEG")
    jpg = jpg.getvalue()

    birth = datetime(2023, 7, 14, 18, 20, 5).timestamp()
    mtime = datetime(2023, 7, 15, 9, 0, 0).timestamp()
    files = {
        "/DCIM/100APPLE/IMG_0001.HEIC": heic,
        "/DCIM/100APPLE/IMG_0002.MOV": mov,
        "/DCIM/100APPLE/IMG_0003.JPG": jpg,
        "/DCIM/101APPLE/IMG_0003.JPG": jpg,  # то же имя в другой папке
    }
    items = [item(p, d, birth, mtime) for p, d in files.items()]
    assert media_ext("IMG_0001.AAE") is None

    with tempfile.TemporaryDirectory() as tmp:
        # --- со структурой папок
        dest = Path(tmp) / "out"
        progress = []
        afc = FakeAfc(files)
        exp = Exporter(afc, items, ExportOptions(str(dest), True, True), progress.append)
        asyncio.run(exp.run())
        s = exp.summary("done")
        print("summary 1:", {k: s[k] for k in ("copied", "converted", "skipped", "errors")})
        assert s["converted"] == 1 and s["copied"] == 3 and not s["errors"], s
        assert afc.closed == 4 and not afc.handles

        out_jpg = dest / "100APPLE" / "IMG_0001.jpg"
        assert out_jpg.exists()
        assert (dest / "100APPLE" / "IMG_0002.MOV").read_bytes() == mov
        assert not list(dest.rglob("*.part"))

        with Image.open(out_jpg) as im:
            e = im.getexif()
            assert e.get_ifd(0x8769).get(0x9003) == "2023:07:14 18:20:05"
            assert e.get_ifd(0x8825).get(2) == (59.0, 56.0, 12.0)
            assert e.get(0x0110) == "iPhone 15 Pro"
            assert im.info.get("icc_profile"), "ICC profile lost"
            from PIL import JpegImagePlugin
            assert JpegImagePlugin.get_sampling(im) == 0, "expected 4:4:4 subsampling"
        print("exif/gps/icc preserved: OK")

        st = os.stat(out_jpg)
        assert abs(st.st_mtime - mtime) < 1, (st.st_mtime, mtime)
        if sys.platform == "win32":
            assert abs(st.st_birthtime - birth) < 1, (st.st_birthtime, birth)
        st2 = os.stat(dest / "100APPLE" / "IMG_0002.MOV")
        assert abs(st2.st_mtime - mtime) < 1
        if sys.platform == "win32":
            assert abs(st2.st_birthtime - birth) < 1
        print("creation/modification dates: OK")

        assert progress and progress[-1]["done"] == 4 and abs(progress[-1]["fraction"] - 1) < 1e-9

        # --- повторный запуск: всё пропускается
        exp2 = Exporter(FakeAfc(files), items, ExportOptions(str(dest), True, True), lambda d: None)
        asyncio.run(exp2.run())
        s2 = exp2.summary("done")
        print("summary 2:", {k: s2[k] for k in ("copied", "converted", "skipped")})
        assert s2["skipped"] == 4 and s2["copied"] == 0

        # --- без структуры: конфликт имён IMG_0003.JPG
        plan = plan_targets(items, Path(tmp) / "flat", keep_structure=False)
        names = sorted(t.name for _, t in plan)
        print("flat names:", names)
        assert "100APPLE_IMG_0003.JPG" in names and "101APPLE_IMG_0003.JPG" in names
        assert len(set(names)) == len(names)

        # --- отмена посреди экспорта
        async def cancel_run():
            ex = Exporter(FakeAfc(files), items, ExportOptions(str(Path(tmp) / "c"), True, False), lambda d: None)
            t = asyncio.create_task(ex.run())
            await asyncio.sleep(0.01)
            t.cancel()
            try:
                await t
            except asyncio.CancelledError:
                pass
            return ex
        asyncio.run(cancel_run())
        assert not list((Path(tmp) / "c").rglob("*.part")), "partial files left after cancel"
        print("cancel cleanup: OK")

    print("ALL PIPELINE TESTS PASSED")


if __name__ == "__main__":
    main()
