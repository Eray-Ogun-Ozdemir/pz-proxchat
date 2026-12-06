#!/usr/bin/env python3
"""PZ Prox Chat relay: oyunu açan bilgisayarda çalışır.

PZProxChat modunun yazdığı konum dosyasını izler ve her güncellendiğinde
merkezi Discord botuna gönderir. Sadece Python 3.8+ standart kütüphanesi
gerekir, kurulacak paket yok.

İlk çalıştırma:
    python3 pzproxchat_relay.py --url https://BOT_ADRESI --key pzp_...
Bilgiler yanındaki pzproxchat_relay.json dosyasına kaydedilir; sonra:
    python3 pzproxchat_relay.py
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

CONFIG_FILE = Path(__file__).with_name("pzproxchat_relay.json")
DEFAULT_FILE = Path.home() / "Zomboid" / "Lua" / "pzproxchat_positions.json"
FRESH_SECONDS = 5  # bundan eski dosya = oyun kapalı, gönderme


def load_saved() -> dict:
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(cfg: dict) -> None:
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    try:
        os.chmod(CONFIG_FILE, 0o600)
    except OSError:
        pass


def post(url: str, key: str, body: bytes) -> tuple[int, str]:
    req = urllib.request.Request(
        url.rstrip("/") + "/v1/positions",
        data=body,
        method="POST",
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "User-Agent": "pzproxchat-relay/1",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def main() -> int:
    try:
        sys.stdout.reconfigure(line_buffering=True)  # servis olarak çalışırken de satır satır yazsın
    except AttributeError:
        pass
    saved = load_saved()
    ap = argparse.ArgumentParser(description="PZ Prox Chat relay")
    ap.add_argument("--url", default=saved.get("url"), help="Botun adresi, örn. https://pz.ornek.com")
    ap.add_argument("--key", default=os.environ.get("PZPROX_KEY") or saved.get("key"), help="/kurulum'un verdiği anahtar")
    ap.add_argument("--file", default=saved.get("file") or str(DEFAULT_FILE), help="Konum dosyası")
    ap.add_argument("--interval", type=float, default=1.0, help="Kontrol aralığı (sn)")
    args = ap.parse_args()

    if not args.url or not args.key:
        print("Önce adres ve anahtarı ver:\n  python3 pzproxchat_relay.py --url https://BOT_ADRESI --key pzp_...")
        return 2
    if not args.url.startswith(("http://", "https://")):
        print("Adres http:// veya https:// ile başlamalı.")
        return 2
    if args.url.startswith("http://") and not any(h in args.url for h in ("localhost", "127.0.0.1")):
        print("Uyarı: http:// şifresiz; mümkünse https:// kullan.")

    new = {"url": args.url, "key": args.key, "file": args.file}
    if new != saved:
        save(new)
        print(f"Ayarlar kaydedildi: {CONFIG_FILE}")

    path = Path(args.file).expanduser()
    print(f"Konum dosyası izleniyor: {path}")
    print(f"Gönderiliyor: {args.url}  (durdurmak için Ctrl+C)")

    last_mtime = 0.0
    waiting_printed = False
    errors = 0
    while True:
        try:
            mtime = path.stat().st_mtime
        except OSError:
            mtime = 0.0
        fresh = mtime and time.time() - mtime < FRESH_SECONDS
        if not fresh:
            if not waiting_printed:
                print("Oyun bekleniyor (mod konum yazmıyor)...")
                waiting_printed = True
        elif mtime != last_mtime:
            last_mtime = mtime
            try:
                body = path.read_bytes()
                json.loads(body)  # yarım yazılmışsa bu turu atla
            except (OSError, ValueError):
                time.sleep(0.2)
                continue
            try:
                status, text = post(args.url, args.key, body)
            except (urllib.error.URLError, OSError) as e:
                status, text = 0, str(e)
            if status == 200:
                if waiting_printed or errors:
                    print("Bağlandı, konumlar gönderiliyor.")
                waiting_printed = False
                errors = 0
            else:
                errors += 1
                if errors in (1, 10) or errors % 60 == 0:
                    print(f"Gönderilemedi ({status}): {text[:200]}")
                if status == 401:
                    print("Anahtar geçersiz. Discord'da /anahtar_yenile ile yeni anahtar al.")
                    return 1
                time.sleep(min(30, errors))
        time.sleep(args.interval)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nDurduruldu.")
