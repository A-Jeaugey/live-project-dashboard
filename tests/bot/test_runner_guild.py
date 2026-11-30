"""Le bot ne répond qu'aux interactions venues du serveur du projet."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

discord = pytest.importorskip("discord")

from app.bot.runner import CarnetBot  # noqa: E402


def _bot(guild_id: int | None) -> SimpleNamespace:
    guild = SimpleNamespace(id=guild_id) if guild_id is not None else None
    return SimpleNamespace(guild=guild)


@pytest.mark.parametrize(
    ("bot_guild", "interaction_guild", "expected"),
    [
        (10, 10, True),
        (10, 11, False),  # autre serveur
        (10, None, False),  # message privé
        (None, 10, False),  # serveur du projet pas encore identifié
    ],
)
def test_in_project_guild(bot_guild: int | None, interaction_guild: int | None, expected: bool) -> None:
    interaction = SimpleNamespace(guild_id=interaction_guild)
    assert CarnetBot.in_project_guild(_bot(bot_guild), interaction) is expected  # type: ignore[arg-type]
