"""Реальный экспорт нескольких файлов с подключённого iPhone в указанную папку и проверка результата.

Запуск: .venv\\Scripts\\python.exe tests\\real_export_sample.py <папка> [кол-во]
"""

import asyncio
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image  # noqa: E402
from pymobiledevice3.lockdown import create_using_usbmux  # noqa: E402
from pymobiledevice3.services.afc import AfcService  # noqa: E402

from app.device import DeviceService  # noqa: E402
from app.exporter import Exporter, ExportOptions  # noqa: E402
from app.media import DCIM_ROOT, MediaItem, media_ext, newest_first  # noqa: E402
from app.device import _asset_key, _ts  # noqa: E402


async def main(dest: str, count: int) -> None:
    ld = await create_using_usbmux(autopair=False, connection_type="USB")
    async with AfcService(ld) as afc:
        trashed = await DeviceService._load_trashed_keys(afc)
        items = []
        for folder in await afc.listdir(DCIM_ROOT):
            if folder in (".", ".."):
                continue
            d = f"{DCIM_ROOT}/{folder}"
            if (await afc.stat(d)).get("st_ifmt") != "S_IFDIR":
                continue
            for n in await afc.listdir(d):
                ext = media_ext(n)
                if not ext or _asset_key(folder, n) in trashed:
                    continue
                st = await afc.stat(f"{d}/{n}")
                items.append(MediaItem(f"{d}/{n}", folder, n, ext, st["st_size"], _ts(st["st_mtime"]), _ts(st["st_birthtime"])))
        heic = [i for i in newest_first(items) if i.is_heic][:count]
        other = [i for i in newest_first(items) if not i.is_heic and i.size < 60_000_000][:2]
        sample = heic + other
        print("exporting:", [i.name for i in sample])
        exp = Exporter(afc, sample, ExportOptions(dest, True, True), lambda d: None)
        await exp.run()
        print("summary:", {k: v for k, v in exp.summary("done").items() if k in ("copied", "converted", "skipped", "errors")})
        for it in sample:
            out = Path(dest) / it.rel_dir / it.output_name
            st = os.stat(out)
            line = (f"{out.name}: created {datetime.fromtimestamp(st.st_birthtime):%Y-%m-%d %H:%M:%S} "
                    f"(iPhone {datetime.fromtimestamp(it.birthtime):%Y-%m-%d %H:%M:%S}), "
                    f"modified {datetime.fromtimestamp(st.st_mtime):%Y-%m-%d %H:%M:%S}")
            if it.is_heic:
                with Image.open(out) as im:
                    e = im.getexif()
                    icc = im.info.get("icc_profile") or b""
                    line += (f" | DateTimeOriginal={e.get_ifd(0x8769).get(0x9003)} model={e.get(0x0110)} "
                             f"GPS={'yes' if e.get_ifd(0x8825) else 'no'} ICC={'Display P3' if b'Display P3' in icc else len(icc)}")
            print(line)
    await ld.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 3))
