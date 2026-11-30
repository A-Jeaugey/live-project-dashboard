"""Branchement discord.py, sans connexion à Discord : commandes, bouton, annonces, démarrage et arrêt."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import discord
import pytest

from app.bot.notifications import Card
from app.bot.runner import BotRunner, CarnetBot, TakeButton, take_view, to_embed
from app.web.app import start_bot
from tests import factories
from tests.web.conftest import make_settings


class FakeMessage:
    def __init__(self, message_id: int) -> None:
        self.id = message_id
        self.edits: list[dict] = []
        self.missing = False

    async def edit(self, **kwargs):
        if self.missing:
            raise discord.NotFound(SimpleNamespace(status=404, reason="Not Found"), "Unknown Message")
        self.edits.append(kwargs)


class FakeChannel:
    id = 555

    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.messages: dict[int, FakeMessage] = {}

    async def send(self, content=None, **kwargs):
        message = FakeMessage(9000 + len(self.sent))
        self.sent.append({"content": content, **kwargs})
        self.messages[message.id] = message
        return message

    def get_partial_message(self, message_id: int) -> FakeMessage:
        return self.messages[message_id]


@pytest.fixture
def bot(service, monkeypatch):
    client = CarnetBot(service=service, sync=service.sync, config=service.config)
    channel = FakeChannel()
    monkeypatch.setattr(client, "board_channel", lambda: channel)
    monkeypatch.setattr(client, "get_partial_messageable", lambda channel_id: channel)
    client.fake_channel = channel
    return client


def test_commandes_du_serveur(bot):
    commands = {c.name: c for c in bot.tree.get_commands()}
    assert set(commands) == {"idee", "prends", "taches", "moi", "issue", "lier"}
    assert all(c.guild_only for c in commands.values())
    idee = {p.name: p for p in commands["idee"].parameters}
    assert [choice.value for choice in idee["domaine"].choices] == ["gameplay", "son"]
    assert idee["texte"].required and not idee["domaine"].required
    lier = commands["lier"].parameters[0]
    assert (lier.choices[0].name, lier.choices[0].value) == ("Arthur", "arthur.jeaugey")
    assert {p.name for p in commands["prends"].parameters} == {"numero", "forcer"}


def test_bouton_persistant():
    view = take_view(12)
    assert view is not None and view.timeout is None and view.is_persistent()
    button = view.children[0]
    assert isinstance(button, TakeButton)
    assert button.custom_id == "prendre:12"
    assert TakeButton.__discord_ui_compiled_template__.fullmatch("prendre:12")
    assert take_view(None) is None


def test_embed():
    embed = to_embed(
        Card(title="#1 · T", url="https://x/tableau?t=1", header="Nouvelle tâche", fields=(("a", "b"),))
    )
    assert (embed.title, embed.url, embed.author.name) == (
        "#1 · T",
        "https://x/tableau?t=1",
        "Nouvelle tâche",
    )
    assert [(f.name, f.value) for f in embed.fields] == [("a", "b")]


def test_mentions_desactivees(bot):
    mentions = bot.allowed_mentions
    assert mentions is not None
    assert not (mentions.everyone or mentions.users or mentions.roles)
    assert bot.intents.members and bot.intents.guilds and not bot.intents.message_content


async def test_annonces_puis_mise_a_jour_du_meme_message(bot, gitlab, sync, store):
    channel = bot.fake_channel
    await bot._notify_once()  # premier passage : référence, aucune annonce
    assert channel.sent == []

    gitlab.issues[20] = factories.issue(20, labels=["À faire"], title="Nouvelle salle", updated_days_ago=0)
    await sync.full_refresh()
    await bot._notify_once()
    assert len(channel.sent) == 1
    sent = channel.sent[0]
    assert sent["embed"].author.name == "Nouvelle tâche"
    assert sent["view"].children[0].custom_id == "prendre:20"
    channel_id, message_id, full = store.discord_message(20)
    assert (channel_id, full) == ("555", True)

    # Théo prend la tâche : le même message est modifié, le bouton disparaît.
    gitlab.issues[20] = factories.issue(
        20, labels=["En cours"], assignees=["theo.wu"], title="Nouvelle salle"
    )
    await sync.full_refresh()
    await bot._notify_once()
    assert len(channel.sent) == 1
    edit = channel.messages[int(message_id)].edits[-1]
    assert edit["embed"].author.name == "Prise par Théo"
    assert edit["view"] is None

    # Une tâche sans message connu est fermée : message court.
    gitlab.issues[14] = factories.issue(14, labels=["En cours"], state="closed", title="Patrouille du prof")
    await sync.full_refresh()
    await bot._notify_once()
    assert len(channel.sent) == 2
    assert channel.sent[1]["embed"].author.name == "Terminée"
    assert channel.sent[1]["embed"].fields == []
    assert store.discord_message(14)[2] is False


async def test_message_supprime_a_la_main(bot, gitlab, sync, store):
    channel = bot.fake_channel
    await bot._notify_once()
    gitlab.issues[20] = factories.issue(20, labels=["À faire"], updated_days_ago=0)
    await sync.full_refresh()
    await bot._notify_once()
    channel.messages[9000].missing = True
    gitlab.issues[20] = factories.issue(20, state="closed", labels=["À faire"])
    await sync.full_refresh()
    await bot._notify_once()
    assert len(channel.sent) == 2  # l'événement part dans un nouveau message
    assert store.discord_message(20)[1] == "9001"


async def test_runner_ne_fait_jamais_tomber_l_application(service, monkeypatch):
    async def refused(self, token, *, reconnect=True):
        raise discord.LoginFailure("jeton refusé")

    monkeypatch.setattr(CarnetBot, "start", refused)
    runner = BotRunner("faux-jeton", service=service, sync=service.sync, config=service.config)
    await runner.start()
    assert service.sync.capabilities.bot.enabled is True
    assert runner._task is not None
    await asyncio.wait_for(runner._task, timeout=2)
    assert service.sync.capabilities.bot.connected is False
    await runner.stop()


async def test_bot_desactive_sans_jeton(service):
    settings = make_settings(discord_bot_token="")
    assert await start_bot(settings, service.config, service.sync, service.actions, service.store) is None
    assert service.sync.capabilities.bot.enabled is False


async def test_bot_demarre_avec_jeton(service, monkeypatch):
    started = asyncio.Event()

    async def fake_start(self, token, *, reconnect=True):
        assert token == "faux-jeton"
        started.set()
        await asyncio.sleep(3600)

    monkeypatch.setattr(CarnetBot, "start", fake_start)
    settings = make_settings(discord_bot_token="faux-jeton")
    runner = await start_bot(settings, service.config, service.sync, service.actions, service.store)
    assert runner is not None
    await asyncio.wait_for(started.wait(), timeout=2)
    assert service.sync.capabilities.bot.enabled is True
    await runner.stop()
    assert service.sync.capabilities.bot.connected is False
