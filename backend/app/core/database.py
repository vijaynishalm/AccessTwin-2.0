"""Application database resources. Schema changes belong to Alembic."""
from collections.abc import Iterator

from fastapi import HTTPException, Request
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import DatabaseSettings


class Base(DeclarativeBase):
    pass


def build_engine(settings: DatabaseSettings) -> Engine:
    return create_engine(
        settings.url(),
        hide_parameters=True,
        pool_pre_ping=True,
        pool_timeout=1,
        connect_args={"connect_timeout": 2},
    )


class Database:
    def __init__(self, engine: Engine):
        self.engine = engine
        self.sessions = sessionmaker(engine, expire_on_commit=False)

    def probe(self) -> None:
        with self.engine.connect() as connection:
            connection.execute(text("SET LOCAL statement_timeout = '1s'"))
            connection.execute(text("SELECT 1")).scalar_one()


def get_session(request: Request) -> Iterator[Session]:
    """Use Depends(get_session, scope="function") on synchronous routes."""
    database: Database | None = request.app.state.database
    if database is None:
        raise HTTPException(503, "Database unavailable")
    try:
        with database.sessions.begin() as session:
            yield session
    except SQLAlchemyError:
        raise HTTPException(503, "Database unavailable") from None
