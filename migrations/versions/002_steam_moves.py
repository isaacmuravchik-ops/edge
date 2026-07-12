"""Phase 4: steam_moves table + odds_snapshots indexes

Revision ID: 002
Revises: 001
Create Date: 2026-07-12

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "steam_moves",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("match_id", sa.Integer, sa.ForeignKey("matches.id"), nullable=False),
        sa.Column("bookmaker_id", sa.Integer, sa.ForeignKey("bookmakers.id"), nullable=False),
        sa.Column("outcome", sa.String(1), nullable=False),
        sa.Column("detected_utc", sa.DateTime, nullable=False),
        sa.Column("from_utc", sa.DateTime, nullable=False),
        sa.Column("from_odds", sa.Float, nullable=False),
        sa.Column("to_odds", sa.Float, nullable=False),
        sa.Column("from_prob", sa.Float, nullable=False),
        sa.Column("to_prob", sa.Float, nullable=False),
        sa.Column("delta_prob", sa.Float, nullable=False),
        sa.Column("window_seconds", sa.Integer),
        sa.UniqueConstraint(
            "match_id", "bookmaker_id", "outcome", "detected_utc",
            name="uq_steam_move",
        ),
    )

    # The Drift Tape and steam detector both scan snapshots ordered within a
    # (match, bookmaker, outcome) series — index for those lookups.
    op.create_index(
        "ix_odds_snapshots_series",
        "odds_snapshots",
        ["match_id", "bookmaker_id", "outcome", "captured_utc"],
    )
    op.create_index("ix_steam_moves_match", "steam_moves", ["match_id"])
    op.create_index("ix_steam_moves_detected", "steam_moves", ["detected_utc"])


def downgrade() -> None:
    op.drop_index("ix_steam_moves_detected", table_name="steam_moves")
    op.drop_index("ix_steam_moves_match", table_name="steam_moves")
    op.drop_index("ix_odds_snapshots_series", table_name="odds_snapshots")
    op.drop_table("steam_moves")
