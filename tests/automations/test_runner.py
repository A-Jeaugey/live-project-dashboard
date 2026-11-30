"""Boucle des automatisations : envois, enregistrement, pannes, et ce que montre l'instantané."""

from __future__ import annotations

import asyncio
import logging
from types import SimpleNamespace

import discord
import pytest

from app.actions import Actions
from app.automations.messages import Outgoing
from app.automations.runner import AutomationRunner
from app.bot.notifications import Card
from app.bot.runner import CarnetBot
from app.bot.service import BotService
from app.core.models import NO_BOT_REASON
from app.store.db import MARK
from app.web.app import BOT_START_FAILED, start_automations
from tests import factories
from tests.automations.conftest import ARTHUR_DISCORD, BASE_URL, paris
from tests.web.conftest import make_settings

MONDAY = paris(2026, 11, 30, 9, 5)  # lundi, J-7 du CdST, avant l'heure des relances
RECAP = "Récap du lundi"
DEADLINE = "Rappel J-7 · Remise du CdST"


async def at(clock, sync, when) -> None:
    """Place l'horloge et relit GitLab : l'instantané est frais à cet instant."""
    clock.now = when
    assert await sync.full_refresh()


# --- stockage -----------------------------------------------------------------------------------


def test_le_stockage_retient_les_envois(store):
    assert store.sent_reminders() == {} and store.recent_reminders() == []
    first, second = paris(2026, 11, 30, 9), paris(2026, 11, 30, 10)
    store.mark_reminders(["recap:2026-W49"], kind="recap", label=RECAP, channel="annonces-projet", at=first)
    grouped = "Relance de relecture · !7, !9"
    store.mark_reminders(["review:7", "review:9"], kind="review", label=grouped, channel="code", at=second)
    store.mark_reminders(["nudges:2026-11-30"], kind=MARK, label="", channel="", at=second)
    assert store.sent_reminders() == {
        "recap:2026-W49": first,
        "review:7": second,
        "review:9": second,
        "nudges:2026-11-30": second,
    }
    # Un message groupé ne compte qu'une fois ; une simple marque n'apparaît pas.
    assert store.recent_reminders() == [
        ("review", "Relance de relecture · !7, !9", "code", second),
        ("recap", RECAP, "annonces-projet", first),
    ]
    assert len(store.recent_reminders(limit=1)) == 1

    # Une clé déjà connue prend la nouvelle date : c'est ce qui espace les relances.
    later = paris(2026, 12, 2, 10)
    store.mark_reminders(["review:7"], kind="review", label="Relance · !7", channel="code", at=later)
    assert store.sent_reminders()["review:7"] == later

    store.prune_reminder_marks(paris(2027, 3, 1))
    assert "nudges:2026-11-30" not in store.sent_reminders()
    assert "recap:2026-W49" in store.sent_reminders()  # seules les marques sont oubliées


# --- envois -------------------------------------------------------------------------------------


async def test_le_lundi_matin_recap_et_rappel_partent_une_seule_fois(runner, sync, sender, store, clock):
    await at(clock, sync, MONDAY)
    assert await runner.tick() == [RECAP, DEADLINE]
    assert [channel for channel, _ in sender.published] == ["announcements", "announcements"]
    recap, deadline = (message for _, message in sender.published)
    assert recap.card is not None and recap.card.header == "Récap de la semaine"
    assert recap.link == ("Ouvrir le point hebdo", f"{BASE_URL}/point")
    assert deadline.card is not None and deadline.card.title == "J-7 · Remise du CdST"
    assert set(store.sent_reminders()) == {"recap:2026-W49", "deadline:cdst:J-7"}

    # Passage suivant, ou redémarrage du serveur : rien ne repart.
    assert await runner.tick() == []
    assert len(sender.published) == 2

    automations = sync.snapshot.automations
    assert (automations.enabled, automations.reason, automations.nudge_time) == (True, None, "10:00")
    assert [(i.kind, i.label, i.channel, i.at) for i in automations.recent] == [
        ("deadline", DEADLINE, "annonces-projet", MONDAY),
        ("recap", RECAP, "annonces-projet", MONDAY),
    ]
    # À venir : le récap de la semaine suivante, plus celui d'aujourd'hui.
    assert automations.upcoming[0].label == "Rappel J-30 · Première soutenance"
    assert ("Récap du lundi", paris(2026, 12, 7, 9)) in [(i.label, i.at) for i in automations.upcoming]


async def test_les_relances_mentionnent_les_comptes_relies(runner, sync, sender, store, clock):
    await at(clock, sync, paris(2026, 12, 2, 10, 0))  # mercredi : ni récap, ni rappel
    assert await runner.tick() == ["Relance de relecture · !7", "Relance de tâche dormante · #3"]
    (code, review), (board, stale) = sender.published
    assert (code, board) == ("code", "board")
    assert review.mentions == (ARTHUR_DISCORD,) and f"<@{ARTHUR_DISCORD}>" in (review.text or "")
    assert stale.mentions == () and "Théo, toujours dessus ?" in (stale.text or "")  # Théo n'est pas relié
    assert set(store.sent_reminders()) == {"review:7", "stale:3", "nudges:2026-12-02"}

    # Le lendemain : trop tôt pour répéter (2 jours pour une relecture, 7 pour une tâche).
    await at(clock, sync, paris(2026, 12, 3, 10, 0))
    assert await runner.tick() == []
    # Le surlendemain : la relecture est relancée, pas la tâche.
    await at(clock, sync, paris(2026, 12, 4, 10, 0))
    assert await runner.tick() == ["Relance de relecture · !7"]


async def test_un_envoi_rate_est_retente_et_n_est_jamais_note(runner, sync, sender, store, clock, caplog):
    await at(clock, sync, paris(2026, 12, 2, 10, 0))
    sender.failing["code"] = "Discord a refusé le message destiné à #code (500)."
    with caplog.at_level(logging.WARNING):
        assert await runner.tick() == ["Relance de tâche dormante · #3"]
        assert await runner.tick() == []
    # La relance de relecture n'est pas notée, ni le passage du jour ; la tâche dormante ne repart pas.
    assert set(store.sent_reminders()) == {"stale:3"}
    assert sync.snapshot.automations.reason == "Discord a refusé le message destiné à #code (500)."
    assert sync.snapshot.automations.enabled
    assert caplog.text.count("Discord a refusé le message") == 1  # journalisé une fois, pas chaque minute

    del sender.failing["code"]
    assert await runner.tick() == ["Relance de relecture · !7"]
    assert set(store.sent_reminders()) == {"stale:3", "review:7", "nudges:2026-12-02"}
    assert sync.snapshot.automations.reason is None


async def test_bot_deconnecte_rien_ne_part_ni_n_est_note(runner, sync, sender, store, clock):
    await at(clock, sync, MONDAY)
    sender.connected = False
    assert await runner.tick() == []
    assert sender.published == [] and store.sent_reminders() == {}
    automations = sync.snapshot.automations
    assert not automations.enabled
    assert automations.reason == "Le bot Discord n'est pas connecté : rien n'est envoyé pour l'instant."
    assert automations.upcoming[0].label == RECAP  # toujours prévu

    # Le bot revient dans la matinée : le récap part (rattrapage le jour même).
    sender.connected = True
    clock.advance(minutes=1)
    assert await runner.tick() == [RECAP, DEADLINE]


async def test_salon_introuvable(runner, sync, sender, store, clock):
    await at(clock, sync, paris(2026, 12, 2, 10, 0))
    sender.channels = {"board", "announcements"}
    assert await runner.tick() == ["Relance de tâche dormante · #3"]
    automations = sync.snapshot.automations
    assert automations.enabled
    assert automations.reason == (
        "Salon introuvable sur le serveur Discord : « code ». Ce qui leur est destiné ne part pas."
    )
    assert "nudges:2026-12-02" not in store.sent_reminders() and "review:7" not in store.sent_reminders()

    sender.channels = set()
    await runner.tick()
    assert not sync.snapshot.automations.enabled
    assert "Aucun des salons du projet" in (sync.snapshot.automations.reason or "")


async def test_rien_ne_part_d_un_instantane_trop_ancien(runner, sync, sender, gitlab, clock):
    await at(clock, sync, paris(2026, 11, 30, 8, 0))
    gitlab.down = True  # GitLab ne répond plus : la dernière lecture date de 8 h
    clock.now = MONDAY
    assert not await sync.full_refresh()
    assert await runner.tick() == [] and sender.published == []
    gitlab.down = False
    assert await sync.full_refresh()
    assert await runner.tick() == [RECAP, DEADLINE]


async def test_la_boucle_survit_a_une_erreur_et_s_arrete_proprement(runner, sync, sender, clock, caplog):
    await at(clock, sync, MONDAY)
    calls = 0

    async def explode(key, message):
        nonlocal calls
        calls += 1
        raise RuntimeError("boum")

    sender.publish = explode
    with caplog.at_level(logging.ERROR):
        await runner.start()
        for _ in range(200):
            await asyncio.sleep(0.01)
            if calls >= 2:
                break
        await runner.stop()
    assert calls >= 2, "la boucle a continué après l'erreur"
    assert "Passage des automatisations en échec" in caplog.text
    assert runner._task is None
    await runner.stop()  # un second arrêt est sans effet


# --- le bot publie ------------------------------------------------------------------------------


class Channel:
    def __init__(self, name: str) -> None:
        self.name = name
        self.sent: list[dict] = []
        self.error: Exception | None = None

    async def send(self, **kwargs):
        if self.error is not None:
            raise self.error
        self.sent.append(kwargs)


@pytest.fixture
def bot(sync, store, monkeypatch):
    config = factories.config()
    service = BotService(
        actions=Actions(sync, config), sync=sync, store=store, config=config, base_url=BASE_URL
    )
    client = CarnetBot(service=service, sync=sync, config=config)
    channels = [Channel("tableau"), Channel("code"), Channel("annonces-projet")]
    client.guild = SimpleNamespace(id=1, name="Serveur", text_channels=channels)
    monkeypatch.setattr(client, "is_ready", lambda: True)
    client.channels = {channel.name: channel for channel in channels}
    return client


async def test_le_bot_publie_dans_le_bon_salon_avec_des_mentions_limitees(bot):
    assert bot.unavailable() is None
    assert all(bot.has_channel(key) for key in ("board", "code", "announcements"))

    text = Outgoing(text="**Relectures** <@1001> et <@1002>", mentions=("1001",))
    assert await bot.publish("code", text) is None
    sent = bot.channels["code"].sent[0]
    assert sent["content"] == "**Relectures** <@1001> et <@1002>"
    assert sent["suppress_embeds"] is True and "embed" not in sent and "view" not in sent
    allowed = sent["allowed_mentions"]
    assert [user.id for user in allowed.users] == [1001]  # 1002 est écrit mais ne sera pas notifié
    assert allowed.everyone is False and allowed.roles is False

    card = Outgoing(card=Card(title="J-7 · CdST", header="Rappel d'échéance"), link=("Voir", "https://x/e"))
    assert await bot.publish("announcements", card) is None
    sent = bot.channels["annonces-projet"].sent[0]
    assert sent["embed"].title == "J-7 · CdST" and "content" not in sent
    button = sent["view"].children[0]
    assert (button.label, button.url, button.style) == ("Voir", "https://x/e", discord.ButtonStyle.link)
    assert sent["allowed_mentions"].users == []


async def test_le_bot_explique_pourquoi_un_message_ne_part_pas(bot, monkeypatch):
    response = SimpleNamespace(status=403, reason="Forbidden")
    bot.channels["tableau"].error = discord.Forbidden(response, "Missing Permissions")
    refused = await bot.publish("board", Outgoing(text="x"))
    assert refused == "Le bot n'a pas le droit d'écrire dans #tableau."
    response = SimpleNamespace(status=500, reason="Internal Server Error")
    bot.channels["code"].error = discord.HTTPException(response, "boom")
    refused = await bot.publish("code", Outgoing(text="x"))
    assert refused == "Discord a refusé le message destiné à #code (500)."

    bot.guild.text_channels = [bot.channels["tableau"]]
    assert not bot.has_channel("code")
    assert await bot.publish("code", Outgoing(text="x")) == "Salon introuvable sur le serveur Discord."

    monkeypatch.setattr(bot, "is_ready", lambda: False)
    assert bot.unavailable() == "Le bot Discord n'est pas connecté : rien n'est envoyé pour l'instant."
    assert await bot.publish("board", Outgoing(text="x")) == bot.unavailable()


async def test_la_boucle_fonctionne_avec_le_vrai_bot(bot, sync, store, clock):
    store.link_discord(ARTHUR_DISCORD, "arthur.jeaugey")
    runner = AutomationRunner(
        sync=sync,
        store=store,
        config=factories.config(),
        base_url=BASE_URL,
        sender=bot,
        links=lambda: {gitlab: discord_id for discord_id, gitlab in bot.service.links().items()},
    )
    await at(clock, sync, paris(2026, 11, 30, 10, 0))
    assert await runner.tick() == [
        RECAP,
        DEADLINE,
        "Relance de relecture · !7",
        "Relance de tâche dormante · #3",
    ]
    assert [len(bot.channels[name].sent) for name in ("annonces-projet", "code", "tableau")] == [2, 1, 1]
    assert [u.id for u in bot.channels["code"].sent[0]["allowed_mentions"].users] == [int(ARTHUR_DISCORD)]


# --- démarrage ------------------------------------------------------------------------------------


async def test_sans_bot_les_automatisations_sont_inactives_mais_annoncent_la_suite(sync, store, clock):
    await at(clock, sync, MONDAY)
    automations = sync.snapshot.automations
    assert (automations.enabled, automations.reason) == (False, NO_BOT_REASON)
    assert automations.upcoming[0].label == RECAP and automations.recent == []

    config = factories.config()
    assert await start_automations(make_settings(), config, sync, store, None) is None
    assert sync.snapshot.automations.reason == NO_BOT_REASON

    # Un jeton est configuré mais le bot n'a pas démarré : la raison change.
    settings = make_settings(discord_bot_token="jeton-factice")
    assert await start_automations(settings, config, sync, store, None) is None
    assert sync.snapshot.automations.reason == BOT_START_FAILED


async def test_avec_un_bot_la_boucle_demarre(bot, sync, store, clock):
    await at(clock, sync, paris(2026, 12, 1, 12, 0))
    runner = await start_automations(
        make_settings(), factories.config(), sync, store, SimpleNamespace(bot=bot)
    )
    assert isinstance(runner, AutomationRunner)
    for _ in range(100):
        await asyncio.sleep(0.01)
        if sync.snapshot.automations.enabled:
            break
    await runner.stop()
    assert sync.snapshot.automations.enabled and sync.snapshot.automations.reason is None


async def test_le_demarrage_complet_lance_la_boucle_puis_l_arrete(gitlab, bot, clock, tmp_path, monkeypatch):
    """Cycle de vie réel de l'application, avec un bot simulé : la boucle démarre et s'arrête avec elle."""
    from app.web import app as web_app

    stopped: list[str] = []

    async def fake_start_bot(settings, config, sync, actions, store):
        async def stop():
            stopped.append("bot")

        return SimpleNamespace(bot=bot, stop=stop)

    monkeypatch.setattr(web_app, "start_bot", fake_start_bot)
    settings = make_settings(data_dir=str(tmp_path), discord_bot_token="jeton-factice")
    app = web_app.create_app(settings, config=factories.config())
    async with app.router.lifespan_context(app):
        sync = app.state.sync
        for _ in range(200):
            await asyncio.sleep(0.01)
            if sync.snapshot.automations.enabled:
                break
        assert sync.snapshot.automations.enabled and sync.snapshot.automations.reason is None
        assert sync.snapshot.automations.upcoming, "le prochain récap est annoncé"
        tasks = {task.get_name() for task in asyncio.all_tasks()}
        assert "automatisations" in tasks
    assert stopped == ["bot"]
    assert "automatisations" not in {task.get_name() for task in asyncio.all_tasks() if not task.done()}
    assert (tmp_path / "carnet.sqlite3").exists()
