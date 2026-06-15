"""Initial schema

Revision ID: 001
Revises:
Create Date: 2026-06-15

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "leagues",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("code", sa.String(10), nullable=False, unique=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("country", sa.String(100)),
    )

    op.create_table(
        "teams",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("league_id", sa.Integer, sa.ForeignKey("leagues.id"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("aliases", ARRAY(sa.String), server_default="{}"),
    )

    op.create_table(
        "matches",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("league_id", sa.Integer, sa.ForeignKey("leagues.id"), nullable=False),
        sa.Column("season", sa.String(10), nullable=False),
        sa.Column("kickoff_utc", sa.DateTime, nullable=False),
        sa.Column("home_team_id", sa.Integer, sa.ForeignKey("teams.id"), nullable=False),
        sa.Column("away_team_id", sa.Integer, sa.ForeignKey("teams.id"), nullable=False),
        sa.Column("result", sa.String(1)),
        sa.Column("home_goals", sa.Integer),
        sa.Column("away_goals", sa.Integer),
        sa.UniqueConstraint(
            "league_id", "season", "kickoff_utc", "home_team_id", "away_team_id",
            name="uq_match",
        ),
    )

    op.create_table(
        "bookmakers",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("kind", sa.String(10), nullable=False),
    )

    op.create_table(
        "odds_open_close",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("match_id", sa.Integer, sa.ForeignKey("matches.id"), nullable=False),
        sa.Column("bookmaker_id", sa.Integer, sa.ForeignKey("bookmakers.id"), nullable=False),
        sa.Column("open_h", sa.Float),
        sa.Column("open_d", sa.Float),
        sa.Column("open_a", sa.Float),
        sa.Column("close_h", sa.Float),
        sa.Column("close_d", sa.Float),
        sa.Column("close_a", sa.Float),
        sa.UniqueConstraint("match_id", "bookmaker_id", name="uq_odds_open_close"),
    )

    op.create_table(
        "odds_snapshots",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("match_id", sa.Integer, sa.ForeignKey("matches.id"), nullable=False),
        sa.Column("bookmaker_id", sa.Integer, sa.ForeignKey("bookmakers.id"), nullable=False),
        sa.Column("captured_utc", sa.DateTime, nullable=False),
        sa.Column("outcome", sa.String(1), nullable=False),
        sa.Column("decimal_odds", sa.Float, nullable=False),
        sa.Column("source", sa.Text),
    )

    op.create_table(
        "fair_probs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("match_id", sa.Integer, sa.ForeignKey("matches.id"), nullable=False),
        sa.Column("bookmaker_id", sa.Integer, sa.ForeignKey("bookmakers.id"), nullable=False),
        sa.Column("method", sa.String(20), nullable=False),
        sa.Column("p_home", sa.Float),
        sa.Column("p_draw", sa.Float),
        sa.Column("p_away", sa.Float),
        sa.Column("margin", sa.Float),
        sa.UniqueConstraint("match_id", "bookmaker_id", "method", name="uq_fair_prob"),
    )

    op.create_table(
        "name_matching_errors",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("raw_name", sa.String(200), nullable=False),
        sa.Column("source", sa.String(50)),
        sa.Column("league_code", sa.String(10)),
        sa.Column("season", sa.String(10)),
        sa.Column("created_at", sa.DateTime),
    )


def downgrade() -> None:
    op.drop_table("name_matching_errors")
    op.drop_table("fair_probs")
    op.drop_table("odds_snapshots")
    op.drop_table("odds_open_close")
    op.drop_table("bookmakers")
    op.drop_table("matches")
    op.drop_table("teams")
    op.drop_table("leagues")
