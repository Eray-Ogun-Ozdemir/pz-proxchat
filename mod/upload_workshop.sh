#!/bin/bash
# PZ Prox Chat modunu SteamCMD ile Steam Workshop'a yükler/günceller.
# Kullanım: bash mod/upload_workshop.sh [steam_kullanici_adi]
# Şifre ve Steam Guard kodunu SteamCMD kendisi sorar.
set -e
VDF="$HOME/Zomboid/Workshop/pzproxchat_item.vdf"
if [ ! -f "$VDF" ]; then
  echo "Bulunamadı: $VDF"; exit 1
fi
STEAM_USER="$1"
if [ -z "$STEAM_USER" ]; then
  read -r -p "Steam kullanıcı adın: " STEAM_USER
fi
steamcmd +login "$STEAM_USER" +workshop_build_item "$VDF" +quit
