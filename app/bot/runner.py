"""Branchement sur Discord (discord.py) : commandes, bouton « Je prends » et annonces de `#tableau`.

Le bot tourne dans le même processus que le serveur web, sur la même boucle asyncio. Une panne du bot
(jeton refusé, Discord injoignable, erreur inattendue) est journalisée et ne touche jamais le serveur web.
Toute la logique est dans `service` et `notifications` ; ce module ne fait que traduire.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
from typing import Any

import discord
from discord import app_commands

from app.automations.messages import Outgoing
from app.bot.accounts import DiscordUser
from app.bot.notifications import Card, IssueEvent, summary_text
from app.bot.service import BotService, Reply
from app.config import ProjectConfig
from app.core.models import BotStatus, Issue
from app.core.reminders import ChannelKey
from app.gitlab.sync import Synchronizer

log = logging.getLogger(__name__)

UNEXPECTED = "Erreur inattendue du bot. Réessaie, ou passe par le tableau de bord."
OTHER_GUILD = "Ce bot ne répond que sur le serveur Discord du projet."


class ProjectTree(app_commands.CommandTree["CarnetBot"]):
    """Arbre de commandes qui refuse toute interaction venue d'ailleurs que du serveur du projet."""

    async def interaction_check(self, interaction: discord.Interaction[CarnetBot]) -> bool:
        if interaction.client.in_project_guild(interaction):
            return True
        with contextlib.suppress(discord.HTTPException):
            await interaction.response.send_message(OTHER_GUILD, ephemeral=True)
        return False


# --- traduction vers Discord ------------------------------------------------------------------------


def to_embed(card: Card) -> discord.Embed:
    embed = discord.Embed(title=card.title, url=card.url, description=card.description, color=card.color)
    if card.header:
        embed.set_author(name=card.header)
    for name, value in card.fields:
        embed.add_field(name=name, value=value, inline=True)
    return embed


class TakeButton(discord.ui.DynamicItem[discord.ui.Button], template=r"prendre:(?P<iid>[0-9]{1,9})"):
    """Bouton « Je prends » persistant : l'issue est dans son identifiant, qui survit aux redémarrages."""

    def __init__(self, iid: int) -> None:
        super().__init__(
            discord.ui.Button(
                label="Je prends", style=discord.ButtonStyle.primary, custom_id=f"prendre:{iid}"
            )
        )
        self.iid = iid

    @classmethod
    async def from_custom_id(
        cls, interaction: discord.Interaction, item: discord.ui.Item[Any], match: re.Match[str], /
    ) -> TakeButton:
        return cls(int(match["iid"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        bot = interaction.client
        assert isinstance(bot, CarnetBot)
        if not bot.in_project_guild(interaction):
            await interaction.response.send_message(OTHER_GUILD, ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            reply = await bot.service.take(str(interaction.user.id), self.iid)
        except Exception:
            log.exception("Bouton « Je prends » en échec sur #%s", self.iid)
            reply = Reply(text=UNEXPECTED)
        await send_reply(interaction, reply, deferred=True)
        await bot.refresh_clicked_message(interaction, self.iid)


def take_view(iid: int | None) -> discord.ui.View | None:
    if iid is None:
        return None
    view = discord.ui.View(timeout=None)
    view.add_item(TakeButton(iid))
    return view


async def send_reply(interaction: discord.Interaction, reply: Reply, *, deferred: bool = False) -> None:
    kwargs: dict[str, Any] = {"ephemeral": reply.ephemeral}
    if reply.text:
        kwargs["content"] = reply.text
    if reply.card:
        kwargs["embed"] = to_embed(reply.card)
    view = take_view(reply.take_iid)
    if view is not None:
        kwargs["view"] = view
    if deferred:
        await interaction.followup.send(**kwargs)
    else:
        await interaction.response.send_message(**kwargs)


# --- le bot ---------------------------------------------------------------------------------------


class CarnetBot(discord.Client):
    def __init__(self, *, service: BotService, sync: Synchronizer, config: ProjectConfig) -> None:
        intents = discord.Intents.none()
        intents.guilds = True
        intents.members = True  # retrouver les comptes par pseudo ; aucun accès au contenu des messages
        super().__init__(intents=intents, allowed_mentions=discord.AllowedMentions.none())
        self.service = service
        self.sync = sync
        self.config = config
        self.tree = ProjectTree(self)
        self.guild: discord.Guild | None = None
        self._commands_synced = False
        self._baseline: list[Issue] | None = None
        self._notifier: asyncio.Task[None] | None = None
        register_commands(self)

    async def setup_hook(self) -> None:
        self.add_dynamic_items(TakeButton)

    # --- état ---------------------------------------------------------------------------------------

    async def publish_status(self, connected: bool) -> None:
        status = BotStatus(
            enabled=True,
            connected=connected,
            guild=self.guild.name if self.guild else None,
            linked=self.service.linked_accounts(),
        )
        await self.sync.set_bot_status(status)

    def in_project_guild(self, interaction: discord.Interaction[Any]) -> bool:
        """L'interaction vient-elle du serveur du projet ? Faux tant que ce serveur n'est pas identifié."""
        return self.guild is not None and interaction.guild_id == self.guild.id

    def _pick_guild(self) -> discord.Guild | None:
        wanted = self.config.discord.guild_id
        if wanted is not None:
            guild = self.get_guild(wanted)
            if guild is None:
                log.error("Le bot n'est pas sur le serveur Discord %s ([discord] serveur_id)", wanted)
            return guild
        if len(self.guilds) == 1:
            return self.guilds[0]
        log.error(
            "Le bot est sur %s serveurs Discord : renseigner [discord] serveur_id dans config/projet.toml",
            len(self.guilds),
        )
        return None

    def _text_channel(self, name: str) -> discord.TextChannel | None:
        if self.guild is None:
            return None
        wanted = name.casefold()
        return next((c for c in self.guild.text_channels if c.name.casefold() == wanted), None)

    def board_channel(self) -> discord.TextChannel | None:
        return self._text_channel(self.config.discord.board_channel)

    # --- envois des automatisations -----------------------------------------------------------------

    def channel_for(self, key: ChannelKey) -> discord.TextChannel | None:
        """Salon du projet : tâches (`board`), code (`code`) ou annonces (`announcements`)."""
        if key == "board":
            return self.board_channel()
        discord_config = self.config.discord
        name = discord_config.code_channel if key == "code" else discord_config.announcements_channel
        return self._text_channel(name)

    def unavailable(self) -> str | None:
        """Raison pour laquelle rien ne peut être publié maintenant, ou None."""
        if self.is_closed() or not self.is_ready() or self.guild is None:
            return "Le bot Discord n'est pas connecté : rien n'est envoyé pour l'instant."
        return None

    def has_channel(self, key: ChannelKey) -> bool:
        return self.channel_for(key) is not None

    async def publish(self, key: ChannelKey, message: Outgoing) -> str | None:
        """Publie un message des automatisations. Rend None s'il est parti, sinon la raison de l'échec.

        Seuls les comptes listés dans `message.mentions` sont notifiés : ni @everyone, ni rôle.
        """
        reason = self.unavailable()
        if reason is not None:
            return reason
        channel = self.channel_for(key)
        if channel is None:
            return "Salon introuvable sur le serveur Discord."
        kwargs: dict[str, Any] = {
            "allowed_mentions": discord.AllowedMentions(
                everyone=False,
                roles=False,
                replied_user=False,
                users=[discord.Object(id=int(user_id)) for user_id in message.mentions],
            )
        }
        if message.text:
            kwargs["content"] = message.text
            # Sans carte, les liens du texte ne doivent pas déplier d'aperçu sous le message.
            kwargs["suppress_embeds"] = message.card is None
        if message.card is not None:
            kwargs["embed"] = to_embed(message.card)
        if message.link is not None:
            label, url = message.link
            view = discord.ui.View(timeout=None)
            view.add_item(discord.ui.Button(style=discord.ButtonStyle.link, label=label, url=url))
            kwargs["view"] = view
        try:
            await channel.send(**kwargs)
        except discord.Forbidden:
            return f"Le bot n'a pas le droit d'écrire dans #{channel.name}."
        except discord.HTTPException as exc:
            return f"Discord a refusé le message destiné à #{channel.name} ({exc.status})."
        return None

    # --- événements Discord ---------------------------------------------------------------------------

    async def on_ready(self) -> None:
        self.guild = self._pick_guild()
        if self.guild is None:
            await self.publish_status(False)
            return
        if not self._commands_synced:
            self.tree.copy_global_to(guild=self.guild)
            try:
                await self.tree.sync(guild=self.guild)
                self._commands_synced = True
            except discord.HTTPException as exc:
                log.error(
                    "Commandes Discord non enregistrées (%s) : "
                    "inviter le bot avec la portée applications.commands",
                    exc.status,
                )
        self.relink()
        if self.board_channel() is None:
            log.warning(
                "Salon « %s » introuvable : pas d'annonces de tâches", self.config.discord.board_channel
            )
        log.info(
            "Bot Discord connecté au serveur « %s » ; comptes non reliés : %s",
            self.guild.name,
            ", ".join(self.service.unlinked_members()) or "aucun",
        )
        await self.publish_status(True)
        if self._notifier is None:
            self._notifier = asyncio.create_task(self._notify_loop(), name="annonces-discord")

    async def on_resumed(self) -> None:
        await self.publish_status(True)

    async def on_disconnect(self) -> None:
        with contextlib.suppress(Exception):
            await self.publish_status(False)

    async def on_member_join(self, member: discord.Member) -> None:
        if self.guild is not None and member.guild.id == self.guild.id:
            self.relink()
            await self.publish_status(True)

    def relink(self) -> None:
        if self.guild is None:
            return
        users = [DiscordUser(id=str(m.id), name=m.name, bot=m.bot) for m in self.guild.members]
        self.service.resolve(users)

    async def close(self) -> None:
        if self._notifier is not None:
            self._notifier.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._notifier
            self._notifier = None
        await super().close()

    # --- annonces dans #tableau ----------------------------------------------------------------------

    async def _notify_loop(self) -> None:
        queue = self.sync.bus.subscribe()
        try:
            await self._notify_once()  # premier passage : référence, sans annonce
            while True:
                await queue.get()
                while not queue.empty():  # plusieurs versions d'affilée : un seul passage
                    queue.get_nowait()
                try:
                    await self._notify_once()
                except Exception:
                    log.exception("Annonces Discord en échec ; elles reprendront au prochain changement")
        finally:
            self.sync.bus.unsubscribe(queue)

    async def _notify_once(self) -> None:
        snapshot = self.sync.snapshot
        if snapshot.sync.last_success_at is None:
            return  # GitLab pas encore lu : rien à comparer
        current = list(snapshot.issues)
        previous, self._baseline = self._baseline, current
        plan = self.service.plan(previous, current)
        channel = self.board_channel()
        if channel is None:
            return
        by_iid = {issue.iid: issue for issue in current}
        for event in plan.posts:
            issue = by_iid.get(event.iid)
            if issue is not None:
                await self._post(channel, issue, event, full=event.kind == "opened")
        for iid, edit_event in plan.edits:
            issue = by_iid.get(iid)
            if issue is not None:
                await self._edit(channel, issue, edit_event)
        if plan.summarized:
            await channel.send(summary_text(plan.summarized, self.service.base_url))

    async def _post(
        self, channel: discord.TextChannel, issue: Issue, event: IssueEvent, *, full: bool
    ) -> None:
        spec = self.service.message(issue, event, full=full)
        kwargs: dict[str, Any] = {"embed": to_embed(spec.card)}
        view = take_view(spec.take_iid)
        if view is not None:
            kwargs["view"] = view
        try:
            message = await channel.send(**kwargs)
        except discord.HTTPException as exc:
            log.warning("Annonce de #%s impossible dans Discord (%s)", issue.iid, exc.status)
            return
        self.service.store.set_discord_message(issue.iid, str(channel.id), str(message.id), full=full)

    async def _edit(self, channel: discord.TextChannel, issue: Issue, event: IssueEvent | None) -> None:
        record = self.service.store.discord_message(issue.iid)
        if record is None:
            if event is not None:
                await self._post(channel, issue, event, full=False)
            return
        channel_id, message_id, full = record
        spec = self.service.message(issue, event, full=full)
        message = self.get_partial_messageable(int(channel_id)).get_partial_message(int(message_id))
        try:
            await message.edit(embed=to_embed(spec.card), view=take_view(spec.take_iid))
        except discord.NotFound:
            # Message supprimé à la main : on l'oublie, et l'événement part dans un nouveau message.
            self.service.store.forget_discord_message(issue.iid)
            if event is not None:
                await self._post(channel, issue, event, full=False)
        except discord.HTTPException as exc:
            log.warning("Mise à jour du message de #%s impossible (%s)", issue.iid, exc.status)

    async def refresh_clicked_message(self, interaction: discord.Interaction, iid: int) -> None:
        """Après un clic sur « Je prends » sous un message non suivi (réponse à /issue), le met à jour."""
        message = interaction.message
        record = self.service.store.discord_message(iid)
        if message is None or (record is not None and record[1] == str(message.id)):
            return  # le message suivi est mis à jour par les annonces
        issue = next((i for i in self.sync.snapshot.issues if i.iid == iid), None)
        if issue is None:
            return
        full = bool(message.embeds and message.embeds[0].fields)
        spec = self.service.message(issue, None, full=full)
        with contextlib.suppress(discord.HTTPException):
            await message.edit(embed=to_embed(spec.card), view=take_view(spec.take_iid))


# --- commandes ------------------------------------------------------------------------------------


def register_commands(bot: CarnetBot) -> None:
    """Commandes, copiées sur le serveur du projet au démarrage (aucune commande globale)."""
    service, config, tree = bot.service, bot.config, bot.tree
    domains = [app_commands.Choice(name=d.name, value=d.name) for d in config.domains][:25]
    people = [app_commands.Choice(name=m.first_name, value=m.gitlab) for m in config.members][:25]

    async def guarded(interaction: discord.Interaction, work: Any, *, deferred: bool) -> None:
        try:
            reply = await work
        except Exception:
            log.exception("Commande /%s en échec", interaction.command.name if interaction.command else "?")
            reply = Reply(text=UNEXPECTED)
        await send_reply(interaction, reply, deferred=deferred)

    async def immediate(reply: Reply) -> Reply:
        return reply

    # /idee
    @app_commands.describe(
        texte="L'idée, en une phrase. Un #domaine à la fin pose le domaine.",
        domaine="Domaine de l'idée (facultatif)",
    )
    async def idee(
        interaction: discord.Interaction,
        texte: app_commands.Range[str, 1, 300],
        domaine: str | None = None,
    ) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        await guarded(interaction, service.idea(str(interaction.user.id), texte, domaine), deferred=True)

    # /prends
    @app_commands.describe(numero="Numéro de l'issue")
    async def prends(
        interaction: discord.Interaction,
        numero: app_commands.Range[int, 1, 999_999_999],
    ) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        await guarded(interaction, service.take(str(interaction.user.id), numero), deferred=True)

    # /taches
    @app_commands.describe(domaine="Seulement ce domaine", personne="Seulement les tâches de cette personne")
    async def taches(
        interaction: discord.Interaction, domaine: str | None = None, personne: str | None = None
    ) -> None:
        await guarded(interaction, immediate(service.tasks(domaine, personne)), deferred=False)

    # /moi
    async def moi(interaction: discord.Interaction) -> None:
        await guarded(interaction, immediate(service.me(str(interaction.user.id))), deferred=False)

    # /issue
    @app_commands.describe(numero="Numéro de l'issue")
    async def issue(
        interaction: discord.Interaction, numero: app_commands.Range[int, 1, 999_999_999]
    ) -> None:
        await guarded(interaction, immediate(service.issue(numero)), deferred=False)

    # /lier
    @app_commands.describe(compte_gitlab="Ton compte GitLab dans le projet")
    async def lier(interaction: discord.Interaction, compte_gitlab: str) -> None:
        reply = service.link(str(interaction.user.id), compte_gitlab)
        await guarded(interaction, immediate(reply), deferred=False)
        with contextlib.suppress(Exception):
            await bot.publish_status(True)

    # Listes de choix : appliquées seulement si la configuration en fournit.
    if domains:
        idee = app_commands.choices(domaine=domains)(idee)
        taches = app_commands.choices(domaine=domains)(taches)
    if people:
        taches = app_commands.choices(personne=people)(taches)
        lier = app_commands.choices(compte_gitlab=people)(lier)

    for name, description, callback in [
        ("idee", "Noter une idée dans GitLab (label Idée)", idee),
        ("prends", "Te mettre sur une tâche : En cours, à plusieurs si elle est déjà prise", prends),
        ("taches", "Les tâches en cours et à faire", taches),
        ("moi", "Tes tâches", moi),
        ("issue", "Afficher une tâche", issue),
        ("lier", "Relier ton compte Discord à ton compte GitLab", lier),
    ]:
        command = app_commands.Command(name=name, description=description, callback=callback)
        tree.add_command(app_commands.guild_only(command))


# --- démarrage et arrêt ---------------------------------------------------------------------------


class BotRunner:
    """Démarre le bot en tâche de fond et l'arrête proprement. Ne lève jamais vers l'application."""

    def __init__(self, token: str, *, service: BotService, sync: Synchronizer, config: ProjectConfig) -> None:
        self._token = token
        self.sync = sync
        self.bot = CarnetBot(service=service, sync=sync, config=config)
        self._task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        await self.bot.publish_status(False)
        self._task = asyncio.create_task(self._run(), name="bot-discord")

    async def _run(self) -> None:
        try:
            await self.bot.start(self._token)
        except asyncio.CancelledError:
            raise
        except discord.LoginFailure:
            log.error("Jeton Discord refusé : vérifier DISCORD_BOT_TOKEN. Le bot reste arrêté.")
        except discord.PrivilegedIntentsRequired:
            log.error(
                "Discord refuse l'intent « Server Members » : l'activer dans le portail développeur "
                "(Bot → Privileged Gateway Intents). Le bot reste arrêté."
            )
        except Exception:
            log.exception("Bot Discord arrêté sur une erreur ; le tableau de bord continue sans lui")
        finally:
            with contextlib.suppress(Exception):
                await self.bot.publish_status(False)

    async def stop(self) -> None:
        with contextlib.suppress(Exception):
            await asyncio.wait_for(self.bot.close(), timeout=10)
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._task
