import os
from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey,
    Float,
    CheckConstraint,
    create_engine,
    Text,
    Boolean,
    event,
)
from sqlalchemy.orm import declarative_base, sessionmaker
from dotenv import load_dotenv

load_dotenv()
url = os.environ["DATABASE_URL"].replace("postgresql://", "postgresql+psycopg://", 1)
# SQLAlchemy treats the first unescaped @ as the host delimiter.
# Preserve existing percent escapes and leave the query string intact.
if url.startswith("postgresql+psycopg://"):
    base, sep, query = url.partition("?")
    credentials, delim, address = base.rpartition("@")
    url = credentials.replace("@", "%40") + delim + address + sep + query
postgres = url.startswith("postgresql+psycopg://")
options = dict(pool_size=3, max_overflow=1, pool_recycle=900,
               connect_args={"sslmode": "require", "prepare_threshold": None}) if postgres else {}
engine = create_engine(url, pool_pre_ping=True, **options)
if engine.dialect.name == "sqlite":

    @event.listens_for(engine, "connect")
    def enable_fk(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")


Session = sessionmaker(engine, expire_on_commit=False)
from sqlalchemy import MetaData
from sqlalchemy.schema import CreateSchema
Base = declarative_base(metadata=MetaData(schema="reelwise" if postgres else None))
if postgres:
    event.listen(Base.metadata, "before_create", CreateSchema("reelwise", if_not_exists=True))


def now():
    return datetime.now(timezone.utc)


class Record(Base):
    __abstract__ = True
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)
    updated_at = Column(
        DateTime(timezone=True), nullable=False, default=now, onupdate=now
    )


class User(Record):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String(80), nullable=False)
    email = Column(String(254), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    token_hash = Column(String(64), unique=True)
    expires = Column(DateTime(timezone=True))


class Movie(Record):
    __tablename__ = "movies"
    id = Column(Integer, primary_key=True)
    title = Column(String(512), index=True, nullable=False)
    year = Column(Integer, index=True)
    description = Column(Text)


class Genre(Record):
    __tablename__ = "genres"
    name = Column(String(100), primary_key=True)


def user():
    return Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)


def movie():
    return Column(
        Integer,
        ForeignKey("movies.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )


def genre():
    return Column(String(100), ForeignKey("genres.name"), primary_key=True, index=True)


class MovieGenre(Record):
    __tablename__ = "movie_genres"
    movie_id = movie()
    genre_name = genre()


class Preference(Record):
    __tablename__ = "user_preferences"
    user_id = user()
    genre_name = genre()


class Rating(Record):
    __tablename__ = "ratings"
    user_id = user()
    movie_id = movie()
    score = Column(Float, CheckConstraint("score between 0.5 and 5"), nullable=False)
    review = Column(Text)


class Watchlist(Record):
    __tablename__ = "watchlist"
    user_id = user()
    movie_id = movie()


class History(Record):
    __tablename__ = "watch_history"
    user_id = user()
    movie_id = movie()
    progress = Column(
        Integer, CheckConstraint("progress between 1 and 100"), nullable=False
    )


class Feedback(Record):
    __tablename__ = "recommendation_feedback"
    user_id = user()
    movie_id = movie()
    liked = Column(Boolean, nullable=False)

