#!/bin/bash
# Botu başlatır; ilk seferde sanal ortamı kurar.
# Kullanım: bash bot/start.sh   (durdurmak için Ctrl+C)
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi
if [ ! -f config.toml ]; then
  echo "config.toml yok: config.example.toml dosyasını config.toml olarak kopyalayıp doldur."
  exit 1
fi
exec .venv/bin/python -u run.py "$@"
