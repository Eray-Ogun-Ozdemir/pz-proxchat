"""Discord botu: oyuncuları oyundaki yakınlığa göre ses kanallarına taşır."""

from __future__ import annotations

import asyncio
import logging

import discord
from discord import app_commands
from discord.ext import tasks

from .config import Config
from .grouping import cluster_players, assign_channels
from .links import LinkStore
from .positions import PartialRead, read_positions

log = logging.getLogger("proxchat")


class ProxChatBot(discord.Client):
    def __init__(self, cfg: Config):
        # Varsayılan intent'ler (guilds + voice_states) yeterli; ayrıcalıklı intent gerekmez.
        super().__init__(intents=discord.Intents.default())
        self.cfg = cfg
        self.tree = app_commands.CommandTree(self)
        self.links = LinkStore(cfg.links_file)
        self.lock = asyncio.Lock()

        self.category: discord.CategoryChannel | None = None
        self.lobby: discord.VoiceChannel | None = None
        self.lonely: discord.VoiceChannel | None = None
        self.group_channels: list[discord.VoiceChannel] = []

        self.online_names: set[str] = set()
        self.game_online = False
        self._warned_forbidden = False

        self.loop_task = tasks.loop(seconds=cfg.update_interval_seconds)(self._safe_tick)

    # ------------------------------------------------------------------ setup

    async def setup_hook(self) -> None:
        self._register_commands()
        guild = discord.Object(id=self.cfg.guild_id)
        self.tree.copy_global_to(guild=guild)
        await self.tree.sync(guild=guild)

    async def on_ready(self) -> None:
        log.info("Giriş yapıldı: %s", self.user)
        guild = self.get_guild(self.cfg.guild_id)
        if guild is None:
            log.error("Bot guild_id=%s sunucusunda değil. Botu sunucuya davet et.", self.cfg.guild_id)
            return
        await self._ensure_channels(guild)
        if not self.loop_task.is_running():
            self.loop_task.start()
        log.info(
            "Hazır: '%s' sunucusunda '%s' kategorisi. Konum dosyası: %s",
            guild.name, self.cfg.category_name, self.cfg.positions_file,
        )

    async def _safe_tick(self) -> None:
        try:
            await self._tick()
        except Exception:
            log.exception("Döngüde hata (bir sonraki turda tekrar denenecek)")

    # --------------------------------------------------------------- channels

    async def _ensure_channels(self, guild: discord.Guild) -> None:
        cfg = self.cfg
        cat = discord.utils.get(guild.categories, name=cfg.category_name)
        if cat is None:
            log.info("Kategori oluşturuluyor: %s", cfg.category_name)
            cat = await guild.create_category(cfg.category_name, reason="PZ yakınlık sohbeti")
        self.category = cat

        lobby = discord.utils.get(cat.voice_channels, name=cfg.lobby_channel_name)
        if lobby is None:
            lobby = await cat.create_voice_channel(cfg.lobby_channel_name, position=0)
        self.lobby = lobby

        lonely = discord.utils.get(cat.voice_channels, name=cfg.lonely_channel_name)
        if lonely is None:
            # Yalnız kanalında kimse konuşamaz (mikrofon kanal izniyle kapalı).
            overwrites = {guild.default_role: discord.PermissionOverwrite(speak=False)}
            lonely = await cat.create_voice_channel(cfg.lonely_channel_name, overwrites=overwrites, position=1)
        self.lonely = lonely

        self.group_channels = sorted(
            (vc for vc in cat.voice_channels if vc.name.startswith(cfg.group_channel_prefix)),
            key=lambda vc: vc.name,
        )

    async def _create_group_channel(self) -> discord.VoiceChannel:
        assert self.category is not None
        used = {vc.name for vc in self.group_channels}
        n = 1
        while f"{self.cfg.group_channel_prefix} {n}" in used:
            n += 1
        ch = await self.category.create_voice_channel(f"{self.cfg.group_channel_prefix} {n}")
        self.group_channels.append(ch)
        return ch

    async def _cleanup_channels(self, used_ids: set[int]) -> None:
        spare = self.cfg.spare_channels
        idle = [vc for vc in self.group_channels if vc.id not in used_ids and not vc.members]
        for vc in idle[spare:]:
            try:
                await vc.delete(reason="PZ yakınlık: boş grup kanalı")
                self.group_channels.remove(vc)
            except discord.HTTPException as e:
                log.warning("Kanal silinemedi %s: %s", vc.name, e)

    # ------------------------------------------------------------------- tick

    async def _tick(self) -> None:
        guild = self.get_guild(self.cfg.guild_id)
        if guild is None:
            return
        async with self.lock:
            await self._ensure_channels(guild)
            try:
                players = read_positions(self.cfg.positions_file, self.cfg.stale_seconds)
            except PartialRead:
                return
            self.game_online = players is not None
            self.online_names = {p.name for p in players or []}
            assert self.lobby and self.lonely

            managed = [self.lobby, self.lonely, *self.group_channels]
            members = [m for ch in managed for m in ch.members if not m.bot]
            target: dict[discord.Member, discord.VoiceChannel] = {}
            used_ids: set[int] = set()

            if players is None:
                # Oyun kapalı: herkes lobide.
                for m in members:
                    target[m] = self.lobby
            else:
                by_name = {p.name: p for p in players}
                in_game: dict[str, discord.Member] = {}
                for m in members:
                    gname = self.links.game_name(m.id)
                    p = by_name.get(gname) if gname else None
                    if p is None:
                        target[m] = self.lobby  # bağlı değil ya da oyunda değil
                    elif p.dead:
                        target[m] = self.lonely
                    else:
                        in_game[gname] = m

                group_ids = {vc.id for vc in self.group_channels}
                current = {
                    n: m.voice.channel.id
                    for n, m in in_game.items()
                    if m.voice and m.voice.channel and m.voice.channel.id in group_ids
                }
                groups = cluster_players(
                    [by_name[n] for n in in_game],
                    self.cfg.join_distance,
                    self.cfg.leave_distance,
                    self.cfg.floor_penalty,
                    previous_group=current,
                )
                multi = [g for g in groups if len(g) >= 2]
                for g in groups:
                    if len(g) == 1:
                        target[in_game[next(iter(g))]] = self.lonely

                assigned = assign_channels(multi, current, [vc.id for vc in self.group_channels])
                by_id = {vc.id: vc for vc in self.group_channels}
                for g, ch_id in zip(multi, assigned):
                    ch = by_id.get(ch_id) if ch_id is not None else None
                    if ch is None:
                        ch = await self._create_group_channel()
                    used_ids.add(ch.id)
                    for n in g:
                        target[in_game[n]] = ch

            await self._apply_moves(target)
            await self._cleanup_channels(used_ids)

    async def _apply_moves(self, target: dict[discord.Member, discord.VoiceChannel]) -> None:
        for member, ch in target.items():
            if member.voice is None or member.voice.channel is None or member.voice.channel.id == ch.id:
                continue
            try:
                await member.move_to(ch, reason="PZ yakınlık sohbeti")
            except discord.Forbidden:
                if not self._warned_forbidden:
                    log.error("Üye taşınamıyor: bota 'Üyeleri Taşı' ve 'Kanalları Yönet' yetkisi ver.")
                    self._warned_forbidden = True
            except discord.HTTPException as e:
                log.warning("%s taşınamadı: %s", member, e)

    # --------------------------------------------------------------- commands

    def _register_commands(self) -> None:
        tree = self.tree

        @tree.command(name="bagla", description="Discord hesabını oyundaki kullanıcı adına bağla")
        @app_commands.describe(oyun_adi="Project Zomboid'deki kullanıcı adın (sunucuya girerken yazdığın)")
        async def bagla(interaction: discord.Interaction, oyun_adi: str):
            owner = self.links.link(interaction.user.id, oyun_adi)
            if owner is not None:
                await interaction.response.send_message(
                    f"`{oyun_adi}` zaten <@{owner}> hesabına bağlı. Bir yöneticiden `/yonetici_bagla` iste.",
                    ephemeral=True,
                )
                return
            online = " Şu an oyunda görünüyorsun ✅" if oyun_adi.lower() in self.online_names else ""
            await interaction.response.send_message(
                f"Bağlandı: **{oyun_adi}**.{online}\nOynarken **{self.cfg.lobby_channel_name}** ses kanalına gir, bot seni taşır.",
                ephemeral=True,
            )

        @tree.command(name="coz", description="Oyun adı bağlantını kaldır")
        async def coz(interaction: discord.Interaction):
            ok = self.links.unlink(interaction.user.id)
            await interaction.response.send_message(
                "Bağlantı kaldırıldı." if ok else "Zaten bağlı bir oyun adın yok.", ephemeral=True
            )

        @tree.command(name="durum", description="Yakınlık sohbeti durumunu göster")
        async def durum(interaction: discord.Interaction):
            gname = self.links.game_name(interaction.user.id)
            lines = [
                f"Oyun: {'🟢 açık' if self.game_online else '🔴 kapalı / konum dosyası güncel değil'}",
                f"Oyundaki oyuncular: {', '.join(sorted(self.online_names)) or '-'}",
                f"Senin bağlantın: {gname or 'yok (/bagla ile bağla)'}",
                f"Mesafe: {self.cfg.join_distance:g} kare (ayrılma {self.cfg.leave_distance:g}), kat cezası {self.cfg.floor_penalty:g}",
            ]
            await interaction.response.send_message("\n".join(lines), ephemeral=True)

        @tree.command(name="yonetici_bagla", description="Bir üyeyi oyun adına bağla (yönetici)")
        @app_commands.default_permissions(manage_guild=True)
        @app_commands.describe(uye="Discord üyesi", oyun_adi="Oyundaki kullanıcı adı")
        async def yonetici_bagla(interaction: discord.Interaction, uye: discord.Member, oyun_adi: str):
            self.links.force_link(uye.id, oyun_adi)
            await interaction.response.send_message(f"{uye.mention} → **{oyun_adi}** bağlandı.", ephemeral=True)
