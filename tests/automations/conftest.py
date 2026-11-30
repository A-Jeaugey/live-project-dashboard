"""Automatisations contre le GitLab simulé : une synchro reliée au stockage, et un faux bot qui publie."""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from app.automations.messages import Outgoing
from app.automations.runner import AutomationRunner
from app.gitlab.sync import Synchronizer
from app.store.db import Store
from tests import factories
from tests.gitlab.conftest import FALLBACK, client, clock, gitlab  # noqa: F401 — fixtures partagées

PARIS = ZoneInfo("Europe/Paris")
BASE_URL = "https://carnet.test"
ARTHUR_DISCORD = "1001"
DISCONNECTED = "Le bot Discord n'est pas connecté : rien n'est envoyé pour l'instant."


def paris(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=PARIS).astimezone(UTC)


class FakeSender:
    """Le bot vu par les automatisations : il note ce qu'on lui demande de publier."""

    def __init__(self) -> None:
        self.connected = True
        self.channels = {"board", "code", "announcements"}
        self.failing: dict[str, str] = {}  # salon → raison de l'échec
        self.published: list[tuple[str, Outgoing]] = []

    def unavailable(self) -> str | None:
        return None if self.connected else DISCONNECTED

    def has_channel(self, key: str) -> bool:
        return key in self.channels

    async def publish(self, key: str, message: Outgoing) -> str | None:
        if key in self.failing:
            return self.failing[key]
        self.published.append((key, message))
        return None


@pytest.fixture
def store():
    db = Store(":memory:")
    yield db
    db.close()


@pytest.fixture
async def sync(gitlab, client, clock, store):  # noqa: F811
    """Synchro reliée au stockage, pour que l'instantané montre les envois."""
    gitlab.milestones = [factories.milestone(7, "Remise du CdST")]
    gitlab.issues = {
        3: factories.issue(3, labels=["En cours"], assignees=["theo.wu"], updated_days_ago=40, title="Menu"),
        4: factories.issue(4, labels=["À faire"], title="Sons de pas"),
    }
    gitlab.merge_requests = {
        7: factories.merge_request(7, reviewers=["arthur.jeaugey"], created_hours_ago=300)
    }
    synchronizer = Synchronizer(
        client, factories.config(), project_fallback=FALLBACK, store=store, clock=clock
    )
    yield synchronizer
    await synchronizer.stop()


@pytest.fixture
def sender() -> FakeSender:
    return FakeSender()


@pytest.fixture
def runner(sync, store, sender) -> AutomationRunner:
    return AutomationRunner(
        sync=sync,
        store=store,
        config=factories.config(),
        base_url=BASE_URL + "/",
        sender=sender,
        links=lambda: {"arthur.jeaugey": ARTHUR_DISCORD},
        interval=0.01,
    )
