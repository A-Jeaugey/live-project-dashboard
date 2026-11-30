"""Annonces de #tableau : événements déduits des instantanés, plan des messages, mise en forme."""

from __future__ import annotations

from datetime import UTC, datetime

from app.bot.notifications import (
    DESCRIPTION_LIMIT,
    IssueEvent,
    diff_issues,
    escape,
    issue_message,
    plan_notifications,
    summary_text,
    task_list,
)
from app.core.models import Issue, MilestoneRef

BASE = "https://carnet.test"
NAMES = {"theo.wu": "Théo", "louis.landanger": "Louis", "arthur.jeaugey": "Arthur"}


def first_name(username: str) -> str:
    return NAMES.get(username, username)


def issue(iid: int, column: str = "todo", assignees: list[str] | None = None, **extra) -> Issue:
    at = datetime(2026, 11, 27, tzinfo=UTC)
    data = {
        "iid": iid,
        "title": extra.pop("title", f"Tâche {iid}"),
        "column": column,
        "flags": [],
        "domains": extra.pop("domains", []),
        "assignees": assignees or [],
        "author": "arthur.jeaugey",
        "milestone": extra.pop("milestone", None),
        "created_at": at,
        "updated_at": at,
        "closed_at": at if column == "done" else None,
        "last_activity_at": at,
        "stale_days": None,
        "notes_count": 0,
        "tasks": None,
        "merge_requests": [],
        "web_url": f"https://gitlab.example/p/-/issues/{iid}",
    }
    return Issue(**data)


# --- diff_issues ----------------------------------------------------------------------------------


def test_rien_au_premier_chargement():
    assert diff_issues(None, [issue(1)]) == []


def test_nouvelle_issue():
    assert diff_issues([], [issue(5, "idea")]) == [IssueEvent("opened", 5)]


def test_nouvelle_issue_deja_fermee_n_est_pas_annoncee():
    assert diff_issues([], [issue(5, "done")]) == []


def test_prise_par_quelqu_un():
    events = diff_issues([issue(3)], [issue(3, "doing", ["theo.wu"])])
    assert events == [IssueEvent("taken", 3, ("theo.wu",))]


def test_reprise_par_une_autre_personne():
    events = diff_issues([issue(3, "doing", ["theo.wu"])], [issue(3, "doing", ["louis.landanger"])])
    assert events == [IssueEvent("taken", 3, ("louis.landanger",))]


def test_rendue_dans_a_faire():
    assert diff_issues([issue(3, "doing", ["theo.wu"])], [issue(3, "todo")]) == [IssueEvent("returned", 3)]


def test_fermee_puis_rouverte():
    assert diff_issues([issue(3, "doing", ["theo.wu"])], [issue(3, "done", ["theo.wu"])]) == [
        IssueEvent("closed", 3)
    ]
    assert diff_issues([issue(3, "done")], [issue(3, "todo")]) == [IssueEvent("reopened", 3)]


def test_rien_quand_rien_ne_change_ou_qu_une_issue_disparait():
    assert diff_issues([issue(1), issue(2)], [issue(1)]) == []
    assert diff_issues([issue(1, "idea")], [issue(1, "todo")]) == []  # idée décidée : pas d'annonce


def test_un_seul_evenement_par_issue():
    # Rouverte et prise d'un coup : seule la réouverture est annoncée.
    assert diff_issues([issue(3, "done")], [issue(3, "doing", ["theo.wu"])]) == [IssueEvent("reopened", 3)]


# --- plan_notifications ---------------------------------------------------------------------------


def test_issue_suivie_modifiee_les_autres_publiees():
    plan = plan_notifications(
        [issue(1), issue(2)],
        [issue(1, "doing", ["theo.wu"]), issue(2, "done"), issue(3)],
        tracked={1},
    )
    assert plan.edits == [(1, IssueEvent("taken", 1, ("theo.wu",)))]
    assert plan.posts == [IssueEvent("closed", 2), IssueEvent("opened", 3)]


def test_message_suivi_mis_a_jour_sans_annonce():
    plan = plan_notifications([issue(1, "idea")], [issue(1, "todo", title="Nouveau titre")], tracked={1})
    assert plan.posts == []
    assert plan.edits == [(1, None)]


def test_rien_au_premier_passage():
    plan = plan_notifications(None, [issue(1)], tracked={1})
    assert (plan.posts, plan.edits, plan.summarized) == ([], [], 0)


def test_trop_d_annonces_d_un_coup_donnent_une_synthese():
    plan = plan_notifications([], [issue(i) for i in range(1, 12)], tracked=set(), max_posts=8)
    assert plan.posts == []
    assert plan.summarized == 11
    assert "11 changements" in summary_text(11, BASE)


# --- mise en forme --------------------------------------------------------------------------------


def test_carte_d_une_nouvelle_tache_a_prendre():
    target = issue(
        12, "todo", domains=["son"], milestone=MilestoneRef(id=1, title="Remise du CdST", deadline_key="cdst")
    )
    spec = issue_message(
        target, event=IssueEvent("opened", 12), full=True, first_name=first_name, base_url=BASE
    )
    assert spec.take_iid == 12
    card = spec.card
    assert card.header == "Nouvelle tâche"
    assert card.title == "#12 · Tâche 12"
    assert card.url == "https://carnet.test/tableau?t=12"
    assert card.description == "**À faire** · personne dessus"
    assert card.fields == (("Domaine", "son"), ("Échéance", "Remise du CdST"))


def test_carte_d_une_idee_sans_bouton():
    spec = issue_message(
        issue(7, "idea"), event=IssueEvent("opened", 7), full=True, first_name=first_name, base_url=BASE
    )
    assert spec.card.header == "Nouvelle idée"
    assert spec.card.description == "**Idée**"
    assert spec.take_iid is None


def test_message_quand_quelqu_un_rejoint_une_tache_deja_prise():
    target = issue(12, "doing", ["theo.wu", "louis.landanger"])
    event = IssueEvent("taken", 12, ("louis.landanger",))
    spec = issue_message(target, event=event, full=False, first_name=first_name, base_url=BASE)
    assert spec.card.header == "Rejointe par Louis"
    assert spec.card.description == "**En cours** · Théo et Louis"


def test_message_modifie_apres_la_prise():
    target = issue(12, "doing", ["theo.wu", "louis.landanger"])
    event = IssueEvent("taken", 12, ("theo.wu", "louis.landanger"))
    spec = issue_message(target, event=event, full=False, first_name=first_name, base_url=BASE)
    assert spec.card.header == "Prise par Théo et Louis"
    assert spec.card.description == "**En cours** · Théo et Louis"
    assert spec.card.fields == ()
    assert spec.take_iid is None


def test_titres_d_etat_sans_evenement():
    def header(target):
        return issue_message(target, event=None, full=False, first_name=first_name, base_url=BASE).card.header

    assert header(issue(1, "todo")) == "À prendre"
    assert header(issue(1, "todo", ["theo.wu"])) == "À faire"
    assert header(issue(1, "done")) == "Terminée"
    assert header(issue(1, "doing", ["theo.wu"])) == "En cours"


def test_textes_de_gitlab_neutralises():
    assert (
        escape("**gras** _x_ [lien](y) `code` #titre") == r"\*\*gras\*\* \_x\_ \[lien\]\(y\) \`code\` \#titre"
    )
    target = issue(4, "todo", domains=["a_b"])
    spec = issue_message(target, event=None, full=True, first_name=first_name, base_url=BASE)
    assert spec.card.fields == (("Domaine", r"a\_b"),)


def test_titre_coupe_a_la_limite_de_discord():
    spec = issue_message(
        issue(4, title="x" * 400), event=None, full=False, first_name=first_name, base_url=BASE
    )
    assert len(spec.card.title) == 256
    assert spec.card.title.endswith("…")


def test_liste_compacte():
    card = task_list(
        [issue(2, "todo"), issue(1, "doing", ["theo.wu"]), issue(3, "idea"), issue(4, "idea")],
        title="Tâches",
        first_name=first_name,
        base_url=BASE,
    )
    assert card.description == (
        "**En cours** (1)\n• [#1](https://carnet.test/tableau?t=1) Tâche 1 — Théo\n\n"
        "**À faire** (1)\n• [#2](https://carnet.test/tableau?t=2) Tâche 2\n\n"
        "**Idées** : 2, à trier sur le [tableau](https://carnet.test/tableau)."
    )


def test_liste_vide_et_liste_trop_longue():
    assert (
        task_list([], title="T", first_name=first_name, base_url=BASE, empty="Vide.").description == "Vide."
    )
    many = [issue(i, "todo", title="y" * 90) for i in range(1, 80)]
    card = task_list(many, title="T", first_name=first_name, base_url=BASE)
    assert card.description is not None
    assert len(card.description) <= DESCRIPTION_LIMIT
    assert card.description.endswith("la suite sur le [tableau](https://carnet.test/tableau).")
