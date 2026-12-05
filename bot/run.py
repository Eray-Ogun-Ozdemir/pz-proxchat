"""Botu başlatır:  python run.py [config.toml]"""

import logging
import sys
from pathlib import Path

from proxchat.bot import ProxChatBot
from proxchat.config import load_config


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg_path = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name("config.toml"))
    if not cfg_path.exists():
        raise SystemExit(f"{cfg_path} bulunamadı. config.example.toml dosyasını config.toml olarak kopyala.")
    cfg = load_config(cfg_path)
    ProxChatBot(cfg).run(cfg.token, log_handler=None)


if __name__ == "__main__":
    main()
