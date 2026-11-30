"""Boucle des automatisations : une fois par minute, envoie ce qui est dû et note ce qui est parti.

La décision (« quoi, quand ») est dans `app.core.reminders`, le texte dans `app.automations.messages`.
Ici, il ne reste que la tuyauterie : lire l'instantané, publier par le bot, enregistrer l'envoi. Une
erreur n'arrête jamais ni la boucle ni le serveur ; un envoi raté sera retenté au passage suivant.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable, Mapping
from typing import Protocol

from app.automations.messages import Outgoing, render
from app.config import ProjectConfig
from app.core.reminders import CHANNEL_OF, ChannelKey, channel_name, due, label_of
from app.gitlab.sync import Synchronizer
from app.store.db import MARK, Store

log = logging.getLogger(__name__)

# Tant que le bot n'est pas prêt (démarrage, coupure), on revérifie plus souvent qu'une fois par minute.
RETRY_SECONDS = 10.0

# Les relances vont dans ces salons : la marque de passage du jour attend qu'elles soient parties.
NUDGE_CHANNELS: frozenset[ChannelKey] = frozenset({"code", "board"})
ALL_CHANNELS: tuple[ChannelKey, ...] = ("announcements", "board", "code")


class Sender(Protocol):
    """Ce que les automatisations attendent du bot."""

    def unavailable(self) -> str | None:
        """Raison pour laquelle rien ne peut partir maintenant (bot déconnecté), ou None."""

    def has_channel(self, key: ChannelKey) -> bool:
        """Le salon correspondant existe-t-il sur le serveur Discord ?"""

    async def publish(self, key: ChannelKey, message: Outgoing) -> str | None:
        """Publie le message. Rend None s'il est parti, sinon la raison de l'échec, en français."""


class AutomationRunner:
    def __init__(
        self,
        *,
        sync: Synchronizer,
        store: Store,
        config: ProjectConfig,
        base_url: str,
        sender: Sender,
        links: Callable[[], Mapping[str, str]],
        interval: float = 60.0,
    ) -> None:
        self.sync = sync
        self.store = store
        self.config = config
        self.base_url = base_url.rstrip("/")
        self.sender = sender
        self._links = links  # compte GitLab → identifiant Discord, relu à chaque passage
        self._interval = interval
        self._task: asyncio.Task[None] | None = None
        self._last_problem: str | None = None
        self._enabled = False

    # --- cycle de vie -----------------------------------------------------------------------------

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="automatisations")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._task
            self._task = None

    async def _run(self) -> None:
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:  # la boucle ne doit jamais mourir
                log.exception("Passage des automatisations en échec")
            await asyncio.sleep(self._interval if self._enabled else min(self._interval, RETRY_SECONDS))

    # --- un passage -------------------------------------------------------------------------------

    def availability(self) -> tuple[bool, str | None]:
        """(les envois sont-ils possibles ?, ce qui ne va pas, en français)."""
        reason = self.sender.unavailable()
        if reason is not None:
            return False, reason
        missing = [channel_name(key, self.config) for key in ALL_CHANNELS if not self.sender.has_channel(key)]
        if len(missing) == len(ALL_CHANNELS):
            return False, "Aucun des salons du projet n'existe sur le serveur Discord : rien n'est envoyé."
        if missing:
            listed = ", ".join(f"« {name} »" for name in missing)
            plural = "Salons introuvables" if len(missing) > 1 else "Salon introuvable"
            return True, f"{plural} sur le serveur Discord : {listed}. Ce qui leur est destiné ne part pas."
        return True, None

    def _note_problem(self, problem: str | None) -> None:
        """Journalise un problème quand il apparaît ou change, pas à chaque minute."""
        if problem != self._last_problem:
            if problem is not None:
                log.warning("Automatisations : %s", problem)
            elif self._last_problem is not None:
                log.info("Automatisations : les envois sont de nouveau possibles")
            self._last_problem = problem

    async def tick(self) -> list[str]:
        """Envoie ce qui est dû. Rend les libellés des messages partis (utile aux tests)."""
        enabled, reason = self.availability()
        self._enabled = enabled
        sent_labels: list[str] = []
        if enabled:
            sent_labels, failure = await self._send_due()
            reason = failure or reason
        self._note_problem(reason)
        await self.sync.set_automations(enabled, reason)
        return sent_labels

    async def _send_due(self) -> tuple[list[str], str | None]:
        now = self.sync.now()
        snapshot = self.sync.snapshot
        plan = due(snapshot, self.config, now=now, sent=self.store.sent_reminders())
        if not plan:
            return [], None
        links = dict(self._links())
        failed: set[ChannelKey] = set()
        failure: str | None = None
        sent_labels: list[str] = []
        for item in plan:
            if item.kind == "pass":
                # Les relances du jour sont faites : on ne le note que si aucune n'est restée en panne.
                if not failed & NUDGE_CHANNELS:
                    self.store.mark_reminders(item.keys, kind=MARK, label="", channel="", at=now)
                    self.store.prune_reminder_marks(now)
                continue
            channel = CHANNEL_OF[item.kind]
            name = channel_name(channel, self.config)
            label = label_of(item, self.config)
            if not self.sender.has_channel(channel):
                failed.add(channel)
                continue
            message = render(item, snapshot, self.config, now=now, links=links, base_url=self.base_url)
            problem = await self.sender.publish(channel, message)
            if problem is not None:
                failed.add(channel)
                failure = failure or problem
                continue
            # Les seuils couverts par ce rappel sont notés sans apparaître dans les derniers envois.
            self.store.mark_reminders((item.key,), kind=item.kind, label=label, channel=name, at=now)
            if item.also:
                kind = item.kind if item.kind != "deadline" else MARK
                extra_label = label if kind != MARK else ""
                self.store.mark_reminders(
                    item.also, kind=kind, label=extra_label, channel=name if kind != MARK else "", at=now
                )
            log.info("Automatisation envoyée dans #%s : %s", name, label)
            sent_labels.append(label)
        return sent_labels, failure
