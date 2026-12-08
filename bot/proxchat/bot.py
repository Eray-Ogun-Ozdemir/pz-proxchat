"""Discord botu: birden fazla Discord sunucusunda oyuncuları oyundaki
yakınlığa göre ses kanallarına taşır.

Her sunucunun konumları ya relay'den (HTTP API) ya da bot oyunla aynı
bilgisayardaysa doğrudan yerel dosyadan gelir.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field

import discord
from discord import app_commands
from discord.ext import tasks

from .api import start_api
from .config import Config
from .grouping import PlayerPos, assign_channels, cluster_players
from .guilds import GuildStore
from .positions import PartialRead, PositionCache, read_positions

log = logging.getLogger("proxchat")


@dataclass
class GuildState:
    """Bir Discord sunucusunun çalışma anındaki durumu (diske yazılmaz)."""

    category: discord.CategoryChannel | None = None
    lobby: discord.VoiceChannel | None = None
    lonely: discord.VoiceChannel | None = None
    group_channels: list[discord.VoiceChannel] = field(default_factory=list)
    online_names: set[str] = field(default_factory=set)
    game_online: bool = False
    warned_forbidden: bool = False
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class ProxChatBot(discord.Client):
    def __init__(self, cfg: Config):
        # Varsayılan intent'ler (guilds + voice_states) yeterli; ayrıcalıklı intent gerekmez.
        super().__init__(intents=discord.Intents.default())
        self.cfg = cfg
        self.tree = app_commands.CommandTree(self)
        self.store = GuildStore(cfg.data_file)
        self.cache = PositionCache()
        self.states: dict[int, GuildState] = {}
        self.local_files = {s.guild_id: s.positions_file for s in cfg.local_sources}
        self._api_runner = None
        self.loop_task = tasks.loop(seconds=cfg.update_interval_seconds)(self._safe_tick)

    def state(self, guild_id: int) -> GuildState:
        return self.states.setdefault(guild_id, GuildState())

    # ------------------------------------------------------------------ setup

    async def setup_hook(self) -> None:
        self._register_commands()
        # Eski sürümden kalan sunucuya özel komutları temizle (yoksa iki kez görünür).
        for gid in self.local_files:
            g = discord.Object(id=gid)
            self.tree.clear_commands(guild=g)
            await self.tree.sync(guild=g)
        await self.tree.sync()
        if self.cfg.api_enabled:
            self._api_runner = await start_api(self.store, self.cache, self.cfg.api_host, self.cfg.api_port)

    async def close(self) -> None:
        if self._api_runner is not None:
            await self._api_runner.cleanup()
        await super().close()

    async def on_ready(self) -> None:
        log.info("Giriş yapıldı: %s, %d sunucuda", self.user, len(self.guilds))
        for gid in self.local_files:
            if not self.store.is_setup(gid) and self.get_guild(gid):
                self.store.mark_setup(gid)  # yerel kaynak tanımlıysa kurulu say
        if not self.loop_task.is_running():
            self.loop_task.start()
        kurulu = [g.name for g in self.guilds if self.store.is_setup(g.id)]
        log.info("Hazır. Kurulu sunucular: %s", ", ".join(kurulu) or "yok (/kurulum ile kur)")

    async def on_guild_join(self, guild: discord.Guild) -> None:
        log.info("Yeni sunucuya eklendi: %s (%s). Yönetici /kurulum yazmalı.", guild.name, guild.id)

    async def on_guild_remove(self, guild: discord.Guild) -> None:
        log.info("Sunucudan çıkarıldı: %s (%s)", guild.name, guild.id)
        self.states.pop(guild.id, None)

    async def _safe_tick(self) -> None:
        for gid in self.store.setup_guild_ids():
            guild = self.get_guild(gid)
            if guild is None:
                continue
            try:
                await self._tick_guild(guild)
            except Exception:
                log.exception("%s sunucusunda döngü hatası", guild.name)

    # --------------------------------------------------------------- settings

    def _distances(self, guild_id: int) -> tuple[float, float, float]:
        s = self.store.settings(guild_id)
        join = s.get("join_distance", self.cfg.join_distance)
        leave = max(join, s.get("leave_distance", self.cfg.leave_distance))
        return join, leave, s.get("floor_penalty", self.cfg.floor_penalty)

    def _players(self, guild_id: int) -> list[PlayerPos] | None:
        """None: oyun kapalı / veri yok. PartialRead: bu turu atla."""
        path = self.local_files.get(guild_id)
        if path is not None:
            return read_positions(path, self.cfg.stale_seconds)
        return self.cache.get(guild_id, self.cfg.stale_seconds)

    # --------------------------------------------------------------- channels

    async def _ensure_channels(self, guild: discord.Guild, st: GuildState) -> None:
        cfg = self.cfg
        cat = discord.utils.get(guild.categories, name=cfg.category_name)
        if cat is None:
            log.info("[%s] Kategori oluşturuluyor: %s", guild.name, cfg.category_name)
            cat = await guild.create_category(cfg.category_name, reason="PZ yakınlık sohbeti")
        st.category = cat

        lobby = discord.utils.get(cat.voice_channels, name=cfg.lobby_channel_name)
        if lobby is None:
            lobby = await cat.create_voice_channel(cfg.lobby_channel_name, position=0)
        st.lobby = lobby

        lonely = discord.utils.get(cat.voice_channels, name=cfg.lonely_channel_name)
        if lonely is None:
            # Yalnız kanalında kimse konuşamaz (mikrofon kanal izniyle kapalı).
            overwrites = {guild.default_role: discord.PermissionOverwrite(speak=False)}
            lonely = await cat.create_voice_channel(cfg.lonely_channel_name, overwrites=overwrites, position=1)
        st.lonely = lonely

        st.group_channels = sorted(
            (vc for vc in cat.voice_channels if vc.name.startswith(cfg.group_channel_prefix)),
            key=lambda vc: vc.name,
        )

    async def _create_group_channel(self, st: GuildState) -> discord.VoiceChannel:
        assert st.category is not None
        used = {vc.name for vc in st.group_channels}
        n = 1
        while f"{self.cfg.group_channel_prefix} {n}" in used:
            n += 1
        ch = await st.category.create_voice_channel(f"{self.cfg.group_channel_prefix} {n}")
        st.group_channels.append(ch)
        return ch

    async def _cleanup_channels(self, st: GuildState, used_ids: set[int]) -> None:
        idle = [vc for vc in st.group_channels if vc.id not in used_ids and not vc.members]
        for vc in idle[self.cfg.spare_channels:]:
            try:
                await vc.delete(reason="PZ yakınlık: boş grup kanalı")
                st.group_channels.remove(vc)
            except discord.HTTPException as e:
                log.warning("Kanal silinemedi %s: %s", vc.name, e)

    # ------------------------------------------------------------------- tick

    async def _tick_guild(self, guild: discord.Guild) -> None:
        st = self.state(guild.id)
        async with st.lock:
            await self._ensure_channels(guild, st)
            try:
                players = self._players(guild.id)
            except PartialRead:
                return
            st.game_online = players is not None
            st.online_names = {p.name for p in players or []}
            assert st.lobby and st.lonely

            managed = [st.lobby, st.lonely, *st.group_channels]
            members = [m for ch in managed for m in ch.members if not m.bot]
            target: dict[discord.Member, discord.VoiceChannel] = {}
            used_ids: set[int] = set()

            if players is None:
                # Oyun kapalı: herkes lobide.
                for m in members:
                    target[m] = st.lobby
            else:
                by_name = {p.name: p for p in players}
                in_game: dict[str, discord.Member] = {}
                for m in members:
                    gname = self.store.game_name(guild.id, m.id)
                    p = by_name.get(gname) if gname else None
                    if p is None:
                        target[m] = st.lobby  # bağlı değil ya da oyunda değil
                    elif p.dead:
                        target[m] = st.lonely
                    else:
                        in_game[gname] = m

                group_ids = {vc.id for vc in st.group_channels}
                current = {
                    n: m.voice.channel.id
                    for n, m in in_game.items()
                    if m.voice and m.voice.channel and m.voice.channel.id in group_ids
                }
                join, leave, floor = self._distances(guild.id)
                groups = cluster_players(
                    [by_name[n] for n in in_game], join, leave, floor, previous_group=current
                )
                multi = [g for g in groups if len(g) >= 2]
                for g in groups:
                    if len(g) == 1:
                        target[in_game[next(iter(g))]] = st.lonely

                assigned = assign_channels(multi, current, [vc.id for vc in st.group_channels])
                by_id = {vc.id: vc for vc in st.group_channels}
                for g, ch_id in zip(multi, assigned):
                    ch = by_id.get(ch_id) if ch_id is not None else None
                    if ch is None:
                        ch = await self._create_group_channel(st)
                    used_ids.add(ch.id)
                    for n in g:
                        target[in_game[n]] = ch

            await self._apply_moves(guild, st, target)
            await self._cleanup_channels(st, used_ids)

    async def _apply_moves(
        self, guild: discord.Guild, st: GuildState, target: dict[discord.Member, discord.VoiceChannel]
    ) -> None:
        for member, ch in target.items():
            if member.voice is None or member.voice.channel is None or member.voice.channel.id == ch.id:
                continue
            try:
                await member.move_to(ch, reason="PZ yakınlık sohbeti")
            except discord.Forbidden:
                if not st.warned_forbidden:
                    log.error("[%s] Üye taşınamıyor: bota 'Üyeleri Taşı' yetkisi verilmeli.", guild.name)
                    st.warned_forbidden = True
            except discord.HTTPException as e:
                log.warning("%s taşınamadı: %s", member, e)

    # --------------------------------------------------------------- commands

    def _relay_instructions(self, key: str) -> str:
        url = self.cfg.public_url or "<BOT_ADRESI>"
        return (
            "**Relay anahtarı** (kimseyle paylaşma, bir daha gösterilmeyecek):\n"
            f"```{key}```\n"
            "Oyunu açan bilgisayarda relay'i çalıştır:\n"
            f"```python3 pzproxchat_relay.py --url {url} --key {key}```\n"
            "Relay ilk çalıştırmada bu bilgileri kaydeder; sonraki seferlerde sadece "
            "`python3 pzproxchat_relay.py` yeterli."
        )

    def _register_commands(self) -> None:
        tree = self.tree
        guild_only = app_commands.guild_only()

        @tree.command(name="kurulum", description="Bu sunucuda yakınlık sohbetini kur ve relay anahtarı al (yönetici)")
        @app_commands.default_permissions(manage_guild=True)
        @guild_only
        async def kurulum(interaction: discord.Interaction):
            guild = interaction.guild
            assert guild is not None
            await interaction.response.defer(ephemeral=True, thinking=True)
            try:
                await self._ensure_channels(guild, self.state(guild.id))
            except discord.Forbidden:
                await interaction.followup.send(
                    "Kanalları oluşturamadım. Bota **Kanalları Yönet**, **Rolleri Yönet** ve "
                    "**Üyeleri Taşı** yetkilerini ver, sonra tekrar dene.",
                    ephemeral=True,
                )
                return
            self.store.mark_setup(guild.id)
            parts = [f"✅ **{self.cfg.category_name}** kategorisi ve kanallar hazır."]
            if guild.id in self.local_files:
                parts.append("Bu sunucu yerel konum dosyasını kullanıyor, relay gerekmez.")
            elif not self.cfg.api_enabled:
                parts.append(
                    "⚠️ Bu bot şu an sadece sahibinin bilgisayarında açılan oyunla çalışıyor; "
                    "relay kabul etmiyor. Bu sunucuda konum gelmeyeceği için kimse taşınmaz."
                )
            elif self.store.has_key(guild.id):
                parts.append("Bu sunucunun zaten bir relay anahtarı var. Kaybettiysen `/anahtar_yenile` kullan.")
            else:
                parts.append(self._relay_instructions(self.store.new_key(guild.id)))
            parts.append("Oyuncular `/bagla oyun_adi` yazıp **" + self.cfg.lobby_channel_name + "** kanalına girer.")
            await interaction.followup.send("\n\n".join(parts), ephemeral=True)

        @tree.command(name="anahtar_yenile", description="Relay anahtarını yenile; eskisi çalışmaz olur (yönetici)")
        @app_commands.default_permissions(manage_guild=True)
        @guild_only
        async def anahtar_yenile(interaction: discord.Interaction):
            assert interaction.guild is not None
            key = self.store.new_key(interaction.guild.id)
            await interaction.response.send_message(
                "Eski anahtar artık geçersiz.\n\n" + self._relay_instructions(key), ephemeral=True
            )

        @tree.command(name="ayar", description="Yakınlık mesafelerini değiştir (yönetici)")
        @app_commands.default_permissions(manage_guild=True)
        @app_commands.describe(
            katilma="Aynı kanala girmek için mesafe (kare)",
            ayrilma="Kanaldan ayrılmak için mesafe (kare, katılmadan büyük olmalı)",
            kat_cezasi="Her kat farkı kaç kare sayılsın",
        )
        @guild_only
        async def ayar(
            interaction: discord.Interaction,
            katilma: app_commands.Range[float, 1, 300] | None = None,
            ayrilma: app_commands.Range[float, 1, 400] | None = None,
            kat_cezasi: app_commands.Range[float, 0, 100] | None = None,
        ):
            assert interaction.guild is not None
            gid = interaction.guild.id
            self.store.update_settings(gid, join_distance=katilma, leave_distance=ayrilma, floor_penalty=kat_cezasi)
            join, leave, floor = self._distances(gid)
            await interaction.response.send_message(
                f"Mesafe: katılma **{join:g}**, ayrılma **{leave:g}** kare, kat cezası **{floor:g}**.",
                ephemeral=True,
            )

        @tree.command(name="bagla", description="Discord hesabını oyundaki kullanıcı adına bağla")
        @app_commands.describe(oyun_adi="Project Zomboid'deki kullanıcı adın (sunucuya girerken yazdığın)")
        @guild_only
        async def bagla(interaction: discord.Interaction, oyun_adi: str):
            assert interaction.guild is not None
            gid = interaction.guild.id
            owner = self.store.link(gid, interaction.user.id, oyun_adi)
            if owner is not None:
                await interaction.response.send_message(
                    f"`{oyun_adi}` zaten <@{owner}> hesabına bağlı. Bir yöneticiden `/yonetici_bagla` iste.",
                    ephemeral=True,
                )
                return
            online = " Şu an oyunda görünüyorsun ✅" if oyun_adi.lower() in self.state(gid).online_names else ""
            await interaction.response.send_message(
                f"Bağlandı: **{oyun_adi}**.{online}\nOynarken **{self.cfg.lobby_channel_name}** ses kanalına gir, bot seni taşır.",
                ephemeral=True,
            )

        @tree.command(name="coz", description="Oyun adı bağlantını kaldır")
        @guild_only
        async def coz(interaction: discord.Interaction):
            assert interaction.guild is not None
            ok = self.store.unlink(interaction.guild.id, interaction.user.id)
            await interaction.response.send_message(
                "Bağlantı kaldırıldı." if ok else "Zaten bağlı bir oyun adın yok.", ephemeral=True
            )

        @tree.command(name="durum", description="Yakınlık sohbeti durumunu göster")
        @guild_only
        async def durum(interaction: discord.Interaction):
            assert interaction.guild is not None
            gid = interaction.guild.id
            if not self.store.is_setup(gid):
                await interaction.response.send_message(
                    "Bu sunucuda kurulum yapılmamış. Bir yönetici `/kurulum` yazmalı.", ephemeral=True
                )
                return
            st = self.state(gid)
            gname = self.store.game_name(gid, interaction.user.id)
            join, leave, floor = self._distances(gid)
            if gid in self.local_files:
                kaynak = "yerel dosya"
            else:
                seen = self.cache.last_seen(gid)
                kaynak = f"relay, son veri {int(time.time() - seen)} sn önce" if seen else "relay, henüz veri gelmedi"
            lines = [
                f"Oyun: {'🟢 açık' if st.game_online else '🔴 kapalı'} ({kaynak})",
                f"Oyundaki oyuncular: {', '.join(sorted(st.online_names)) or '-'}",
                f"Senin bağlantın: {gname or 'yok (/bagla ile bağla)'}",
                f"Mesafe: katılma {join:g}, ayrılma {leave:g} kare, kat cezası {floor:g}",
            ]
            await interaction.response.send_message("\n".join(lines), ephemeral=True)

        @tree.command(name="yonetici_bagla", description="Bir üyeyi oyun adına bağla (yönetici)")
        @app_commands.default_permissions(manage_guild=True)
        @app_commands.describe(uye="Discord üyesi", oyun_adi="Oyundaki kullanıcı adı")
        @guild_only
        async def yonetici_bagla(interaction: discord.Interaction, uye: discord.Member, oyun_adi: str):
            assert interaction.guild is not None
            self.store.force_link(interaction.guild.id, uye.id, oyun_adi)
            await interaction.response.send_message(f"{uye.mention} → **{oyun_adi}** bağlandı.", ephemeral=True)
