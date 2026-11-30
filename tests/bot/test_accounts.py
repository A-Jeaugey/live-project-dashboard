"""Comptes Discord ↔ GitLab : résolution par pseudo et règles de /lier."""

from __future__ import annotations

from app.bot.accounts import DiscordUser, link_refusal, member_account, resolve_links
from app.config import MemberConfig

MEMBERS = [
    MemberConfig(prenom="Arthur", gitlab="arthur.jeaugey", discord="para_bellum._"),
    MemberConfig(prenom="Théo", gitlab="theo.wu", discord="@Layxq"),
    MemberConfig(prenom="Louis", gitlab="louis.landanger", discord="heisenberg4576"),
    MemberConfig(prenom="Eliott", gitlab="eliott.damagnez"),
]


def test_resolution_par_nom_d_utilisateur_sans_casse():
    users = [
        DiscordUser("10", "Para_Bellum._"),
        DiscordUser("11", "layxq"),
        DiscordUser("12", "quelqu.un"),
        DiscordUser("13", "heisenberg4576", bot=True),  # un bot ne compte pas
    ]
    assert resolve_links(MEMBERS, users, manual={}) == {"10": "arthur.jeaugey", "11": "theo.wu"}


def test_les_liens_manuels_l_emportent():
    users = [DiscordUser("10", "para_bellum._"), DiscordUser("11", "layxq")]
    # Arthur s'est relié depuis un autre compte, et le compte 11 est relié à Louis à la main.
    manual = {"99": "arthur.jeaugey", "11": "louis.landanger"}
    assert resolve_links(MEMBERS, users, manual) == {}


def test_pseudo_ambigu_ignore():
    users = [DiscordUser("10", "layxq"), DiscordUser("20", "LAYXQ")]
    assert resolve_links(MEMBERS, users, manual={}) == {}


def test_compte_d_un_membre_par_compte_ou_prenom():
    assert member_account(MEMBERS, "Theo.Wu") == "theo.wu"
    assert member_account(MEMBERS, "@eliott.damagnez") == "eliott.damagnez"
    assert member_account(MEMBERS, "théo") == "theo.wu"
    assert member_account(MEMBERS, "intrus") is None


def test_regles_de_lier():
    links = {"10": "arthur.jeaugey"}
    assert link_refusal("30", "eliott.damagnez", MEMBERS, links) is None
    assert link_refusal("10", "arthur.jeaugey", MEMBERS, links) is None  # se relier à nouveau : sans effet
    assert "pas un compte GitLab du projet" in (link_refusal("30", "intrus", MEMBERS, links) or "")
    assert "déjà relié à un autre compte Discord" in (
        link_refusal("30", "arthur.jeaugey", MEMBERS, links) or ""
    )
