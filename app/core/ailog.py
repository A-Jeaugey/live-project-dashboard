"""Lecture du registre d'usage de l'IA du dépôt du jeu (`docs/ai/AI_LOG.md`). Fonctions pures.

Le registre est un tableau Markdown à huit colonnes. Une ligne mal formée est signalée sans bloquer les
autres : la vue « Transparence IA » affiche ce qui est lisible et liste ce qui est à corriger.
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

EXPECTED_COLUMNS = [
    "Date",
    "Humain",
    "IA / outil",
    "Niveau",
    "Fichiers ou assets",
    "Ce que l'IA a fait",
    "Ce que l'humain a vérifié ou modifié",
    "Journal",
]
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


def split_row(line: str) -> list[str] | None:
    """Cellules d'une ligne de tableau Markdown, ou None si la ligne n'en est pas une.

    Une barre verticale échappée (`\\|`) ou placée entre accents graves fait partie de la cellule.
    """
    text = line.strip()
    if not text.startswith("|"):
        return None
    cells: list[str] = []
    current: list[str] = []
    in_code = False
    index = 1  # après la barre d'ouverture
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text) and text[index + 1] == "|":
            current.append("|")
            index += 2
            continue
        if char == "`":
            in_code = not in_code
        if char == "|" and not in_code:
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(char)
        index += 1
    rest = "".join(current).strip()
    if rest:  # ligne sans barre de fermeture
        cells.append(rest)
    return cells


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
    members: Sequence[MemberConfig],
    log_path: str,
    project_web_url: str,
    ref: str,
) -> AiSession | AiLogProblem:
    expected = len(EXPECTED_COLUMNS)
    if len(cells) != expected:
        plural = "colonne" if len(cells) == 1 else "colonnes"
        return _problem(number, f"{len(cells)} {plural} au lieu de {expected}", line)
    raw_date, raw_humans, tool, raw_level, raw_files, did, checked, raw_journal = cells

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
        has_other_header = (
            not _is_header(block[0][2]) and len(block) > 1 and _is_separator(block[1][2])
        )
        if has_other_header:
            continue  # un autre tableau du fichier
        for number, line, cells in block:
            if _is_header(cells) or _is_separator(cells) or not any(cells):
                continue
            parsed = _parse_data_row(
                number,
                line,
                cells,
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
