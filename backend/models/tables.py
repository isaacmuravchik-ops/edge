from sqlalchemy import (
    Column, Integer, String, Float, DateTime, ForeignKey, Text, UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import relationship
from backend.database import Base


class League(Base):
    __tablename__ = "leagues"

    id = Column(Integer, primary_key=True)
    code = Column(String(10), unique=True, nullable=False)
    name = Column(String(100), nullable=False)
    country = Column(String(100))

    teams = relationship("Team", back_populates="league")
    matches = relationship("Match", back_populates="league")


class Team(Base):
    __tablename__ = "teams"

    id = Column(Integer, primary_key=True)
    league_id = Column(Integer, ForeignKey("leagues.id"), nullable=False)
    name = Column(String(200), nullable=False)
    aliases = Column(ARRAY(String), server_default="{}")

    league = relationship("League", back_populates="teams")


class Match(Base):
    __tablename__ = "matches"

    id = Column(Integer, primary_key=True)
    league_id = Column(Integer, ForeignKey("leagues.id"), nullable=False)
    season = Column(String(10), nullable=False)  # e.g. "2324"
    kickoff_utc = Column(DateTime, nullable=False)
    home_team_id = Column(Integer, ForeignKey("teams.id"), nullable=False)
    away_team_id = Column(Integer, ForeignKey("teams.id"), nullable=False)
    result = Column(String(1))  # 'H' | 'D' | 'A'
    home_goals = Column(Integer)
    away_goals = Column(Integer)

    league = relationship("League", back_populates="matches")
    home_team = relationship("Team", foreign_keys=[home_team_id])
    away_team = relationship("Team", foreign_keys=[away_team_id])

    __table_args__ = (
        UniqueConstraint("league_id", "season", "kickoff_utc", "home_team_id", "away_team_id",
                         name="uq_match"),
    )


class Bookmaker(Base):
    __tablename__ = "bookmakers"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)
    kind = Column(String(10), nullable=False)  # 'sharp' | 'soft'


class OddsOpenClose(Base):
    __tablename__ = "odds_open_close"

    id = Column(Integer, primary_key=True)
    match_id = Column(Integer, ForeignKey("matches.id"), nullable=False)
    bookmaker_id = Column(Integer, ForeignKey("bookmakers.id"), nullable=False)
    open_h = Column(Float)
    open_d = Column(Float)
    open_a = Column(Float)
    close_h = Column(Float)
    close_d = Column(Float)
    close_a = Column(Float)

    match = relationship("Match")
    bookmaker = relationship("Bookmaker")

    __table_args__ = (
        UniqueConstraint("match_id", "bookmaker_id", name="uq_odds_open_close"),
    )


class OddsSnapshot(Base):
    __tablename__ = "odds_snapshots"

    id = Column(Integer, primary_key=True)
    match_id = Column(Integer, ForeignKey("matches.id"), nullable=False)
    bookmaker_id = Column(Integer, ForeignKey("bookmakers.id"), nullable=False)
    captured_utc = Column(DateTime, nullable=False)
    outcome = Column(String(1), nullable=False)  # 'H' | 'D' | 'A'
    decimal_odds = Column(Float, nullable=False)
    source = Column(Text)


class FairProb(Base):
    __tablename__ = "fair_probs"

    id = Column(Integer, primary_key=True)
    match_id = Column(Integer, ForeignKey("matches.id"), nullable=False)
    bookmaker_id = Column(Integer, ForeignKey("bookmakers.id"), nullable=False)
    method = Column(String(20), nullable=False)  # 'multiplicative' | 'shin'
    p_home = Column(Float)
    p_draw = Column(Float)
    p_away = Column(Float)
    margin = Column(Float)

    match = relationship("Match")
    bookmaker = relationship("Bookmaker")

    __table_args__ = (
        UniqueConstraint("match_id", "bookmaker_id", "method", name="uq_fair_prob"),
    )


class SteamMove(Base):
    __tablename__ = "steam_moves"

    id = Column(Integer, primary_key=True)
    match_id = Column(Integer, ForeignKey("matches.id"), nullable=False)
    bookmaker_id = Column(Integer, ForeignKey("bookmakers.id"), nullable=False)
    outcome = Column(String(1), nullable=False)  # 'H' | 'D' | 'A'
    detected_utc = Column(DateTime, nullable=False)  # captured_utc of the later snapshot
    from_utc = Column(DateTime, nullable=False)      # captured_utc of the earlier snapshot
    from_odds = Column(Float, nullable=False)
    to_odds = Column(Float, nullable=False)
    from_prob = Column(Float, nullable=False)        # implied prob (1/odds) before
    to_prob = Column(Float, nullable=False)          # implied prob (1/odds) after
    delta_prob = Column(Float, nullable=False)       # to_prob - from_prob (positive = line shortened)
    window_seconds = Column(Integer)                 # gap between the two snapshots

    match = relationship("Match")
    bookmaker = relationship("Bookmaker")

    __table_args__ = (
        UniqueConstraint(
            "match_id", "bookmaker_id", "outcome", "detected_utc",
            name="uq_steam_move",
        ),
    )


class NameMatchingError(Base):
    __tablename__ = "name_matching_errors"

    id = Column(Integer, primary_key=True)
    raw_name = Column(String(200), nullable=False)
    source = Column(String(50))
    league_code = Column(String(10))
    season = Column(String(10))
    created_at = Column(DateTime)
