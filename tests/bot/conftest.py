"""Le bot contre le GitLab simulé des tests de synchronisation."""

from __future__ import annotations

import pytest

from app.actions import Actions
from app.bot.service import BotService
from app.store.db import Store
from tests import factories
from tests.gitlab.conftest import client, clock, gitlab, sync  # noqa: F401 — fixtures partagées

ARTHUR_DISCORD = "1001"
THEO_DISCORD = "1002"


@pytest.fixture
def store():
    db = Store(":memory:")
    yield db
    db.close()


@pytest.fixture
async def service(gitlab, sync, store):  # noqa: F811
    gitlab.labels.append(factories.label("son"))
    gitlab.issues = {
        12: factories.issue(12, labels=["À faire", "son"], title="Bruit de pas"),
        14: factories.issue(14, labels=["En cours"], assignees=["theo.wu"], title="Patrouille du prof"),
        15: factories.issue(15, labels=["Idée"]),
        16: factories.issue(16, labels=["En cours"], state="closed"),
    }
    await sync.full_refresh()
    config = factories.config()
    return BotService(
        actions=Actions(sync, config), sync=sync, store=store, config=config, base_url="https://carnet.test/"
    )
