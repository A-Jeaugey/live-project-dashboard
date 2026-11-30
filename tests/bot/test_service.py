"""Commandes du bot, sans Discord : comptes, actions via `app.actions`, lectures dans l'instantané."""

from __future__ import annotations

from app.bot.accounts import DiscordUser
from app.bot.service import NOT_LINKED, NOT_SYNCED
from tests.bot.conftest import ARTHUR_DISCORD, THEO_DISCORD


def link_arthur(service):
    service.resolve([DiscordUser(ARTHUR_DISCORD, "Arthur.Jeaugey")])


async def test_sans_compte_relie(service, gitlab):
    assert (await service.idea(ARTHUR_DISCORD, "Une idée")).text == NOT_LINKED
    assert (await service.take(ARTHUR_DISCORD, 12)).text == NOT_LINKED
    assert service.me(ARTHUR_DISCORD).text == NOT_LINKED
    assert gitlab.writes == []


async def test_resolution_au_demarrage(service, store):
    # factories.config() ne donne pas de pseudo Discord : personne n'est relié par pseudo.
    assert service.resolve([DiscordUser("9", "arthur.jeaugey")]) == []
    service.config.members[0].discord = "Arthur.Jeaugey"
    assert service.resolve([DiscordUser(ARTHUR_DISCORD, "arthur.jeaugey")]) == ["arthur.jeaugey"]
    assert store.discord_links() == {ARTHUR_DISCORD: ("arthur.jeaugey", "pseudo")}
    assert service.unlinked_members() == ["Théo", "Louis"]


async def test_lier_puis_noter_une_idee(service, gitlab, store):
    reply = service.link(ARTHUR_DISCORD, "arthur.jeaugey")
    # La confirmation est visible de tout le salon : un lien pris à tort doit se remarquer.
    assert not reply.ephemeral
    assert "a relié son compte Discord à **arthur.jeaugey** (Arthur)" in (reply.text or "")
    assert store.discord_links()[ARTHUR_DISCORD] == ("arthur.jeaugey", "lier")

    reply = await service.idea(ARTHUR_DISCORD, "Écho dans le couloir", "son")
    assert reply.ephemeral
    assert reply.text == "Idée notée : [#17 · Écho dans le couloir](https://carnet.test/tableau?t=17) (son)."
    method, path, body = gitlab.writes[0]
    assert (method, path) == ("POST", "/issues")
    assert body["description"] == "Proposée par @arthur.jeaugey depuis Discord."
    assert body["labels"] == "Idée,son"


async def test_lier_refuse(service):
    service.link(ARTHUR_DISCORD, "arthur.jeaugey")
    reply = service.link(THEO_DISCORD, "arthur.jeaugey")
    assert "déjà relié à un autre compte Discord" in (reply.text or "")
    assert "pas un compte GitLab du projet" in (service.link(THEO_DISCORD, "intrus").text or "")


async def test_prendre(service, gitlab):
    service.link(ARTHUR_DISCORD, "arthur.jeaugey")
    reply = await service.take(ARTHUR_DISCORD, 12)
    assert (
        reply.text
        == "C'est à toi : [#12 · Bruit de pas](https://carnet.test/tableau?t=12) passe **En cours**."
    )
    assert gitlab.writes[0][2]["assignee_ids"] == [1]


async def test_prendre_une_tache_deja_prise_propose_de_forcer(service, gitlab):
    service.link(ARTHUR_DISCORD, "arthur.jeaugey")
    reply = await service.take(ARTHUR_DISCORD, 14)
    assert (
        reply.text
        == "#14 est déjà prise par Théo. Pour la reprendre quand même : `/prends numero:14 forcer:True`."
    )
    assert gitlab.writes == []
    reply = await service.take(ARTHUR_DISCORD, 14, force=True)
    assert "C'est à toi" in (reply.text or "")


async def test_erreurs_claires(service, gitlab, sync):
    service.link(ARTHUR_DISCORD, "arthur.jeaugey")
    assert "n'existe pas" in ((await service.take(ARTHUR_DISCORD, 99)).text or "")
    assert "vide" in ((await service.idea(ARTHUR_DISCORD, "  ")).text or "")
    assert "Labels absents" in ((await service.idea(ARTHUR_DISCORD, "x", "gameplay")).text or "")
    gitlab.token["scopes"] = ["read_api"]
    await sync.full_refresh()
    assert "lecture seule" in ((await service.take(ARTHUR_DISCORD, 12)).text or "")
    assert gitlab.writes == []


async def test_taches(service):
    reply = service.tasks()
    assert not reply.ephemeral and reply.card is not None
    description = reply.card.description or ""
    assert "**En cours** (1)" in description and "Patrouille du prof — Théo" in description
    assert "**À faire** (1)" in description and "**Idées** : 1" in description
    assert "#16" not in description  # fermée

    assert "Bruit de pas" in (service.tasks(domain="SON").card.description or "")
    assert "Patrouille" not in (service.tasks(domain="son").card.description or "")
    by_theo = service.tasks(person="theo.wu")
    assert by_theo.card.title == "Tâches · Théo"
    assert "Bruit de pas" not in (by_theo.card.description or "")


async def test_moi(service):
    service.link(THEO_DISCORD, "theo.wu")
    reply = service.me(THEO_DISCORD)
    assert reply.ephemeral and reply.card is not None
    assert reply.card.title == "Tes tâches, Théo"
    assert "Patrouille du prof" in (reply.card.description or "")
    assert "— Théo" not in (reply.card.description or "")

    service.link(ARTHUR_DISCORD, "arthur.jeaugey")
    assert "Rien à ton nom" in (service.me(ARTHUR_DISCORD).card.description or "")


async def test_afficher_une_issue(service):
    reply = service.issue(12)
    assert not reply.ephemeral
    assert reply.take_iid == 12
    assert reply.card is not None and reply.card.fields == (("Domaine", "son"),)
    assert service.issue(14).take_iid is None
    assert "n'existe pas" in (service.issue(99).text or "")


async def test_avant_la_premiere_lecture_de_gitlab(gitlab, client, clock, store):
    from app.actions import Actions
    from app.bot.service import BotService
    from app.gitlab.sync import Synchronizer
    from tests import factories
    from tests.gitlab.conftest import FALLBACK

    fresh = Synchronizer(client, factories.config(), project_fallback=FALLBACK, clock=clock)
    service = BotService(
        actions=Actions(fresh, factories.config()),
        sync=fresh,
        store=store,
        config=factories.config(),
        base_url="x",
    )
    assert service.tasks().text == NOT_SYNCED
    assert service.issue(12).text == NOT_SYNCED
