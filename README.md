# PZ Prox Chat: Project Zomboid için Discord yakınlık sohbeti

Project Zomboid (Build 42) oyuncularını oyundaki konumlarına göre Discord ses kanallarına otomatik olarak taşır. Oyunda yan yana olanlar aynı kanalda konuşur. Uzaklaşan oyuncu kendi kanalına ayrılır.

```
[PZ sunucusu / co-op host]  Lua mod → her saniye ~/Zomboid/Lua/pzproxchat_positions.json
            ↓
[Python bot]  dosyayı okur → yakın oyuncuları gruplar (zincirleme)
            ↓
[Discord]  📍 Grup N kanallarına taşır · yalnız veya ölü olan → 🔇 Yalnız · oyunda olmayan → 🧟 Lobi
```

- **Zincirleme gruplama:** A, B'ye yakın ve B de C'ye yakınsa üçü de aynı kanalda olur.
- **Histerezis:** Kanala girmek için `join_distance` (20 kare) içinde olmak gerekir. Ayrılmak için `leave_distance` (26 kare) aşılmalıdır. Böylece sınırda duranlar kanallar arasında gidip gelmez.
- **Kat farkı:** Her kat farkı `floor_penalty` (8) kare sayılır.
- **🔇 Yalnız** kanalında kimse konuşamaz. Yakınında kimse olmayanlar ve ölüler burada bekler.
- Oyun kapanırsa (konum dosyası 10 saniye güncellenmezse) herkes lobiye döner.

> Discord botları kişi başına ses seviyesini ayarlayamaz. Bu yüzden "uzaklaştıkça yavaş yavaş kısılma" yoktur, yalnızca "aynı kanal veya ayrı kanal" vardır.

## 1. Lua modunu kur

`mod/PZProxChat` klasörünü Zomboid mod klasörüne kopyala:

```bash
mkdir -p ~/Zomboid/mods && cp -R mod/PZProxChat ~/Zomboid/mods/
```

Windows'ta hedef klasör `C:\Users\<sen>\Zomboid\mods\` olur.

**Co-op (Host):** Ana menüde *Host → Manage Settings → (ayar dosyan) → Mods* yolunu izle ve **PZ Prox Chat (Discord)** modunu ekle. Mod sadece sunucu tarafında çalışır. Arkadaşlarının modu ayrıca kurmasına gerek yoktur.

Oyunun kendi VOIP'iyle Discord sesi üst üste binmesin diye sunucu ayarlarında `VoiceEnable=false` yapmanı öneririm.

Kontrol: oyun açıkken `~/Zomboid/Lua/pzproxchat_positions.json` dosyası her saniye güncellenmelidir.

## 2. Discord botunu oluştur

1. <https://discord.com/developers/applications> → **New Application** → **Bot** → **Reset Token** ile token'ı al.
2. **OAuth2 → URL Generator** bölümünde şunları seç:
   - Kapsamlar: `bot`, `applications.commands`
   - Yetkiler: *View Channels, Connect, Manage Channels, Manage Roles, Move Members*

   Oluşan bağlantıyla botu sunucuna davet et. Ayrıcalıklı intent (Privileged Intent) açman gerekmez.
3. Discord'da *Ayarlar → Gelişmiş → Geliştirici Modu*'nu aç, sunucuna sağ tıkla ve **ID'yi Kopyala** de.

## 3. Botu çalıştır (PZ ile aynı bilgisayarda)

```bash
cd bot
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp config.example.toml config.toml   # token ve guild_id'yi doldur
python run.py
```

Python 3.11 veya üstü gerekir. Bot ilk açılışta **Yakınlık Sohbeti** kategorisini, **🧟 Lobi** ve **🔇 Yalnız** kanallarını kendisi oluşturur.

## 4. Oynarken

| Komut | Ne yapar |
|---|---|
| `/bagla oyun_adi` | Discord hesabını oyundaki kullanıcı adına bağlar (bir kez yapılır) |
| `/coz` | Bağlantıyı kaldırır |
| `/durum` | Oyunun açık olup olmadığını, oyundakileri ve senin bağlantını gösterir |
| `/yonetici_bagla @üye oyun_adi` | Yönetici başkası adına bağlama yapar |

Herkes **🧟 Lobi** kanalına girer, gerisini bot halleder. Kategori dışındaki ses kanallarına dokunulmaz.

## Ayarlar

Tüm ayarlar `bot/config.example.toml` dosyasında açıklamalarıyla birlikte duruyor. Lua tarafında yazma sıklığı `PZProxChat_Server.lua` içindeki `INTERVAL_MS` değeridir.

## Test

```bash
cd bot && pip install pytest && pytest
```
