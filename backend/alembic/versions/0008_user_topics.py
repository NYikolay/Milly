"""user topics

Revision ID: 0008_user_topics
Revises: 0007_lazy_recurring_tasks
Create Date: 2026-11-15
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0008_user_topics"
down_revision: str | None = "0007_lazy_recurring_tasks"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """
    Create the user-topics table.

    Purpose:
        Persist Telegram forum topics registered by an external bot for a
        user and their Telegram profile.

    Notes:
        - ``chat_id`` is signed because supergroup identifiers are negative.
        - ``message_thread_id`` is positive and unique per chat.
        - The name and icon-color checks mirror the Bot API constraints.
    """
    op.create_table(
        "user_topics",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("telegram_profile_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=16), nullable=False),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("message_thread_id", sa.BigInteger(), nullable=False),
        sa.Column("icon_color", sa.BigInteger(), nullable=True),
        sa.Column("icon_custom_emoji_id", sa.String(length=32), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "name IN ('reminder', 'finance', 'support', 'tasks', 'workspaces')",
            name="name",
        ),
        sa.CheckConstraint(
            "icon_color IS NULL OR icon_color IN "
            "(7322096, 16766590, 13338331, 9367192, 16749490, 16478047)",
            name="icon_color",
        ),
        sa.CheckConstraint(
            "icon_custom_emoji_id IS NULL OR icon_custom_emoji_id ~ '^[0-9]{1,32}$'",
            name="icon_custom_emoji_id_format",
        ),
        sa.CheckConstraint("message_thread_id > 0", name="message_thread_id_positive"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_user_topics_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["telegram_profile_id"],
            ["telegram_profiles.id"],
            name="fk_user_topics_telegram_profile_id_telegram_profiles",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_topics"),
        sa.UniqueConstraint("user_id", "name", name="uq_user_topics_user_id_name"),
        sa.UniqueConstraint(
            "chat_id",
            "message_thread_id",
            name="uq_user_topics_chat_id_message_thread_id",
        ),
    )
    op.create_index("ix_user_topics_user_id", "user_topics", ["user_id"])
    op.create_index(
        "ix_user_topics_telegram_profile_id",
        "user_topics",
        ["telegram_profile_id"],
    )


def downgrade() -> None:
    """
    Drop the user-topics table.

    Purpose:
        Revert the schema to the lazy-recurring-tasks revision.

    Notes:
        - Destructive: all registered topics are lost.
    """
    op.drop_index("ix_user_topics_telegram_profile_id", table_name="user_topics")
    op.drop_index("ix_user_topics_user_id", table_name="user_topics")
    op.drop_table("user_topics")
