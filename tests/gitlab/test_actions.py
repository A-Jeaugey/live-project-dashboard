"""Actions contre le GitLab simulé : une écriture par action, puis relecture et nouvelle version."""

from __future__ import annotations

import asyncio
import logging

import httpx
import pytest

from app.actions import FORBIDDEN_WRITE, ActionError, Actions
from app.core.planning import READ_ONLY_SCOPE
from tests import factories

ME = "arthur.jeaugey"


@pytest.fixture
async def actions(gitlab, sync):
    gitlab.labels.append(factories.label("son"))
    gitlab.issues = {
        12: factories.issue(12, labels=["À faire", "son"]),
        14: factories.issue(14, labels=["En cours"], assignees=["theo.wu"]),
        20: factories.issue(20, labels=["En cours"], assignees=["theo.wu"], state="closed"),
    }
    await sync.full_refresh()
    return Actions(sync, factories.config())


def issue_in_snapshot(sync, iid):
    return next(i for i in sync.snapshot.issues if i.iid == iid)


async def test_les_droits_du_token_sont_lus_a_la_synchronisation(actions, sync):
    assert sync.capabilities.write is True
    assert sync.capabilities.write_reason is None


async def test_prendre_une_tache_libre(actions, gitlab, sync, caplog):
    before = sync.snapshot.version
    with caplog.at_level(logging.INFO, logger="app.actions"):
        result = await actions.take(12, actor=ME)

    assert gitlab.writes == [
        ("PUT", "/issues/12", {"add_labels": "En cours", "remove_labels": "À faire", "assignee_ids": [1]})
    ]
    assert result.issue.column == "doing"
    assert result.issue.assignees == [ME]
    assert result.version == sync.snapshot.version > before
    assert issue_in_snapshot(sync, 12).column == "doing"
    assert "arthur.jeaugey déplace #12 de todo vers doing" in caplog.text
    assert "jeton-de-test" not in caplog.text


async def test_prendre_une_tache_deja_prise_la_partage(actions, gitlab):
    result = await actions.take(14, actor=ME)
    assert gitlab.writes == [("PUT", "/issues/14", {"assignee_ids": [2, 1]})]
    assert result.issue.assignees == ["theo.wu", ME]
    assert result.issue.column == "doing"


async def test_se_retirer_d_une_tache_partagee(actions, gitlab):
    await actions.take(14, actor=ME)
    gitlab.writes.clear()
    result = await actions.leave(14, actor=ME)
    assert gitlab.writes == [("PUT", "/issues/14", {"assignee_ids": [2]})]
    assert (result.issue.column, result.issue.assignees) == ("doing", ["theo.wu"])


async def test_le_dernier_a_se_retirer_renvoie_la_tache_dans_a_faire(actions, gitlab):
    result = await actions.leave(14, actor=ME, person="theo.wu")
    assert gitlab.writes == [
        ("PUT", "/issues/14", {"add_labels": "À faire", "remove_labels": "En cours", "assignee_ids": [0]})
    ]
    assert (result.issue.column, result.issue.assignees) == ("todo", [])


async def test_se_retirer_sans_etre_dessus_n_ecrit_rien(actions, gitlab):
    result = await actions.leave(14, actor=ME)
    assert gitlab.writes == []
    assert result.issue.assignees == ["theo.wu"]


async def test_rendre_une_tache_la_desassigne(actions, gitlab):
    result = await actions.move(14, "todo", actor=ME)
    assert gitlab.writes == [
        ("PUT", "/issues/14", {"add_labels": "À faire", "remove_labels": "En cours", "assignee_ids": [0]})
    ]
    assert (result.issue.column, result.issue.assignees) == ("todo", [])


async def test_assigner_quelqu_un_d_autre(actions, gitlab):
    result = await actions.move(12, "doing", actor=ME, assignee="louis.landanger")
    assert gitlab.writes[0][2]["assignee_ids"] == [3]
    assert result.issue.assignees == ["louis.landanger"]


async def test_terminer_ferme_l_issue(actions, gitlab):
    result = await actions.move(14, "done", actor=ME)
    assert gitlab.writes == [("PUT", "/issues/14", {"state_event": "close"})]
    assert result.issue.column == "done"
    assert result.issue.assignees == ["theo.wu"]


async def test_sortir_de_fait_rouvre(actions, gitlab):
    result = await actions.move(20, "todo", actor=ME)
    assert gitlab.writes[0][2]["state_event"] == "reopen"
    assert result.issue.column == "todo"


async def test_deja_en_place_n_ecrit_rien(actions, gitlab, sync):
    before = sync.snapshot.version
    result = await actions.move(12, "todo", actor=ME)
    assert gitlab.writes == []
    assert result.issue.column == "todo"
    assert result.version == before


async def test_issue_inconnue(actions, gitlab):
    with pytest.raises(ActionError) as error:
        await actions.take(99, actor=ME)
    assert (error.value.code, error.value.status) == ("not_found", 404)
    assert gitlab.writes == []


async def test_labels_de_colonne_absents(actions, gitlab, sync):
    gitlab.labels = [label for label in gitlab.labels if label["name"] != "En cours"]
    await sync.full_refresh()
    with pytest.raises(ActionError) as error:
        await actions.take(12, actor=ME)
    assert (error.value.code, error.value.status) == ("setup_needed", 409)
    assert "« En cours »" in error.value.detail
    assert gitlab.writes == []


async def test_fermer_reste_possible_sans_labels_de_colonne(actions, gitlab, sync):
    gitlab.labels = []
    await sync.full_refresh()
    await actions.move(12, "done", actor=ME)
    assert gitlab.writes == [("PUT", "/issues/12", {"state_event": "close"})]


async def test_token_en_lecture_seule(actions, gitlab, sync):
    gitlab.token["scopes"] = ["read_api"]
    await sync.full_refresh()
    assert sync.snapshot.capabilities.write is False
    assert sync.snapshot.capabilities.write_reason == READ_ONLY_SCOPE
    with pytest.raises(ActionError) as error:
        await actions.take(12, actor=ME)
    assert (error.value.code, error.value.status, error.value.detail) == ("read_only", 403, READ_ONLY_SCOPE)
    assert gitlab.writes == []


@pytest.mark.parametrize("status", [401, 404, 500])
async def test_droits_du_token_illisibles(actions, gitlab, sync, status):
    gitlab.overrides["/api/v4/personal_access_tokens/self"] = httpx.Response(status, json={"message": "non"})
    await sync.full_refresh()
    assert sync.snapshot.sync.ok is True  # le reste de la synchronisation n'en souffre pas
    assert sync.capabilities.write is False
    assert "vérifier" in (sync.capabilities.write_reason or "")


async def test_gitlab_refuse_l_ecriture(actions, gitlab, sync):
    gitlab.write_overrides["*"] = httpx.Response(403, json={"message": "403 Forbidden"})
    before = sync.snapshot.version
    with pytest.raises(ActionError) as error:
        await actions.take(12, actor=ME)
    assert (error.value.code, error.value.detail) == ("read_only", FORBIDDEN_WRITE)
    assert sync.snapshot.capabilities.write is False
    assert sync.snapshot.capabilities.write_reason == FORBIDDEN_WRITE
    assert sync.snapshot.version > before
    # Une relecture complète réévalue le token : l'écriture redevient possible.
    gitlab.write_overrides.clear()
    await sync.full_refresh()
    assert sync.capabilities.write is True


async def test_erreur_gitlab_quelconque(actions, gitlab):
    gitlab.write_overrides["/issues/12"] = httpx.Response(500, json={"message": "boom"})
    with pytest.raises(ActionError) as error:
        await actions.take(12, actor=ME)
    assert (error.value.code, error.value.status) == ("gitlab", 502)


async def test_deux_prises_simultanees(actions, gitlab):
    results = await asyncio.gather(
        actions.take(12, actor=ME), actions.take(12, actor="theo.wu"), return_exceptions=True
    )
    # Les écritures passent une par une : la seconde voit la première et s'y ajoute, sans l'écraser.
    assert not [r for r in results if isinstance(r, Exception)]
    assert [w[2]["assignee_ids"] for w in gitlab.writes] == [[1], [1, 2]]
    assert issue_in_snapshot(actions.sync, 12).assignees == [ME, "theo.wu"]


# --- idées --------------------------------------------------------------------------------------


async def test_noter_une_idee_avec_domaine(actions, gitlab, sync):
    result = await actions.create_idea("Bruit de pas  #son", actor=ME)
    method, path, body = gitlab.writes[0]
    assert (method, path) == ("POST", "/issues")
    assert body == {
        "title": "Bruit de pas",
        "labels": "Idée,son",
        "description": "Proposée par @arthur.jeaugey depuis le tableau de bord.",
    }
    assert result.issue.iid == 21
    assert result.issue.column == "idea"
    assert result.issue.domains == ["son"]
    assert issue_in_snapshot(sync, 21).title == "Bruit de pas"


async def test_idee_depuis_discord(actions, gitlab):
    await actions.create_idea("Un boss", actor="theo.wu", domain="son", source="discord")
    assert gitlab.writes[0][2]["description"] == "Proposée par @theo.wu depuis Discord."
    assert gitlab.writes[0][2]["labels"] == "Idée,son"


async def test_idee_vide(actions, gitlab):
    with pytest.raises(ActionError) as error:
        await actions.create_idea("   ", actor=ME)
    assert (error.value.code, error.value.status) == ("invalid", 400)
    assert gitlab.writes == []


async def test_idee_dans_un_domaine_sans_label(actions, gitlab):
    with pytest.raises(ActionError) as error:
        await actions.create_idea("Saut mural", actor=ME, domain="gameplay")
    assert error.value.code == "setup_needed"
    assert gitlab.writes == []


# --- tâches créées directement -----------------------------------------------------------------


async def test_creer_une_tache_complete(actions, gitlab, sync, caplog):
    with caplog.at_level(logging.INFO, logger="app.actions"):
        result = await actions.create_task(
            "Collisions avec les murs #son",
            actor=ME,
            deadline="cdst",
            done_when="Fini quand : on ne traverse plus les murs",
        )
    assert gitlab.writes == [
        (
            "POST",
            "/issues",
            {
                "title": "Collisions avec les murs",
                "labels": "À faire,son",
                "description": "**Fini quand :** on ne traverse plus les murs\n\n"
                "Créée par @arthur.jeaugey depuis le tableau de bord.",
                "milestone_id": 7,
            },
        )
    ]
    assert (result.issue.column, result.issue.domains, result.issue.assignees) == ("todo", ["son"], [])
    assert result.issue.milestone is not None
    assert (result.issue.milestone.title, result.issue.milestone.deadline_key) == ("Remise du CdST", "cdst")
    assert issue_in_snapshot(sync, result.issue.iid).milestone is not None
    assert "arthur.jeaugey crée la tâche #21" in caplog.text


async def test_creer_une_tache_sans_rien_de_plus(actions, gitlab):
    result = await actions.create_task("Menu principal", actor="theo.wu")
    assert gitlab.writes[0][2] == {
        "title": "Menu principal",
        "labels": "À faire",
        "description": "Créée par @theo.wu depuis le tableau de bord.",
    }
    assert result.issue.milestone is None


async def test_creer_une_idee_avec_son_echeance(actions, gitlab):
    result = await actions.create_task("Un boss final", actor=ME, column="idea", deadline="cdst")
    body = gitlab.writes[0][2]
    assert (body["labels"], body["milestone_id"]) == ("Idée", 7)
    assert body["description"] == "Proposée par @arthur.jeaugey depuis le tableau de bord."
    assert result.issue.column == "idea"


async def test_tache_avec_une_echeance_inconnue(actions, gitlab):
    with pytest.raises(ActionError) as error:
        await actions.create_task("Menu", actor=ME, deadline="noel")
    assert (error.value.code, error.value.detail) == ("invalid", "Échéance inconnue : « noel ».")
    assert gitlab.writes == []


async def test_tache_pour_une_echeance_sans_jalon(actions, gitlab):
    # « Première soutenance » est au calendrier, mais son jalon n'existe pas encore dans GitLab.
    with pytest.raises(ActionError) as error:
        await actions.create_task("Menu", actor=ME, deadline="soutenance-1")
    assert error.value.code == "setup_needed"
    assert "Première soutenance" in error.value.detail
    assert gitlab.writes == []


async def test_tache_avec_un_critere_de_fin_trop_long(actions, gitlab):
    with pytest.raises(ActionError) as error:
        await actions.create_task("Menu", actor=ME, done_when="x" * 301)
    assert error.value.code == "invalid"
    assert gitlab.writes == []


# --- domaine et échéance d'une tâche existante -------------------------------------------------


async def test_poser_l_echeance_d_une_tache(actions, gitlab, sync, caplog):
    with caplog.at_level(logging.INFO, logger="app.actions"):
        result = await actions.edit(14, actor=ME, deadline="cdst")
    assert gitlab.writes == [("PUT", "/issues/14", {"milestone_id": 7})]
    assert result.issue.milestone is not None and result.issue.milestone.deadline_key == "cdst"
    # La colonne et les personnes ne bougent pas.
    assert (result.issue.column, result.issue.assignees) == ("doing", ["theo.wu"])
    assert issue_in_snapshot(sync, 14).milestone is not None
    assert "arthur.jeaugey modifie #14 (milestone_id)" in caplog.text


async def test_retirer_l_echeance_d_une_tache(actions, gitlab):
    await actions.edit(14, actor=ME, deadline="cdst")
    gitlab.writes.clear()
    result = await actions.edit(14, actor=ME, deadline=None)
    assert gitlab.writes == [("PUT", "/issues/14", {"milestone_id": 0})]
    assert result.issue.milestone is None


async def test_changer_le_domaine_d_une_tache(actions, gitlab):
    gitlab.labels.append(factories.label("gameplay"))
    await actions.sync.full_refresh()
    result = await actions.edit(12, actor=ME, domain="gameplay")
    assert gitlab.writes == [("PUT", "/issues/12", {"add_labels": "gameplay", "remove_labels": "son"})]
    assert (result.issue.domains, result.issue.column) == (["gameplay"], "todo")


async def test_modifier_sans_changement_n_ecrit_rien(actions, gitlab):
    result = await actions.edit(12, actor=ME, domain="son", deadline=None)
    assert gitlab.writes == []
    assert result.issue.domains == ["son"]
    assert (await actions.edit(12, actor=ME)).issue.iid == 12
    assert gitlab.writes == []


async def test_domaine_dont_le_label_manque(actions, gitlab):
    with pytest.raises(ActionError) as error:
        await actions.edit(12, actor=ME, domain="gameplay")
    assert error.value.code == "setup_needed"
    assert gitlab.writes == []


async def test_modifier_une_tache_inconnue(actions, gitlab):
    with pytest.raises(ActionError) as error:
        await actions.edit(999, actor=ME, deadline="cdst")
    assert error.value.code == "not_found"
    assert gitlab.writes == []


# --- mise en place ------------------------------------------------------------------------------


async def test_mise_en_place(actions, gitlab, sync):
    gitlab.labels = [factories.label("À faire")]
    await sync.full_refresh()
    assert sync.snapshot.setup.missing_labels

    result = await actions.setup(labels=True, milestones=True, actor=ME)
    assert result.created_labels == ["Idée", "En cours", "gameplay", "son"]
    assert result.created_milestones == ["Première soutenance"]
    assert result.failed == []
    assert result.version == sync.snapshot.version
    assert sync.snapshot.setup.missing_labels == []
    assert sync.snapshot.setup.missing_milestones == []
    created = {body["name"]: body for method, path, body in gitlab.writes if path == "/labels"}
    assert created["gameplay"]["color"] == "#111111"
    milestone = next(body for method, path, body in gitlab.writes if path == "/milestones")
    assert milestone["due_date"] == "2027-01-04"


async def test_mise_en_place_signale_les_echecs_sans_s_arreter(actions, gitlab, sync):
    gitlab.labels = []
    await sync.full_refresh()
    gitlab.write_overrides["/milestones"] = httpx.Response(422, json={"message": "Date invalide"})
    result = await actions.setup(labels=True, milestones=True, actor=ME)
    assert len(result.created_labels) == 5
    assert [f.name for f in result.failed] == ["Première soutenance"]
    assert "Date invalide" in result.failed[0].detail


async def test_mise_en_place_ignore_un_doublon(actions, gitlab, sync):
    gitlab.labels = []
    await sync.full_refresh()
    gitlab.write_overrides["/milestones"] = httpx.Response(
        400, json={"message": {"title": ["has already been taken"]}}
    )
    result = await actions.setup(labels=False, milestones=True, actor=ME)
    assert (result.created_milestones, result.failed) == ([], [])


async def test_mise_en_place_refusee(actions, gitlab):
    gitlab.labels = []
    gitlab.write_overrides["*"] = httpx.Response(403, json={"message": "403 Forbidden"})
    with pytest.raises(ActionError) as error:
        await actions.setup(labels=True, milestones=False, actor=ME)
    assert error.value.code == "read_only"
