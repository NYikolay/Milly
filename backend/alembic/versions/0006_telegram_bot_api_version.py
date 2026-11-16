"""telegram bot api version

Revision ID: 0006_telegram_bot_api_version
Revises: 0005_periodic_task_series
Create Date: 2026-11-12
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0006_telegram_bot_api_version"
down_revision: str | None = "0005_periodic_task_series"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """
    Add the nullable Telegram Bot API version column.

    Purpose:
        Persist the client-reported Bot API version from Mini App logins for
        later compatibility analysis.

    Notes:
        - Existing rows remain valid because the column is nullable.
    """
    op.add_column(
        "telegram_profiles",
        sa.Column("bot_api_version", sa.String(length=16), nullable=True),
    )


def downgrade() -> None:
    """
    Drop the Telegram Bot API version column.

    Purpose:
        Revert the schema to the periodic series revision.

    Notes:
        - Destructive: stored version values are lost.
    """
    op.drop_column("telegram_profiles", "bot_api_version")
