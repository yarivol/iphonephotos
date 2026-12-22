#!/usr/bin/env bash
# Запускает собранную программу на несколько секунд и проверяет, что она дошла до окна без ошибок.
# Использование: smoke_linux.sh <программа> [скриншот.png]
set -euo pipefail
export XDG_STATE_HOME="$(mktemp -d)" SMOKE_MS=8000
"$1" --smoke-test &
pid=$!
if [ -n "${2:-}" ]; then
    sleep 5
    import -window root "$2"
fi
wait "$pid"
logs="$XDG_STATE_HOME/iphone-to-linux"
if [ -e "$logs/error.log" ]; then cat "$logs/error.log"; exit 1; fi
test -e "$logs/app.log"
echo "SMOKE OK: $1"
