"""Règles des automatisations : ce qui est dû, à quel moment, et ce qui ne doit jamais être renvoyé."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.models import ProjectInfo, SyncStatus
from app.core.reminders import (
    Due,
    channel_name,
    countdown,
    deadline_key,
    due,
    label_of,
    pass_key,
    recap_key,
    review_key,
    stale_key,
    upcoming,
)
from app.core.snapshot import RawState, build_snapshot
from tests import factories

PARIS = ZoneInfo("Europe/Paris")
FALLBACK = ProjectInfo(name="Jeu", path="groupe/jeu", web_url=factories.PROJECT_URL, default_branch="main")


def paris(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    """Instant donné à l'heure de Paris, rendu en UTC comme l'horloge du serveur."""
    return datetime(year, month, day, hour, minute, tzinfo=PARIS).astimezone(UTC)


def snap(now: datetime, raw: RawState | None = None, config=None, *, read: datetime | str | None = "now"):
    """Instantané à `now` ; `read` est l'heure de la dernière lecture réussie de GitLab."""
    last = now if read == "now" else read
    status = SyncStatus(mode="polling", ok=True, last_success_at=last, last_error=None, last_webhook_at=None)
    return build_snapshot(
        raw or RawState(project=factories.project()),
        config or factories.config(),
        now=now,
        version=1,
        sync=status,
        project_fallback=FALLBACK,
    )


def plan(now: datetime, sent=None, raw=None, config=None, **kwargs) -> list[Due]:
    config = config or factories.config()
    return due(snap(now, raw, config, **kwargs), config, now=now, sent=sent or {})


def kinds(items: list[Due]) -> list[str]:
    return [item.kind for item in items if item.kind != "pass"]


def busy_raw() -> RawState:
    """Une merge request qui attend depuis trop longtemps et une tâche en cours qui dort."""
    return RawState(
        project=factories.project(),
        members=[factories.user("arthur.jeaugey"), factories.user("theo.wu", user_id=2)],
        issues={
            3: factories.issue(3, labels=["En cours"], assignees=["theo.wu"], updated_days_ago=40),
            4: factories.issue(4, labels=["En cours"], assignees=["arthur.jeaugey"], updated_days_ago=1),
            5: factories.issue(5, labels=["À faire"], updated_days_ago=60),
        },
        merge_requests={
            7: factories.merge_request(7, reviewers=["arthur.jeaugey"], created_hours_ago=300),
            8: factories.merge_request(8, created_hours_ago=1, draft=True),  # un brouillon n'attend rien
        },
    )


# --- clés ----------------------------------------------------------------------------------------


def test_les_cles():
    assert recap_key(date(2026, 11, 30)) == "recap:2026-W49"
    assert recap_key(date(2027, 1, 3)) == "recap:2026-W53"  # semaine ISO à cheval sur deux années
    assert recap_key(date(2027, 1, 4)) == "recap:2027-W01"
    assert deadline_key("cdst", 7) == "deadline:cdst:J-7"
    assert (review_key(7), stale_key(3)) == ("review:7", "stale:3")
    assert pass_key(date(2026, 11, 30)) == "nudges:2026-11-30"


# --- récap ---------------------------------------------------------------------------------------


def test_le_recap_part_le_lundi_a_partir_de_9_h():
    assert "recap" not in kinds(plan(paris(2026, 11, 30, 8, 59)))
    items = plan(paris(2026, 11, 30, 9, 0))
    assert items[0] == Due(kind="recap", key="recap:2026-W49")


def test_le_recap_est_rattrape_le_jour_meme_seulement():
    # Serveur redémarré à 11 h le lundi : le récap part. Le mardi, il est abandonné.
    assert kinds(plan(paris(2026, 11, 30, 11, 0)))[0] == "recap"
    assert kinds(plan(paris(2026, 11, 30, 23, 59)))[0] == "recap"
    assert "recap" not in kinds(plan(paris(2026, 12, 1, 9, 0)))
    assert "recap" not in kinds(plan(paris(2026, 11, 29, 12, 0)))  # dimanche


def test_le_recap_deja_envoye_ne_repart_pas_apres_un_redemarrage():
    sent = {"recap:2026-W49": paris(2026, 11, 30, 9, 0)}
    assert "recap" not in kinds(plan(paris(2026, 11, 30, 9, 1), sent))
    # La semaine suivante, il repart.
    assert kinds(plan(paris(2026, 12, 7, 9, 0), sent))[0] == "recap"


def test_le_jour_et_l_heure_du_recap_se_reglent():
    config = factories.config(automatisations={"recap_jour": "Vendredi", "recap_heure": "17:30"})
    assert "recap" not in kinds(plan(paris(2026, 11, 27, 17, 29), config=config))
    assert "recap" in kinds(plan(paris(2026, 11, 27, 17, 30), config=config))
    assert "recap" not in kinds(plan(paris(2026, 11, 30, 18, 0), config=config))


# --- changement d'heure et minuit -----------------------------------------------------------------


def test_changement_d_heure_de_printemps():
    # Dimanche 28 mars 2027 : passage à l'heure d'été. Le lundi, 9 h à Paris vaut 7 h UTC.
    assert "recap" not in kinds(plan(datetime(2027, 3, 29, 6, 59, tzinfo=UTC)))
    assert "recap" in kinds(plan(datetime(2027, 3, 29, 7, 0, tzinfo=UTC)))


def test_changement_d_heure_d_automne():
    # Dimanche 25 octobre 2026 : retour à l'heure d'hiver. Le lundi, 9 h à Paris vaut 8 h UTC.
    assert "recap" not in kinds(plan(datetime(2026, 10, 26, 7, 59, tzinfo=UTC)))
    assert "recap" in kinds(plan(datetime(2026, 10, 26, 8, 0, tzinfo=UTC)))


def test_le_jour_du_changement_d_heure_lui_meme():
    config = factories.config(automatisations={"recap_jour": "dimanche"})
    assert "recap" not in kinds(plan(datetime(2027, 3, 28, 6, 59, tzinfo=UTC), config=config))
    assert "recap" in kinds(plan(datetime(2027, 3, 28, 7, 0, tzinfo=UTC), config=config))
    assert "recap" not in kinds(plan(datetime(2026, 10, 25, 7, 59, tzinfo=UTC), config=config))
    assert "recap" in kinds(plan(datetime(2026, 10, 25, 8, 0, tzinfo=UTC), config=config))


def test_le_jour_se_lit_a_l_heure_de_paris_autour_de_minuit():
    # 23 h 30 UTC le dimanche 29, c'est déjà lundi 30 à Paris : J-7 du CdST, mais avant 9 h.
    assert plan(datetime(2026, 11, 29, 23, 30, tzinfo=UTC)) == []
    # 22 h 30 UTC le lundi 30 : encore lundi à Paris (23 h 30), le rappel J-7 part.
    late = plan(datetime(2026, 11, 30, 22, 30, tzinfo=UTC))
    assert [(i.deadline, i.days_left) for i in late if i.kind == "deadline"] == [("cdst", 7)]
    # 23 h 30 UTC le lundi 30 : mardi à Paris, J-6, avant 9 h.
    assert "deadline" not in kinds(plan(datetime(2026, 11, 30, 23, 30, tzinfo=UTC)))


# --- rappels d'échéance ---------------------------------------------------------------------------


def deadlines(items: list[Due]) -> list[tuple[str | None, int | None, int | None]]:
    return [(i.deadline, i.threshold, i.days_left) for i in items if i.kind == "deadline"]


def test_rappel_le_jour_exact_du_seuil():
    assert deadlines(plan(paris(2026, 11, 30, 8, 59))) == []
    assert deadlines(plan(paris(2026, 11, 30, 9, 0))) == [("cdst", 7, 7)]
    assert deadlines(plan(paris(2026, 11, 23, 9, 0))) == [("cdst", 14, 14)]
    assert deadlines(plan(paris(2026, 12, 5, 9, 0))) == [("soutenance-1", 30, 30)]
    sent = {"deadline:soutenance-1:J-30": paris(2026, 12, 5, 9, 0)}
    assert deadlines(plan(paris(2026, 12, 6, 9, 0), sent)) == [("cdst", 1, 1)]
    # Sans cet envoi la veille, le J-30 de la soutenance serait rattrapé le lendemain, avec le J-1 du CdST.
    assert deadlines(plan(paris(2026, 12, 6, 9, 0))) == [("cdst", 1, 1), ("soutenance-1", 30, 29)]


def test_rappel_rattrape_le_lendemain_puis_plus_jamais():
    assert deadlines(plan(paris(2026, 12, 1, 9, 0))) == [("cdst", 7, 6)]  # jour exact manqué
    assert deadlines(plan(paris(2026, 12, 1, 8, 0))) == []  # pas avant l'heure
    assert deadlines(plan(paris(2026, 12, 2, 9, 0))) == []  # deux jours après : abandonné
    sent = {"deadline:cdst:J-7": paris(2026, 11, 30, 9, 0)}
    assert deadlines(plan(paris(2026, 12, 1, 9, 0), sent)) == []  # déjà parti la veille


def test_pas_de_rafale_au_premier_demarrage():
    # Premier lancement à J-10 du CdST et J-38 de la soutenance : aucun seuil n'est « rattrapé ».
    assert deadlines(plan(paris(2026, 11, 27, 14, 0))) == []
    # Premier lancement à J-5 : les seuils J-30, J-14 et J-7 sont tous dépassés, rien ne part.
    assert deadlines(plan(paris(2026, 12, 2, 14, 0))) == []


def test_le_lundi_de_l_echeance_et_les_echeances_passees():
    assert deadlines(plan(paris(2026, 12, 7, 9, 0))) == [("cdst", 1, 0)]  # J-1 manqué la veille
    sent = {"deadline:cdst:J-1": paris(2026, 12, 6, 9, 0)}
    assert deadlines(plan(paris(2026, 12, 7, 9, 0), sent)) == []
    # « groupes » (octobre) est passée : jamais de rappel, même sans rien d'envoyé.
    assert all(i.deadline != "groupes" for i in plan(paris(2026, 10, 27, 9, 0)))


def test_deux_seuils_dus_en_meme_temps_ne_donnent_qu_un_message():
    config = factories.config(automatisations={"rappels_jours": [2, 1, 30]})
    items = plan(paris(2026, 12, 6, 9, 0), config=config)
    (item,) = [i for i in items if i.deadline == "cdst"]
    assert (item.key, item.also, item.days_left) == ("deadline:cdst:J-1", ("deadline:cdst:J-2",), 1)
    assert item.keys == ("deadline:cdst:J-1", "deadline:cdst:J-2")


def test_une_date_exacte_remplace_le_lundi():
    config = factories.config(
        echeances=[{"cle": "oral", "titre": "Oral", "semaine_du": "2026-12-07", "date_exacte": "2026-12-10"}]
    )
    assert deadlines(plan(paris(2026, 12, 3, 9, 0), config=config)) == [("oral", 7, 7)]
    assert deadlines(plan(paris(2026, 11, 30, 9, 0), config=config)) == []


# --- relances ------------------------------------------------------------------------------------


def test_les_relances_partent_une_fois_par_jour_a_partir_de_10_h():
    assert plan(paris(2026, 12, 2, 9, 59), raw=busy_raw()) == []
    items = plan(paris(2026, 12, 2, 10, 0), raw=busy_raw())
    assert items == [
        Due(kind="review", key="review:7", items=(7,)),
        Due(kind="stale", key="stale:3", items=(3,)),
        Due(kind="pass", key="nudges:2026-12-02"),
    ]
    # Le passage du jour est noté : plus rien jusqu'au lendemain, même si une tâche s'endort entre-temps.
    sent = {"nudges:2026-12-02": paris(2026, 12, 2, 10, 0)}
    assert plan(paris(2026, 12, 2, 15, 0), sent, raw=busy_raw()) == []


def test_sans_rien_a_relancer_seul_le_passage_est_note():
    assert plan(paris(2026, 12, 2, 10, 0)) == [Due(kind="pass", key="nudges:2026-12-02")]


def test_une_relance_n_est_pas_repetee_trop_tot():
    monday = paris(2026, 11, 30, 10, 0)
    sent = {"review:7": monday, "stale:3": monday, "nudges:2026-11-30": monday, "deadline:cdst:J-7": monday}
    # Mardi : relecture relancée la veille (répétition tous les 2 jours), tâche relancée la veille (7 jours).
    assert kinds(plan(paris(2026, 12, 1, 10, 0), sent, raw=busy_raw())) == []
    # Mercredi : la relecture est relancée, pas encore la tâche.
    assert kinds(plan(paris(2026, 12, 2, 10, 0), sent, raw=busy_raw())) == ["review"]
    # Le lundi suivant : les deux (avec le récap et le rappel J-1… du lundi de l'échéance).
    items = plan(paris(2026, 12, 7, 10, 0), sent, raw=busy_raw())
    assert kinds(items) == ["recap", "deadline", "review", "stale"]


def test_plusieurs_elements_sont_groupes_les_plus_anciens_d_abord():
    raw = busy_raw()
    raw.issues[6] = factories.issue(6, labels=["En cours"], assignees=["theo.wu"], updated_days_ago=90)
    raw.merge_requests[9] = factories.merge_request(9, created_hours_ago=900)
    items = plan(paris(2026, 12, 2, 10, 0), raw=raw)
    assert items[0] == Due(kind="review", key="review:9", also=("review:7",), items=(9, 7))
    assert items[1] == Due(kind="stale", key="stale:6", also=("stale:3",), items=(6, 3))


def test_l_ordre_d_un_lundi_charge():
    items = plan(paris(2026, 11, 30, 10, 0), raw=busy_raw())
    assert [i.kind for i in items] == ["recap", "deadline", "review", "stale", "pass"]


# --- fraîcheur de l'instantané ---------------------------------------------------------------------


def test_rien_tant_que_gitlab_n_a_pas_ete_lu_ou_si_la_lecture_est_trop_ancienne():
    now = paris(2026, 11, 30, 10, 0)
    assert plan(now, raw=busy_raw(), read=None) == []
    assert plan(now, raw=busy_raw(), read=now - timedelta(minutes=16)) == []
    assert len(plan(now, raw=busy_raw(), read=now - timedelta(minutes=15))) == 5


# --- à venir et libellés ----------------------------------------------------------------------------


def test_a_venir():
    config = factories.config()
    items = upcoming(config, now=factories.NOW, sent={})  # vendredi 27 novembre, 14 h à Paris
    assert [(i.kind, i.label, i.at) for i in items] == [
        ("recap", "Récap du lundi", paris(2026, 11, 30, 9)),
        ("deadline", "Rappel J-7 · Remise du CdST", paris(2026, 11, 30, 9)),
        ("deadline", "Rappel J-30 · Première soutenance", paris(2026, 12, 5, 9)),
        ("deadline", "Rappel J-1 · Remise du CdST", paris(2026, 12, 6, 9)),
        ("deadline", "Rappel J-14 · Première soutenance", paris(2026, 12, 21, 9)),
        ("deadline", "Rappel J-7 · Première soutenance", paris(2026, 12, 28, 9)),
    ]
    assert {i.channel for i in items} == {"annonces-projet"}
    assert all(i.at.tzinfo is not None and i.at.utcoffset() == timedelta(0) for i in items)


def test_a_venir_tient_compte_de_ce_qui_est_parti():
    config = factories.config()
    monday = paris(2026, 11, 30, 9, 30)
    assert upcoming(config, now=monday, sent={})[0].at == paris(2026, 11, 30, 9)  # pas encore parti
    sent = {"recap:2026-W49": monday, "deadline:cdst:J-7": monday}
    items = upcoming(config, now=monday, sent=sent)
    assert [(i.label, i.at) for i in items][:2] == [
        ("Rappel J-30 · Première soutenance", paris(2026, 12, 5, 9)),
        ("Rappel J-1 · Remise du CdST", paris(2026, 12, 6, 9)),
    ]
    assert ("Récap du lundi", paris(2026, 12, 7, 9)) in [(i.label, i.at) for i in items]


def test_a_venir_suit_le_changement_d_heure():
    config = factories.config(echeances=[])
    before = upcoming(config, now=datetime(2027, 3, 26, 12, 0, tzinfo=UTC), sent={})
    assert before[0].at == datetime(2027, 3, 29, 7, 0, tzinfo=UTC)  # 9 h, heure d'été
    after = upcoming(config, now=datetime(2026, 10, 23, 12, 0, tzinfo=UTC), sent={})
    assert after[0].at == datetime(2026, 10, 26, 8, 0, tzinfo=UTC)  # 9 h, heure d'hiver


def test_libelles_et_salons():
    config = factories.config()
    assert label_of(Due(kind="recap", key="recap:2026-W49"), config) == "Récap du lundi"
    item = Due(kind="deadline", key="deadline:cdst:J-7", deadline="cdst", threshold=7, days_left=6)
    assert label_of(item, config) == "Rappel J-6 · Remise du CdST"
    item = Due(kind="deadline", key="deadline:cdst:J-1", deadline="cdst", threshold=1, days_left=0)
    assert label_of(item, config) == "Rappel de la semaine · Remise du CdST"
    assert label_of(Due(kind="review", key="review:7", items=(7,)), config) == "Relance de relecture · !7"
    many = Due(kind="stale", key="stale:1", items=(1, 2, 3, 4, 5))
    assert label_of(many, config) == "Relance de tâches dormantes · #1, #2, #3, #4…"
    assert label_of(Due(kind="stale", key="stale:3", items=(3,)), config) == "Relance de tâche dormante · #3"
    assert (countdown(7), countdown(0), countdown(-2)) == ("J-7", "cette semaine", "cette semaine")
    assert [channel_name(key, config) for key in ("board", "code", "announcements")] == [
        "tableau",
        "code",
        "annonces-projet",
    ]
