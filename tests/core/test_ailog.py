"""Parseur du registre d'usage de l'IA : lignes valides, lignes à corriger, liens, commits marqués."""

from __future__ import annotations

from datetime import date

import pytest

from app.core.ailog import (
    EXPECTED_COLUMNS,
    LEGACY_COLUMNS,
    MAX_STATEMENT,
    ROOT_MODULE,
    RegistryError,
    clean_statement,
    is_pending,
    is_registry_branch,
    marked_commits,
    parse_ai_log,
    parse_files,
    proposals_from,
    registry_branch,
    registry_commit_message,
    registry_mr_description,
    registry_title,
    replace_checked,
    resolve_link,
    split_row,
)
from tests import factories

WEB = "https://gitlab.example/groupe/jeu"
# La plupart des tests lisent l'ancien format à huit colonnes, qui doit rester lisible ; le format actuel,
# à neuf colonnes, a ses tests plus bas.
HEADER = "| " + " | ".join(LEGACY_COLUMNS) + " |\n|---|---|---|---|---|---|---|---|\n"
NEW_HEADER = "| " + " | ".join(EXPECTED_COLUMNS) + " |\n|---|---|---|---|---|---|---|---|---|\n"


def row(
    day="2026-11-20",
    human="Arthur",
    tool="Claude Code",
    level="N3",
    files="`src/player.py`",
    did="Déplacements du joueur",
    checked="Relu et testé",
    journal="[2026-11-20-joueur](journal/2026-11-20-joueur.md)",
) -> str:
    return f"| {day} | {human} | {tool} | {level} | {files} | {did} | {checked} | {journal} |\n"


def parse(text: str):
    return parse_ai_log(
        text,
        members=factories.config().members,
        log_path="docs/ai/AI_LOG.md",
        project_web_url=WEB,
        ref="main",
    )


# --- lignes valides -----------------------------------------------------------------------------


def test_une_ligne_valide_est_lue_en_entier():
    sessions, problems = parse("# Registre\n\nUn peu de texte.\n\n" + HEADER + row())
    assert problems == []
    (session,) = sessions
    assert session.line == 7
    assert session.date == date(2026, 11, 20)
    assert (session.humans, session.members) == (["Arthur"], ["arthur.jeaugey"])
    assert (session.tool, session.level) == ("Claude Code", "N3")
    assert (session.files, session.modules) == (["src/player.py"], ["src"])
    assert (session.did, session.checked) == ("Déplacements du joueur", "Relu et testé")
    assert session.journal is not None
    assert session.journal.label == "2026-11-20-joueur"
    assert session.journal.url == f"{WEB}/-/blob/main/docs/ai/journal/2026-11-20-joueur.md"
    assert session.model_dump(mode="json")["date"] == "2026-11-20"


def test_le_registre_de_ce_repo_se_lit_sans_probleme():
    from pathlib import Path

    text = Path(__file__).resolve().parents[2].joinpath("docs/ai/AI_LOG.md").read_text(encoding="utf-8")
    sessions, problems = parse(text)
    assert problems == []
    assert len(sessions) >= 6 and {s.level for s in sessions} == {"N3"}


def test_le_texte_et_les_autres_tableaux_sont_ignores():
    text = (
        "| Niveau | Sens |\n|---|---|\n| N1 | conseil |\n| N2 | co-écriture |\n\n"
        "Texte avec une barre | au milieu.\n\n" + HEADER + row() + "\nFin.\n"
    )
    sessions, problems = parse(text)
    assert (len(sessions), problems) == (1, [])


def test_un_tableau_sans_en_tete_est_lu_quand_meme():
    sessions, problems = parse(row() + row(day="2026-11-21"))
    assert ([s.date.day for s in sessions], problems) == ([20, 21], [])


def test_les_barres_echappees_ou_entre_accents_graves_restent_dans_la_cellule():
    assert split_row(r"| a \| b | `x | y` | c |") == ["a | b", "`x | y`", "c"]
    sessions, problems = parse(HEADER + row(did=r"Choix A \| B", files="`a|b.py`"))
    assert problems == []
    assert (sessions[0].did, sessions[0].files) == ("Choix A | B", ["a|b.py"])


def test_le_niveau_accepte_un_commentaire_et_la_mise_en_forme():
    sessions, problems = parse(
        HEADER + row(level="N1 (conseil)") + row(level="**N2**") + row(level="n4 — asset")
    )
    assert problems == []
    assert [s.level for s in sessions] == ["N1", "N2", "N4"]


def test_la_date_a_la_francaise_est_acceptee():
    sessions, _ = parse(HEADER + row(day="05/12/2026"))
    assert sessions[0].date == date(2026, 12, 5)


def test_plusieurs_humains_et_reconnaissance_des_membres():
    sessions, _ = parse(
        HEADER
        + row(human="Arthur et Theo")
        + row(human="louis.landanger, Camille & Arthur")
        + row(human="@theo.wu / Arthur")
    )
    assert sessions[0].humans == ["Arthur", "Theo"]
    assert sessions[0].members == ["arthur.jeaugey", "theo.wu"]  # « Theo » sans accent est reconnu
    assert sessions[1].humans == ["louis.landanger", "Camille", "Arthur"]
    assert sessions[1].members == ["louis.landanger", "arthur.jeaugey"]
    assert sessions[2].members == ["theo.wu", "arthur.jeaugey"]


def test_fichiers_et_modules():
    files, modules = parse_files(
        "`src/ai/poursuite.py`, `src/` (grille, chemins), `assets/sons/pas.ogg` ; `README.md`, "
        "`.gitignore`, `Makefile`, tests, maquette du couloir"
    )
    assert files == [
        "src/ai/poursuite.py",
        "src/ (grille, chemins)",
        "assets/sons/pas.ogg",
        "README.md",
        ".gitignore",
        "Makefile",
        "tests",
        "maquette du couloir",
    ]
    assert modules == ["src", "assets", ROOT_MODULE, "tests"]


# --- journal ------------------------------------------------------------------------------------


def link(target: str) -> str | None:
    return resolve_link(target, log_path="docs/ai/AI_LOG.md", project_web_url=WEB, ref="main")


def test_les_liens_du_journal():
    assert link("journal/a.md") == f"{WEB}/-/blob/main/docs/ai/journal/a.md"
    assert link("./journal/a.md#resume") == f"{WEB}/-/blob/main/docs/ai/journal/a.md#resume"
    assert link("../ETAT.md") == f"{WEB}/-/blob/main/docs/ETAT.md"
    assert link("/docs/x y.md") == f"{WEB}/-/blob/main/docs/x%20y.md"
    assert link("https://exemple.org/journal") == "https://exemple.org/journal"
    assert link("javascript:alert(1)") is None
    assert link("mailto:a@b.fr") is None
    assert link("//exemple.org/x") is None
    assert link("../../../etc/passwd") is None  # sort du dépôt
    assert link("") is None


def test_la_branche_est_encodee_dans_le_lien():
    url = resolve_link("j.md", log_path="AI_LOG.md", project_web_url=WEB + "/", ref="feat/x")
    assert url == f"{WEB}/-/blob/feat%2Fx/j.md"


def test_journal_absent_ou_en_texte():
    sessions, problems = parse(
        HEADER
        + row(journal="—")
        + row(journal="")
        + row(journal="voir le cahier")
        + row(journal="[x](ftp://a/b)")
    )
    assert problems == []
    assert sessions[0].journal is None and sessions[1].journal is None
    assert sessions[2].journal is not None and sessions[2].journal.model_dump() == {
        "label": "voir le cahier",
        "url": None,
    }
    assert sessions[3].journal is not None and sessions[3].journal.model_dump() == {"label": "x", "url": None}


# --- lignes à corriger --------------------------------------------------------------------------


def test_les_lignes_mal_formees_sont_signalees_sans_bloquer_les_autres():
    text = (
        HEADER
        + row()
        + "| 2026-11-21 | Théo | Copilot | N2 | `src/a.py` | Complétion |\n"
        + row(day="hier")
        + row(level="N5")
        + row(level="")
        + row(human="  ")
        + row(day="2026-13-45")
        + row(day="2026-11-25")
    )
    sessions, problems = parse(text)
    assert [s.date.day for s in sessions] == [20, 25]
    assert [(p.line, p.reason) for p in problems] == [
        (4, "6 colonnes au lieu de 8"),
        (5, "date illisible : « hier » (attendu : AAAA-MM-JJ)"),
        (6, "niveau inconnu : « N5 » (attendu : N1 à N4)"),
        (7, "colonne « Niveau » vide"),
        (8, "colonne « Humain » vide"),
        (9, "date illisible : « 2026-13-45 » (attendu : AAAA-MM-JJ)"),
    ]
    assert problems[0].text.startswith("| 2026-11-21 | Théo")


def test_le_texte_d_un_probleme_est_coupe():
    _, problems = parse(HEADER + row(day="?", did="x" * 500))
    assert len(problems[0].text) == 300 and problems[0].text.endswith("…")


def test_un_fichier_vide_ou_sans_tableau_ne_donne_rien():
    assert parse("") == ([], [])
    assert parse("# Registre\n\nRien pour l'instant.\n") == ([], [])
    assert parse(HEADER) == ([], [])


# --- commits marqués ----------------------------------------------------------------------------


def commit(sha: str, title: str, days_ago: float, name="Arthur Jeaugey", email="arthur.jeaugey@epita.fr"):
    return {
        "id": sha,
        "title": title,
        "author_name": name,
        "author_email": email,
        "committed_date": factories.ago(days=days_ago),
        "web_url": f"{WEB}/-/commit/{sha}",
    }


def test_les_commits_marques_sont_filtres_et_tries():
    members = [factories.user("arthur.jeaugey", "Arthur Jeaugey"), factories.user("theo.wu", "Théo Wu", 2)]
    commits = [
        commit("a" * 40, "Corrige la grille", 1),
        commit("b" * 40, "[IA] Grille de navigation", 3, name="Théo Wu", email="theo@exemple.org"),
        commit("c" * 40, "[ia] feat: sons de pas", 2, name="Inconnu", email="quelqu.un@exemple.org"),
        commit("d" * 40, "[IA] menu", 0.5, name="arthur", email="arthur.jeaugey@epita.fr"),
        {"id": "e" * 40, "title": "[IA] sans date"},
    ]
    found = marked_commits(commits, "[IA]", members, project_web_url=WEB)
    assert [(c.sha[0], c.author) for c in found] == [("d", "arthur.jeaugey"), ("c", None), ("b", "theo.wu")]
    assert found[0].web_url == f"{WEB}/-/commit/{'d' * 40}"
    assert marked_commits(commits, "", members) == []


# --- compléter la colonne « vérifié » ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("cell", "expected"),
    [
        ("", True),
        ("À compléter", True),
        ("Plan validé. Relecture du contenu : à compléter par Arthur", True),
        ("A COMPLETER après relecture", True),
        ("Relu et testé", False),
        ("Arthur a complété le plan", False),
    ],
)
def test_une_cellule_attend_ou_non_la_personne(cell, expected):
    assert is_pending(cell) is expected


def test_la_declaration_est_remise_sur_une_ligne():
    assert clean_statement("  J'ai relu `loader.py`\n et lancé   les tests. ") == (
        "J'ai relu `loader.py` et lancé les tests."
    )


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("   ", "vide"),
        ("x" * (MAX_STATEMENT + 1), "dépasse"),
        ("relu | testé", "barre verticale"),
        ("relu `loader.py", "accent grave"),
        ("Relecture : à compléter par Arthur", "à compléter"),
    ],
)
def test_une_declaration_qui_casserait_le_tableau_est_refusee(text, reason):
    with pytest.raises(RegistryError) as error:
        clean_statement(text)
    assert reason in error.value.detail


REGISTRY = (
    "# Registre\n\n"
    + HEADER
    + row(checked="Plan validé. Relecture du contenu : à compléter par Arthur", journal="—")
    + row(day="2026-11-21", human="Théo", did="Menu `a|b`", checked="À compléter", journal="—")
    + "\nTexte après le tableau.\n"
)


def test_seule_la_cellule_visee_change():
    updated = replace_checked(
        REGISTRY,
        line=5,
        expected="Plan validé. Relecture du contenu : à compléter par Arthur",
        statement="J'ai relu `loader.py` et lancé les tests.",
    )
    before, after = REGISTRY.splitlines(keepends=True), updated.splitlines(keepends=True)
    assert [i for i, (a, b) in enumerate(zip(before, after, strict=True), start=1) if a != b] == [5]
    assert split_row(after[4])[6] == "J'ai relu `loader.py` et lancé les tests."
    # Les autres cellules de la ligne sont rendues au caractère près.
    assert split_row(after[4])[:6] == split_row(before[4])[:6]
    assert split_row(after[4])[7] == "—"
    sessions, problems = parse_ai_log(updated)
    assert problems == [] and len(sessions) == 2


def test_une_barre_verticale_entre_accents_graves_ne_decale_pas_les_colonnes():
    updated = replace_checked(REGISTRY, line=6, expected="À compléter", statement="Relu.")
    cells = split_row(updated.splitlines()[5])
    assert (cells[5], cells[6], cells[7]) == ("Menu `a|b`", "Relu.", "—")


def test_les_fins_de_ligne_et_l_indentation_sont_gardees():
    first = "| a | b | c | d | e | f | à compléter | h |\r\n"
    text = first + "  | 1 | 2 | 3 | 4 | 5 | 6 | à compléter | 8 |\r\n"
    updated = replace_checked(text, line=2, expected="à  compléter", statement="Relu.")
    assert updated == first + "  | 1 | 2 | 3 | 4 | 5 | 6 | Relu. | 8 |\r\n"


@pytest.mark.parametrize(
    ("line", "expected", "reason"),
    [
        (5, "Autre chose", "a changé"),
        (99, "À compléter", "n'existe plus"),
        (1, "À compléter", "nombre de colonnes"),
        (4, "---", "en-tête"),
        (3, "Ce que l'humain a vérifié ou modifié", "en-tête"),
    ],
)
def test_le_remplacement_est_refuse_si_la_ligne_n_est_plus_la_meme(line, expected, reason):
    with pytest.raises(RegistryError) as error:
        replace_checked(REGISTRY, line=line, expected=expected, statement="Relu.")
    assert reason in error.value.detail


def test_ce_qu_une_branche_propose():
    main, _ = parse_ai_log(REGISTRY)
    proposed = replace_checked(REGISTRY, line=6, expected="À compléter", statement="Relu par Théo.")
    branch, _ = parse_ai_log(proposed)
    assert proposals_from(main, branch) == {6: "Relu par Théo."}
    assert proposals_from(main, main) == {}
    # Une ligne déjà complète côté principal n'est jamais « proposée », même si la branche la change.
    assert proposals_from(branch, main) == {}


def test_noms_et_textes_de_la_proposition():
    assert registry_branch("arthur.jeaugey") == "docs/registre-arthur-jeaugey"
    assert registry_branch("Théo.Wu", 3) == "docs/registre-theo-wu-3"
    assert is_registry_branch("docs/registre-arthur-jeaugey", "arthur.jeaugey")
    assert is_registry_branch("docs/registre-arthur-jeaugey-2", "arthur.jeaugey")
    assert not is_registry_branch("docs/registre-arthur-jeaugey-bis", "arthur.jeaugey")
    assert not is_registry_branch("docs/registre-theo-wu", "arthur.jeaugey")

    session = parse_ai_log(REGISTRY)[0][0]
    assert registry_title("Arthur") == "docs(ai): relecture du registre par Arthur"
    message = registry_commit_message("Arthur", session)
    assert message.startswith("docs(ai): relecture du registre par Arthur\n\n")
    assert "session du 2026-11-20 (ligne 5 du registre)" in message
    # Le texte vient d'une personne : ni le commit ni la merge request ne portent le marqueur d'IA.
    assert "[IA]" not in message and "[IA]" not in registry_mr_description("arthur.jeaugey")
    assert "@arthur.jeaugey" in registry_mr_description("arthur.jeaugey")


# --- format actuel : neuf colonnes, avec « Ce que l'IA a constaté » ---------------------------------


def new_row(
    day="2026-12-01",
    human="Arthur",
    did="Aperçu web du jeu",
    observed="Arthur a demandé la fonctionnalité et choisi le navigateur.",
    checked="À compléter",
    journal="—",
) -> str:
    start = f"| {day} | {human} | Claude Code | N3 | `web/main.py` | {did} "
    return start + f"| {observed} | {checked} | {journal} |\n"


def test_les_neuf_colonnes_sont_celles_de_l_ancien_format_plus_une():
    assert len(EXPECTED_COLUMNS) == 9 and len(LEGACY_COLUMNS) == 8
    assert [c for c in EXPECTED_COLUMNS if c not in LEGACY_COLUMNS] == ["Ce que l'IA a constaté"]
    # L'IA écrit juste avant la colonne de la personne, qui reste l'avant-dernière.
    assert EXPECTED_COLUMNS[-3:-1] == ["Ce que l'IA a constaté", "Ce que l'humain a vérifié ou modifié"]


def test_le_format_a_neuf_colonnes_separe_l_ia_et_la_personne():
    done = new_row(day="2026-12-02", checked="J'ai relu `main.py`.")
    sessions, problems = parse(NEW_HEADER + new_row() + done)
    assert problems == []
    first, second = sessions
    assert first.observed == "Arthur a demandé la fonctionnalité et choisi le navigateur."
    assert (first.checked, is_pending(first.checked)) == ("À compléter", True)
    assert (second.checked, is_pending(second.checked)) == ("J'ai relu `main.py`.", False)
    assert first.did == "Aperçu web du jeu" and first.journal is None


def test_l_ancien_format_n_a_pas_de_constat_de_l_ia():
    (session,), problems = parse(HEADER + row())
    assert problems == [] and session.observed == "" and session.checked == "Relu et testé"


def test_l_en_tete_fixe_le_nombre_de_colonnes_des_lignes():
    # Une ligne à huit colonnes sous un en-tête à neuf : il lui manque une cellule, elle n'est pas devinée.
    sessions, problems = parse(NEW_HEADER + new_row() + row())
    assert len(sessions) == 1
    assert [(p.line, p.reason) for p in problems] == [(4, "8 colonnes au lieu de 9")]
    # Et l'inverse : une ligne à neuf colonnes sous un en-tête à huit.
    sessions, problems = parse(HEADER + row() + new_row())
    assert len(sessions) == 1
    assert [(p.line, p.reason) for p in problems] == [(4, "9 colonnes au lieu de 8")]


def test_sans_en_tete_chaque_ligne_est_lue_selon_son_nombre_de_colonnes():
    sessions, problems = parse(new_row() + row() + "| 2026-12-03 | Arthur | x |\n")
    assert [s.observed != "" for s in sessions] == [True, False]
    assert [p.reason for p in problems] == ["3 colonnes au lieu de 9"]


def test_completer_une_ligne_a_neuf_colonnes_ne_touche_pas_au_constat_de_l_ia():
    text = NEW_HEADER + new_row() + new_row(day="2026-12-02", observed="Arthur a signalé `a|b`.")
    updated = replace_checked(text, line=4, expected="À compléter", statement="J'ai relu et testé.")
    before, after = split_row(text.splitlines()[3]), split_row(updated.splitlines()[3])
    assert after[7] == "J'ai relu et testé."
    assert after[:7] == before[:7] and after[8] == before[8]
    assert after[6] == "Arthur a signalé `a|b`."
    (first, second), problems = parse(updated)
    assert problems == [] and (first.pending, second.checked) == (False, "J'ai relu et testé.")
    main, _ = parse(text)
    assert proposals_from(main, [first, second]) == {4: "J'ai relu et testé."}
