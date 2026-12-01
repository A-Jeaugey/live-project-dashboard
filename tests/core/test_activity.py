"""Fil d'activité : traduction des événements GitLab."""

from __future__ import annotations

from typing import Any

from app.core.activity import BOT_DISPLAY_NAME, actor_display_name, map_event

WEB = "https://gitlab.example/groupe/jeu"
BOT = "project_32662_bot_4921e026fd3108a3996ea6b0b299b62b"


def event(
    action: str, target_type: str | None, *, username: str = "theo.wu", name: str = "Théo Wu", **more: Any
) -> dict[str, Any]:
    return {
        "id": 1,
        "created_at": "2026-11-30T21:58:24.038+01:00",
        "action_name": action,
        "target_type": target_type,
        "author": {"username": username, "name": name},
        **more,
    }


def test_le_robot_d_un_token_a_un_nom_lisible_quand_gitlab_masque_le_sien():
    # GitLab renvoie « **** » comme nom du robot d'un token à qui n'est pas mainteneur.
    assert actor_display_name(BOT, "****") == BOT_DISPLAY_NAME
    assert actor_display_name(BOT, None) == BOT_DISPLAY_NAME
    assert actor_display_name(BOT, "Carnet de bord") == "Carnet de bord"  # nom visible : on le garde
    assert actor_display_name("theo.wu", "Théo Wu") == "Théo Wu"
    # Une vraie personne garde le nom qu'elle s'est donné, même bizarre.
    assert actor_display_name("theo.wu", "****") == "****"


def test_creation_d_un_jalon_par_le_robot():
    target = {"target_title": "Soutenance finale", "target_iid": 5}
    activity = map_event(event("opened", "Milestone", username=BOT, name="****", **target), WEB)
    assert activity.kind == "other"
    assert activity.actor_name == "Le robot"
    assert activity.detail == "a créé le jalon"
    assert activity.target is not None
    assert (activity.target.type, activity.target.title) == ("milestone", "Soutenance finale")
    assert activity.target.web_url == f"{WEB}/-/milestones/5"


def test_les_actions_sur_un_jalon_sont_en_francais():
    cases = {
        "closed": "a fermé le jalon",
        "reopened": "a rouvert le jalon",
        "destroyed": "a supprimé le jalon",
    }
    for action, said in cases.items():
        assert map_event(event(action, "Milestone", target_title="CdST", target_iid=1), WEB).detail == said


def test_une_action_inconnue_reste_telle_quelle_plutot_que_de_disparaitre():
    assert map_event(event("archived", None), WEB).detail == "archived"
    assert map_event(event("deleted", None), WEB).detail == "a supprimé"
    assert map_event(event("", None), WEB).detail is None


def test_un_jalon_sans_numero_n_a_pas_de_lien():
    activity = map_event(event("opened", "Milestone", target_title="CdST"), WEB)
    assert activity.target is not None and activity.target.web_url is None
