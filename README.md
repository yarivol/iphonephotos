<div align="center">

<img src="assets/icon.svg" width="88" height="88" alt="">

# iPhone Photos

Забирает фото и видео с iPhone на компьютер по кабелю.<br>
Без iCloud и без iTunes-синхронизации, HEIC сразу превращается в обычный JPG.

[![Релиз](https://img.shields.io/github/v/release/yarivol/iphonephotos?label=%D1%80%D0%B5%D0%BB%D0%B8%D0%B7&color=0A84FF)](https://github.com/yarivol/iphonephotos/releases/latest)
[![Сборка](https://img.shields.io/github/actions/workflow/status/yarivol/iphonephotos/build.yml?branch=master&label=%D1%81%D0%B1%D0%BE%D1%80%D0%BA%D0%B0)](https://github.com/yarivol/iphonephotos/actions/workflows/build.yml)
[![Лицензия](https://img.shields.io/badge/%D0%BB%D0%B8%D1%86%D0%B5%D0%BD%D0%B7%D0%B8%D1%8F-GPL--3.0-555)](LICENSE)

**[Скачать для Windows](https://github.com/yarivol/iphonephotos/releases/latest/download/iPhoneToWindows.exe)** &nbsp;|&nbsp; **[Скачать для Linux](https://github.com/yarivol/iphonephotos/releases/latest/download/iPhoneToLinux-x86_64.AppImage)** &nbsp;|&nbsp; [Все файлы](https://github.com/yarivol/iphonephotos/releases/latest)

<img src="docs/export.png" width="860" alt="Окно программы во время экспорта">

<sub>На скриншотах демонстрационные данные.</sub>

</div>

## Что умеет

- **Конвертирует HEIC в JPG** с качеством 95 и сохраняет дату съёмки, GPS, параметры камеры и цветовой профиль Display P3. Остальные форматы (JPG, PNG, GIF, MOV, MP4) копируются без изменений.
- **Возвращает правильные даты файлов.** Дата создания и дата изменения берутся с iPhone, поэтому сортировка по дате в проводнике работает как надо.
- **Не тащит удалённое.** Снимки из «Недавно удалённых» ещё 30 дней физически лежат в папке с фото на телефоне. Программа сверяется с медиатекой iPhone и пропускает их.
- **Продолжает с того же места.** Уже скопированные файлы пропускаются, поэтому после обрыва кабеля достаточно запустить экспорт ещё раз.
- **Показывает превью** последних снимков, скорость и оставшееся время.
- **Работает локально.** Файлы идут по кабелю прямо в выбранную папку и никуда не отправляются.

## Как пользоваться

### Windows 10 и 11

1. Установите «Устройства Apple» (Apple Devices) из Microsoft Store или iTunes. Вместе с ними ставится драйвер, без которого Windows не общается с iPhone. Если они уже есть, пропустите этот шаг.
2. Скачайте [iPhoneToWindows.exe](https://github.com/yarivol/iphonephotos/releases/latest/download/iPhoneToWindows.exe) и запустите. Установка не нужна.
3. Подключите iPhone кабелем, разблокируйте его и нажмите «Доверять».
4. Выберите папку и запустите экспорт.

Файл не подписан платным сертификатом, поэтому при первом запуске SmartScreen может показать предупреждение. Нажмите «Подробнее», затем «Выполнить в любом случае». Исходный код открыт, а exe собирает [GitHub Actions](.github/workflows/build.yml) прямо из этого репозитория.

### Linux

Нужна 64-битная система с glibc 2.35 или новее (Ubuntu 22.04, Debian 12, свежая Fedora и им подобные) и пакет `usbmuxd`.

```bash
sudo apt install usbmuxd        # Fedora: sudo dnf install usbmuxd, Arch: sudo pacman -S usbmuxd
chmod +x iPhoneToLinux-x86_64.AppImage
./iPhoneToLinux-x86_64.AppImage
```

Если AppImage не запускается, возьмите `iPhoneToLinux-x86_64.tar.gz`, распакуйте и запустите `iphone-to-linux/iphone-to-linux`.

<table>
<tr>
<td width="50%"><img src="docs/connect.png" alt="Экран ожидания телефона"></td>
<td width="50%"><img src="docs/done.png" alt="Итоги экспорта"></td>
</tr>
<tr>
<td align="center"><sub>Телефон определяется сам</sub></td>
<td align="center"><sub>После экспорта видно, что скопировано</sub></td>
</tr>
</table>

## Как это работает

1. Программа подключается к телефону через ту же службу, что и iTunes: в Windows это Apple Mobile Device Service, в Linux `usbmuxd`. Протокол реализует библиотека [pymobiledevice3](https://github.com/doronz88/pymobiledevice3).
2. По протоколу AFC она обходит папку `/DCIM`, где iPhone хранит снимки, и читает базу `Photos.sqlite`, чтобы отсеять удалённые.
3. Файлы читаются блоками по 4 МБ и пишутся во временный `.part`, который переименовывается только после полной записи. Недокачанных снимков в папке не остаётся.
4. HEIC декодируется через libheif и сохраняется в JPG без потери цветового разрешения (4:4:4). Если снимок не удалось конвертировать, рядом сохраняется оригинал.

На телефоне ничего не меняется и не удаляется: программа только читает.

## Что стоит знать

- Если в iPhone включена «Оптимизация хранилища», часть оригиналов лежит только в iCloud. По кабелю их забрать нельзя.
- Живые фото сохраняются парой файлов: снимок и видео MOV.
- В Linux у файлов выставляется только дата изменения, дату создания система менять не даёт.
- Экспорт с настоящего телефона проверен в Windows на iPhone 14 Pro. Linux-версия проверена автоматическими тестами и запуском в Ubuntu, Debian и Fedora, но пока без телефона. Если попробуете, расскажите в [Issues](https://github.com/yarivol/iphonephotos/issues).

**Не видит телефон?** Разблокируйте экран, переподключите кабель и проверьте, что он передаёт данные, а не только заряжает. Если в прошлый раз нажали «Не доверять», отключите и снова подключите кабель.

**Где журналы?** В Windows `%LOCALAPPDATA%\iPhoneToWindows`, в Linux `~/.local/state/iphone-to-linux`. Перед тем как прикладывать `app.log` к Issue, учтите, что в нём есть идентификатор телефона (UDID).

## Запуск из исходников

Нужен Python 3.11 или новее. В Windows достаточно запустить `start.bat`: он сам создаст окружение и поставит зависимости. В Linux:

```bash
git clone https://github.com/yarivol/iphonephotos.git
cd iphonephotos
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.pyw
```

Сборка своего файла: `pip install pyinstaller`, затем `pyinstaller packaging/app.spec`. Результат появится в `dist`. Для AppImage после этого запустите `packaging/build_appimage.sh`.

<details>
<summary>Устройство проекта</summary>

| Путь | Что внутри |
| --- | --- |
| `main.pyw` | точка входа |
| `app/device.py` | подключение к iPhone, поиск снимков, превью |
| `app/exporter.py` | копирование, пропуск готовых, отмена |
| `app/converter.py` | HEIC в JPG, миниатюры |
| `app/platform_support.py`, `app/winsvc.py` | различия Windows и Linux |
| `app/ui/` | интерфейс на PySide6 |
| `tests/` | проверки экспорта с имитацией телефона |
| `packaging/` | сборка exe и AppImage |

</details>

## Лицензия

[GPL-3.0](LICENSE), как и у pymobiledevice3, на которой всё держится.

Проект не связан с Apple. iPhone, iCloud и iTunes являются товарными знаками Apple Inc.
