"""Routes d'action : session, origine, format des erreurs du contrat, effet dans l'instantané."""

from __future__ import annotations

import httpx
import pytest

from app.actions import FORBIDDEN_WRITE
from app.core.planning import READ_ONLY_SCOPE
from tests import factories
from tests.web.conftest import APP_URL

ORIGIN = {"Origin": APP_URL}

ROUTES = [
    ("/api/issues/12/take", {}),
    ("/api/issues/12/move", {"column": "doing"}),
    ("/api/ideas", {"text": "Une idée"}),
    ("/api/tasks", {"text": "Une tâche"}),
    ("/api/issues/12/edit", {"deadline": None}),
    ("/api/ai-log/complete", {"line": 1, "expected": "À compléter", "text": "Relu."}),
    ("/api/issues/12/comments", {"text": "Ça marche."}),
    ("/api/setup", {"labels": True, "milestones": True}),
]


@pytest.mark.parametrize(("path", "body"), ROUTES)
async def test_sans_session_401(harness, path, body):
    response = await harness.http.post(path, json=body, headers=ORIGIN)
    assert response.status_code == 401
    assert harness.gitlab.writes == []


@pytest.mark.parametrize(("path", "body"), ROUTES)
@pytest.mark.parametrize("headers", [{}, {"Origin": "https://ailleurs.test"}])
async def test_origine_refusee_403(harness, path, body, headers):
    await harness.login()
    response = await harness.http.post(path, json=body, headers=headers)
    assert response.status_code == 403
    assert response.json() == {"detail": "Origine de la requête refusée", "code": "forbidden"}
    assert harness.gitlab.writes == []


async def test_les_capacites_sont_dans_l_instantane(harness):
    await harness.login()
    snapshot = (await harness.http.get("/api/snapshot")).json()
    assert snapshot["capabilities"] == {
        "write": True,
        "write_reason": None,
        "registry_write": True,
        "registry_reason": None,
        "bot": {"enabled": False, "connected": False, "guild": None, "linked": []},
    }


async def test_prendre_puis_retrouver_la_tache_dans_l_instantane(harness):
    await harness.login()
    before = (await harness.http.get("/api/snapshot")).json()["version"]

    response = await harness.http.post("/api/issues/12/take", headers=ORIGIN)
    assert response.status_code == 200
    result = response.json()
    assert set(result) == {"issue", "version"}
    assert result["issue"]["iid"] == 12
    assert result["issue"]["column"] == "doing"
    assert result["issue"]["assignees"] == ["arthur.jeaugey"]
    assert result["version"] > before

    snapshot = (await harness.http.get("/api/snapshot")).json()
    assert snapshot["version"] == result["version"]
    assert next(i for i in snapshot["issues"] if i["iid"] == 12)["column"] == "doing"


async def test_rejoindre_une_tache_deja_prise_puis_se_retirer(harness):
    await harness.login()
    response = await harness.http.post("/api/issues/14/take", headers=ORIGIN)
    assert response.status_code == 200
    assert response.json()["issue"]["assignees"] == ["theo.wu", "arthur.jeaugey"]

    response = await harness.http.post("/api/issues/14/leave", headers=ORIGIN)
    assert response.status_code == 200
    assert response.json()["issue"]["assignees"] == ["theo.wu"]
    assert response.json()["issue"]["column"] == "doing"

    # Retirer la dernière personne : la tâche repart dans « À faire ».
    response = await harness.http.post("/api/issues/14/leave", json={"assignee": "theo.wu"}, headers=ORIGIN)
    assert response.status_code == 200
    assert (response.json()["issue"]["assignees"], response.json()["issue"]["column"]) == ([], "todo")


async def test_deplacer_avec_une_personne(harness):
    await harness.login()
    response = await harness.http.post(
        "/api/issues/12/move", json={"column": "doing", "assignee": "louis.landanger"}, headers=ORIGIN
    )
    assert response.status_code == 200
    assert response.json()["issue"]["assignees"] == ["louis.landanger"]
    assert harness.gitlab.writes[0][2]["assignee_ids"] == [3]


async def test_deplacer_vers_fait(harness):
    await harness.login()
    response = await harness.http.post("/api/issues/14/move", json={"column": "done"}, headers=ORIGIN)
    assert (response.status_code, response.json()["issue"]["column"]) == (200, "done")


async def test_personne_inconnue(harness):
    await harness.login()
    response = await harness.http.post(
        "/api/issues/12/move", json={"column": "doing", "assignee": "inconnu"}, headers=ORIGIN
    )
    assert response.status_code == 400
    assert response.json()["code"] == "invalid"


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/issues/12/move", {"column": "ailleurs"}),
        ("/api/issues/12/move", {}),
        ("/api/issues/abc/take", {}),
        ("/api/ideas", {"titre": "x"}),
        ("/api/tasks", {"titre": "x"}),
        ("/api/tasks", {"text": "x", "column": "doing"}),
        ("/api/issues/12/edit", {"deadline": 3}),
        ("/api/ai-log/complete", {"line": "un", "expected": "x", "text": "y"}),
        ("/api/ai-log/complete", {"line": 1, "text": "y"}),
        ("/api/issues/12/comments", {"texte": "y"}),
        ("/api/setup", {"labels": "peut-être"}),
    ],
)
async def test_corps_invalide_400(harness, path, body):
    await harness.login()
    response = await harness.http.post(path, json=body, headers=ORIGIN)
    assert response.status_code == 400
    assert response.json() == {
        "detail": "Requête invalide : corps ou paramètres incorrects.",
        "code": "invalid",
    }


async def test_issue_inconnue_404(harness):
    await harness.login()
    response = await harness.http.post("/api/issues/99/take", headers=ORIGIN)
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


async def test_labels_manquants_409(harness):
    harness.gitlab.labels = [factories.label("Idée")]
    await harness.sync.full_refresh()
    await harness.login()
    response = await harness.http.post("/api/issues/12/take", headers=ORIGIN)
    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "setup_needed"
    assert "« À faire »" in body["detail"] and "« En cours »" in body["detail"]


async def test_lecture_seule_403(harness):
    harness.gitlab.token["scopes"] = ["read_api", "read_repository"]
    await harness.sync.full_refresh()
    await harness.login()
    snapshot = (await harness.http.get("/api/snapshot")).json()
    assert snapshot["capabilities"]["write"] is False
    assert snapshot["capabilities"]["write_reason"] == READ_ONLY_SCOPE

    response = await harness.http.post("/api/issues/12/take", headers=ORIGIN)
    assert (response.status_code, response.json()) == (403, {"detail": READ_ONLY_SCOPE, "code": "read_only"})
    assert harness.gitlab.writes == []


async def test_refus_de_gitlab_bascule_en_lecture_seule(harness):
    harness.gitlab.write_overrides["*"] = httpx.Response(403, json={"message": "403 Forbidden"})
    await harness.login()
    response = await harness.http.post("/api/issues/12/take", headers=ORIGIN)
    assert (response.status_code, response.json()) == (403, {"detail": FORBIDDEN_WRITE, "code": "read_only"})
    snapshot = (await harness.http.get("/api/snapshot")).json()
    assert snapshot["capabilities"]["write"] is False


async def test_gitlab_en_panne_502(harness):
    harness.gitlab.write_overrides["*"] = httpx.Response(500, json={"message": "boom"})
    await harness.login()
    response = await harness.http.post("/api/issues/12/take", headers=ORIGIN)
    assert (response.status_code, response.json()["code"]) == (502, "gitlab")


async def test_noter_une_idee(harness):
    await harness.login()
    response = await harness.http.post("/api/ideas", json={"text": "Un couloir qui bouge"}, headers=ORIGIN)
    assert response.status_code == 200
    issue = response.json()["issue"]
    assert (issue["title"], issue["column"]) == ("Un couloir qui bouge", "idea")
    body = harness.gitlab.writes[0][2]
    assert body["labels"] == "Idée"
    assert body["description"] == "Proposée par @arthur.jeaugey depuis le tableau de bord."


async def test_idee_avec_un_domaine_sans_label(harness):
    await harness.login()
    response = await harness.http.post("/api/ideas", json={"text": "Écho", "domain": "son"}, headers=ORIGIN)
    assert (response.status_code, response.json()["code"]) == (409, "setup_needed")


async def test_idee_vide(harness):
    await harness.login()
    response = await harness.http.post("/api/ideas", json={"text": "  "}, headers=ORIGIN)
    assert (response.status_code, response.json()) == (
        400,
        {"detail": "Le titre est vide.", "code": "invalid"},
    )


async def test_mise_en_place(harness):
    await harness.login()
    response = await harness.http.post(
        "/api/setup", json={"labels": True, "milestones": True}, headers=ORIGIN
    )
    assert response.status_code == 200
    result = response.json()
    assert result["created_labels"] == ["gameplay", "son"]
    assert result["created_milestones"] == ["Première soutenance"]
    assert result["failed"] == []
    snapshot = (await harness.http.get("/api/snapshot")).json()
    assert snapshot["version"] == result["version"]
    assert snapshot["setup"] == {"missing_labels": [], "missing_milestones": []}


async def test_les_lectures_gardent_leur_format_d_erreur(harness):
    await harness.login()
    response = await harness.http.get("/api/issues/abc")
    assert response.status_code == 422


async def test_creer_une_tache_puis_changer_son_echeance(harness):
    await harness.login()
    created = await harness.http.post(
        "/api/tasks",
        json={"text": "Lampe torche", "deadline": "cdst", "done_when": "elle s'allume"},
        headers=ORIGIN,
    )
    assert created.status_code == 200
    issue = created.json()["issue"]
    assert (issue["title"], issue["column"]) == ("Lampe torche", "todo")
    assert issue["milestone"]["deadline_key"] == "cdst"
    body = harness.gitlab.writes[0][2]
    assert body["description"].startswith("**Fini quand :** elle s'allume\n\nCréée par @arthur.jeaugey")

    # Un champ absent n'est pas touché ; un champ à null est retiré.
    untouched = await harness.http.post(f"/api/issues/{issue['iid']}/edit", json={}, headers=ORIGIN)
    assert untouched.json()["issue"]["milestone"]["deadline_key"] == "cdst"
    assert len(harness.gitlab.writes) == 1

    path = f"/api/issues/{issue['iid']}/edit"
    removed = await harness.http.post(path, json={"deadline": None}, headers=ORIGIN)
    assert removed.status_code == 200
    assert removed.json()["issue"]["milestone"] is None
    assert harness.gitlab.writes[1] == ("PUT", f"/issues/{issue['iid']}", {"milestone_id": 0})
    snapshot = (await harness.http.get("/api/snapshot")).json()
    assert next(i for i in snapshot["issues"] if i["iid"] == issue["iid"])["milestone"] is None


async def test_completer_le_registre_depuis_l_interface(harness):
    row = "| 2026-11-20 | {who} | Claude Code | N3 | `game/a.py` | Squelette | À compléter | — |\n"
    harness.gitlab.files["docs/ai/AI_LOG.md"] = row.format(who="Arthur") + row.format(who="Théo")
    await harness.sync.full_refresh()
    await harness.login()

    body = {"line": 1, "expected": "À compléter", "text": "J'ai relu `a.py`."}
    response = await harness.http.post("/api/ai-log/complete", json=body, headers=ORIGIN)
    assert response.status_code == 200
    first, second = response.json()["sessions"]
    assert first["pending"] is True
    assert first["proposal"] == {
        "text": "J'ai relu `a.py`.",
        "mr_iid": 1,
        "mr_url": "https://gitlab.example/groupe/jeu/-/merge_requests/1",
    }
    assert second["proposal"] is None
    # Ce que voit ensuite n'importe quel membre : la même chose, et la merge request dans l'instantané.
    assert (await harness.http.get("/api/ai-log")).json()["sessions"][0]["proposal"]["mr_iid"] == 1
    snapshot = (await harness.http.get("/api/snapshot")).json()
    assert [mr["source_branch"] for mr in snapshot["merge_requests"]] == ["docs/registre-arthur-jeaugey"]

    # La ligne d'un autre membre est refusée, sans écriture de plus.
    writes = len(harness.gitlab.writes)
    other = {"line": 2, "expected": "À compléter", "text": "Relu."}
    refused = await harness.http.post("/api/ai-log/complete", json=other, headers=ORIGIN)
    assert refused.status_code == 403 and refused.json()["code"] == "forbidden"
    assert len(harness.gitlab.writes) == writes


async def test_commenter_depuis_l_interface(harness):
    await harness.login()
    response = await harness.http.post("/api/issues/12/comments", json={"text": "Ça marche."}, headers=ORIGIN)
    assert response.status_code == 200
    (note,) = response.json()["notes"]
    assert (note["author"], note["body"], note["via_dashboard"]) == ("arthur.jeaugey", "Ça marche.", True)
    # Le détail relu ensuite par n'importe quel membre montre la même chose.
    again = (await harness.http.get("/api/issues/12")).json()["notes"]
    assert [n["author"] for n in again] == ["arthur.jeaugey"]
