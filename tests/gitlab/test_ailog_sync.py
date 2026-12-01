"""Lecture du registre d'usage de l'IA par la synchro : présent, absent, GitLab en panne, poussée de code."""

from __future__ import annotations

from tests import factories

LOG = (
    "| Date | Humain | IA / outil | Niveau | Fichiers ou assets | Ce que l'IA a fait "
    "| Ce que l'humain a vérifié ou modifié | Journal |\n"
    "|---|---|---|---|---|---|---|---|\n"
    "| 2026-11-20 | Arthur | Claude Code | N3 | `src/player.py` | Déplacements | Relu | "
    "[journal](journal/2026-11-20.md) |\n"
    "| 2026-11-21 | Théo | Copilot | N9 | `src/ai.py` | Complétion | Relu | — |\n"
)
PATH = "docs/ai/AI_LOG.md"
RAW = "/repository/files/docs/ai/AI_LOG.md/raw"


def commit(sha: str, title: str) -> dict:
    return {
        "id": sha,
        "title": title,
        "author_name": "Arthur",
        "author_email": "arthur.jeaugey@exemple.org",
        "committed_date": factories.ago(days=1),
    }


async def test_avant_toute_lecture(sync):
    log = sync.ai_log
    assert (log.status, log.fetched_at, log.sessions) == ("error", None, [])
    assert (log.path, log.ref, log.commit_marker) == (PATH, "main", "[IA]")
    assert len(log.expected_columns) == 9


async def test_fichier_absent(sync, gitlab):
    assert await sync.full_refresh()
    log = sync.ai_log
    assert (log.status, log.web_url, log.sessions, log.problems) == ("missing", None, [], [])
    assert log.fetched_at == factories.NOW
    assert gitlab.count(RAW) == 1 and gitlab.count("/repository/commits") >= 1


async def test_fichier_present_avec_une_ligne_a_corriger(sync, gitlab):
    gitlab.files[PATH] = LOG
    gitlab.commits = [commit("a" * 40, "[IA] Déplacements du joueur"), commit("b" * 40, "Corrige un mur")]
    assert await sync.full_refresh()
    log = sync.ai_log
    assert log.status == "ok"
    assert log.web_url == "https://gitlab.example/groupe/jeu/-/blob/main/docs/ai/AI_LOG.md"
    assert [(s.line, s.level, s.members) for s in log.sessions] == [(3, "N3", ["arthur.jeaugey"])]
    assert log.sessions[0].journal is not None
    assert (
        log.sessions[0].journal.url
        == "https://gitlab.example/groupe/jeu/-/blob/main/docs/ai/journal/2026-11-20.md"
    )
    assert [(p.line, p.reason) for p in log.problems] == [(4, "niveau inconnu : « N9 » (attendu : N1 à N4)")]
    assert [(c.title, c.author) for c in log.commits] == [("[IA] Déplacements du joueur", "arthur.jeaugey")]


async def test_les_200_derniers_commits_sont_examines(sync, gitlab):
    gitlab.commits = [commit(f"{i:040x}", "[IA] x" if i >= 150 else "x") for i in range(260)]
    await sync.full_refresh()
    assert len(sync.ai_log.commits) == 50  # ceux de rang 150 à 199 ; au-delà de 200, on ne regarde plus


async def test_gitlab_en_panne_garde_la_derniere_lecture(sync, gitlab, clock):
    gitlab.files[PATH] = LOG
    await sync.full_refresh()
    read_at = sync.ai_log.fetched_at

    clock.advance(minutes=10)
    gitlab.down = True
    assert not await sync.full_refresh()
    await sync._refresh_ai_log(sync.raw)
    log = sync.ai_log
    assert log.status == "error"
    assert len(log.sessions) == 1 and log.fetched_at == read_at


async def test_une_erreur_sur_le_seul_registre_ne_casse_pas_la_synchro(sync, gitlab):
    import httpx

    gitlab.overrides[RAW] = httpx.Response(500, json={"message": "boom"})
    assert await sync.full_refresh()
    assert sync.snapshot.sync.ok
    assert sync.ai_log.status == "error"


async def test_une_poussee_de_code_relit_le_registre_mais_pas_une_issue(sync, gitlab):
    await sync.full_refresh()
    assert sync.ai_log.status == "missing"
    gitlab.files[PATH] = LOG
    gitlab.issues[1] = factories.issue(1, labels=["À faire"])

    gitlab.reset_calls()
    await sync.handle_signals({("issue", 1)})
    assert gitlab.count(RAW) == 0 and sync.ai_log.status == "missing"

    await sync.handle_signals({("push", None)})
    assert gitlab.count(RAW) == 1
    assert sync.ai_log.status == "ok" and len(sync.ai_log.sessions) == 1
