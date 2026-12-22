Первый релиз. Программа забирает фото и видео с iPhone по кабелю, конвертирует HEIC в JPG и сохраняет даты, GPS и параметры съёмки.

| Система | Файл |
| --- | --- |
| Windows 10 и 11 | `iPhoneToWindows.exe` |
| Linux x86_64 | `iPhoneToLinux-x86_64.AppImage` |
| Linux x86_64, если AppImage не запускается | `iPhoneToLinux-x86_64.tar.gz` |

**Windows.** Скачайте exe и запустите, установка не нужна. Нужен драйвер Apple: он ставится вместе с приложением «Устройства Apple» из Microsoft Store или с iTunes. При первом запуске SmartScreen может предупредить о неизвестном издателе, потому что файл не подписан. Нажмите «Подробнее», затем «Выполнить в любом случае».

**Linux.** Нужен пакет `usbmuxd`.

```bash
sudo apt install usbmuxd
chmod +x iPhoneToLinux-x86_64.AppImage
./iPhoneToLinux-x86_64.AppImage
```

Экспорт с настоящего iPhone проверен в Windows. Linux-версия проверена автоматическими тестами и запуском в Ubuntu, Debian и Fedora, но без телефона. Если что-то не работает, напишите в Issues.

Контрольные суммы лежат в `SHA256SUMS.txt`.
