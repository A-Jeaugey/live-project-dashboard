"""État technique conservé sur disque (SQLite). Aucune donnée de tâche n'est stockée ici.

Tables : `kv` (réglages techniques), `discord_links` (compte Discord → compte GitLab), `discord_messages`
(message de `#tableau` qui suit chaque issue, pour le modifier au lieu d'en publier un autre) et
`sent_reminders` (ce que les automatisations ont déjà envoyé, pour ne rien renvoyer après un redémarrage).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

# Type d'une ligne qui ne correspond à aucun message (passage quotidien des relances, seuil couvert par un
# autre rappel) : elle empêche un nouvel envoi mais n'apparaît pas dans les derniers envois.
MARK = "mark"

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS discord_links (
    discord_id TEXT PRIMARY KEY,
    gitlab     TEXT NOT NULL UNIQUE,
    source     TEXT NOT NULL CHECK (source IN ('pseudo', 'lier'))
);
CREATE TABLE IF NOT EXISTS discord_messages (
    iid        INTEGER PRIMARY KEY,
    channel_id TEXT NOT NULL,
    message_id TEXT NOT NULL,
    full       INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS sent_reminders (
    key     TEXT PRIMARY KEY,
    kind    TEXT NOT NULL,
    label   TEXT NOT NULL,
    channel TEXT NOT NULL,
    sent_at TEXT NOT NULL
);
"""


class Store:
    """Petit magasin clé-valeur. Les opérations sont brèves : elles restent synchrones."""

    def __init__(self, path: Path | str) -> None:
        if isinstance(path, Path):
            path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(SCHEMA)

    def get(self, key: str) -> str | None:
        row = self._db.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def set(self, key: str, value: str) -> None:
        self._db.execute(
            "INSERT INTO kv (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    # --- comptes Discord reliés ------------------------------------------------------------------

    def discord_links(self) -> dict[str, tuple[str, str]]:
        """Identifiant Discord → (compte GitLab, origine du lien : « pseudo » ou « lier »)."""
        rows = self._db.execute("SELECT discord_id, gitlab, source FROM discord_links").fetchall()
        return {discord_id: (gitlab, source) for discord_id, gitlab, source in rows}

    def replace_pseudo_links(self, links: dict[str, str]) -> None:
        """Remplace les liens trouvés par pseudo. Les liens faits avec /lier sont conservés."""
        with self._transaction():
            self._db.execute("DELETE FROM discord_links WHERE source = 'pseudo'")
            self._db.executemany(
                "INSERT OR IGNORE INTO discord_links (discord_id, gitlab, source) VALUES (?, ?, 'pseudo')",
                list(links.items()),
            )

    def link_discord(self, discord_id: str, gitlab: str) -> None:
        """Lien fait par la personne avec /lier : il remplace ses liens précédents."""
        with self._transaction():
            self._db.execute(
                "DELETE FROM discord_links WHERE discord_id = ? OR gitlab = ?", (discord_id, gitlab)
            )
            self._db.execute(
                "INSERT INTO discord_links (discord_id, gitlab, source) VALUES (?, ?, 'lier')",
                (discord_id, gitlab),
            )

    # --- messages Discord qui suivent une issue --------------------------------------------------

    def discord_message(self, iid: int) -> tuple[str, str, bool] | None:
        """(salon, message, carte complète ?) du message qui suit l'issue, s'il existe."""
        row = self._db.execute(
            "SELECT channel_id, message_id, full FROM discord_messages WHERE iid = ?", (iid,)
        ).fetchone()
        return (row[0], row[1], bool(row[2])) if row else None

    def tracked_issues(self) -> set[int]:
        return {row[0] for row in self._db.execute("SELECT iid FROM discord_messages")}

    def set_discord_message(self, iid: int, channel_id: str, message_id: str, *, full: bool) -> None:
        self._db.execute(
            "INSERT INTO discord_messages (iid, channel_id, message_id, full) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(iid) DO UPDATE SET channel_id = excluded.channel_id, "
            "message_id = excluded.message_id, full = excluded.full",
            (iid, channel_id, message_id, int(full)),
        )

    def forget_discord_message(self, iid: int) -> None:
        self._db.execute("DELETE FROM discord_messages WHERE iid = ?", (iid,))

    # --- envois des automatisations ----------------------------------------------------------------

    def sent_reminders(self) -> dict[str, datetime]:
        """Clé d'envoi → date du dernier envoi."""
        rows = self._db.execute("SELECT key, sent_at FROM sent_reminders").fetchall()
        return {key: datetime.fromisoformat(sent_at) for key, sent_at in rows}

    def mark_reminders(
        self, keys: Iterable[str], *, kind: str, label: str, channel: str, at: datetime
    ) -> None:
        """Enregistre un envoi sous une ou plusieurs clés (une clé déjà connue prend la nouvelle date)."""
        with self._transaction():
            self._db.executemany(
                "INSERT INTO sent_reminders (key, kind, label, channel, sent_at) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET kind = excluded.kind, label = excluded.label, "
                "channel = excluded.channel, sent_at = excluded.sent_at",
                [(key, kind, label, channel, at.isoformat()) for key in keys],
            )

    def recent_reminders(self, limit: int = 8) -> list[tuple[str, str, str, datetime]]:
        """Derniers messages envoyés : (type, libellé, salon, date), le plus récent d'abord.

        Un message groupé, enregistré sous plusieurs clés, ne compte qu'une fois.
        """
        rows = self._db.execute(
            "SELECT kind, label, channel, sent_at FROM sent_reminders WHERE kind != ? "
            "GROUP BY kind, label, channel, sent_at ORDER BY sent_at DESC, label LIMIT ?",
            (MARK, limit),
        ).fetchall()
        return [
            (kind, label, channel, datetime.fromisoformat(sent_at)) for kind, label, channel, sent_at in rows
        ]

    def prune_reminder_marks(self, now: datetime, keep_days: int = 60) -> None:
        """Oublie les marques de passage anciennes : elles ne servent que le jour même."""
        limit = (now - timedelta(days=keep_days)).isoformat()
        self._db.execute("DELETE FROM sent_reminders WHERE kind = ? AND sent_at < ?", (MARK, limit))

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        self._db.execute("BEGIN")
        try:
            yield
        except BaseException:
            self._db.execute("ROLLBACK")
            raise
        self._db.execute("COMMIT")

    def close(self) -> None:
        self._db.close()
