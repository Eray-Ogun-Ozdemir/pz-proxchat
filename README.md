# PZ Prox Chat: Project Zomboid için Discord yakınlık sohbeti

Project Zomboid (Build 42) oyuncularını oyundaki konumlarına göre Discord ses kanallarına otomatik olarak taşır. Oyunda yan yana olanlar aynı kanalda konuşur, uzaklaşan oyuncu kendi kanalına ayrılır. Tek bir bot birden fazla Discord sunucusuna hizmet verir.

```
[Oyunu açan bilgisayar]
  Lua mod  → her saniye ~/Zomboid/Lua/pzproxchat_positions.json
  relay    → dosyayı okur, HTTPS ile bota gönderir (sunucuya özel anahtarla)
                ↓
[Merkezi bot]  HTTP API + Discord botu → yakın oyuncuları gruplar (zincirleme)
                ↓
[Discord]  📍 Grup N · yalnız veya ölü → 🔇 Yalnız · oyunda değil → 🧟 Lobi
```

- **Zincirleme gruplama:** A, B'ye yakın ve B de C'ye yakınsa üçü aynı kanalda olur.
- **Histerezis:** Kanala girmek için 20 kare içinde olmak, ayrılmak için 26 kareyi aşmak gerekir. Sunucu yöneticisi `/ayar` ile değiştirebilir.
- **Kat farkı:** Her kat farkı 8 kare sayılır.
- **🔇 Yalnız** kanalında kimse konuşamaz. Yakınında kimse olmayanlar ve ölüler burada bekler.
- Relay'den 10 saniye veri gelmezse oyun kapalı sayılır, herkes lobiye döner.

> Discord botları kişi başına ses seviyesini ayarlayamaz. "Uzaklaştıkça yavaş yavaş kısılma" yoktur, yalnızca "aynı kanal veya ayrı kanal" vardır.

Steam Workshop: <https://steamcommunity.com/sharedfiles/filedetails/?id=3851733261>

## Arkadaşlarla oynarken (şu anki kurulum)

Bot, oyunu host eden kişinin bilgisayarında oyunla birlikte çalışır ve konum dosyasını doğrudan okur (`config.toml` içinde `[[local]]`, API kapalı). Relay gerekmez.

**Host eden kişi:**
1. PZ'de co-op sunucuyu modla birlikte başlat (*Host → Manage Settings → Mods*, VOIP kapalı).
2. Botu başlat:
   ```bash
   bash bot/start.sh
   ```
   Oyun bitince terminalde `Ctrl+C` ile durdur.

**Arkadaşlar:**
1. Workshop'tan moda abone olur (ya da oyun girişte kendisi indirir).
2. Discord'da bir kez `/bagla oyun_adi` yazar, oynarken **🧟 Lobi** kanalına girer.

Bot kapalıyken ya da oyun açık değilken kimse taşınmaz, herkes kanallarda serbestçe konuşur.

## Başka sunucular için merkezi bot (isteğe bağlı)

Bot 7/24 açık bir makinede barındırılırsa birden fazla Discord sunucusuna hizmet verebilir; her sunucunun oyunu konumları **relay** ile gönderir. Şu an barındırılmıyor, aşağıdaki adımlar bot sahibinin botu barındırmasından sonra geçerli olur.

1. **Botu davet et:** [PZ Prox Chat davet bağlantısı](https://discord.com/oauth2/authorize?client_id=1578951609029763234&permissions=286262288&scope=bot+applications.commands)
2. **Discord'da `/kurulum` yaz** (Sunucuyu Yönet yetkisi gerekir). Bot kanalları oluşturur ve bir **relay anahtarı** verir. Anahtar bir kez gösterilir, kaybedersen `/anahtar_yenile`.
3. **Modu ekle:** Workshop'tan abone ol, *Host → Manage Settings → Mods* bölümünden ekle. Oyunun kendi VOIP'ini kapat (`VoiceEnable=false`).
4. **Relay'i çalıştır** (oyunu açan bilgisayarda, oyun açıkken): [`relay/pzproxchat_relay.py`](relay/pzproxchat_relay.py) dosyasını indir ve `/kurulum`'un verdiği komutu çalıştır:
   ```bash
   python3 pzproxchat_relay.py --url https://BOT_ADRESI --key pzp_...
   ```
   Sadece Python 3.8+ gerekir. Ayarlar yanındaki `pzproxchat_relay.json` dosyasına kaydedilir, sonraki seferlerde `python3 pzproxchat_relay.py` yeterli.
5. **Oyuncular** bir kez `/bagla oyun_adi` yazar ve **🧟 Lobi** ses kanalına girer.

Relay sadece oyuncu adlarını, konumlarını ve ölü olup olmadıklarını gönderir. Dosyalarına erişemediğin kiralık PZ sunucularında relay çalıştırılamaz.

### Komutlar

| Komut | Kim | Ne yapar |
|---|---|---|
| `/bagla oyun_adi` | herkes | Discord hesabını oyundaki kullanıcı adına bağlar |
| `/coz` | herkes | Bağlantıyı kaldırır |
| `/durum` | herkes | Oyunun açık olup olmadığını, son veriyi, oyundakileri ve bağlantını gösterir |
| `/kurulum` | yönetici | Kanalları oluşturur, relay anahtarı verir |
| `/anahtar_yenile` | yönetici | Yeni relay anahtarı üretir, eskisi geçersiz olur |
| `/ayar katilma ayrilma kat_cezasi` | yönetici | Bu sunucunun mesafelerini değiştirir |
| `/yonetici_bagla @üye oyun_adi` | yönetici | Başkası adına bağlama yapar |

## Botu barındırmak (bot sahibi için)

Merkezi bot 7/24 açık bir makinede (VPS vb.) çalışmalı ve relay'lerin ulaşabileceği bir HTTPS adresi olmalı.

```bash
cd bot
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp config.example.toml config.toml   # token ve api.public_url'yi doldur
python run.py
```

- Python 3.11+ gerekir.
- `config.toml` içinde `[api] enabled = true` yap. API varsayılan olarak `127.0.0.1:8080`'de dinler (`PORT` ortam değişkeni de olur). Önüne HTTPS sağlayan bir ters vekil koy, örneğin Caddy: `pz.ornek.com { reverse_proxy localhost:8080 }`. Barındırma hizmeti doğrudan porta bağlanıyorsa `host = "0.0.0.0"` gerekir.
- Sunucu kayıtları `bot/data/guilds.json` dosyasında tutulur. Relay anahtarlarının yalnızca SHA-256 özeti saklanır.
- Bot oyunla aynı bilgisayarda çalışıyorsa, o sunucu için `[[local]]` ile relay'siz doğrudan dosya okuma tanımlanabilir (bkz. `config.example.toml`).
- Discord Developer Portal'da ayrıcalıklı intent gerekmez. Botun "Public Bot" ayarı açık olmalı ki başkaları davet edebilsin.

## Modu geliştirmek

- Lua modu: [`mod/PZProxChat`](mod/PZProxChat). Yazma sıklığı `PZProxChat_Server.lua` içindeki `INTERVAL_MS`.
- Yerel deneme: `mkdir -p ~/Zomboid/mods && cp -R mod/PZProxChat ~/Zomboid/mods/`
- Workshop'u güncellemek: `~/Zomboid/Workshop/PZProxChat/Contents/mods/` altını yenile, sonra `bash mod/upload_workshop.sh` (SteamCMD gerekir: `brew install --cask steamcmd`). Açıklama: [`mod/workshop_description.txt`](mod/workshop_description.txt).

## Test

```bash
cd bot && pip install pytest && pytest
```
