"""Logique pure des actions : déplacements, idées, mise en place, droits du token."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.core.columns import ColumnLabels
from app.core.planning import (
    KEEP,
    MAX_COMMENT,
    MAX_DONE_WHEN,
    MAX_TITLE,
    READ_ONLY_SCOPE,
    MovePlan,
    PlanningError,
    assess_registry_access,
    assess_token,
    clean_comment,
    clean_done_when,
    comment_body,
    current_column,
    idea_description,
    label_names_by_key,
    missing_labels,
    move_payload,
    neutralize_quick_actions,
    parse_idea,
    plan_edit,
    plan_leave,
    plan_move,
    plan_setup,
    signed_comment,
    task_description,
)
from tests import factories

COLUMNS = ColumnLabels(idea="Idée", todo="À faire", doing="En cours")
IDS = {"arthur.jeaugey": 1, "theo.wu": 2, "louis.landanger": 3}


def move(
    labels,
    assignees=(),
    *,
    closed=False,
    target,
    actor="arthur.jeaugey",
    assignee=None,
    names=None,
):
    return plan_move(
        labels=list(labels),
        assignees=list(assignees),
        closed=closed,
        target=target,
        actor=actor,
        assignee=assignee,
        column_labels=COLUMNS,
        label_names=names,
    )


# --- plan_move ----------------------------------------------------------------------------------


def test_prendre_une_tache_a_faire_libre():
    plan = move(["À faire", "gameplay"], target="doing", assignee="arthur.jeaugey")
    assert plan == MovePlan(add_labels=["En cours"], remove_labels=["À faire"], assignees=["arthur.jeaugey"])


def test_prendre_une_tache_deja_prise_la_partage():
    plan = move(["En cours"], ["theo.wu"], target="doing", assignee="arthur.jeaugey")
    assert plan == MovePlan(assignees=["theo.wu", "arthur.jeaugey"])


def test_prendre_une_tache_qu_on_a_deja_ne_change_rien():
    assert move(["En cours"], ["arthur.jeaugey"], target="doing", assignee="arthur.jeaugey").is_noop


def test_prendre_une_tache_partagee_ou_l_on_est_deja_ne_retire_personne():
    assert move(
        ["En cours"], ["arthur.jeaugey", "theo.wu"], target="doing", assignee="arthur.jeaugey"
    ).is_noop


# --- plan_leave ---------------------------------------------------------------------------------


def leave(labels, assignees, person="arthur.jeaugey", *, closed=False):
    return plan_leave(
        labels=list(labels), assignees=list(assignees), closed=closed, person=person, column_labels=COLUMNS
    )


def test_se_retirer_d_une_tache_partagee_laisse_les_autres_en_cours():
    plan = leave(["En cours", "son"], ["theo.wu", "arthur.jeaugey"])
    assert plan == MovePlan(assignees=["theo.wu"])


def test_le_dernier_a_se_retirer_renvoie_la_tache_dans_a_faire():
    plan = leave(["En cours", "son"], ["arthur.jeaugey"])
    assert plan == MovePlan(add_labels=["À faire"], remove_labels=["En cours"], assignees=[])


def test_se_retirer_d_une_tache_ou_l_on_n_est_pas_ne_change_rien():
    assert leave(["En cours"], ["theo.wu"]).is_noop


def test_se_retirer_hors_de_en_cours_ne_touche_pas_aux_labels():
    assert leave(["À faire"], ["arthur.jeaugey"]) == MovePlan(assignees=[])
    assert leave(["En cours"], ["arthur.jeaugey"], closed=True) == MovePlan(assignees=[])


def test_glisser_en_cours_sans_personne_assigne_l_auteur_de_l_action():
    plan = move(["À faire"], target="doing", actor="louis.landanger")
    assert plan.assignees == ["louis.landanger"]


def test_glisser_en_cours_garde_les_personnes_deja_assignees():
    plan = move(["À faire"], ["theo.wu"], target="doing")
    assert plan == MovePlan(add_labels=["En cours"], remove_labels=["À faire"], assignees=None)


def test_rendre_une_tache_retire_l_assignation():
    plan = move(["En cours", "son"], ["theo.wu"], target="todo")
    assert plan == MovePlan(add_labels=["À faire"], remove_labels=["En cours"], assignees=[])


def test_vers_idee_sans_personne_ne_touche_pas_a_l_assignation():
    plan = move(["À faire"], target="idea")
    assert plan == MovePlan(add_labels=["Idée"], remove_labels=["À faire"], assignees=None)


def test_retire_tous_les_autres_labels_de_colonne():
    plan = move(["Idée", "À faire", "En cours"], target="todo")
    assert plan.add_labels == []
    assert plan.remove_labels == ["Idée", "En cours"]


def test_terminer_ferme_sans_toucher_labels_ni_assignation():
    assert move(["En cours"], ["theo.wu"], target="done") == MovePlan(state_event="close")


def test_terminer_une_tache_deja_fermee_ne_change_rien():
    assert move(["En cours"], closed=True, target="done").is_noop


def test_sortir_une_tache_fermee_la_rouvre_avec_les_labels_d_arrivee():
    plan = move(["En cours"], ["theo.wu"], closed=True, target="todo")
    assert plan == MovePlan(
        add_labels=["À faire"], remove_labels=["En cours"], assignees=[], state_event="reopen"
    )


def test_deja_en_place_ne_change_rien():
    assert move(["À faire"], target="todo").is_noop


def test_comparaison_tolerante_des_labels_et_graphie_de_gitlab():
    plan = move(["en cours"], ["theo.wu"], target="todo", names={"à faire": "à Faire"})
    assert plan.add_labels == ["à Faire"]
    assert plan.remove_labels == ["en cours"]


def test_colonne_courante():
    assert current_column(labels=["À faire"], assignees=[], closed=False, column_labels=COLUMNS) == "todo"
    assert current_column(labels=["À faire"], assignees=[], closed=True, column_labels=COLUMNS) == "done"


# --- move_payload -------------------------------------------------------------------------------


def test_corps_de_requete_complet():
    plan = MovePlan(
        add_labels=["À faire"],
        remove_labels=["En cours", "Idée"],
        assignees=["theo.wu"],
        state_event="reopen",
    )
    assert move_payload(plan, IDS) == {
        "add_labels": "À faire",
        "remove_labels": "En cours,Idée",
        "assignee_ids": [2],
        "state_event": "reopen",
    }


def test_desassigner_s_ecrit_zero():
    assert move_payload(MovePlan(assignees=[]), IDS) == {"assignee_ids": [0]}


def test_assignation_inchangee_n_apparait_pas():
    assert move_payload(MovePlan(state_event="close"), IDS) == {"state_event": "close"}


def test_compte_inconnu_du_projet():
    with pytest.raises(PlanningError) as error:
        move_payload(MovePlan(assignees=["inconnu"]), IDS)
    assert error.value.code == "invalid"
    assert "inconnu" in error.value.detail


# --- parse_idea ---------------------------------------------------------------------------------

DOMAINS = ["gameplay", "son", "Level design"]


def test_idee_simple():
    idea = parse_idea("  Un boss   final  ", DOMAINS)
    assert (idea.title, idea.domain) == ("Un boss final", None)


def test_domaine_en_fin_de_ligne():
    idea = parse_idea("Bruit de pas dans le couloir #Son", DOMAINS)
    assert (idea.title, idea.domain) == ("Bruit de pas dans le couloir", "son")


def test_mot_diese_inconnu_reste_dans_le_titre():
    idea = parse_idea("Corriger le bug #42", DOMAINS)
    assert (idea.title, idea.domain) == ("Corriger le bug #42", None)


def test_domaine_explicite_l_emporte():
    idea = parse_idea("Bruit de pas #son", DOMAINS, "#GAMEPLAY")
    assert (idea.title, idea.domain) == ("Bruit de pas", "gameplay")


def test_domaine_tolerant_a_la_casse_et_aux_accents_decomposes():
    domains = [*DOMAINS, "D\u00e9cor"]
    assert parse_idea("Salle 3", domains, "LEVEL  DESIGN").domain == "Level design"
    assert parse_idea("Salle 3 #De\u0301cor", domains).domain == "D\u00e9cor"


def test_domaine_explicite_inconnu():
    with pytest.raises(PlanningError, match="Domaine inconnu"):
        parse_idea("Une idée", DOMAINS, "cuisine")


@pytest.mark.parametrize("text", ["", "   ", "#son"])
def test_titre_vide(text):
    with pytest.raises(PlanningError, match="vide"):
        parse_idea(text, DOMAINS)


def test_titre_trop_long():
    parse_idea("x" * MAX_TITLE, DOMAINS)
    with pytest.raises(PlanningError, match="255"):
        parse_idea("x" * (MAX_TITLE + 1), DOMAINS)


def test_description_d_une_idee():
    assert idea_description("theo.wu", "dashboard") == "Proposée par @theo.wu depuis le tableau de bord."
    assert idea_description("theo.wu", "discord") == "Proposée par @theo.wu depuis Discord."


# --- plan_setup ---------------------------------------------------------------------------------

NOW = datetime(2026, 11, 27, 13, 0, tzinfo=UTC)


def setup_plan(raw_labels, raw_milestones, *, labels=True, milestones=True):
    return plan_setup(
        raw_labels=raw_labels,
        raw_milestones=raw_milestones,
        config=factories.config(),
        now=NOW,
        labels=labels,
        milestones=milestones,
    )


def test_mise_en_place_sur_projet_vide():
    plan = setup_plan([], [])
    assert [label.name for label in plan.labels] == ["Idée", "À faire", "En cours", "gameplay", "son"]
    assert plan.labels[3].color == "#111111"
    # « Constitution des groupes » est passée : pas de jalon pour elle.
    assert [(m.title, m.due_date) for m in plan.milestones] == [
        ("Remise du CdST", "2026-12-07"),
        ("Première soutenance", "2027-01-04"),
    ]
    assert plan.milestones[0].description == "Échéance du calendrier officiel : semaine du 07/12/2026."


def test_mise_en_place_ne_cree_que_ce_qui_manque():
    plan = setup_plan(
        [factories.label("idée"), factories.label("À faire"), factories.label("SON")],
        [factories.milestone(7, "Remise du CdST")],
    )
    assert [label.name for label in plan.labels] == ["En cours", "gameplay"]
    assert [m.title for m in plan.milestones] == ["Première soutenance"]


def test_mise_en_place_partielle():
    assert setup_plan([], [], labels=False).labels == []
    assert setup_plan([], [], milestones=False).milestones == []


def test_titre_du_jalon_configure():
    config = factories.config(
        echeances=[
            {
                "cle": "x",
                "titre": "Rendu",
                "jalon": "Jalon rendu",
                "semaine_du": "2027-02-01",
                "date_exacte": "2027-02-03",
            }
        ]
    )
    plan = plan_setup(raw_labels=[], raw_milestones=[], config=config, now=NOW, labels=False, milestones=True)
    assert [(m.title, m.due_date) for m in plan.milestones] == [("Jalon rendu", "2027-02-03")]


def test_labels_manquants_et_graphie():
    raw = [factories.label("à Faire"), factories.label("En cours")]
    assert missing_labels(raw, ["Idée", "À faire", "En cours"]) == ["Idée"]
    assert label_names_by_key(raw)["à faire"] == "à Faire"


# --- assess_token -------------------------------------------------------------------------------


def test_token_avec_portee_api():
    assert assess_token({"scopes": ["api", "read_api"], "active": True, "revoked": False}) == (True, None)


def test_token_en_lecture_seule():
    assert assess_token({"scopes": ["read_api"], "active": True}) == (False, READ_ONLY_SCOPE)


def test_token_revoque_ou_expire():
    assert assess_token({"scopes": ["api"], "active": False})[0] is False
    assert "révoqué" in (assess_token({"scopes": ["api"], "revoked": True})[1] or "")


def test_token_illisible():
    ok, reason = assess_token(None)
    assert not ok and reason and "vérifier" in reason


# --- tâche complète : critère de fin, description -------------------------------------------------


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        (None, None),
        ("   ", None),
        ("  on ne traverse   plus les murs ", "on ne traverse plus les murs"),
        ("Fini quand : la lampe s'allume", "la lampe s'allume"),
        ("**Fini quand :** la lampe s'allume", "la lampe s'allume"),
        ("fini quand", None),
    ],
)
def test_critere_de_fin_nettoye(typed, expected):
    assert clean_done_when(typed) == expected


def test_critere_de_fin_trop_long():
    with pytest.raises(PlanningError) as error:
        clean_done_when("x" * (MAX_DONE_WHEN + 1))
    assert error.value.code == "invalid"


def test_description_d_une_tache():
    assert (
        task_description("theo.wu", "dashboard", column="todo", done_when="on ne traverse plus les murs")
        == "**Fini quand :** on ne traverse plus les murs\n\nCréée par @theo.wu depuis le tableau de bord."
    )
    assert task_description("theo.wu", "discord", column="todo") == "Créée par @theo.wu depuis Discord."
    # Une idée garde sa formule, même avec un critère de fin.
    assert (
        task_description("theo.wu", "dashboard", column="idea", done_when="un essai est fait")
        == "**Fini quand :** un essai est fait\n\nProposée par @theo.wu depuis le tableau de bord."
    )


# --- domaine et échéance d'une issue existante ----------------------------------------------------

EDIT_DOMAINS = ["gameplay", "son"]
GITLAB_NAMES = {"gameplay": "gameplay", "son": "Son"}


def edit(labels, milestone_id=None, **changes):
    return plan_edit(
        labels=labels, milestone_id=milestone_id, domains=EDIT_DOMAINS, label_names=GITLAB_NAMES, **changes
    )


def test_modifier_sans_rien_demander_ne_change_rien():
    assert edit(["À faire", "gameplay"], 7) == {}


def test_poser_un_domaine():
    # Le nom envoyé est celui de GitLab (« Son »), pas celui de la configuration (« son »).
    assert edit(["À faire"], domain="son") == {"add_labels": "Son"}
    assert edit(["À faire"], domain="#Son") == {"add_labels": "Son"}


def test_changer_de_domaine_remplace_l_ancien():
    assert edit(["À faire", "gameplay"], domain="son") == {"add_labels": "Son", "remove_labels": "gameplay"}


def test_plusieurs_domaines_n_en_laissent_qu_un():
    assert edit(["gameplay", "Son", "En cours"], domain="son") == {"remove_labels": "gameplay"}


def test_retirer_le_domaine_garde_la_colonne_et_les_autres_labels():
    assert edit(["À faire", "gameplay", "urgent"], domain=None) == {"remove_labels": "gameplay"}
    assert edit(["À faire", "urgent"], domain=None) == {}


def test_domaine_deja_pose():
    assert edit(["À faire", "Son"], domain="son") == {}


def test_domaine_inconnu():
    with pytest.raises(PlanningError) as error:
        edit(["À faire"], domain="cuisine")
    assert (error.value.code, error.value.detail) == ("invalid", "Domaine inconnu : « cuisine ».")


def test_poser_changer_et_retirer_l_echeance():
    assert edit(["À faire"], None, new_milestone_id=7) == {"milestone_id": 7}
    assert edit(["À faire"], 7, new_milestone_id=9) == {"milestone_id": 9}
    assert edit(["À faire"], 7, new_milestone_id=7) == {}
    # GitLab retire le jalon quand on lui envoie 0.
    assert edit(["À faire"], 7, new_milestone_id=None) == {"milestone_id": 0}
    assert edit(["À faire"], None, new_milestone_id=None) == {}


def test_domaine_et_echeance_en_une_seule_ecriture():
    assert edit(["Idée"], None, domain="gameplay", new_milestone_id=7) == {
        "add_labels": "gameplay",
        "milestone_id": 7,
    }
    assert edit(["Idée"], 7, domain=KEEP, new_milestone_id=KEEP) == {}


# --- rôle du token dans le projet --------------------------------------------------------------------


def test_un_token_developer_peut_proposer_dans_le_depot():
    assert assess_registry_access(factories.project(30), can_write=True, write_reason=None) == (True, None)
    assert assess_registry_access(factories.project(50), can_write=True, write_reason=None) == (True, None)


def test_un_token_reporter_ne_peut_pas():
    allowed, reason = assess_registry_access(factories.project(20), can_write=True, write_reason=None)
    assert allowed is False
    assert reason is not None and "« Reporter »" in reason and "« Developer »" in reason


def test_le_role_peut_venir_du_groupe():
    project = {"permissions": {"project_access": None, "group_access": {"access_level": 40}}}
    assert assess_registry_access(project, can_write=True, write_reason=None) == (True, None)


def test_sans_ecriture_par_l_api_la_raison_est_celle_du_token():
    assert assess_registry_access(factories.project(30), can_write=False, write_reason="Lecture seule") == (
        False,
        "Lecture seule",
    )


NO_ACCESS = {"permissions": {"project_access": None, "group_access": None}}


@pytest.mark.parametrize("project", [None, {}, NO_ACCESS])
def test_role_illisible(project):
    allowed, reason = assess_registry_access(project, can_write=True, write_reason=None)
    assert allowed is False and reason is not None and "n'a pas pu être lu" in reason


# --- commentaires ------------------------------------------------------------------------------------


def test_commentaire_nettoye():
    assert clean_comment("  Ça marche chez moi.\r\nWindows 11.  ") == "Ça marche chez moi.\nWindows 11."
    for empty in ("", "   ", "\n\n"):
        with pytest.raises(PlanningError, match="vide"):
            clean_comment(empty)
    with pytest.raises(PlanningError, match="dépasse"):
        clean_comment("x" * (MAX_COMMENT + 1))


def test_une_ligne_qui_commence_par_une_barre_oblique_n_est_pas_une_commande():
    text = "Ça marche.\n/close\n  /assign @theo.wu\nLe chemin a/b reste tel quel."
    assert neutralize_quick_actions(text) == (
        "Ça marche.\n\\/close\n  \\/assign @theo.wu\nLe chemin a/b reste tel quel."
    )


def test_les_blocs_de_code_ne_sont_pas_touches():
    text = "Voilà :\n```bash\n/usr/bin/python3 -m game.main\n```\n/close"
    assert neutralize_quick_actions(text) == "Voilà :\n```bash\n/usr/bin/python3 -m game.main\n```\n\\/close"


def test_un_commentaire_est_signe_puis_relu():
    body = comment_body("Théo", "theo.wu", "Ça marche.\n\n/close")
    assert body == "**Théo** (`theo.wu`), depuis le tableau de bord :\n\nÇa marche.\n\n\\/close"
    assert signed_comment(body) == ("theo.wu", "Ça marche.\n\n\\/close")
    assert signed_comment("Un commentaire écrit dans GitLab.") is None
    assert signed_comment("**Théo** (`theo.wu`), depuis le tableau de bord :") is None
