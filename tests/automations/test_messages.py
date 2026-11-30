"""Texte des messages des automatisations : contenu, liens, mentions limitées aux comptes reliés."""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app.automations.messages import (
    COLOR_DEADLINE,
    COLOR_URGENT,
    CONTENT_LIMIT,
    deadline_message,
    french_date,
    recap_message,
    render,
    review_message,
    stale_message,
    waiting,
    who,
)
from app.core.models import ProjectInfo, SyncStatus
from app.core.reminders import Due
from app.core.snapshot import RawState, build_snapshot
from tests import factories

PARIS = ZoneInfo("Europe/Paris")
BASE = "https://carnet.test"
NOW = datetime(2026, 11, 30, 9, 5, tzinfo=PARIS).astimezone(UTC)  # lundi 30 novembre, 9 h 05 à Paris
FALLBACK = ProjectInfo(name="Jeu", path="groupe/jeu", web_url=factories.PROJECT_URL, default_branch="main")
CDST = factories.milestone(7, "Remise du CdST")
LINKS = {"arthur.jeaugey": "1001", "theo.wu": "1002"}  # Louis n'est pas relié


def snap(raw: RawState, config=None):
    status = SyncStatus(mode="polling", ok=True, last_success_at=NOW, last_error=None, last_webhook_at=None)
    return build_snapshot(
        raw, config or factories.config(), now=NOW, version=1, sync=status, project_fallback=FALLBACK
    )


def raw_state() -> RawState:
    return RawState(
        project=factories.project(),
        members=[
            factories.user("arthur.jeaugey"),
            factories.user("theo.wu", user_id=2),
            factories.user("louis.landanger", user_id=3),
        ],
        milestones=[CDST],
        issues={
            1: factories.issue(1, labels=["À faire"], state="closed", updated_days_ago=1, title="Plan",
                               assignees=["arthur.jeaugey"], milestone=CDST),
            2: factories.issue(2, labels=["À faire"], state="closed", updated_days_ago=30, title="Vieille"),
            3: factories.issue(3, labels=["En cours"], assignees=["theo.wu"], updated_days_ago=40,
                               title="Menu *principal*", milestone=CDST),
            4: factories.issue(4, labels=["En cours"], assignees=["arthur.jeaugey", "louis.landanger"],
                               updated_days_ago=0.1, title="Poursuite"),
            5: factories.issue(5, labels=["À faire"], title="Sons de pas", milestone=CDST),
            6: factories.issue(6, labels=["Idée"], title="Mode photo"),
            8: factories.issue(8, labels=["À faire"], assignees=["theo.wu"], title="Réservée"),
        },
        merge_requests={
            7: factories.merge_request(7, reviewers=["louis.landanger", "arthur.jeaugey"],
                                       created_hours_ago=300, title="Chemins du prof"),
            9: factories.merge_request(9, author="louis.landanger", created_hours_ago=200,
                                       title="Sans relecteur"),
        },
        mr_approvals={7: []},
        mr_closes={7: [4]},
    )  # fmt: skip


# --- outils -------------------------------------------------------------------------------------


def test_dates_et_durees():
    assert french_date(date(2026, 12, 7)) == "7 décembre"
    assert french_date(date(2027, 3, 1), year=True) == "1er mars 2027"
    assert french_date(date(2026, 11, 30), weekday=True) == "lundi 30 novembre"
    assert (waiting(30), waiting(47), waiting(48), waiting(100)) == ("30 h", "47 h", "2 j", "4 j")


def test_qui_interpeller():
    first = {"arthur.jeaugey": "Arthur", "theo.wu": "Théo", "louis.landanger": "Louis"}.get
    assert who(["arthur.jeaugey"], LINKS, first) == "<@1001>"
    assert who(["louis.landanger", "theo.wu"], LINKS, first) == "Louis et <@1002>"
    assert who([], LINKS, first) == ""


# --- récap --------------------------------------------------------------------------------------


def test_recap_de_la_semaine():
    message = recap_message(snap(raw_state()), factories.config(), now=NOW, base_url=BASE)
    assert message.text is None and message.mentions == ()
    assert message.link == ("Ouvrir le point hebdo", f"{BASE}/point")
    card = message.card
    assert card is not None
    assert (card.header, card.title) == ("Récap de la semaine", "Semaine du 30 novembre")
    assert card.url == f"{BASE}/point"
    text = card.description or ""
    assert "**Fait depuis sept jours** (1)\n• [#1](https://carnet.test/tableau?t=1) Plan — Arthur" in text
    assert "Vieille" not in text  # fermée il y a un mois
    assert "**En cours** (2)" in text
    # La tâche qui dort passe en premier ; la mise en forme du titre est neutralisée.
    assert (
        "• [#3](https://carnet.test/tableau?t=3) Menu \\*principal\\* — Théo · sans activité depuis 42 j"
        in text
    )
    assert "Poursuite — Arthur et Louis · relecture de !7 en retard (15 j)" in text
    assert text.index("#3") < text.index("#4")
    assert (
        "**Prochaine échéance**\n**Remise du CdST**, semaine du 7 décembre (J-7) : "
        "2 tâches restantes sur 3, dont 1 en cours." in text
    )
    assert "**À décider, à prendre**\n1 idée à trier · 1 tâche à prendre." in text
    assert "**Sans tâche en cours**" not in text  # les trois membres ont une tâche en cours


def test_recap_d_un_projet_vide():
    raw = RawState(project=factories.project(), members=[factories.user("arthur.jeaugey")])
    text = recap_message(snap(raw), factories.config(), now=NOW, base_url=BASE).card.description
    assert "**Fait depuis sept jours** (0)\nRien de fermé cette semaine." in text
    assert "**En cours** (0)\nPersonne n'a de tâche en cours." in text
    assert "**Remise du CdST**, semaine du 7 décembre (J-7) : pas encore de jalon dans GitLab." in text
    assert "0 idée à trier · 0 tâche à prendre." in text
    assert "**Sans tâche en cours**\nArthur, Théo, Louis" in text


def test_recap_long_reste_sous_la_limite_de_discord():
    raw = raw_state()
    for iid in range(100, 140):
        raw.issues[iid] = factories.issue(iid, labels=["En cours"], assignees=["theo.wu"], title="x" * 200)
    text = recap_message(snap(raw), factories.config(), now=NOW, base_url=BASE).card.description
    assert len(text) <= 4096 and "… et 34 autres" in text


# --- rappel d'échéance --------------------------------------------------------------------------


def test_rappel_d_echeance_avec_jalon():
    item = Due(kind="deadline", key="deadline:cdst:J-7", deadline="cdst", threshold=7, days_left=7)
    message = deadline_message(item, snap(raw_state()), factories.config(), base_url=BASE)
    card = message.card
    assert card is not None and message.mentions == ()
    assert (card.header, card.title) == ("Rappel d'échéance", "J-7 · Remise du CdST")
    assert card.color == COLOR_DEADLINE
    assert message.link == ("Voir l'échéance", f"{BASE}/echeances")
    text = card.description or ""
    assert text.startswith("Semaine du 7 décembre 2026.\n\nJalon : 1 tâche fermée sur 3, 1 en cours.")
    # Ce qu'il reste : la tâche en cours d'abord, puis celle à faire.
    assert "**Il reste**\n• [#3]" in text and text.index("#3") < text.index("#5")
    assert "#1]" not in text  # fermée


def test_rappel_d_echeance_sans_jalon_et_urgent():
    raw = RawState(project=factories.project())
    item = Due(kind="deadline", key="deadline:cdst:J-1", deadline="cdst", threshold=1, days_left=0)
    card = deadline_message(item, snap(raw), factories.config(), base_url=BASE).card
    assert card is not None
    assert (card.title, card.color) == ("Cette semaine · Remise du CdST", COLOR_URGENT)
    assert "Pas encore de jalon dans GitLab pour cette échéance" in (card.description or "")


def test_rappel_d_echeance_a_date_exacte_et_jalon_termine():
    config = factories.config(
        echeances=[
            {
                "cle": "cdst",
                "titre": "Remise du CdST",
                "semaine_du": "2026-12-07",
                "date_exacte": "2026-12-10",
            }
        ]
    )
    raw = RawState(
        project=factories.project(),
        milestones=[CDST],
        issues={1: factories.issue(1, state="closed", milestone=CDST)},
    )
    item = Due(kind="deadline", key="deadline:cdst:J-7", deadline="cdst", threshold=7, days_left=7)
    text = deadline_message(item, snap(raw, config), config, base_url=BASE).card.description
    assert text.startswith("Le jeudi 10 décembre 2026.")
    assert "Tout ce qui était prévu pour ce jalon est fermé." in text


# --- relances -----------------------------------------------------------------------------------


def test_relance_de_relecture_ne_mentionne_que_les_comptes_relies():
    item = Due(kind="review", key="review:7", also=("review:9",), items=(7, 9))
    message = review_message(item, snap(raw_state()), factories.config(), links=LINKS)
    assert message.card is None and message.link is None
    lines = (message.text or "").split("\n")
    assert lines[0] == "**Relectures en attente depuis plus de 48 h**"
    assert lines[1] == (
        "• [!7](https://gitlab.example/groupe/jeu/-/merge_requests/7) Chemins du prof — ouverte par Théo, "
        "en attente depuis 15 j. Relecture attendue de Louis et <@1001>."
    )
    # Sans relecteur désigné, c'est l'auteur qu'on interpelle ; Louis n'est pas relié, il est nommé.
    assert lines[2].endswith("Aucun relecteur désigné : Louis, demande une relecture.")
    assert message.mentions == ("1001",)


def test_un_relecteur_qui_a_approuve_n_est_plus_relance():
    raw = raw_state()
    raw.mr_approvals = {7: ["theo.wu"]}  # l'auteur s'est approuvé lui-même : la relecture reste attendue
    raw.merge_requests[7] = factories.merge_request(
        7, reviewers=["theo.wu", "arthur.jeaugey"], created_hours_ago=300
    )
    item = Due(kind="review", key="review:7", items=(7,))
    message = review_message(item, snap(raw), factories.config(), links=LINKS)
    assert "Relecture attendue de <@1001>." in (message.text or "")
    assert message.mentions == ("1001",)


def test_relance_des_taches_dormantes():
    raw = raw_state()
    raw.issues[10] = factories.issue(10, labels=["En cours"], updated_days_ago=60, title="Orpheline")
    item = Due(kind="stale", key="stale:10", also=("stale:3",), items=(10, 3, 999))
    message = stale_message(item, snap(raw), factories.config(), links=LINKS, base_url=BASE)
    lines = (message.text or "").split("\n")
    assert lines[0] == "**Tâches en cours sans activité**"
    assert lines[1] == (
        "• [#10](https://carnet.test/tableau?t=10) Orpheline — rien depuis 62 jours. Personne n'est dessus."
    )
    assert lines[2].endswith("rien depuis 42 jours. <@1002>, toujours dessus ?")
    assert lines[3].startswith("Un commentaire ou un commit suffit")
    assert len(lines) == 4  # l'issue 999, disparue entre-temps, est ignorée
    assert message.mentions == ("1002",)


def test_un_message_de_relance_reste_sous_la_limite_de_discord():
    raw = raw_state()
    iids = list(range(100, 130))
    for iid in iids:
        raw.issues[iid] = factories.issue(
            iid, labels=["En cours"], assignees=["theo.wu"], updated_days_ago=50, title="t" * 250
        )
    item = Due(kind="stale", key="stale:100", items=tuple(iids))
    message = stale_message(item, snap(raw), factories.config(), links=LINKS, base_url=BASE)
    assert len(message.text or "") <= CONTENT_LIMIT
    assert "… et 22 autres tâches" in (message.text or "")
    assert message.mentions == ("1002",)  # une seule fois


def test_render_choisit_le_bon_message():
    snapshot, config = snap(raw_state()), factories.config()
    common = {"now": NOW, "links": LINKS, "base_url": BASE + "/"}
    recap = render(Due(kind="recap", key="recap:2026-W49"), snapshot, config, **common)
    assert recap.card is not None and recap.card.url == f"{BASE}/point"
    stale = render(Due(kind="stale", key="stale:3", items=(3,)), snapshot, config, **common)
    assert "https://carnet.test/tableau?t=3" in (stale.text or "")
    review = render(Due(kind="review", key="review:7", items=(7,)), snapshot, config, **common)
    assert review.text is not None
    deadline = render(
        Due(kind="deadline", key="deadline:cdst:J-7", deadline="cdst", threshold=7, days_left=7),
        snapshot,
        config,
        **common,
    )
    assert deadline.card is not None and deadline.card.header == "Rappel d'échéance"
