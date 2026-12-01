"""Lecture du registre d'usage de l'IA du dépôt du jeu (`docs/ai/AI_LOG.md`). Fonctions pures.

Le registre est un tableau Markdown à neuf colonnes (huit dans l'ancien format, toujours lu). Une ligne mal
formée est signalée sans bloquer les autres : la vue « Transparence IA » affiche ce qui est lisible et liste
ce qui est à corriger.
"""

from __future__ import annotations

import posixpath
import re
import unicodedata
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import Any
from urllib.parse import quote, urlsplit

from app.config import MemberConfig
from app.core.models import AiCommit, AiJournal, AiLevel, AiLogProblem, AiSession

# Le registre a neuf colonnes. « Ce que l'IA a constaté » est écrit par l'IA (ce qu'elle a vu la personne
# faire pendant la session) ; « Ce que l'humain a vérifié ou modifié » n'est écrit que par la personne.
EXPECTED_COLUMNS = [
    "Date",
    "Humain",
    "IA / outil",
    "Niveau",
    "Fichiers ou assets",
    "Ce que l'IA a fait",
    "Ce que l'IA a constaté",
    "Ce que l'humain a vérifié ou modifié",
    "Journal",
]
# L'ancien format, à huit colonnes, sans « Ce que l'IA a constaté » : toujours lu, pour un registre pas
# encore converti.
LEGACY_COLUMNS = [name for name in EXPECTED_COLUMNS if name != "Ce que l'IA a constaté"]
COLUMN_COUNTS = (len(LEGACY_COLUMNS), len(EXPECTED_COLUMNS))
PROBLEM_TEXT_LIMIT = 300
ROOT_MODULE = "(racine)"

_SEPARATOR_CELL = re.compile(r"^:?-+:?$")
_LEVEL = re.compile(r"^[*_\s]*(N[1-4])(?![0-9A-Za-z])", re.IGNORECASE)
_ISO_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_FRENCH_DATE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
_MARKDOWN_LINK = re.compile(r"^\[(?P<label>[^\]]*)\]\((?P<target>[^)\s]*)\)$")
_HUMAN_SEPARATORS = re.compile(r"\s*(?:,|&|/|\bet\b)\s*", re.IGNORECASE)
_BACKTICKED = re.compile(r"`([^`]+)`")
_EMPTY_JOURNAL = {"", "-", "—", "–", "n/a", "aucun"}


def fold(text: str) -> str:
    """Forme de comparaison : sans accents, sans casse, sans espaces autour."""
    decomposed = unicodedata.normalize("NFKD", text.strip())
    return "".join(char for char in decomposed if not unicodedata.combining(char)).casefold()


def _cell_spans(text: str) -> list[tuple[int, int]] | None:
    """Positions (début, fin) des cellules d'une ligne de tableau sans espaces autour, ou None.

    Une barre verticale échappée (`\\|`) ou placée entre accents graves ne sépare pas deux cellules.
    """
    if not text.startswith("|"):
        return None
    spans: list[tuple[int, int]] = []
    in_code = False
    start = index = 1  # après la barre d'ouverture
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text) and text[index + 1] == "|":
            index += 2
            continue
        if char == "`":
            in_code = not in_code
        if char == "|" and not in_code:
            spans.append((start, index))
            start = index + 1
        index += 1
    if text[start:].strip():  # ligne sans barre de fermeture
        spans.append((start, len(text)))
    return spans


def split_row(line: str) -> list[str] | None:
    """Cellules d'une ligne de tableau Markdown, ou None si la ligne n'en est pas une.

    Une barre verticale échappée (`\\|`) ou placée entre accents graves fait partie de la cellule.
    """
    text = line.strip()
    spans = _cell_spans(text)
    if spans is None:
        return None
    return [text[start:end].replace("\\|", "|").strip() for start, end in spans]


def _is_separator(cells: Sequence[str]) -> bool:
    return bool(cells) and all(_SEPARATOR_CELL.match(cell.replace(" ", "")) for cell in cells)


def _is_header(cells: Sequence[str]) -> bool:
    return bool(cells) and fold(cells[0]) == "date"


def _parse_date(text: str) -> date | None:
    value = text.strip().strip("*_ ")
    try:
        if match := _ISO_DATE.match(value):
            return date(int(match[1]), int(match[2]), int(match[3]))
        if match := _FRENCH_DATE.match(value):
            return date(int(match[3]), int(match[2]), int(match[1]))
    except ValueError:
        return None
    return None


def split_list(text: str) -> list[str]:
    """Éléments séparés par des virgules ou des points-virgules, hors parenthèses et accents graves."""
    items: list[str] = []
    current: list[str] = []
    depth, in_code = 0, False
    for char in text:
        if char == "`":
            in_code = not in_code
        elif char == "(" and not in_code:
            depth += 1
        elif char == ")" and not in_code:
            depth = max(0, depth - 1)
        if char in ",;" and depth == 0 and not in_code:
            items.append("".join(current))
            current = []
        else:
            current.append(char)
    items.append("".join(current))
    return [item.strip() for item in items if item.strip()]


def _module_of(path: str) -> str | None:
    """Premier dossier d'un chemin ; « (racine) » pour un fichier posé à la racine du dépôt."""
    cleaned = path.strip()
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    cleaned = cleaned.lstrip("/")
    if not cleaned or " " in cleaned or "://" in cleaned:
        return None
    if "/" in cleaned:
        return cleaned.split("/", 1)[0] or None
    # Sans barre oblique : un fichier de la racine (« README.md », « .gitignore », « Makefile ») ou un
    # dossier écrit sans barre finale (« tests »). Un nom à extension ou à majuscule est pris pour un fichier.
    return ROOT_MODULE if "." in cleaned or cleaned[:1].isupper() else cleaned


def parse_files(cell: str) -> tuple[list[str], list[str]]:
    """(fichiers ou assets cités, premiers dossiers sans doublon) d'une cellule du registre."""
    files: list[str] = []
    modules: list[str] = []
    for item in split_list(cell):
        name = item.replace("`", "").strip()
        if not name:
            continue
        files.append(name)
        # Les chemins sont ce qui est écrit entre accents graves ; à défaut, l'élément entier s'il en a l'air.
        for path in _BACKTICKED.findall(item) or [name]:
            module = _module_of(path)
            if module and module not in modules:
                modules.append(module)
    return files, modules


def parse_humans(cell: str, members: Sequence[MemberConfig]) -> tuple[list[str], list[str]]:
    """(personnes telles qu'écrites, comptes GitLab des membres reconnus)."""
    humans = [part.strip().lstrip("@") for part in _HUMAN_SEPARATORS.split(cell) if part.strip()]
    by_name: dict[str, str] = {}
    for member in members:
        by_name[fold(member.first_name)] = member.gitlab
        by_name[fold(member.gitlab)] = member.gitlab
    matched: list[str] = []
    for human in humans:
        account = by_name.get(fold(human))
        if account and account not in matched:
            matched.append(account)
    return humans, matched


def blob_url(project_web_url: str, ref: str, path: str) -> str:
    """Page d'un fichier du dépôt dans GitLab."""
    return f"{project_web_url.rstrip('/')}/-/blob/{quote(ref, safe='')}/{quote(path, safe='/')}"


def resolve_link(target: str, *, log_path: str, project_web_url: str, ref: str) -> str | None:
    """Adresse absolue d'un lien du registre. Seuls http(s) et les chemins du dépôt sont acceptés."""
    target = target.strip()
    if not target:
        return None
    parts = urlsplit(target)
    if parts.scheme:
        return target if parts.scheme in ("http", "https") and parts.netloc else None
    if target.startswith("//"):
        return None
    path = parts.path
    if not path:
        return None
    base = "" if path.startswith("/") else posixpath.dirname(log_path)
    resolved = posixpath.normpath(posixpath.join(base, path.lstrip("/")))
    if resolved in (".", "") or resolved.startswith(".."):
        return None  # sort du dépôt
    url = blob_url(project_web_url, ref, resolved)
    return f"{url}#{quote(parts.fragment)}" if parts.fragment else url


def parse_journal(cell: str, *, log_path: str, project_web_url: str, ref: str) -> AiJournal | None:
    text = cell.strip()
    if fold(text) in _EMPTY_JOURNAL:
        return None
    if match := _MARKDOWN_LINK.match(text):
        label = match["label"].strip() or match["target"]
        url = resolve_link(match["target"], log_path=log_path, project_web_url=project_web_url, ref=ref)
        return AiJournal(label=label, url=url)
    return AiJournal(label=text, url=None)


def _problem(number: int, reason: str, line: str) -> AiLogProblem:
    text = line.strip()
    if len(text) > PROBLEM_TEXT_LIMIT:
        text = text[: PROBLEM_TEXT_LIMIT - 1].rstrip() + "…"
    return AiLogProblem(line=number, reason=reason, text=text)


def _parse_data_row(
    number: int,
    line: str,
    cells: Sequence[str],
    *,
    expected: int | None,
    members: Sequence[MemberConfig],
    log_path: str,
    project_web_url: str,
    ref: str,
) -> AiSession | AiLogProblem:
    """Une ligne du registre. `expected` est le nombre de colonnes de l'en-tête du tableau, s'il en a un.

    Sans en-tête, une ligne à neuf colonnes est lue au format actuel et une ligne à huit colonnes à l'ancien.
    """
    if len(cells) != expected if expected is not None else len(cells) not in COLUMN_COUNTS:
        plural = "colonne" if len(cells) == 1 else "colonnes"
        wanted = expected if expected is not None else len(EXPECTED_COLUMNS)
        return _problem(number, f"{len(cells)} {plural} au lieu de {wanted}", line)
    if len(cells) == len(EXPECTED_COLUMNS):
        raw_date, raw_humans, tool, raw_level, raw_files, did, observed, checked, raw_journal = cells
    else:
        raw_date, raw_humans, tool, raw_level, raw_files, did, checked, raw_journal = cells
        observed = ""

    day = _parse_date(raw_date)
    if day is None:
        shown = raw_date.strip() or "vide"
        return _problem(number, f"date illisible : « {shown} » (attendu : AAAA-MM-JJ)", line)
    humans, matched = parse_humans(raw_humans, members)
    if not humans:
        return _problem(number, "colonne « Humain » vide", line)
    level_match = _LEVEL.match(raw_level)
    if level_match is None:
        shown = raw_level.strip()
        reason = f"niveau inconnu : « {shown} » (attendu : N1 à N4)" if shown else "colonne « Niveau » vide"
        return _problem(number, reason, line)
    level: AiLevel = level_match[1].upper()  # type: ignore[assignment]
    files, modules = parse_files(raw_files)

    return AiSession(
        line=number,
        date=day,
        humans=humans,
        members=matched,
        tool=tool.strip(),
        level=level,
        files=files,
        modules=modules,
        did=did.strip(),
        observed=observed.strip(),
        checked=checked.strip(),
        journal=parse_journal(raw_journal, log_path=log_path, project_web_url=project_web_url, ref=ref),
    )


def parse_ai_log(
    text: str,
    *,
    members: Sequence[MemberConfig] = (),
    log_path: str = "docs/ai/AI_LOG.md",
    project_web_url: str = "",
    ref: str = "main",
) -> tuple[list[AiSession], list[AiLogProblem]]:
    """Sessions lisibles et lignes à corriger du registre.

    Le texte hors tableau est ignoré, ainsi que les tableaux dont l'en-tête ne commence pas par « Date »
    (une légende des niveaux, par exemple). Un tableau sans en-tête est lu comme des lignes du registre.
    """
    sessions: list[AiSession] = []
    problems: list[AiLogProblem] = []

    # Blocs de lignes de tableau consécutives : (numéro de ligne, texte, cellules).
    blocks: list[list[tuple[int, str, list[str]]]] = []
    current: list[tuple[int, str, list[str]]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        cells = split_row(line)
        if cells is None:
            if current:
                blocks.append(current)
                current = []
            continue
        current.append((number, line, cells))
    if current:
        blocks.append(current)

    for block in blocks:
        has_other_header = not _is_header(block[0][2]) and len(block) > 1 and _is_separator(block[1][2])
        if has_other_header:
            continue  # un autre tableau du fichier
        # L'en-tête du tableau fixe le nombre de colonnes de ses lignes : neuf, ou huit pour l'ancien format.
        header = next((cells for _, _, cells in block if _is_header(cells)), None)
        expected: int | None = None
        if header is not None:
            expected = len(header) if len(header) in COLUMN_COUNTS else len(EXPECTED_COLUMNS)
        for number, line, cells in block:
            if _is_header(cells) or _is_separator(cells) or not any(cells):
                continue
            parsed = _parse_data_row(
                number,
                line,
                cells,
                expected=expected,
                members=members,
                log_path=log_path,
                project_web_url=project_web_url,
                ref=ref,
            )
            if isinstance(parsed, AiSession):
                sessions.append(parsed)
            else:
                problems.append(parsed)
    return sessions, problems


# --- Compléter « Ce que l'humain a vérifié ou modifié » ----------------------------------------------

CHECKED_COLUMN_NAME = "Ce que l'humain a vérifié ou modifié"
# Dans les deux formats, la colonne « vérifié » est l'avant-dernière, juste avant le journal.
CHECKED_FROM_END = len(EXPECTED_COLUMNS) - EXPECTED_COLUMNS.index(CHECKED_COLUMN_NAME)
# Début du nom des branches que l'outil crée pour proposer une modification du registre.
REGISTRY_BRANCH_PREFIX = "docs/registre-"
MAX_STATEMENT = 600
_PENDING_MARK = "a completer"


class RegistryError(ValueError):
    """Modification du registre impossible telle que demandée ; le message est destiné à la personne."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


def is_pending(checked: str) -> bool:
    """La cellule attend encore la personne concernée : elle est vide, ou dit « à compléter »."""
    text = fold(checked)
    return not text or _PENDING_MARK in text


def clean_statement(text: str) -> str:
    """Ce qu'une personne déclare avoir vérifié, prêt à tenir dans une cellule du tableau.

    Une seule ligne, sans barre verticale, avec des accents graves qui vont par deux : tout ce qui pourrait
    casser le tableau est refusé plutôt que corrigé en silence.
    """
    cleaned = " ".join(text.split())
    if not cleaned:
        raise RegistryError("Le texte est vide.")
    if len(cleaned) > MAX_STATEMENT:
        raise RegistryError(f"Le texte dépasse {MAX_STATEMENT} caractères : le détail va dans le journal.")
    if "|" in cleaned:
        raise RegistryError("Pas de barre verticale « | » : elle casserait le tableau du registre.")
    if cleaned.count("`") % 2:
        raise RegistryError("Un accent grave « ` » n'est pas refermé.")
    if is_pending(cleaned):
        raise RegistryError("Le texte dit encore « à compléter » : remplace-le par ce que tu as vérifié.")
    return cleaned


def replace_checked(text: str, *, line: int, expected: str, statement: str) -> str:
    """Le registre, avec la cellule « vérifié » de la ligne `line` remplacée par `statement`.

    Tout le reste du fichier est rendu tel quel, au caractère près. `expected` est le contenu de la cellule
    que la personne avait sous les yeux : s'il a changé entre-temps, rien n'est modifié.
    """
    lines = text.splitlines(keepends=True)
    if not 1 <= line <= len(lines):
        raise RegistryError("Cette ligne n'existe plus dans le registre : recharge la page.")
    raw = lines[line - 1]
    body = raw.rstrip("\r\n")
    offset = len(body) - len(body.lstrip())
    stripped = body.strip()
    spans = _cell_spans(stripped)
    if spans is None or len(spans) not in COLUMN_COUNTS:
        raise RegistryError("Cette ligne du registre n'a pas le bon nombre de colonnes : corrige-la d'abord.")
    cells = [stripped[a:b].strip() for a, b in spans]
    if _is_header(cells) or _is_separator(cells):
        raise RegistryError("Cette ligne est l'en-tête du tableau, pas une session du registre.")
    start, end = spans[-CHECKED_FROM_END]
    current = stripped[start:end].replace("\\|", "|").strip()
    if " ".join(current.split()) != " ".join(expected.split()):
        raise RegistryError("Le registre a changé depuis l'affichage de la page : recharge-la.")
    lines[line - 1] = body[: offset + start] + f" {statement} " + body[offset + end :] + raw[len(body) :]
    return "".join(lines)


def proposals_from(main: Sequence[AiSession], branch: Sequence[AiSession]) -> dict[int, str]:
    """Ce qu'une branche propose pour la colonne « vérifié » : {ligne du registre principal: texte proposé}.

    Une ligne de la branche correspond à une ligne du registre principal quand la date, les personnes et ce
    que l'IA a fait sont identiques. Seules les cellules encore à compléter côté principal sont retenues.
    """

    def key(session: AiSession) -> tuple[object, ...]:
        return (session.date, tuple(fold(h) for h in session.humans), session.did)

    proposed = {key(session): session.checked for session in branch}
    found: dict[int, str] = {}
    for session in main:
        text = proposed.get(key(session))
        if text is None or text == session.checked:
            continue
        if is_pending(session.checked) and not is_pending(text):
            found[session.line] = text
    return found


def registry_branch(username: str, attempt: int = 1) -> str:
    """Branche où l'outil propose les relectures d'une personne : `docs/registre-prenom-nom`, puis `-2`…"""
    slug = re.sub(r"[^a-z0-9]+", "-", fold(username)).strip("-") or "membre"
    return f"{REGISTRY_BRANCH_PREFIX}{slug}" if attempt <= 1 else f"{REGISTRY_BRANCH_PREFIX}{slug}-{attempt}"


def is_registry_branch(branch: str, username: str) -> bool:
    """Vrai pour la branche de relecture de cette personne, numérotée ou non."""
    base = registry_branch(username)
    return branch == base or re.fullmatch(rf"{re.escape(base)}-\d+", branch) is not None


def registry_title(first_name: str) -> str:
    """Titre du commit et de la merge request. Pas de marqueur d'IA : le texte est écrit par la personne."""
    return f"docs(ai): relecture du registre par {first_name}"


def registry_commit_message(first_name: str, session: AiSession) -> str:
    return (
        f"{registry_title(first_name)}\n\n"
        f"Colonne « {CHECKED_COLUMN_NAME} », session du {session.date.isoformat()} "
        f"(ligne {session.line} du registre). Texte saisi par la personne dans le tableau de bord."
    )


def registry_mr_description(username: str) -> str:
    return (
        f"Complète la colonne « {CHECKED_COLUMN_NAME} » du registre d'usage de l'IA.\n\n"
        f"Texte écrit par @{username} dans le tableau de bord, qui n'a fait que la mise en forme : une "
        "branche, un commit, cette merge request. Aucune IA n'a rédigé ce contenu.\n\n"
        "À relire et à fusionner par un autre membre."
    )


# --- Commits marqués --------------------------------------------------------------------------------


def commit_author(commit: Mapping[str, Any], raw_members: Sequence[Mapping[str, Any]]) -> str | None:
    """Compte GitLab de l'auteur d'un commit, retrouvé par son nom ou par le début de son adresse."""
    name = fold(str(commit.get("author_name") or ""))
    local = fold(str(commit.get("author_email") or "").split("@", 1)[0])
    for member in raw_members:
        username = str(member.get("username") or "")
        if not username:
            continue
        if fold(username) in (name, local) or (name and fold(str(member.get("name") or "")) == name):
            return username
    return None


def marked_commits(
    raw_commits: Sequence[Mapping[str, Any]],
    marker: str,
    raw_members: Sequence[Mapping[str, Any]] = (),
    *,
    project_web_url: str = "",
) -> list[AiCommit]:
    """Commits dont le titre contient le marqueur (casse ignorée), les plus récents d'abord."""
    wanted = marker.casefold()
    found: list[AiCommit] = []
    for commit in raw_commits:
        title = str(commit.get("title") or "")
        sha = str(commit.get("id") or "")
        when = commit.get("committed_date") or commit.get("authored_date") or commit.get("created_at")
        if not wanted or wanted not in title.casefold() or not sha or not when:
            continue
        try:
            at = datetime.fromisoformat(str(when))
        except ValueError:
            continue
        found.append(
            AiCommit(
                sha=sha,
                title=title,
                author_name=str(commit.get("author_name") or ""),
                author=commit_author(commit, raw_members),
                at=at,
                web_url=str(commit.get("web_url") or f"{project_web_url.rstrip('/')}/-/commit/{sha}"),
            )
        )
    return sorted(found, key=lambda c: c.at, reverse=True)
